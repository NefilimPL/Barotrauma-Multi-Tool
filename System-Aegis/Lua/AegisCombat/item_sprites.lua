local U=require('AegisCombat.util')
local Factions=require('AegisSuit.factions')
local C=require('AegisCombat.config')
local M={}

function M.install(G,E)
    local paths={}
    local textures,factors={},{}
    local function track(file,texture,factor)
        local previous=textures[file]
        if previous then factors[previous]=nil end
        textures[file]=texture
        factors[texture]=factor
    end

    local function remember(sprite)
        local factor=sprite and sprite.RelativeSize
        if not factor or (factor.X==1 and factor.Y==1) then return end
        local file=sprite.FilePath.Value
        paths[file]=factor
        if sprite.Loaded then track(file,sprite.Texture,factor) end
    end

    E.LuaUserData.RegisterType('Barotrauma.ContainedItemSprite')
    E.LuaUserData.RegisterType('Microsoft.Xna.Framework.Graphics.SpriteBatch')
    E.LuaUserData.RegisterType('Microsoft.Xna.Framework.Graphics.Texture2D')
    local prefabs=E.ItemPrefab.Prefabs
    local weapon=prefabs[C.identifier]
    if weapon then remember(weapon.Sprite) end
    for _,id in ipairs(Factions.suitIds) do
        local suit=prefabs[id]
        if suit then
            remember(suit.Sprite)
            U.each(suit.ContainedSprites,function(contained) remember(contained.Sprite) end)
        end
    end

    G.patch('item-texture-loaded','Barotrauma.Sprite','LoadTexture',function(_,p)
        local file=p['file']
        local factor=paths[file]
        local texture=p.ReturnValue
        if factor and texture then track(file,texture,factor) end
    end,true,{'System.String','System.Boolean','Barotrauma.ContentPackage'})

    -- size in the XML preserves the native bounds. Apply it separately to the
    -- draw scale without touching Item.Scale, which also affects physics and offsets.
    local vector='Microsoft.Xna.Framework.Vector2'
    G.patch('item-sprite-scale','Microsoft.Xna.Framework.Graphics.SpriteBatch','Draw',function(_,p)
        local factor=factors[p['texture']]
        if not factor then return end
        local scale=p['scale']
        p['scale']=E.Vector2(scale.X*factor.X,scale.Y*factor.Y)
    end,false,{
        'Microsoft.Xna.Framework.Graphics.Texture2D',vector,
        'System.Nullable`1[[Microsoft.Xna.Framework.Rectangle, XNATypes]]',
        'Microsoft.Xna.Framework.Color','System.Single',vector,vector,
        'Microsoft.Xna.Framework.Graphics.SpriteEffects','System.Single',
    })
end

return M
