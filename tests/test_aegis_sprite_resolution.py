import xml.etree.ElementTree as ET

from lua_support import ROOT, LuaCase


class AegisSpriteResolutionTests(LuaCase):
    def test_editor_preview_preserves_the_world_scale_and_canvas_center(self):
        self.lua.execute('''
            local hooks={}
            local drawn={}
            local sprite={RelativeSize={X=8,Y=8},size={X=1280,Y=960},
                Draw=function(_,pos,color,rotation,scale)
                    drawn={position=pos,color=color,rotation=rotation,scale=scale}
                end}
            local prefab={Sprite=sprite,Scale=.06,SpriteColor='native color'}
            local other={Sprite={}}
            local E={ItemPrefab={Prefabs={aegisservosuit=prefab}},
                LuaUserData={RegisterType=function() end,MakeFieldAccessible=function() end,
                CreateEnumTable=function() return {Static=0} end},Single=function(value) return value end,
                Vector2=function(x,y) return {X=x,Y=y} end,
                Submarine={MouseToWorldGrid=function(cam,sub)
                    assert(cam=='cam' and sub==nil);return {X=128,Y=96}
                end}}
            local G={patch=function(_,class,method,handler,_,types)
                if class=='Barotrauma.ItemPrefab' and method=='DrawPlacing' then hooks[#types]=handler end
            end}
            require('AegisCombat.item_sprites').install(G,E)
            local cursor={cam='cam',spriteBatch='batch'}
            hooks[2](prefab,cursor)
            assert(cursor.PreventExecution and drawn.scale==.48 and drawn.color==prefab.SpriteColor)
            assert(math.abs(drawn.position.X-(128+1280*.06/2))<.0001)
            assert(math.abs(drawn.position.Y-(-96+960*.06/2))<.0001)
            assert(prefab.Scale==.06)
            local dragged={scale=.12}
            hooks[5](prefab,dragged)
            assert(dragged.scale==.96 and not dragged.PreventExecution)
            hooks[5](other,dragged)
            assert(dragged.scale==.96)
        ''')

    def test_only_the_world_and_contained_sprites_get_draw_scaling(self):
        self.lua.execute('''
            local world={RelativeSize={X=8,Y=8}}
            local rack={RelativeSize={X=7.99,Y=7.99}}
            local icon={RelativeSize={X=8,Y=8}}
            local tool={RelativeSize={X=7.991,Y=7.991}}
            local vanilla={RelativeSize={X=8,Y=8}}
            local hooks={}
            local E={ItemPrefab={Prefabs={aegisservosuit={Sprite=world,InventoryIcon=icon,
                ContainedSprites={{Sprite=rack}}},aegiscombattool={Sprite=tool}}},
                LuaUserData={RegisterType=function() end,MakeFieldAccessible=function() end,
                CreateEnumTable=function() return {Static=0,Dynamic=1} end},Single=function(value) return value end}
            local G={patch=function(_,class,method,handler)
                assert(class:match('^Barotrauma%.'),'sandbox rejected '..class)
                hooks[class..'.'..method]=handler
            end}
            require('AegisCombat.item_sprites').install(G,E)
            local expected={{world,8},{rack,7.99},{tool,7.991},{icon,1},{vanilla,1}}
            for _,row in ipairs(expected) do
                local args={sprite=row[1],scale=.06,origin={X=3,Y=4}}
                hooks['Barotrauma.PhysicsBody.Draw'](nil,args)
                assert(args.scale==.06*row[2])
                assert(args.origin.X==3 and args.origin.Y==4)
            end
            local item={Sprite=rack,body={BodyType=0},scale=.06}
            local rerendered=false
            item.Draw=function()
                local inner={}
                hooks['Barotrauma.Item.Draw'](item,inner)
                assert(not inner.PreventExecution and item.scale==.06*7.99)
                hooks['Barotrauma.Item.DrawDecorativeSprites'](item,{})
                assert(item.scale==.06,'only the base sprite should be scaled')
                rerendered=true
            end
            local request={}
            hooks['Barotrauma.Item.Draw'](item,request)
            assert(request.PreventExecution and rerendered and item.scale==.06)
            item.Draw=function() error('draw failure') end
            local ok=pcall(hooks['Barotrauma.Item.Draw'],item,{})
            assert(not ok and item.scale==.06,'a failed draw leaked the temporary scale')

            local unrelated={Sprite=vanilla,scale=.5}
            local cabinet={Inventory={AllItems={item,unrelated}}}
            local drawCabinet=hooks['Barotrauma.Items.Components.ItemContainer.DrawContainedItems']
            cabinet.DrawContainedItems=function()
                local inner={}
                drawCabinet(cabinet,inner)
                assert(not inner.PreventExecution and item.scale==.06*7.99 and unrelated.scale==.5)
                hooks['Barotrauma.Item.DrawDecorativeSprites'](item,{})
                assert(item.scale==.06)
            end
            request={}
            drawCabinet(cabinet,request)
            assert(request.PreventExecution and item.scale==.06 and unrelated.scale==.5)
        ''')

    def test_smaller_world_frames_preserve_native_sprite_bounds(self):
        mod = ROOT / 'System-Aegis'
        frames = {
            'weapon.png': ((222, 111), (1774, 887)),
            'dropped-suit.png': ((160, 120), (1280, 960)),
            'rack-suit.png': ((111, 222), (887, 1774)),
            'rack-window-v2.png': ((80, 218), (640, 1744)),
            'packed-suit.png': ((714, 293), (1428, 586)),
            'vacuum.png': ((222, 111), (1774, 887)),
            'backpack.png': ((150, 164), (1199, 1312)),
            'servo-module.png': ((192, 128), (1536, 1024)),
            'impeller-module.png': ((157, 157), (1254, 1254)),
            'shield-module.png': ((157, 157), (1254, 1254)),
        }
        seen = set()
        for filename in ('aegis_combat.xml', 'aegis_suit.xml', 'aegis_factions.xml', 'aegis_modules.xml', 'aegis_vacuum.xml'):
            for item in ET.parse(mod / filename).findall('Item'):
                for sprite in (*item.findall('Sprite'), *item.findall('ContainedSprite')):
                    texture = sprite.get('texture', '').rsplit('/', 1)[-1]
                    if texture not in frames:
                        continue
                    with self.subTest(item=item.get('identifier'), texture=texture):
                        seen.add(sprite.get('texture'))
                        expected_frame, expected_size = frames[texture]
                        rect = tuple(map(int, sprite.get('sourcerect').split(',')))
                        self.assertEqual(rect, (0, 0, *expected_frame))
                        scale = tuple(map(float, sprite.get('size').split(',')))
                        if texture == 'backpack.png':
                            self.assertLess(abs(scale[0] - scale[1]), .01)
                        else:
                            self.assertEqual(scale[0], scale[1])
                        for length, multiplier, original in zip(expected_frame, scale, expected_size):
                            self.assertAlmostEqual(length * multiplier, original, places=4)
        self.assertEqual(len(seen), 40)

    def test_combat_icon_does_not_inherit_the_world_sprite_size_factor(self):
        mod = ROOT / 'System-Aegis'
        weapon = ET.parse(mod / 'aegis_combat.xml').find("Item[@identifier='aegiscombattool']")
        icon = weapon.find('InventoryIcon')
        self.assertEqual(icon.get('sourcerect'), '0,0,222,111')
        self.assertIsNone(icon.get('size'))
