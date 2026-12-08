-- Select iem_balanced_sink as the default sink only while Headphones is the active sink.
-- Leaves Speaker, HDMI, and Bluetooth untouched when Headphones is absent or unselected.

local log = Log.open_topic ("s-default-nodes")
local nutils = require ("node-utils")

local HEADPHONES_SINK = "alsa_output.pci-0000_00_1f.3-platform-skl_hda_dsp_generic.HiFi__Headphones__sink"
local IEM_SINK = "iem_balanced_sink"

SimpleEventHook {
  name = "default-nodes/iem-balance-default",
  after = {
    "default-nodes/find-selected-default-node",
    "default-nodes/find-stored-default-node",
    "default-nodes/find-best-default-node",
  },
  before = {
    "default-nodes/apply-default-node",
  },
  interests = {
    EventInterest {
      Constraint { "event.type", "=", "select-default-node" },
    },
  },
  execute = function (event)
    local props = event:get_properties ()
    if props ["default-node.type"] ~= "audio.sink" then
      return
    end

    local available_nodes = event:get_data ("available-nodes")
    available_nodes = available_nodes and available_nodes:parse ()
    if not available_nodes then
      return
    end

    -- A USB headset adapter (e.g. "AB13X Headset Adapter") counts as headphone-class
    -- too: the IEM EQ follows it (see iem-output-follow.lua).
    local function is_usb (name)
      return name ~= nil and name:find ("^alsa_output%.usb%-") ~= nil
    end

    local has_headphones = false
    local has_iem = false
    for _, node_props in ipairs (available_nodes) do
      local name = node_props ["node.name"]
      if name == HEADPHONES_SINK or is_usb (name) then
        has_headphones = true
      elseif name == IEM_SINK then
        has_iem = true
      end
    end

    local selected_node = event:get_data ("selected-node")

    if has_headphones and has_iem then
      -- Always route apps through the EQ while any headphone-class output exists
      -- (jack sink or USB adapter), whatever else (e.g. HDMI) ranks higher.
      -- Only an explicitly chosen Bluetooth sink is left alone.
      if selected_node == nil or not selected_node:find ("^bluez_output") then
        event:set_data ("selected-node", IEM_SINK)
        event:set_data ("selected-node-priority", 40000)
        log:info ("iem-balance-default: Headphones active -> default sink " .. IEM_SINK)
      end
    elseif selected_node == IEM_SINK then
      local best_node = nil
      local best_prio = -1
      local best_route_prio = -1
      for _, node_props in ipairs (available_nodes) do
        local name = node_props ["node.name"]
        if name ~= IEM_SINK then
          local prio = nutils.get_session_priority (node_props)
          local route_prio = nutils.get_route_priority (node_props)
          if best_node == nil or prio > best_prio or
              (prio == best_prio and route_prio > best_route_prio) then
            best_node = name
            best_prio = prio
            best_route_prio = route_prio
          end
        end
      end
      event:set_data ("selected-node", best_node)
      event:set_data ("selected-node-priority", best_prio)
      log:info ("iem-balance-default: Headphones absent -> fallback default sink " .. tostring (best_node))
    end
  end
}:register ()
