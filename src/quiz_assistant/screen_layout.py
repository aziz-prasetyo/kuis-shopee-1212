"""Pure, deterministic computer-vision layout & 4-screen geometry engine for Kuis Shopee 12.12."""

from __future__ import annotations

import io
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
from PIL import Image

from .config import LAYOUT_CALIBRATION, LayoutCalibration

ScreenState = Literal["PRE_QUIZ_LOBBY", "POST_QUIZ_ENDED", "QUIZ_ACTIVE", "UNKNOWN"]
CardMode = Literal["ACTIVE", "SPECTATOR", "PRACTICE"]


@dataclass(frozen=True)
class SubBlockBounds:
    """Normalized zero-gap flex-stack sub-block boundaries inside snapped Shopee white quiz card."""

    mask_timer_bottom_frac: float
    question_first_ink_frac: float | None
    spectator_mask_top_frac: float
    spectator_mask_bot_frac: float
    options_top_frac: float
    bottom_d_frac: float
    has_spectator_pill: bool
    has_blue_timer_bar: bool
    has_visible_options: bool
    is_answer_reveal: bool
    opt_blue_ratio: float
    question_block_top_frac: float = 0.0
    question_block_bottom_frac: float = 0.0
    option_a_top_frac: float = 0.0
    session_mode: str = "ACTIVE"
    is_practice: bool = False
    is_spectator: bool = False


def _to_rgb(img_or_bytes: Image.Image | bytes) -> Image.Image:
    if isinstance(img_or_bytes, Image.Image):
        return img_or_bytes if img_or_bytes.mode == "RGB" else img_or_bytes.convert("RGB")
    with Image.open(io.BytesIO(img_or_bytes)) as im:
        return im.convert("RGB")


def _measure_patch_dark_p5(rgb_or_gray_arr: np.ndarray) -> tuple[float, int]:
    """Compute 5th-percentile dark-pixel luminance (<200) to distinguish muted gray Spectator ink."""
    if rgb_or_gray_arr.size == 0:
        return 255.0, 0
    if rgb_or_gray_arr.ndim == 3:
        arr = rgb_or_gray_arr.astype(np.float32, copy=False)
        luma = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    else:
        luma = rgb_or_gray_arr.astype(np.float32, copy=False)
    dark = luma[luma < 200.0]
    if dark.size == 0:
        return 255.0, 0
    return float(np.percentile(dark, 5)), int(dark.size)


def detect_active_phone_viewport_with_frame(
    pil_img: Image.Image,
) -> tuple[tuple[int, int, int, int], tuple[int, int, int, int], bool]:
    """Detect (viewport_active_rect, phone_frame_rect, trimmed) stripping PC chrome & black Android system bars."""
    rgb = pil_img if pil_img.mode == "RGB" else pil_img.convert("RGB")
    w, h = rgb.size
    if w < 40 or h < 60:
        return (0, 0, w, h), (0, 0, w, h), False

    arr = np.asarray(rgb, dtype=np.uint8)
    step = 2 if (w >= 240 and h >= 240) else 1
    sub = arr[::step, ::step].astype(np.float32, copy=False)
    luma_s = 0.299 * sub[:, :, 0] + 0.587 * sub[:, :, 1] + 0.114 * sub[:, :, 2]
    max_c_s = sub.max(axis=2)

    col_active = (luma_s.mean(axis=0) > 14.0) | (((luma_s > 16.0) | (max_c_s > 22.0)).mean(axis=0) > 0.06)
    xs = np.where(col_active)[0]
    if xs.size == 0:
        return (0, 0, w, h), (0, 0, w, h), False

    vx1 = max(0, int(xs[0]) * step)
    vx2 = min(w, (int(xs[-1]) + 1) * step)
    sx0 = max(0, int(xs[0]))
    sx1 = min(sub.shape[1], int(xs[-1]) + 1)
    luma_sx = luma_s[:, sx0:sx1]
    max_sx = max_c_s[:, sx0:sx1]
    row_active = (luma_sx.mean(axis=1) > 14.0) | (((luma_sx > 16.0) | (max_sx > 22.0)).mean(axis=1) > 0.06)
    ys = np.where(row_active)[0]
    if ys.size == 0:
        return (0, 0, w, h), (0, 0, w, h), False

    vy1 = max(0, int(ys[0]) * step)
    vy2 = min(h, (int(ys[-1]) + 1) * step)
    pad = max(2, step)

    def _is_active_col(px_x: int) -> bool:
        col = arr[vy1:vy2, px_x]
        if col.size == 0:
            return False
        cf = col.astype(np.float32, copy=False)
        cl = 0.299 * cf[:, 0] + 0.587 * cf[:, 1] + 0.114 * cf[:, 2]
        return bool(cl.mean() > 14.0 or ((cl > 16.0) | (col.max(axis=1) > 22)).mean() > 0.06)

    def _is_active_row(px_y: int) -> bool:
        row = arr[px_y, vx1:vx2]
        if row.size == 0:
            return False
        rf = row.astype(np.float32, copy=False)
        rl = 0.299 * rf[:, 0] + 0.587 * rf[:, 1] + 0.114 * rf[:, 2]
        return bool(rl.mean() > 14.0 or ((rl > 16.0) | (row.max(axis=1) > 22)).mean() > 0.06)

    for px_x in range(max(0, vx1 - pad), min(vx2, vx1 + pad + 1)):
        if _is_active_col(px_x):
            vx1 = px_x
            break
    for px_x in range(min(w - 1, vx2 + pad), max(vx1, vx2 - pad - 1) - 1, -1):
        if _is_active_col(px_x):
            vx2 = px_x + 1
            break
    for px_y in range(max(0, vy1 - pad), min(vy2, vy1 + pad + 1)):
        if _is_active_row(px_y):
            vy1 = px_y
            break
    for px_y in range(min(h - 1, vy2 + pad), max(vy1, vy2 - pad - 1) - 1, -1):
        if _is_active_row(px_y):
            vy2 = px_y + 1
            break

    vw = vx2 - vx1
    vh = vy2 - vy1
    if vw <= 0 or vh <= 0 or (vw * vh) < int(0.15 * w * h):
        return (0, 0, w, h), (0, 0, w, h), False

    # Strip bright monochrome Windows title bar sitting immediately above dark Android status bar
    title_trimmed = False
    top_cap = min(64, max(20, int(vh * 0.085)))
    if vh >= 120 and vw >= 80 and (vy1 + top_cap + 10) < vy2:
        top_band = arr[vy1 : vy1 + top_cap, vx1:vx2].astype(np.float32, copy=False)
        tb_luma = 0.299 * top_band[:, :, 0] + 0.587 * top_band[:, :, 1] + 0.114 * top_band[:, :, 2]
        tb_chroma = top_band.max(axis=2) - top_band.min(axis=2)
        row_mean_luma = tb_luma.mean(axis=1)
        row_mean_chroma = tb_chroma.mean(axis=1)
        row_dark_frac = (tb_luma < 55.0).mean(axis=1)
        is_bright_chrome = (row_mean_luma >= 180.0) & (row_mean_chroma <= 28.0)

        min_bar_px = max(12, min(22, int(round(18.0 * (vh / 960.0)))))
        bar_start = -1
        for ry_i in range(0, min(6, len(is_bright_chrome))):
            if is_bright_chrome[ry_i]:
                bar_start = ry_i
                break
        if bar_start >= 0:
            cur_end = bar_start
            while cur_end < len(is_bright_chrome) and is_bright_chrome[cur_end]:
                cur_end += 1
            bar_h = cur_end - bar_start
            if min_bar_px <= bar_h <= 58:
                sb_start = cur_end
                sb_end = min(len(row_dark_frac), sb_start + max(8, int(vh * 0.035)))
                dark_sb_rows = int(((row_mean_luma[sb_start:sb_end] < 55.0) & (row_dark_frac[sb_start:sb_end] >= 0.75)).sum())
                if dark_sb_rows >= 3:
                    vy1 += cur_end
                    while vy1 < vy2 - 40 and not _is_active_row(vy1):
                        vy1 += 1
                    vh = vy2 - vy1
                    title_trimmed = True

    # Preserve full Android screen height inside phone_frame_rect when top/bottom dark rows are system bars (not letterbox)
    if (not title_trimmed) and vy1 <= int(h * 0.10) and (h - vy2) <= int(h * 0.10) and (0.38 <= (vw / float(max(1, h))) <= 0.62):
        vy1 = 0
        vy2 = h
        vh = h

    phone_frame_rect = (vx1, vy1, vw, vh)

    # Stage-0B: Trim black Android top notification bar (<= 10%) & bottom nav bar (<= 10%) even with white icons
    sys_trimmed = False
    if vh >= 160 and vw >= 80:
        x_s0 = vx1 + max(1, int(vw * 0.10))
        x_s1 = max(x_s0 + 1, vx1 + int(vw * 0.90))
        pf_h = vh

        def _classify_sys_band(y_a: int, y_b: int) -> tuple[np.ndarray, np.ndarray]:
            band_i = arr[y_a:y_b, x_s0:x_s1].astype(np.int16, copy=False)
            r_b = band_i[:, :, 0]
            g_b = band_i[:, :, 1]
            b_b = band_i[:, :, 2]
            dark_r = ((r_b <= 36) & (g_b <= 36) & (b_b <= 36)).mean(axis=1)
            app_px = (
                ((r_b - b_b) >= 35)
                | ((b_b - r_b) >= 35)
                | ((r_b >= 200) & (g_b >= 200) & (b_b >= 200))
            )
            is_app = (dark_r < 0.25) & (app_px.mean(axis=1) >= 0.50)
            return dark_r, is_app

        max_top_sys = min(vy2 - vy1 - 80, max(4, int(pf_h * 0.10)))
        if max_top_sys >= 4:
            top_dr, top_app = _classify_sys_band(vy1, vy1 + max_top_sys)
            app_run = 0
            top_trim = 0
            saw_dark = bool((top_dr[: min(4, len(top_dr))] >= 0.55).any())
            if saw_dark:
                for idx in range(len(top_dr)):
                    if top_app[idx]:
                        app_run += 1
                        if app_run >= 3:
                            top_trim = idx - 2
                            break
                    else:
                        app_run = 0
                        if top_dr[idx] >= 0.55:
                            top_trim = idx + 1
                if top_trim >= 3:
                    vy1 += top_trim
                    sys_trimmed = True

        cur_vh = vy2 - vy1
        max_bot_sys = min(cur_vh - 80, max(4, int(pf_h * 0.10)))
        if max_bot_sys >= 4:
            bot_dr, bot_app = _classify_sys_band(vy2 - max_bot_sys, vy2)
            app_run_b = 0
            bot_trim = 0
            saw_dark_b = bool((bot_dr[max(0, len(bot_dr) - 4) :] >= 0.55).any())
            if saw_dark_b:
                n_b = len(bot_dr)
                for offset in range(n_b):
                    idx = n_b - 1 - offset
                    if bot_app[idx]:
                        app_run_b += 1
                        if app_run_b >= 3:
                            bot_trim = offset - 2
                            break
                    else:
                        app_run_b = 0
                        if bot_dr[idx] >= 0.55:
                            bot_trim = offset + 1
                if bot_trim >= 3:
                    vy2 -= bot_trim
                    sys_trimmed = True
        vh = vy2 - vy1

    if vx1 <= 2 and vy1 <= 2 and vx2 >= (w - 2) and vy2 >= (h - 2) and not title_trimmed and not sys_trimmed:
        return (0, 0, w, h), phone_frame_rect, False
    return (vx1, vy1, vw, vh), phone_frame_rect, True


