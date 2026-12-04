local C=require('AegisVacuum.config')
local Core=require('AegisVacuum.core')
local U=require('AegisCombat.util')
local M={}
function M.install(G,E,root)
    local gui=type(E.GUI)=='table' and E.GUI.GUI or E.GUI
    local sort=E.LuaUserData.CreateEnumTable('Microsoft.Xna.Framework.Graphics.SpriteSortMode')
    E.LuaUserData.RegisterType('Microsoft.Xna.Framework.Graphics.BlendState')
    local blend=E.LuaUserData.CreateStatic('Microsoft.Xna.Framework.Graphics.BlendState')
    local backpack=E.Sprite(root..'/Assets/AegisVacuum/backpack.png',E.Vector2(.5,.5))
    local packFrame=E.ItemPrefab.Prefabs[C.pack].Sprite.SourceRect
    backpack.SourceRect=packFrame
    backpack.Origin=E.Vector2(packFrame.Width/2,packFrame.Height/2)
    local stream
    local effects={}
    function G.onTransfer(id,point) effects[#effects+1]={id=id,x=point.x,y=point.y,age=0} end
    function G.updateVisuals(dt)
        for i=#effects,1,-1 do effects[i].age=effects[i].age+dt;if effects[i].age>.4 then table.remove(effects,i) end end
    end
    local function screen(cam,p) return cam.WorldToScreen(E.Vector2(p.x,p.y)) end
    local function line(batch,cam,a,b,color,width)
        gui.DrawLine(batch,screen(cam,a),screen(cam,b),color,0,width*cam.Zoom)
    end
    local function draw(batch,cam)
        for item,state in pairs(G.states) do
            local ctx=G.context(item)
            if ctx.valid then
                local torso
                U.each(ctx.owner.AnimController.Limbs,function(limb)
                    if limb.type==E.LimbType.Torso and not limb.IsSevered then torso=limb end
                end)
                if torso and torso.body and item.body then
                    torso.body.UpdateDrawPosition();item.body.UpdateDrawPosition()
                    local pos=torso.body.DrawPosition
                    local facing=torso.body.Dir<0 and -1 or 1
                    local angle=-torso.body.DrawRotation
                    local mount={x=pos.X-facing*16*math.cos(angle),y=pos.Y+facing*16*math.sin(angle)-3}
                    -- Equipped packs use their native Wearable sprite, including without the nozzle.
                    if ctx.owner.Inventory.GetItemInLimbSlot(E.InvSlotType.Bag)~=ctx.pack then
                        local rect=backpack.SourceRect
                        local sx,sy=1199*.041/rect.Width,1312*.041/rect.Height
                        backpack.Draw(batch,screen(cam,mount),E.Color.White,backpack.Origin,angle,
                            E.Vector2(sx*facing*cam.Zoom,sy*cam.Zoom))
                    end
                    local rear=U.point(item.body.DrawPosition)
                    local origin=G.muzzle(item)
                    local mid={x=(mount.x+rear.x)*.5,y=math.min(mount.y,rear.y)-22}
                    local previous=mount
                    for n=1,12 do
                        local t=n/12
                        local p={x=(1-t)^2*mount.x+2*(1-t)*t*mid.x+t*t*rear.x,
                            y=(1-t)^2*mount.y+2*(1-t)*t*mid.y+t*t*rear.y}
                        line(batch,cam,previous,p,E.Color(18,24,29,255),4)
                        line(batch,cam,previous,p,E.Color(67,83,89,255),1)
                        previous=p
                    end
                    local active=G.suctionActive(item,state)
                    if active then
                        if not stream then stream=E.Sprite(root..'/Assets/AegisVacuum/suction.png',E.Vector2(1,.5)) end
                        local direction,rotation=G.direction(item)
                        -- Sheet points left-to-right; rotate its inlet to face the nozzle.
                        local frame,fraction=Core.animation(G.now)
                        for layer=0,1 do
                            local f=(frame+layer)%16
                            local col,row=f%4,math.floor(f/4)
                            stream.SourceRect=E.Rectangle(col*182,row*136,182,136)
                            stream.Origin=E.Vector2(182,68)
                            local weight=layer==0 and (1-fraction) or fraction
                            stream.Draw(batch,screen(cam,origin),E.Color(150,240,255,math.floor(78*weight)),stream.Origin,-rotation+math.pi,
                                E.Vector2(C.range/182*cam.Zoom,.35*(271/136)*cam.Zoom))
                        end
                        -- Continuous world-space streaks travel inward independently of sheet frames.
                        for n=1,18 do
                            local flow=Core.flow(G.now,n)
                            local function point(distance)
                                local lateral=flow.side*distance+math.sin(G.now*3+n)*distance*.018
                                return {x=origin.x+direction.x*distance-direction.y*lateral,
                                    y=origin.y+direction.y*distance+direction.x*lateral}
                            end
                            line(batch,cam,point(flow.distance),point(math.min(C.range,flow.distance+12)),
                                E.Color(161,224,231,math.floor(flow.alpha*95)),1)
                        end
                    end
                end
            end
        end
        for _,effect in ipairs(effects) do
            local item=E.Entity.FindEntityByID(effect.id)
            if item and not item.Removed then
                local endPoint=G.muzzle(item)
                local t=effect.age/.4
                local p={x=effect.x+(endPoint.x-effect.x)*t*t,y=effect.y+(endPoint.y-effect.y)*t*t}
                local color=E.Color(120,240,255,math.floor(220*(1-t)))
                line(batch,cam,{x=p.x-3,y=p.y}, {x=p.x+3,y=p.y},color,2)
                line(batch,cam,{x=p.x,y=p.y-3}, {x=p.x,y=p.y+3},color,2)
            end
        end
    end
    G.draw=draw
    function G.clearEffects() effects={} end
    G.patch('draw','Barotrauma.GameScreen','DrawMap',function(screenObj,p)
        if G.visualError or (not next(G.states) and #effects==0) then return end
        local batch=p['spriteBatch']
        batch.Begin(sort.Deferred,blend.NonPremultiplied)
        local ok,err=pcall(draw,batch,screenObj.Cam)
        batch.End()
        if not ok then G.visualError=tostring(err);E.printerror('[Aegis Vacuum] Render: '..tostring(err)) end
    end,true)
    function G.disposeVisuals() backpack.Remove();if stream then stream.Remove() end;effects={} end
end
return M
