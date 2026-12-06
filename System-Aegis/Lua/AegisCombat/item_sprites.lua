local U=require('AegisCombat.util')
local Factions=require('AegisSuit.factions')
local C=require('AegisCombat.config')
local Vacuum=require('AegisVacuum.config')
local M={}

function M.install(G,E)
    local factors={}
    local identifiers={}
    local function remember(sprite)
        local factor=sprite and sprite.RelativeSize
        if factor and factor.X~=1 then factors[sprite]=factor.X end
    end

    E.LuaUserData.RegisterType('Barotrauma.ContainedItemSprite')
    local prefabs=E.ItemPrefab.Prefabs
    local function rememberItem(id)
        local prefab=prefabs[id]
        if not prefab then return end
        identifiers[id]=true
        remember(prefab.Sprite)
        U.each(prefab.ContainedSprites,function(contained) remember(contained.Sprite) end)
    end
    for _,id in ipairs({C.identifier,C.shieldModule,Vacuum.vacuum,Vacuum.pack,Vacuum.page}) do rememberItem(id) end
    for _,ids in pairs(Factions.ids) do
        for _,id in ipairs(ids) do rememberItem(id) end
    end
    local group='aegis.scaledSprites'
    E.Util.RegisterItemGroup(group,function(item) return identifiers[item.Prefab.Identifier.Value]==true end)

    local spriteBatch='Microsoft.Xna.Framework.Graphics.SpriteBatch'
    G.patch('place-item-preview','Barotrauma.ItemPrefab','DrawPlacing',function(prefab,p)
        local sprite=prefab.Sprite
        local factor=factors[sprite]
        if not factor then return end
        local grid=E.Submarine.MouseToWorldGrid(p['cam'],E.Submarine.MainSub)
        local scale=prefab.Scale
        local pos=E.Vector2(grid.X+sprite.size.X*scale/2,-grid.Y+sprite.size.Y*scale/2)
        sprite.Draw(p['spriteBatch'],pos,prefab.SpriteColor,E.Single(0),E.Single(scale*factor))
        p.PreventExecution=true
    end,false,{spriteBatch,'Barotrauma.Camera'})

    G.patch('move-item-preview','Barotrauma.ItemPrefab','DrawPlacing',function(prefab,p)
        local factor=factors[prefab.Sprite]
        if factor then p['scale']=E.Single(p['scale']*factor) end
    end,false,{
        spriteBatch,'Microsoft.Xna.Framework.Rectangle','System.Single','System.Single',
        'Microsoft.Xna.Framework.Graphics.SpriteEffects',
    })

    -- Both passes draw world, held and contained items. Temporarily scale only
    -- the indexed sprites and leave native physics, bounds and saves alone.
    E.LuaUserData.MakeFieldAccessible(E.LuaUserData.RegisterType('Barotrauma.Item'),'scale')
    local originals={}
    local function restore()
        for item,scale in pairs(originals) do
            item.scale=E.Single(scale)
            originals[item]=nil
        end
    end
    G.restoreItemDrawScales=restore
    local installed=false
    local function scaleForDraw()
        if not installed then return end
        restore()
        local items=E.Util.GetItemGroup(group)
        for i=#items,1,-1 do
            local item=items[i]
            if item.Removed then table.remove(items,i)
            else
                local factor=factors[item.Sprite]
                if factor and not originals[item] then
                    local scale=item.scale
                    originals[item]=scale
                    item.scale=E.Single(scale*factor)
                end
            end
        end
    end
    for _,method in ipairs({'DrawBack','DrawFront'}) do
        G.patch('scale-items-'..method,'Barotrauma.Submarine',method,scaleForDraw)
        G.patch('restore-items-'..method,'Barotrauma.Submarine',method,restore,true)
    end
    installed=true
end

return M