def detect_active_phone_viewport(
    pil_img: Image.Image,
) -> tuple[tuple[int, int, int, int], bool]:
    """Detect the active Android surface by stripping black bars and Windows title bars."""
    vp_rect, _, trimmed = detect_active_phone_viewport_with_frame(pil_img)
    return vp_rect, trimmed


def crop_to_active_phone_viewport(
    pil_img: Image.Image,
) -> tuple[Image.Image, tuple[int, int, int, int], bool]:
    """Crop PIL RGB image to its active trimmed phone viewport (vx, vy, vw, vh)."""
    rgb = pil_img if pil_img.mode == "RGB" else pil_img.convert("RGB")
    (vx, vy, vw, vh), trimmed = detect_active_phone_viewport(rgb)
    if not trimmed:
        return rgb, (vx, vy, vw, vh), False
    return rgb.crop((vx, vy, vx + vw, vy + vh)), (vx, vy, vw, vh), True


def detect_practice_background(
    vp_rgb: Image.Image,
) -> tuple[bool, float, float]:
    """Detect Shopee Practice Mode via outer blue gradient background (B - R >= 35 and B >= 135)."""
    rgb = vp_rgb if vp_rgb.mode == "RGB" else vp_rgb.convert("RGB")
    w, h = rgb.size
    if w < 80 or h < int(w * 1.40):
        return False, 0.0, 0.0
    arr = np.asarray(rgb, dtype=np.int16)
    y0, y1 = int(h * 0.24), max(int(h * 0.24) + 1, int(h * 0.72))
    lx1 = max(2, int(w * 0.036))
    rx0 = min(w - 2, int(w * 0.964))
    left_strip = arr[y0:y1, 1:lx1]
    right_strip = arr[y0:y1, rx0 : max(rx0 + 1, w - 1)]
    bot_strip = arr[int(h * 0.86) : max(int(h * 0.86) + 1, int(h * 0.95)), int(w * 0.10) : int(w * 0.90)]
    diffs: list[np.ndarray] = []
    blues: list[np.ndarray] = []
    for st in (left_strip, right_strip, bot_strip):
        if st.size >= 12:
            diffs.append((st[:, :, 2] - st[:, :, 0]).reshape(-1))
            blues.append(st[:, :, 2].reshape(-1))
    if not diffs:
        return False, 0.0, 0.0
    all_diff = np.concatenate(diffs)
    all_blue = np.concatenate(blues)
    mean_diff = float(all_diff.mean())
    mean_b = float(all_blue.mean())
    is_practice = (mean_diff >= 35.0) and (mean_b >= 135.0)
    return is_practice, mean_diff, mean_b


def detect_white_card_bbox(
    pil_img: Image.Image,
    cal: LayoutCalibration = LAYOUT_CALIBRATION,
) -> dict[str, Any]:
    """Detect tall white/light-grey Shopee quiz card via side-margin continuity + center fill."""
    raw_rgb = pil_img if pil_img.mode == "RGB" else pil_img.convert("RGB")
    rgb, (vp_x, vp_y, _, _), vp_trimmed = crop_to_active_phone_viewport(raw_rgb)
    w, h = rgb.size
    if w < 80 or h < 120:
        ow, oh = raw_rgb.size
        return {
            "found": False,
            "bbox": (0, 0, ow, oh),
            "top_pct": 0,
            "bot_pct": 100,
            "mode": "ACTIVE",
            "session_mode": "ACTIVE",
            "is_practice": False,
            "is_spectator": False,
            "upper_stacked_cards": 0,
            "upper_blue_ratio": 0.0,
            "p5_luma": 0.0,
            "tag": "FULL",
            "viewport_trimmed": vp_trimmed,
        }

    arr = np.asarray(rgb, dtype=np.uint8)
    step = 2 if (w >= 240 and h >= 480) else 1
    sub_all = arr[::step, ::step]
    sh, sw = sub_all.shape[:2]

    y1_s = max(0, int(sh * cal.card_scan_y0))
    y2_s = min(sh, int(sh * cal.card_scan_y1))
    band = sub_all[y1_s:y2_s, :]
    if band.size == 0:
        bx1, by1, bx2, by2 = int(w * 0.044), int(h * 0.25), int(w * 0.956), int(h * 0.65)
        return {
            "found": False,
            "bbox": (bx1 + vp_x, by1 + vp_y, bx2 + vp_x, by2 + vp_y),
            "top_pct": 25,
            "bot_pct": 65,
            "mode": "ACTIVE",
            "session_mode": "ACTIVE",
            "is_practice": False,
            "is_spectator": False,
            "upper_stacked_cards": 0,
            "upper_blue_ratio": 0.0,
            "p5_luma": 0.0,
            "tag": "FALLBACK(25-65%)",
            "viewport_trimmed": vp_trimmed,
        }

    is_practice_bg, _, _ = detect_practice_background(rgb)

    mn = band.min(axis=2)
    mx = band.max(axis=2)
    is_w = (mn >= 210) & ((mx - mn) <= 40)

    cx1_s = max(0, int(sw * 0.12))
    cx2_s = min(sw, int(sw * 0.88))
    cov = is_w[:, cx1_s:cx2_s].mean(axis=1)
    core = cov >= 0.68

    # Side-margin continuity holds through dark text, blue timer bars, grey pills & blue/green/red fills
    lm_x0, lm_x1 = int(sw * 0.044), max(int(sw * 0.044) + 1, int(sw * 0.078))
    rm_x0, rm_x1 = int(sw * 0.922), max(int(sw * 0.922) + 1, int(sw * 0.956))
    lm = is_w[:, lm_x0:lm_x1].mean(axis=1) >= 0.38
    rm = is_w[:, rm_x0:rm_x1].mean(axis=1) >= 0.38
    r_c = band[:, cx1_s:cx2_s, 0].astype(np.int16)
    g_c = band[:, cx1_s:cx2_s, 1].astype(np.int16)
    b_c = band[:, cx1_s:cx2_s, 2].astype(np.int16)
    if is_practice_bg:
        not_orange = np.ones(band.shape[0], dtype=bool)
    else:
        # True Shopee orange always has G - B >= 25 and R - B > 100; coral/pink red fills have G ~ B
        is_orange = (r_c > 205) & (g_c >= 75) & (g_c <= 155) & ((g_c - b_c) >= 25) & ((r_c - b_c) > 100)
        not_orange = is_orange.mean(axis=1) < 0.25
    in_card = core | (lm & rm & not_orange)

    closed = in_card.copy()
    for i in range(1, len(closed) - 1):
        if (not closed[i]) and closed[i - 1] and closed[i + 1]:
            closed[i] = True

    spans: list[tuple[int, int]] = []
    cur: int | None = None
    for idx, flag in enumerate(closed):
        if flag and cur is None:
            cur = idx
        elif (not flag) and cur is not None:
            if float(core[cur:idx].mean()) >= 0.18:
                spans.append((cur, idx))
            cur = None
    if cur is not None and float(core[cur:].mean()) >= 0.18:
        spans.append((cur, len(closed)))

    valid = [
        (a + y1_s, b + y1_s, (b - a) / float(sh))
        for a, b in spans
        if (a + y1_s) >= int(sh * 0.21) and cal.card_min_height_frac <= ((b - a) / float(sh)) <= cal.card_max_height_frac
    ]
    if valid:
        sy1_s, sy2_s, _ = max(valid, key=lambda x: x[2])
        arr_i = arr.astype(np.int16, copy=False)
        is_pure_w = (
            (arr_i[:, :, 0] >= 238)
            & (arr_i[:, :, 1] >= 238)
            & (arr_i[:, :, 2] >= 238)
            & ((arr_i.max(axis=2) - arr_i.min(axis=2)) <= 18)
        )
        cx1_f = max(0, int(round(w * 0.16)))
        cx2_f = min(w, int(round(w * 0.84)))
        y1_cand = max(0, sy1_s * step)
        y2_cand = min(h, sy2_s * step)
        # Flush top/bottom at first/last row where centered pure-white span >= 68% (pad=0)
        y1 = y1_cand
        for ry in range(max(0, y1_cand - 8), min(h - 10, y1_cand + 12)):
            if float(is_pure_w[ry, cx1_f:cx2_f].mean()) >= 0.68:
                y1 = ry
                break
        y2 = y2_cand
        for ry in range(min(h - 1, y2_cand + 8), max(y1 + 10, y2_cand - 12) - 1, -1):
            if float(is_pure_w[ry, cx1_f:cx2_f].mean()) >= 0.68:
                y2 = ry + 1
                break
        # Flush left/right as median boundary of pure-white pixels across middle 60% of card height (pad=0)
        ym0 = y1 + max(1, int(round((y2 - y1) * 0.20)))
        ym1 = max(ym0 + 1, y1 + int(round((y2 - y1) * 0.80)))
        mid_w = is_pure_w[ym0:ym1, :]
        l_edges: list[int] = []
        r_edges: list[int] = []
        for row_m in mid_w:
            r_xs = np.where(row_m)[0]
            if r_xs.size >= int(w * 0.65):
                l_edges.append(int(r_xs[0]))
                r_edges.append(int(r_xs[-1]) + 1)
        x1 = int(round(float(np.median(l_edges)))) if l_edges else int(round(w * 0.044))
        x2 = int(round(float(np.median(r_edges)))) if r_edges else int(round(w * 0.956))
        if (x2 - x1) >= int(w * 0.76):
            ch = max(1, y2 - y1)
            cw = max(1, x2 - x1)
            opt_patch = arr[
                y1 + int(ch * 0.42) : max(y1 + int(ch * 0.42) + 1, y2 - int(ch * 0.03)),
                x1 + int(cw * 0.06) : max(x1 + int(cw * 0.06) + 1, x2 - int(cw * 0.06)),
            ]
            p5, dark_cnt = _measure_patch_dark_p5(opt_patch)
            upper_stats = sub_all[
                max(0, int(sh * cal.active_stats_y0)) : max(1, int(sh * cal.active_stats_y1)),
                cx1_s:cx2_s,
            ].astype(np.int16)
            upper_blue_ratio = 0.0
            if upper_stats.size > 0:
                ub = (upper_stats[:, :, 2] > (upper_stats[:, :, 0] + 45)) & (upper_stats[:, :, 2] > 120)
                upper_blue_ratio = float(ub.mean())
            upper_s = sub_all[max(0, int(sh * 0.08)) : max(1, sy1_s - 2), cx1_s:cx2_s]
            upper_white_cnt = 0
            if upper_s.size > 0:
                u_mn = upper_s.min(axis=2)
                u_mx = upper_s.max(axis=2)
                u_row = ((u_mn >= 210) & ((u_mx - u_mn) <= 36)).mean(axis=1) >= 0.60
                in_u = False
                for uf in u_row:
                    if uf and not in_u:
                        upper_white_cnt += 1
                        in_u = True
                    elif not uf:
                        in_u = False
            is_spec_upper = (
                (upper_blue_ratio < cal.spectator_blue_max)
                and (upper_white_cnt >= 2)
                and (sy1_s >= int(sh * cal.spectator_card_top_min))
            )
            if is_practice_bg:
                mode: CardMode = "PRACTICE"
            else:
                mode = (
                    "ACTIVE"
                    if (upper_blue_ratio >= cal.active_stats_blue_min or (upper_blue_ratio >= 0.22 and upper_white_cnt < 2))
                    else ("SPECTATOR" if (is_spec_upper or (dark_cnt >= 30 and p5 > 65.0)) else "ACTIVE")
                )
            top_pct = max(0, int(round((y1 / float(h)) * 100.0)))
            bot_pct = min(100, int(round((y2 / float(h)) * 100.0)))
            return {
                "found": True,
                "bbox": (x1 + vp_x, y1 + vp_y, x2 + vp_x, y2 + vp_y),
                "top_pct": top_pct,
                "bot_pct": bot_pct,
                "mode": mode,
                "session_mode": mode,
                "is_practice": bool(is_practice_bg),
                "is_spectator": bool(mode == "SPECTATOR"),
                "upper_stacked_cards": upper_white_cnt,
                "upper_blue_ratio": round(upper_blue_ratio, 3),
                "p5_luma": round(p5, 1),
                "tag": f"CARD-BOX({top_pct}-{bot_pct}%) mode={mode}",
                "viewport_trimmed": vp_trimmed,
            }

    bx1, by1, bx2, by2 = int(w * 0.044), int(h * 0.25), int(w * 0.956), int(h * 0.65)
    opt_patch = arr[
        by1 + int((by2 - by1) * 0.42) : max(by1 + 1, by2 - int((by2 - by1) * 0.03)),
        bx1 + int((bx2 - bx1) * 0.06) : max(bx1 + 1, bx2 - int((bx2 - bx1) * 0.06)),
    ]
    p5, dark_cnt = _measure_patch_dark_p5(opt_patch)
    mode = "PRACTICE" if is_practice_bg else ("SPECTATOR" if (dark_cnt >= 30 and p5 > 65.0) else "ACTIVE")
    return {
        "found": False,
        "bbox": (bx1 + vp_x, by1 + vp_y, bx2 + vp_x, by2 + vp_y),
        "top_pct": 25,
        "bot_pct": 65,
        "mode": mode,
        "session_mode": mode,
        "is_practice": bool(is_practice_bg),
        "is_spectator": bool(mode == "SPECTATOR"),
        "upper_stacked_cards": 0,
        "upper_blue_ratio": 0.0,
        "p5_luma": round(p5, 1),
        "tag": f"FALLBACK(25-65%) mode={mode}",
        "viewport_trimmed": vp_trimmed,
    }


