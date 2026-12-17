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

    def test_supply_index_accepts_an_item_list_that_luacs_cannot_register(self):
        self.lua.execute('''
            local hooks,reads={},0
            local cell={HasTag=function(tag) return tag=='mobilebattery' end}
            local E={Item={ItemList=function(_,previous)
                if not previous then reads=reads+1;return cell end
            end},Util={RegisterItemGroup=function() error('table expected, got userdata') end},
                Hook={Add=function(event,_,fn) hooks[event]=fn end,Patch=function() end,HookMethodType={After=2}}}
            local U=require('AegisCombat.util')
            assert(U.powerSources(E)[1]==cell)
            assert(U.powerSources(E)[1]==cell and reads==1)
            hooks.roundEnd()
            local fuel={HasTag=function(tag) return tag=='reactorfuel' end}
            hooks['item.created'](fuel)
            assert(U.powerSources(E)[1]==fuel and #U.powerSources(E)==1)
        ''')

    def test_supply_index_recovers_when_registered_group_disappears(self):
        self.lua.execute('''
            local U=require('AegisCombat.util')
            local cell={HasTag=function(tag) return tag=='mobilebattery' end}
            local hooks,lookups,reads={},0,0
            local E={Item={ItemList=function(_,previous)
                if not previous then reads=reads+1;return cell end
            end},Util={RegisterItemGroup=function() end,GetItemGroup=function()
                lookups=lookups+1
                if lookups==1 then return {} end
                error("couldn't find the specified groupName")
            end},Hook={Add=function(event,_,fn) hooks[event]=fn end,Patch=function() end,HookMethodType={After=2}}}
            assert(#U.powerSources(E)==0)
            assert(U.powerSources(E)[1]==cell)
            assert(U.powerSources(E)[1]==cell and reads==1 and lookups==2)
            hooks.roundEnd()
            local fuel={HasTag=function(tag) return tag=='reactorfuel' end}
            hooks['item.created'](fuel)
            assert(U.powerSources(E)[1]==fuel and #U.powerSources(E)==1)
        ''')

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

    def test_mining_prefers_powered_aegis_and_only_arms_it_while_aiming(self):
        self.lua.execute('''
            insert(0,20,false)
            local hooks,equipped={},false
            local manager={}
            local bot={IsBot=true,Inventory={GetItemInLimbSlot=function() return equipped and gun end},
                AIController={ObjectiveManager=manager},IsKeyDown=function() return true end}
            local order={Identifier={Value='mineminerals'},character=bot,DebugTag='mineminerals (Mining)'}
            manager.CurrentObjective=order
            local E={InvSlotType={RightHand=1,LeftHand=2},InputType={Aim=1,Shoot=2}}
            E.LuaUserData={RegisterType=function() end}
            G=require('AegisCombat.game').new(E)
            local cutter={Name='RepairTool',Item=gun}
            gun.Components={{Name='RepairTool',Item=gun},cutter}
            G.patch=function(id,_,_,fn) hooks[id]=fn end
            require('AegisCombat.mining').install(G,E,AI,function() return gun end,function(character,item)
                assert(character==bot and item==gun)
                equipped=true
                return true
            end)
            hooks['mining-select'](order)
            local tag={Value='plasmacutter'}
            assert(hooks['mining-cutter'](gun,{tag=tag}))
            assert(not hooks['mining-cutter']({},{tag=tag}),'ordinary cutter classification was replaced')
            assert(AI.task(bot,gun)=='idle')
            hooks['mining-aim'](bot,{inputType=2,held=true})
            assert(equipped)
            hooks['mining-selection-end'](order)
            assert(not hooks['mining-cutter'](gun,{tag=tag}),'classification leaked to other objectives')
            assert(G.use(cutter,bot,.1) and not G.use(gun.Components[1],bot,.1))
            order.CurrentSubObjective={}
            assert(AI.task(bot,gun)=='idle','the bot cut during a mining subtask')
            order.CurrentSubObjective=nil
            G.frame=G.frame+2
            assert(AI.task(bot,gun)=='idle','mining kept a stale cutter trigger')
            insert(0,0,false)
            bot.Inventory.FindItemByIdentifier=function() end
            hooks['mining-select'](order)
            assert(not hooks['mining-cutter'](gun,{tag=tag}),'the empty multitool blocked a fallback')
        ''')

    def test_mining_uses_the_composite_cutter_variant_for_its_fuel(self):
        self.lua.execute('''
            local hooks={}
            local fuel={Condition=20,HasTag=function(tag) return tag=='mobilebattery' end}
            local tool={Prefab={Identifier={Value='aegiscompositetool'}},Condition=100,Components={}}
            tool.OwnInventory={GetItemAt=function() return fuel end}
            for i=1,6 do tool.Components[i]={Name='RepairTool',Item=tool} end
            local E={InvSlotType={RightHand=1,LeftHand=2},InputType={Aim=1,Shoot=2}}
            local manager={}
            local bot={IsBot=true,AIController={ObjectiveManager=manager},HasEquippedItem=function() return true end,
                IsKeyDown=function() return true end,
                Inventory={FindItemByIdentifier=function() return tool end}}
            local order={Identifier={Value='mineminerals'},character=bot,DebugTag='mineminerals (Mining)'}
            manager.CurrentObjective=order
            G=require('AegisCombat.game').new(E)
            G.patch=function(id,_,_,fn) hooks[id]=fn end
            require('AegisCombat.mining').install(G,E,AI,function() end)
            hooks['mining-select'](order)
            hooks['mining-aim'](bot,{inputType=2,held=true})
            hooks['mining-selection-end'](order)
            for i,component in ipairs(tool.Components) do
                local p={user=bot}
                assert(hooks['mining-composite-mode'](component,p)==(i==5) and p.PreventExecution)
            end
            local backup={Name='RepairTool',StructureFixAmount=-1,Item={HasTag=function(tag) return tag=='cuttingequipment' end}}
            local p={user=bot}
            assert(hooks['mining-composite-mode'](backup,p)==false and p.PreventExecution)
            manager.CurrentObjective={}
            p={user=bot}
            hooks['mining-composite-mode'](tool.Components[1],p)
            assert(not p.PreventExecution,'the saved mode must apply again after mining')
        ''')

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
            local gun,tool={Condition=100}, {Name='RepairTool'}
            gun.Components={tool}
            local vanillaTool={Name='RepairTool',IsEmpty=function() return false end}
            local vanilla={Condition=100,HasTag=function() return true end,Components={vanillaTool}}
            local bot={Inventory={FindItemByTag=function() return vanilla end,
                    FindItemByIdentifier=function() return gun end,
                    FindAllItems=function() return {vanilla,gun} end},
                AnimController={AimSourceWorldPos={}}}
            local range=240
            local function check(useModern)
                local reach=function(character) assert(character==bot);called=useModern and 'tool' or 'legacy';return range end
                tool.CalculateReach=useModern and reach or nil
                local legacy=setmetatable({}, {__index=function(_,key)
                    if useModern then error('cannot access field '..key..' of AIObjectiveFixLeak') end
                    return function(component,character) assert(component==tool);return reach(character) end
                end})
                local charged=true
                local E={AIObjectiveFixLeak=legacy,Identifier={Empty={}},
                    LuaUserData={HasMember=function(o,key) return o[key]~=nil end,
                        RegisterType=function(name) return name end,MakePropertyAccessible=function() end},
                    AIObjectiveGoTo=function() return {kind='move'} end,
                    AIObjectiveOperateItem=function(component)
                        assert(component==(charged and tool or vanillaTool));return {kind='weld'}
                    end}
                vanillaTool.CalculateReach=tool.CalculateReach
                local G={isWeapon=function(item) return item==gun end,canSpend=function() return charged end,
                    powered=function() return charged end,patch=function(id,_,_,fn)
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
                if useModern then
                    charged=false
                    distance=range-1
                    act(o,{})
                    assert(added.kind=='weld' and not added.AbortCondition(),
                        'an empty Aegis interrupts a fueled welder')
                end
            end
            check(true)
            check(false)
        ''')
