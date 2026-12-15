local U={}
function U.each(collection,fn)
    if not collection then return end
    if type(collection)=='table' then for _,value in ipairs(collection) do fn(value) end
    else for value in collection do fn(value) end end
end
function U.id(entity)
    if not entity then return '' end
    local id=entity.Identifier
    return id and tostring(id.Value or id):lower() or ''
end
function U.itemId(item)
    return item and item.Prefab and tostring(item.Prefab.Identifier.Value):lower() or ''
end
function U.eachItemById(E,identifiers,fn)
    local getItems=E.Util and E.Util.GetItemsById
    if type(getItems)=='function' then
        for _,id in ipairs(identifiers) do U.each(getItems(id),fn) end
        return
    end
    -- Some LuaCs installations do not expose the prefab index.
    local wanted={}
    for _,id in ipairs(identifiers) do wanted[id]=true end
    U.each(E.Item and E.Item.ItemList,function(item)
        if not item.Removed and wanted[U.id(item.Prefab)] then fn(item) end
    end)
end
function U.patch(E,patches,id,class,method,fn,phase,types)
    local patch={id,class,method,phase,types}
    patch.callback=fn
    local function run(...)
        if patch.callback then return patch.callback(...) end
    end
    if types then E.Hook.Patch(id,class,method,types,run,phase)
    else E.Hook.Patch(id,class,method,run,phase) end
    patches[#patches+1]=patch
end
function U.clearPatches(E,patches)
    for i=#patches,1,-1 do
        local patch=patches[i]
        -- Some LuaCs builds leave a native callback registered after RemovePatch.
        patch.callback=nil
        if patch[5] then pcall(E.Hook.RemovePatch,patch[1],patch[2],patch[3],patch[5],patch[4])
        else pcall(E.Hook.RemovePatch,patch[1],patch[2],patch[3],patch[4]) end
        patches[i]=nil
    end
end
function U.powerSources(E)
    local api=E.Util
    -- Share the source index across the equipment autorun module instances.
    local state=api.__aegisPowerSources
    if not state then
        state={pending={}};api.__aegisPowerSources=state
        -- LuaCs adds new items to registered groups and clears them at round end.
        -- Build once, rather than walking the entire level for every low-power bot.
        local function isSource(item)
            return not item.Removed and (item.HasTag('mobilebattery') or item.HasTag('reactorfuel'))
        end
        if not pcall(api.RegisterItemGroup,'aegis.powerSources',isSource) then
            -- Some LuaCs builds call pairs on the native ItemList when registering a group.
            state.indexedSources={}
            local function track(item)
                if isSource(item) then state.indexedSources[#state.indexedSources+1]=item end
            end
            U.each(E.Item and E.Item.ItemList,track)
            E.Hook.Add('item.created','aegis.sources.index',track)
        end
        E.Hook.Add('roundEnd','aegis.sources.clear',function()
            state.pending={}
            if state.indexedSources then state.indexedSources={} end
        end)
        for _,change in ipairs({
            {'AddTag','tag',{'Barotrauma.Identifier'}},
            {'ReplaceTag','newTag',{'Barotrauma.Identifier','Barotrauma.Identifier'}},
            {'set_Tags','value',{'System.String'}},
        }) do
            E.Hook.Patch('aegis.sources.'..change[1],'Barotrauma.Item',change[1],change[3],function(item,p)
                for tag in tostring(p[change[2]] or ''):lower():gmatch('[^,]+') do
                    tag=tag:match('^%s*(.-)%s*$')
                    if tag=='mobilebattery' or tag=='reactorfuel' then state.pending[item]=true end
                end
            end,E.Hook.HookMethodType.After)
        end
    end
    local sources=state.indexedSources or api.GetItemGroup('aegis.powerSources')
    local known
    if next(state.pending) then
        known={};for _,source in ipairs(sources) do known[source]=true end
    end
    for item in pairs(state.pending) do
        state.pending[item]=nil
        if not item.Removed and (item.HasTag('mobilebattery') or item.HasTag('reactorfuel')) then
            -- Defer until after item.created so changes during construction cannot duplicate entries.
            if not known[item] then sources[#sources+1]=item;known[item]=true end
        end
    end
    return sources
end
function U.component(item,name,index)
    local result,n=nil,0
    U.each(item and item.Components,function(c)
        if tostring(c.Name):lower()==name:lower() then
            n=n+1;if n==(index or 1) then result=c end
        end
    end)
    return result
end
function U.point(v) return {x=v.X,y=v.Y} end
return U