def detect_post_quiz_summary_visual(
    img_or_bytes: Image.Image | bytes,
    cal: LayoutCalibration = LAYOUT_CALIBRATION,
) -> bool:
    """Detect Post-Quiz blue summary card (Hasil Akhir) without false-triggering on Ruang Tunggu."""
    try:
        rgb = _to_rgb(img_or_bytes)
        vp_rgb, _, _ = crop_to_active_phone_viewport(rgb)
        w, h = vp_rgb.size
        if w < 100 or h < int(w * 1.25):
            return False
        det = detect_white_card_bbox(vp_rgb, cal=cal)
        if det.get("found") or det.get("is_practice"):
            return False
        arr = np.asarray(vp_rgb, dtype=np.int16)
        r = arr[:, :, 0]
        g = arr[:, :, 1]
        b = arr[:, :, 2]
        is_blue = (b > (r + 45)) & (b > 120)
        is_gold = (r > 180) & (g > 140) & (b < 90)
        # Measure over y=24%..37% (separates Hasil Akhir blue summary card from Ruang Tunggu header ending ~28%)
        card_y0 = int(h * cal.summary_blue_y0)
        card_y1 = max(card_y0 + 1, int(h * cal.summary_blue_y1))
        card_x0 = int(w * 0.10)
        card_x1 = max(card_x0 + 1, int(w * 0.90))
        blue_card_ratio = float(is_blue[card_y0:card_y1, card_x0:card_x1].mean())
        gold_px = int(
            is_gold[int(h * 0.20) : max(int(h * 0.20) + 1, int(h * 0.38)), int(w * 0.25) : int(w * 0.75)].sum()
        )
        btn_y0 = int(h * cal.summary_cta_y0)
        btn_y1 = max(btn_y0 + 1, int(h * cal.summary_cta_y1))
        btn_x0 = int(w * 0.12)
        btn_x1 = max(btn_x0 + 1, int(w * 0.88))
        blue_btn_ratio = float(is_blue[btn_y0:btn_y1, btn_x0:btn_x1].mean())
        return bool(
            blue_card_ratio >= cal.summary_blue_ratio_min
            and gold_px >= 4
            and blue_btn_ratio >= cal.summary_cta_blue_min
        )
    except Exception:
        return False


def classify_visual_screen_state(
    img_or_bytes: Image.Image | bytes,
    cal: LayoutCalibration = LAYOUT_CALIBRATION,
) -> tuple[ScreenState, dict[str, Any]]:
    """Classify full screen into PRE_QUIZ_LOBBY, POST_QUIZ_ENDED, or QUIZ_ACTIVE (ACTIVE/SPECTATOR)."""
    rgb = _to_rgb(img_or_bytes)
    vp_rgb, vp_rect, vp_trimmed = crop_to_active_phone_viewport(rgb)
    det = detect_white_card_bbox(vp_rgb, cal=cal)
    if det.get("found"):
        return "QUIZ_ACTIVE", det
    if detect_post_quiz_summary_visual(vp_rgb, cal=cal):
        det_out = dict(det)
        det_out["screen_state"] = "POST_QUIZ_ENDED"
        return "POST_QUIZ_ENDED", det_out
    w, h = vp_rgb.size
    if h >= int(w * 1.25):
        arr = np.asarray(vp_rgb, dtype=np.int16)
        r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
        is_blue = (b > (r + 45)) & (b > 120)
        luma = 0.299 * r + 0.587 * g + 0.114 * b
        chroma = np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)
        # Lobby Share button at y~53%..63% or white lobby rows at y~28%..55%
        cta_blue = float(is_blue[int(h * 0.52) : max(int(h * 0.52) + 1, int(h * 0.64)), int(w * 0.12) : int(w * 0.88)].mean())
        center_white = float(
            ((luma[int(h * 0.28) : int(h * 0.54), int(w * 0.15) : int(w * 0.85)] >= 225)
             & (chroma[int(h * 0.28) : int(h * 0.54), int(w * 0.15) : int(w * 0.85)] <= 30)).mean()
        )
        if cta_blue >= 0.30 or center_white >= 0.22:
            det_out = dict(det)
            det_out["screen_state"] = "PRE_QUIZ_LOBBY"
            return "PRE_QUIZ_LOBBY", det_out
    return "UNKNOWN", det


def _select_four_consistent_boxes(
    cands: list[tuple[int, int, int, int]],
    card_h: int,
    *,
    is_practice: bool = False,
    min_top_frac: float = 0.28,
) -> list[tuple[int, int, int, int]] | None:
    """Choose 4 evenly pitched stacked option boxes or interpolate from 3 uniform boxes."""
    if len(cands) == 3:
        cand3 = sorted(cands, key=lambda b: b[1])
        med_h = int(round(np.median([b[3] - b[1] for b in cand3])))
        pitches = [cand3[i + 1][1] - cand3[i][1] for i in range(2)]
        p_min = max(med_h + 2, min(pitches))
        bx1 = int(np.median([b[0] for b in cand3]))
        bx2 = int(np.median([b[2] for b in cand3]))
        min_a_y = int(card_h * min_top_frac)
        if pitches[0] > p_min * 1.55:
            ny1 = cand3[0][1] + p_min
            return [cand3[0], (bx1, ny1, bx2, ny1 + med_h), cand3[1], cand3[2]]
        if pitches[1] > p_min * 1.55:
            ny1 = cand3[1][1] + p_min
            return [cand3[0], cand3[1], (bx1, ny1, bx2, ny1 + med_h), cand3[2]]
        if cand3[0][1] >= int(card_h * (0.28 if is_practice else 0.36)) and (
            cand3[2][3] >= int(card_h * (0.78 if is_practice else 0.84))
            or ((cand3[0][1] - p_min) >= min_a_y and cand3[2][1] + p_min > int(card_h * 0.90))
        ):
            ny1 = max(min_a_y, cand3[0][1] - p_min)
            return [(bx1, ny1, bx2, ny1 + med_h)] + cand3
        # 3-row recovery: on timerless Practice reveal if only B,C,D matched and A sits 1*p above B, prepend A cleanly
        if is_practice and min_top_frac < 0.25 and (cand3[0][1] - p_min) >= int(card_h * min_top_frac):
            ny1 = cand3[0][1] - p_min
            return [(bx1, ny1, bx2, ny1 + med_h)] + cand3
        max_d_bot = int(card_h * (0.86 if is_practice and min_top_frac < 0.25 else 0.985))
        if cand3[2][1] + p_min + med_h <= max_d_bot:
            ny1 = cand3[2][1] + p_min
            return cand3 + [(bx1, ny1, bx2, min(card_h - 2, ny1 + med_h))]
        ny1 = max(min_a_y, cand3[0][1] - p_min)
        return [(bx1, ny1, bx2, ny1 + med_h)] + cand3
    if len(cands) < 4:
        return None
    sorted_c = sorted(cands, key=lambda b: b[1])
    best_group: list[tuple[int, int, int, int]] | None = None
    best_cost = 1e9
    n = len(sorted_c)
    for i in range(n - 3):
        for j in range(i + 1, n - 2):
            for k in range(j + 1, n - 1):
                for m in range(k + 1, n):
                    grp = [sorted_c[i], sorted_c[j], sorted_c[k], sorted_c[m]]
                    heights = [b[3] - b[1] for b in grp]
                    gaps = [grp[idx + 1][1] - grp[idx][3] for idx in range(3)]
                    pitches = [grp[idx + 1][1] - grp[idx][1] for idx in range(3)]
                    if any(g < -4 for g in gaps):
                        continue
                    avg_h = sum(heights) / 4.0
                    avg_p = sum(pitches) / 3.0
                    if avg_h < card_h * 0.065 or avg_h > card_h * 0.165:
                        continue
                    if avg_p < card_h * 0.115 or avg_p > card_h * 0.185:
                        continue
                    var_h = sum(abs(hh - avg_h) for hh in heights)
                    var_p = sum(abs(pp - avg_p) for pp in pitches)
                    bottom_anchor_penalty = 0.0 if is_practice else max(0.0, (card_h * 0.90) - grp[-1][3]) * 0.5
                    cost = var_h + 1.5 * var_p + bottom_anchor_penalty
                    if cost < best_cost:
                        best_cost = cost
                        best_group = grp
    if best_group is not None and best_cost <= max(28.0, card_h * 0.10):
        return best_group
    return None


