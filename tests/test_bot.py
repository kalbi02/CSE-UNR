import json

import cv2
import numpy as np

from tower_bot.bot import Config, plan_taps
from tower_bot.vision import find_all


def _gem(size=30):
    g = np.zeros((size, size, 3), np.uint8)
    pts = np.array([[size // 2, 0], [size - 1, size // 2], [size // 2, size - 1], [0, size // 2]])
    cv2.fillPoly(g, [pts], (200, 50, 220))
    cv2.circle(g, (size // 2, size // 2), 4, (255, 255, 255), -1)
    return g


def _button():
    b = np.full((40, 120, 3), (40, 160, 40), np.uint8)
    cv2.putText(b, "RETRY", (15, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
    return b


def _screen(gems=(), button=None):
    rng = np.random.default_rng(0)
    s = rng.integers(0, 60, (800, 450, 3), dtype=np.uint8)
    for x, y in gems:
        s[y:y + 30, x:x + 30] = _gem()
    if button:
        x, y = button
        s[y:y + 40, x:x + 120] = _button()
    return s


def _config(tmp_path, targets):
    (tmp_path / "templates").mkdir()
    cv2.imwrite(str(tmp_path / "templates/gem.png"), _gem())
    cv2.imwrite(str(tmp_path / "templates/retry.png"), _button())
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"targets": targets}))
    return Config.load(p)


RETRY = {"name": "retry", "templates": ["templates/retry.png"], "end_frame": True, "stat": "runs"}
GEM = {"name": "gem", "templates": ["templates/gem.png"], "max_taps": 5, "threshold": 0.8}


def test_finds_multiple_gems():
    hits = find_all(_screen(gems=[(50, 100), (300, 500), (200, 700)]), _gem(), 0.8)
    assert sorted((m.x, m.y) for m in hits) == [(65, 115), (215, 715), (315, 515)]


def test_no_false_positives_on_noise():
    assert find_all(_screen(), _gem(), 0.8) == []


def test_retry_takes_priority_and_ends_frame(tmp_path):
    cfg = _config(tmp_path, [RETRY, GEM])
    taps = plan_taps(cfg, _screen(gems=[(50, 100)], button=(160, 600)), now=100)
    assert [(t.name, m.x, m.y) for t, m in taps] == [("retry", 220, 620)]


def test_gems_tapped_during_run(tmp_path):
    cfg = _config(tmp_path, [RETRY, GEM])
    taps = plan_taps(cfg, _screen(gems=[(50, 100), (300, 300)]), now=100)
    assert {(t.name, m.x, m.y) for t, m in taps} == {("gem", 65, 115), ("gem", 315, 315)}


def test_cooldown_and_region(tmp_path):
    cfg = _config(tmp_path, [dict(RETRY, cooldown=5), dict(GEM, region=[0, 0, 450, 400])])
    screen = _screen(gems=[(50, 100), (300, 500)], button=(160, 600))
    cfg.targets[0].last_tap = 98  # retry still cooling down
    taps = plan_taps(cfg, screen, now=100)
    assert [(t.name, m.x, m.y) for t, m in taps] == [("gem", 65, 115)]


def test_missing_template_is_skipped(tmp_path):
    cfg = _config(tmp_path, [RETRY, {"name": "x", "templates": ["templates/nope.png"]}])
    assert [t.name for t in cfg.targets] == ["retry"]
