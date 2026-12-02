"""Region-masked card-interior frame stability checker and 220ms transition settle tracker."""

from __future__ import annotations

import io
from typing import Any

import numpy as np
from PIL import Image

from .config import (
    CAPTURE_POLL_MS,
    STABLE_CONSECUTIVE_FRAMES,
    resolve_transition_settle_ms,
)
from .ocr_guard import detect_white_card_bbox

STABILITY_GRID_SIZE = 96
GRID_CELLS_DIM = 16


def _build_interior_masks() -> tuple[np.ndarray, np.ndarray]:
    """Build boolean masks over the 96x96 cropped card excluding timer, progress bar, and borders."""
    ys = np.arange(STABILITY_GRID_SIZE)[:, None]
    xs = np.arange(STABILITY_GRID_SIZE)[None, :]
    in_bounds = (xs >= 4) & (xs < 92) & (ys >= 21) & (ys < 92)
    timer_safety_corner = (ys < 26) & (xs < 24)
    interior_mask = in_bounds & (~timer_safety_corner)
    result_mask = (xs >= 4) & (xs < 92) & (ys >= 25) & (ys < 92)
    return interior_mask, result_mask


STABILITY_INTERIOR_MASK, STABILITY_RESULT_MASK = _build_interior_masks()
_INTERIOR_PIXEL_AREA = int(STABILITY_INTERIOR_MASK.sum())
_RESULT_PIXEL_AREA = int(STABILITY_RESULT_MASK.sum())
_CELL_HAS_MASK = (
    STABILITY_INTERIOR_MASK.reshape(GRID_CELLS_DIM, 6, GRID_CELLS_DIM, 6).sum(axis=(1, 3)) > 0
).reshape(-1)


def _to_rgb_image(frame: Image.Image | bytes) -> Image.Image:
    if isinstance(frame, (bytes, bytearray)):
        img = Image.open(io.BytesIO(bytes(frame)))
        return img.convert("RGB") if img.mode != "RGB" else img
    return frame.convert("RGB") if frame.mode != "RGB" else frame


