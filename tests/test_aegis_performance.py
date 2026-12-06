from lua_support import LuaCase


class AegisAcquisitionPerformanceTests(LuaCase):
    def setUp(self):
        super().setUp()
        self.lua.execute("""
            owner={WorldPosition={X=0,Y=0},AimRefPosition={X=0,Y=0},CursorWorldPosition={X=100,Y=0},
                AnimController={InWater=false},IsKeyDown=function() return false end}
            local source={Condition=100,MaxCondition=100,HasTag=function(t) return t=='mobilebattery' end}
            local servo={Condition=100,Prefab={Identifier={Value='aegisservomodule'}}}
            suit={Components={{Name='ItemContainer',Inventory={GetItemAt=function(slot)
                if slot==2 then return servo end
            end}}}}
            E={SERVER=true,Game={RoundStarted=true},InputType={Aim=1,Use=2},
                Util={GetItemsById=function() return {} end}}
            G=require('AegisSuit.game').new(E)
            nativeVisible=G.visible
            nativeMount=G.mount
            G.owner=function() return owner end;G.equipped=function() return suit end
            G.source=function() return source end;G.mount=function() return {x=0,y=0},0,1 end
            G.visible=function() return true end;G.visibleFromTool=function() return true end
            nativeGather=G.gather;nativePerform=G.perform
            G.ally=function() return false end;G.perform=function() return true end
            scans=0
            device={ID=1,Condition=10,MaxCondition=100,WorldPosition={X=60,Y=0}}
            function candidate() return {id='i1',kind='repair',entity=device,point={x=60,y=0},damaged=true,distance=60,visible=true} end
            G.gather=function() scans=scans+1;return {candidate()} end
            state=G.state(suit);state.mode='repair'
        """)

    def test_stable_manual_target_does_not_enumerate_world_again(self):
        self.lua.execute("""
            for i=1,120 do G.update(1/60) end
            assert(state.target and state.target.entity==device and state.active)
            assert(scans==1,'stable pinned repair repeats global acquisition scans: '..scans)
        """)

    def test_wide_wall_uses_resolved_near_face_for_reach_every_tick(self):
        self.lua.execute("""
            local Core=require('AegisSuit.core')
            local face=Core.repairRange()-5
            local wall={ID=6,SectionPosition=function() return {X=face+150,Y=0} end,
                FindSectionIndex=function() return 0 end,SectionDamage=function() return 20 end}
            E.Vector2=function(x,y) return {X=x,Y=y} end
            G.visible=nativeVisible
            G.cast=function() return {kind='wall',blocker=wall,x=face,y=0} end
            G.gather=function() return {{id='w6:0',kind='weld',entity=wall,section=0,
                point={x=face,y=0},visible=true,damaged=true,distance=face}} end
            for i=1,120 do G.update(1/60) end
            assert(state.target and state.active,'reachable face dropped because section center is outside reach')
            assert(math.abs(state.target.distance-face)<1e-6)
        """)

    def assert_repair_invalidation(self, mutation):
        self.lua.execute("""
            allowed=true;device.HasAccess=function() return allowed end
            G.update(1/60);assert(state.target)
            local previous=device
            """ + mutation + """
            G.update(1/60)
            assert(not state.target and not state.active,'ineligible device remained pinned')
            device={ID=2,Condition=10,MaxCondition=100,WorldPosition={X=80,Y=0}}
            for i=1,40 do G.update(1/60) end
            assert(state.target and state.target.entity==device,'eligible alternative was not reacquired')
        """)

    def test_pinned_repair_releases_when_device_is_put_in_inventory(self):
        self.assert_repair_invalidation('device.ParentInventory={}')

    def test_pinned_repair_releases_when_access_is_revoked(self):
        self.assert_repair_invalidation('allowed=false')

    def test_grab_without_a_press_or_while_holding_does_not_scan_for_new_targets(self):
        self.lua.execute("""
            state.mode='grab'
            for i=1,60 do G.update(1/60) end
            assert(scans==0,'idle grab scans world without acquisition input')
        """)

    def test_bots_still_scan_for_threats_during_a_repair(self):
        self.lua.execute("""
            owner.IsBot=true
            for i=1,120 do G.update(1/60) end
            assert(scans>=8,'active repair stopped bot threat detection')
        """)

    def test_repair_search_is_throttled_independently_of_threats(self):
        self.lua.execute("""
            G.gather=nativeGather;owner.IsBot=true
            local deviceScans,wallScans=0,0
            E.Util.GetItemGroup=function() deviceScans=deviceScans+1;return {device} end
            E.Structure={WallList={setmetatable({}, {__index=function(_,key)
                if key=='Removed' then wallScans=wallScans+1;return true end
            end})}}
            local threats={}
            E.Character={CharacterList=threats}
            G.update(.01)
            assert(deviceScans==1 and wallScans==1 and state.target.entity==device)
            G.update(.21)
            assert(deviceScans==1 and wallScans==1,'the bot checked new repair targets before the next repair scan')
            assert(state.target.entity==device,'the bot lost its device between searches')
            local hostile={ID=2,WorldPosition={X=80,Y=0}}
            threats[1]=hostile
            G.update(.21)
            assert(deviceScans==1 and wallScans==1 and state.target.entity==hostile)
            G.update(.21)
            assert(deviceScans==2 and wallScans==2,'the bot did not refresh walls and devices together')
        """)

    def test_bot_welds_selected_section_between_full_wall_scans(self):
        self.lua.execute("""
            G.gather=nativeGather;owner.IsBot=true
            E.Util.GetItemGroup=function() return {} end
            E.Character={CharacterList={}}
            local otherSectionChecks,welds=0,0
            local wall={ID=6,HasBody=true,Prefab={},SectionCount=2,Rect={Width=96,Height=12},
                WorldPosition={X=50,Y=0},SectionPosition=function() return {X=50,Y=0} end,
                GetSection=function() return {} end}
            wall.SectionDamage=function(section)
                if section==1 then otherSectionChecks=otherSectionChecks+1;return 0 end
                return .02
            end
            E.Structure={WallList={wall}}
            G.perform=function(_,_,target)
                assert(target.entity==wall and target.section==0)
                welds=welds+1;return true
            end
            G.update(.01)
            assert(state.target and state.target.entity==wall and otherSectionChecks==1)
            G.update(.21);G.update(.21)
            assert(welds==2 and state.active,'welding paused between full scans')
            assert(otherSectionChecks==1,'the other section was scanned during the same repair interval')
            G.update(.21)
            assert(welds==3 and otherSectionChecks==2,'the full wall scan did not resume')
        """)

    def test_device_repair_starts_at_twenty_percent_damage_and_continues_to_full(self):
        self.lua.execute("""
            G.gather=nativeGather;G.perform=nativePerform
            G.patch=function() end
            E.LuaUserData={RegisterType=function() end,MakeMethodAccessible=function() end,
                MakeFieldAccessible=function() end,CreateEnumTable=function() return {Repair=1} end}
            require('AegisSuit.repair').install(G,E)
            local repairs=0
            local repairable={Name='Repairable',Item=device}
            repairable.StartRepairing=function(fixer) repairable.CurrentFixer=fixer;return true end
            repairable.StopRepairing=function() repairable.CurrentFixer=nil end
            repairable.Update=function()
                repairs=repairs+1;device.Condition=math.min(125,device.Condition+10)
                if device.Condition==125 then repairable.StopRepairing() end
            end
            device.Components={repairable}
            device.MaxCondition=125;device.Condition=101
            E.Util.GetItemGroup=function() return {device} end
            E.Structure={WallList={}}
            G.update(.01)
            assert(not state.target,'device with less than 20% damage was selected')
            assert(not G.repairDevice(owner,suit,{entity=device},.1) and repairs==0)
            device.Condition=100
            G.update(.61)
            assert(state.target and state.target.entity==device,'device with exactly 20% damage was skipped')
            G.update(.11)
            assert(state.active and device.Condition==110,'the servo did not start repairing at the threshold')
            G.update(.11);G.update(.11);G.update(.01)
            assert(repairs==3 and device.Condition==125,'the servo stopped before the native repair finished')
            assert(not state.target and not state.repairing,'completed device remained selected')
            device.Condition=95;device.ConditionPercentageRelativeToDefaultMaxCondition=95
            G.update(.61)
            assert(not state.target,'a temporary overrepair bonus raised the repair threshold')
        """)

    def test_removed_target_releases_and_next_repair_scan_can_reacquire(self):
        self.lua.execute("""
            G.update(1/60);assert(state.target)
            local first=device;first.Removed=true
            device={ID=2,Condition=10,MaxCondition=100,WorldPosition={X=80,Y=0}}
            G.update(1/60);assert(not state.target,'removed target stayed selected')
            G.update(.61)
            assert(state.target and state.target.entity==device,'the next search missed the replacement')
            G.update(.11);assert(state.active,'the servo did not engage the replacement')
        """)

    def test_acquisition_input_is_immediate_even_if_previous_scan_is_not_due(self):
        self.lua.execute("""
            state.mode='grab';state.nextScan=999
            owner.IsKeyDown=function() return true end
            G.gather=function() scans=scans+1;return {} end
            G.update(1/60)
            assert(scans==1,'grab press waited for periodic scan')
        """)

    def test_grab_rejects_distant_items_before_inspecting_native_components(self):
        self.lua.execute("""
            local scans=0
            local E={SERVER=true,Game={},Character={CharacterList={}},
                Item={ItemList={{ID=1,WorldPosition={X=10000,Y=0}},
                               {ID=2,WorldPosition={X=80,Y=0}}}}}
            local G=require('AegisSuit.game').new(E)
            G.mount=function() return {x=0,y=0} end
            G.grabbable=function(item) scans=scans+1;return true end
            G.visible=function() return true end
            local candidates=G.gather({}, {mode='grab',acquireGrab=true})
            assert(#candidates==1 and candidates[1].entity.ID==2)
            assert(scans==1,'far-away loot still enters component/mass checks')
        """)

    def test_owner_transform_is_read_once_in_update_and_fresh_outside_it(self):
        self.lua.execute("""
            local reads=0;local position={X=0,Y=0};G.mount=nativeMount
            E.LimbType={Torso=1};state.mode='repair'
            owner.AnimController.GetLimb=function()
                reads=reads+1
                return {WorldPosition=position,body={Rotation=0,Dir=1}}
            end
            G.advanceTool=function()
                G.mount(owner);G.restGoal(owner);G.mount(owner)
            end
            G.update(1/60)
            assert(reads==1,'native torso transform was fetched repeatedly inside one update: '..reads)
            position={X=100,Y=0}
            local p=G.mount(owner)
            assert(reads==2 and p.x==78,'async use retained a stale simulation transform')
        """)

    def test_update_error_cannot_leak_transform_cache_to_async_actions(self):
        self.lua.execute("""
            local position={X=0,Y=0};E.LimbType={Torso=1};state.mode='repair';G.mount=nativeMount
            owner.AnimController.GetLimb=function() return {WorldPosition=position,body={Rotation=0,Dir=1}} end
            G.advanceTool=function() G.mount(owner);error('fixture failure') end
            assert(not pcall(G.update,1/60))
            position={X=100,Y=0}
            assert(G.mount(owner).x==78,'failed update leaked cached torso into an async action')
        """)

    def test_combat_visibility_and_firing_use_the_same_advanced_arm_pose(self):
        self.lua.execute("""
            state.mode='combat'
            local enemy={ID=3,WorldPosition={X=100,Y=0}}
            state.target={id='c3',kind='combat',entity=enemy,point={x=100,y=0}}
            local version,visibleVersion=0,-1
            G.advanceTool=function() version=version+1 end
            G.visibleFromTool=function(_,_,_,planned)
                if not planned then visibleVersion=version end
                return true
            end
            G.perform=function()
                assert(visibleVersion==version,'visibility tested previous pose instead of the firing pose')
                return true
            end
            state.actionId='c3';state.readyAt=0
            G.update(1/60)
            assert(state.active)
        """)


