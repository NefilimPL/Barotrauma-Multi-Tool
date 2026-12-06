import json
import math
from pathlib import Path

from lua_support import ROOT, LuaCase
from PIL import Image


class RingProjectionTests(LuaCase):
    def test_atlas_contains_animated_heads_flash_and_sparks(self):
        path = ROOT / 'System-Aegis/Assets/AegisCombat/projectile-effects.png'
        with Image.open(path) as atlas:
            self.assertEqual((atlas.mode, atlas.size), ('RGBA', (1024, 1176)))
            first = atlas.crop((0, 0, 80, 80))
            second = atlas.crop((80, 0, 160, 80))
            self.assertNotEqual(first.tobytes(), second.tobytes())
            self.assertGreater(atlas.getpixel((64, 384))[3], 200)
            self.assertIsNotNone(atlas.crop((0, 576, 144, 776)).getchannel('A').getbbox())

    def capture(self):
        result = self.lua.execute('''
            local vectors,lines,heads=0,{},{}
            local E={Sprite=function(path)
                    local sprite={}
                    sprite.Draw=function(_,pos,_,origin,angle,scale)
                        heads[#heads+1]={path=path,pos=pos,rect=sprite.SourceRect,origin=origin,angle=angle,scale=scale}
                    end
                    return sprite
                end,
                Vector2=function(x,y) vectors=vectors+1;return {X=x,Y=y} end,
                Rectangle=function(x,y,w,h) return {X=x,Y=y,Width=w,Height=h} end,
                Color=function(r,g,b,a) return {r,g,b,a} end,
                LuaUserData={RegisterType=function() end,CreateEnumTable=function() return {} end,
                    CreateStatic=function() return {} end},
                GUI={GUI={DrawLine=function(_,a,b,c,_,width)
                    lines[#lines+1]={a.X,a.Y,b.X,b.Y,c[1],c[2],c[3],c[4],width}
                end}}}
            local ring={id=7,x=30,y=40,dx=.6,dy=.8,radius=7,age=.23,alive=true,
                trail={{x=-10,y=3,age=-1},{x=-5,y=7,age=.1},
                       {x=4,y=9,age=.17},{x=20,y=30,age=.22}}}
            local G={now=0,authoritative=false,remote={received=0,rings={ring},shields={}},patch=function() end}
            require('AegisCombat.visuals').install(G,E,'mod')
            vectors=0
            G.draw({}, {Zoom=1.75,
                Transform={M11=.8,M12=.3,M21=-.4,M22=.7,M41=100,M42=-50},
                WorldToScreen=function() error('affine camera projection must stay local') end})
            return {vectors=vectors,lines=lines,heads=heads}
        ''')
        lines = [[result['lines'][i][j] for j in range(1, 10)]
                 for i in range(1, len(result['lines']) + 1)]
        return result['vectors'], lines, result['heads']

    def test_ring_head_draws_once_with_world_pose_and_camera_rotation(self):
        vectors, lines, heads = self.capture()
        self.assertEqual(len(heads), 1)
        head = heads[1]
        self.assertTrue(head['path'].endswith('/projectile-effects.png'))
        self.assertAlmostEqual(head['pos']['X'], 140)
        self.assertAlmostEqual(head['pos']['Y'], -69)
        self.assertAlmostEqual(head['angle'], math.atan2(.3, .8) - math.atan2(.8, .6))
        self.assertEqual(head['origin']['X'], head['rect']['Width'] / 2)
        self.assertEqual(head['origin']['Y'], head['rect']['Height'] / 2)
        self.assertLessEqual(vectors, 9)

    def test_trail_preserves_both_strokes_and_uses_actual_path(self):
        _, actual, _ = self.capture()
        expected = json.loads((Path(__file__).parent / 'fixtures/combat-ring-lines.json').read_text())['lines']
        self.assertEqual(actual, expected[:4])

    def test_draw_hook_batches_only_while_combat_visuals_exist(self):
        self.lua.execute('''
            local hook,batches
            local E={LuaUserData={RegisterType=function() end,CreateEnumTable=function() return {} end,
                CreateStatic=function() return {} end}}
            local s={}
            local G={now=0,authoritative=true,states={[{}]=s},rings={},remote={rings={},shields={}},
                patch=function(id,_,_,fn) if id=='draw' then hook=fn end end}
            local params={spriteBatch={Begin=function() batches=(batches or 0)+1 end,End=function() end}}
            require('AegisCombat.visuals').install(G,E,'mod')
            G.draw=function() end
            hook({},params)
            assert(not batches,'an idle multitool opened an empty sprite batch')
            s.shield={};hook({},params);assert(batches==1);s.shield=nil
            G.rings[1]={alive=true};hook({},params);assert(batches==2);G.rings[1]=nil
            G.onEffect('shot',{x=0,y=0},0,1);hook({},params);assert(batches==3)
            G.updateVisuals(.17);hook({},params);assert(batches==3,'expired muzzle flash still opened a batch')
            G.authoritative=false;G.remote={received=0,rings={{alive=true}},shields={}}
            hook({},params);assert(batches==4)
            G.now=.5;hook({},params);assert(batches==4,'expired network state still opened a batch')
        ''')


