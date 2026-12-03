# Tower Bot

Auto-player for **The Tower – Idle Tower Defense**. It watches your phone or emulator screen through ADB and:

- **restarts runs**: taps *Retry* on the game-over screen
- **collects gems**: taps the floating gems during a run, and any gem *Claim* buttons
- closes popups that get in the way
- relaunches the game if it crashes, backs off and retries on ADB errors, and prints a summary (runs, gems) when you stop it with Ctrl+C

It works by **image matching**: you screenshot your own game once and crop out the buttons and the gem. That way it works on any screen size.

## 1. Setup

1. Install Python 3.9+ and [Android platform-tools](https://developer.android.com/tools/releases/platform-tools) (for `adb`).
2. `pip install -r requirements.txt`
3. Connect a device:
   - **Phone:** turn on Developer options → USB debugging, plug it in, and accept the prompt. `adb devices` should list it.
   - **BlueStacks / LDPlayer / MuMu:** turn on ADB in the emulator settings, then run `adb connect 127.0.0.1:5555` (the port is shown in the settings). You can also put the address in `"connect"` in `config.json`.

## 2. Capture templates (one time)

The repo ships without images. Make them from your own screen:

```bash
# On the game-over screen:
python -m tower_bot screenshot -o gameover.png
python -m tower_bot crop gameover.png tower_bot/templates/retry.png      # drag a box around RETRY

# During a run, while a gem is floating:
python -m tower_bot screenshot -o run.png
python -m tower_bot crop run.png tower_bot/templates/gem.png             # tight box around the gem

# Optional: a gem "Claim" button, and the X on a popup
python -m tower_bot crop shot.png tower_bot/templates/claim.png
python -m tower_bot crop shot.png tower_bot/templates/close.png
```

If you have no GUI (for example over SSH), open the screenshot in any image editor, read the pixel coordinates, and pass them with `--box X Y W H`.

Tips:
- Crop tightly, and avoid numbers or timers that change.
- For the gem, crop the centre of the icon with as little background as possible. If the gem animates, save several crops and list them all: `"templates": ["templates/gem.png", "templates/gem2.png"]`.
- Targets whose template file is missing are skipped, so you only need the ones you want.

## 3. Check detection, then run

```bash
python -m tower_bot test run.png          # writes annotated.png with green boxes on what it would tap
python -m tower_bot run --dry-run         # live: logs what it sees but never taps
python -m tower_bot run                   # play
```

## Config (`tower_bot/config.json`)

| key | meaning |
|---|---|
| `interval` | seconds between screenshots |
| `tap_jitter` | moves each tap by a random amount up to ± this many px |
| `package` | Android package name, used to relaunch the game if it isn't running. Check it with `adb shell pm list packages \| grep -i tower`. Set it to `null` to turn this off. |
| `max_runs` | stop after this many restarts (`0` means never stop) |

Each entry in `targets` is checked in order every frame:

| key | meaning |
|---|---|
| `templates` | image file(s), relative to the config |
| `threshold` | match confidence from 0 to 1. Lower it if the target is missed; raise it if the bot taps the wrong thing. |
| `max_taps` | maximum matches tapped per frame |
| `cooldown` | seconds before this target can be tapped again |
| `delay_after` | seconds to wait after a tap |
| `region` | `[x, y, w, h]` to search only part of the screen (faster, fewer false hits) |
| `end_frame` | after a tap, skip the remaining targets this frame (used for screen-changing buttons) |
| `stat` | name of the counter shown in the summary (`runs`, `gems`, …) |
| `enabled` | set to `false` to turn a target off |

You can add your own targets (for example an upgrade button) the same way.

## Note

Automation may be against the game's terms of service. Use it at your own risk, especially in tournaments or on leaderboards.

## Tests

`pip install pytest && python -m pytest tests`
