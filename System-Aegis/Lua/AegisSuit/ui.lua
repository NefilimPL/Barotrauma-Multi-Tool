local C=require('AegisSuit.config')
local Ammo=require('AegisSuit.ammo')
local U=require('AegisCombat.util')
local M={}
function M.layout(powered,expanded,width,height)
    local side=math.floor(math.min(240,width*.22,height*.27))
    return {visible=expanded or powered,controls=expanded,width=expanded and math.min(340,width*.28) or side,
        height=expanded and math.min(400,height*.50) or side}
end
function M.install(G,E)
    local UI=E.GUI;local gui=UI.GUI
    local function text(id) return tostring(E.TextManager.Get('aegis.'..id)) end
    local function rect(parent,x,y,w,h)
        local t=UI.RectTransform(E.Vector2(w,h),parent.RectTransform,UI.Anchor.TopLeft,UI.Pivot.TopLeft)
        t.RelativeOffset=E.Vector2(x,y);return t
    end
    local function button(parent,x,y,w,h,label,fn)
        local b=UI.Button(rect(parent,x,y,w,h),label)
        b.SelectedColor=E.Color(95,150,125,255)
        if b.TextBlock then b.TextBlock.AutoScaleHorizontal=true end
        b.OnClicked=function() fn();return true end
        return b
    end
    local function equipped() return G.equipped(E.Character.Controlled) end
    local hud=E.AegisHUD
    local panel=UI.Frame(UI.RectTransform(E.Vector2(hud and 1 or .24,hud and 1 or .40),
        hud and hud.armHost.RectTransform or gui.Canvas,hud and UI.Anchor.TopLeft or UI.Anchor.CenterRight),'GUIFrame')
    G.panel=panel
    local panelOpen,sonarOpen=true,false
    local slots
    local function closeSlots()
        if not slots then return end
        if not slots.Item.Removed then
            slots.KeepOpenWhenEquipped=false
            slots.Inventory.HideTimer=0
            slots.Inventory.OpenState=0
        end
        slots=nil
    end
    UI.TextBlock(rect(panel,.05,.02,.79,.10),text('title'))
    G.panelHideButton=button(panel,.87,.02,.10,.10,'»',function() panelOpen=false;closeSlots() end)
    G.panelHideButton.Visible=not hud
    G.panelHideButton.ToolTip=text('hide_panel')
    local rightTab=UI.Button(UI.RectTransform(E.Vector2(.075,.052),gui.Canvas,UI.Anchor.CenterRight),text('arm_tab'))
    G.panelShowButton=rightTab
    rightTab.OnClicked=function() panelOpen=true;return true end
    local buttons={}
    for n,mode in ipairs({'off','repair','combat','grab'}) do
        buttons[mode]=button(panel,.05+((n-1)%2)*.46,.14+math.floor((n-1)/2)*.17,.44,.15,
            text(mode=='repair' and 'repair_short' or mode),function()
            local item=equipped()
            if item then G.requestMode(item,mode=='off' and 'toggle' or mode) end
        end)
    end
    buttons.repair.ToolTip=text('repair')
    buttons.grab.ToolTip=E.InputTypeLString(E.TextManager.Get('aegis.grab_help'),false)
    buttons.sonar=button(panel,.05,.48,.44,.15,text('sonar'),function() sonarOpen=not sonarOpen end)
    G.slotsButton=button(panel,.51,.48,.44,.15,text('slots_show'),function()
        local item=equipped()
        if slots then closeSlots()
        elseif item then
            slots=U.component(item,'ItemContainer')
            if slots then slots.KeepOpenWhenEquipped=true end
        end
    end)
    G.panelButtons=buttons
    local status=UI.TextBlock(rect(panel,.05,.67,.90,.30),'')
    G.panelStatus=status
    status.TextScale=.8;status.Wrap=true;status.AutoScaleVertical=true

    local sonarPanel=UI.Frame(UI.RectTransform(E.Vector2(.37,.54),gui.Canvas,UI.Anchor.CenterLeft),'GUIFrame')
    sonarPanel.RectTransform.RelativeOffset=E.Vector2(.008,0)
    G.sonarPanel=sonarPanel
    local panelColor=sonarPanel.Color
    local leftTab=UI.Button(UI.RectTransform(E.Vector2(.075,.052),gui.Canvas,UI.Anchor.CenterLeft),text('sonar'))
    G.sonarShowButton=leftTab
    leftTab.OnClicked=function() sonarOpen=true;return true end
    G.sonarPowerButton=button(sonarPanel,.04,.02,.78,.10,text('sonar_off'),function()
        local item=equipped();if item then G.requestMode(item,'sonar') end
    end)
    G.sonarHideButton=button(sonarPanel,.87,.02,.09,.10,'«',function() sonarOpen=false end)
    G.sonarHideButton.ToolTip=text('hide_panel')
    G.sonarActiveButton=button(sonarPanel,.04,.15,.44,.09,text('sonar_active'),function()
        local item=equipped();if item then G.requestMode(item,'sonaractive') end
    end)
    G.sonarPassiveButton=button(sonarPanel,.52,.15,.44,.09,text('sonar_passive'),function()
        local item=equipped();if item then G.requestMode(item,'sonarpassive') end
    end)
    G.sonarMineralButton=button(sonarPanel,.04,.26,.92,.08,text('minerals'),function()
        local item=equipped();if item then G.requestMode(item,'minerals') end
    end)
    local sonarBody=UI.Frame(rect(sonarPanel,.025,.36,.95,.62),nil)
    local expand=button(sonarPanel,.88,0,.12,.12,'+',function() sonarOpen=true end)
    G.sonarExpandButton=expand
    local sonarStatus=UI.TextBlock(rect(sonarBody,.04,.35,.92,.30),text('sonar_off'))
    G.sonarStatus=sonarStatus
    local descriptor=E.LuaUserData.RegisterType('Barotrauma.Items.Components.Sonar')
    E.LuaUserData.MakeFieldAccessible(descriptor,'controlContainer')
    E.LuaUserData.MakeFieldAccessible(descriptor,'sonarView')
    local hosted
    local function detach()
        if not hosted then return end
        hosted.frame.Visible=false;hosted.frame.RemoveFromGUIUpdateList()
        hosted.frame.RectTransform.Parent=gui.Canvas
        hosted=nil
    end
    local function attach(item,sonar)
        local frame=sonar.GuiFrame
        if not frame then return end
        if hosted and hosted.frame==frame then return end
        detach();hosted={item=item,frame=frame,sonar=sonar}
        frame.RectTransform.Parent=sonarBody.RectTransform
        frame.RectTransform.Resize(E.Vector2(1,1))
        frame.RectTransform.SetPosition(UI.Anchor.Center)
        frame.RectTransform.RelativeOffset=E.Vector2(0,0)
        sonar.controlContainer.Visible=false
        local view=sonar.sonarView
        view.RectTransform.RelativeOffset=E.Vector2(0,0)
        view.RectTransform.SetPosition(UI.Anchor.Center)
        view.RectTransform.Resize(E.Vector2(1,1))
        G.sonarView=view
    end
    local armUI,readout,sonarUI={},{},{}
    local slotsLabel,slotsLanguage
    local function updateArm(item,s,language)
        local mode,arm,sonar=s.mode,G.hasArm(item),s.sonar==true
        if armUI.mode~=mode and not hud then panel.RectTransform.Resize(E.Vector2(.20,.24)) end
        if armUI.mode~=mode or armUI.arm~=arm or armUI.sonar~=sonar or armUI.hud~=hud or armUI.language~=language then
            local function state(on) return tostring(E.TextManager.Get('aegishud.'..(on and 'on' or 'off'))) end
            for _,name in ipairs({'repair','combat','grab'}) do
                local b=buttons[name]
                b.Selected=mode==name;b.Enabled=arm
                if hud then b.Text=text(name=='repair' and 'repair_short' or name)..' ['..state(mode==name)..']' end
            end
            buttons.off.Enabled=arm
            buttons.off.Selected=mode~='off'
            buttons.off.Text=hud and (text('arm_tab')..': '..state(mode~='off')) or text(mode=='off' and 'off' or 'on')
            buttons.sonar.Selected=sonar
            if hud then buttons.sonar.Text=text('sonar')..' ['..state(sonar)..']' end
            armUI.mode,armUI.arm,armUI.sonar,armUI.hud,armUI.language=mode,arm,sonar,hud,language
        end
        local ammo,profile=G.ammo(item)
        local shots=Ammo.status(ammo,profile)
        local power=math.floor(s.charge or G.energy(item))
        local tank=G.tank(item)
        local oxygen=tank and math.floor(tank.Condition/tank.MaxCondition*100)
        local compressor=not not G.module(item,'compressor')
        local impeller=s.swimming and 'impeller_active' or G.hasImpeller(item) and 'installed' or 'missing'
        if readout.power~=power or readout.shots~=shots or readout.oxygen~=oxygen or
            readout.compressor~=compressor or readout.arm~=arm or readout.impeller~=impeller or readout.language~=language then
            status.Text=text('power')..': '..power..'%  |  '..text('ammo')..': '..shots..'\n'..
                text('tank')..': '..(oxygen and ('%d%%'):format(oxygen) or text('missing'))..
                ' | '..text('compressor_module')..': '..text(compressor and 'installed' or 'missing')..'\n'..
                text('servo_module')..': '..text(arm and 'installed' or 'missing')..' | '..
                text('impeller_module')..': '..text(impeller)
            readout.power,readout.shots,readout.oxygen,readout.compressor=power,shots,oxygen,compressor
            readout.arm,readout.impeller,readout.language=arm,impeller,language
        end
    end
    function G.updateSuitUI(dt)
        -- Autorun order is not guaranteed, and the shared HUD can be hot-reloaded.
        if E.AegisHUD and hud~=E.AegisHUD then
            hud=E.AegisHUD;panelOpen=true
            panel.RectTransform.Parent=hud.armHost.RectTransform
            panel.RectTransform.SetPosition(UI.Anchor.TopLeft)
            panel.RectTransform.RelativeOffset=E.Vector2(0,0)
            panel.RectTransform.Resize(E.Vector2(1,1))
        end
        local item=equipped()
        panel.Visible=item~=nil and panelOpen and (not hud or hud.open)
        G.panelHideButton.Visible=not hud
        if not panel.Visible or (slots and slots.Item~=item) then closeSlots() end
        rightTab.Visible=not hud and item~=nil and not panelOpen
        if not item then sonarPanel.Visible=false;detach();return end
        local language=E.TextManager.LanguageVersion
        local slotsOpen=slots~=nil
        if slotsLabel~=slotsOpen or slotsLanguage~=language then
            G.slotsButton.Selected=slotsOpen
            G.slotsButton.Text=text(slotsOpen and 'slots_hide' or 'slots_show')
            slotsLabel,slotsLanguage=slotsOpen,language
        end
        local s=G.state(item)
        updateArm(item,s,language)
        local sonar,powered=G.readSonar(item,s)
        local bounds=gui.Canvas.Rect
        local width,height=bounds.Width,bounds.Height
        if sonarUI.width~=width or sonarUI.height~=height or sonarUI.open~=sonarOpen then
            local layout=M.layout(powered,sonarOpen,width,height)
            sonarPanel.RectTransform.Resize(E.Vector2(layout.width/width,layout.height/height))
            sonarPanel.Color=sonarOpen and panelColor or E.Color.Transparent
            sonarBody.RectTransform.RelativeOffset=sonarOpen and E.Vector2(.025,.36) or E.Vector2.Zero
            sonarBody.RectTransform.Resize(sonarOpen and E.Vector2(.95,.62) or E.Vector2.One)
            for _,b in ipairs({G.sonarPowerButton,G.sonarHideButton,G.sonarActiveButton,G.sonarPassiveButton,G.sonarMineralButton}) do
                b.Visible=sonarOpen
            end
            sonarUI.width,sonarUI.height,sonarUI.open=width,height,sonarOpen
        end
        sonarPanel.Visible=sonarOpen or powered
        expand.Visible=not sonarOpen and powered
        if sonar then attach(item,sonar) else detach() end
        local enabled,active,minerals=s.sonar==true,s.sonarActive~=false,s.minerals==true
        if sonarUI.enabled~=enabled or sonarUI.active~=active or sonarUI.minerals~=minerals or
            sonarUI.powered~=powered or sonarUI.language~=language then
            G.sonarPowerButton.Text=text(enabled and 'sonar_on' or 'sonar_off')
            G.sonarPowerButton.Selected=powered
            G.sonarActiveButton.Selected=enabled and active
            G.sonarPassiveButton.Selected=enabled and not active
            G.sonarMineralButton.Selected=powered and minerals and active
            sonarStatus.Visible=not powered
            sonarStatus.Text=text(enabled and 'no_power' or 'sonar_off')
            sonarUI.enabled,sonarUI.active,sonarUI.minerals=enabled,active,minerals
            sonarUI.powered,sonarUI.language=powered,language
        end
        if hosted then
            hosted.frame.Visible=powered
            if powered then sonar.UpdateHUDComponentSpecific(E.Character.Controlled,dt,E.Game.GameScreen.Cam) end
        end
        if not hud then
            if panel.Visible then panel.AddToGUIUpdateList(false,8) else rightTab.AddToGUIUpdateList(false,9) end
        end
        if sonarPanel.Visible then sonarPanel.AddToGUIUpdateList(false,8) end
    end
    function G.clearSuitUI()
        closeSlots()
        detach()
        for _,frame in ipairs({panel,rightTab,sonarPanel,leftTab}) do frame.Visible=false;frame.RemoveFromGUIUpdateList() end
    end
    function G.disposeSuitUI()
        G.clearSuitUI()
        for _,frame in ipairs({panel,rightTab,sonarPanel,leftTab}) do frame.RectTransform.Parent=nil end
    end
    G.clearSuitUI()
end
return M
