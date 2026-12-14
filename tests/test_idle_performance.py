from lua_support import LuaCase


class IdlePerformanceTests(LuaCase):
    def setUp(self):
        super().setUp()
        self.lua.execute("""
            worldReads=0;indexed={};world={};hooks={}
            E={Item=setmetatable({},{__index=function(_,key)
                    if key=='ItemList' then worldReads=worldReads+1;return world end
                end}),
                Util={GetItemsById=function(id) return indexed[id] end},
                Hook={Add=function(event,id,fn) hooks[event]=fn end},
                LuaUserData={CreateEnumTable=function() return {Both=1} end,
                    RegisterType=function() return {} end,MakeFieldAccessible=function() end}}
            function vacuumRuntime(authoritative)
                G={now=0,states={},jobs={},selected={},pending={},reserved={},authoritative=authoritative,
                    patch=function() end,id=function(i) return i.kind end,
                    is=function(i,id) return i and not i.Removed and i.kind==id end,
                    context=function() return {valid=false} end}
                require('AegisVacuum.runtime').install(G,E)
            end
            function worldItems(count)
                for i=1,count do world[i]={ID=i,kind='iron'} end
            end
        """)

    def test_idle_vacuum_does_not_scan_world_on_server_or_client(self):
        self.lua.execute("""
            worldItems(10000)
            for _,authority in ipairs({true,false}) do
                vacuumRuntime(authority);worldReads=0
                for i=1,300 do G.update(1/60) end
                assert(worldReads==0,'idle vacuum scanned the world '..worldReads..' times')
            end
        """)

    def test_indexed_nozzles_are_discovered_but_stored_spares_are_not_active(self):
        self.lua.execute("""
            vacuumRuntime(false);G.update(.01)
            local nozzle={ID=1,kind='aegisvacuum'}
            local spare={ID=2,kind='aegisvacuum',RootContainer={kind='aegisvacuumpack'}}
            indexed.aegisvacuum={nozzle,spare};world={nozzle,spare}
            for i=1,40 do G.update(.02) end
            assert(G.states[nozzle] and not G.states[spare])
            nozzle.Removed=true
            for i=1,40 do G.update(.02) end
            assert(not G.states[nozzle]);assert(worldReads==0)
        """)

    def test_vacuum_client_discovers_new_nozzles_without_luacs_item_index(self):
        self.lua.execute("""
            E.Util.GetItemsById=nil
            vacuumRuntime(false)
            local function item(id,kind)
                return {ID=id,kind=kind,Prefab={Identifier={Value=kind}}}
            end
            local spare=item(1,'aegisvacuum')
            spare.RootContainer=item(2,'aegisvacuumpack')
            local handTool=item(3,'aegiswrenchscrewdriver')
            world={spare,handTool}
            hooks.think()
            local nozzle=item(4,'aegisvacuum')
            world[#world+1]=nozzle
            for i=1,40 do hooks.think() end
            assert(G.states[nozzle] and not G.states[spare] and not G.states[handTool])
            nozzle.Removed=true
            for i=1,40 do hooks.think() end
            assert(not G.states[nozzle])
        """)

    def test_combat_client_discovers_only_combat_tools_without_luacs_item_index(self):
        self.lua.execute("""
            E.Util.GetItemsById=nil
            local function item(id) return {Prefab={Identifier={Value=id}},Components={}} end
            local tool=item('aegiscombattool')
            local handTool=item('aegiswrenchscrewdriver')
            local G=require('AegisCombat.game').new(E)
            G.authoritative=false
            G.patch=function() end
            require('AegisCombat.runtime').install(G,E)
            world={handTool}
            hooks.think()
            world[#world+1]=tool
            for i=1,40 do hooks.think() end
            assert(G.states[tool] and G.states[tool].runtimeReady)
            assert(not G.states[handTool])
        """)

    def test_only_authoritative_suction_refreshes_loot_and_finds_new_world_items(self):
        self.lua.execute("""
            local nozzle={ID=1,kind='aegisvacuum',WorldPosition={X=-10000,Y=0}}
            indexed.aegisvacuum={nozzle}
            local pack={};local picked={}
            for _,authority in ipairs({true,false}) do
                vacuumRuntime(authority);worldReads=0;picked={};world={nozzle}
                G.context=function() return {valid=true,aim=true,pack=pack,owner={}} end
                G.charge=function() return 100 end;G.spend=function() return true end
                G.muzzle=function() return {x=0,y=0} end
                G.direction=function() return {x=1,y=0} end
                G.cast=function() end
                G.insert=function(_,item) picked[item.ID]=true;item.Removed=true;return true end
                G.update(.01)
                G.pickupTarget=function(item) return item end
                for i=1,90 do
                    if i==2 then world[2]={ID=2,kind='iron',WorldPosition={X=10,Y=0}} end
                    if i==45 then world[3]={ID=3,kind='copper',WorldPosition={X=20,Y=0}} end
                    G.states[nozzle].usedAt=G.now;G.update(1/60)
                end
                if authority then
                    assert(picked[2] and picked[3],'active suction missed new loot')
                    assert(worldReads>0 and worldReads<=5,'loot refresh is not bounded')
                else assert(worldReads==0 and next(picked)==nil,'client scanned authoritative loot') end
                local reads=worldReads
                for i=1,90 do G.update(1/60) end
                assert(worldReads<=reads+1,'loot scanning continued after trigger release')
            end
        """)

    def test_nearby_ground_loot_is_not_delayed_by_distant_world_items(self):
        self.lua.execute("""
            local nozzle={ID=1,kind='aegisvacuum',WorldPosition={X=-10000,Y=0}}
            indexed.aegisvacuum={nozzle};world={nozzle}
            for i=2,5001 do world[i]={ID=i,kind='iron',WorldPosition={X=-10000,Y=0}} end
            local loose={ID=5002,kind='copper',WorldPosition={X=60,Y=0}};world[#world+1]=loose
            vacuumRuntime(true);G.update(.01)
            local pack,owner={},{}
            G.context=function() return {valid=true,aim=true,pack=pack,owner=owner} end
            G.charge=function() return 100 end;G.spend=function() return true end
            G.muzzle=function() return {x=0,y=0} end;G.direction=function() return {x=1,y=0} end
            G.cast=function() end;G.pickupTarget=function(item) return item end
            local picked=false;G.insert=function(_,item) if item==loose then picked=true end;return true end
            for i=1,90 do G.states[nozzle].usedAt=G.now;G.update(1/60) end
            assert(picked,'nearby ground loot is starved behind distant installed items')
        """)

    def test_remote_vacuum_candidates_do_not_delay_local_ground_loot(self):
        self.lua.execute("""
            local localNozzle={ID=1,kind='aegisvacuum',WorldPosition={X=-20000,Y=0}}
            local remoteNozzle={ID=2,kind='aegisvacuum',WorldPosition={X=-20000,Y=0}}
            indexed.aegisvacuum={localNozzle,remoteNozzle};world={localNozzle,remoteNozzle}
            for i=3,5002 do world[i]={ID=i,kind='installed',WorldPosition={X=-9940,Y=0}} end
            local loose={ID=5003,kind='copper',WorldPosition={X=60,Y=0}};world[#world+1]=loose
            vacuumRuntime(true);G.update(.01)
            G.context=function() return {valid=true,aim=true,pack={},owner={}} end
            G.charge=function() return 100 end;G.spend=function() return true end
            G.muzzle=function(item) return {x=item==remoteNozzle and -10000 or 0,y=0} end
            G.direction=function() return {x=1,y=0} end;G.cast=function() end
            G.pickupTarget=function(item) if item==loose then return item end end
            local picked=false;G.insert=function(_,item) picked=item==loose;item.Removed=true;return true end
            for i=1,90 do
                for _,nozzle in ipairs(indexed.aegisvacuum) do G.states[nozzle].usedAt=G.now end
                G.update(1/60)
            end
            assert(picked,'another active vacuum starved the local suction cursor')
        """)

    def test_idle_combat_tool_uses_index_instead_of_scanning_world(self):
        self.lua.execute("""
            worldItems(10000)
            local activations=0
            local tool={ID=11000,Components={}}
            G={now=0,frame=0,states={},authoritative=false,patch=function() end,
                isWeapon=function(i) return i==tool end,
                state=function() activations=activations+1;return {} end}
            require('AegisCombat.runtime').install(G,E)
            for i=1,60 do G.update(1/60) end
            indexed.aegiscombattool={tool};world[#world+1]=tool
            for i=1,60 do G.update(1/60) end
            assert(activations>0,'new indexed tool was not activated')
            assert(worldReads==0,'idle combat tool scanned the world '..worldReads..' times')
        """)

    def test_idle_audio_does_not_resolve_inventory_context(self):
        self.lua.execute("""
            local nozzle={ID=1};local contexts=0
            G={now=10,states={[nozzle]={}},remoteActiveUntil={},jobs={},pending={},
                context=function() contexts=contexts+1;return {valid=false} end}
            require('AegisVacuum.audio').install(G,{})
            for i=1,60 do G.updateAudio() end
            assert(contexts==0,'idle audio resolved inventories '..contexts..' times')
        """)
