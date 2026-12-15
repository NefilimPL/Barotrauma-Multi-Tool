local U=require('AegisCombat.util')
local C=require('AegisCombat.config')
local A={executing={},activeCombat={}}
function A.combatAllowed(character,item)
    if A.task(character,item)=='combat' then return true end
    local active=A.activeCombat[character]
    return active~=nil and active.Weapon==item and not active.IsCompleted and not active.Abandon
        and active.Enemy~=nil and not active.Enemy.Removed and not active.Enemy.IsDead
end
function A.hasThreat(character)
    local o=A.activeCombat[character]
    return o and not o.IsCompleted and not o.Abandon and o.Enemy and not o.Enemy.Removed and not o.Enemy.IsDead
end
-- Follow only the selected chain. Queued orders never authorize an action.
function A.task(character,item)
    local scoped=A.executing[character]
    if scoped then return scoped.item==item and scoped.task or 'idle' end
    local manager=character.AIController and character.AIController.ObjectiveManager
    local node=manager and manager.CurrentObjective
    local task='idle'
    local depth=0
    while node and depth<24 do
        depth=depth+1
        local id=U.id(node)
        if id=='combat' then
            if node.Weapon~=item or not node.Enemy or node.Enemy.Removed or node.Enemy.IsDead then return 'idle' end
            task='combat'
        elseif id=='mineminerals' and A.miningActive and A.miningActive(character,item,node) then
            task='cut'
        elseif id=='fix leak' then task='weld'
        elseif id=='repair item' then task='repair'
        elseif id=='extinguish fire' then task='extinguish'
        elseif id=='operate item' then
            if node.Component and node.Component.Item~=item then return 'idle' end
            if task=='idle' and node.Component and node.Component.Name=='RepairTool' then
                if node.Component.ExtinguishAmount>0 then task='extinguish'
                elseif node.Component.StructureFixAmount<0 then task='cut'
                elseif node.Component.StructureFixAmount>0 then task='weld' end
            end
            if task=='idle' then return 'idle' end
        elseif id=='contain item' or id=='get item' or id=='go to' then return 'idle' end
        node=node.CurrentSubObjective
    end
    return task
end