class ShieldBandsTests(LuaCase):
    frame_size = 313
    clipped_bands = (78, 136, 177, 20.5)

    def setUp(self):
        super().setUp()
        self.lua.execute('''
            local function vector(x,y) return {X=x,Y=y} end
            local env={Sprite=function()
                    local sprite={}
                    sprite.Draw=function(_,pos,_,origin,rotation)
                        local rect=sprite.SourceRect
                        bands[#bands+1]={rect.Y,rect.Height,origin.X,origin.Y,pos.X,pos.Y,rotation}
                    end
                    return sprite
                end,
                Vector2=vector,Color=function() return {} end,
                Rectangle=function(x,y,w,h) return {X=x,Y=y,Width=w,Height=h} end,
                LuaUserData={RegisterType=function() end,CreateEnumTable=function() return {} end,
                    CreateStatic=function() return {} end},GUI={GUI={DrawLine=function() end}}}
            local shield={id=1,x=0,y=0,angle=0,energy=100}
            local game={now=0,authoritative=false,remote={received=0,rings={},shields={shield}},
                patch=function() end}
            local camera={Zoom=1,WorldToScreen=function(p) return p end}
            require('AegisCombat.visuals').install(game,env,'mod')
            function frame(now,x,occluded)
                game.now=now;shield.x=x;bands={}
                local strip=0
                game.cast=function()
                    strip=strip+1;casts=(casts or 0)+1
                    return occluded(strip)
                end
                game.draw({},camera)
            end
        ''')

    def test_adjacent_visible_strips_share_draw_and_preserve_crop_and_pivot(self):
        self.lua.execute('''
            local size,firstHeight,lastTop,lastHeight,lastPivot=...
            frame(0,0,function(strip) return strip>=5 and strip<=7 end)
            assert(#bands==2,'expected one draw for each contiguous visible band, got '..#bands)
            assert(bands[1][1]==0 and bands[1][2]==firstHeight and bands[1][4]==size/2)
            assert(bands[2][1]==lastTop and bands[2][2]==lastHeight and bands[2][4]==lastPivot)
            for _,band in ipairs(bands) do
                assert(band[3]==size/2 and band[5]==60 and band[6]==0 and band[7]==0)
            end
        ''', self.frame_size, *self.clipped_bands)

    def test_fully_visible_shield_draws_once_and_fully_occluded_shield_has_no_draw(self):
        self.lua.execute('''
            local size=...
            frame(0,0,function() return false end)
            assert(#bands==1 and bands[1][2]==size and bands[1][4]==size/2)
            frame(.1,0,function() return true end)
            assert(#bands==0)
        ''', self.frame_size)

    def test_small_pose_change_waits_briefly_while_large_change_refreshes_immediately(self):
        self.lua.execute('''
            local clear=function() return false end
            frame(0,0,clear)
            frame(.015,3,clear)
            assert(casts==16,'small interpolated shift repeated all occlusion rays')
            assert(bands[1][5]==63,'rendered pose must still track every frame')
            frame(.035,3,function() return true end)
            assert(casts==32 and #bands==0,'small shift did not refresh at the next interval')
            frame(.04,14,clear)
            assert(casts==48 and #bands==1,'large shift reused an obsolete mask')
        ''')


class ModularShieldBandsTests(ShieldBandsTests):
    frame_size = 156
    clipped_bands = (39, 68, 88, 10)
