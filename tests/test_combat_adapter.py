from xml.etree import ElementTree as ET

from lua_support import ROOT, LuaCase


class CombatAdapterTests(LuaCase):
    def test_handheld_welding_ray_can_hit_the_fixture_of_a_broken_wall(self):
        for filename in ('aegis_combat.xml', 'aegis_tools.xml'):
            for tool in ET.parse(ROOT / 'System-Aegis' / filename).getroot().iter('RepairTool'):
                if float(tool.get('structurefixamount', '0')) > 0:
                    with self.subTest(filename=filename):
                        self.assertNotEqual(tool.get('repairthroughholes', 'false').lower(), 'true')

    def test_shield_and_shot_spend_the_same_physical_source(self):
        self.lua.execute('insert(0,20,false);installShield();G.spend(gun,0,1);G.shieldDebit(gun,4)')
        self.assertEqual(self.lua.eval('gun.OwnInventory.GetItemAt(0).Condition'),15)
        self.assertEqual(self.lua.eval('gun.OwnInventory.GetItemAt(1).Condition'),80)

    def test_bot_combat_permission_is_automatic_but_player_checkbox_is_preserved(self):
        self.lua.execute('''
            G=require('AegisCombat.game').new({InvSlotType={RightHand=1,LeftHand=2},InputType={Aim=1}})
            local damage={Name='LightComponent',IsOn=false}
            gun.Components={damage}
            local combat={Identifier={Value='combat'},Weapon=gun,Enemy={}}
            bot={IsBot=true,Inventory={GetItemInLimbSlot=function() return gun end},
                IsKeyDown=function() return true end,AIController={ObjectiveManager={CurrentObjective=combat}}}
            local ctx=G.context(gun,bot)
            assert(ctx.damage and ctx.mode=='combat','bot still requires the player checkbox')
            assert(not damage.IsOn,'bot changed the saved player preference')
            AI.activeCombat[bot]=combat
            bot.AIController.ObjectiveManager.CurrentObjective={Identifier={Value='fix leak'}}
            ctx=G.context(gun,bot)
            assert(ctx.damage and ctx.mode=='weld','concurrent threat must not turn welding into firing')
            combat.IsCompleted=true
            assert(not G.context(gun,bot).damage,'completed combat still authorized shield')
            bot.IsBot=false
            assert(not G.context(gun,bot).damage,'player bypassed damage checkbox')
        ''')

    def setUp(self):
        super().setUp()
        self.lua.execute('''
            G = require('AegisCombat.game').new({})
            AI = require('AegisCombat.ai')
            gun = {Prefab={Identifier={Value='aegiscombattool'}},ID=42,Condition=100,Components={}}
            local slots = {}
            gun.OwnInventory={GetItemAt=function(i) return slots[i] end}
            function installShield()
                slots[1]={Prefab={Identifier={Value='aegisshieldmodule'}},Condition=100,MaxCondition=100}
            end
            function insert(i,energy,rod)
                slots[i]={ConditionPercentage=energy,Condition=energy,MaxCondition=100,
                    HasTag=function(tag) return (rod and tag=='reactorfuel') or (not rod and tag=='mobilebattery') end}
            end
        ''')

    def test_debit_only_selected_inventory_slot(self):
        self.lua.execute('insert(0,20,false); insert(1,60,true); G.spend(gun,0,4)')
        self.assertEqual(self.lua.eval('gun.OwnInventory.GetItemAt(0).Condition'), 16)
        self.assertEqual(self.lua.eval('gun.OwnInventory.GetItemAt(1).Condition'), 60)

    def test_game_item_does_not_have_objective_identifier_property(self):
        self.lua.execute("setmetatable(gun,{__index=function(_,key) if key=='Identifier' then error('Item has no Identifier') end end})")
        self.assertTrue(self.lua.eval('G.isWeapon(gun)'))

    def test_held_multitool_reuses_components_and_reads_live_modes(self):
        self.lua.execute('''
            local reads,handReads=0,0
            local cutter={Name='Pump',IsOn=false}
            local controller={Name='Controller',State=false}
            local permission={Name='LightComponent',IsOn=false}
            local lamp={Name='LightComponent',IsOn=false,IsActive=false}
            local weld={Name='RepairTool'}
            local components={cutter,controller,permission,lamp,weld}
            gun.Components=nil
            setmetatable(gun,{__index=function(_,key)
                if key=='Components' then reads=reads+1;return components end
            end})
            local owner={Inventory={GetItemInLimbSlot=function()
                handReads=handReads+1;return gun
            end},IsKeyDown=function() return false end}
            gun.ParentInventory={Owner=owner}
            local E={InvSlotType={RightHand=1,LeftHand=2},InputType={Aim=1},
                Hook={Add=function() end},Util={GetItemsById=function() return {gun} end},
                LuaUserData={CreateEnumTable=function() return {Both=1} end,
                    RegisterType=function() end,MakeFieldAccessible=function() end,
                    IsTargetType=function() return true end}}
            G=require('AegisCombat.game').new(E)
            G.patch=function() end
            require('AegisCombat.runtime').install(G,E)
            G.update(.01)
            assert(G.states[gun].lamp==lamp and G.toolComponent(gun,'weld')==weld)
            assert(weld.UsableIn==1 and weld.CharacterUsable)
            local initialReads=reads
            handReads=0
            for _=1,10 do G.update(.01) end
            assert(handReads==20,'held slots were read twice per tick')
            cutter.IsOn=true;assert(G.context(gun).mode=='cut')
            permission.IsOn=true;assert(G.context(gun).mode=='combat')
            controller.State=true;assert(G.context(gun).mode=='extinguish')
            assert(reads==initialReads,'runtime and input enumerated cached components')
        ''')

    def test_slot_one_does_not_make_empty_gun_loaded(self):
        self.lua.execute('insert(1,100,false)')
        self.assertFalse(self.lua.eval('G.powered(gun,0)'))
        self.assertTrue(self.lua.eval('G.powered(gun,1)'))

    def test_partial_battery_cannot_fund_a_complete_shot(self):
        self.lua.execute('insert(0,.4,false)')
        self.assertFalse(self.lua.eval('G.canSpend(gun,0,1)'))
        self.assertTrue(self.lua.eval('G.canSpend(gun,0,.01)'))

    def test_owner_transition_cancels_partial_charge(self):
        self.lua.execute('''
            state=G.state(gun); state.owner={ID=1};state.chargeStarted=5
            G.transition(state,{owner={ID=2},mode='combat'})
        ''')
        self.assertIsNone(self.lua.globals().state.chargeStarted)

    def test_mode_transition_cancels_partial_charge(self):
        self.lua.execute('''
            state=G.state(gun);state.mode='combat';state.chargeStarted=5
            G.transition(state,{owner=nil,mode='weld'})
        ''')
        self.assertIsNone(self.lua.globals().state.chargeStarted)

    def test_stale_queued_combat_does_not_win_over_welding(self):
        self.lua.execute('''
            operator={IsBot=true,AIController={ObjectiveManager={CurrentObjective={
                Identifier={Value='fix leaks'},CurrentSubObjective={Identifier={Value='fix leak'},
                    CurrentSubObjective={Identifier={Value='operate item'},Component={Item=gun}}}}}}}
        ''')
        self.assertEqual(self.lua.eval('AI.task(operator,gun)'), 'weld')

    def test_resupply_subtask_prevents_firing(self):
        self.lua.execute('''
            operator={IsBot=true,AIController={ObjectiveManager={CurrentObjective={
                Identifier={Value='combat'},Weapon=gun,Enemy={},
                CurrentSubObjective={Identifier={Value='contain item'}}}}}}
        ''')
        self.assertEqual(self.lua.eval('AI.task(operator,gun)'), 'idle')

    def test_stale_resupply_completes_only_the_containment_subtask(self):
        self.lua.execute('''
            local access={}
            local E={LuaUserData={
                RegisterType=function(name) return name end,
                MakePropertyAccessible=function(name,property)
                    access[name]=access[name] or {};access[name][property]=true
                end}}
            G.patch=function() end
            AI.install(G,E)
            insert(0,20,false)

            for _,reason in ipairs({'order changed','deadline exceeded'}) do
                local previousOrder={IsCompleted=false,Abandon=false}
                local manager={CurrentObjective=reason=='order changed' and {} or previousOrder}
                local bot={IsBot=true,AIController={ObjectiveManager=manager}}
                local childProperties={IsCompleted=false,Abandon=false}
                local child=setmetatable({}, {
                    __index=childProperties,
                    __newindex=function(_,key,value)
                        local descriptor=access['Barotrauma.AIObjectiveContainItem']
                        assert(descriptor and descriptor[key], 'userdata member '..key..' cannot be assigned to')
                        childProperties[key]=value
                    end})
                local state=G.state(gun)
                state.resupply=child
                state.resupplyParent=previousOrder
                state.resupplyRoot=previousOrder
                state.resupplyDeadline=5
                G.now=reason=='deadline exceeded' and 6 or 0

                AI.update(state,{bot=true,owner=bot})
                assert(child.IsCompleted and not child.Abandon, reason)
                assert(not previousOrder.IsCompleted and not previousOrder.Abandon, reason)
                assert(not state.resupply and not state.resupplyRoot and not state.resupplyParent
                    and not state.resupplyDeadline, reason)
            end
        ''')

    def test_unknown_task_is_idle(self):
        self.lua.execute("operator={IsBot=true,AIController={ObjectiveManager={CurrentObjective={Identifier={Value='unknown'}}}}}")
        self.assertEqual(self.lua.eval('AI.task(operator,gun)'), 'idle')

    def test_actual_operate_cutter_task_is_recognized(self):
        self.lua.execute('''
            operator={AIController={ObjectiveManager={CurrentObjective={Identifier={Value='operate item'},
                Component={Item=gun,Name='RepairTool',StructureFixAmount=-.55,ExtinguishAmount=0}}}}}
        ''')
        self.assertEqual(self.lua.eval('AI.task(operator,gun)'),'cut')

    def test_separate_instances_have_separate_cooldowns(self):
        self.lua.execute("other={ID=43};G.state(gun).brokenUntil=12")
        self.assertEqual(self.lua.eval('G.state(other).brokenUntil'), 0)

    def test_one_tool_activation_and_debit_per_frame(self):
        self.lua.execute('''
            insert(0,20,false)
            weld={Item=gun,Name='RepairTool'};cut={Item=gun,Name='RepairTool'};ext={Item=gun,Name='RepairTool'}
            gun.Components={weld,cut,ext}
            G.context=function() return {valid=true,aim=true,mode='weld',damage=false} end
            assert(G.use(weld,nil,.1))
            assert(not G.use(weld,nil,.1))
            assert(not G.use(cut,nil,.1))
            assert(not G.use(ext,nil,.1))
        ''')
        self.assertAlmostEqual(self.lua.eval('gun.OwnInventory.GetItemAt(0).Condition'),19.98)

    def test_damage_disabled_never_starts_combat_charge(self):
        self.lua.execute('''
            insert(0,20,false)
            ranged={Item=gun,Name='RangedWeapon'}
            G.context=function() return {valid=true,aim=true,mode='idle',damage=false} end
            assert(not G.use(ranged,nil,1))
        ''')
        self.assertIsNone(self.lua.eval('G.state(gun).chargeStarted'))

    def test_same_frame_cannot_switch_from_welding_to_combat(self):
        self.lua.execute('''
            insert(0,20,false)
            weld={Item=gun,Name='RepairTool'};ranged={Item=gun,Name='RangedWeapon'}
            gun.Components={weld}
            G.context=function() return {valid=true,aim=true,mode='weld',damage=true} end
            assert(G.use(weld,nil,.1))
            G.context=function() return {valid=true,aim=true,mode='combat',damage=true} end
            G.use(ranged,nil,.1)
        ''')
        self.assertIsNone(self.lua.eval('G.state(gun).chargeStarted'))

    def test_charge_then_cooldown_prevents_replayed_use(self):
        self.lua.execute('''
            insert(0,20,false); shots=0
            ranged={Item=gun,Name='RangedWeapon'}
            G.context=function() return {valid=true,aim=true,mode='combat',damage=true} end
            G.fire=function() shots=shots+1 end
            G.use(ranged,nil,.01);G.now=.26;G.use(ranged,nil,.01)
            for i=1,20 do G.use(ranged,nil,.01) end
        ''')
        self.assertEqual(self.lua.globals().shots,1)
        self.assertEqual(self.lua.eval('gun.OwnInventory.GetItemAt(0).Condition'),19)

    def test_rejected_native_component_calls_do_not_cancel_bot_charge(self):
        self.lua.execute('''
            insert(0,20,false);shots=0
            ranged={Item=gun,Name='RangedWeapon'};weld={Item=gun,Name='RepairTool'}
            gun.Components={ranged,weld}
            G.fire=function() shots=shots+1 end
            G.context=function() return {bot=true,valid=true,aim=true,mode='combat',damage=true} end
            G.use(ranged,nil,.016)
            G.context=function() return {bot=true,valid=true,aim=true,mode='idle',damage=true} end
            G.use(weld,nil,.016);G.use(ranged,nil,.016)
            G.now=.26;G.frame=G.frame+1
            G.context=function() return {bot=true,valid=true,aim=true,mode='combat',damage=true} end
            G.use(ranged,nil,.016)
        ''')
        self.assertEqual(self.lua.globals().shots,1)

    def test_cleanup_clears_shield_tracking(self):
        self.lua.execute('G.clearShieldTracking=function() cleared=true end;G.cleanup()')
        self.assertTrue(self.lua.globals().cleared)

    def test_shield_behind_closed_wall_does_not_intercept(self):
        self.lua.execute('''
            G.patch=function() end
            G.friendly=function() return false end
            G.cast=function() return {t=.5,kind='wall'} end
            G.state(gun).shield={x=0,y=0,radius=10,angle=0,halfAngle=1.05}
            gun.WorldPosition={X=0,Y=0}
            require('AegisCombat.shield').install(G,{})
            result=G.findShield({x=20,y=0},{x=0,y=0},nil,nil)
        ''')
        self.assertIsNone(self.lua.globals().result)


