local Core=require('AegisVacuum.core')
local Recipes=require('AegisVacuum.recipes')
local C=Core.config
local M={}
local spawnTimeout=1
function M.install(G,E)
    G.salvageResults={}
    local hasLocationSeed
    local function copyOwnership(product,item)
        if hasLocationSeed==nil then
            -- The Companion Update renamed the native item provenance fields.
            hasLocationSeed=pcall(function() return item.OriginalLocationSeed end)
        end
        product.StolenDuringRound=item.StolenDuringRound
        product.AllowStealing=item.AllowStealing
        if hasLocationSeed then
            product.OriginalLocationSeed=item.OriginalLocationSeed
            product.SpawnedInNonPlayerOutpostOrSubmarine=item.SpawnedInNonPlayerOutpostOrSubmarine
            product.AllowSellingIfSpawnedInCurrentOutpost=item.AllowSellingIfSpawnedInCurrentOutpost
        else
            product.OriginalOutpost=item.OriginalOutpost
            product.SpawnedInCurrentOutpost=item.SpawnedInCurrentOutpost
        end
    end
    local function stopJob(job,phase)
        G.jobs[job.ctx.pack]=nil
        job.finalPhase=phase
        G.salvageResults[job.ctx.pack]={total=#job.items,processed=job.done+job.skipped,
            done=job.done,skipped=job.skipped,phase=phase}
    end
    function G.salvageProgress(pack)
        local job=G.jobs[pack]
        if job then return {total=#job.items,processed=job.done+job.skipped,done=job.done,skipped=job.skipped,
            phase=job.finalPhase or (G.pending[pack] and 'products') or job.waiting or 'working'} end
        return G.salvageResults[pack]
    end
    function G.startSalvage(ctx)
        if not ctx.valid or not G.is(ctx.vacuum,C.vacuum) or G.charge(ctx.vacuum)<=0 or G.jobs[ctx.pack] or G.pending[ctx.pack] then return false end
        local protected=G.filterRules and G.filterRules(ctx.pack).protected or {}
        local skip=next(protected) and function(item) return protected[G.id(item)] end
        local items=Core.snapshot(G.contents(ctx.pack),G.children,skip)
        G.jobs[ctx.pack]={ctx=ctx,items=items,index=1,done=0,skipped=0}
        G.salvageResults[ctx.pack]=nil
        return true
    end
    local function rollback(tx)
        for _,product in ipairs(tx.products) do
            if not product.Removed then E.Entity.Spawner.AddItemToRemoveQueue(product) end
        end
        if tx.battery and not tx.battery.Removed then
            tx.battery.Condition=math.min(tx.battery.MaxCondition,tx.battery.Condition+tx.debit)
        end
    end
    local function finish(tx)
        local pack=tx.ctx.pack
        local ctx=G.alive and not tx.cancelled and not tx.job.finalPhase and G.context(tx.ctx.vacuum,tx.ctx.owner)
        local valid=ctx and ctx.valid and ctx.pack==pack
            and not tx.item.Removed and G.has(ctx.pack,tx.item)
        for _,p in ipairs(tx.products) do
            if p.Removed or not G.has(tx.ctx.pack,p) then valid=false end
        end
        if valid then
            -- Spawns and removal are consumed by the same native spawner pass;
            -- only complete source or complete products survive a campaign save.
            E.Entity.Spawner.AddItemToRemoveQueue(tx.item)
            tx.job.done=tx.job.done+1
        else rollback(tx);tx.job.skipped=tx.job.skipped+1 end
        G.reserved[tx.item]=nil;G.pending[pack]=nil
        if tx.cancelled then G.jobs[pack]=nil
        elseif tx.job.finalPhase and G.alive then stopJob(tx.job,tx.job.finalPhase) end
        if valid and G.salvageEffect then G.salvageEffect(tx.ctx.vacuum) end
    end
    local function expire(tx)
        tx.expired=true
        tx.release(tx.remaining)
        finish(tx)
    end
    function G.cancelSalvage()
        for _,tx in pairs(G.pending) do
            if tx.job then
                tx.cancelled=true
                expire(tx)
            end
        end
    end
    function G.processSalvage(job)
        local pending=G.pending[job.ctx.pack]
        -- Native spawns rejected by the destination can omit the callback.
        if pending and G.now>=pending.deadline then
            job.finalPhase='interrupted'
            expire(pending)
            return
        end
        local ctx=G.context(job.ctx.vacuum,job.ctx.owner)
        if not ctx.valid or ctx.pack~=job.ctx.pack then
            if pending then job.finalPhase='interrupted' else stopJob(job,'interrupted') end
            return
        end
        if pending then return end
        if not job.items[job.index] then stopJob(job,job.noSpace and 'full' or 'complete');return end
        if G.charge(ctx.vacuum)<C.salvageCost then stopJob(job,'power');return end
        local item,plan
        -- Unsupported/missing inputs need no spawner transaction. Skip a bounded
        -- batch rather than making a large material-only pack look stalled.
        for _=1,32 do
            item=job.items[job.index]
            if not item then stopJob(job,job.noSpace and 'full' or 'complete');return end
            plan=not item.Removed and G.has(ctx.pack,item) and Recipes.plan(E,item,ctx.vacuum)
            if plan then break end
            job.index=job.index+1;job.skipped=job.skipped+1
        end
        if not plan then return end
        job.waiting=nil
        local children=G.children(item)
        local extra=G.records(children)
        for _,p in ipairs(plan) do extra[#extra+1]=p end
        if not G.canSalvageFit(ctx.pack,item,extra) then
            job.index=job.index+1;job.skipped=job.skipped+1;job.noSpace=true;return
        end
        if not G.hasSpawnRoom(#plan) then stopJob(job,'full');return end
        if not G.ensureSpace(ctx.pack,#children+#plan) then
            job.waiting='space'
            if #G.pages(ctx.pack)>=C.pages then job.index=job.index+1;job.skipped=job.skipped+1;job.noSpace=true end
            return
        end
        -- Move surviving nested content before removal; never discard it with its casing.
        for _,child in ipairs(children) do
            if not G.insert(ctx.pack,child,ctx.owner,true) then job.index=job.index+1;job.skipped=job.skipped+1;return end
        end
        local slots=G.freeSlots(ctx.pack,#plan)
        if #slots<#plan then stopJob(job,'full');return end
        local battery=G.source(ctx.vacuum)
        if not battery then stopJob(job,'power');return end
        local release=G.reserveSpawns(#plan)
        if not release then stopJob(job,'full');return end
        local before=battery.Condition
        if not G.spend(ctx.vacuum,C.salvageCost) then release(#plan);return end
        local tx={ctx=ctx,item=item,job=job,battery=battery,debit=before-battery.Condition,products={},
            release=release,remaining=#plan,deadline=G.now+spawnTimeout}
        G.pending[ctx.pack]=tx;G.reserved[item]=true;job.index=job.index+1
        for i,p in ipairs(plan) do
            E.Entity.Spawner.AddItemToSpawnQueue(p.prefab,slots[i].inv,p.condition,nil,function(product)
                if tx.expired then
                    if not product.Removed then E.Entity.Spawner.AddItemToRemoveQueue(product) end
                    return
                end
                tx.products[#tx.products+1]=product
                copyOwnership(product,item)
                release()
                tx.remaining=tx.remaining-1
                if tx.remaining==0 then finish(tx) end
            end,false)
        end
    end
end
return M
