local Core=require('AegisCombat.core')
local U=require('AegisCombat.util')
local C=Core.config
local M={}
function M.install(G,E)
    G.rings={};G.nextRingID=0
    function G.fire(s,ctx)
        if #G.rings>=C.maxRings then return end
        local direction=G.direction(s.item)
        local muzzle=G.muzzle(s.item)
        -- Never materialize an energy ring on the far side of a closed wall.
        local obstruction=G.cast(U.point(s.item.WorldPosition),muzzle,0,ctx.owner,true)
        if obstruction then muzzle={x=obstruction.x-direction.x*.5,y=obstruction.y-direction.y*.5} end
        local sub=s.item.Submarine
        -- Projectile coordinates are world-space display units. The moving
        -- submarine contributes its simulation velocity at the instant of fire.
        local carrierVelocity=sub and U.point(E.ConvertUnits.ToDisplayUnits(sub.Velocity))
        local ring=Core.ring(muzzle,direction,s.item.Quality,carrierVelocity)
        G.nextRingID=(G.nextRingID%65534)+1
        ring.id=G.nextRingID;ring.owner=ctx.owner;ring.weapon=s.item
        ring.autonomous=ctx.bot or false
        G.rings[#G.rings+1]=ring
        G.recoil(s.item)
        G.event('shot',s,muzzle,ring)
    end
    function G.cancelRings(item)
        for _,ring in ipairs(G.rings) do if ring.weapon==item then ring.alive=false end end
    end
    function G.clearProjectiles() G.rings={} end
    -- One chain per ring, including its ricochets; each victim is visited once.
    function G.tryArc(ring,hit)
        if ring.arcDischarged or not E.Character or math.random()>=C.arcChance then return end
        local origin={x=hit.x+(hit.nx or 0)*.75,y=hit.y+(hit.ny or 0)*.75}
        local visited={}
        local strength=1
        for hop=1,C.arcMaxTargets do
            local nearest,endpoint
            local best=C.arcRadius*C.arcRadius
            U.each(E.Character.CharacterList,function(target)
                if visited[target] or target==ring.owner or target==hit.target or target.Removed or target.IsDead then return end
                local limb=target.AnimController and target.AnimController.MainLimb
                local p=U.point(limb and limb.WorldPosition or target.WorldPosition)
                local dx,dy=p.x-origin.x,p.y-origin.y
                local distance=dx*dx+dy*dy
                if distance<=best and not G.cast(origin,p,0,ring.owner,true) then
                    nearest,endpoint,best=target,p,distance
                end
            end)
            if not nearest then break end
            visited[nearest]=true;ring.arcDischarged=true
            G.shock(nearest,endpoint,ring.owner,C.arcBurn*ring.damageMultiplier*strength,C.arcStun*strength)
            G.event('arc',G.state(ring.weapon),origin,endpoint)
            origin=endpoint;strength=strength*C.arcRetention
        end
    end
    local function castRing(a,b,r)
        -- Native Character.AddDamage enforces the match's friendly-fire
        -- setting. Allied limbs still participate in the raycast.
        local hit=G.cast(a,b,r.radius,r.owner,false,true)
        local shield=G.findShield(a,b,r.owner,r.weapon)
        if shield and (not hit or shield.t<hit.t) then return shield end
        return hit
    end
    local function resolveHit(hit,r)
        if hit.kind=='character' then
            local impulse=C.hitImpulse*r.damageMultiplier
            G.damage(hit.target,hit,r.owner,C.burnDamage*r.damageMultiplier,C.bluntDamage*r.damageMultiplier,
                C.hitStun*r.damageMultiplier,
                {x=r.dx*impulse,y=r.dy*impulse})
            G.event('hit',G.state(r.weapon),hit)
            G.tryArc(r,hit)
        elseif hit.kind=='shield' then
            local blocked=G.blockShield(hit.state,Core.bulletCost(30*r.damageMultiplier),hit)
            -- Insufficient shield energy lets this ring continue from the contact.
            if not blocked then
                r.alive=true;r.x=r.x+r.dx*.05;r.y=r.y+r.dy*.05
            end
        elseif hit.kind=='wall' then
            G.event(r.alive and 'bounce' or 'wallhit',G.state(r.weapon),hit)
            G.tryArc(r,hit)
        end
    end
    function G.updateRings(dt)
        for i=#G.rings,1,-1 do
            local ring=G.rings[i]
            if ring.weapon.Removed or (not ring.autonomous and not G.damageEnabled(ring.weapon)) then ring.alive=false end
            Core.advanceRing(ring,dt,castRing,resolveHit)
            if not ring.alive then table.remove(G.rings,i) end
        end
    end
end
return M