def analyze_masked_card_frame(
    frame: Image.Image | bytes,
    *,
    full_screen: bool = True,
) -> dict[str, Any]:
    """Analyze frame stability features strictly inside the masked question+options card interior."""
    rgb = _to_rgb_image(frame)
    w, h = rgb.size
    if w < 16 or h < 16:
        return {
            "avg_luma": 0.0,
            "white_ratio": 0.0,
            "result_ratio": 0.0,
            "ink_count": 0,
            "is_clean_question": False,
            "is_result_or_blank": True,
            "ink_grid": np.zeros(GRID_CELLS_DIM * GRID_CELLS_DIM, dtype=np.int32),
            "luma_grid": np.zeros(GRID_CELLS_DIM * GRID_CELLS_DIM, dtype=np.float32),
            "bbox": (0, 0, w, h),
        }

    if full_screen:
        det = detect_white_card_bbox(rgb)
        bx1, by1, bx2, by2 = det["bbox"]
        card_rgb = rgb.crop((bx1, by1, bx2, by2))
    else:
        bx1, by1, bx2, by2 = 0, 0, w, h
        card_rgb = rgb

    small = np.asarray(
        card_rgb.resize((STABILITY_GRID_SIZE, STABILITY_GRID_SIZE), Image.BILINEAR),
        dtype=np.int16,
    )
    r = small[:, :, 0]
    g = small[:, :, 1]
    b = small[:, :, 2]
    max_c = np.maximum(np.maximum(r, g), b)
    min_c = np.minimum(np.minimum(r, g), b)
    chroma = max_c - min_c
    luma = 0.299 * r + 0.587 * g + 0.114 * b

    is_white = (r > 205) & (g > 205) & (b > 205) & (chroma < 35) & STABILITY_INTERIOR_MASK
    is_ink = (luma < 185) & (chroma < 45) & STABILITY_INTERIOR_MASK

    is_strong_green = (g > 85) & ((g - r) >= 20) & ((g - b) >= 10)
    is_strong_red = (r > 165) & ((r - g) >= 35) & ((r - b) >= 30) & (np.abs(g - b) < 35)
    is_res_color = (is_strong_green | is_strong_red) & STABILITY_RESULT_MASK

    ink_grid = (
        is_ink.astype(np.int32)
        .reshape(GRID_CELLS_DIM, 6, GRID_CELLS_DIM, 6)
        .sum(axis=(1, 3))
        .reshape(-1)
    )
    masked_luma = np.where(STABILITY_INTERIOR_MASK, luma, 0.0)
    luma_sum = (
        masked_luma.reshape(GRID_CELLS_DIM, 6, GRID_CELLS_DIM, 6)
        .sum(axis=(1, 3))
        .reshape(-1)
    )
    luma_cnt = (
        STABILITY_INTERIOR_MASK.astype(np.int32)
        .reshape(GRID_CELLS_DIM, 6, GRID_CELLS_DIM, 6)
        .sum(axis=(1, 3))
        .reshape(-1)
    )
    luma_grid = np.where(luma_cnt > 0, luma_sum / np.maximum(1, luma_cnt), 0.0).astype(np.float32)

    avg_luma = float(luma[STABILITY_INTERIOR_MASK].mean()) if _INTERIOR_PIXEL_AREA > 0 else 0.0
    white_ratio = float(is_white.sum()) / float(max(1, _INTERIOR_PIXEL_AREA))
    result_ratio = float(is_res_color.sum()) / float(max(1, _RESULT_PIXEL_AREA))
    ink_count = int(is_ink.sum())
    is_clean_question = (
        avg_luma >= 5.0
        and white_ratio >= 0.32
        and result_ratio < 0.003
        and 30 <= ink_count <= 3800
    )
    is_result_or_blank = (avg_luma < 5.0) or (result_ratio >= 0.004) or (white_ratio < 0.22)

    return {
        "avg_luma": avg_luma,
        "white_ratio": white_ratio,
        "result_ratio": result_ratio,
        "ink_count": ink_count,
        "is_clean_question": is_clean_question,
        "is_result_or_blank": is_result_or_blank,
        "ink_grid": ink_grid,
        "luma_grid": luma_grid,
        "bbox": (bx1, by1, bx2, by2),
    }


def grid_diff(a: np.ndarray | None, b: np.ndarray | None) -> float:
    """Return normalized L1 difference between two 16x16 masked ink grids."""
    if a is None or b is None or len(a) != len(b):
        return 1.0
    diff_sum = int(np.abs(a - b).sum())
    total_sum = int((a + b).sum())
    if total_sum < 35:
        return 0.0
    return float(diff_sum) / float(total_sum)


def luma_grid_diff(a: np.ndarray | None, b: np.ndarray | None) -> float:
    """Return normalized mean absolute interior luminance delta in [0.0, 1.0]."""
    if a is None or b is None or len(a) != len(b):
        return 1.0
    if not np.any(_CELL_HAS_MASK):
        return 0.0
    delta = np.abs(a[_CELL_HAS_MASK] - b[_CELL_HAS_MASK]).mean()
    return float(delta) / 255.0


