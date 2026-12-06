local U=require('AegisCombat.util')
local C=require('AegisCombat.config')
local Core=require('AegisCombat.core')
local N={}
function N.install(G,E)
    local snapshotName=C.protocol..'.snapshot'
    local eventName=C.protocol..'.effect'
    local eventIDs={charge=1,shot=2,hit=3,bounce=4,shieldhit=5,['break']=6,contact=7,wallhit=8,arc=9}
    G.eventNames={};for name,id in pairs(eventIDs) do G.eventNames[id]=name end
    G.authoritative=E.SERVER or E.Game.IsSingleplayer
    G.remote={shields={},rings={}}
    local sequence,lastSequence=0,-1
    local epoch=math.floor(E.Timer.GetTime()*1000)%4294967296
    local lastEpoch,oldEpochs=nil,{}
    local function canBroadcast()
        return E.SERVER and not E.CLIENT and E.Game.IsMultiplayer
    end
    local function writeRing(message,r)
        message.WriteUInt16(r.id);message.WriteSingle(r.x);message.WriteSingle(r.y)
        message.WriteSingle(r.dx);message.WriteSingle(r.dy);message.WriteSingle(r.speed)
        message.WriteSingle(r.radius);message.WriteSingle(r.age);message.WriteSingle(r.distance)
        message.WriteByte(r.bouncesLeft)
    end
    local function readRing(message)
        return {id=message.ReadUInt16(),x=message.ReadSingle(),y=message.ReadSingle(),
            dx=message.ReadSingle(),dy=message.ReadSingle(),speed=message.ReadSingle(),
            radius=message.ReadSingle(),age=message.ReadSingle(),distance=message.ReadSingle(),
            bouncesLeft=message.ReadByte(),damageMultiplier=1,alive=true}
    end
    local function acceptEpoch(incomingEpoch)
        if incomingEpoch==lastEpoch then return true end
        if oldEpochs[incomingEpoch] then return false end
        if lastEpoch then oldEpochs[lastEpoch]=true end
        lastEpoch=incomingEpoch;lastSequence=-1
        return true
    end
    function G.event(kind,s,position,detail)
        local point=type(position)=='table' and position or U.point(position)
        local endpoint=kind=='arc' and detail or nil
        local _,angle=G.direction(s.item)
        if point.nx and point.ny then angle=Core.angle(point.nx,point.ny) end
        if G.onEffect then G.onEffect(kind,point,angle,s.item.ID,endpoint) end
        if not canBroadcast() then return end
        local message=E.Networking.Start(eventName)
        message.WriteByte(eventIDs[kind]);message.WriteUInt16(s.item.ID)
        message.WriteSingle(point.x);message.WriteSingle(point.y);message.WriteSingle(angle)
        if kind=='arc' then message.WriteSingle(endpoint.x);message.WriteSingle(endpoint.y) end
        if kind=='shot' then
            message.WriteBoolean(detail~=nil)
            if detail then
                message.WriteUInt32(epoch);message.WriteUInt32(sequence)
                writeRing(message,detail)
            end
        end
        E.Networking.Send(message)
    end
    if E.CLIENT then
        local function receiveLaunch(incomingEpoch,launchSequence,ring)
            if G.authoritative or not acceptEpoch(incomingEpoch) or lastSequence>launchSequence then return end
            if G.remote.epoch~=incomingEpoch then G.remote={shields={},rings={},epoch=incomingEpoch} end
            local remote=G.remote
            local received=remote.ringsReceived or remote.received or -100
            if G.now-received>=.5 then remote.rings={} end
            for _,r in ipairs(remote.rings) do if r.id==ring.id then return end end
            if #remote.rings>=C.maxRings then return end
            ring.launchSequence=launchSequence
            remote.rings[#remote.rings+1]=ring
            remote.ringsReceived=G.now
        end
        -- No custom client-to-server firing or damage messages exist. The native
        -- synchronized character inputs and CustomInterface own all requests.
        E.Networking.Receive(eventName,function(message)
            local kind=G.eventNames[message.ReadByte()]
            local id=message.ReadUInt16()
            local point={x=message.ReadSingle(),y=message.ReadSingle()}
            local angle=message.ReadSingle()
            local endpoint
            if kind=='arc' then endpoint={x=message.ReadSingle(),y=message.ReadSingle()} end
            -- A fast shot can end between the periodic snapshots. Seed the
            -- visual prediction directly from the authoritative shot event.
            if kind=='shot' and message.ReadBoolean() then
                local incomingEpoch,launchSequence=message.ReadUInt32(),message.ReadUInt32()
                receiveLaunch(incomingEpoch,launchSequence,readRing(message))
            end
            -- Multiplayer firing is simulated on the server; the native client
            -- weapon Use is suppressed. Reproduce its small recoil locally.
            if kind=='shot' and not G.authoritative and E.Entity then
                G.recoil(E.Entity.FindEntityByID(id))
            end
            if kind and G.onEffect then G.onEffect(kind,point,angle,id,endpoint) end
        end)
        E.Networking.Receive(snapshotName,function(message)
            local incomingEpoch=message.ReadUInt32()
            local seq=message.ReadUInt32()
            local count=message.ReadUInt16()
            if count>128 then return end
            local shields={}
            for i=1,count do
                local id=message.ReadUInt16()
                shields[#shields+1]={id=id,x=message.ReadSingle(),y=message.ReadSingle(),angle=message.ReadSingle(),
                    radius=C.shieldRadius,halfAngle=C.shieldHalfAngle,energy=message.ReadSingle(),charges=message.ReadByte()}
            end
            local ringCount=message.ReadUInt16()
            if ringCount>C.maxRings then return end
            local rings={}
            for i=1,ringCount do rings[i]=readRing(message) end
            if not acceptEpoch(incomingEpoch) then return end
            if seq>lastSequence then
                lastSequence=seq
                -- Preserve the short visual trail across positional corrections.
                -- Reset it on reload/teleport or if correction crosses a wall.
                if G.remote.epoch==incomingEpoch then
                    local previous={}
                    for _,r in ipairs(G.remote.rings) do previous[r.id]=r end
                    for _,r in ipairs(rings) do
                        local old=previous[r.id]
                        if old and old.trail and math.abs(old.x-r.x)+math.abs(old.y-r.y)<96
                            and (not G.cast or not G.cast(old,r,0,nil,true)) then r.trail=old.trail end
                        previous[r.id]=nil
                    end
                    -- A snapshot written before the shot cannot decide whether
                    -- that ring is still alive, even if it arrives after launch.
                    for _,old in ipairs(G.remote.rings) do
                        if previous[old.id] and old.alive and old.launchSequence and seq<=old.launchSequence
                            and #rings<C.maxRings then rings[#rings+1]=old end
                    end
                end
                G.remote={shields=shields,rings=rings,received=G.now,epoch=incomingEpoch}
            end
        end)
    end
    local nextSnapshot=0
    function G.sendSnapshot()
        if not canBroadcast() or G.now<nextSnapshot then return end
        nextSnapshot=G.now+C.snapshotInterval
        sequence=sequence+1
        local shields={}
        for _,s in pairs(G.states) do
            if s.shield and #shields<128 then shields[#shields+1]=s end
        end
        local message=E.Networking.Start(snapshotName)
        message.WriteUInt32(epoch);message.WriteUInt32(sequence);message.WriteUInt16(#shields)
        for _,s in ipairs(shields) do
            message.WriteUInt16(s.item.ID)
            message.WriteSingle(s.shield.x);message.WriteSingle(s.shield.y);message.WriteSingle(s.shield.angle)
            message.WriteSingle(G.source(s.item,0).condition)
            message.WriteByte(G.shieldCharges(s.item))
        end
        message.WriteUInt16(#G.rings)
        for _,r in ipairs(G.rings) do writeRing(message,r) end
        E.Networking.Send(message)
    end
end
return N
