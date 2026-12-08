-- Keep the IEM EQ ("iem_balanced_sink" -> "iem_balanced_playback") always usable.
--
-- Output target (re-evaluated on every node/metadata change, so it covers boot and
-- hot plug/unplug of the USB headset adapter or the 3.5mm jack):
--   1. USB headset adapter present (alsa_output.usb-*)          -> that sink
--   2. 3.5mm jack "Headphones" sink present                      -> that sink
--   3. otherwise (nothing headphone-class plugged in)            -> laptop Speaker
--      (or the best other sink), so apps pinned to the EQ never end up silent.
-- Implemented via the per-node "target.object" key in the default metadata
-- (iem-balance.conf must NOT set node.dont-move).
--
-- Channel balance: the left-channel cut ("iem_left_gain:Mult" in iem-balance.conf)
-- is only meant for the IEM. While the EQ is routed to speakers the cut is set to
-- 1.0, and it is restored from iem-balance.conf when headphones come back.

local log = Log.open_topic ("s-iem")

local PLAYBACK = "iem_balanced_playback"
local EQ_SINK = "iem_balanced_sink"
local HEADPHONES_SINK = "alsa_output.pci-0000_00_1f.3-platform-skl_hda_dsp_generic.HiFi__Headphones__sink"
local SPEAKER_SINK = "alsa_output.pci-0000_00_1f.3-platform-skl_hda_dsp_generic.HiFi__Speaker__sink"

local nodes_om = ObjectManager {
  Interest { type = "node" }
}

local meta_om = ObjectManager {
  Interest {
    type = "metadata",
    Constraint { "metadata.name", "=", "default" },
  }
}

local applied_target = {}  -- playback bound-id -> last target we set ("" = removed)
local applied_mode = {}    -- eq bound-id -> "hp" | "spk"

-- The WirePlumber Lua sandbox has no io library and ignores custom config sections,
-- so the configured IEM balance is passed as a component argument
-- (51-iem-balance-default.conf: arguments = { left-mult = ... }).
local args = ...
args = args and args:parse (1) or {}
local LEFT_MULT = tonumber (args ["left-mult"])

local function read_left_mult ()
  return LEFT_MULT
end

local function set_left_mult (eq, value)
  eq:set_param ("Props", Pod.Object {
    "Spa:Pod:Object:Param:Props", "Props",
    params = Pod.Struct { "iem_left_gain:Mult", value + 0.0 },
  })
end

local function update ()
  local metadata = nil
  for m in meta_om:iterate () do
    metadata = m
    break
  end
  if not metadata then
    return
  end

  local playback, eq = nil, nil
  local usb, hp, speaker = nil, nil, nil
  local best_other, best_prio = nil, -1

  for n in nodes_om:iterate () do
    local props = n.properties
    local name = props ["node.name"]
    if name == PLAYBACK then
      playback = n
    elseif name == EQ_SINK then
      eq = n
    elseif name and props ["media.class"] == "Audio/Sink" then
      if name:find ("^alsa_output%.usb%-") then
        usb = usb or name
      elseif name == HEADPHONES_SINK then
        hp = name
      elseif name == SPEAKER_SINK then
        speaker = name
      else
        local prio = tonumber (props ["priority.session"]) or 0
        if prio > best_prio then
          best_other, best_prio = name, prio
        end
      end
    end
  end

  local headphone_class = (usb ~= nil) or (hp ~= nil)
  local target = usb or hp or speaker or best_other

  if playback then
    local id = playback ["bound-id"]
    local want = target or ""
    if applied_target [id] ~= want then
      applied_target [id] = want
      if target then
        log:warning ("iem-output-follow: EQ output -> " .. target)
        metadata:set (id, "target.object", "Spa:String", target)
      else
        log:warning ("iem-output-follow: EQ output -> (none available)")
        metadata:set (id, "target.object", nil, nil)
      end
    end
  end

  if eq then
    local id = eq ["bound-id"]
    local mode = headphone_class and "hp" or "spk"
    local prev = applied_mode [id]
    if prev ~= mode then
      applied_mode [id] = mode
      if mode == "spk" then
        log:warning ("iem-output-follow: no headphones -> left gain 1.0")
        set_left_mult (eq, 1.0)
      else
        -- headphones present: (re)apply the configured IEM balance. At boot the
        -- headphone sinks can appear after the EQ node, so this also runs on the
        -- first spk -> hp transition.
        local mult = read_left_mult ()
        if mult then
          log:warning ("iem-output-follow: headphones -> left gain " .. mult)
          set_left_mult (eq, mult)
        end
      end
    end
  end
end

nodes_om:connect ("objects-changed", update)
meta_om:connect ("objects-changed", update)
nodes_om:activate ()
meta_om:activate ()
