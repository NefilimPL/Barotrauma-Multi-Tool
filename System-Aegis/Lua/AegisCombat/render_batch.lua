local M={}

function M.reset(G)
    G.visualError=nil
    G.visualRetryAt=nil
end

function M.draw(G,E,batch,sort,blend,draw,cam,label)
    if G.visualRetryAt and G.now<G.visualRetryAt then return end

    local drawing=false
    local ok,err=pcall(function()
        batch.Begin(sort,blend)
        drawing=true
        draw(batch,cam)
        drawing=false
        batch.End()
    end)
    if drawing then pcall(batch.End) end
    if ok then
        M.reset(G)
    else
        local message=tostring(err)
        if G.visualError~=message and E.printerror then E.printerror(label..message) end
        G.visualError=message
        G.visualRetryAt=G.now+1
    end
end

return M
