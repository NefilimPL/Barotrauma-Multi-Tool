local U=require('AegisCombat.util')
local C=require('AegisCombat.config')
local AI=require('AegisCombat.ai')
local M={}
function M.install(G,E)
    local both=E.LuaUserData.CreateEnumTable('Barotrauma.Items.Components.RepairTool+UseEnvironment').Both
    -- HoldItem resets body dynamics every frame, cancelling physical recoil.
    -- Offset its aimed pose so the native weapon and hands show the shot pulse.
    G.patch('recoil-pose','Barotrauma.AnimController','HoldItem',function(_,p)
        local s=G.states[p['item']]
        if not p['aim'] or not s or not s.recoilStarted then return end
        local age=G.now-s.recoilStarted
        if age<0 or age>=C.recoilDuration then return end
        local kick=math.min(age/.025,1)*(1-age/C.recoilDuration)^2
        local pos=p['itemPos']
        -- HoldItem takes simulation units and radians; Holdable properties use
        -- display units and degrees. Change only these call arguments.
        p['itemPos']=E.Vector2(pos.X-C.recoilDistance*kick/100,pos.Y)
        p['itemAngleRelativeToHoldAngle']=E.Single((p['itemAngleRelativeToHoldAngle'] or 0)+C.recoilAngle*kick)
    end)
    local function activate(item)
        local state=G.state(item)
        if state.runtimeReady then return end
        state.tools={}
        U.each(item.Components,function(c)
            local name=c.Name:lower()
            if name=='repairtool' then
                state.tools[#state.tools+1]=c
                c.UsableIn=both;c.CharacterUsable=true
            elseif name=='lightcomponent' then
                if not state.permission then state.permission=c
                elseif not state.lamp then state.lamp=c end
            elseif name=='pump' then state.cutter=c
            elseif name=='controller' then state.extinguisher=c
            elseif name=='rangedweapon' then state.ranged=c end
        end)
        state.runtimeReady=true
    end
    G.patch('ranged-use','Barotrauma.Items.Components.RangedWeapon','Use',function(component,p)
        if not G.isWeapon(component.Item) then return end
        p.PreventExecution=true
        if G.authoritative then return G.use(component,p['character'],p['deltaTime']) end
        return false
    end)
    G.patch('tool-use','Barotrauma.Items.Components.RepairTool','Use',function(component,p)
        if not G.isWeapon(component.Item) then return end
        if G.authoritative then
            if not G.use(component,p['character'],p['deltaTime']) then p.PreventExecution=true;return false end
        else
            local ctx=G.context(component.Item,p['character'])
            if not ctx.valid or not ctx.aim or component~=G.toolComponent(component.Item,ctx.mode) then
                p.PreventExecution=true;return false
            end
        end
    end)
    G.patch('empty','Barotrauma.Items.Components.ItemComponent','IsEmpty',function(component,p)
        if G.isWeapon(component.Item) and (component.Name:lower()=='rangedweapon' or component.Name:lower()=='repairtool') then
            p.PreventExecution=true
            if component.Name:lower()=='rangedweapon' then return not G.canSpend(component.Item,0,C.shotCost) end
            return not G.powered(component.Item,0)
        end
    end)
    G.patch('contained','Barotrauma.Items.Components.ItemComponent','HasRequiredContainedItems',function(component,p)
        if G.isWeapon(component.Item) and (component.Name:lower()=='rangedweapon' or component.Name:lower()=='repairtool') then
            p.PreventExecution=true;return G.powered(component.Item,0)
        end
    end)
    local repairableDescriptor=E.LuaUserData.RegisterType('Barotrauma.Items.Components.Repairable')
    E.LuaUserData.MakeFieldAccessible(repairableDescriptor,'currentRepairItem')
    if G.authoritative then
        G.patch('device-repair','Barotrauma.Items.Components.Repairable','Update',function(repairable,p)
            local item=repairable.currentRepairItem
            local character=repairable.CurrentFixer
            if not character or not G.isWeapon(item) then return end
            local ctx=G.context(item,character)
            local s=G.state(item)
            if character.IsBot and (s.lastCombatIntentFrame or -100)>=G.frame-1 then
                repairable.StopRepairing(character);return
            end
            if not ctx.valid or ctx.mode~='repair' or not G.powered(item,0) or not G.claimAction(s,'repair') then
                repairable.StopRepairing(character);return
            end
            if s.lastRepairFrame~=G.frame then
                if not G.spend(item,0,C.toolCost*math.min(p['deltaTime'],.1)) then repairable.StopRepairing(character);return end
                s.lastRepairFrame=G.frame
            end
            G.transition(s,ctx)
        end)
        AI.install(G,E)
    end
    local scanAt=0
    function G.update(dt)
        if G.restoreItemDrawScales then G.restoreItemDrawScales() end
        G.now=G.now+dt;G.frame=G.frame+1
        if G.now>=scanAt then
            scanAt=G.now+.5
            U.each(E.Util.GetItemsById(C.identifier),function(item) if G.isWeapon(item) then activate(item) end end)
            if G.pruneShieldTracking then G.pruneShieldTracking() end
        end
        for item,s in pairs(G.states) do
            if item.Removed then
                if s.resupply then s.resupply.Abandon=true end
                G.states[item]=nil
            else
                if not s.runtimeReady then activate(item) end
                local owner=G.owner(item)
                local available=owner and not owner.Removed and not owner.IsDead and not owner.IsUnconscious
                local inv=available and owner.Inventory
                local held=inv and inv.GetItemInLimbSlot(E.InvSlotType.RightHand)==item
                    and inv.GetItemInLimbSlot(E.InvSlotType.LeftHand)==item
                local ctx
                if held then ctx=G.context(item,owner,true)
                else
                    local bot=owner and owner.IsBot or false
                    local damage
                    if bot and available then damage=AI.combatAllowed(owner,item)
                    else damage=G.damageEnabled(item) end
                    ctx={owner=owner,valid=false,aim=false,bot=bot,damage=damage}
                end
                G.transition(s,ctx,true)
                if not ctx.valid or not ctx.aim or s.lastUseFrame<G.frame-2 then s.chargeStarted=nil end
                local light=s.lamp
                local lit=ctx.valid and ctx.aim and G.powered(item,0)
                if G.authoritative and lit then lit=G.spend(item,0,C.lightCost*dt) end
                if light then
                    s.lampLit=lit
                    if light.IsOn~=lit then light.IsOn=lit end
                    if light.IsActive~=lit then light.IsActive=lit end
                end
                if G.authoritative then
                    G.updateShield(s,ctx,dt)
                    AI.update(s,ctx)
                end
            end
        end
        if G.authoritative then G.updateRings(dt);G.sendSnapshot() end
        if G.updateVisuals then G.updateVisuals(dt) end
    end
    E.Hook.Add('think','aegis.combat.update',function() G.update(1/60) end)
    E.Hook.Add('roundEnd','aegis.combat.reset',function()
        G.cleanup();if G.clearShieldTracking then G.clearShieldTracking() end
        if G.clearVisuals then G.clearVisuals() end
    end)
end
return M
