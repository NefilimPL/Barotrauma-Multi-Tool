local Core=require('AegisCombat.core')
local C=Core.config
local U=require('AegisCombat.util')
local AI=require('AegisCombat.ai')
local Module={}
function Module.new(E)
    E=E or _G
    local G={states={},now=0,frame=0,patches={},env=E}
    function G.isWeapon(item)
        if not item or item.Removed then return false end
        local state=G.states[item]
        return (state and state.runtimeReady) or U.itemId(item)==C.identifier
    end
    function G.state(item)
        local s=G.states[item]
        if not s then
            s={item=item,mode='idle',brokenUntil=0,nextShot=0,contactTimes={},lastUseFrame=-100,lastToolFrame=-100}
            G.states[item]=s
        end
        return s
    end
    function G.damageEnabled(item)
        local state=G.states[item]
        local permission
        if state and state.runtimeReady then permission=state.permission
        else permission=U.component(item,'LightComponent') end
        return permission and permission.IsOn or false
    end
    function G.flags(item)
        local state=G.states[item]
        local cutter,ext
        if state and state.runtimeReady then cutter,ext=state.cutter,state.extinguisher
        else cutter,ext=U.component(item,'Pump'),U.component(item,'Controller') end
        return {cutter=cutter and cutter.IsOn or false,extinguisher=ext and ext.State or false,damage=G.damageEnabled(item)}
    end
    function G.source(item,slot)
        local source=item.OwnInventory and item.OwnInventory.GetItemAt(slot)
        if not source or source.Removed or source.MaxCondition<=0 then return nil end
        if not source.HasTag('mobilebattery') and not source.HasTag('reactorfuel') then return nil end
        return {item=source,condition=source.Condition/source.MaxCondition*100,
            multiplier=source.HasTag('reactorfuel') and C.rodMultiplier or 1}
    end
    function G.powered(item,slot) local source=G.source(item,slot);return source~=nil and source.condition>0 end
    function G.canSpend(item,slot,cost)
        local source=G.source(item,slot)
        return source~=nil and source.condition>0 and source.condition+1e-7>=cost*source.multiplier
    end
    function G.spend(item,slot,cost)
        local source=G.source(item,slot)
        if not Core.spend(source,cost) then return false end
        source.item.Condition=source.condition*source.item.MaxCondition/100
        return true
    end
    function G.shieldDebit(item,cost)
        if G.shieldCharges(item)<1 then return false,true end
        local source=G.source(item,0)
        local blocked,broken=Core.shieldHit(source,cost)
        if source then source.item.Condition=source.condition*source.item.MaxCondition/100 end
        if blocked then G.consumeShieldCharge(item) end
        return blocked,broken or G.shieldCharges(item)==0
    end
    function G.owner(item)
        local inventory=item.ParentInventory
        local owner=inventory and inventory.Owner
        return owner and E.LuaUserData.IsTargetType(owner,'Barotrauma.Character') and owner or nil
    end
    function G.context(item,character,passive)
        local ctx=passive and {damage=G.damageEnabled(item)} or G.flags(item)
        local owner=character or G.owner(item)
        ctx.owner=owner
        ctx.bot=owner and owner.IsBot or false
        ctx.valid=false
        -- The passive update has already checked the live holder and both hand slots.
        local available=passive or (owner and not owner.Removed and not owner.IsDead and not owner.IsUnconscious)
        if available and item.Condition>0 then
            ctx.aim=owner.IsKeyDown(E.InputType.Aim)
            if passive then
                ctx.valid=true
            else
                local inv=owner.Inventory
                ctx.valid=inv and inv.GetItemInLimbSlot(E.InvSlotType.RightHand)==item
                    and inv.GetItemInLimbSlot(E.InvSlotType.LeftHand)==item or false
                ctx.repairing=false
                local selected=owner.SelectedItem
                if selected then
                    U.each(selected.Repairables,function(r) if r.CurrentFixer==owner then ctx.repairing=true end end)
                end
                ctx.task=ctx.bot and AI.task(owner,item) or nil
            end
            if ctx.bot then ctx.damage=AI.combatAllowed(owner,item) end
        end
        if not passive then ctx.mode=Core.mode(ctx) end
        return ctx
    end
    function G.transition(s,ctx,passive)
        if s.owner~=ctx.owner or (not passive and s.mode~=ctx.mode) then s.chargeStarted=nil end
        if s.owner~=ctx.owner then
            s.shield=nil;s.contactTimes={}
            if s.resupply then s.resupply.Abandon=true;s.resupply=nil end
        end
        if s.damage and not ctx.damage then
            s.chargeStarted=nil;s.shield=nil
            if G.cancelRings and not ctx.bot then G.cancelRings(s.item) end
        end
        s.owner,s.damage=ctx.owner,ctx.damage
        if not passive then s.mode=ctx.mode end
    end
    function G.use(component,character,dt)
        local item=component.Item
        local s,ctx=G.state(item),G.context(item,character)
        G.transition(s,ctx,true)
        if not ctx.valid or not ctx.aim then s.chargeStarted=nil;return false end
        if component.Name:lower()=='rangedweapon' then
            if ctx.mode~='combat' or not ctx.damage or not G.canSpend(item,0,C.shotCost) then return false end
            s.lastCombatIntentFrame=G.frame
            if not G.claimAction(s,ctx.mode) then return false end
            G.transition(s,ctx)
            s.lastUseFrame=G.frame
            if G.now<s.nextShot then return false end
            if not s.chargeStarted then
                s.chargeStarted=G.now
                if G.event then G.event('charge',s,G.muzzle and G.muzzle(item) or item.WorldPosition) end
                return false
            end
            if G.now-s.chargeStarted<C.chargeTime then return false end
            if G.rings and #G.rings>=C.maxRings then return false end
            if G.fire and G.spend(item,0,C.shotCost) then
                s.nextShot=G.now+C.reloadTime;s.chargeStarted=nil
                G.fire(s,ctx)
                return true
            end
            return false
        end
        local chosen=G.toolComponent(item,ctx.mode)
        if not chosen or s.lastToolFrame==G.frame then return false end
        if component~=chosen then
            -- Native fire/leak objectives request the first RepairTool. Redirect
            -- to the selected one once; Item.Use also enumerates all components.
            if ctx.bot and component==G.toolComponent(item,'weld') then chosen.Use(dt,character) end
            return false
        end
        if not G.claimAction(s,ctx.mode) then return false end
        G.transition(s,ctx)
        if not G.spend(item,0,C.toolCost*math.min(dt or 1/60,.1)) then return false end
        s.lastToolFrame=G.frame
        return true
    end
    function G.claimAction(s,mode)
        if s.actionFrame==G.frame and s.actionMode~=mode then return false end
        s.actionFrame=G.frame;s.actionMode=mode
        return true
    end
    function G.toolComponent(item,mode)
        local index=mode=='weld' and 1 or mode=='cut' and 2 or mode=='extinguish' and 3 or nil
        if not index then return end
        local state=G.states[item]
        if state and state.runtimeReady then return state.tools[index] end
        return U.component(item,'RepairTool',index)
    end
    function G.patch(name,class,method,fn,after,types)
        local phase=after and E.Hook.HookMethodType.After or E.Hook.HookMethodType.Before
        U.patch(E,G.patches,'aegis.combat.'..name,class,method,fn,phase,types)
    end
    function G.cleanup()
        if G.restoreItemDrawScales then G.restoreItemDrawScales() end
        G.states={}
        AI.executing={}
        AI.activeCombat={}
        if G.clearProjectiles then G.clearProjectiles() end
        if G.clearShieldTracking then G.clearShieldTracking() end
        if G.clearVisuals then G.clearVisuals() end
    end
    function G.dispose()
        U.clearPatches(E,G.patches)
        G.cleanup()
        if G.disposeDiagnostics then G.disposeDiagnostics() end
        if E.Hook and E.Hook.Remove then
            E.Hook.Remove('think','aegis.combat.update')
            E.Hook.Remove('roundEnd','aegis.combat.reset')
            E.Hook.Remove('draw','aegis.combat.draw')
        end
    end
    require('AegisCombat.shield_module').install(G,E)
    return G
end
return Module