class MaskedFrameStabilityTracker:
    """Require N consecutive stable card-interior frames spanning settle_ms before locking."""

    def __init__(
        self,
        settle_ms: int | str | float | None = None,
        *,
        poll_ms: int = CAPTURE_POLL_MS,
        required_frames: int = STABLE_CONSECUTIVE_FRAMES,
        ink_stable_thresh: float = 0.10,
        luma_stable_thresh: float = 0.035,
        dedup_diff_thresh: float = 0.18,
    ) -> None:
        self.settle_ms = resolve_transition_settle_ms(settle_ms)
        self.poll_ms = min(int(poll_ms), max(50, self.settle_ms // max(1, int(required_frames))))
        self.required_frames = max(1, int(required_frames))
        self.ink_stable_thresh = float(ink_stable_thresh)
        self.luma_stable_thresh = float(luma_stable_thresh)
        self.dedup_diff_thresh = float(dedup_diff_thresh)

        self.prev_ink_grid: np.ndarray | None = None
        self.prev_luma_grid: np.ndarray | None = None
        self.last_solved_ink_grid: np.ndarray | None = None
        self.stable_since_ms: float | None = None
        self.stable_frames: int = 0

    def reset(self, *, clear_solved: bool = False) -> None:
        """Reset transient stability window (optionally clearing solved dedup history)."""
        self.prev_ink_grid = None
        self.prev_luma_grid = None
        self.stable_since_ms = None
        self.stable_frames = 0
        if clear_solved:
            self.last_solved_ink_grid = None

    def observe(
        self,
        frame: Image.Image | bytes,
        *,
        timestamp_ms: float,
        full_screen: bool = True,
    ) -> dict[str, Any]:
        """Evaluate one frame and return lock/stability status."""
        info = analyze_masked_card_frame(frame, full_screen=full_screen)
        if not info["is_clean_question"]:
            self.reset(clear_solved=False)
            return {
                "locked": False,
                "reason": "non_clean",
                "lock_ms": 0,
                "stable_frames": 0,
                "d_prev_ink": 1.0,
                "d_prev_luma": 1.0,
                "d_solved": 1.0,
                "info": info,
            }

        ink_grid = info["ink_grid"]
        luma_grid = info["luma_grid"]
        d_solved = grid_diff(ink_grid, self.last_solved_ink_grid)
        if self.last_solved_ink_grid is not None and d_solved < self.dedup_diff_thresh:
            self.prev_ink_grid = ink_grid
            self.prev_luma_grid = luma_grid
            self.stable_since_ms = None
            self.stable_frames = 0
            return {
                "locked": False,
                "reason": "already_solved",
                "lock_ms": 0,
                "stable_frames": 0,
                "d_prev_ink": 0.0,
                "d_prev_luma": 0.0,
                "d_solved": d_solved,
                "info": info,
            }

        if self.prev_ink_grid is None or self.prev_luma_grid is None:
            self.prev_ink_grid = ink_grid
            self.prev_luma_grid = luma_grid
            self.stable_since_ms = float(timestamp_ms)
            self.stable_frames = 0
            return {
                "locked": False,
                "reason": "baseline",
                "lock_ms": 0,
                "stable_frames": 0,
                "d_prev_ink": 0.0,
                "d_prev_luma": 0.0,
                "d_solved": d_solved,
                "info": info,
            }

        d_prev_ink = grid_diff(ink_grid, self.prev_ink_grid)
        d_prev_luma = luma_grid_diff(luma_grid, self.prev_luma_grid)
        self.prev_ink_grid = ink_grid
        self.prev_luma_grid = luma_grid

        if d_prev_ink < self.ink_stable_thresh and d_prev_luma < self.luma_stable_thresh:
            if self.stable_since_ms is None:
                self.stable_since_ms = float(timestamp_ms)
            self.stable_frames += 1
            held_ms = max(0, int(round(float(timestamp_ms) - self.stable_since_ms)))
            if self.stable_frames >= self.required_frames and held_ms >= max(0, self.settle_ms - 10):
                self.last_solved_ink_grid = ink_grid
                frames_done = self.stable_frames
                self.stable_since_ms = None
                self.stable_frames = 0
                return {
                    "locked": True,
                    "reason": "locked",
                    "lock_ms": held_ms,
                    "stable_frames": frames_done,
                    "d_prev_ink": d_prev_ink,
                    "d_prev_luma": d_prev_luma,
                    "d_solved": d_solved,
                    "info": info,
                }
            return {
                "locked": False,
                "reason": "settling",
                "lock_ms": held_ms,
                "stable_frames": self.stable_frames,
                "d_prev_ink": d_prev_ink,
                "d_prev_luma": d_prev_luma,
                "d_solved": d_solved,
                "info": info,
            }

        self.stable_since_ms = float(timestamp_ms)
        self.stable_frames = 0
        return {
            "locked": False,
            "reason": "transitioning",
            "lock_ms": 0,
            "stable_frames": 0,
            "d_prev_ink": d_prev_ink,
            "d_prev_luma": d_prev_luma,
            "d_solved": d_solved,
            "info": info,
        }
