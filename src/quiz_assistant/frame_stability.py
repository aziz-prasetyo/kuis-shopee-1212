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


def _build_interior_masks() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Build boolean masks over 96x96 cropped card (interior, questionSubRegion, optionsSubRegion, result)."""
    ys = np.arange(STABILITY_GRID_SIZE)[:, None]
    xs = np.arange(STABILITY_GRID_SIZE)[None, :]
    in_bounds = (xs >= 4) & (xs < 92) & (ys >= 21) & (ys < 92)
    timer_safety_corner = (ys < 24) & (xs < 24)
    interior_mask = in_bounds & (~timer_safety_corner)
    question_mask = interior_mask & (ys < 31)
    options_mask = interior_mask & (ys >= 42)
    result_mask = (xs >= 4) & (xs < 92) & (ys >= 25) & (ys < 92)
    return interior_mask, question_mask, options_mask, result_mask


_CARD_ROI_MASK = (
    (np.arange(STABILITY_GRID_SIZE)[:, None] >= 2)
    & (np.arange(STABILITY_GRID_SIZE)[:, None] < 92)
    & (np.arange(STABILITY_GRID_SIZE)[None, :] >= 4)
    & (np.arange(STABILITY_GRID_SIZE)[None, :] < 92)
)


(
    STABILITY_INTERIOR_MASK,
    STABILITY_QUESTION_MASK,
    STABILITY_OPTIONS_MASK,
    STABILITY_RESULT_MASK,
) = _build_interior_masks()
_INTERIOR_PIXEL_AREA = int(STABILITY_INTERIOR_MASK.sum())
_RESULT_PIXEL_AREA = int(STABILITY_RESULT_MASK.sum())


def _mask_has_cells(mask: np.ndarray) -> np.ndarray:
    return (
        mask.reshape(GRID_CELLS_DIM, 6, GRID_CELLS_DIM, 6).sum(axis=(1, 3)) > 0
    ).reshape(-1)


_CELL_HAS_MASK = _mask_has_cells(STABILITY_INTERIOR_MASK)
_Q_CELL_HAS_MASK = _mask_has_cells(STABILITY_QUESTION_MASK)
_OPT_CELL_HAS_MASK = _mask_has_cells(STABILITY_OPTIONS_MASK)
_Q_CELL_COUNT_MASK = (
    STABILITY_QUESTION_MASK.astype(np.int32)
    .reshape(GRID_CELLS_DIM, 6, GRID_CELLS_DIM, 6)
    .sum(axis=(1, 3))
    .reshape(-1)
)
_OPT_CELL_COUNT_MASK = (
    STABILITY_OPTIONS_MASK.astype(np.int32)
    .reshape(GRID_CELLS_DIM, 6, GRID_CELLS_DIM, 6)
    .sum(axis=(1, 3))
    .reshape(-1)
)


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
            "opt_result_ratio": 0.0,
            "opt_blue_ratio": 0.0,
            "ink_count": 0,
            "q_ink_count": 0,
            "opt_ink_count": 0,
            "active_blue_px": 0,
            "very_dark_opt_px": 0,
            "grey_opt_px": 0,
            "is_active_visual": False,
            "is_spectator_visual": False,
            "is_answer_reveal": False,
            "is_clean_question": False,
            "is_result_or_blank": True,
            "ink_grid": np.zeros(GRID_CELLS_DIM * GRID_CELLS_DIM, dtype=np.int32),
            "luma_grid": np.zeros(GRID_CELLS_DIM * GRID_CELLS_DIM, dtype=np.float32),
            "q_ink_grid": np.zeros(GRID_CELLS_DIM * GRID_CELLS_DIM, dtype=np.int32),
            "q_luma_grid": np.zeros(GRID_CELLS_DIM * GRID_CELLS_DIM, dtype=np.float32),
            "opt_ink_grid": np.zeros(GRID_CELLS_DIM * GRID_CELLS_DIM, dtype=np.int32),
            "opt_luma_grid": np.zeros(GRID_CELLS_DIM * GRID_CELLS_DIM, dtype=np.float32),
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
    q_ink = (luma < 185) & (chroma < 45) & STABILITY_QUESTION_MASK
    opt_ink = (luma < 205) & (chroma < 45) & STABILITY_OPTIONS_MASK
    is_ink = ((luma < 185) & (chroma < 45) & STABILITY_INTERIOR_MASK) | opt_ink

    is_strong_green = (g > 85) & ((g - r) >= 20) & ((g - b) >= 10)
    is_strong_red = (r > 165) & ((r - g) >= 35) & ((r - b) >= 30) & (np.abs(g - b) < 35)
    is_res_color = (is_strong_green | is_strong_red) & STABILITY_RESULT_MASK
    opt_res_color = (is_strong_green | is_strong_red) & STABILITY_OPTIONS_MASK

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

    q_ink_grid = (
        q_ink.astype(np.int32).reshape(GRID_CELLS_DIM, 6, GRID_CELLS_DIM, 6).sum(axis=(1, 3)).reshape(-1)
    )
    opt_ink_grid = (
        opt_ink.astype(np.int32).reshape(GRID_CELLS_DIM, 6, GRID_CELLS_DIM, 6).sum(axis=(1, 3)).reshape(-1)
    )
    q_luma_sum = (
        np.where(STABILITY_QUESTION_MASK, luma, 0.0)
        .reshape(GRID_CELLS_DIM, 6, GRID_CELLS_DIM, 6)
        .sum(axis=(1, 3))
        .reshape(-1)
    )
    opt_luma_sum = (
        np.where(STABILITY_OPTIONS_MASK, luma, 0.0)
        .reshape(GRID_CELLS_DIM, 6, GRID_CELLS_DIM, 6)
        .sum(axis=(1, 3))
        .reshape(-1)
    )
    q_luma_grid = np.where(_Q_CELL_COUNT_MASK > 0, q_luma_sum / np.maximum(1, _Q_CELL_COUNT_MASK), 0.0).astype(
        np.float32
    )
    opt_luma_grid = np.where(
        _OPT_CELL_COUNT_MASK > 0, opt_luma_sum / np.maximum(1, _OPT_CELL_COUNT_MASK), 0.0
    ).astype(np.float32)

    avg_luma = float(luma[STABILITY_INTERIOR_MASK].mean()) if _INTERIOR_PIXEL_AREA > 0 else 0.0
    white_ratio = float(is_white.sum()) / float(max(1, _INTERIOR_PIXEL_AREA))
    result_ratio = float(is_res_color.sum()) / float(max(1, _RESULT_PIXEL_AREA))
    opt_result_ratio = float(opt_res_color.sum()) / float(max(1, int(STABILITY_OPTIONS_MASK.sum())))
    ink_count = int(is_ink.sum())
    q_ink_count = int(q_ink.sum())
    opt_ink_count = int(opt_ink.sum())
    active_blue_px = int(((b > 130) & ((b - r) >= 35) & ((b - g) >= 5) & _CARD_ROI_MASK).sum())
    opt_blue_px = int(((b > 130) & ((b - r) >= 35) & ((b - g) >= 5) & STABILITY_OPTIONS_MASK).sum())
    opt_blue_ratio = float(opt_blue_px) / float(max(1, int(STABILITY_OPTIONS_MASK.sum())))
    very_dark_opt_px = int(((luma < 185) & (chroma < 45) & STABILITY_OPTIONS_MASK).sum())
    grey_opt_px = int(((luma >= 185) & (luma < 215) & (chroma < 45) & STABILITY_OPTIONS_MASK).sum())
    is_active_visual = bool((active_blue_px >= 18) or (very_dark_opt_px >= 15))
    is_spectator_visual = bool((active_blue_px < 12) and (very_dark_opt_px < 10) and (q_ink_count >= 10))
    is_answer_reveal = bool((opt_result_ratio >= 0.035) or (result_ratio >= 0.035))
    is_clean_question = (
        avg_luma >= 5.0
        and white_ratio >= 0.32
        and result_ratio < 0.003
        and 16 <= ink_count <= 3800
        and (ink_count >= 24 or q_ink_count >= 10)
    )
    is_result_or_blank = (avg_luma < 5.0) or (result_ratio >= 0.004) or (white_ratio < 0.22)

    return {
        "avg_luma": avg_luma,
        "white_ratio": white_ratio,
        "result_ratio": result_ratio,
        "opt_result_ratio": opt_result_ratio,
        "opt_blue_ratio": opt_blue_ratio,
        "ink_count": ink_count,
        "q_ink_count": q_ink_count,
        "opt_ink_count": opt_ink_count,
        "active_blue_px": active_blue_px,
        "very_dark_opt_px": very_dark_opt_px,
        "grey_opt_px": grey_opt_px,
        "is_active_visual": is_active_visual,
        "is_spectator_visual": is_spectator_visual,
        "is_answer_reveal": is_answer_reveal,
        "is_clean_question": is_clean_question,
        "is_result_or_blank": is_result_or_blank,
        "ink_grid": ink_grid,
        "luma_grid": luma_grid,
        "q_ink_grid": q_ink_grid,
        "q_luma_grid": q_luma_grid,
        "opt_ink_grid": opt_ink_grid,
        "opt_luma_grid": opt_luma_grid,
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


def min_shifted_grid_diff(
    a: np.ndarray | None,
    b: np.ndarray | None,
    max_dy: int = 1,
) -> float:
    """Minimum grid_diff across vertical row shifts [-max_dy..max_dy] to ignore top explanation-pill shifts."""
    if a is None or b is None or len(a) != len(b):
        return 1.0
    best = grid_diff(a, b)
    expected_len = GRID_CELLS_DIM * GRID_CELLS_DIM
    if len(a) != expected_len or max_dy <= 0:
        return best
    b_2d = np.asarray(b).reshape(GRID_CELLS_DIM, GRID_CELLS_DIM)
    for dy in range(-int(max_dy), int(max_dy) + 1):
        if dy == 0:
            continue
        shifted = np.zeros_like(b_2d)
        if dy > 0:
            shifted[dy:, :] = b_2d[:-dy, :]
        else:
            shifted[:dy, :] = b_2d[-dy:, :]
        d_s = grid_diff(a, shifted.reshape(-1))
        if d_s < best:
            best = d_s
    return best


def luma_grid_diff(
    a: np.ndarray | None,
    b: np.ndarray | None,
    cell_mask: np.ndarray = _CELL_HAS_MASK,
) -> float:
    """Return normalized mean absolute interior luminance delta in [0.0, 1.0]."""
    if a is None or b is None or len(a) != len(b):
        return 1.0
    if not np.any(cell_mask):
        return 0.0
    delta = np.abs(a[cell_mask] - b[cell_mask]).mean()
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


class TwoPhaseCardStateMachine:
    """Dual-subregion 5-state card lifecycle (IDLE -> AWAITING_OPTIONS -> SOLVED -> WAITING_NEXT_QUESTION | SPECTATOR_PAUSED)."""

    def __init__(
        self,
        settle_ms: int | str | float | None = None,
        *,
        required_frames: int = STABLE_CONSECUTIVE_FRAMES,
        ink_stable_thresh: float = 0.10,
        luma_stable_thresh: float = 0.035,
        dedup_diff_thresh: float = 0.18,
    ) -> None:
        self.settle_ms = resolve_transition_settle_ms(settle_ms)
        self.required_frames = max(1, int(required_frames))
        self.ink_stable_thresh = float(ink_stable_thresh)
        self.luma_stable_thresh = float(luma_stable_thresh)
        self.dedup_diff_thresh = float(dedup_diff_thresh)

        self.card_state: str = "IDLE"  # "IDLE" | "AWAITING_OPTIONS" | "SOLVED" | "WAITING_NEXT_QUESTION" | "SPECTATOR_PAUSED"
        self.stop_on_spectator: bool = False
        self._active_recovery_ticks: int = 0
        self.last_phase1_q_grid: np.ndarray | None = None
        self._reveal_q_grid: np.ndarray | None = None
        self._card_gone_during_wait: bool = False
        self.last_lock_q_ms: int | None = None
        self.last_lock_opt_ms: int | None = None
        self.options_placeholder_snapshot: dict[str, Any] | None = None
        self.last_solved_q_grid: np.ndarray | None = None
        self.last_solved_full_grid: np.ndarray | None = None
        self.last_solved_opt_blue_ratio: float = 0.0
        self.last_solved_at_ms: float = 0.0
        self.last_rendered_answer: dict[str, Any] | None = None
        self.ui_wiped_to_loading: bool = False
        self._last_locked_info: dict[str, Any] | None = None
        self._result_ticks: int = 0
        self._q_prev_ink: np.ndarray | None = None
        self._q_prev_luma: np.ndarray | None = None
        self._q_stable_since_ms: float | None = None
        self._q_stable_frames: int = 0
        self._opt_prev_ink: np.ndarray | None = None
        self._opt_prev_luma: np.ndarray | None = None
        self._opt_stable_since_ms: float | None = None
        self._opt_stable_frames: int = 0

    def _reset_q_window(self) -> None:
        self._q_prev_ink = None
        self._q_prev_luma = None
        self._q_stable_since_ms = None
        self._q_stable_frames = 0

    def _reset_opt_window(self) -> None:
        self._opt_prev_ink = None
        self._opt_prev_luma = None
        self._opt_stable_since_ms = None
        self._opt_stable_frames = 0

    def reset_for_new_question(self) -> None:
        """Transition cleanly back to IDLE without clearing prior-question dedup history."""
        self.card_state = "IDLE"
        self.options_placeholder_snapshot = None
        self.last_phase1_q_grid = None
        self._reveal_q_grid = None
        self._card_gone_during_wait = False
        self._result_ticks = 0
        self._active_recovery_ticks = 0
        self._reset_q_window()
        self._reset_opt_window()

    def force_stop_spectator(self, *, currently_active: bool = False) -> None:
        """Enable Spectator stop policy and latch SPECTATOR_PAUSED unless actively viewing an Active card."""
        self.stop_on_spectator = True
        self._result_ticks = 0
        self._active_recovery_ticks = 0
        self.last_phase1_q_grid = None
        self._reset_q_window()
        self._reset_opt_window()
        if not currently_active:
            self.card_state = "SPECTATOR_PAUSED"
            self.options_placeholder_snapshot = None
            self._reveal_q_grid = None
            self._card_gone_during_wait = False

    def force_start_spectator(self) -> None:
        """Resume Spectator solving immediately without stale dedup blocking the visible card."""
        self.stop_on_spectator = False
        self._active_recovery_ticks = 0
        self.last_solved_q_grid = None
        self.last_solved_full_grid = None
        self.last_phase1_q_grid = None
        self.reset_for_new_question()

    def apply_solve_response(self, response: dict[str, Any], *, timestamp_ms: float = 0.0) -> None:
        """Update card_state and dedup grids cleanly without ever wiping solved display on reveal/dedup."""
        if response.get("phase") == "READY_NO_QUESTION":
            # Blank ready-card (question text not rendered yet): stay calm in IDLE, never lock out the upcoming question
            if self.card_state not in ("SOLVED", "WAITING_NEXT_QUESTION", "SPECTATOR_PAUSED"):
                self.card_state = "IDLE"
                self.options_placeholder_snapshot = None
                self.last_phase1_q_grid = None
            self._reset_q_window()
            self._reset_opt_window()
            return

        if response.get("ignored") and response.get("spectator") and (
            response.get("spectator_paused") or self.stop_on_spectator
        ):
            self.card_state = "SPECTATOR_PAUSED"
            self.options_placeholder_snapshot = None
            self.last_phase1_q_grid = None
            self._reveal_q_grid = None
            self._card_gone_during_wait = False
            self._result_ticks = 0
            self._active_recovery_ticks = 0
            self._reset_q_window()
            self._reset_opt_window()
            return

        if (
            response.get("phase") == "ANSWER_REVEAL"
            or response.get("skip") is True
            or response.get("next_state") == "WAITING_NEXT_QUESTION"
            or response.get("already_solved")
        ):
            self.card_state = "WAITING_NEXT_QUESTION"
            self.ui_wiped_to_loading = False
            if response.get("already_solved") and self._last_locked_info is not None:
                if self.last_solved_q_grid is None:
                    self.last_solved_q_grid = self._last_locked_info["q_ink_grid"]
                if self.last_solved_full_grid is None:
                    self.last_solved_full_grid = self._last_locked_info["ink_grid"]
                self.last_solved_opt_blue_ratio = float(
                    self._last_locked_info.get("opt_blue_ratio", self.last_solved_opt_blue_ratio)
                )
            if self.last_rendered_answer is None and (
                response.get("letter") or response.get("text") or response.get("answer")
            ):
                self.last_rendered_answer = {
                    "letter": str(response.get("letter") or ""),
                    "text": str(response.get("text") or ""),
                    "answer": str(response.get("answer") or ""),
                    "reasoning": str(response.get("reasoning") or ""),
                    "confidence_pct": response.get("confidence_pct"),
                }
            if self._reveal_q_grid is None:
                if self.last_solved_q_grid is not None:
                    self._reveal_q_grid = self.last_solved_q_grid
                elif self._last_locked_info is not None:
                    self._reveal_q_grid = self._last_locked_info["q_ink_grid"]
            self._card_gone_during_wait = False
            self.options_placeholder_snapshot = None
            self.last_phase1_q_grid = None
            self._result_ticks = 0
            self._reset_q_window()
            self._reset_opt_window()
            return

        if response.get("ignored"):
            self.reset_for_new_question()
            return
        if response.get("phase") == "QUESTION_ONLY":
            self.card_state = "AWAITING_OPTIONS"
            self.last_rendered_answer = None
            self.ui_wiped_to_loading = False
            if self._last_locked_info is not None:
                self.last_phase1_q_grid = self._last_locked_info["q_ink_grid"]
            return

        if self._last_locked_info is not None:
            self.last_solved_q_grid = self._last_locked_info["q_ink_grid"]
            self.last_solved_full_grid = self._last_locked_info["ink_grid"]
            self.last_solved_opt_blue_ratio = float(self._last_locked_info.get("opt_blue_ratio", 0.0))
        self.last_rendered_answer = {
            "letter": str(response.get("letter") or ""),
            "text": str(response.get("text") or ""),
            "answer": str(response.get("answer") or ""),
            "reasoning": str(response.get("reasoning") or ""),
            "confidence_pct": response.get("confidence_pct"),
        }
        self.ui_wiped_to_loading = False
        self.last_solved_at_ms = float(timestamp_ms)
        self.options_placeholder_snapshot = None
        self.last_phase1_q_grid = None
        self._reset_opt_window()
        self.card_state = "SOLVED"

    def observe(
        self,
        frame: Image.Image | bytes,
        *,
        timestamp_ms: float,
        full_screen: bool = True,
    ) -> dict[str, Any]:
        """Evaluate one frame under dual-subregion IDLE -> AWAITING_OPTIONS -> SOLVED -> WAITING_NEXT_QUESTION lifecycle."""
        info = analyze_masked_card_frame(frame, full_screen=full_screen)

        if self.card_state == "SPECTATOR_PAUSED":
            if not self.stop_on_spectator:
                self.reset_for_new_question()
            elif info["is_clean_question"] and info["is_active_visual"]:
                self._active_recovery_ticks += 1
                if self._active_recovery_ticks >= 2:
                    self.reset_for_new_question()
                else:
                    self._reset_q_window()
                    self._reset_opt_window()
                    return {
                        "trigger": False,
                        "trigger_phase": None,
                        "card_state": self.card_state,
                        "reason": "spectator_paused_active_check",
                        "lock_q_ms": self.last_lock_q_ms,
                        "lock_opt_ms": self.last_lock_opt_ms,
                        "info": info,
                    }
            else:
                self._active_recovery_ticks = 0
                self._reset_q_window()
                self._reset_opt_window()
                return {
                    "trigger": False,
                    "trigger_phase": None,
                    "card_state": self.card_state,
                    "reason": "spectator_paused",
                    "lock_q_ms": self.last_lock_q_ms,
                    "lock_opt_ms": self.last_lock_opt_ms,
                    "info": info,
                }

        if self.stop_on_spectator and info["is_clean_question"] and info["is_spectator_visual"]:
            self.card_state = "SPECTATOR_PAUSED"
            self.options_placeholder_snapshot = None
            self.last_phase1_q_grid = None
            self._reveal_q_grid = None
            self._card_gone_during_wait = False
            self._active_recovery_ticks = 0
            self._reset_q_window()
            self._reset_opt_window()
            return {
                "trigger": False,
                "trigger_phase": None,
                "card_state": self.card_state,
                "reason": "spectator_paused",
                "lock_q_ms": self.last_lock_q_ms,
                "lock_opt_ms": self.last_lock_opt_ms,
                "info": info,
            }

        if self.card_state == "WAITING_NEXT_QUESTION":
            blue_lock_cleared = info["opt_blue_ratio"] <= max(0.025, self.last_solved_opt_blue_ratio + 0.010)
            reveal_cleared = (info["opt_result_ratio"] < 0.020) and (info["result_ratio"] < 0.020) and blue_lock_cleared
            if not reveal_cleared:
                self._reset_q_window()
                self._reset_opt_window()
                return {
                    "trigger": False,
                    "trigger_phase": None,
                    "card_state": self.card_state,
                    "reason": "waiting_next_question",
                    "lock_q_ms": self.last_lock_q_ms,
                    "lock_opt_ms": self.last_lock_opt_ms,
                    "info": info,
                }
            if info["white_ratio"] < 0.22:
                self._card_gone_during_wait = True
                self.reset_for_new_question()
                return {
                    "trigger": False,
                    "trigger_phase": None,
                    "card_state": self.card_state,
                    "reason": "reveal_card_cleared",
                    "lock_q_ms": self.last_lock_q_ms,
                    "lock_opt_ms": self.last_lock_opt_ms,
                    "info": info,
                }
            if info["is_clean_question"]:
                ref_q = self.last_solved_q_grid if self.last_solved_q_grid is not None else self._reveal_q_grid
                q_diverged = True if ref_q is None else (min_shifted_grid_diff(info["q_ink_grid"], ref_q, max_dy=1) >= 0.18)
                if self._card_gone_during_wait or q_diverged:
                    self.reset_for_new_question()
                else:
                    self._reset_q_window()
                    self._reset_opt_window()
                    return {
                        "trigger": False,
                        "trigger_phase": None,
                        "card_state": self.card_state,
                        "reason": "waiting_next_question",
                        "lock_q_ms": self.last_lock_q_ms,
                        "lock_opt_ms": self.last_lock_opt_ms,
                        "info": info,
                    }
            else:
                self._reset_q_window()
                self._reset_opt_window()
                return {
                    "trigger": False,
                    "trigger_phase": None,
                    "card_state": self.card_state,
                    "reason": "waiting_next_question",
                    "lock_q_ms": self.last_lock_q_ms,
                    "lock_opt_ms": self.last_lock_opt_ms,
                    "info": info,
                }

        blue_lock_active = (
            info["opt_blue_ratio"] >= 0.025 and (info["opt_blue_ratio"] - self.last_solved_opt_blue_ratio) >= 0.015
        ) or (info["opt_blue_ratio"] >= 0.06)
        if self.card_state == "SOLVED" and (
            info["is_answer_reveal"]
            or info["opt_result_ratio"] >= 0.030
            or info["result_ratio"] >= 0.030
            or blue_lock_active
        ):
            self.card_state = "WAITING_NEXT_QUESTION"
            if self.last_solved_q_grid is not None:
                self._reveal_q_grid = self.last_solved_q_grid
            elif info["q_ink_count"] >= 10:
                self._reveal_q_grid = info["q_ink_grid"]
            self._card_gone_during_wait = False
            self.options_placeholder_snapshot = None
            self.last_phase1_q_grid = None
            self._result_ticks = 0
            self._reset_q_window()
            self._reset_opt_window()
            return {
                "trigger": False,
                "trigger_phase": None,
                "card_state": self.card_state,
                "reason": "post_answer_lock_or_reveal",
                "lock_q_ms": self.last_lock_q_ms,
                "lock_opt_ms": self.last_lock_opt_ms,
                "info": info,
            }

        if info["is_answer_reveal"]:
            self.card_state = "WAITING_NEXT_QUESTION"
            if self.last_solved_q_grid is not None:
                self._reveal_q_grid = self.last_solved_q_grid
            elif info["q_ink_count"] >= 10:
                self._reveal_q_grid = info["q_ink_grid"]
            self._card_gone_during_wait = False
            self.options_placeholder_snapshot = None
            self.last_phase1_q_grid = None
            self._result_ticks = 0
            self._reset_q_window()
            self._reset_opt_window()
            return {
                "trigger": False,
                "trigger_phase": None,
                "card_state": self.card_state,
                "reason": "answer_reveal_detected",
                "lock_q_ms": self.last_lock_q_ms,
                "lock_opt_ms": self.last_lock_opt_ms,
                "info": info,
            }

        if not info["is_clean_question"]:
            if self.card_state == "SOLVED" and info["white_ratio"] >= 0.22:
                self._result_ticks = 0
                self._reset_q_window()
                self._reset_opt_window()
                return {
                    "trigger": False,
                    "trigger_phase": None,
                    "card_state": self.card_state,
                    "reason": "solved_white_card_hold",
                    "lock_q_ms": self.last_lock_q_ms,
                    "lock_opt_ms": self.last_lock_opt_ms,
                    "info": info,
                }
            if info["is_result_or_blank"] and self.card_state in ("SOLVED", "AWAITING_OPTIONS"):
                self._result_ticks += 1
                if self._result_ticks >= 2:
                    self.reset_for_new_question()
            else:
                self._result_ticks = 0
            self._reset_q_window()
            self._reset_opt_window()
            return {
                "trigger": False,
                "trigger_phase": None,
                "card_state": self.card_state,
                "reason": "non_clean",
                "lock_q_ms": self.last_lock_q_ms,
                "lock_opt_ms": self.last_lock_opt_ms,
                "info": info,
            }

        self._result_ticks = 0
        q_ink = info["q_ink_grid"]
        q_luma = info["q_luma_grid"]
        opt_ink = info["opt_ink_grid"]
        opt_luma = info["opt_luma_grid"]
        d_solved_q = min_shifted_grid_diff(q_ink, self.last_solved_q_grid, max_dy=1)
        d_solved_full = grid_diff(info["ink_grid"], self.last_solved_full_grid)

        if self.card_state == "SOLVED":
            new_q_detected = (
                (not blue_lock_active)
                and info["opt_result_ratio"] < 0.015
                and info["result_ratio"] < 0.015
                and (
                    (self.last_solved_q_grid is not None and d_solved_q >= 0.18)
                    or (
                        (float(timestamp_ms) - self.last_solved_at_ms) >= 3500.0
                        and d_solved_full >= 0.26
                        and d_solved_q >= 0.14
                    )
                )
            )
            if not new_q_detected:
                return {
                    "trigger": False,
                    "trigger_phase": None,
                    "card_state": self.card_state,
                    "reason": "already_solved",
                    "lock_q_ms": self.last_lock_q_ms,
                    "lock_opt_ms": self.last_lock_opt_ms,
                    "info": info,
                }
            self.reset_for_new_question()

        if self.card_state == "AWAITING_OPTIONS" and self.options_placeholder_snapshot is not None:
            d_q_active = grid_diff(q_ink, self._last_locked_info["q_ink_grid"] if self._last_locked_info else None)
            if self._last_locked_info is not None and d_q_active >= 0.18:
                self.reset_for_new_question()
            else:
                snap = self.options_placeholder_snapshot
                d_opt_snap_ink = grid_diff(opt_ink, snap["ink_grid"])
                d_opt_snap_luma = luma_grid_diff(opt_luma, snap["luma_grid"], cell_mask=_OPT_CELL_HAS_MASK)
                ink_delta = abs(int(info["opt_ink_count"]) - int(snap["ink_count"]))
                revealed = (d_opt_snap_ink >= 0.16) or (d_opt_snap_luma >= 0.03) or (ink_delta >= 22)
                if not revealed:
                    self._reset_opt_window()
                    return {
                        "trigger": False,
                        "trigger_phase": None,
                        "card_state": self.card_state,
                        "reason": "awaiting_options_reveal",
                        "lock_q_ms": self.last_lock_q_ms,
                        "lock_opt_ms": self.last_lock_opt_ms,
                        "info": info,
                    }

                if self._opt_prev_ink is None or self._opt_prev_luma is None:
                    self._opt_prev_ink = opt_ink
                    self._opt_prev_luma = opt_luma
                    self._opt_stable_since_ms = float(timestamp_ms)
                    self._opt_stable_frames = 0
                    return {
                        "trigger": False,
                        "trigger_phase": None,
                        "card_state": self.card_state,
                        "reason": "options_baseline",
                        "lock_q_ms": self.last_lock_q_ms,
                        "lock_opt_ms": self.last_lock_opt_ms,
                        "info": info,
                    }

                d_prev_opt_ink = grid_diff(opt_ink, self._opt_prev_ink)
                d_prev_opt_luma = luma_grid_diff(opt_luma, self._opt_prev_luma, cell_mask=_OPT_CELL_HAS_MASK)
                self._opt_prev_ink = opt_ink
                self._opt_prev_luma = opt_luma
                if d_prev_opt_ink < self.ink_stable_thresh and d_prev_opt_luma < self.luma_stable_thresh:
                    if self._opt_stable_since_ms is None:
                        self._opt_stable_since_ms = float(timestamp_ms)
                    self._opt_stable_frames += 1
                    held_opt_ms = max(0, int(round(float(timestamp_ms) - self._opt_stable_since_ms)))
                    if self._opt_stable_frames >= self.required_frames and held_opt_ms >= max(0, self.settle_ms - 10):
                        self.last_lock_opt_ms = held_opt_ms
                        self._last_locked_info = info
                        self._reset_opt_window()
                        return {
                            "trigger": True,
                            "trigger_phase": "OPTIONS_REVEAL",
                            "card_state": self.card_state,
                            "reason": "options_locked",
                            "lock_q_ms": self.last_lock_q_ms,
                            "lock_opt_ms": held_opt_ms,
                            "info": info,
                        }
                    return {
                        "trigger": False,
                        "trigger_phase": None,
                        "card_state": self.card_state,
                        "reason": "options_settling",
                        "lock_q_ms": self.last_lock_q_ms,
                        "lock_opt_ms": held_opt_ms,
                        "info": info,
                    }
                self._opt_stable_since_ms = float(timestamp_ms)
                self._opt_stable_frames = 0
                return {
                    "trigger": False,
                    "trigger_phase": None,
                    "card_state": self.card_state,
                    "reason": "options_transitioning",
                    "lock_q_ms": self.last_lock_q_ms,
                    "lock_opt_ms": 0,
                    "info": info,
                }

        if (
            self.card_state == "AWAITING_OPTIONS"
            and self.last_phase1_q_grid is not None
            and grid_diff(q_ink, self.last_phase1_q_grid) < 0.14
        ):
            self._reset_q_window()
            return {
                "trigger": False,
                "trigger_phase": None,
                "card_state": self.card_state,
                "reason": "phase1_single_flight",
                "lock_q_ms": self.last_lock_q_ms,
                "lock_opt_ms": self.last_lock_opt_ms,
                "info": info,
            }

        # State == IDLE: prevent duplicate re-trigger on already-solved identical card
        if self.last_solved_full_grid is not None and d_solved_full < self.dedup_diff_thresh:
            self._reset_q_window()
            return {
                "trigger": False,
                "trigger_phase": None,
                "card_state": self.card_state,
                "reason": "already_solved_dedup",
                "lock_q_ms": self.last_lock_q_ms,
                "lock_opt_ms": self.last_lock_opt_ms,
                "info": info,
            }

        if self._q_prev_ink is None or self._q_prev_luma is None:
            self._q_prev_ink = q_ink
            self._q_prev_luma = q_luma
            self._q_stable_since_ms = float(timestamp_ms)
            self._q_stable_frames = 0
            return {
                "trigger": False,
                "trigger_phase": None,
                "card_state": self.card_state,
                "reason": "question_baseline",
                "lock_q_ms": self.last_lock_q_ms,
                "lock_opt_ms": self.last_lock_opt_ms,
                "info": info,
            }

        d_prev_q_ink = grid_diff(q_ink, self._q_prev_ink)
        d_prev_q_luma = luma_grid_diff(q_luma, self._q_prev_luma, cell_mask=_Q_CELL_HAS_MASK)
        self._q_prev_ink = q_ink
        self._q_prev_luma = q_luma
        if d_prev_q_ink < self.ink_stable_thresh and d_prev_q_luma < self.luma_stable_thresh:
            if self._q_stable_since_ms is None:
                self._q_stable_since_ms = float(timestamp_ms)
            self._q_stable_frames += 1
            held_q_ms = max(0, int(round(float(timestamp_ms) - self._q_stable_since_ms)))
            if self._q_stable_frames >= self.required_frames and held_q_ms >= max(0, self.settle_ms - 10):
                self.last_lock_q_ms = held_q_ms
                self.last_lock_opt_ms = None
                self._last_locked_info = info
                self.last_phase1_q_grid = q_ink.copy()
                self.options_placeholder_snapshot = {
                    "ink_grid": opt_ink.copy(),
                    "luma_grid": opt_luma.copy(),
                    "ink_count": int(info["opt_ink_count"]),
                }
                self._reset_q_window()
                self._reset_opt_window()
                return {
                    "trigger": True,
                    "trigger_phase": "INITIAL",
                    "card_state": self.card_state,
                    "reason": "question_locked",
                    "lock_q_ms": held_q_ms,
                    "lock_opt_ms": None,
                    "info": info,
                }
            return {
                "trigger": False,
                "trigger_phase": None,
                "card_state": self.card_state,
                "reason": "question_settling",
                "lock_q_ms": held_q_ms,
                "lock_opt_ms": None,
                "info": info,
            }

        self._q_stable_since_ms = float(timestamp_ms)
        self._q_stable_frames = 0
        return {
            "trigger": False,
            "trigger_phase": None,
            "card_state": self.card_state,
            "reason": "question_transitioning",
            "lock_q_ms": 0,
            "lock_opt_ms": None,
            "info": info,
        }