class AegisInventoryPerformanceTests(LuaCase):
    def test_native_first_inventory_bypasses_component_enumeration(self):
        self.lua.execute("""
            local G=require('AegisSuit.game').new({Game={IsSingleplayer=true}})
            local first,second={},{}
            local scans=0
            local item=setmetatable({OwnInventory=first},{__index=function(_,key)
                if key=='Components' then
                    scans=scans+1
                    return {{Name='ItemContainer',Inventory=first},{Name='ItemContainer',Inventory=second}}
                end
            end})
            assert(G.container(item)==first and G.container(item,1)==first)
            assert(scans==0,'native first inventory went through the component list')
            assert(G.container(item,2)==second and scans==1)
            assert(G.container({Components=item.Components})==first,'missing native inventory lost the fallback')
        """)

    def test_spending_reads_the_current_battery_once_per_debit(self):
        self.lua.execute("""
            local G=require('AegisSuit.game').new({Game={IsSingleplayer=true}})
            local first={Condition=40,MaxCondition=80,HasTag=function(tag) return tag=='mobilebattery' end}
            local second={Condition=5,MaxCondition=100,HasTag=first.HasTag}
            local reads,cell=0,first
            local inv={GetItemAt=function(slot)
                assert(slot==0);reads=reads+1;return cell
            end}
            local item={OwnInventory=inv,Components={{Name='ItemContainer',Inventory=inv}}}
            assert(G.spend(item,10)==1 and first.Condition==32)
            assert(reads==1,'one debit looked up its battery more than once')
            cell=second
            assert(G.spend(item,10)==.5 and first.Condition==32 and second.Condition==0 and reads==2)
            cell=nil
            assert(G.spend(item,10)==0 and reads==3)
        """)