function A.install(G,E)
    -- LuaCs exposes the protected setter separately for each concrete objective type.
    local resupplyDescriptor=E.LuaUserData.RegisterType('Barotrauma.AIObjectiveContainItem')
    E.LuaUserData.MakePropertyAccessible(resupplyDescriptor,'IsCompleted')

    local function candidate(character,item)
        local best,score=nil,math.huge
        U.each(U.powerSources(E),function(source)
            if source~=item and (source.HasTag('mobilebattery') or source.HasTag('reactorfuel')) and source.ConditionPercentage>=1 then
                local parent=source.ParentInventory and source.ParentInventory.Owner
                local allowed,depth=true,0
                -- Check the entire ownership chain, including bags in another
                -- person's inventory. Do not drain other tools or reactors.
                while parent and depth<16 do
                    depth=depth+1
                    if E.LuaUserData.IsTargetType(parent,'Barotrauma.Character') then
                        if parent~=character then allowed=false end
                        break
                    elseif E.LuaUserData.IsTargetType(parent,'Barotrauma.Item') then
                        if U.component(parent,'Reactor') or parent.HasTag('weapon') or parent.HasTag('tool') or parent==item then allowed=false end
                        parent=parent.ParentInventory and parent.ParentInventory.Owner
                    else break end
                end
                if allowed and source.HasAccess(character) and not source.Removed then
                    local d=source.WorldPosition-character.WorldPosition
                    local distance=d.LengthSquared()
                    if source.ParentInventory==character.Inventory then distance=-1 end
                    if distance<score and distance<4000*4000 then best,score=source,distance end
                end
            end
        end)
        return best
    end
    local function cancelResupply(s)
        -- Completing our own canceled container child lets its old parent
        -- remove it without abandoning an otherwise valid repair/idle order.
        if s.resupply then s.resupply.IsCompleted=true end
        s.resupply=nil;s.resupplyParent=nil;s.resupplyRoot=nil;s.resupplyDeadline=nil
        s.nextResupply=0
    end
    function A.resupply(character,item,slot,parent,minimum)
        if slot~=0 then return false end
        if not character or not character.IsBot or G.canSpend(item,slot,minimum or 0.000001) or not parent then return false end
        local s=G.state(item)
        local manager=character.AIController.ObjectiveManager
        if s.resupply and not s.resupply.IsCompleted and not s.resupply.Abandon then
            local stale=(s.resupplyRoot or s.resupplyParent)~=(manager.CurrentObjective or parent)
                or (s.resupplyDeadline and G.now>s.resupplyDeadline)
            if stale or (slot==0 and s.resupplySlot==1) then cancelResupply(s)
            else return true end
        end
        if G.now<(s.nextResupply or 0) then return false end
        s.nextResupply=G.now+C.resupplyInterval
        local source=candidate(character,item)
        if not source then return false end
        local objective=E.AIObjectiveContainItem(character,source,U.component(item,'ItemContainer'),manager,1)
        objective.TargetSlot=slot
        objective.ItemCount=1
        objective.RemoveEmpty=false
        local previous=G.source(item,slot)
        if previous then
            -- LuaCs cannot marshal Func<Item,bool> for RemoveExistingPredicate.
            -- Clear only this slot using ordinary inventory movement instead;
            -- the source in the other slot must never be unequipped implicitly.
            if not character.Inventory.TryPutItem(previous.item,character,{E.InvSlotType.Any}) then
                previous.item.Drop(character)
            end
        end
        objective.MoveWholeStack=false
        objective.AllowStealing=false
        local deadline=G.now+C.resupplyTimeout
        objective.AbortCondition=function()
            return item.Removed or character.IsDead or item.ParentInventory~=character.Inventory
                or G.now>deadline or source.Removed
        end
        -- Containment with a specific item does not pathfind to that source.
        -- Fetch it first, keeping exact source identity and the other slot intact.
        if not character.CanInteractWith(source) then
            local fetch=E.AIObjectiveGetItem(character,source,manager,false)
            fetch.AllowStealing=false
            objective.AddSubObjective(fetch,true)
        end
        parent.AddSubObjective(objective,true)
        s.resupply=objective
        s.resupplyParent=parent;s.resupplyRoot=manager.CurrentObjective or parent
        s.resupplySlot=slot;s.resupplyDeadline=deadline
        return true
    end
    local function heldOrOwned(character,tag)
        return character.Inventory and character.Inventory.FindItemByTag(tag,true)
    end
    local function ownedTool(character)
        local inventory=character.Inventory
        if not inventory then return end
        local best=inventory.FindItemByIdentifier(C.identifier,true)
        if not best then return end
        if best.Condition>0 and G.canSpend(best,0,C.toolCost/60) then return best end
        if best.Condition<=0 then best=nil end
        local charged
        U.each(inventory.FindAllItems(nil,true),function(item)
            if not charged and G.isWeapon(item) and item.Condition>0 then
                local powered=G.canSpend(item,0,C.toolCost/60)
                if not best or powered then best,charged=item,powered end
            end
        end)
        return best
    end
    local function equipTool(character,item)
        local slots=E.InvSlotType
        local inventory=character.Inventory
        if inventory.GetItemInLimbSlot(slots.RightHand)==item and inventory.GetItemInLimbSlot(slots.LeftHand)==item then
            return true
        end
        inventory.AttemptToFreeHandsFor(item,false)
        return character.TryPutItem(item,{slots.RightHand+slots.LeftHand})
    end
    require('AegisCombat.mining').install(G,E,A,ownedTool,equipTool)
    local reachOnTool
    -- Leak AI hard-codes a welding-fuel tag in OwnInventory (the first
    -- container). Use its ordinary movement/operation objectives with electric
    -- power instead; hidden fuel probes would never satisfy that check.
    G.patch('ai-electric-welder','Barotrauma.AIObjectiveFixLeak','Act',function(o,p)
        local character=o.character
        local item=ownedTool(character)
        if not item then return end
        if not G.canSpend(item,0,C.toolCost/60) then
            local fallback
            U.each(character.Inventory.FindAllItems(nil,true),function(other)
                if fallback or G.isWeapon(other) or not other.HasTag('weldingequipment') or other.Condition<=0 then return end
                local component=U.component(other,'RepairTool')
                if component and not component.IsEmpty(character) then fallback=other end
            end)
            if not fallback then
                if A.resupply(character,item,0,o,C.toolCost/60) then p.PreventExecution=true end
                return
            end
            item=fallback
        end
        p.PreventExecution=true
        local tool=U.component(item,'RepairTool')
        local electric=G.isWeapon(item)
        if reachOnTool==nil then reachOnTool=E.LuaUserData.HasMember(tool,'CalculateReach') end
        local reach=reachOnTool and tool.CalculateReach(character) or E.AIObjectiveFixLeak.CalculateReach(tool,character)
        local delta=o.Leak.WorldPosition-character.AnimController.AimSourceWorldPos
        local objective
        if delta.LengthSquared()>reach*reach then
            objective=E.AIObjectiveGoTo(o.Leak,character,o.objectiveManager)
            objective.UseDistanceRelativeToAimSourcePos=true
            objective.CloseEnough=reach*.9
        else
            objective=E.AIObjectiveOperateItem(tool,character,o.objectiveManager,E.Identifier.Empty,true,o.Leak)
        end
        objective.AbortCondition=function()
            if item.Removed or o.Leak.Removed or o.Leak.Open<=0 then return true end
            if electric then return not G.powered(item,0) end
            return tool.IsEmpty(character)
        end
        o.AddSubObjective(objective,true)
    end)
    G.patch('ai-fuel-AIObjectiveExtinguishFire','Barotrauma.AIObjectiveExtinguishFire','Act',function(o,p)
        local character=o.character
        local item=heldOrOwned(character,'fireextinguisher')
        if G.isWeapon(item) and not G.canSpend(item,0,C.toolCost/60) then
            A.resupply(character,item,0,o,C.toolCost/60)
            p.PreventExecution=true
        end
    end)
    G.patch('ai-prefer-device-repair','Barotrauma.AIObjectiveRepairItem','Act',function(o)
        local character,target=o.character,o.Item
        if not character.IsBot or character.BothHandsDisabled or not character.CanInteractWith(target) then return end
        local item=ownedTool(character)
        if not item or not G.canSpend(item,0,C.toolCost/60) then return end
        local matches=false
        U.each(target.Repairables,function(repairable)
            if repairable.CurrentFixer and repairable.CurrentFixer~=character then return end
            for requirements in repairable.RequiredItems do
                U.each(requirements,function(required)
                    if not matches and required.MatchesItem(item) then matches=true end
                end)
            end
        end)
        if matches then equipTool(character,item) end
    end)
    G.patch('ai-reload','Barotrauma.AIObjectiveCombat','Reload',function(o,p)
        if not G.isWeapon(o.Weapon) then return end
        p.PreventExecution=true
        if G.canSpend(o.Weapon,0,C.shotCost) then return true end
        A.resupply(o.character,o.Weapon,0,o,C.shotCost)
        return false
    end)
    G.patch('ai-priority','Barotrauma.AIObjectiveCombat','GetWeaponPriority',function(o,p)
        local component=p['weapon']
        if not component or not G.isWeapon(component.Item) then return end
        if o.character.IsBot then
            -- Evaluating a weapon happens inside the real combat action, not
            -- just because a fight order is queued. Keep that objective for
            -- concurrent self-defense while a repair order remains selected.
            A.activeCombat[o.character]=o
        elseif not G.flags(component.Item).damage then
            p.PreventExecution=true
            return 0
        end
    end)
    -- Concurrent combat can execute while a repair order remains selected.
    -- Scope permission to the actual weapon operation, never just the order queue.
    G.patch('ai-combat-enter','Barotrauma.AIObjectiveCombat','UseWeapon',function(o,p)
        if G.isWeapon(o.Weapon) then
            A.activeCombat[o.character]=o
            A.executing[o.character]={item=o.Weapon,task='combat'}
        end
    end)
    G.patch('ai-combat-leave','Barotrauma.AIObjectiveCombat','UseWeapon',function(o,p)
        A.executing[o.character]=nil
    end,true)
    function A.update(s,ctx)
        if not ctx.bot or not ctx.owner or ctx.owner.Removed or ctx.owner.IsDead then return end
        local manager=ctx.owner.AIController.ObjectiveManager
        local parent=manager.CurrentObjective
        if s.resupply and not s.resupply.IsCompleted and
            ((s.resupplyDeadline and G.now>s.resupplyDeadline) or s.resupplyRoot~=parent) then cancelResupply(s) end
        local minimum=A.hasThreat(ctx.owner) and C.shotCost or C.toolCost/60
        if not G.canSpend(s.item,0,minimum) then A.resupply(ctx.owner,s.item,0,parent,minimum)
        end
    end
end
return A
