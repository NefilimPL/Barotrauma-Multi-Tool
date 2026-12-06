from lua_support import LuaCase


class RenderLifecycleTests(LuaCase):
    def test_disposed_patch_stops_even_when_luacs_cannot_remove_it(self):
        self.lua.execute('''
            local U=require('AegisCombat.util')
            local patches,live={},{}
            local E={Hook={Patch=function(id,_,_,callback) live[id]=callback end,
                RemovePatch=function() return false end}}
            U.patch(E,patches,'test','Barotrauma.Item','Draw',function(value) return value+1 end,0)
            assert(live.test(1)==2)
            U.clearPatches(E,patches)
            assert(live.test(1)==nil and next(patches)==nil)
        ''')

    def test_visuals_retry_and_clear_after_a_batch_error(self):
        self.lua.execute('''
            local C=require('AegisVacuum.config')
            local logs=0
            local E={GUI={},Vector2=function(x,y) return {X=x,Y=y} end,
                LuaUserData={CreateEnumTable=function() return {} end,RegisterType=function() end,
                    CreateStatic=function() return {} end},Sprite=function() return {} end,
                ItemPrefab={Prefabs={[C.pack]={Sprite={SourceRect={Width=150,Height=164}}}}},
                printerror=function() logs=logs+1 end}
            local function check(module,vacuum)
                local hook,attempts,ends,draws=nil,0,0,0
                local g={now=0,states={},patch=function(name,_,_,fn) if name=='draw' then hook=fn end end}
                local function draw() draws=draws+1;return {valid=false} end
                g.context=draw
                require(module).install(g,E,'mod')
                g.states[{}]={};g.rings={{alive=true}};g.authoritative=true
                if not vacuum then g.draw=draw end
                local broken=true
                local p={spriteBatch={Begin=function()
                    attempts=attempts+1;if broken then error('batch unavailable') end
                end,End=function() ends=ends+1 end}}
                local before=logs
                for i=1,3 do hook({},p) end
                assert(attempts==1 and logs==before+1 and g.visualError and ends==0)
                g.now=2;hook({},p)
                assert(attempts==2 and logs==before+1)
                broken=false;g.now=4;hook({},p)
                assert(draws==1 and ends==1 and not g.visualError)
                broken=true;hook({},p)
                assert(g.visualError)
                if vacuum then g.clearEffects() else g.clearVisuals() end
                assert(not g.visualError)
            end
            check('AegisCombat.visuals',false)
            check('AegisVacuum.visuals',true)
        ''')
