from lua_support import LuaCase


class VacuumTransactionTests(LuaCase):
    def setUp(self):
        super().setUp()
        self.lua.execute("""
            local C=require('AegisVacuum.config')
            pack={};vacuum={};battery={Condition=50,MaxCondition=100};owner={}
            ctx={valid=true,pack=pack,vacuum=vacuum,owner=owner}
            source={kind='source',Condition=100,MaxCondition=100,AllowDeconstruct=true,parent=pack,
                Prefab={DeconstructItems={{ItemIdentifier='copper',Amount=2,MinCondition=0,MaxCondition=1,
                    OutConditionMin=1,OutConditionMax=1,RequiredOtherItem={},Commonness=1,
                    IsValidDeconstructor=function() return true end}}}}
            loot={source};queue={};removed={};children={}
            G={alive=true,now=0,pending={},jobs={},reserved={}}
            G.context=function() return ctx end
            G.is=function(item,id) return item==vacuum and id==C.vacuum end
            G.charge=function() return battery.Condition end
            G.source=function() return battery end
            G.spend=function(_,cost) if battery.Condition<cost then return false end;battery.Condition=battery.Condition-cost;return true end
            G.has=function(p,item) return item.parent==p end
            G.contents=function() return loot end
            G.children=function(item) return item==source and children or {} end
            G.records=function(items) local out={};for _,i in ipairs(items) do out[#out+1]={kind=i.kind} end;return out end
            G.canSalvageFit=function() return true end
            G.hasSpawnRoom=function() return true end
            G.reserveSpawns=function() return function() end end
            G.ensureSpace=function() return true end
            G.pages=function() return {} end
            G.freeSlots=function() return {{inv={}},{inv={}},{inv={}}} end
            G.insert=function(p,item) item.parent=p;loot[#loot+1]=item;return true end
            E={ItemPrefab={Prefabs={copper={Health=100}}},Entity={Spawner={
                AddItemToSpawnQueue=function(prefab,inv,condition,quality,callback)
                    queue[#queue+1]=function() local p={parent=pack,Condition=condition};callback(p);return p end
                end,
                AddItemToRemoveQueue=function(item) removed[item]=true end}}}
            require('AegisVacuum.salvage').install(G,E)
            job={ctx=ctx,items={source},index=1,done=0,skipped=0};G.jobs[pack]=job
        """)

    def test_original_survives_until_all_products_exist(self):
        self.lua.execute("""
            G.processSalvage(job)
            assert(#queue==2 and not removed[source] and G.pending[pack])
            queue[1]();assert(not removed[source])
            queue[2]();assert(removed[source] and job.done==1 and not G.pending[pack])
        """)

    def assert_products_inherit_ownership(self, modern):
        self.lua.execute("""
            local modern=...
            local seed=modern and 'OriginalLocationSeed' or 'OriginalOutpost'
            local spawned=modern and 'SpawnedInNonPlayerOutpostOrSubmarine' or 'SpawnedInCurrentOutpost'
            source.Removed=false;source.StolenDuringRound=true;source.AllowStealing=false
            source[seed]='item-home';source[spawned]=true
            if modern then source.AllowSellingIfSpawnedInCurrentOutpost=true end
            setmetatable(source,{__index=function(_,name) error('unknown native item field '..name) end})

            G.processSalvage(job)
            local first,second=queue[1](),queue[2]()
            assert(job.done==1 and removed[source] and not G.pending[pack])
            for _,product in ipairs({first,second}) do
                assert(product[seed]=='item-home' and product[spawned]==true)
                assert(product.StolenDuringRound==true and product.AllowStealing==false)
                if modern then assert(product.AllowSellingIfSpawnedInCurrentOutpost==true) end
            end
        """, modern)

    def test_products_inherit_ownership_after_the_companion_update(self):
        self.assert_products_inherit_ownership(modern=True)

    def test_products_inherit_legacy_outpost_ownership(self):
        self.assert_products_inherit_ownership(modern=False)

    def test_missing_spawn_callback_unlocks_pack_and_rolls_back_partial_output(self):
        self.lua.execute("""
            local outstanding=0
            G.reserveSpawns=function(count)
                outstanding=outstanding+count
                return function(amount) outstanding=outstanding-(amount or 1) end
            end
            G.processSalvage(job)
            local first=queue[1]()
            G.processSalvage(job)
            assert(G.pending[pack] and not removed[first], 'job aborted while callbacks can still arrive')
            G.now=10
            G.processSalvage(job)
            assert(not G.jobs[pack] and not G.pending[pack], 'backpack is still busy')
            assert(not G.reserved[source] and not removed[source] and removed[first])
            assert(battery.Condition==50 and outstanding==0)
            assert(G.salvageProgress(pack).phase=='interrupted')

            assert(G.startSalvage(ctx))
            G.processSalvage(G.jobs[pack])
            local nextTransaction=G.pending[pack]
            assert(nextTransaction and outstanding==2)
            local late=queue[2]()
            assert(removed[late] and G.pending[pack]==nextTransaction and outstanding==2)
        """)

    def test_salvage_effect_only_plays_after_successful_commit(self):
        self.lua.execute("""
            effects=0;G.salvageEffect=function(device) assert(device==vacuum);effects=effects+1 end
            G.processSalvage(job);assert(effects==0);queue[1]();queue[2]();assert(effects==1)
        """)

    def test_unequip_or_reload_rolls_back_products_and_refunds_battery(self):
        self.lua.execute("""
            G.processSalvage(job);local p1=queue[1]()
            G.alive=false
            local p2=queue[2]()
            assert(not removed[source] and removed[p1] and removed[p2])
            assert(battery.Condition==50 and not G.pending[pack] and not G.reserved[source])
        """)

    def test_unbreakable_nested_content_is_evacuated_before_casing_removal(self):
        self.lua.execute("""
            local child={kind='unbreakable',parent=source};children={child}
            G.processSalvage(job)
            assert(child.parent==pack and not removed[child] and not removed[source])
            queue[1]();queue[2]()
            assert(removed[source] and not removed[child] and child.parent==pack)
        """)

    def test_protected_container_and_its_contents_stay_out_of_salvage(self):
        self.lua.execute("""
            local container={kind='crate',parent=pack}
            local inside={kind='wrench',parent=container}
            loot={source,container}
            G.jobs[pack]=nil
            G.children=function(item) return item==container and {inside} or {} end
            G.id=function(item) return item.kind end
            G.filterRules=function() return {protected={crate=true}} end
            assert(G.startSalvage(ctx))
            local items=G.jobs[pack].items
            assert(#items==1 and items[1]==source)
        """)

    def test_no_space_preserves_original_and_does_not_charge(self):
        self.lua.execute("""
            G.ensureSpace=function() return false end
            G.processSalvage(job)
            assert(#queue==0 and not removed[source] and battery.Condition==50)
        """)

    def test_no_entity_ids_preserves_source_and_does_not_debit_power(self):
        self.lua.execute("""
            G.hasSpawnRoom=function(count) assert(count==2);return false end
            G.processSalvage(job)
            assert(#queue==0 and not removed[source] and not G.pending[pack] and battery.Condition==50)
            assert(G.salvageProgress(pack).phase=='full')
        """)

    def test_missing_native_output_slots_do_not_reserve_or_debit(self):
        self.lua.execute("""
            G.freeSlots=function() return {{inv={}}} end
            G.reserveSpawns=function() error('unverified native destinations were reserved') end
            G.processSalvage(job)
            assert(#queue==0 and not removed[source] and not G.pending[pack] and battery.Condition==50)
            assert(G.salvageProgress(pack).phase=='full')
        """)

    def test_skipped_recipes_advance_in_bounded_batches_with_visible_progress(self):
        self.lua.execute("""
            job.items={}
            for i=1,100 do job.items[i]={parent=pack,AllowDeconstruct=false,MaxCondition=100} end
            G.processSalvage(job)
            assert(job.index>2 and job.index<=33,'unsupported items still take one whole interval each')
            local p=G.salvageProgress(pack)
            assert(p.total==100 and p.processed==job.skipped and p.done==0 and p.phase=='working')
            for i=1,5 do G.processSalvage(job) end
            p=G.salvageProgress(pack)
            assert(not G.jobs[pack] and p.processed==100 and p.skipped==100 and p.phase=='complete')
            assert(#queue==0 and battery.Condition==50)
        """)

    def test_low_battery_retains_reason_and_completed_counts(self):
        self.lua.execute("""
            job.done=3;job.skipped=2;battery.Condition=0
            G.processSalvage(job)
            local p=G.salvageProgress(pack)
            assert(not G.jobs[pack] and p.phase=='power' and p.done==3 and p.skipped==2)
        """)

    def test_last_success_is_complete_even_when_it_spends_remaining_energy(self):
        self.lua.execute("""
            battery.Condition=require('AegisVacuum.config').salvageCost
            G.processSalvage(job);queue[1]();queue[2]();G.processSalvage(job)
            local p=G.salvageProgress(pack)
            assert(p.phase=='complete' and p.done==1 and p.processed==p.total)
        """)

    def test_cancelled_old_callbacks_cannot_restore_cleared_results(self):
        self.lua.execute("""
            G.processSalvage(job)
            ctx.valid=false;G.processSalvage(job)
            assert(G.salvageProgress(pack).phase=='interrupted')
            G.cancelSalvage();G.salvageResults={}
            assert(not G.pending[pack] and not G.reserved[source],'reset left the pack reserved')
            queue[1]();queue[2]()
            assert(G.salvageProgress(pack)==nil,'old callback restored reset status')
            assert(not removed[source] and battery.Condition==50)
        """)
