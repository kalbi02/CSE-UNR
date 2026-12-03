"""Thin wrapper around the `adb` command line for screenshots and taps."""
from __future__ import annotations

import random
import shutil
import subprocess

import cv2
import numpy as np


class AdbError(RuntimeError):
    pass


class Device:
    def __init__(self, serial: str | None = None, adb_path: str = "adb"):
        self.adb = shutil.which(adb_path) or adb_path
        self.serial = serial

    def _cmd(self, *args: str) -> list[str]:
        base = [self.adb]
        if self.serial:
            base += ["-s", self.serial]
        return base + list(args)

    def _run(self, *args: str, timeout: float = 15) -> bytes:
        try:
            proc = subprocess.run(self._cmd(*args), capture_output=True, timeout=timeout)
        except FileNotFoundError as e:
            raise AdbError(f"adb not found at '{self.adb}'. Install Android platform-tools.") from e
        except subprocess.TimeoutExpired as e:
            raise AdbError(f"adb {' '.join(args)} timed out") from e
        if proc.returncode != 0:
            raise AdbError(proc.stderr.decode(errors="replace").strip() or f"adb exited {proc.returncode}")
        return proc.stdout

    def connect(self, address: str) -> None:
        out = self._run("connect", address).decode(errors="replace")
        if "connected" not in out:
            raise AdbError(out.strip())
        self.serial = address

    def screenshot(self) -> np.ndarray:
        """Return the current screen as a BGR image."""
        data = self._run("exec-out", "screencap", "-p")
        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise AdbError("Could not decode screenshot (is the device unlocked?)")
        return img

    def tap(self, x: int, y: int, jitter: int = 0) -> None:
        if jitter:
            x += random.randint(-jitter, jitter)
            y += random.randint(-jitter, jitter)
        self._run("shell", "input", "tap", str(int(x)), str(int(y)))
