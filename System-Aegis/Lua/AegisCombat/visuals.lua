local U=require('AegisCombat.util')
local C=require('AegisCombat.config')
local Core=require('AegisCombat.core')
local RenderBatch=require('AegisCombat.render_batch')
local M={}
function M.install(G,E,root)
    -- Current LuaCs exposes GUI drawing under GUI.GUI. Sprite.Draw supplies
    -- SpriteEffects.None by default; the optional global enum may be absent.
    local gui=type(E.GUI)=='table' and E.GUI.GUI or E.GUI
    local sortMode=E.LuaUserData.CreateEnumTable('Microsoft.Xna.Framework.Graphics.SpriteSortMode')
    E.LuaUserData.RegisterType('Microsoft.Xna.Framework.Graphics.BlendState')
    local blend=E.LuaUserData.CreateStatic('Microsoft.Xna.Framework.Graphics.BlendState')
    local assets={}
    local project,cameraRotation
    function G.updateFlashlights()
        for item,state in pairs(G.states) do
            local lamp=state.lamp
            if state.lampLit and lamp.IsOn and lamp.IsActive and not item.Removed then
                local body,light=item.body,lamp.Light
                if body and light then
                    body.UpdateDrawPosition()
                    local angle,flipped=body.DrawRotation,body.Dir<0
                    local offset,scale=lamp.LightOffset,item.Scale
                    local x,y=offset.X*scale*(flipped and -1 or 1),offset.Y*scale
                    local cosine,sine=math.cos(angle),math.sin(angle)
                    light.ParentBody=body
                    light.OffsetFromBody=E.Vector2(x*cosine-y*sine,x*sine+y*cosine)
                    light.Rotation=angle+(flipped and -math.pi or 0)
                end
            end
        end
    end
    -- The native light component rotates its offset by the editor rotation,
    -- while a held weapon turns its physics body. Correct the mount immediately
    -- before the light map consumes it, using the same interpolated pose.
    G.patch('flashlight-origin','Barotrauma.Lights.LightManager','RenderLightMap',G.updateFlashlights)
    local effects={}
    local impacts={hit=true,shieldhit=true,bounce=true,wallhit=true}
    local effectLifetime={shot=.16,charge=C.chargeTime,arc=.22}
    local function predictWall(a,b,ring)
        return G.cast(a,b,ring.radius,nil,true)
    end
    local function freshRings(remote,seconds)
        return G.now-(remote.ringsReceived or remote.received or -100)<seconds
    end
    local electricity,particleManager
    local function emitNativeArc(point,endpoint)
        local dx,dy=endpoint.x-point.x,endpoint.y-point.y
        local length=math.sqrt(dx*dx+dy*dy)
        if length<.01 then return end
        if not electricity then
            E.LuaUserData.RegisterType('Barotrauma.SpriteSheet')
            E.LuaUserData.RegisterType('Barotrauma.GameMain')
            local sheet=E.LuaUserData.CreateStatic('Barotrauma.SpriteSheet')
            electricity=sheet('Content/Lights/Electricity.png',4,4,E.Vector2(.5,0))
            particleManager=E.LuaUserData.CreateStatic('Barotrauma.GameMain').ParticleManager
        end
        local function spark(x,y)
            local particle=particleManager.CreateParticle('ElectricShock',E.Vector2(x,y),E.Vector2(0,0))
            if particle then particle.Size=particle.Size*.3 end
        end
        -- Same native particles and spacing as ElectricalDischarger, with a
        -- final spark at the contacted character. Emit once per network event.
        for distance=0,length,50 do spark(point.x+dx*distance/length,point.y+dy*distance/length) end
        spark(endpoint.x,endpoint.y)
    end
    function G.onEffect(kind,point,angle,id,endpoint)
        if impacts[kind] then
            local count,oldest=0,nil
            for i=#effects,1,-1 do
                local e=effects[i]
                if impacts[e.kind] then count=count+1;oldest=i end
                if e.kind==kind and e.id==id and e.age<.04
                    and (e.x-point.x)^2+(e.y-point.y)^2<24^2 then return end
            end
            -- A burst may contain many real pellet contacts. Keep simulation and
            -- networking intact while bounding their purely visual overlap.
            if count>=24 then table.remove(effects,oldest) end
        end
        if G.playCombatSound then G.playCombatSound(kind,point) end
        if kind=='arc' and endpoint then emitNativeArc(point,endpoint) end
        effects[#effects+1]={kind=kind,x=point.x,y=point.y,angle=angle,age=0,id=id,endpoint=endpoint}
        if #effects>256 then table.remove(effects,1) end
    end
    function G.updateVisuals(dt)
        if not G.authoritative and freshRings(G.remote,.3) then
            for _,ring in ipairs(G.remote.rings) do
                Core.advanceRing(ring,dt,predictWall)
            end
        end
        for i=#effects,1,-1 do
            local effect=effects[i]
            effect.age=effect.age+dt
            if effect.age>=(effectLifetime[effect.kind] or .65) then
                table.remove(effects,i)
            elseif effect.kind=='charge' then
                for item in pairs(G.states or {}) do
                    if item.ID==effect.id and not item.Removed then
                        local p=G.muzzle(item)
                        effect.x,effect.y=p.x,p.y
                        local _,angle=G.direction(item);effect.angle=angle
                        break
                    end
                end
            end
        end
    end
    local function frame(sprite,index)
        index=math.max(0,math.min(15,index))
        local column,row=index%4,math.floor(index/4)
        local w,h=156,156
        local x,y=column*w,row*h
        sprite.SourceRect=E.Rectangle(x,y,w,h)
        return E.Vector2(w/2,h/2)
    end
    local function drawSheet(batch,cam,name,index,point,angle,sx,sy,alpha,first,last)
        local sprite=assets[name]
        if not sprite then
            sprite=E.Sprite(root..'/Assets/AegisCombat/'..name..'.png',E.Vector2(.5,.5))
            assets[name]=sprite
        end
        local origin=frame(sprite,index)
        if first and (first>0 or last<1) then
            local rect=sprite.SourceRect
            local top,bottom=math.floor(rect.Height*first),math.floor(rect.Height*last)
            sprite.SourceRect=E.Rectangle(rect.X,rect.Y+top,rect.Width,bottom-top)
            -- Keep each cropped band registered to the same full-frame pivot.
            origin=E.Vector2(rect.Width/2,rect.Height/2-top)
        end
        local screen=project(cam,point.x,point.y)
        sprite.Draw(batch,screen,E.Color(255,255,255,math.floor(255*(alpha or 1))),origin,-angle,
            E.Vector2(sx*cam.Zoom*(1254/624),sy*cam.Zoom*(1254/624)))
    end
    -- Generated by tools/generate_combat_effects.py. Cache the managed rectangles
    -- and pivots so each animation layer costs one sprite draw.
    local ringFrames={width=80,height=80,top=0,columns=8,pivotX=40,pivotY=40,rects={}}
    local flashFrames={width=128,height=128,top=320,columns=8,pivotX=64,pivotY=64,rects={}}
    local sparkFrames={width=144,height=200,top=576,columns=7,pivotX=38,pivotY=100,rects={}}
    local effectAtlas,white
    local function drawEffectFrame(batch,frames,index,position,rotation,scaleX,scaleY)
        if not effectAtlas then
            effectAtlas=E.Sprite(root..'/Assets/AegisCombat/projectile-effects.png',E.Vector2(.5,.5))
            white=E.Color(255,255,255,255)
        end
        local rect=frames.rects[index]
        if not rect then
            rect=E.Rectangle(index%frames.columns*frames.width,
                frames.top+math.floor(index/frames.columns)*frames.height,frames.width,frames.height)
            frames.rects[index]=rect
        end
        if not frames.origin then frames.origin=E.Vector2(frames.pivotX,frames.pivotY) end
        effectAtlas.SourceRect=rect
        effectAtlas.Draw(batch,position,white,frames.origin,rotation,E.Vector2(scaleX,scaleY))
    end
    local function circle(batch,cam,x,y,angle,radius,color,width,phase,span,squash)
        local previous=nil
        local cosine,sine=math.cos(angle),math.sin(angle)
        local zoom=cam.Zoom
        local thickness=math.max(1,math.floor(width*zoom+.5))
        phase,span,squash=phase or 0,span or math.pi*2,squash or .45
        -- Bound the chord error on the longest screen-space axis to a quarter
        -- pixel at ordinary zoom, with the original 24 segments as the cap.
        local screenRadius=math.max(.25,radius*zoom)
        local maxStep=math.min(math.pi/4,2*math.acos(1-.25/screenRadius))
        local segments=math.min(24,math.ceil(span/maxStep))
        local widthRadius=radius*squash
        for i=0,segments do
            local a=phase+i*span/segments
            local ux,uy=math.cos(a)*widthRadius,math.sin(a)*radius
            local p=project(cam,x+ux*cosine-uy*sine,y+ux*sine+uy*cosine)
            if previous then gui.DrawLine(batch,previous,p,color,0,thickness) end
            previous=p
        end
    end
    local trailGlow,trailCore={},{}
    local function drawRing(batch,cam,r)
        local age=r.age or 0
        local phase=age*24+(r.id or 0)*1.7
        local radius=(r.radius+2)*(1+.1*math.sin(phase*.7))
        local squash=.45+.12*math.sin(phase*.45)
        local zoom=cam.Zoom
        local trail=r.trail
        if trail then
            local lastPoint,lastIndex
            local thick=math.max(1,math.floor(5*zoom+.5))
            local thin=math.max(1,math.floor(zoom+.5))
            for i=2,#trail do
                local a,b=trail[i-1],trail[i]
                local fade=1-(age-b.age)/C.trailLifetime
                if fade>0 then
                    local start=lastIndex==i-1 and lastPoint or project(cam,a.x,a.y)
                    local point=project(cam,b.x,b.y)
                    -- Prediction can retain a trail sample newer than the corrected age.
                    local glow,core=math.min(35,math.floor(35*fade)),math.min(90,math.floor(90*fade))
                    if not trailGlow[glow] then trailGlow[glow]=E.Color(20,140,255,glow) end
                    if not trailCore[core] then trailCore[core]=E.Color(90,235,255,core) end
                    gui.DrawLine(batch,start,point,trailGlow[glow],0,thick)
                    gui.DrawLine(batch,start,point,trailCore[core],0,thin)
                    lastPoint,lastIndex=point,i
                end
            end
        end
        local index=math.floor(phase*(32/(2*math.pi))+.5)%32
        local scale=radius*zoom/(11*2)
        drawEffectFrame(batch,ringFrames,index,project(cam,r.x,r.y),
            cameraRotation-Core.angle(r.dx,r.dy),scale*squash/.45,scale)
    end
    local function impactSparks(batch,cam,e)
        local t=e.age
        if t>=.34 then return end
        local index=math.floor(t*(15/.34)+.5)
        local zoom=cam.Zoom
        drawEffectFrame(batch,flashFrames,index,project(cam,e.x,e.y),cameraRotation,zoom/1.5,zoom/1.5)
        drawEffectFrame(batch,sparkFrames,index,project(cam,e.x,e.y-t*t*40),cameraRotation-e.angle,zoom,zoom)
    end
    local function drawArc(batch,cam,e)
        if not electricity or not e.endpoint or e.age>.22 then return end
        local dx,dy=e.endpoint.x-e.x,e.endpoint.y-e.y
        local length=math.sqrt(dx*dx+dy*dy)
        if length<.01 then return end
        local alpha=math.floor(255*(1-e.age/.22))
        local frame=(math.floor(e.age*60)+(e.id or 0))%electricity.FrameCount
        local width=math.min(length/electricity.FrameSize.X,1)*(.7+.3*math.abs(math.sin(e.age*90)))
        electricity.Draw(batch,frame,project(cam,e.x,e.y),E.Color(190,235,255,alpha),
            electricity.Origin,-Core.angle(dx,dy)-math.pi/2,
            E.Vector2(width*cam.Zoom,length/electricity.FrameSize.Y*cam.Zoom))
    end
    local masks={}
    local shieldStrips=16
    local shieldHeight=2*C.shieldRadius*math.sin(C.shieldHalfAngle)
    local function visible(cam,s,radius)
        local view=cam.WorldView
        if not view then return true end
        radius=radius or C.shieldRadius+16
        return s.x+radius>=view.X and s.x-radius<=view.X+view.Width
            and s.y+radius>=view.Y-view.Height and s.y-radius<=view.Y
    end
    local function refreshMask(mask,s)
        if not mask or G.now>=mask.expires then return true end
        local moved=math.abs(mask.x-s.x)+math.abs(mask.y-s.y)
        local turned=math.abs(mask.angle-s.angle)
        return moved>8 or turned>.05 or (G.now>=mask.resampleAt and (moved>2 or turned>.01))
    end
    local function drawShield(batch,cam,s)
        if not visible(cam,s) then return end
        local key=s.id or s
        local mask=masks[key]
        local cosine,sine=math.cos(s.angle),math.sin(s.angle)
        if refreshMask(mask,s) then
            -- Give small interpolation changes up to two simulation ticks to
            -- settle. Large changes use the new wall coverage immediately.
            local bands={}
            mask={x=s.x,y=s.y,angle=s.angle,expires=G.now+.1,resampleAt=G.now+1/30,bands=bands}
            masks[key]=mask
            local emitter={x=s.x,y=s.y}
            local first
            for strip=0,shieldStrips do
                local clear=false
                if strip<shieldStrips then
                    local y=(.5-(strip+.5)/shieldStrips)*shieldHeight
                    local x=math.sqrt(math.max(0,C.shieldRadius*C.shieldRadius-y*y))
                    clear=not G.cast(emitter,{x=s.x+x*cosine-y*sine,y=s.y+x*sine+y*cosine},0,nil,true)
                end
                if clear then
                    first=first or strip
                elseif first then
                    bands[#bands+1]=first/shieldStrips;bands[#bands+1]=strip/shieldStrips
                    first=nil
                end
            end
        end
        if #mask.bands==0 then return end
        local energy=math.max(.15,math.min(1,(s.energy or 100)/100))
        local center={x=s.x+C.shieldRadius*.75*cosine,y=s.y+C.shieldRadius*.75*sine}
        local index=math.floor(G.now*12)%16
        local alpha=C.shieldTextureOpacity*(.8+.2*energy)*(.95+.05*math.sin(G.now*5))
        for i=1,#mask.bands,2 do
            drawSheet(batch,cam,'shield-active',index,center,s.angle,C.shieldRadius*.86/314,shieldHeight/314,
                alpha,mask.bands[i],mask.bands[i+1])
        end
    end
    local function shieldVisual(s,item,energy)
        if item and not item.Removed and U.itemId(item)==C.identifier and item.body then
            local body=item.body
            body.UpdateDrawPosition()
            local angle=body.DrawRotation+(body.Dir<0 and -math.pi or 0)
            local pos=body.DrawPosition
            -- DrawPosition already includes the interpolated submarine offset.
            -- Follow the displayed weapon every frame; snapshots still decide
            -- whether the shield exists and how much energy it has.
            return {id=item.ID,x=pos.X,y=pos.Y,
                angle=angle,energy=energy or s.energy,charges=s.charges}
        end
        return {id=s.id,x=s.x,y=s.y,angle=s.angle,energy=energy or s.energy,charges=s.charges}
    end
    function G.findClientShield(a,b,proj,rendered)
        if G.authoritative or G.now-(G.remote.received or -100)>=.5 then return end
        local nearest,point
        local attacker=proj.User or proj.Attacker
        local damage=proj.Attack and proj.Attack.GetTotalCharacterDamage() or 20
        local cost=Core.bulletCost(damage)
        for _,snapshot in ipairs(G.remote.shields) do
            local item=snapshot.id and E.Entity and E.Entity.FindEntityByID(snapshot.id)
            local owner=item and G.owner(item)
            local allowed=(not item or item~=proj.Launcher) and (not owner or owner~=attacker)
            if allowed and proj.FriendlyFire==false and G.friendly(owner,attacker) then allowed=false end
            if allowed and owner and attacker and attacker.IsOnPlayerTeam and owner.TeamID==attacker.TeamID then
                local settings=E.Game and E.Game.ServerSettings
                if settings and settings.AllowFriendlyFire==false then allowed=false end
            end
            local source=item and G.source(item,0)
            local debit=cost*(source and source.multiplier or 1)
            if allowed and (snapshot.charges or 0)>0 and (snapshot.predictedEnergy or snapshot.energy or 0)+1e-7>=debit then
                local shield
                if not rendered and item and item.body then
                    local pos=item.WorldPosition
                    shield={x=pos.X,y=pos.Y,angle=item.body.TransformedRotation}
                else shield=shieldVisual(snapshot,item) end
                shield.radius,shield.halfAngle=C.shieldRadius,C.shieldHalfAngle
                local t,hit=Core.segmentArc(a,b,shield)
                if t and (not nearest or t<nearest) and not G.cast(shield,hit,0,owner,true) then
                    nearest,point=t,hit;hit.snapshot=snapshot
                end
            end
        end
        return point
    end
    G.patch('shield-tracer','Barotrauma.Items.Components.Projectile','LaunchProjSpecific',function(proj,p)
        -- Native multiplayer hitscans also produce tracers independently of
        -- the server. Use the rendered pose only for their visual endpoint.
        local point=G.findClientShield(U.point(p['startLocation']),U.point(p['endLocation']),proj,true)
        if point then p['endLocation']=E.Vector2(point.x,point.y) end
    end)
    function G.draw(batch,cam)
        if not cam then return end
        -- Cache the native camera's affine matrix once, including shake/rotation.
        -- Avoid two managed WorldToScreen calls for every procedural line.
        local transform=cam.Transform
        cameraRotation=0
        if transform then
            local a,b,c,d,x,y=transform.M11,transform.M12,transform.M21,transform.M22,transform.M41,transform.M42
            cameraRotation=Core.angle(a,b)
            project=function(_,px,py) return E.Vector2(px*a-py*c+x,px*b-py*d+y) end
        else project=function(camera,x,y) return camera.WorldToScreen(E.Vector2(x,y)) end end
        for key,mask in pairs(masks) do if G.now>mask.expires+1 then masks[key]=nil end end
        local rings,shields={},{}
        if G.authoritative then
            rings=G.rings
            for _,state in pairs(G.states) do
                if state.shield then
                    local s=state.shield
                    local source=G.source(state.item,0)
                    shields[#shields+1]=shieldVisual(s,state.item,source and source.condition or 0)
                end
            end
        else
            if freshRings(G.remote,.5) then rings=G.remote.rings end
            if G.now-(G.remote.received or -100)<.5 then shields=G.remote.shields end
        end
        for _,s in ipairs(shields) do
            local item=not G.authoritative and s.id and E.Entity and E.Entity.FindEntityByID(s.id)
            if not s.charges or s.charges>0 then drawShield(batch,cam,item and shieldVisual(s,item) or s) end
        end
        for _,r in ipairs(rings) do
            if r.alive~=false and visible(cam,r,160) then
                drawRing(batch,cam,r)
            end
        end
        for _,effect in ipairs(effects) do
            local f=math.floor(effect.age/.65*16)
            local onScreen=visible(cam,effect,160)
            if effect.kind=='arc' and effect.endpoint and cam.WorldView then
                local v=cam.WorldView
                onScreen=math.max(effect.x,effect.endpoint.x)>=v.X and math.min(effect.x,effect.endpoint.x)<=v.X+v.Width
                    and math.max(effect.y,effect.endpoint.y)>=v.Y-v.Height and math.min(effect.y,effect.endpoint.y)<=v.Y
            end
            if f<16 and onScreen then
                if effect.kind=='break' then
                    drawSheet(batch,cam,'shield-break',f,
                        {x=effect.x+C.shieldRadius*.75*math.cos(effect.angle),y=effect.y+C.shieldRadius*.75*math.sin(effect.angle)},
                        effect.angle,C.shieldRadius*.86/314,2*C.shieldRadius*math.sin(C.shieldHalfAngle)/314,.5)
                elseif effect.kind=='contact' then
                    drawSheet(batch,cam,'shield-contact',f,effect,effect.angle,.18,.18,.55)
                elseif effect.kind=='shieldhit' or effect.kind=='hit' or effect.kind=='bounce' or effect.kind=='wallhit' then
                    local size=effect.kind=='shieldhit' and .12 or .26
                    drawSheet(batch,cam,'shield-hit',f,effect,effect.angle,size,size,.8)
                    impactSparks(batch,cam,effect)
                elseif effect.kind=='arc' then
                    drawArc(batch,cam,effect)
                elseif effect.kind=='shot' and effect.age<.16 then
                    local fade=1-effect.age/.16
                    circle(batch,cam,effect.x,effect.y,effect.angle,7+effect.age*90,E.Color(90,225,255,math.floor(150*fade)),4)
                    circle(batch,cam,effect.x,effect.y,effect.angle,5+effect.age*55,E.Color(230,255,255,math.floor(255*fade)),2)
                elseif effect.kind=='charge' and effect.age<C.chargeTime then
                    circle(batch,cam,effect.x,effect.y,effect.angle,5+effect.age*35,E.Color(130,255,255,200),2)
                end
            end
        end
    end
    function G.clearVisuals()
        effects={};masks={};G.remote={shields={},rings={}}
        RenderBatch.reset(G)
    end
    -- DrawMap ends its batch before returning, and the HUD is drawn afterwards.
    -- This explicit native point avoids depending on historical draw aliases.
    local function hasVisuals()
        if #effects>0 then return true end
        if G.authoritative then
            if G.rings and #G.rings>0 then return true end
            for _,state in pairs(G.states) do
                if state.shield then return true end
            end
            return false
        end
        local remote=G.remote
        return remote and ((#remote.rings>0 and freshRings(remote,.5)) or
            (#remote.shields>0 and G.now-(remote.received or -100)<.5))
    end
    G.patch('draw','Barotrauma.GameScreen','DrawMap',function(screen,p)
        if not hasVisuals() then return end
        -- The PNGs contain straight alpha. Default AlphaBlend expects
        -- premultiplied RGB and makes low-opacity energy sheets overbright.
        RenderBatch.draw(G,E,p['spriteBatch'],sortMode.Deferred,blend.NonPremultiplied,
            G.draw,screen.Cam,'[Aegis] Rendering failed: ')
    end,true)
end
return M
