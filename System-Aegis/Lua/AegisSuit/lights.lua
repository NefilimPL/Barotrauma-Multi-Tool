local C=require('AegisSuit.config')
local M={}
function M.install(G,E)
    E.LuaUserData.RegisterType('Barotrauma.Lights.LightSource')
    local Source=E.LuaUserData.CreateStatic('Barotrauma.Lights.LightSource',true)
    local function move(light,owner,point)
        local sub=owner.Submarine
        light.ParentSub=sub
        local p=E.Vector2(point.x,point.y)
        light.Position=sub and p-sub.Position or p
    end
    local function updateHelmet(light,owner)
        local head,rotation,facing=G.attachment(owner,8,48)
        local anim=owner.AnimController
        local limb=anim and anim.GetLimb and anim.GetLimb(E.LimbType.Head)
        local angle=limb and limb.body and limb.body.Rotation or rotation or 0
        local direction=angle+((facing or 1)<0 and -math.pi or 0)
        if limb and limb.WorldPosition then
            local point=limb.WorldPosition
            head={x=point.X+math.cos(direction)*10-math.sin(angle)*5,
                y=point.Y+math.sin(direction)*10+math.cos(angle)*5}
        end
        move(light,owner,head)
        light.Rotation=direction
    end
    function G.removeLights(s)
        if not s or not s.lights then return end
        s.lights.helmet.Remove();s.lights.tool.Remove();s.lights=nil
    end
    function G.updateLights(s,newShot)
        local owner=s.owner or (G.owner and G.owner(s.item))
        if not owner then G.removeLights(s);return end
        if not s.lights then
            local template=s.item.Prefab.ConfigElement.GetChildElement('LightComponent')
            local helmet=Source(template)
            helmet.Range=550;helmet.Color=E.Color(225,237,255,175)
            s.lights={helmet=helmet,
                tool=Source(E.Vector2(0,0),120,E.Color(185,220,255,110),nil)}
        end
        local lights=s.lights
        local powered=G.energy(s.item)>0
        -- Disable dark lights while retaining their valid native shadow volumes.
        if powered then updateHelmet(lights.helmet,owner) end
        lights.helmet.Enabled=powered
        local flash=s.lastPulse and G.now-(s.shotTime or -100)<C.pulseDuration
        local target=s.target
        local repairing=s.active and target and (target.kind=='repair' or target.kind=='weld')
        local toolActive=powered and s.hasArm==true and (flash or repairing)
        local shot=newShot and flash
        if not toolActive then
            lights.tool.Enabled=false
            if not shot then return end
        end
        local contact=repairing and target.point
        local pose
        if shot or not contact then pose=G.toolPose(owner,s,true,flash and s.lastPulse or nil) end
        if shot then
            local particle=s.ballisticShot and 'aegisgaussmuzzle' or 'aegispulsemuzzle'
            E.Game.ParticleManager.CreateParticle(particle,E.Vector2(pose.muzzle.x,pose.muzzle.y),E.Vector2.Zero,-pose.angle)
        end
        if toolActive then
            move(lights.tool,owner,contact or pose.muzzle)
            lights.tool.Range=flash and 300 or 120
            lights.tool.Color=flash and (s.ballisticShot and E.Color(255,202,128,200) or E.Color(255,60,65,230))
                or E.Color(60,175,255,210)
            lights.tool.Enabled=true
        end
    end
end
return M
