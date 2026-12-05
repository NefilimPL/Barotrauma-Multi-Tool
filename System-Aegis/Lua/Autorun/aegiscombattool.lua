local modPath=...
-- Stable patch identifiers plus explicit disposal make hot reload idempotent.
if AegisCombat and AegisCombat.dispose then AegisCombat.dispose() end
for name in pairs(package.loaded) do
    if name:match('^AegisCombat%.') then package.loaded[name]=nil end
end
local G=require('AegisCombat.game').new(_G)
G.modPath=modPath
AegisCombat=G
local ok,err=pcall(function()
    require('AegisCombat.physics').install(G,_G)
    require('AegisCombat.network').install(G,_G)
    if G.authoritative then
        require('AegisCombat.shield').install(G,_G)
        require('AegisCombat.projectiles').install(G,_G)
    end
    if CLIENT then
        require('AegisCombat.audio').install(G,_G)
        require('AegisCombat.visuals').install(G,_G,modPath)
        require('AegisCombat.shield_client').install(G,_G)
    end
    require('AegisCombat.runtime').install(G,_G)
    require('AegisCombat.diagnostics').install(G,_G)
end)
if not ok then
    G.dispose()
    error('[Aegis] Initialization failed; combat system disabled: '..tostring(err))
end
if G.authoritative then
    local ready,outpostError=pcall(function() require('AegisCombat.outpost').install(G,_G) end)
    if not ready then printerror('[Aegis] Outpost equipment filtering failed: '..tostring(outpostError)) end
end
if CLIENT then
    local ready,renderError=pcall(function() require('AegisCombat.item_sprites').install(G,_G) end)
    if not ready then printerror('[Aegis] Item sprite scaling failed: '..tostring(renderError)) end
end
print('[Aegis] Combat multitool loaded (server authority: '..tostring(G.authoritative)..').')
