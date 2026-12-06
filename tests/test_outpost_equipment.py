from lua_support import LuaCase


class OutpostEquipmentTests(LuaCase):
    def setUp(self):
        super().setUp()
        self.lua.execute('''
            M=require('AegisCombat.outpost');hooks={}
            local function prefab(id,availability)
                return {Identifier={Value=id},DefaultPrice={},CanBeBought=true,
                    GetAverageAvailability=function() return availability end,
                    Tags={{Value='weldingequipment'}}}
            end
            combat=prefab('aegiscombattool',20);civilian=prefab('aegiscompositetool',15)
            suit=prefab('aegisservosuitcoalition',10);welder=prefab('weldingtool',4)
            backup=prefab('otherwelder',2)
            station={Info={IsOutpost=true}};ship={Info={IsOutpost=false}}
            npc={Submarine=station,IsBot=true,AIController={HasInfiniteItemSpawns=function() return false end}}
            G={patch=function(_,_,method,fn) hooks[method]=fn end}
            E={ItemPrefab={Prefabs={combat,civilian,suit,backup,welder}},
                LuaUserData={RegisterType=function() end,CreateStatic=function() return function() return {} end end}}
            M.install(G,E)
        ''')

    def test_autofill_omits_aegis_from_outposts_only(self):
        self.lua.execute('''
            local function try(prefab,sub)
                local p={itemPrefab=prefab,validContainer={Key={Item={Submarine=sub}}}}
                local result=hooks.CreateItems(nil,p)
                assert(not p.PreventExecution or result and #result==0)
                return p.PreventExecution==true
            end
            for _,prefab in ipairs({combat,civilian,suit}) do
                assert(try(prefab,station));assert(not try(prefab,ship))
            end
            assert(not try(welder,station))
        ''')

    def test_npc_spawn_falls_back_to_matching_non_aegis_prefab(self):
        self.lua.execute('''
            local objective={character=npc,IdentifiersOrTags={{Value='weldingequipment'}}}
            local p={ReturnValue=combat}
            assert(hooks.FindItemToSpawn(objective,p)==welder and p.ReturnValue==welder)
            p.ReturnValue=combat;objective.IdentifiersOrTags={{Value='aegiscombattool'}}
            assert(hooks.FindItemToSpawn(objective,p)==nil and p.ReturnValue==nil)
            p.ReturnValue=welder
            hooks.FindItemToSpawn(objective,p);assert(p.ReturnValue==welder)
            npc.IsOnPlayerTeam=true;p.ReturnValue=combat
            hooks.FindItemToSpawn(objective,p);assert(p.ReturnValue==combat)
        ''')

    def test_station_npcs_ignore_existing_aegis_gear_but_crew_can_use_it(self):
        self.lua.execute('''
            local objective={character=npc}
            for _,prefab in ipairs({combat,civilian,suit}) do
                assert(M.blockPickup(objective,{Prefab=prefab}))
            end
            assert(not M.blockPickup(objective,{Prefab=welder}))
            npc.IsOnPlayerTeam=true;assert(not M.blockPickup(objective,{Prefab=combat}))
            npc.IsOnPlayerTeam=false;npc.Submarine=ship
            assert(not M.blockPickup(objective,{Prefab=combat}))
        ''')