def _project_option_slots_from_highlight(
    arr: np.ndarray,
    h: int,
    w: int,
    max_top_frac: float = LAYOUT_CALIBRATION.spectator_opt_top_max,
    min_top_frac: float = LAYOUT_CALIBRATION.active_opt_top_min,
    is_practice: bool = False,
) -> list[tuple[int, int, int, int]] | None:
    """Reconstruct all 4 A-D slots when a blue/green/red selected/revealed option stands out."""
    r = arr[:, :, 0].astype(np.int16)
    g = arr[:, :, 1].astype(np.int16)
    b = arr[:, :, 2].astype(np.int16)
    is_blue = ((b > r + 45) & (b > 130)) | ((b - r >= 8) & (b >= 220) & (r < 248))
    is_green = ((g - r >= 10) & (g - b >= 8) & (g >= 145)) if is_practice else ((g - r >= 12) & (g >= 85))
    is_red = ((r - g >= 14) & (r >= 165) & (np.abs(g - b) < 55))
    hl = is_blue | is_green | is_red
    y_scan0 = int(h * (0.16 if is_practice else 0.32))
    y_scan1 = min(h, int(h * (0.87 if is_practice else 0.975)))
    row_cov = hl[y_scan0:y_scan1, int(w * 0.12) : int(w * 0.88)].mean(axis=1) >= 0.35
    runs: list[tuple[int, int]] = []
    cur: int | None = None
    for idx, flg in enumerate(row_cov):
        if flg and cur is None:
            cur = idx
        elif (not flg) and cur is not None:
            if (idx - cur) >= max(8, int(h * 0.055)):
                runs.append((y_scan0 + cur, y_scan0 + idx))
            cur = None
    if cur is not None and (len(row_cov) - cur) >= max(8, int(h * 0.055)):
        runs.append((y_scan0 + cur, y_scan0 + len(row_cov)))
    if not runs:
        return None
    by1, by2 = runs[0]
    row_h = max(int(h * 0.105), min(int(h * 0.142), by2 - by1))
    pitch_min = int(round(h * (LAYOUT_CALIBRATION.spectator_pitch_min if min_top_frac >= 0.38 else LAYOUT_CALIBRATION.active_pitch_min)))
    pitch_max = int(round(h * (LAYOUT_CALIBRATION.spectator_pitch_max if min_top_frac >= 0.38 else 0.172 if is_practice else LAYOUT_CALIBRATION.active_pitch_max)))
    pitch = max(pitch_min, min(pitch_max, int(round(row_h * 1.15))))
    bx1, bx2 = int(w * 0.05), int(w * 0.95)
    target_bot = int(h * (0.835 if is_practice and by1 < int(h * 0.28) else 0.960))
    slots_below = max(0, min(3, int(round((target_bot - by2) / float(max(12, pitch))))))
    bottom_d = min(int(round(h * (0.86 if is_practice and by1 < int(h * 0.28) else 0.975))), by2 + slots_below * pitch)
    if slots_below == 3 and int(round(h * min_top_frac)) <= by1 <= int(round(h * 0.46)):
        top_a = by1
    else:
        top_a = max(
            int(round(h * min_top_frac)),
            min(int(round(h * max_top_frac)), bottom_d - 4 * pitch + int(round(h * 0.012))),
        )
    return [(bx1, top_a + i * pitch, bx2, min(h - 2, top_a + i * pitch + row_h)) for i in range(4)]


