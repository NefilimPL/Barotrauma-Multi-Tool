from lua_support import LuaCase


class CombatFeedbackTests(LuaCase):
    def test_actual_held_fire_cadence_is_about_twenty_percent_faster(self):
        self.lua.execute('''
            local C=require('AegisCombat.config')
            local charge,reload=C.chargeTime,C.reloadTime
            local function count(a,b)
                C.chargeTime=a;C.reloadTime=b
                local G=require('AegisCombat.game').new({})
                local component={Item={ID=1},Name='RangedWeapon'}
                local shots=0
                G.context=function() return {valid=true,aim=true,damage=true,mode='combat'} end
                G.canSpend=function() return true end;G.spend=function() return true end
                G.fire=function() shots=shots+1 end
                for i=0,1800 do G.now=i/60;G.frame=i;G.use(component,nil,1/60) end
                return shots
            end
            local old=count(.12,.34)
            local current=count(charge,reload)
            C.chargeTime=charge;C.reloadTime=reload
            ratio=current/old
        ''')
        self.assertGreater(self.lua.globals().ratio,1.15)
        self.assertLess(self.lua.globals().ratio,1.26)

    def test_snapshot_keeps_trail_but_never_links_it_through_a_wall(self):
        self.lua.execute('''
            local G={now=0,cast=function() return nil end}
            local E={CLIENT=true,Game={IsSingleplayer=false},Timer={GetTime=function() return 0 end},
                Networking={Receive=function(name,fn) if name:find('snapshot') then receive=fn end end}}
            require('AegisCombat.network').install(G,E)
            local trail={{x=0,y=0,age=0}}
            G.remote={epoch=100,rings={{id=4,x=0,y=0,trail=trail}},shields={}}
            local function packet(sequence)
                local u32,u16,single={100,sequence},{0,1,4},{10,0,1,0,7200,6,.1,10}
                local a,b,c=0,0,0
                return {ReadUInt32=function() a=a+1;return u32[a] end,
                    ReadUInt16=function() b=b+1;return u16[b] end,
                    ReadSingle=function() c=c+1;return single[c] end,ReadByte=function() return 1 end}
            end
            receive(packet(1));assert(G.remote.rings[1].trail==trail)
            assert(G.remote.rings[1].speed==7200,'snapshot lost inherited projectile velocity')
            G.cast=function() return {kind='wall'} end
            receive(packet(2));assert(G.remote.rings[1].trail==nil)
        ''')

    def test_clients_see_fast_rings_before_the_next_snapshot(self):
        self.lua.execute('''
            local Core=require('AegisCombat.core')
            local Network=require('AegisCombat.network')
            local packets,handlers={},{}
            local function start(name)
                local values,cursor={},0
                local function write(value) values[#values+1]=value end
                local function read()
                    cursor=cursor+1
                    local value=values[cursor]
                    assert(value~=nil,'unexpected end of combat packet')
                    return value
                end
                return {name=name, WriteUInt32=write,WriteUInt16=write,WriteByte=write,
                    WriteBoolean=write,WriteSingle=write, ReadUInt32=read,ReadUInt16=read,
                    ReadByte=read,ReadBoolean=read,ReadSingle=read}
            end
            local timer={GetTime=function() return 1 end}
            local server={now=1,states={},rings={},direction=function() return {},0 end}
            Network.install(server,{SERVER=true,Game={IsMultiplayer=true},Timer=timer,Networking={
                Start=start,Send=function(message) packets[#packets+1]=message end}})
            local client={now=4}
            Network.install(client,{CLIENT=true,Game={IsSingleplayer=false},Timer=timer,
                Networking={Receive=function(name,fn) handlers[name]=fn end}})
            local ring=Core.ring({x=50,y=20},{x=1,y=0},0,{x=2100,y=0});ring.id=42
            local state={item={ID=7}}
            server.sendSnapshot()
            server.event('shot',state,ring,ring)
            server.now=2;server.rings={ring};server.sendSnapshot()
            server.now=3;server.rings={};server.sendSnapshot()
            server.event('shot',state,ring,ring)
            server.now=4;server.sendSnapshot()
            local function deliver(n) handlers[packets[n].name](packets[n]) end
            deliver(2)
            assert(client.remote.rings[1].speed==ring.speed,'client waited for the periodic snapshot')
            assert(client.remote.ringsReceived==client.now and not client.remote.received,
                'projectile launch refreshed the shield snapshot')
            deliver(1)
            assert(#client.remote.rings==1,'an older snapshot erased a newly launched projectile')
            deliver(3)
            assert(#client.remote.rings==1 and client.remote.rings[1].speed==ring.speed,
                'authoritative correction duplicated the launch or lost momentum')
            deliver(4);deliver(6);deliver(5)
            assert(#client.remote.rings==0,'a late launch resurrected an already removed ring')
        ''')

    def test_fast_projectile_keeps_the_existing_held_fire_cadence_and_range(self):
        self.lua.execute('''
            local C=require('AegisCombat.config')
            local G=require('AegisCombat.game').new({})
            local gun={ID=1};local component={Item=gun,Name='RangedWeapon'}
            G.context=function() return {valid=true,aim=true,damage=true,mode='combat'} end
            G.canSpend=function() return true end;G.spend=function() return true end
            shots=0;G.fire=function() shots=shots+1 end
            for i=0,120 do G.now=i/60;G.frame=i;G.use(component,nil,1/60) end
            local Core=require('AegisCombat.core')
            local ring=Core.ring({x=0,y=0},{x=1,y=0},0)
            Core.advanceRing(ring,.1,function() end)
            assert(ring.x>=500,'ring took over a tenth of a second to travel five meters')
            Core.advanceRing(ring,1,function() end)
            assert(ring.x==3200 and not ring.alive,'faster ring changed its ordinary range')
        ''')
        self.assertGreaterEqual(self.lua.globals().shots,4)

    def test_trail_preserves_the_actual_ricochet_corner_and_stays_bounded(self):
        self.lua.execute('''
            local C=require('AegisCombat.core')
            local ring=C.ring({x=0,y=0},{x=1,y=0},0)
            ring.speed=200
            C.advanceRing(ring,.1,function(a,b)
                if b.x>10 then return {t=(10-a.x)/(b.x-a.x),x=10,y=0,nx=-1,ny=0,kind='wall'} end
            end)
            assert(ring.trail and #ring.trail>=3)
            assert(ring.trail[2].x==10,'trail cut across a reflected path')
            for i=1,100 do C.advanceRing(ring,.01,function() end) end
            assert(#ring.trail<=12)
        ''')

    def test_terminal_wall_hit_has_an_event_and_character_hit_has_impulse(self):
        self.lua.execute('''
            local Core=require('AegisCombat.core')
            local gun={};local target={}
            local G={damageEnabled=function() return true end,state=function() return {} end,
                findShield=function() return nil end,
                cast=function() return {t=.5,x=5,y=0,kind=kind,target=target,nx=-1,ny=0} end,
                event=function(event) lastEvent=event end,
                damage=function(_,_,_,_,_,stun,impulse) deliveredStun=stun;deliveredImpulse=impulse end}
            require('AegisCombat.projectiles').install(G,{})
            function fire(kindValue,retention)
                kind=kindValue
                local r=Core.ring({x=0,y=0},{x=1,y=0},0)
                r.weapon=gun;r.bouncesLeft=0;r.damageMultiplier=retention or 1
                G.rings={r};G.updateRings(.02)
            end
            fire('wall');assert(lastEvent=='wallhit','last wall contact was silent')
            fire('character')
            assert(deliveredImpulse and deliveredImpulse.x>=30 and deliveredImpulse.y==0)
            -- The standard assault rifle round has a base stun of .25 seconds.
            assert(deliveredStun>.25 and deliveredStun<=.30,
                'direct ring stun should be slightly above the assault rifle baseline')
            local directImpulse,directStun=deliveredImpulse.x,deliveredStun
            fire('character',.85)
            assert(deliveredImpulse.x==directImpulse*.85 and deliveredStun==directStun*.85)
        ''')

    def test_impact_stun_and_impulse_pass_through_native_friendly_fire_gate(self):
        self.lua.execute('''
            local G={}
            local E={Vector2=setmetatable({Zero={X=0,Y=0}},{__call=function(_,x,y) return {X=x,Y=y} end}),
                AfflictionPrefab={Prefabs={burn={Instantiate=function(n) return n end},
                    stun={Instantiate=function(n) return {kind='stun',strength=n} end}}}}
            require('AegisCombat.physics').install(G,E)
            G.damage({AddDamage=function(_,afflictions,stun,_,impulse,attacker)
                assert(stun==0 and attacker==owner,'native stun bypassed friendly-fire protection')
                assert(afflictions[2].kind=='stun' and afflictions[2].strength==.35)
                actualImpulse=impulse
            end},{x=1,y=2},owner,1,0,.35,{x=7,y=0})
        ''')
        self.assertEqual(self.lua.eval('actualImpulse.X'),7)

    def test_audio_is_spatial_and_only_runs_on_event(self):
        self.lua.execute('''
            local G={};local E={Vector2=function(x,y) return {X=x,Y=y} end,
                SoundPlayer={PlaySound=function(tag,position) calls=(calls or 0)+1;soundTag=tag;soundPosition=position end}}
            require('AegisCombat.audio').install(G,E)
            G.playCombatSound('shot',{x=12,y=34})
            assert(soundTag=='aegis_shot' and soundPosition.X==12 and soundPosition.Y==34)
            G.playCombatSound('wallhit',{x=4,y=8});assert(soundTag=='aegis_wallhit')
            G.playCombatSound('hit',{x=4,y=8});assert(soundTag=='aegis_bodyhit')
            G.playCombatSound('arc',{x=4,y=8});assert(soundTag=='aegis_arc')
            G.playCombatSound('unknown',{x=0,y=0})
        ''')
        self.assertEqual(self.lua.globals().calls,4)
