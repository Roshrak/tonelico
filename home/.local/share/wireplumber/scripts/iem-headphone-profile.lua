-- Always prefer the card's "Headphones" UCM profile whenever it is available
-- (jack plugged in), regardless of any stale profile saved in
-- ~/.local/state/wireplumber/default-profile. When the jack is out the profile
-- is unavailable ("no"), this hook does nothing and normal selection
-- (stored/best profile -> Speaker) applies. Re-runs on every EnumProfile change,
-- i.e. on every plug/unplug and at boot.

local cutils = require ("common-utils")
local log = Log.open_topic ("s-device")

local CARD = "alsa_card.pci-0000_00_1f.3-platform-skl_hda_dsp_generic"

SimpleEventHook {
  name = "device/iem-prefer-headphone-profile",
  before = {
    "device/find-stored-profile",
    "device/find-preferred-profile",
    "device/find-best-profile",
  },
  interests = {
    EventInterest {
      Constraint { "event.type", "=", "select-profile" },
    },
  },
  execute = function (event)
    local device = event:get_subject ()
    if device.properties ["device.name"] ~= CARD then
      return
    end

    local best = nil
    for p in device:iterate_params ("EnumProfile") do
      local profile = cutils.parseParam (p, "EnumProfile")
      if profile and profile.name and profile.name:find ("Headphones", 1, true)
          and profile.available == "yes" then
        if best == nil or profile.priority > best.priority then
          best = profile
        end
      end
    end

    if best then
      log:info (device, "iem-headphone-profile: jack present -> profile '" .. best.name .. "'")
      event:set_data ("selected-profile", best)
    end
  end
}:register ()
