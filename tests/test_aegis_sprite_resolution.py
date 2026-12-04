import xml.etree.ElementTree as ET

from lua_support import ROOT, LuaCase


class AegisSpriteResolutionTests(LuaCase):
    def test_only_the_world_and_contained_sprites_get_draw_scaling(self):
        self.lua.execute('''
            local world,rack,icon,tool,vanilla={},{},{},{},{}
            local function sprite(file,x,y,texture)
                return {RelativeSize={X=x,Y=y},FilePath={Value=file},Loaded=texture~=nil,Texture=texture}
            end
            local hooks={}
            local E={ItemPrefab={Prefabs={aegisservosuit={Sprite=sprite('world',8,8,world),
                InventoryIcon=sprite('icon',8,8,icon),ContainedSprites={{Sprite=sprite('rack',7.99,8.02)}}},
                aegiscombattool={Sprite=sprite('tool',7.991,7.991,tool)}}},
                LuaUserData={RegisterType=function() end},Vector2=function(x,y) return {X=x,Y=y} end}
            local G={patch=function(_,_,method,handler) hooks[method]=handler end}
            require('AegisCombat.item_sprites').install(G,E)
            hooks.LoadTexture(nil,{file='rack',ReturnValue=rack})
            hooks.LoadTexture(nil,{file='icon',ReturnValue=icon})
            local expected={{world,8,8},{rack,7.99,8.02},{tool,7.991,7.991},{icon,1,1},{vanilla,1,1}}
            for _,row in ipairs(expected) do
                local args={texture=row[1],scale={X=.06,Y=.07},origin={X=3,Y=4}}
                hooks.Draw(nil,args)
                assert(args.scale.X==.06*row[2] and args.scale.Y==.07*row[3])
                assert(args.origin.X==3 and args.origin.Y==4)
            end
        ''')

    def test_smaller_world_frames_preserve_native_sprite_bounds(self):
        mod = ROOT / 'System-Aegis'
        frames = {
            'weapon.png': ((222, 111), (1774, 887)),
            'dropped-suit.png': ((160, 120), (1280, 960)),
            'rack-suit.png': ((111, 222), (887, 1774)),
            'rack-window-v2.png': ((80, 218), (640, 1744)),
            'packed-suit.png': ((179, 73), (1428, 586)),
        }
        seen = set()
        for filename in ('aegis_combat.xml', 'aegis_suit.xml', 'aegis_factions.xml'):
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
                        for length, multiplier, original in zip(expected_frame, scale, expected_size):
                            self.assertAlmostEqual(length * multiplier, original, places=4)
        self.assertEqual(len(seen), 25)

    def test_combat_icon_has_a_separate_texture_from_the_world_sprite(self):
        mod = ROOT / 'System-Aegis'
        weapon = ET.parse(mod / 'aegis_combat.xml').find("Item[@identifier='aegiscombattool']")
        icon = weapon.find('InventoryIcon').get('texture')
        self.assertNotEqual(icon, weapon.find('Sprite').get('texture'))
        self.assertTrue((mod / icon.removeprefix('%ModDir%/')).is_file())
