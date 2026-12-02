from lua_support import LuaCase


class SuitLayersTests(LuaCase):
    def test_servo_pack_sits_behind_equipment_and_anchors_the_installed_arm(self):
        self.lua.execute('''
            local rows,draw,after={},nil,nil
            local facing=1
            local function vector(x,y) return {X=x,Y=y} end
            local owner={SelectedItem={},AnimController={Limbs={{ActiveSprite={Depth=.125999}},{ActiveSprite={Depth=.127}}},
                GetDepthOffset=function() return .25 end}}
            local suit={Prefab={Identifier={Value='aegisservosuit'}}}
            local installed={Condition=100,Prefab={Identifier={Value='aegisservomodule'}}}
            local state={owner=owner,hasArm=true,hasImpeller=true,mode='repair'}
            local frame=require('AegisSuit.atlas')
            package.loaded['AegisSuit.lights']={install=function() end}
            package.loaded['AegisSuit.ui']={install=function() end}
            local E={Vector2=vector,Rectangle=function(x,y,w,h) return {X=x,Y=y,Width=w,Height=h} end,
                GUI={GUI={Canvas={Rect={Width=300,Height=300}}}},Color={White={}},LimbType={Torso=1},
                LuaUserData={CreateEnumTable=function() return {None=0} end},Sprite=function(path)
                    local sprite={Depth=.001,Origin=vector(0,0)}
                    sprite.Draw=function(_,position,_,origin,rotation,scale,_,depth)
                        rows[#rows+1]={path=path,rect=sprite.SourceRect,x=sprite.SourceRect and sprite.SourceRect.X,
                            position=position,origin=origin,rotation=rotation,scale=scale,depth=depth or sprite.Depth}
                    end
                    return sprite
                end}
            local G={states={[suit]=state},now=1,equipped=function() return suit end,
                installedModule=function() return installed end,
                mount=function() return {x=2,y=3},.4,facing end,attachment=function() return {x=0,y=0} end,
                toolPose=function() return {elbow={x=15,y=10},tip={x=40,y=15},
                    muzzle={x=46,y=15},angle=0} end,
                patch=function(_,class,method,fn,isAfter)
                    if class=='Barotrauma.Character' and method=='Draw' then draw,after=fn,isAfter end
                end}
            require('AegisSuit.client').install(G,E,'test')
            local args={spriteBatch={},cam={WorldToScreen=function() return vector(20,20) end}}
            local function render()
                rows={}
                draw(owner,args)
                for i,row in ipairs(rows) do
                    assert(row.depth>.377, 'equipment tied with or in front of the wearer')
                    if i>1 then assert(rows[i-1].depth>row.depth, 'gear depths overlap or change order') end
                end
            end
            assert(not after,'deferred character drawing needs gear queued before the wearer')
            render()
            assert(#rows==6,'the servo mount is missing from the worn layers')
            local mount=rows[1]
            assert(mount.path:find('servo%-mount') and mount.x==0,'the pack must sit behind the fan and the arm')
            local width,height=mount.rect.Width*mount.scale.X,mount.rect.Height*mount.scale.Y
            assert(width>=21 and width<=29.5 and height>=28 and height<=40,
                'the mount must be visible but compact alongside a belt-slot backpack')
            assert(rows[2].path:find('impeller') and rows[3].path:find('impeller'))
            assert(rows[4].x==frame.upperLink[1] and rows[5].x==frame.lowerLink[1] and rows[6].x==frame.emitter[1])
            assert(mount.position.X==rows[4].position.X and mount.position.Y==rows[4].position.Y,
                'the pack socket is not attached to the upper joint')
            assert(mount.rotation==-.4,'the pack must follow the torso')
            local function checkUpperPins(rootX,rootY,elbowX,elbowY)
                local upper=rows[4]
                assert(upper.origin.X==rootX and upper.origin.Y==rootY,'arm must rotate around the visible pin')
                local dx,dy=(elbowX-rootX)*upper.scale.X,(elbowY-rootY)*upper.scale.Y
                local c,s=math.cos(upper.rotation),math.sin(upper.rotation)
                assert(math.abs(upper.position.X+dx*c-dy*s-15)<1e-6 and
                    math.abs(upper.position.Y+dx*s+dy*c+10)<1e-6,'the far pin must reach the elbow')
            end
            checkUpperPins(25.5,25.5,144.5,25.5)
            assert(mount.origin.X==mount.rect.Width/2 and mount.origin.Y==mount.rect.Height/4,
                'the socket must be centered across the upper part of the pack')
            installed.Prefab.Identifier.Value='aegisservomodulecoalition'
            render()
            checkUpperPins(25,25,144.5,24.5)
            assert(rows[1].path=='test/Assets/AegisSuit/servo-mount.png','the pack must match the suit with a mixed module')
            local rightOrigin=rows[1].origin.X
            facing=-1
            render()
            assert(rows[1].x>0 and rows[1].origin.X==rows[1].x-rightOrigin,
                'the other facing must mirror the texture and retain the hinge')
            state.mode='combat'
            render()
            assert(#rows==9 and rows[9].path:find('Turrets') and rows[1].path:find('servo%-mount'))
            installed.Condition=0
            render()
            assert(#rows==3 and rows[1].path:find('servo%-mount'),'a broken installed module keeps the pack only')
            installed=nil
            render()
            assert(#rows==2,'the pack must be removed with the servo')
        ''')
