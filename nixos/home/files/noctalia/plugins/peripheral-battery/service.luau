--!nonstrict
-- Wireless peripheral battery backend for Noctalia v5.
-- Polls `wireless-battery --json` (UPower Bluetooth + atk_info 2.4GHz + USB receivers),
-- publishes a snapshot to noctalia.state, and emits low/critical notifications.

local SNAPSHOT_KEY = "peripheral_battery_snapshot"
local COMMAND_KEY = "peripheral_battery_command"
local HYSTERESIS = 5
local MISSING_POLL_S = 15

local running = false
local lastRun = 0
local missing = false
local alertState = {}

local function intConfig(key, fallback)
	return tonumber(noctalia.getConfig(key)) or fallback
end

local function checkAlerts(device)
	local low = intConfig("low_threshold", 20)
	local critical = intConfig("critical_threshold", 10)
	local level = device.level
	if type(level) ~= "number" then
		return
	end
	local previous = alertState[device.id] or "normal"
	local state = previous
	if device.charging or level > low + HYSTERESIS then
		state = "normal"
	elseif level <= critical then
		state = "critical"
	elseif level <= low and previous == "normal" then
		state = "low"
	end
	alertState[device.id] = state
	if state == previous or state == "normal" or noctalia.getConfig("notify") == false then
		return
	end
	local subst = { name = device.name, level = tostring(level) }
	if state == "critical" then
		noctalia.notifyError(noctalia.tr("notify.critical_title", subst), noctalia.tr("notify.critical_body", subst))
	else
		noctalia.notify(noctalia.tr("notify.low_title", subst), noctalia.tr("notify.low_body", subst))
	end
end

local function publish(devices, receivers, err)
	missing = true
	for _, d in ipairs(devices) do
		if type(d.level) == "number" then
			missing = false
		end
	end
	noctalia.state.set(SNAPSHOT_KEY, {
		devices = devices,
		receivers = receivers,
		error = err or "",
		updatedAt = noctalia.nowMs(),
	})
end

local function poll()
	if running then
		return
	end
	running = true
	lastRun = noctalia.nowMs()
	noctalia.runAsync({ "wireless-battery", "--json" }, function(result)
		running = false
		if result.exitCode ~= 0 then
			publish({}, {}, noctalia.tr("errors.helper"))
			return
		end
		local ok, parsed = pcall(noctalia.json.decode, result.stdout or "{}")
		if not ok or type(parsed) ~= "table" then
			publish({}, {}, noctalia.tr("errors.helper"))
			return
		end
		local devices = type(parsed.devices) == "table" and parsed.devices or {}
		local receivers = type(parsed.receivers) == "table" and parsed.receivers or {}
		for _, d in ipairs(devices) do
			checkAlerts(d)
		end
		publish(devices, receivers, nil)
	end, 8000)
end

noctalia.state.watch(COMMAND_KEY, function(cmd)
	if type(cmd) == "table" and cmd.action == "refresh" then
		poll()
	end
end)

function onIpc(event, _payload)
	if event == "refresh" then
		poll()
	end
end

noctalia.setUpdateInterval(5000)

function update()
	local interval = intConfig("poll_interval", 30)
	if missing then
		interval = math.min(interval, MISSING_POLL_S)
	end
	if noctalia.nowMs() - lastRun >= interval * 1000 then
		poll()
	end
end

poll()
