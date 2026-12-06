local U=require('AegisCombat.util')
local C=require('AegisCombat.config')
local Factions=require('AegisSuit.factions')
local M={}

local equipment={[C.identifier]=true,aegiscompositetool=true}
for _,id in ipairs(Factions.suitIds) do equipment[id]=true end

local function restricted(prefab)
    return equipment[U.id(prefab)]==true
end

local function isOutpost(sub)
    return sub and sub.Info and sub.Info.IsOutpost
end

local function isOutpostNPC(character)
    return character and character.IsBot and not character.IsOnPlayerTeam and isOutpost(character.Submarine)
end

function M.blockPickup(objective,item)
    return item and restricted(item.Prefab) and isOutpostNPC(objective.character)
end

function M.install(G,E)
    local emptyItems
    G.patch('outpost-autofill','Barotrauma.AutoItemPlacer','CreateItems',function(_,p)
        if not restricted(p['itemPrefab']) then return end
        if not emptyItems then
            local assembly=E.SERVER and 'DedicatedServer' or 'Barotrauma'
            local function native(name) return '['..name..', '..assembly..']' end
            local pair='System.Collections.Generic.KeyValuePair`2['..
                native('Barotrauma.Items.Components.ItemContainer')..','..native('Barotrauma.PreferredContainer')..']'
            E.LuaUserData.RegisterType(pair)
            local list='System.Collections.Generic.List`1['..native('Barotrauma.Item')..']'
            E.LuaUserData.RegisterType(list)
            emptyItems=E.LuaUserData.CreateStatic(list)
        end
        local container=p['validContainer'].Key
        if isOutpost(container.Item.Submarine) then
            p.PreventExecution=true
            return emptyItems()
        end
    end)

    G.patch('outpost-npc-resupply','Barotrauma.AIObjectiveGetItem','FindItemToSpawn',function(objective,p)
        if not restricted(p.ReturnValue) or not isOutpostNPC(objective.character) then return end
        local tags={}
        U.each(objective.IdentifiersOrTags,function(tag) tags[tostring(tag.Value):lower()]=true end)
        local level=E.Level and E.Level.Loaded
        local difficulty=level and level.Difficulty or 0
        local bot=objective.character.AIController
        local replacement,best,infinite=nil,0,false
        U.each(E.ItemPrefab.Prefabs,function(prefab)
            if infinite or restricted(prefab) then return end
            local matches=tags[U.id(prefab)]
            if not matches then
                U.each(prefab.Tags,function(tag) if tags[tostring(tag.Value):lower()] then matches=true end end)
            end
            if matches then
                infinite=bot.HasInfiniteItemSpawns(prefab.Identifier)
                local availability=prefab.DefaultPrice and prefab.CanBeBought and prefab.GetAverageAvailability(difficulty) or 0
                if infinite or not replacement or availability>best then replacement,best=prefab,availability end
            end
        end)
        p.ReturnValue=replacement
        return replacement
    end,true)
end

return M
