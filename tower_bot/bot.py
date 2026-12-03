"""Main bot loop: look at the screen, tap whatever the config tells it to."""
from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .adb import AdbError, Device
from .vision import Match, find_all, load_template

log = logging.getLogger("tower_bot")


@dataclass
class Target:
    """Something on screen the bot should tap when it appears."""
    name: str
    templates: list[np.ndarray]
    threshold: float = 0.85
    max_taps: int = 1            # taps per frame (gems: several, buttons: 1)
    cooldown: float = 0.0        # seconds before this target may be tapped again
    delay_after: float = 0.3     # wait after tapping
    region: tuple[int, int, int, int] | None = None  # x, y, w, h to search in
    end_frame: bool = False      # stop checking other targets this frame after a tap
    stat: str | None = None      # counter to bump per tap, e.g. "runs" or "gems"
    last_tap: float = field(default=0.0, repr=False)

    def find(self, screen: np.ndarray) -> list[Match]:
        ox = oy = 0
        if self.region:
            x, y, w, h = self.region
            screen = screen[y:y + h, x:x + w]
            ox, oy = x, y
        hits: list[Match] = []
        for tpl in self.templates:
            hits += find_all(screen, tpl, self.threshold, self.max_taps)
        hits.sort(key=lambda m: m.score, reverse=True)
        # Drop duplicates found by different templates of the same object.
        unique: list[Match] = []
        for m in hits:
            if all(abs(m.x - u.x) > m.w // 2 or abs(m.y - u.y) > m.h // 2 for u in unique):
                unique.append(m)
        for m in unique:
            m.x += ox
            m.y += oy
        return unique[: self.max_taps]


@dataclass
class Config:
    targets: list[Target]
    interval: float = 0.5
    tap_jitter: int = 3
    serial: str | None = None
    connect: str | None = None
    package: str | None = None   # relaunch the game if it is no longer running
    max_runs: int = 0            # 0 = unlimited

    @classmethod
    def load(cls, path: str | Path) -> "Config":
        path = Path(path)
        raw = json.loads(path.read_text())
        base = path.parent
        targets = []
        for t in raw.get("targets", []):
            if not t.get("enabled", True):
                continue
            files = [base / f for f in t["templates"]]
            missing = [str(f) for f in files if not f.exists()]
            if missing:
                log.warning("Skipping target '%s': missing template(s) %s", t["name"], missing)
                continue
            targets.append(Target(
                name=t["name"],
                templates=[load_template(f) for f in files],
                threshold=t.get("threshold", 0.85),
                max_taps=t.get("max_taps", 1),
                cooldown=t.get("cooldown", 0.0),
                delay_after=t.get("delay_after", 0.3),
                region=tuple(t["region"]) if t.get("region") else None,
                end_frame=t.get("end_frame", False),
                stat=t.get("stat"),
            ))
        return cls(
            targets=targets,
            interval=raw.get("interval", 0.5),
            tap_jitter=raw.get("tap_jitter", 3),
            serial=raw.get("serial"),
            connect=raw.get("connect"),
            package=raw.get("package"),
            max_runs=raw.get("max_runs", 0),
        )


def plan_taps(cfg: Config, screen: np.ndarray, now: float) -> list[tuple[Target, Match]]:
    """Decide what to tap on this frame (pure function, easy to test)."""
    taps: list[tuple[Target, Match]] = []
    for target in cfg.targets:
        if now - target.last_tap < target.cooldown:
            continue
        hits = target.find(screen)
        taps += [(target, m) for m in hits]
        if hits and target.end_frame:
            break
    return taps


class Bot:
    def __init__(self, cfg: Config, device: Device, dry_run: bool = False):
        self.cfg = cfg
        self.dev = device
        self.dry_run = dry_run
        self.stats: dict[str, int] = {}
        self.started = time.time()

    def ensure_game_running(self) -> None:
        pkg = self.cfg.package
        if not pkg:
            return
        try:
            self.dev._run("shell", "pidof", pkg)
        except AdbError:
            log.warning("%s is not running, relaunching", pkg)
            self.dev._run("shell", "monkey", "-p", pkg, "-c", "android.intent.category.LAUNCHER", "1")
            time.sleep(15)

    def step(self) -> None:
        screen = self.dev.screenshot()
        now = time.time()
        for target, m in plan_taps(self.cfg, screen, now):
            log.info("tap %-12s at (%d, %d) score=%.2f", target.name, m.x, m.y, m.score)
            if not self.dry_run:
                self.dev.tap(m.x, m.y, self.cfg.tap_jitter)
            target.last_tap = time.time()
            if target.stat:
                self.stats[target.stat] = self.stats.get(target.stat, 0) + 1
                if target.stat == "runs":
                    log.info("=== run #%d started ===", self.stats["runs"])
            time.sleep(target.delay_after)

    def run(self) -> None:
        if not self.cfg.targets:
            raise SystemExit("No usable targets. Capture templates first (see README).")
        log.info("Watching for: %s", ", ".join(t.name for t in self.cfg.targets))
        last_check = 0.0
        errors = 0
        try:
            while True:
                if self.cfg.max_runs and self.stats.get("runs", 0) >= self.cfg.max_runs:
                    log.info("Reached max_runs=%d, stopping", self.cfg.max_runs)
                    break
                if time.time() - last_check > 60:
                    self.ensure_game_running()
                    last_check = time.time()
                try:
                    self.step()
                    errors = 0
                except AdbError as e:
                    errors += 1
                    log.error("adb error (%d in a row): %s", errors, e)
                    if errors >= 10:
                        raise
                    time.sleep(min(30, 2 ** errors))
                time.sleep(self.cfg.interval)
        except KeyboardInterrupt:
            pass
        finally:
            mins = (time.time() - self.started) / 60
            log.info("Stopped after %.1f min. Stats: %s", mins, self.stats or "nothing tapped")
