from lua_support import LuaCase


class VisualContractTests(LuaCase):
    def test_repeated_pellet_impacts_coalesce_and_offscreen_impacts_do_not_draw(self):
        self.lua.execute('''
            local draws,sounds=0,0
            local function v(x,y) return {X=x,Y=y} end
            local E={Sprite=function() return {Draw=function() draws=draws+1 end} end,Vector2=v,
                Rectangle=function(x,y,w,h) return {X=x,Y=y,Width=w,Height=h} end,Color=function() return {} end,
                LuaUserData={RegisterType=function() end,CreateEnumTable=function() return {} end,CreateStatic=function() return {} end},
                GUI={GUI={DrawLine=function() end}}}
            local G={now=0,authoritative=false,remote={received=0,rings={},shields={}},patch=function() end,
                playCombatSound=function() sounds=sounds+1 end}
            require('AegisCombat.visuals').install(G,E,'mod')
            local cam={Zoom=1,WorldView={X=0,Y=100,Width=100,Height=100},WorldToScreen=function(p) return p end}
            for i=1,64 do G.onEffect('shieldhit',{x=50+i%4,y=50},0,7) end
            G.draw({},cam)
            assert(draws==3 and sounds==1,'pellet burst multiplied the same impact rendering/audio')
            G.clearVisuals();draws=0
            G.onEffect('hit',{x=10000,y=10000},0,1);G.draw({},cam)
            assert(draws==0,'offscreen broadcasts consumed impact draw time')
        ''')

    def test_camera_matrix_projection_preserves_rotation_and_world_y_flip(self):
        self.lua.execute('''
            local function v(x,y) return {X=x,Y=y} end
            local position
            local E={Sprite=function(path) return {Draw=function(_,p)
                    if path:find('shield-hit.png',1,true) then position=p end
                end} end,Vector2=v,
                Rectangle=function(x,y,w,h) return {X=x,Y=y,Width=w,Height=h} end,Color=function() return {} end,
                LuaUserData={RegisterType=function() end,CreateEnumTable=function() return {} end,CreateStatic=function() return {} end},
                GUI={GUI={DrawLine=function() end}}}
            local G={now=0,authoritative=false,remote={received=0,rings={},shields={}},patch=function() end}
            require('AegisCombat.visuals').install(G,E,'mod')
            local cam={Zoom=2,Transform={M11=0,M12=2,M21=-2,M22=0,M41=100,M42=200},
                WorldToScreen=function() error('native projection should be cached once per frame') end}
            G.onEffect('hit',{x=10,y=20},0,1);G.draw({},cam)
            assert(position.X==140 and position.Y==220,'camera rotation or world Y inversion changed')
        ''')

    def test_flashlight_mount_follows_rendered_body_rotation_and_facing(self):
        self.lua.execute('''
            local beforeLightMap
            local function v(x,y) return {X=x,Y=y} end
            local env={Sprite=function() return {} end,Vector2=v,
                LuaUserData={RegisterType=function() end,CreateEnumTable=function() return {} end,CreateStatic=function() return {} end}}
            local body={DrawRotation=0,Dir=1,UpdateDrawPosition=function() refreshed=true end}
            local saved={Name='LightComponent',Light={OffsetFromBody=v(11,22)}}
            local lamp={Name='LightComponent',IsOn=true,IsActive=true,LightOffset=v(670,-90),Light={}}
            local gun={Prefab={Identifier={Value='aegiscombattool'}},Scale=.068,body=body,Components={saved,lamp}}
            local G={states={[gun]={lamp=lamp,lampLit=true}},patch=function(_,class,method,fn,after)
                if method=='RenderLightMap' then
                    assert(class=='Barotrauma.Lights.LightManager' and not after)
                    beforeLightMap=fn
                end
            end}
            require('AegisCombat.visuals').install(G,env,'mod')
            assert(beforeLightMap,'lamp has no render-time mount correction')
            local cases={{0,1,45.56,-6.12},{math.pi/2,1,6.12,45.56},
                {-math.pi/2,1,-6.12,-45.56},{0,-1,-45.56,-6.12},
                {math.pi/2,-1,6.12,-45.56}}
            for _,c in ipairs(cases) do
                body.DrawRotation=c[1];body.Dir=c[2];refreshed=false
                beforeLightMap()
                local p=lamp.Light.OffsetFromBody
                assert(math.abs(p.X-c[3])<.001 and math.abs(p.Y-c[4])<.001,'cone origin detached from the rotating lamp')
                assert(refreshed and lamp.Light.ParentBody==body)
                local expected=c[1]+(c[2]<0 and -math.pi or 0)
                assert(math.abs(lamp.Light.Rotation-expected)<.001,'cone direction and origin disagree')
            end
            assert(saved.Light.OffsetFromBody.X==11,'manual damage permission light was modified')
            G.states[gun].lampLit=false;refreshed=false
            beforeLightMap()
            assert(not refreshed,'switched-off lamp touched the native body')
        ''')

    def test_impact_is_visible_at_contact(self):
        self.lua.execute('''
            local function v(x,y) return {X=x,Y=y} end
            local draws={}
            local E={Sprite=function(path)
                    local sprite={}
                    sprite.Draw=function(_,position,_,pivot,angle,scale)
                        draws[#draws+1]={path=path,rect=sprite.SourceRect,position=position,angle=angle,scale=scale}
                    end
                    return sprite
                end,
                Vector2=v,Rectangle=function(x,y,w,h) return {X=x,Y=y,Width=w,Height=h} end,
                LuaUserData={RegisterType=function() end,CreateEnumTable=function() return {} end,CreateStatic=function() return {} end},
                Color=function() return {} end,
                GUI={GUI={DrawLine=function() error('impact tessellated a flash or spark') end}}}
            local G={now=0,authoritative=false,remote={received=0,rings={},shields={}},patch=function() end}
            require('AegisCombat.visuals').install(G,E,'mod')
            local camera={Zoom=1,WorldToScreen=function(p) return p end}
            G.onEffect('wallhit',{x=15,y=25},.8,1);G.draw({},camera)
            assert(#draws==3 and draws[1].scale.X>=.22,'impact lost its sheet or batched overlays')
            assert(draws[2].position.X==15 and draws[2].position.Y==25,'flash moved away from contact')
            assert(draws[3].angle==-.8,'spark fan does not follow the impact normal')
            G.updateVisuals(.12);G.draw({},camera)
            assert(draws[2].rect.X~=draws[5].rect.X and draws[3].rect.X~=draws[6].rect.X,'impact animation stalled')
            assert(draws[6].position.Y<draws[3].position.Y,'sparks do not fall along the world Y axis')
            G.updateVisuals(.24);G.draw({},camera)
            assert(#draws==7,'spark layers outlived their flash')
        ''')

    def test_arc_uses_native_coil_animation_and_spawns_sparks_once_per_event(self):
        self.lua.execute('''
            local function v(x,y) return {X=x,Y=y} end
            local draws={};sparks=0
            local E={Sprite=function() return {} end,Vector2=v,Color=function() return {} end,
                LuaUserData={RegisterType=function() end,CreateEnumTable=function() return {} end,
                    CreateStatic=function(name)
                        if name=='Barotrauma.SpriteSheet' then return function(path,cols,rows,origin)
                            assert(path=='Content/Lights/Electricity.png' and cols==4 and rows==4)
                            return {FrameCount=16,FrameSize=v(32,32),Origin=origin,
                                Draw=function(_,frame,pos,color,pivot,rotation,scale)
                                    draws[#draws+1]={frame=frame,scale=scale,rotation=rotation,pos=pos}
                                end}
                        end end
                        if name=='Barotrauma.GameMain' then return {ParticleManager={CreateParticle=function(name,pos,velocity)
                            assert(name=='ElectricShock');sparks=sparks+1
                            assert(velocity.X==0 and velocity.Y==0)
                            return {Size=1}
                        end}} end
                        return {}
                    end},GUI={GUI={DrawLine=function() error('arc must use the native discharge sprite') end}}}
            local G={now=0,remote={received=0,rings={},shields={}},patch=function() end}
            require('AegisCombat.visuals').install(G,E,'mod')
            G.onEffect('arc',{x=10,y=20},0,0,{x=90,y=50})
            local count=sparks
            assert(count==3,'native sparks should cover the endpoints and intermediate span')
            local cam={Zoom=1,WorldToScreen=function(p) return p end}
            G.draw({},cam);G.updateVisuals(.05);G.draw({},cam)
            assert(#draws==2 and draws[1].frame~=draws[2].frame,'native discharge animation did not advance')
            assert(draws[1].pos.X==10 and draws[1].pos.Y==20)
            assert(math.abs(draws[1].scale.Y*32-85.440037453)<.001,'native bolt does not span the selected endpoints')
            assert(math.abs(draws[1].rotation+1.929566997)<.001,'native bolt points away from its destination')
            assert(sparks==count,'drawing repeated the native spark emission')
        ''')

    def test_ring_animates_in_place_and_drawing_never_repeats_sound(self):
        self.lua.execute('''
            local function v(x,y) return {X=x,Y=y} end
            local E={Sprite=function()
                    local sprite={}
                    sprite.Draw=function(_,_,_,_,_,scale)
                        signature=string.format('%d,%d,%.3f,%.3f',sprite.SourceRect.X,sprite.SourceRect.Y,scale.X,scale.Y)
                    end
                    return sprite
                end,Vector2=v,
                Rectangle=function(x,y,w,h) return {X=x,Y=y,Width=w,Height=h} end,Color=function() return {} end,
                LuaUserData={RegisterType=function() end,CreateEnumTable=function() return {} end,CreateStatic=function() return {} end},
                GUI={GUI={DrawLine=function() end}}}
            local ring={id=1,x=0,y=0,dx=1,dy=0,radius=6,age=0,alive=true}
            local G={now=0,authoritative=false,remote={received=0,rings={ring},shields={}},patch=function() end,
                playCombatSound=function() sounds=(sounds or 0)+1 end}
            require('AegisCombat.visuals').install(G,E,'mod')
            local cam={Zoom=1,WorldToScreen=function(p) return p end}
            G.onEffect('shot',{x=0,y=0},0,1)
            signature='';G.draw({},cam);first=signature
            ring.age=.08;signature='';G.draw({},cam);second=signature
            assert(first~=second,'projectile loop is static')
            assert(sounds==1,'sound must play once on event, never on drawing')
        ''')

    def test_frames_draw_in_a_balanced_native_map_draw_pass(self):
        self.lua.execute('''
            local drawPatch
            local function v(x,y) return {X=x,Y=y} end
            local env={Sprite=function() return {Draw=function() draws=(draws or 0)+1 end} end,
                Vector2=v,Rectangle=function(x,y,w,h) assert(x>=0 and y>=0 and x+w<=1254 and y+h<=1254);return {X=x,Y=y,Width=w,Height=h} end,
                LuaUserData={RegisterType=function() blendRegistered=true end,CreateEnumTable=function() return {Deferred=0} end,
                    CreateStatic=function() assert(blendRegistered);return {NonPremultiplied='straight'} end},
                Color=function() return {} end,GUI={GUI={DrawLine=function(_,_,_,_,_,width)
                    assert(width>=1 and width%1==0,'native GUI line width must be a positive integer')
                end}}}
            local G={now=0,authoritative=false,remote={received=0,shields={},rings={}},
                patch=function(_,_,method,fn,after) if method=='DrawMap' then assert(after);drawPatch=fn end end,
                cast=function() return nil end}
            require('AegisCombat.visuals').install(G,env,'mod')
            local batch={Begin=function(mode,blend) assert(mode==0 and blend=='straight');balance=(balance or 0)+1 end,End=function() balance=balance-1 end}
            local screen={Cam={Zoom=1,WorldToScreen=function(p) return p end}}
            for _,name in ipairs({'shieldhit','break','contact','hit','bounce','shot','charge'}) do G.onEffect(name,{x=0,y=0},0,1) end
            for i=0,15 do
                G.now=i/25;G.remote.received=G.now
                G.remote.shields={{x=0,y=0,angle=0,energy=100}}
                drawPatch(screen,{spriteBatch=batch})
                assert(not G.visualError,G.visualError)
                G.updateVisuals(.03)
            end
            G.now=1;G.remote.received=1
            G.remote.rings={{x=0,y=0,dx=1,dy=0,speed=1400,age=0,distance=0,bouncesLeft=1,damageMultiplier=1,radius=6,alive=true}}
            G.updateVisuals(.05)
            predictedX=G.remote.rings[1].x
        ''')
        self.assertGreater(self.lua.globals().draws,16)
        self.assertEqual(self.lua.globals().balance,0)
        self.assertAlmostEqual(self.lua.globals().predictedX,70)

    def test_partial_occlusion_preserves_shield_texture_at_every_aim_angle(self):
        self.lua.execute('''
            local function v(x,y) return {X=x,Y=y} end
            local env={Sprite=function()
                local sprite={}
                sprite.Draw=function(_,_,color,origin,rotation,scale)
                    draws=draws+1;maxAlpha=math.max(maxAlpha,color.A)
                    assert(scale.Y*314<150,'shield texture too tall')
                    assert(math.abs(origin.Y+sprite.SourceRect.Y-313/2)<.01,'cropped strip shifted its pivot')
                end
                return sprite
            end, Vector2=v,Rectangle=function(x,y,w,h) return {X=x,Y=y,Width=w,Height=h} end,
                LuaUserData={RegisterType=function() end,CreateEnumTable=function() return {} end,CreateStatic=function() return {} end},
                Color=function(r,g,b,a) return {A=a or 255} end,GUI={GUI={DrawLine=function() end}}}
            local G={now=0,authoritative=false,remote={received=0,shields={},rings={}},
                patch=function() end,cast=function(_,p) if p.y>50 then return {kind='wall'} end end}
            require('AegisCombat.visuals').install(G,env,'mod')
            local camera={Zoom=1,WorldToScreen=function(p) return p end}
            for _,angle in ipairs({0,math.pi/2,math.pi,-math.pi/2}) do
                G.remote.shields={{x=0,y=0,angle=angle,energy=100}}
                draws=0;maxAlpha=0;G.draw({},camera)
                assert(draws>0,'a single blocked section hid the whole shield')
                assert(maxAlpha<=70,'shield texture is too opaque')
            end
        ''')