class AegisMotionPerformanceTests(LuaCase):
    def test_forward_geometry_is_reused_only_while_all_inputs_match(self):
        self.lua.execute("""
            local Motion=require('AegisSuit.motion');local original=Motion.pose;local calls=0
            Motion.pose=function(...) calls=calls+1;return original(...) end
            local G=require('AegisSuit.game').new({Game={IsSingleplayer=true}})
            local x,rotation=0,0;local owner={}
            G.mount=function() return {x=x,y=0},rotation,1 end
            local s={toolAngles={upper=0,lower=1,head=.2}}
            local p=G.toolPose(owner,s)
            for i=1,10 do G.toolPose(owner,s) end
            assert(calls==1,'same forward pose reconstructed repeatedly')
            x=10;local q=G.toolPose(owner,s)
            assert(calls==2 and math.abs(q.muzzle.x-p.muzzle.x-10)<1e-8,'moved mount reused stale geometry')
            s.toolAngles.upper=.5;G.toolPose(owner,s);assert(calls==3,'mutated angles reused old pose')
            rotation=.7;G.toolPose(owner,s);assert(calls==4,'rotation reused old pose')
            G.toolPose({},s);assert(calls==5,'owner transfer reused old pose')
        """)

    def test_forward_draw_pose_never_reuses_simulation_or_old_interpolated_angles(self):
        self.lua.execute("""
            local G=require('AegisSuit.game').new({Game={IsSingleplayer=false}})
            local owner={};G.mount=function(_,draw) return {x=draw and 20 or 0,y=0},0,1 end
            local s={toolAngles={upper=0,lower=1,head=0},drawAngles={upper=.5,lower=1,head=0}}
            local p=G.toolPose(owner,s);local q=G.toolPose(owner,s,true)
            assert(p.base.x==0 and q.base.x==20 and p.elbow.y~=q.elbow.y)
            local y=q.elbow.y;s.drawAngles.upper=.6
            assert(G.toolPose(owner,s,true).elbow.y~=y,'interpolated frame is stale')
        """)

    def test_joint_step_reuses_the_same_easing_factor(self):
        self.lua.execute("""
            local M=require('AegisSuit.motion')
            local original=math.exp;local calls=0
            math.exp=function(x) calls=calls+1;return original(x) end
            local a=M.step({upper=0,lower=0,head=0},{upper=1,lower=-1,head=.5},1/60)
            assert(a.upper>0 and a.lower<0 and a.head>0)
            assert(calls==1,'identical joint easing recomputed: '..calls)
        """)

    def test_stationary_rest_does_not_resolve_inverse_kinematics_every_tick(self):
        self.lua.execute("""
            local Core=require('AegisSuit.core');local Motion=require('AegisSuit.motion')
            local pose=Core.toolPose;local solved=0
            Core.toolPose=function(...) solved=solved+1;return pose(...) end
            local base={x=0,y=0};local rest={x=10,y=88};local owner={};local state={mode='off'}
            local G={now=0,mount=function() return base,0,1 end,restGoal=function() return rest end}
            Motion.install(G,{})
            for i=1,120 do G.now=i/60;G.advanceTool(owner,state,1/60) end
            assert(solved<=2,'stationary rest repeats IK: '..solved)
            local old=state.toolAngles.upper
            rest={x=-70,y=30};G.advanceTool(owner,state,1/60)
            assert(state.toolAngles.upper~=old,'changed rest pose reused obsolete IK')
        """)
