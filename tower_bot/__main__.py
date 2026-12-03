"""Command line: python -m tower_bot {run,screenshot,crop,test} ..."""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import cv2

from .adb import Device
from .bot import Bot, Config, plan_taps
from .vision import annotate

HERE = Path(__file__).parent
DEFAULT_CONFIG = HERE / "config.json"


def make_device(args, cfg: Config | None = None) -> Device:
    dev = Device(serial=args.serial or (cfg.serial if cfg else None))
    addr = args.connect or (cfg.connect if cfg else None)
    if addr:
        dev.connect(addr)
    return dev


def cmd_run(args):
    cfg = Config.load(args.config)
    Bot(cfg, make_device(args, cfg), dry_run=args.dry_run).run()


def cmd_screenshot(args):
    img = make_device(args).screenshot()
    cv2.imwrite(args.out, img)
    h, w = img.shape[:2]
    print(f"Saved {args.out} ({w}x{h}). Open it in an image editor to read pixel coordinates.")


def cmd_crop(args):
    img = cv2.imread(args.image)
    if img is None:
        sys.exit(f"Cannot read {args.image}")
    if args.box:
        x, y, w, h = args.box
    else:
        try:
            x, y, w, h = cv2.selectROI("Drag a box around the thing, then press ENTER", img)
            cv2.destroyAllWindows()
        except cv2.error:
            sys.exit("No GUI available; pass --box X Y W H instead.")
    if w == 0 or h == 0:
        sys.exit("Empty selection")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), img[y:y + h, x:x + w])
    print(f"Saved {out} ({w}x{h} from {x},{y})")


def cmd_test(args):
    """Run detection on a saved screenshot and draw what would be tapped."""
    cfg = Config.load(args.config)
    img = cv2.imread(args.image)
    if img is None:
        sys.exit(f"Cannot read {args.image}")
    taps = plan_taps(cfg, img, now=1e12)
    for t, m in taps:
        print(f"{t.name:12s} ({m.x}, {m.y}) score={m.score:.3f}")
    if not taps:
        print("Nothing detected. Try lowering the threshold or re-cropping the template.")
    cv2.imwrite(args.out, annotate(img, [(t.name, m) for t, m in taps]))
    print(f"Annotated image: {args.out}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="tower_bot", description=__doc__)
    p.add_argument("-v", "--verbose", action="store_true")
    p.add_argument("--serial", help="adb device serial (see `adb devices`)")
    p.add_argument("--connect", help="adb connect address, e.g. 127.0.0.1:5555 for BlueStacks")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="play the game")
    r.add_argument("-c", "--config", default=str(DEFAULT_CONFIG))
    r.add_argument("--dry-run", action="store_true", help="detect and log, but never tap")
    r.set_defaults(func=cmd_run)

    s = sub.add_parser("screenshot", help="save the current screen")
    s.add_argument("-o", "--out", default="screen.png")
    s.set_defaults(func=cmd_screenshot)

    c = sub.add_parser("crop", help="cut a template out of a screenshot")
    c.add_argument("image")
    c.add_argument("out", help="e.g. tower_bot/templates/retry.png")
    c.add_argument("--box", type=int, nargs=4, metavar=("X", "Y", "W", "H"))
    c.set_defaults(func=cmd_crop)

    t = sub.add_parser("test", help="check detection against a saved screenshot")
    t.add_argument("image")
    t.add_argument("-c", "--config", default=str(DEFAULT_CONFIG))
    t.add_argument("-o", "--out", default="annotated.png")
    t.set_defaults(func=cmd_test)

    args = p.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    args.func(args)


if __name__ == "__main__":
    main()
