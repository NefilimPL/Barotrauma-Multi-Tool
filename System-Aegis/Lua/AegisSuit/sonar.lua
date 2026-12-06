local U=require('AegisCombat.util')
local C=require('AegisSuit.config')
local M={}
function M.install(G,E)
    local modes=E.LuaUserData.CreateEnumTable('Barotrauma.Items.Components.Sonar+Mode')
    local watched={}
    local function component(item,state)
        if not item or item.Removed then return end
        local entry=watched[item]
        if not entry then
            local sonar=U.component(item,'Sonar')
            if not sonar then return end
            entry={component=sonar}
            watched[item]=entry
        end
        entry.state=state
        return entry.component
    end
    local function setNative(sonar,powered,minerals,mode)
        local voltage=powered and 1 or 0
        if sonar.Voltage~=voltage then sonar.Voltage=voltage end
        if sonar.IsActive~=powered then sonar.IsActive=powered end
        if sonar.UseMineralScanner~=minerals then sonar.UseMineralScanner=minerals end
        if mode and sonar.CurrentMode~=mode then sonar.CurrentMode=mode end
    end
    function G.readSonar(item,state)
        return component(item,state),state.sonarPowered==true
    end
    function G.syncSonar(item,state,dt)
        local sonar=component(item,state)
        if not sonar then state.sonarPowered=false;return nil,false end
        local powered=false
        if state.sonar then
            local owner=state.owner or G.owner(item)
            if owner and not owner.IsDead and not owner.IsUnconscious and G.equipped(owner)==item then
                local charge=G.authoritative and G.energy(item) or (state.charge or G.energy(item))
                powered=charge>0
                if G.authoritative and dt and powered then
                    local cost=C.sonarRate*(state.sonarActive==false and .25 or 1)*dt
                    G.spend(item,cost)
                    powered=charge>cost or G.energy(item)>0
                end
            end
        end
        local mode=state.sonar and (state.sonarActive==false and modes.Passive or modes.Active) or nil
        setNative(sonar,powered,powered and state.minerals==true and state.sonarActive~=false,mode)
        state.sonarPowered=powered
        return sonar,powered
    end
    function G.stopSonar(item,state)
        local entry=watched[item]
        local sonar=entry and entry.component or (not item.Removed and U.component(item,'Sonar'))
        if sonar and not item.Removed then setNative(sonar,false,false,modes.Passive) end
        if state then state.sonar=false;state.sonarPowered=false end
        watched[item]=nil
    end
    function G.toggleSonar(owner,item)
        if not G.authoritative or G.equipped(owner)~=item or owner.IsUnconscious or not U.component(item,'Sonar') then return false end
        local state=G.state(item)
        if not state.sonar and G.energy(item)<=0 then return false end
        state.sonar=not state.sonar
        G.syncSonar(item,state)
        return true
    end
    function G.setSonarMode(owner,item,active)
        if not G.authoritative or G.equipped(owner)~=item or owner.IsUnconscious or
            G.energy(item)<=0 or not U.component(item,'Sonar') then return false end
        local state=G.state(item);state.sonar=true;state.sonarActive=active==true
        G.syncSonar(item,state);return true
    end
    function G.toggleMinerals(owner,item)
        local sonar=U.component(item,'Sonar')
        if not G.authoritative or G.equipped(owner)~=item or owner.IsUnconscious or G.energy(item)<=0 or
            not sonar or not sonar.HasMineralScanner then return false end
        local s=G.state(item)
        s.minerals=not (s.minerals==true and s.sonarActive~=false)
        s.sonar=true;s.sonarActive=true
        G.syncSonar(item,s);return true
    end
    function G.updateSonar(owner,item,state,dt)
        G.syncSonar(item,state,dt)
    end
    function G.clearSonars()
        for item,entry in pairs(watched) do G.stopSonar(item,entry.state) end
    end
end
return M
