# Keybindings

One set of keys, the same in every session: Sway, Niri, MangoWC, Hyprland, Umbriel and KDE Plasma 6.
`Super` is the Windows key (`Meta` in KDE).

The compositor sessions define the set. KDE Plasma copies it, so a key that does something in
Sway does the same thing on the other desktops. The application behind a key can differ where a desktop
has its own (the file manager, the settings app). The key does not.

| Keys | Action | Wayland Compositors | KDE Plasma |
|---|---|---|---|
| `Super+Return` | terminal (kitty) | kitty | kitty |
| `Super+Space` | launcher | Noctalia launcher | KRunner |
| `Super+S` | control center | Noctalia quick settings | System Settings |
| `Super+,` | settings | Noctalia settings | System Settings |
| `Super+E` | files | Luciole | Dolphin |
| `Super+Z` | browser | LibreWolf | LibreWolf |
| `Super+V` | clipboard history | Noctalia clipboard | Klipper |
| `Alt+Z` | toggle input method | fcitx5 | fcitx5 |
| `Super+Escape` | lock screen | Noctalia lock | kscreenlocker |
| `Super+Shift+E` | session menu | Noctalia power/session menu | logout screen |
| `Super+Shift+Alt+M` | log out now (`slogout`) | `slogout` | `slogout` |
| `Print` | screenshot, region | grim + slurp | Spectacle |
| `Super+Print` | screenshot, whole screen | yes | yes |
| `Ctrl+Print` | screenshot, active window | yes | yes |
| `Super+Q`, `Super+Shift+Q` | close window | yes | yes |
| `Super+F` | fullscreen | yes | yes |
| `Super+M` | maximize | yes | yes |
| `Alt+Tab` | window switcher | yes | yes |
| `Super+Tab` | next window | yes | yes |
| `Super+O` | overview | Overview | Overview |
| `Super+H/J/K/L`, `Super+arrows` | focus the window left/down/up/right | yes | yes |
| `Super+Shift+H/J/K/L`, `Super+Ctrl+H/J/K/L` | move window (80 px in KDE) | yes | yes |
| `Super+1`..`9` | go to workspace 1..9 | yes | yes |
| `Super+Shift+1`..`9` | send window to workspace 1..9 | yes | yes |
| `Super+Ctrl+Left/Right` | previous/next workspace | yes | yes |
| `Super+drag`, `Super+right-drag` | move / resize a window | yes | yes |
| media, volume, brightness keys | as usual | yes | yes |

## Commands and aliases

`install.sh` puts these in `~/.local/bin` (from `agents/bin` and `agents/softfac/bin`) and in the shell
(`nixos/modules/home/programs/shell.nix`), so they exist on every desktop:

| Command | What it does |
|---|---|
| `slogout` | log out of any session: `gnome-session-quit` on GNOME, `loginctl terminate-session` on the others (`xfce4-session-logout` on XFCE when there is no session id). Bound to `Super+Shift+Alt+M` on KDE, GNOME and XFCE |
| `remote-mode on\|off\|status` | keep the laptop awake with the lid closed and run Sunshine |
| `softfac`, `hermes-code-factory` | the Software Factory |
| `steam` | Steam started silent |
| `xdg-open` | opens links from headless services on the right display |
| `agy`, `opencode` (shell aliases) | start with permission prompts off (`--dangerously-skip-permissions`, `--auto`) |
| `hermes-memory-guard`, `ocr-router`, `vn-ocr`, `gpu_market_search.py`, `ytmusic_control.py`, `npu-python`, `paddleocr-mcp-local` | helpers used by the agents |

The theme commands (`apply-theme-profile`, `save-theme-profile`, `sync-active-theme`, `noctalia-profile`, the `*-session-guarded`
launchers) come from the NixOS config itself.

## What does not carry over

- **Tiling-only keys** have no meaning on a stacking desktop: layout toggles (`Super+N`, `Super+B`, `Super+W`),
  `Super+Shift+F` / `Super+Shift+Space` (float toggle), `Super+R` (reload), and the tiling "move in layout"
  meaning of `Super+Shift+H/J/K/L`. There, those keys move the window 80 px.
- **`Super+Shift+arrows`** (move window to another monitor) works in the compositors, KDE and GNOME. XFCE does
  not bind it.
- **`Super+Alt+arrows`** (focus another monitor) is a compositor key. KDE binds it to "switch window".
- **`Super+arrows` as tiling** in KDE and XFCE is gone: those keys now focus a window, as in Sway, Niri and
  Hyprland.
- **`Super+L` no longer locks the screen** in KDE and XFCE. It focuses the window on the right, as it does in
  the compositors. Lock is `Super+Escape` everywhere.
- KDE and GNOME keep `Alt+F4`, and KDE keeps its `Meta+Alt+number` alias for "send window to workspace".

## Where each desktop gets its keys

| Desktop | Source |
|---|---|
| Sway, Niri, MangoWC, Hyprland, Umbriel | `nixos/home/files/config/` and `nixos/modules/desktop/sessions/hyprland/` |
| KDE Plasma | `home/.config/kglobalshortcutsrc` and `kwinrc`, placed by `tonelico-restore`; `Super+Shift/Ctrl+H/J/K/L` come from a KWin script and `Alt+Z` / `Super+S` from two shortcut entries, both in `sessions/plasma.nix` |

## Checked, and not checked

Checked in a headless run:
- **KDE:** KWin and the shortcut daemon, with the shipped config. Every key above is registered to the action
  listed and no key is used twice. The move script moved a window by 80 px in each direction. `Super+3` switched
  workspace, `Super+Left` moved focus, and there are nine workspaces.

Not checked:
- A real login to each desktop, and real key presses on the laptop.
- KDE: `Super+Return` and `Super+Z` use desktop entries from the user's own account, so they were not part of the
  headless run.
