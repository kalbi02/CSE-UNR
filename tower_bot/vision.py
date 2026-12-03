"""Template matching helpers."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass
class Match:
    x: int  # centre x
    y: int  # centre y
    w: int
    h: int
    score: float


def load_template(path: str | Path) -> np.ndarray:
    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(f"Template not found or unreadable: {path}")
    return img


def find_all(screen: np.ndarray, template: np.ndarray, threshold: float = 0.85,
             max_matches: int = 20) -> list[Match]:
    """Find every location where `template` appears in `screen`, best first.

    Overlapping hits are collapsed (simple non-maximum suppression).
    """
    th, tw = template.shape[:2]
    sh, sw = screen.shape[:2]
    if th > sh or tw > sw:
        return []
    result = cv2.matchTemplate(screen, template, cv2.TM_CCOEFF_NORMED)
    result = np.nan_to_num(result, nan=-1.0, posinf=-1.0, neginf=-1.0)
    matches: list[Match] = []
    while len(matches) < max_matches:
        _, score, _, (x, y) = cv2.minMaxLoc(result)
        if score < threshold:
            break
        matches.append(Match(x + tw // 2, y + th // 2, tw, th, float(score)))
        # Blank out the neighbourhood so the next search finds a different object.
        x0, y0 = max(0, x - tw // 2), max(0, y - th // 2)
        result[y0:y + th // 2 + 1, x0:x + tw // 2 + 1] = -1.0
    return matches


def find_best(screen: np.ndarray, template: np.ndarray, threshold: float = 0.85) -> Match | None:
    hits = find_all(screen, template, threshold, max_matches=1)
    return hits[0] if hits else None


def annotate(screen: np.ndarray, labelled: list[tuple[str, Match]]) -> np.ndarray:
    out = screen.copy()
    for name, m in labelled:
        tl = (m.x - m.w // 2, m.y - m.h // 2)
        br = (m.x + m.w // 2, m.y + m.h // 2)
        cv2.rectangle(out, tl, br, (0, 255, 0), 2)
        cv2.putText(out, f"{name} {m.score:.2f}", (tl[0], max(12, tl[1] - 4)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)
    return out
