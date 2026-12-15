local U=require('AegisCombat.util')
local C=require('AegisCombat.config')
local M={}
local compositeId='aegiscompositetool'
local orderId='mineminerals'

local function compositeCutter(item)
    if not item or item.Removed or item.Condition<=0 then return end
    local source=item.OwnInventory and item.OwnInventory.GetItemAt(0)
    if not source or source.Removed or source.Condition<=0 then return end
    local variant
    if source.HasTag('reactorfuel') then variant=3
    elseif source.HasTag('mobilebattery') then variant=2
    elseif source.HasTag('weldingtoolfuel') or source.HasTag('oxygensource') then variant=1 end
    if not variant then return end
    -- The cutter variants follow the three welders in the prefab.
    return U.component(item,'RepairTool',3+variant)
end

function M.install(G,E,AI,ownedTool,equipTool)
    if E.OrderPrefab and not E.OrderPrefab.Prefabs.ContainsKey(orderId) then return end
    local current
    local aiming=setmetatable({},{__mode='k'})

    function AI.miningActive(character,item,objective)
        local use=aiming[character]
        if not use or use.item~=item or use.objective~=objective or G.frame>use.frame+1 then return false end
        local controller=character.AIController
        local manager=controller and controller.ObjectiveManager
        return manager and manager.CurrentObjective==objective and not objective.CurrentSubObjective
    end

    G.patch('mining-select','Barotrauma.AIObjective','TryComplete',function(objective)
        if U.id(objective)~=orderId or objective.CurrentSubObjective then return end
        local character=objective.character
        if not character.IsBot or character.AIController.ObjectiveManager.CurrentObjective~=objective then return end
        aiming[character]=nil
        local inventory=character.Inventory
        if not inventory then return end
        local item=ownedTool(character)
        local cutter
        if item and G.canSpend(item,0,C.toolCost/60) then
            cutter=G.toolComponent(item,'cut')
        else
            item=inventory.FindItemByIdentifier(compositeId,true)
            cutter=compositeCutter(item)
        end
        if not cutter then return end
        local source=item.OwnInventory.GetItemAt(0)
        -- Crew Initiative would otherwise try to replace a low battery with an oxygen tank.
        if objective.DebugTag:find('(PreparingGear)',1,true) and source.ConditionPercentage<30 then return end
        current={objective=objective,character=character,item=item,cutter=cutter}
    end)
    G.patch('mining-selection-end','Barotrauma.AIObjective','TryComplete',function(objective)
        if current and current.objective==objective then current=nil end
    end,true)

    -- Crew Initiative checks the plasma cutter tag. Advertise the fueled tool
    -- for this objective call without saving a tag or modifying another plugin.
    G.patch('mining-cutter','Barotrauma.Item','HasTag',function(item,p)
        if current and item==current.item and p['tag'].Value=='plasmacutter' then
            p.PreventExecution=true
            return true
        end
    end,false,{'Barotrauma.Identifier'})
    G.patch('mining-aim','Barotrauma.Character','SetInput',function(character,p)
        if not current or current.character~=character or p['inputType']~=E.InputType.Shoot or not p['held']
            or not character.IsKeyDown(E.InputType.Aim) then return end
        local item=current.item
        if G.isWeapon(item) then
            if not equipTool(character,item) then return end
        elseif not character.HasEquippedItem(item) and
            not character.TryPutItem(item,{E.InvSlotType.RightHand,E.InvSlotType.LeftHand}) then
            return
        end
        aiming[character]={objective=current.objective,item=item,cutter=current.cutter,frame=G.frame}
    end)

    -- The composite tool gates each RepairTool on the saved mode and fuel.
    -- Select a single fueled cutter for mining while retaining native use effects.
    G.patch('mining-composite-mode','Barotrauma.Items.Components.ItemComponent','HasRequiredContainedItems',function(component,p)
        local user=p['user']
        local use=user and aiming[user]
        if not use or component.Name~='RepairTool' or not AI.miningActive(user,use.item,use.objective) then return end
        if U.itemId(use.item)~=compositeId then return end
        if component.Item==use.item then
            p.PreventExecution=true
            return component==use.cutter and compositeCutter(use.item)==component
        end
        if component.StructureFixAmount<0 and component.Item.HasTag('cuttingequipment')
            and compositeCutter(use.item)==use.cutter then
            -- A one-handed composite tool can share a hand pair with a backup cutter.
            p.PreventExecution=true
            return false
        end
    end)
end

return M
