--!nonstrict
-- Bar widget for wireless peripheral batteries (mice, keyboards, headsets).
-- Auto-hides when no peripherals report a battery (unless show_when_empty=true).

local SNAPSHOT_KEY = "peripheral_battery_snapshot"
local snapshot = noctalia.state.get(SNAPSHOT_KEY) or {}
local overridden = false

local function levelText(device)
	if type(device.level) == "number" then
		return tostring(device.level) .. "%"
	end
	return "--"
end

local function kindGlyph(kind)
	if kind == "keyboard" then
		return "keyboard"
	elseif kind == "headphones" then
		return "headphones"
	elseif kind == "gamepad" then
		return "device-gamepad"
	end
	return "mouse"
end

local function setAlert(on)
	if on then
		barWidget.setColor("error")
		barWidget.setGlyphColor("error")
		overridden = true
	elseif overridden then
		barWidget.setColor("")
		barWidget.setGlyphColor("")
		overridden = false
	end
end

local function render()
	if snapshot.updatedAt == nil then
		barWidget.setVisible(false)
		return
	end

	local devices = snapshot.devices or {}
	local showEmpty = noctalia.getConfig("show_when_empty") == true

	if #devices == 0 then
		if not showEmpty then
			barWidget.setVisible(false)
			return
		end
		barWidget.setVisible(true)
		barWidget.setGlyph("mouse-off")
		barWidget.setText("--")
		setAlert(false)
		barWidget.setTooltip({ { key = noctalia.tr("panel.title"), value = noctalia.tr("bar.none") } })
		return
	end

	barWidget.setVisible(true)
	local low = tonumber(noctalia.getConfig("low_threshold")) or 20
	local texts = {}
	local rows = {}
	local isLow = false
	local charging = false
	local primaryGlyph = kindGlyph(devices[1].kind)

	for _, d in ipairs(devices) do
		table.insert(texts, levelText(d))
		if type(d.level) == "number" and d.level <= low and not d.charging then
			isLow = true
		end
		charging = charging or (d.charging == true)
		local conn = noctalia.tr("connection." .. tostring(d.connection or "wireless"))
		local val = levelText(d) .. " · " .. conn
		if d.charging then
			val = val .. " · " .. noctalia.tr("panel.charging")
		elseif d.full then
			val = val .. " · " .. noctalia.tr("panel.full")
		end
		if type(d.voltage_v) == "number" then
			val = val .. string.format(" · %.2fV", d.voltage_v)
		end
		table.insert(rows, { key = d.name or "", value = val })
	end

	local receivers = snapshot.receivers or {}
	for _, r in ipairs(receivers) do
		if not r.tracked_in_upower then
			table.insert(rows, { key = r.name or "", value = r.hint or "" })
		end
	end

	barWidget.setGlyph(charging and "battery-charging" or primaryGlyph)
	barWidget.setText(table.concat(texts, " · "))
	setAlert(isLow)
	barWidget.setTooltip(rows)
end

noctalia.state.watch(SNAPSHOT_KEY, function(value)
	if type(value) == "table" then
		snapshot = value
		render()
	end
end)

render()
