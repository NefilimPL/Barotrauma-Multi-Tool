local U=require('AegisCombat.util')
local Factions=require('AegisSuit.factions')
local C=require('AegisCombat.config')
local Vacuum=require('AegisVacuum.config')
local M={}

function M.install(G,E)
    local factors={}
    local function remember(sprite)
        local factor=sprite and sprite.RelativeSize
        if factor and factor.X~=1 then factors[sprite]=factor.X end
    end

    E.LuaUserData.RegisterType('Barotrauma.ContainedItemSprite')
    local prefabs=E.ItemPrefab.Prefabs
    local function rememberItem(id)
        local prefab=prefabs[id]
        if not prefab then return end
        remember(prefab.Sprite)
        U.each(prefab.ContainedSprites,function(contained) remember(contained.Sprite) end)
    end
    for _,id in ipairs({C.identifier,C.shieldModule,Vacuum.vacuum,Vacuum.pack,Vacuum.page}) do rememberItem(id) end
    for _,ids in pairs(Factions.ids) do
        for _,id in ipairs(ids) do rememberItem(id) end
    end

    local spriteBatch='Microsoft.Xna.Framework.Graphics.SpriteBatch'
    local nullableFloat='System.Nullable`1[System.Single]'
    local nullableColor='System.Nullable`1[[Microsoft.Xna.Framework.Color, XNATypes]]'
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

    G.patch('body-sprite-scale','Barotrauma.PhysicsBody','Draw',function(_,p)
        local factor=factors[p['sprite']]
        if factor then p['scale']=E.Single(p['scale']*factor) end
    end,false,{
        spriteBatch,'Barotrauma.Sprite','Microsoft.Xna.Framework.Color',nullableFloat,
        'System.Single','System.Boolean','System.Boolean','System.Nullable`1[[Microsoft.Xna.Framework.Vector2, XNATypes]]',
    })

    -- Shelved or attached items can use Item.Draw without passing through PhysicsBody.Draw.
    -- Use the backing field during the base draw only, avoiding Scale's physics and layout setter.
    E.LuaUserData.MakeFieldAccessible(E.LuaUserData.RegisterType('Barotrauma.Item'),'scale')
    local static=E.LuaUserData.CreateEnumTable('FarseerPhysics.BodyType').Static
    local drawing,originalScales={},{}
    local function enlarge(item,factor)
        local scale=item.scale
        originalScales[item]=scale
        item.scale=E.Single(scale*factor)
    end
    local function restore(item)
        local scale=originalScales[item]
        if not scale then return end
        item.scale=E.Single(scale)
        originalScales[item]=nil
    end
    G.patch('restore-item-sprite-scale','Barotrauma.Item','DrawDecorativeSprites',restore)

    local function draw(item,p,hasBlur)
        if drawing[item] then return end
        local factor=factors[item.Sprite]
        if not factor or originalScales[item] or (item.body and item.body.BodyType~=static) then return end
        drawing[item]=true
        local ok,err=pcall(function()
            enlarge(item,factor)
            local batch,editing,back=p['spriteBatch'],p['editing'],p['back']
            local color,depth=p['overrideColor'],p['overrideDepth']
            if hasBlur then item.Draw(batch,editing,back,color,depth,p['highlightBlurDistance'])
            else item.Draw(batch,editing,back,color,depth) end
        end)
        restore(item)
        drawing[item]=nil
        p.PreventExecution=true
        if not ok then error(err,0) end
    end
    local drawTypes={spriteBatch,'System.Boolean','System.Boolean',nullableColor,nullableFloat}
    if not pcall(G.patch,'static-item-sprite-scale','Barotrauma.Item','Draw',draw,false,drawTypes) then
        drawTypes[6]=nullableFloat
        G.patch('static-item-sprite-scale','Barotrauma.Item','Draw',function(item,p) draw(item,p,true) end,false,drawTypes)
    end

    G.patch('contained-item-sprite-scale','Barotrauma.Items.Components.ItemContainer','DrawContainedItems',function(container,p)
        if drawing[container] then return end
        local changed={}
        local ok,err=pcall(function()
            U.each(container.Inventory.AllItems,function(item)
                local factor=factors[item.Sprite]
                if factor and not originalScales[item] then
                    changed[#changed+1]=item
                    enlarge(item,factor)
                end
            end)
            if #changed==0 then return end
            drawing[container]=true
            container.DrawContainedItems(p['spriteBatch'],p['itemDepth'],p['overrideColor'])
        end)
        for _,item in ipairs(changed) do restore(item) end
        drawing[container]=nil
        if #changed>0 then p.PreventExecution=true end
        if not ok then error(err,0) end
    end)
end

return M
