# Outrun - Disobey Badge 2025 Game

A pseudo-3D arcade racing game for the [Disobey 2025 badge](https://github.com/disobeyfi/disobey-badge-2025-game-firmware).

## Features

- Pseudo-3D road rendering with perspective-correct curves
- Ferrari-styled player car
- Obstacle cars with collision detection
- Accelerate, brake, and steer controls
- Scrolling road markings and alternating grass/road colors
- Mountain silhouette backdrop with sun
- Score based on distance traveled
- Game over screen with restart option

## Hardware

- ESP32-S3 WROOM-2
- ST7789 TFT display (320x170, RGB565)
- 9-button input (D-pad, A/B, Start/Select, Stick)

## Controls

| Button | Action |
|--------|--------|
| Left/Right | Steer |
| Up / A | Accelerate |
| Down | Brake |
| A or B | Restart (on game over) |
| B (long press) | Quit to menu |

## Installation

### Development (live loading via USB)

1. Connect the badge via USB (CP2102N UART, COM port at 460800 baud)
2. Copy `outrun.py` to `firmware/badge/games/` in the badge firmware repo
3. Load with mpremote:

```bash
python micropython/tools/mpremote/mpremote.py baud 460800 connect COM4 mount -l firmware exec "load_app('badge.games.outrun', 'OutrunGameScr')"
```

### Frozen firmware (permanent)

1. Copy `outrun.py` to `frozen_firmware/modules/bdg/games/` in the badge firmware repo
2. Add `"outrun"` to the `__all__` list in `frozen_firmware/modules/bdg/games/__init__.py`
3. Build firmware in the devcontainer: `make build_firmware`
4. Flash to badge: `python -m esptool --chip esp32s3 -p COM4 -b 460800 --before=default-reset --after=hard-reset write_flash --flash_size detect 0x0 dist/firmware_normal.bin`

## Framework

Built on [micropython-micro-gui](https://github.com/peterhinch/micropython-micro-gui) by Peter Hinch. Uses:

- `Widget` subclass for custom game rendering
- `Screen` lifecycle (`after_open`, `on_hide`) for async game loop
- `CWriter` + `Label` for HUD and text rendering
- `ButtonEvents` for async button input handling

## License

MIT