class LeakReachTests(LuaCase):
    def test_bot_uses_the_engines_reach_api_for_near_and_far_leaks(self):
        self.lua.execute('''
            local act,added,called
            local gun,tool={}, {Name='RepairTool'}
            gun.Components={tool}
            local bot={Inventory={FindItemByTag=function() return gun end},
                AnimController={AimSourceWorldPos={}}}
            local range=240
            local function check(useModern)
                local reach=function(character) assert(character==bot);called=useModern and 'tool' or 'legacy';return range end
                tool.CalculateReach=useModern and reach or nil
                local legacy=setmetatable({}, {__index=function(_,key)
                    if useModern then error('cannot access field '..key..' of AIObjectiveFixLeak') end
                    return function(component,character) assert(component==tool);return reach(character) end
                end})
                local E={AIObjectiveFixLeak=legacy,Identifier={Empty={}},
                    LuaUserData={HasMember=function(o,key) return o[key]~=nil end,
                        RegisterType=function(name) return name end,MakePropertyAccessible=function() end},
                    AIObjectiveGoTo=function() return {kind='move'} end,
                    AIObjectiveOperateItem=function(component)
                        assert(component==tool);return {kind='weld'}
                    end}
                local G={isWeapon=function(item) return item==gun end,canSpend=function() return true end,
                    powered=function() return true end,patch=function(id,_,_,fn)
                        if id=='ai-electric-welder' then act=fn end
                    end}
                require('AegisCombat.ai').install(G,E)
                local distance=range-1
                local point=setmetatable({}, {__sub=function()
                    return {LengthSquared=function() return distance*distance end}
                end})
                local o={character=bot,Leak={WorldPosition=point,Open=1},
                    AddSubObjective=function(child) added=child end}
                local p={}
                act(o,p)
                assert(p.PreventExecution and added.kind=='weld')
                assert(called==(useModern and 'tool' or 'legacy'))
                distance=range+1
                act(o,{})
                assert(added.kind=='move' and added.UseDistanceRelativeToAimSourcePos
                    and added.CloseEnough==range*.9)
            end
            check(true)
            check(false)
        ''')