def detect_option_boxes(
    card_rgb: Image.Image,
    is_spectator_hint: bool | None = None,
    cal: LayoutCalibration = LAYOUT_CALIBRATION,
    is_practice_hint: bool = False,
) -> tuple[dict[str, tuple[int, int, int, int]], dict[str, tuple[int, int, int, int]]] | tuple[None, None]:
    """Locate 4 stacked option boxes A-D color-agnostically and isolate borderless text crops."""
    rgb = card_rgb if card_rgb.mode == "RGB" else card_rgb.convert("RGB")
    arr = np.asarray(rgb, dtype=np.uint8)
    h, w = arr.shape[:2]
    if w < 80 or h < 120:
        return None, None
    gray = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    bg_luma = float(np.median(gray[:, int(w * 0.02) : max(int(w * 0.02) + 1, int(w * 0.04))]))

    has_blue_timer_top = False
    if is_practice_hint:
        arr_i = arr.astype(np.int16)
        ty0 = max(2, int(h * 0.03))
        ty1 = max(ty0 + 1, int(h * 0.20))
        blue_top = (arr_i[ty0:ty1, int(w * 0.05) : int(w * 0.92), 2] > arr_i[ty0:ty1, int(w * 0.05) : int(w * 0.92), 0] + 35) & (
            arr_i[ty0:ty1, int(w * 0.05) : int(w * 0.92), 2] > 115
        )
        has_blue_timer_top = bool((blue_top.mean(axis=1) >= 0.10).any())
        # Never clamp Practice optTop to 0.30/0.34; timerless reveals start around ~0.18-0.22*h
        min_top_frac = 0.080 if not has_blue_timer_top else 0.240
        max_top_frac = 0.410
        def_top_frac = 0.215 if not has_blue_timer_top else 0.355
        def_pitch = 0.156 if not has_blue_timer_top else 0.152
    else:
        min_top_frac = 0.320 if is_spectator_hint is True else 0.260
        max_top_frac = cal.active_opt_top_max if is_spectator_hint is False else cal.spectator_opt_top_max
        def_top_frac = 0.406 if is_spectator_hint is True else 0.355
        def_pitch = cal.spectator_pitch_default if is_spectator_hint is True else cal.active_pitch_default

    y0 = int(h * (0.08 if (is_practice_hint and not has_blue_timer_top) else (0.16 if is_practice_hint else 0.26)))
    y1 = min(h, int(h * 0.99))
    left_strip = gray[y0:y1, int(w * 0.03) : max(int(w * 0.03) + 1, int(w * 0.16))]
    l_rgb = arr[y0:y1, int(w * 0.03) : max(int(w * 0.03) + 1, int(w * 0.16))].astype(np.int16)
    l_gray = 0.299 * l_rgb[:, :, 0] + 0.587 * l_rgb[:, :, 1] + 0.114 * l_rgb[:, :, 2]
    l_chroma = l_rgb.max(axis=2) - l_rgb.min(axis=2)
    # Catch dimmed light-blue/grey badges (B-R>=4 or luma 230..247) + vivid green/red/blue badges
    left_badge_any = (
        (((l_rgb[:, :, 2] - l_rgb[:, :, 0]) >= 4) & (l_gray < 248))
        | ((l_chroma < 24) & (l_gray >= 210) & (l_gray <= 247))
        | ((l_rgb[:, :, 1] - l_rgb[:, :, 0]) >= 10)
        | ((l_rgb[:, :, 0] - l_rgb[:, :, 1]) >= 12)
    )
    right_strip = gray[y0:y1, int(w * 0.88) : max(int(w * 0.88) + 1, int(w * 0.97))]
    edge_thresh = max(220.0, bg_luma - 5.0)
    both_edge = ((left_strip.min(axis=1) < edge_thresh) | left_badge_any.any(axis=1)) & (right_strip.min(axis=1) < edge_thresh)

    closed = both_edge.copy()
    for i in range(1, len(closed) - 1):
        if (not closed[i]) and closed[i - 1] and closed[i + 1]:
            closed[i] = True

    raw_bands: list[tuple[int, int]] = []
    cur: int | None = None
    min_run = max(8, int(h * 0.035))
    for idx, flag in enumerate(closed):
        if flag and cur is None:
            cur = idx
        elif (not flag) and cur is not None:
            if (idx - cur) >= min_run:
                raw_bands.append((y0 + cur, y0 + idx))
            cur = None
    if cur is not None and (len(closed) - cur) >= min_run:
        raw_bands.append((y0 + cur, y0 + len(closed)))

    def _is_bottom_hint_strip(by1: int, by2: int) -> bool:
        bh_pct = (by2 - by1) / float(h)
        top_rel = by1 / float(h)
        if not is_practice_hint or top_rel < 0.80:
            return False
        if bh_pct < 0.092:
            return True
        # Check for orange/yellow (i)/bulb icon on the left without a square option badge
        left_p = arr[by1:by2, int(w * 0.03) : max(int(w * 0.03) + 1, int(w * 0.14))].astype(np.int16)
        has_warm_icon = bool(((left_p[:, :, 0] > 180) & (left_p[:, :, 1] > 120) & (left_p[:, :, 2] < 130)).any())
        return has_warm_icon and bh_pct < 0.11

    opt_cands: list[tuple[int, int, int, int]] = []
    for by1, by2 in raw_bands:
        bh_pct = (by2 - by1) / float(h)
        top_rel = by1 / float(h)
        if _is_bottom_hint_strip(by1, by2):
            continue
        if 0.075 <= bh_pct <= 0.165 and top_rel >= min_top_frac - 0.02:
            sub = gray[by1:by2, :]
            col_dark = (sub < max(220.0, bg_luma - 8.0)).mean(axis=0)
            lxs = np.where(col_dark[int(w * 0.02) : int(w * 0.14)] >= 0.35)[0]
            rxs = np.where(col_dark[int(w * 0.86) : int(w * 0.98)] >= 0.35)[0]
            bx1 = int(w * 0.02) + int(lxs[0]) if lxs.size else int(w * 0.045)
            bx2 = int(w * 0.86) + int(rxs[-1]) + 1 if rxs.size else int(w * 0.955)
            if (bx2 - bx1) >= int(w * 0.72):
                opt_cands.append((bx1, by1, bx2, by2))

    # Secondary fallback via horizontal box-border/fill contrast (luma <= 245 or sat >= 12) + left badge pairing
    if len(opt_cands) < 4:
        mid_rgb = arr[y0:y1, int(w * 0.12) : int(w * 0.88)].astype(np.int16)
        chroma = mid_rgb.max(axis=2) - mid_rgb.min(axis=2)
        hl_tint = (
            ((mid_rgb[:, :, 2] - mid_rgb[:, :, 0]) >= 6)
            | ((mid_rgb[:, :, 1] - mid_rgb[:, :, 0]) >= 10)
            | ((mid_rgb[:, :, 0] - mid_rgb[:, :, 1]) >= 12)
        )
        h_mask = ((gray[y0:y1, int(w * 0.12) : int(w * 0.88)] <= 245.0) | (chroma >= 12) | hl_tint).mean(axis=1) >= 0.65
        h_runs: list[tuple[int, int]] = []
        rcur: int | None = None
        for idx, fl in enumerate(h_mask):
            if fl and rcur is None:
                rcur = idx
            elif (not fl) and rcur is not None:
                ry1, ry2 = y0 + rcur, y0 + idx
                if (ry2 - ry1) / float(h) >= 0.075 and (ry1 / float(h)) >= min_top_frac - 0.02 and not _is_bottom_hint_strip(ry1, ry2):
                    h_runs.append((ry1, ry2))
                rcur = None
        if rcur is not None:
            ry1, ry2 = y0 + rcur, y1
            if (ry2 - ry1) / float(h) >= 0.075 and (ry1 / float(h)) >= min_top_frac - 0.02 and not _is_bottom_hint_strip(ry1, ry2):
                h_runs.append((ry1, ry2))
        run_cands = [(int(w * 0.045), a, int(w * 0.955), b) for a, b in h_runs if 0.075 <= ((b - a) / float(h)) <= 0.165]
        if len(run_cands) > len(opt_cands):
            opt_cands = run_cands

    selected = _select_four_consistent_boxes(opt_cands, h, is_practice=bool(is_practice_hint), min_top_frac=min_top_frac)
    if selected is None:
        selected = _project_option_slots_from_highlight(
            arr,
            h,
            w,
            max_top_frac=max_top_frac,
            min_top_frac=min_top_frac,
            is_practice=bool(is_practice_hint),
        )
    if selected is None:
        return None, None

    # Exclude any trailing Practice (i) strip if height < 0.72 * median_rowH
    if is_practice_hint and len(selected) == 4:
        hs_m = sorted([b[3] - b[1] for b in selected])
        med_rh = hs_m[1] if len(hs_m) >= 2 else (selected[0][3] - selected[0][1])
        if (selected[3][3] - selected[3][1]) < int(round(0.72 * med_rh)) and selected[3][1] >= int(h * 0.80):
            p3 = (selected[2][1] - selected[0][1]) // 2
            cand_top = selected[0][1] - p3
            if cand_top >= int(h * min_top_frac):
                selected = [(selected[0][0], cand_top, selected[0][2], cand_top + med_rh)] + selected[:3]

    # Stop question-ink scan immediately before the first option row (left square badge or tinted/bordered option box)
    q_scan_y0 = max(2, int(h * (0.045 if (is_practice_hint and not has_blue_timer_top) else 0.145)))
    q_scan_y1 = min(int(h * 0.44), y1 - 20)
    last_q_ink_y = q_scan_y0
    if q_scan_y1 > q_scan_y0 + 4:
        arr_i_q = arr.astype(np.int16)
        excl_q_y = 0 if (is_practice_hint and not has_blue_timer_top) else int(round(h * 0.175))
        excl_q_x = int(round(w * 0.22))
        opt_badge_x0, opt_badge_x1 = int(w * 0.05), max(int(w * 0.05) + 1, int(w * 0.14))
        opt_mid_x0, opt_mid_x1 = int(w * 0.12), max(int(w * 0.12) + 1, int(w * 0.88))
        for qy in range(q_scan_y0, q_scan_y1):
            # Check if this row belongs to an option box (square badge tile OR tinted/bordered option row)
            if qy >= int(h * (0.14 if (is_practice_hint and not has_blue_timer_top) else 0.24)):
                b_sl = arr_i_q[qy, opt_badge_x0:opt_badge_x1]
                b_g = 0.299 * b_sl[:, 0] + 0.587 * b_sl[:, 1] + 0.114 * b_sl[:, 2]
                b_ch = b_sl.max(axis=1) - b_sl.min(axis=1)
                has_opt_badge = (
                    (((b_sl[:, 2] - b_sl[:, 0]) >= 5) & (b_g < 248))
                    | ((b_ch < 24) & (b_g >= 210) & (b_g <= 246))
                    | ((b_sl[:, 1] - b_sl[:, 0]) >= 10)
                    | ((b_sl[:, 0] - b_sl[:, 1]) >= 12)
                ).mean() >= 0.45
                m_sl = arr_i_q[qy, opt_mid_x0:opt_mid_x1]
                m_g = 0.299 * m_sl[:, 0] + 0.587 * m_sl[:, 1] + 0.114 * m_sl[:, 2]
                m_tint = (
                    ((m_sl[:, 2] - m_sl[:, 0]) >= 10)
                    | ((m_sl[:, 1] - m_sl[:, 0]) >= 10)
                    | ((m_sl[:, 0] - m_sl[:, 1]) >= 12)
                ).mean() >= 0.35
                m_border = (m_g <= 242.0).mean() >= 0.65
                if has_opt_badge or m_tint or m_border:
                    break
            row_x0 = excl_q_x if qy < excl_q_y else int(w * 0.04)
            row_sl = arr_i_q[qy, row_x0 : int(w * 0.92)]
            row_g = 0.299 * row_sl[:, 0] + 0.587 * row_sl[:, 1] + 0.114 * row_sl[:, 2]
            row_ch = row_sl.max(axis=1) - row_sl.min(axis=1)
            if ((row_g < 120.0) & (row_ch <= 45)).sum() >= max(4, int(w * 0.015)):
                last_q_ink_y = qy

    # Mandatory 4-row bottom-up option stack anchor across ALL Practice & Live states
    pitches_sel = [selected[i + 1][1] - selected[i][1] for i in range(3) if selected[i + 1][1] > selected[i][1]]
    heights_sel = [b[3] - b[1] for b in selected if b[3] > b[1]]
    avg_pitch_px = int(round(float(np.median(pitches_sel)))) if pitches_sel else int(round(h * def_pitch))
    avg_row_h_px = int(round(float(np.median(heights_sel)))) if heights_sel else max(12, int(round(avg_pitch_px * 0.84)))
    opt_bottom_px = selected[-1][3] if is_practice_hint else max(selected[-1][3], min(h - 2, int(round(h * 0.955))))
    stack_h_px = opt_bottom_px - selected[0][1]
    min_q_floor_px = max(int(round(h * min_top_frac)), last_q_ink_y + 4)

    expected_opt_a_top = opt_bottom_px - 3 * avg_pitch_px - avg_row_h_px - 2
    expected_opt_a_top = max(min_q_floor_px, min(int(round(h * max_top_frac)), expected_opt_a_top))

    needs_bottom_up_snap = (
        (stack_h_px < int(round(3.55 * avg_pitch_px)))
        or (selected[0][1] > expected_opt_a_top + max(4, int(round(0.18 * avg_row_h_px))))
        or (selected[0][1] < min_q_floor_px)
    )
    if needs_bottom_up_snap:
        snapped_top = expected_opt_a_top
        pitch_snap = max(12, int(round((opt_bottom_px - snapped_top - avg_row_h_px) / 3.0)))
        selected = [
            (
                selected[min(i, len(selected) - 1)][0],
                snapped_top + i * pitch_snap,
                selected[min(i, len(selected) - 1)][2],
                min(h - 2, snapped_top + i * pitch_snap + avg_row_h_px),
            )
            for i in range(4)
        ]

    top_a_y = selected[0][1]
    min_top_px = int(round(h * min_top_frac))
    max_top_px = int(round(h * max_top_frac))
    min_abs_a = min_top_px if is_practice_hint else int(round(h * 0.24))
    if top_a_y < min_abs_a or top_a_y > max_top_px:
        top_a_clamped = max(min_top_px, min(max_top_px, top_a_y))
        pitch_est = avg_pitch_px if is_practice_hint else int(round(h * def_pitch))
        row_h_est = avg_row_h_px if is_practice_hint else int(round(pitch_est * 0.82))
        selected = [
            (selected[i][0], top_a_clamped + i * pitch_est, selected[i][2], min(h - 2, top_a_clamped + i * pitch_est + row_h_est))
            for i in range(4)
        ]

    opt_boxes: dict[str, tuple[int, int, int, int]] = {}
    text_boxes: dict[str, tuple[int, int, int, int]] = {}
    for ltr, (bx1, by1, bx2, by2) in zip(("A", "B", "C", "D"), selected):
        opt_boxes[ltr] = (bx1, by1, bx2, by2)
        bw = bx2 - bx1
        bh = by2 - by1
        pad_y = max(2, min(6, bh // 12))
        iy1 = min(by2 - 4, by1 + pad_y)
        iy2 = max(iy1 + 6, by2 - pad_y)
        ix1 = min(bx2 - 8, bx1 + max(3, int(round(bw * 0.02))))
        ix2 = max(ix1 + 10, bx2 - max(3, int(round(bw * 0.02))))
        inset_rgb = arr[iy1:iy2, ix1:ix2]
        ih, iw = inset_rgb.shape[:2]
        if iw < 20 or ih < 6:
            text_boxes[ltr] = (ix1, iy1, ix2, iy2)
            continue

        inset_g = 0.299 * inset_rgb[:, :, 0] + 0.587 * inset_rgb[:, :, 1] + 0.114 * inset_rgb[:, :, 2]
        opt_bg = float(np.percentile(inset_g, 85))
        is_blue_badge = (inset_rgb[:, :, 2].astype(np.int16) - inset_rgb[:, :, 0].astype(np.int16)) > 8
        is_ink = (inset_g < (opt_bg - 18.0)) | is_blue_badge

        s_x0 = max(0, int(iw * 0.01))
        s_x1 = min(iw, int(iw * 0.24))
        col_has_ink = is_ink[:, s_x0:s_x1].any(axis=0)
        c_start: int | None = None
        c_end: int | None = None
        gap_lookahead = max(4, int(iw * 0.015))
        for ci in range(len(col_has_ink)):
            if col_has_ink[ci]:
                if c_start is None:
                    c_start = ci
                c_end = ci
            elif c_start is not None:
                if not col_has_ink[ci : min(len(col_has_ink), ci + gap_lookahead)].any():
                    break

        if c_end is not None:
            rel_cut = s_x0 + c_end + 1
            while rel_cut < min(iw - 10, int(iw * 0.26)) and (not is_ink[:, rel_cut].any()):
                rel_cut += 1
            text_x1_rel = max(s_x0 + c_end + 2, rel_cut - 3)
            if text_x1_rel < int(iw * 0.07) or text_x1_rel > int(iw * 0.26):
                text_x1_rel = int(iw * 0.15)
        else:
            text_x1_rel = int(iw * 0.15)

        text_boxes[ltr] = (ix1 + text_x1_rel, iy1, ix2, iy2)

    return opt_boxes, text_boxes


def _spectator_grey_pill_runs(
    arr: np.ndarray, gray: np.ndarray, y0: int, y1: int, w: int
) -> list[tuple[int, int]]:
    """Contiguous grey-pill row runs in [y0, y1) across inner card width x in [8%..92%]."""
    if y1 <= y0 + 2 or w < 60:
        return []
    x0, x1 = int(w * 0.08), max(int(w * 0.08) + 1, int(w * 0.92))
    band_rgb = arr[y0:y1, x0:x1].astype(np.int16)
    band_g = gray[y0:y1, x0:x1]
    chroma = band_rgb.max(axis=2) - band_rgb.min(axis=2)
    grey_ratio = ((band_g >= 218.0) & (band_g <= 247.0) & (chroma <= 16)).mean(axis=1)
    # Flanked-by-margins variant: light-grey margins at [8%..15%] & [85%..92%] around dark ink.
    lx0, lx1 = int(w * 0.08), max(int(w * 0.08) + 1, int(w * 0.15))
    rx0, rx1 = int(w * 0.85), max(int(w * 0.85) + 1, int(w * 0.92))
    full_g = gray[y0:y1]
    full_chr = arr[y0:y1].astype(np.int16).max(axis=2) - arr[y0:y1].astype(np.int16).min(axis=2)
    left_m = ((full_g[:, lx0:lx1] >= 224.0) & (full_g[:, lx0:lx1] <= 247.0) & (full_chr[:, lx0:lx1] <= 16)).mean(axis=1)
    right_m = ((full_g[:, rx0:rx1] >= 224.0) & (full_g[:, rx0:rx1] <= 247.0) & (full_chr[:, rx0:rx1] <= 16)).mean(axis=1)
    has_dark_ink = ((band_g < 170.0) & (chroma <= 60)).any(axis=1)
    is_pill_row = (grey_ratio >= 0.40) | ((left_m >= 0.80) & (right_m >= 0.80) & has_dark_ink)
    runs: list[tuple[int, int]] = []
    cur: int | None = None
    for i, flg in enumerate(is_pill_row):
        if flg and cur is None:
            cur = i
        elif (not flg) and cur is not None:
            runs.append((y0 + cur, y0 + i))
            cur = None
    if cur is not None:
        runs.append((y0 + cur, y1))
    return runs


def detect_spectator_pill_in_band(
    card_rgb: Image.Image,
    last_question_ink_y: int,
    opt_top: int,
    opt_left: int | None = None,
    opt_right: int | None = None,
) -> tuple[int, int, int, int] | None:
    """Spectator grey-pill box strictly inside [lastQuestionInkY+2 .. optTop-2], or None.

    A row is pill-grey when neutralGreyRatio >= 0.40 (luma 218..247, chroma <= 16)
    across x in [8%..92%], or dark ink is flanked by neutral margins. A contiguous
    run of height >= 2.2% of card height below lastQuestionInkY and above optTop wins.
    Returns {top: pillTop-1, bottom: pillBottom+1, left: optLeft, right: optRight}.
    """
    rgb = card_rgb if card_rgb.mode == "RGB" else card_rgb.convert("RGB")
    arr = np.asarray(rgb, dtype=np.uint8)
    h, w = arr.shape[:2]
    if w < 60 or h < 80:
        return None
    gray = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    scan_top = int(last_question_ink_y) + 2
    scan_bot = int(opt_top) - 2
    if scan_bot <= scan_top + 2:
        return None
    min_run = max(6, int(round(h * 0.022)))
    for run_top, run_bot in reversed(_spectator_grey_pill_runs(arr, gray, scan_top, scan_bot, w)):
        if (run_bot - run_top) >= min_run and run_top > int(last_question_ink_y):
            left = int(opt_left) if opt_left is not None else int(w * 0.08)
            right = int(opt_right) if opt_right is not None else int(w * 0.92)
            return (max(0, run_top - 1), min(h, run_bot + 1), left, right)
    return None


def detect_spectator_lock_pill(
    card_rgb: Image.Image,
    opt_a_y1: int | None = None,
    cal: LayoutCalibration = LAYOUT_CALIBRATION,
    is_spectator_hint: bool | None = None,
) -> tuple[int, int] | None:
    """Detect exact [pill_top_y, pill_bot_y] of Spectator horizontal uniform light-grey lock banner."""
    if is_spectator_hint is False:
        return None
    rgb = card_rgb if card_rgb.mode == "RGB" else card_rgb.convert("RGB")
    arr = np.asarray(rgb, dtype=np.uint8)
    h, w = arr.shape[:2]
    if w < 60 or h < 80:
        return None
    gray = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    bg_luma = float(np.median(gray[:, int(w * 0.02) : max(int(w * 0.02) + 1, int(w * 0.04))]))

    scan_top = int(round(h * cal.spec_pill_scan_y0))
    scan_bot = int(round(h * cal.spec_pill_scan_y1))
    if opt_a_y1 is not None:
        scan_top = max(int(h * 0.18), max(scan_top, opt_a_y1 - int(round(h * cal.spec_pill_top_offset_min))))
        scan_bot = min(scan_bot, opt_a_y1 - max(1, int(round(h * cal.spec_pill_min_gap_above_opt))))
    if scan_bot <= scan_top + 6:
        return None

    x0, x1 = int(w * 0.08), max(int(w * 0.08) + 1, int(w * 0.92))
    band_g = gray[scan_top:scan_bot, x0:x1]
    band_rgb = arr[scan_top:scan_bot, x0:x1].astype(np.int16)
    band_chr = band_rgb.max(axis=2) - band_rgb.min(axis=2)
    is_light_grey = (
        (band_chr < 15)
        & (band_rgb[:, :, 0] >= 218)
        & (band_rgb[:, :, 1] >= 218)
        & (band_rgb[:, :, 2] >= 218)
        & (band_g <= 246.0)
    )
    is_banner_row = (
        (((band_g <= min(245.0, bg_luma - 4.0)) & (band_chr < 15)).mean(axis=1) >= 0.70)
        & (is_light_grey.mean(axis=1) >= 0.15)
        & (band_chr.mean(axis=1) < 15.0)
    )

    runs: list[tuple[int, int]] = []
    cur: int | None = None
    for i, flg in enumerate(is_banner_row):
        if flg and cur is None:
            cur = i
        elif (not flg) and cur is not None:
            runs.append((scan_top + cur, scan_top + i))
            cur = None
    if cur is not None:
        runs.append((scan_top + cur, scan_bot))

    for by1, by2 in reversed(runs):
        bh_pct = (by2 - by1) / float(h)
        patch_g = gray[by1:by2, x0:x1]
        patch_chr = band_chr[by1 - scan_top : by2 - scan_top]
        p75_luma = float(np.percentile(patch_g, 75))
        med_luma = float(np.median(patch_g))
        # Reject bands that contain a left Option-A square badge (x=5%..12%)
        bx0, bx1 = max(0, int(w * 0.05)), max(1, int(w * 0.12))
        badge_rgb = arr[by1:by2, bx0:bx1].astype(np.int16)
        badge_chr = float((badge_rgb.max(axis=2) - badge_rgb.min(axis=2)).mean()) if badge_rgb.size else 0.0
        # Require clean lighter card gap above/below pill when space exists
        gap_above = float(np.median(gray[max(0, by1 - 4) : max(1, by1 - 1), x0:x1])) if by1 >= 4 else 255.0
        gap_below = float(np.median(gray[min(h - 1, by2 + 1) : min(h, by2 + 4), x0:x1])) if by2 + 3 < h else 255.0
        if (
            0.022 <= bh_pct <= 0.085
            and 216.0 <= p75_luma <= 246.0
            and 200.0 <= med_luma <= 246.0
            and float(patch_chr.mean()) < 15.0
            and badge_chr < 18.0
            and gap_above >= min(244.0, med_luma + 3.0)
            and gap_below >= min(244.0, med_luma + 3.0)
        ):
            pad_y = max(1, int(round(h * 0.002)))
            p_top = max(0, by1 - pad_y)
            p_bot = min((opt_a_y1 - max(2, int(round(h * 0.004)))) if opt_a_y1 is not None else h, by2 + pad_y)
            if p_bot > p_top + 4:
                return p_top, p_bot

    # Fallback (Spectator only): spec band scan [lastQuestionInkY+2 .. optTop-2].
    if opt_a_y1 is not None:
        band_top = max(int(h * 0.15), scan_top)
        band_bot = min(int(opt_a_y1) - 2, scan_bot)
        if band_bot > band_top + 4:
            runs = _spectator_grey_pill_runs(arr, gray, band_top, band_bot, w)
            min_run = max(6, int(round(h * 0.022)))
            bx0f, bx1f = int(w * 0.08), max(int(w * 0.08) + 1, int(w * 0.92))
            for r_top, r_bot in reversed(runs):
                if (r_bot - r_top) < min_run:
                    continue
                # Last question ink strictly above this run (dark neutral ink, inner width).
                above = gray[:r_top, bx0f:bx1f]
                above_chr = arr[:r_top, bx0f:bx1f].astype(np.int16).max(axis=2) - arr[:r_top, bx0f:bx1f].astype(np.int16).min(axis=2)
                ink_rows = np.where(((above < 170.0) & (above_chr <= 60)).any(axis=1))[0]
                last_ink = int(ink_rows[-1]) if ink_rows.size else 0
                if r_top >= last_ink + 2:
                    return (max(0, r_top - 1), min(h, r_bot + 1))
    return None


def detect_question_box(
    card_rgb: Image.Image,
    option_boxes: dict[str, tuple[int, int, int, int]],
    is_spectator_hint: bool | None = None,
    cal: LayoutCalibration = LAYOUT_CALIBRATION,
    is_practice_hint: bool = False,
) -> tuple[tuple[int, int, int, int], list[tuple[int, int, int, int]], bool]:
    """Detect chrome-free QUESTION_BOX with fixed-height MASK TIMER/INFO & exact SPECTATOR MASK bounds."""
    if is_practice_hint:
        is_spectator_hint = False
    rgb = card_rgb if card_rgb.mode == "RGB" else card_rgb.convert("RGB")
    arr = np.asarray(rgb, dtype=np.uint8)
    h, w = arr.shape[:2]
    gray = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    bg_luma = float(np.median(gray[:, int(w * 0.02) : max(int(w * 0.02) + 1, int(w * 0.04))]))
    opt_a_y1 = option_boxes["A"][1]
    excluded: list[tuple[int, int, int, int]] = []
    has_lock_banner = False

    # Bottom boundary q_y2: exact [pill_top, pill_bot] of Spectator neutral-grey lock pill strictly above Option A
    q_y2 = max(12, opt_a_y1 - 2)
    pill_span = detect_spectator_lock_pill(rgb, opt_a_y1=opt_a_y1, cal=cal, is_spectator_hint=is_spectator_hint)
    min_pill_opt_gap = max(2, int(round(h * 0.004)))
    if pill_span is not None:
        spec_top, spec_bot = pill_span
        if spec_bot > spec_top + 3 and (spec_bot + min_pill_opt_gap) <= opt_a_y1:
            excluded.append((int(w * 0.05), spec_top, int(w * 0.95), spec_bot))
            has_lock_banner = True
            # spectatorBox.top == spec_top; QUESTION BLOCK stops 2px above it.
            q_y2 = max(12, spec_top - 2)

    # Top boundary q_y1: chrome bottom vs first dark bold Question Line 1 ink
    start_y = max(3, int(h * 0.025))
    top_scan_limit = min(int(h * 0.25), q_y2 - 8)
    q_y1 = start_y
    r_c = arr[:, :, 0].astype(np.int16)
    b_c = arr[:, :, 2].astype(np.int16)
    is_blue_bar_px = (b_c > (r_c + 35)) & (b_c > 115)
    blue_scan_y1 = max(start_y + 1, top_scan_limit)
    blue_bar_ratio = is_blue_bar_px[start_y:blue_scan_y1, int(w * 0.18) : int(w * 0.92)].mean(axis=1)
    blue_ring_ratio = is_blue_bar_px[start_y:blue_scan_y1, int(w * 0.04) : int(w * 0.20)].mean(axis=1)
    blue_rows = np.where((blue_bar_ratio >= 0.12) | (blue_ring_ratio >= 0.14))[0] + start_y
    spec_mode = bool(is_spectator_hint) if is_spectator_hint is not None else has_lock_banner

    # Scan bold monochrome Question Line 1 ink (luma < question_ink_luma_max, chroma <= 48, excluding ring x<22% & y<17%)
    ink_y_min = int(round(h * (0.155 if blue_rows.size > 0 else (0.045 if is_practice_hint else 0.080))))
    ink_y_max = min(q_y2 - 2, int(round(h * 0.36)))
    question_first_ink_y: int | None = None
    if ink_y_max > ink_y_min + 4:
        sub_q_rgb = arr[ink_y_min:ink_y_max, int(w * 0.05) : int(w * 0.92)].astype(np.int16)
        sub_q_chroma = sub_q_rgb.max(axis=2) - sub_q_rgb.min(axis=2)
        q_ink_band = (gray[ink_y_min:ink_y_max, int(w * 0.05) : int(w * 0.92)] < cal.question_ink_luma_max) & (sub_q_chroma <= 48)
        excl_cut = 0 if (is_practice_hint and blue_rows.size == 0) else max(0, min(q_ink_band.shape[0], int(round(h * 0.165)) - ink_y_min))
        excl_cols = max(0, int(round(w * 0.22)) - int(w * 0.05))
        if excl_cut > 0 and excl_cols > 0:
            q_ink_band[:excl_cut, :excl_cols] = False
        row_has_q_ink = q_ink_band.sum(axis=1) >= max(4, int(round(w * 0.015)))
        min_band_h = max(3, int(round(h * 0.020)))
        q_cur: int | None = None
        for idx, flg in enumerate(row_has_q_ink):
            if flg and q_cur is None:
                q_cur = idx
            elif (not flg) and q_cur is not None:
                if (idx - q_cur) >= min_band_h:
                    cand_y = ink_y_min + q_cur
                    if (not is_practice_hint) and cand_y < int(round(h * 0.135)) and (gray[cand_y + (idx - q_cur) + 2 : ink_y_max, int(w * 0.05) : int(w * 0.92)] < cal.question_ink_luma_max).any():
                        q_cur = None
                        continue
                    question_first_ink_y = cand_y
                    break
                q_cur = None
        if question_first_ink_y is None and q_cur is not None and (len(row_has_q_ink) - q_cur) >= min_band_h:
            question_first_ink_y = ink_y_min + q_cur

    chrome_bottom_y: int | None = None
    if blue_rows.size > 0:
        chrome_bottom_y = int(blue_rows[-1])
    elif not is_practice_hint:
        pill_limit = min(int(h * 0.18), q_y2 - 10)
        found_gutter = False
        chrome_end = start_y
        if pill_limit > start_y + 4:
            row_has_ink = (gray[:pill_limit, int(w * 0.04) : int(w * 0.96)] < min(240.0, bg_luma - 5.0)).mean(axis=1) > 0.010
            in_chrome = False
            blank_run = 0
            min_gutter = max(4, int(h * 0.012))
            for r_i in range(start_y, pill_limit):
                if row_has_ink[r_i]:
                    in_chrome = True
                    blank_run = 0
                    chrome_end = r_i
                elif in_chrome:
                    blank_run += 1
                    if blank_run >= min_gutter:
                        found_gutter = True
                        break
        if found_gutter and chrome_end + 2 < q_y2 - 6:
            has_q_below = bool((gray[chrome_end + 2 : q_y2, int(w * 0.04) : int(w * 0.96)] < 230.0).any())
            if has_q_below:
                chrome_bottom_y = chrome_end + 1

    # Fixed-height MASK TIMER/INFO anchored to timer-circle bottom so Question Line 1 never clips across Timer -> Reveal
    fixed_timer_bot = int(round(h * (cal.spectator_timer_bottom_ratio if spec_mode else cal.active_timer_bottom_ratio)))
    if chrome_bottom_y is not None:
        raw_mask = max(fixed_timer_bot, chrome_bottom_y + max(2, int(round(h * cal.mask_timer_chrome_pad))))
        if question_first_ink_y is not None:
            raw_mask = min(raw_mask, question_first_ink_y - max(2, int(round(h * cal.mask_timer_ink_margin))))
        mask_bot = min(q_y2 - 8, int(round(h * cal.mask_timer_max)), max(int(round(h * cal.mask_timer_min)), raw_mask))
        if mask_bot > start_y + 3:
            excluded.append((int(w * 0.04), start_y, int(w * 0.96), mask_bot))
            q_y1 = max(start_y, mask_bot + 1)
    elif is_practice_hint:
        # Practice Key Reveal without top timer: collapse MASK TIMER/INFO cleanly above question text
        q_y1 = max(start_y, (question_first_ink_y - 4) if question_first_ink_y is not None else start_y)
    elif spec_mode:
        if question_first_ink_y is not None and question_first_ink_y < int(round(h * 0.155)):
            q_y1 = max(start_y, min(q_y2 - 8, int(h * 0.05)))
        else:
            mask_bot = min(q_y2 - 8, fixed_timer_bot)
            if question_first_ink_y is not None:
                mask_bot = min(mask_bot, question_first_ink_y - max(2, int(round(h * cal.mask_timer_ink_margin))))
            if mask_bot > start_y + 3:
                excluded.append((int(w * 0.04), start_y, int(w * 0.96), mask_bot))
                q_y1 = max(start_y, mask_bot + 1)

    qx1, qx2 = int(w * 0.04), int(w * 0.96)
    q_sub = gray[q_y1:q_y2, qx1:qx2]
    if q_sub.size > 0:
        ink_mask = q_sub < 225.0
        ry = np.where(ink_mask.any(axis=1))[0]
        rx = np.where(ink_mask.any(axis=0))[0]
        if ry.size and rx.size:
            pad = 4
            ny1 = max(q_y1, q_y1 + int(ry[0]) - pad)
            ny2 = min(q_y2, q_y1 + int(ry[-1]) + pad + 1)
            nx1 = max(qx1, qx1 + int(rx[0]) - pad)
            nx2 = min(qx2, qx1 + int(rx[-1]) + pad + 1)
            if ny2 > ny1 + 4 and nx2 > nx1 + 8:
                q_y1, q_y2, qx1, qx2 = ny1, ny2, nx1, nx2

    return (qx1, q_y1, qx2, q_y2), excluded, has_lock_banner


def count_visual_option_rows(
    block2_or_card: Image.Image,
    options_top_frac: float | None = None,
) -> tuple[int, int]:
    """Count populated A-D option rows color-agnostically across 4 vertical bands."""
    try:
        rgb = block2_or_card if block2_or_card.mode == "RGB" else block2_or_card.convert("RGB")
        w, h = rgb.size
        if w < 60 or h < 40:
            return 0, 0
        arr = np.asarray(rgb, dtype=np.int16)
        top_rel = float(options_top_frac) if options_top_frac is not None else 0.35
        if h >= int(w * 0.72):
            y0, y1 = int(h * max(0.16, top_rel)), int(h * 0.965)
            sub = arr[y0:y1, :, :]
        else:
            sub = arr
        sh, sw = sub.shape[:2]
        if sh < 24 or sw < 40:
            return 0, 0
        r, g, b = sub[:, :, 0], sub[:, :, 1], sub[:, :, 2]
        mx = np.maximum(np.maximum(r, g), b)
        mn = np.minimum(np.minimum(r, g), b)
        chroma = mx - mn
        luma = 0.299 * r + 0.587 * g + 0.114 * b
        diff_w = np.maximum(np.maximum(255 - r, 255 - g), 255 - b)

        is_orange_dot = (r > 180) & (g > 75) & ((r - b) > 55)
        is_badge = (
            (((b - r) >= 6) & (luma < 248))
            | ((chroma < 26) & (luma >= 180) & (luma <= 246))
            | ((g > r + 20) & (g > 85))
            | ((r > g + 35) & (r > 165))
        )
        is_dark_ink = (luma < 205.0) & (chroma < 56) & (~is_orange_dot)
        has_container_px = ((diff_w >= 5) | (luma < 244.0)) & (~is_orange_dot)

        bx0, bx1 = max(0, int(sw * 0.03)), min(sw, int(sw * 0.15))
        tx0, tx1 = max(bx1, int(sw * 0.14)), min(sw, int(sw * 0.88))
        cx0, cx1 = max(0, int(sw * 0.06)), min(sw, int(sw * 0.94))
        ink_x0, ink_x1 = max(0, int(sw * 0.04)), min(sw, int(sw * 0.55))

        badge_slots = 0
        text_quartiles = 0
        for qi in range(4):
            qy0 = int(sh * (qi / 4.0))
            qy1 = max(qy0 + 1, int(sh * ((qi + 1) / 4.0)))
            if float(is_badge[qy0:qy1, bx0:bx1].mean()) >= 0.08:
                badge_slots += 1
            row_cont = float(has_container_px[qy0:qy1, cx0:cx1].mean(axis=1).max()) >= 0.40
            left_ink_cnt = int(is_dark_ink[qy0:qy1, ink_x0:ink_x1].sum())
            ink_q = is_dark_ink[qy0:qy1, tx0:tx1]
            pill_q = (luma[qy0:qy1, tx0:tx1] < 236) & (chroma[qy0:qy1, tx0:tx1] < 48) & (~is_orange_dot[qy0:qy1, tx0:tx1])
            has_wide_pill = int(pill_q.any(axis=0).sum()) >= max(12, int((tx1 - tx0) * 0.25))
            if (row_cont and left_ink_cnt >= 4) or has_wide_pill or (float(ink_q.mean()) >= 0.006 and int(ink_q.any(axis=0).sum()) >= 6):
                text_quartiles += 1
        return badge_slots, text_quartiles
    except Exception:
        return 0, 0


def is_answer_reveal_visual(
    img_or_bytes: Image.Image | bytes,
    is_practice_hint: bool | None = None,
) -> bool:
    """Detect green/red answer-key reveal purely inside Block-2 A-D region."""
    try:
        rgb = _to_rgb(img_or_bytes)
        rw, rh = rgb.size
        is_practice = bool(is_practice_hint) if is_practice_hint is not None else False
        if rh > int(rw * 1.45):
            vp_rgb, _, _ = crop_to_active_phone_viewport(rgb)
            det = detect_white_card_bbox(vp_rgb)
            if det.get("is_practice"):
                is_practice = True
            card = vp_rgb.crop(det["bbox"]) if det.get("found") else vp_rgb
        else:
            card = rgb
        w, h = card.size
        if w < 60 or h < 60:
            return False
        arr_i = np.asarray(card, dtype=np.int16)
        ty0 = max(2, int(h * 0.03))
        ty1 = max(ty0 + 1, int(h * 0.18))
        has_blue_timer_top = bool(
            (
                (arr_i[ty0:ty1, int(w * 0.05) : int(w * 0.92), 2] > arr_i[ty0:ty1, int(w * 0.05) : int(w * 0.92), 0] + 35)
                & (arr_i[ty0:ty1, int(w * 0.05) : int(w * 0.92), 2] > 115)
            ).mean(axis=1).max() >= 0.10
        ) if h >= int(w * 0.72) else False
        if is_practice and (not has_blue_timer_top):
            y0, y1 = int(h * 0.18), int(h * 0.87)
        elif is_practice:
            y0, y1 = int(h * 0.30), int(h * 0.96)
        else:
            y0 = int(h * 0.36) if h >= int(w * 0.72) else int(h * 0.15)
            y1 = int(h * 0.97)
        x0, x1 = int(w * 0.04), int(w * 0.96)
        sub = arr_i[y0:y1, x0:x1]
        if sub.size == 0:
            return False
        r = sub[:, :, 0]
        g = sub[:, :, 1]
        b = sub[:, :, 2]
        strong_green = (g > 85) & ((g - r) >= 20) & ((g - b) >= 10)
        strong_red = (r > 165) & ((r - g) >= 35) & ((r - b) >= 30) & (np.abs(g - b) < 35)
        if is_practice:
            soft_green = (g >= 145) & ((g - r) >= 10) & ((g - b) >= 8)
            soft_red = (r >= 185) & ((r - g) >= 16) & ((r - b) >= 14) & (np.abs(g - b) < 40)
            ratio = float((strong_green | strong_red | soft_green | soft_red).mean())
        else:
            ratio = float((strong_green | strong_red).mean())
        return ratio >= 0.032
    except Exception:
        return False


def inspect_screen_layout(
    img_or_bytes: Image.Image | bytes,
    cal: LayoutCalibration = LAYOUT_CALIBRATION,
) -> dict[str, Any]:
    """Run full Stage-0/Stage-1/Stage-2 geometric analysis and return structured calibration metadata."""
    rgb = _to_rgb(img_or_bytes)
    vp_rect, pf_rect, vp_trimmed = detect_active_phone_viewport_with_frame(rgb)
    vp_rgb = rgb.crop((vp_rect[0], vp_rect[1], vp_rect[0] + vp_rect[2], vp_rect[1] + vp_rect[3])) if vp_trimmed else rgb
    screen_state, det = classify_visual_screen_state(vp_rgb, cal=cal)
    is_practice = bool(det.get("is_practice") or det.get("session_mode") == "PRACTICE" or det.get("mode") == "PRACTICE")
    is_spec = (not is_practice) and (det.get("mode") == "SPECTATOR")
    session_mode = "PRACTICE" if is_practice else ("SPECTATOR" if is_spec else "ACTIVE")
    out: dict[str, Any] = {
        "screen_state": screen_state,
        "session_mode": session_mode,
        "is_practice": is_practice,
        "is_spectator": is_spec,
        "viewport": vp_rect,
        "phone_frame": pf_rect,
        "viewport_trimmed": vp_trimmed,
        "card_box": det,
    }
    if screen_state != "QUIZ_ACTIVE" or not det.get("found"):
        return out

    card = vp_rgb.crop(det["bbox"])
    cw, ch = card.size
    opt_boxes, text_boxes = detect_option_boxes(card, is_spectator_hint=is_spec, cal=cal, is_practice_hint=is_practice)
    has_opts_boxes = opt_boxes is not None
    if opt_boxes is None:
        def_top = 0.405 if is_spec else (0.215 if is_practice else 0.355)
        def_pitch = cal.spectator_pitch_default if is_spec else (0.156 if is_practice else cal.active_pitch_default)
        def_row_h = int(round(ch * def_pitch * 0.82))
        opt_boxes = {
            ltr: (
                int(round(cw * 0.05)),
                int(round(ch * (def_top + i * def_pitch))),
                int(round(cw * 0.95)),
                min(ch - 2, int(round(ch * (def_top + i * def_pitch))) + def_row_h),
            )
            for i, ltr in enumerate(("A", "B", "C", "D"))
        }
        text_boxes = dict(opt_boxes)
    q_box, excluded, has_lock = detect_question_box(card, opt_boxes, is_spectator_hint=is_spec, cal=cal, is_practice_hint=is_practice)
    opt_a_top = opt_boxes["A"][1] / float(max(1, ch))
    bottom_d = opt_boxes["D"][3] / float(max(1, ch))
    badge_q, vis_text_q = count_visual_option_rows(card, options_top_frac=opt_a_top)
    is_reveal = is_answer_reveal_visual(card, is_practice_hint=is_practice)

    arr_c = np.asarray(card, dtype=np.int16)
    opt_band = arr_c[opt_boxes["A"][1] : opt_boxes["D"][3], int(cw * 0.05) : int(cw * 0.95)]
    opt_blue_ratio = 0.0
    if opt_band.size > 0:
        opt_blue_ratio = float(((opt_band[:, :, 2] > opt_band[:, :, 0] + 45) & (opt_band[:, :, 2] > 120)).mean())

    has_top_timer_mask = any(ey1 < int(ch * 0.25) for _, ey1, _, _ in excluded)
    if is_practice and (not has_top_timer_mask):
        mask_end_frac = 0.0
    else:
        mask_end_frac = cal.spectator_timer_bottom_ratio if is_spec else cal.active_timer_bottom_ratio
    out["timer_box"] = None
    spec_top_frac = opt_a_top
    spec_bot_frac = opt_a_top
    for ex1, ey1, ex2, ey2 in excluded:
        if ey1 < int(ch * 0.25):
            mask_end_frac = ey2 / float(ch)
            out["timer_box"] = (ex1, ey1, ex2, ey2)
        elif ey1 >= int(ch * 0.22):
            spec_top_frac = ey1 / float(ch)
            spec_bot_frac = ey2 / float(ch)

    spectator_pill_found = bool(has_lock)
    if is_spec:
        # Enforce exact pill scan even on Empty frames and attach OPTIONS BLOCK A-D flush to SPECTATOR MASK bottom.
        # When the pill is absent (delayed slide-in), spectatorBox stays None: no fabricated SPECTATOR MASK.
        pill_direct = detect_spectator_lock_pill(card, opt_a_y1=(opt_boxes["A"][1] if has_opts_boxes else None), cal=cal)
        if pill_direct is not None:
            spectator_pill_found = True
            spec_top_frac = pill_direct[0] / float(ch)
            spec_bot_frac = pill_direct[1] / float(ch)
            question_block_bottom_frac = spec_top_frac
            options_stack_top_frac = spec_bot_frac
        else:
            spectator_pill_found = False
            spec_top_frac = opt_a_top
            spec_bot_frac = opt_a_top
            question_block_bottom_frac = opt_a_top
            options_stack_top_frac = opt_a_top
    else:
        # Active Mode & Practice Mode: anchor OPTIONS BLOCK A-D cleanly via 4-row pitch (yA - 0.50*pitch)
        if has_opts_boxes:
            y_a_ctr = 0.5 * (opt_boxes["A"][1] + opt_boxes["A"][3])
            y_d_ctr = 0.5 * (opt_boxes["D"][1] + opt_boxes["D"][3])
            pitch_4 = max(12.0, (y_d_ctr - y_a_ctr) / 3.0)
            opt_top_anchor = int(round(y_a_ctr - 0.50 * pitch_4))
            opt_top_anchor = min(opt_top_anchor, opt_boxes["A"][1] - 2)
            options_stack_top_px = max(int(round(mask_end_frac * ch)) + 4, q_box[3] + 2, opt_top_anchor)
        else:
            opt_gap_px = int(round(ch * cal.active_opt_gap_default))
            options_stack_top_px = max(int(round(mask_end_frac * ch)) + 8, opt_boxes["A"][1] - opt_gap_px)
        options_stack_top_frac = options_stack_top_px / float(ch)
        question_block_bottom_frac = options_stack_top_frac

    question_block_top_frac = mask_end_frac
    out["sub_blocks"] = SubBlockBounds(
        mask_timer_bottom_frac=round(mask_end_frac, 4),
        question_first_ink_frac=round(q_box[1] / float(max(1, ch)), 4),
        spectator_mask_top_frac=round(spec_top_frac, 4),
        spectator_mask_bot_frac=round(spec_bot_frac, 4),
        options_top_frac=round(options_stack_top_frac, 4),
        bottom_d_frac=round(bottom_d, 4),
        has_spectator_pill=bool((not is_practice) and is_spec and spectator_pill_found),
        has_blue_timer_bar=bool((not is_spec) and (has_top_timer_mask or not is_reveal)),
        has_visible_options=bool(has_opts_boxes and max(badge_q, vis_text_q) >= 3),
        is_answer_reveal=is_reveal,
        opt_blue_ratio=round(opt_blue_ratio, 4),
        question_block_top_frac=round(question_block_top_frac, 4),
        question_block_bottom_frac=round(question_block_bottom_frac, 4),
        option_a_top_frac=round(opt_a_top, 4),
        session_mode=session_mode,
        is_practice=is_practice,
        is_spectator=is_spec,
    )
    out["option_boxes"] = opt_boxes
    out["text_boxes"] = text_boxes
    out["question_box"] = q_box
    out["excluded"] = excluded
    return out


__all__ = [
    "CardMode",
    "ScreenState",
    "SubBlockBounds",
    "classify_visual_screen_state",
    "count_visual_option_rows",
    "crop_to_active_phone_viewport",
    "detect_active_phone_viewport",
    "detect_option_boxes",
    "detect_post_quiz_summary_visual",
    "detect_practice_background",
    "detect_question_box",
    "detect_spectator_lock_pill",
    "detect_spectator_pill_in_band",
    "detect_white_card_bbox",
    "inspect_screen_layout",
    "is_answer_reveal_visual",
]
