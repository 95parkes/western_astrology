"""A5 Circular Natal Chart (SVG) renderer built on top of NatalReadingTable.

Consumes the existing ``NatalReadingTable`` (10 planetary tropical longitudes,
12 Placidus house cusps, ASC, MC, and major aspects) and renders a standard
Western astrology circular chart wheel in pure SVG (zero external packages):

- ASC fixed on the left (9 o'clock, wheel angle 0°); signs and houses proceed
  counter-clockwise around the wheel.
- 12 zodiac sign sectors (30° each) with glyphs, labels, and degree ticks.
- 12 Placidus house cusp radial lines, angular axes (ASC/DSC, MC/IC), and
  modularly centered house numbers (1..12) across 0°/360° boundaries.
- 10 planets with exact true-longitude ticks connected via leader lines to
  collision-free labels resolved by circular largest-gap PAVA projection.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import html
import math
from pathlib import Path

from ecliptic_calculator import (
    NatalReadingTable,
    ZODIAC_SIGNS,
    _normalize_degrees,
)

ZODIAC_GLYPHS: tuple[str, ...] = (
    "♈", "♉", "♊", "♋", "♌", "♍", "♎", "♏", "♐", "♑", "♒", "♓",
)

ZODIAC_ABBR: tuple[str, ...] = (
    "Ari", "Tau", "Gem", "Can", "Leo", "Vir", "Lib", "Sco", "Sag", "Cap", "Aqu", "Pis",
)

# Subtle element background colors (Fire, Earth, Air, Water)
ELEMENT_FILLS: tuple[str, ...] = (
    "#fff1ec",  # Aries (Fire)
    "#f2f7ed",  # Taurus (Earth)
    "#eef6fb",  # Gemini (Air)
    "#eef2fb",  # Cancer (Water)
    "#fff1ec",  # Leo (Fire)
    "#f2f7ed",  # Virgo (Earth)
    "#eef6fb",  # Libra (Air)
    "#eef2fb",  # Scorpio (Water)
    "#fff1ec",  # Sagittarius (Fire)
    "#f2f7ed",  # Capricorn (Earth)
    "#eef6fb",  # Aquarius (Air)
    "#eef2fb",  # Pisces (Water)
)

ELEMENT_STROKES: tuple[str, ...] = (
    "#c94a38",  # Fire
    "#4a7c44",  # Earth
    "#2f6fa3",  # Air
    "#3d52a0",  # Water
)

PLANET_GLYPHS: dict[str, str] = {
    "sun": "☉",
    "moon": "☽",
    "mercury": "☿",
    "venus": "♀",
    "mars": "♂",
    "jupiter": "♃",
    "saturn": "♄",
    "uranus": "♅",
    "neptune": "♆",
    "pluto": "♇",
}

PLANET_KO: dict[str, str] = {
    "sun": "태양",
    "moon": "달",
    "mercury": "수성",
    "venus": "금성",
    "mars": "화성",
    "jupiter": "목성",
    "saturn": "토성",
    "uranus": "천왕성",
    "neptune": "해왕성",
    "pluto": "명왕성",
}

ASPECT_STYLES: dict[str, tuple[str, str, str]] = {
    # aspect_name: (stroke_color, stroke_dasharray, ko_label)
    "conjunction": ("#2b6cb0", "", "합"),
    "sextile": ("#2f855a", "5,3", "육각"),
    "square": ("#c53030", "", "사각"),
    "trine": ("#2b6cb0", "", "삼각"),
    "opposition": ("#c53030", "6,3", "충"),
}


def longitude_to_wheel_angle_deg(longitude_deg: float, asc_longitude_deg: float) -> float:
    """Convert tropical ecliptic longitude to counter-clockwise wheel angle [0, 360) from ASC."""
    return _normalize_degrees(float(longitude_deg) - float(asc_longitude_deg))


def wheel_angle_to_svg_xy(
    cx: float,
    cy: float,
    radius: float,
    wheel_angle_deg: float,
) -> tuple[float, float]:
    """Map counter-clockwise wheel angle (0°=Left/ASC, 90°=Bottom, 180°=Right, 270°=Top) to SVG (x, y)."""
    theta_rad = math.radians(180.0 - wheel_angle_deg)
    return (
        cx + radius * math.cos(theta_rad),
        cy + radius * math.sin(theta_rad),
    )


def circular_angular_distance_deg(angle_a: float, angle_b: float) -> float:
    """Return shortest angular distance in [0, 180] between two angles in degrees."""
    diff = abs(_normalize_degrees(angle_a) - _normalize_degrees(angle_b))
    return 360.0 - diff if diff > 180.0 else diff


def circular_arc_midpoint_deg(start_deg: float, end_deg: float) -> float:
    """Return the counter-clockwise midpoint angle between start_deg and end_deg in [0, 360)."""
    s = _normalize_degrees(start_deg)
    e = _normalize_degrees(end_deg)
    span = (e - s) % 360.0
    if span == 0.0:
        span = 360.0
    return _normalize_degrees(s + 0.5 * span)


def resolve_circular_label_angles(
    true_angles_deg: Sequence[float],
    min_separation_deg: float = 13.0,
) -> tuple[float, ...]:
    """Resolve circular label collisions via largest-gap cut + exact PAVA isotonic projection.

    Guarantees:
    - Pairwise circular angular separation >= ``min_separation_deg`` (whenever
      ``len(true_angles_deg) * min_separation_deg < 360``).
    - Preserves circular ordering (leader lines never cross).
    - Handles clusters straddling the 359° -> 0° wrap seam seamlessly.
    """
    n = len(true_angles_deg)
    if n == 0:
        return ()
    norm_angles = [_normalize_degrees(a) for a in true_angles_deg]
    if n == 1:
        return (norm_angles[0],)

    effective_sep = min(float(min_separation_deg), (360.0 / n) - 1e-6)
    if effective_sep <= 0.0:
        return tuple(norm_angles)

    # Sort indices by normalized angle (stable tie-breaking preserves input order)
    order = sorted(range(n), key=lambda idx: (norm_angles[idx], idx))
    sorted_vals = [norm_angles[i] for i in order]

    # Find largest circular gap so the circle cut never splits a dense cluster
    gaps = [
        (sorted_vals[(k + 1) % n] - sorted_vals[k]) % 360.0
        for k in range(n)
    ]
    # All-equal edge case: all gaps are 0.0 -> treat wrap gap as 360.0
    if all(g == 0.0 for g in gaps):
        cut_after = n - 1
    else:
        cut_after = max(range(n), key=lambda k: gaps[k])

    start_pos = (cut_after + 1) % n
    rot_order = order[start_pos:] + order[:start_pos]

    # Unwrap monotonically starting from rot_order[0]
    unwrapped: list[float] = []
    base = norm_angles[rot_order[0]]
    prev = base
    for idx in rot_order:
        val = norm_angles[idx]
        while val < prev - 1e-12:
            val += 360.0
        unwrapped.append(val)
        prev = val

    # Exact L2 projection onto {v_i : v_{i+1} - v_i >= effective_sep} via PAVA
    y = [unwrapped[i] - i * effective_sep for i in range(n)]
    # Blocks stored as [weighted_sum, count]
    blocks: list[list[float]] = []
    for val in y:
        blocks.append([val, 1.0])
        while len(blocks) >= 2 and (blocks[-2][0] / blocks[-2][1]) > (blocks[-1][0] / blocks[-1][1]):
            b_last = blocks.pop()
            blocks[-1][0] += b_last[0]
            blocks[-1][1] += b_last[1]

    z: list[float] = []
    for b_sum, b_cnt in blocks:
        mean_val = b_sum / b_cnt
        z.extend([mean_val] * int(b_cnt))

    placed = [z[i] + i * effective_sep for i in range(n)]

    # Guard against extreme wrap-around collision between placed[-1] and placed[0] + 360
    max_span = 360.0 - effective_sep
    span = placed[-1] - placed[0]
    if span > max_span:
        center = 0.5 * (placed[0] + placed[-1])
        half_max = 0.5 * max_span
        scale = max_span / span
        placed = [center + (v - center) * scale for v in placed]
        # Re-enforce minimum gap cleanly if tiny float drift occurred
        start_v = center - half_max
        placed = [
            max(start_v + i * effective_sep, min(center + half_max - (n - 1 - i) * effective_sep, v))
            for i, v in enumerate(placed)
        ]

    resolved = [0.0] * n
    for pos, orig_idx in enumerate(rot_order):
        resolved[orig_idx] = _normalize_degrees(placed[pos])
    return tuple(resolved)


@dataclass(frozen=True)
class WheelSignSector:
    sign_index: int
    sign: str
    sign_ko: str
    glyph: str
    start_longitude_deg: float
    end_longitude_deg: float
    start_wheel_angle_deg: float
    end_wheel_angle_deg: float
    mid_wheel_angle_deg: float


@dataclass(frozen=True)
class WheelHouseCusp:
    house: int
    longitude_deg: float
    wheel_angle_deg: float
    mid_wheel_angle_deg: float
    outer_x: float
    outer_y: float
    inner_x: float
    inner_y: float
    label_x: float
    label_y: float


@dataclass(frozen=True)
class WheelAngleMarker:
    name: str
    longitude_deg: float
    sign: str
    sign_ko: str
    degree_in_sign: float
    wheel_angle_deg: float
    rim_x: float
    rim_y: float
    badge_x: float
    badge_y: float


@dataclass(frozen=True)
class WheelPlanetMarker:
    name: str
    glyph: str
    name_ko: str
    longitude_deg: float
    sign: str
    sign_ko: str
    degree_in_sign: float
    house: int
    true_wheel_angle_deg: float
    label_wheel_angle_deg: float
    angular_shift_deg: float
    tick_outer_x: float
    tick_outer_y: float
    tick_inner_x: float
    tick_inner_y: float
    label_x: float
    label_y: float


@dataclass(frozen=True)
class NatalWheelLayout:
    """Complete computed geometry of the circular natal chart wheel."""

    width: int
    height: int
    cx: float
    cy: float
    r_outer: float
    r_zodiac_inner: float
    r_planet_label: float
    r_house_num: float
    r_aspect: float
    asc_longitude_deg: float
    mc_longitude_deg: float
    min_label_separation_target_deg: float
    min_pairwise_label_separation_deg: float
    min_pairwise_label_distance_px: float
    max_label_shift_deg: float
    signs: tuple[WheelSignSector, ...]
    cusps: tuple[WheelHouseCusp, ...]
    asc: WheelAngleMarker
    mc: WheelAngleMarker
    planets: tuple[WheelPlanetMarker, ...]


def build_natal_wheel_layout(
    reading_table: NatalReadingTable,
    *,
    width: int = 1180,
    height: int = 880,
    min_label_separation_deg: float = 13.0,
    include_sidebar: bool = True,
) -> NatalWheelLayout:
    """Compute exact geometric positions for signs, Placidus cusps, ASC/MC, and planets."""
    angle_map = {a.name.lower(): a for a in reading_table.angles}
    if "asc" not in angle_map or "mc" not in angle_map:
        raise ValueError("NatalReadingTable must contain both 'asc' and 'mc' angles.")

    asc_angle = angle_map["asc"]
    mc_angle = angle_map["mc"]
    asc_lon = _normalize_degrees(asc_angle.longitude_deg)
    mc_lon = _normalize_degrees(mc_angle.longitude_deg)

    if include_sidebar:
        cx = 430.0
        cy = 468.0
    else:
        cx = width / 2.0
        cy = 468.0

    r_outer = 330.0
    r_zodiac_inner = 278.0
    r_tick_inner = 268.0
    r_planet_label = 224.0
    r_house_num = 160.0
    r_aspect = 142.0
    r_angle_badge = 362.0

    # 12 zodiac sectors
    signs: list[WheelSignSector] = []
    for idx, (sign_en, sign_ko) in enumerate(ZODIAC_SIGNS):
        s_lon = idx * 30.0
        e_lon = ((idx + 1) * 30.0) % 360.0
        s_wa = longitude_to_wheel_angle_deg(s_lon, asc_lon)
        e_wa = longitude_to_wheel_angle_deg(e_lon, asc_lon)
        m_wa = _normalize_degrees(s_wa + 15.0)
        signs.append(
            WheelSignSector(
                sign_index=idx,
                sign=sign_en,
                sign_ko=sign_ko,
                glyph=ZODIAC_GLYPHS[idx],
                start_longitude_deg=s_lon,
                end_longitude_deg=e_lon,
                start_wheel_angle_deg=s_wa,
                end_wheel_angle_deg=e_wa,
                mid_wheel_angle_deg=m_wa,
            )
        )

    # 12 Placidus cusps
    if len(reading_table.cusps) != 12:
        raise ValueError("NatalReadingTable must contain exactly 12 house cusps.")
    cusp_lons = [_normalize_degrees(c) for c in reading_table.cusps]
    cusp_was = [longitude_to_wheel_angle_deg(c, asc_lon) for c in cusp_lons]

    cusps: list[WheelHouseCusp] = []
    for i in range(12):
        wa = cusp_was[i]
        next_wa = cusp_was[(i + 1) % 12]
        mid_wa = circular_arc_midpoint_deg(wa, next_wa)
        ox, oy = wheel_angle_to_svg_xy(cx, cy, r_zodiac_inner, wa)
        ix, iy = wheel_angle_to_svg_xy(cx, cy, r_aspect, wa)
        lx, ly = wheel_angle_to_svg_xy(cx, cy, r_house_num, mid_wa)
        cusps.append(
            WheelHouseCusp(
                house=i + 1,
                longitude_deg=cusp_lons[i],
                wheel_angle_deg=wa,
                mid_wheel_angle_deg=mid_wa,
                outer_x=ox,
                outer_y=oy,
                inner_x=ix,
                inner_y=iy,
                label_x=lx,
                label_y=ly,
            )
        )

    # ASC & MC markers
    asc_wa = longitude_to_wheel_angle_deg(asc_lon, asc_lon)
    asc_rx, asc_ry = wheel_angle_to_svg_xy(cx, cy, r_outer, asc_wa)
    asc_bx, asc_by = wheel_angle_to_svg_xy(cx, cy, r_angle_badge, asc_wa)
    asc_marker = WheelAngleMarker(
        name="asc",
        longitude_deg=asc_lon,
        sign=asc_angle.sign,
        sign_ko=asc_angle.sign_ko,
        degree_in_sign=asc_angle.degree_in_sign,
        wheel_angle_deg=asc_wa,
        rim_x=asc_rx,
        rim_y=asc_ry,
        badge_x=asc_bx,
        badge_y=asc_by,
    )

    mc_wa = longitude_to_wheel_angle_deg(mc_lon, asc_lon)
    mc_rx, mc_ry = wheel_angle_to_svg_xy(cx, cy, r_outer, mc_wa)
    mc_bx, mc_by = wheel_angle_to_svg_xy(cx, cy, r_angle_badge, mc_wa)
    mc_marker = WheelAngleMarker(
        name="mc",
        longitude_deg=mc_lon,
        sign=mc_angle.sign,
        sign_ko=mc_angle.sign_ko,
        degree_in_sign=mc_angle.degree_in_sign,
        wheel_angle_deg=mc_wa,
        rim_x=mc_rx,
        rim_y=mc_ry,
        badge_x=mc_bx,
        badge_y=mc_by,
    )

    # Planets with collision-free circular label angles
    true_was = [
        longitude_to_wheel_angle_deg(p.longitude_deg, asc_lon)
        for p in reading_table.placements
    ]
    label_was = resolve_circular_label_angles(
        true_angles_deg=true_was,
        min_separation_deg=min_label_separation_deg,
    )

    planets: list[WheelPlanetMarker] = []
    for p, t_wa, l_wa in zip(reading_table.placements, true_was, label_was):
        tox, toy = wheel_angle_to_svg_xy(cx, cy, r_zodiac_inner, t_wa)
        tix, tiy = wheel_angle_to_svg_xy(cx, cy, r_tick_inner, t_wa)
        lx, ly = wheel_angle_to_svg_xy(cx, cy, r_planet_label, l_wa)
        shift = circular_angular_distance_deg(t_wa, l_wa)
        key = p.name.strip().lower()
        planets.append(
            WheelPlanetMarker(
                name=key,
                glyph=PLANET_GLYPHS.get(key, key[:2].upper()),
                name_ko=PLANET_KO.get(key, key),
                longitude_deg=_normalize_degrees(p.longitude_deg),
                sign=p.sign,
                sign_ko=p.sign_ko,
                degree_in_sign=p.degree_in_sign,
                house=p.house,
                true_wheel_angle_deg=t_wa,
                label_wheel_angle_deg=l_wa,
                angular_shift_deg=shift,
                tick_outer_x=tox,
                tick_outer_y=toy,
                tick_inner_x=tix,
                tick_inner_y=tiy,
                label_x=lx,
                label_y=ly,
            )
        )

    # Pairwise separation diagnostics
    min_sep_deg = 180.0
    min_dist_px = float("inf")
    if len(planets) >= 2:
        for i in range(len(planets)):
            for j in range(i + 1, len(planets)):
                sep = circular_angular_distance_deg(
                    planets[i].label_wheel_angle_deg,
                    planets[j].label_wheel_angle_deg,
                )
                if sep < min_sep_deg:
                    min_sep_deg = sep
                dist = math.hypot(
                    planets[i].label_x - planets[j].label_x,
                    planets[i].label_y - planets[j].label_y,
                )
                if dist < min_dist_px:
                    min_dist_px = dist
    else:
        min_dist_px = 0.0

    max_shift = max((pm.angular_shift_deg for pm in planets), default=0.0)

    return NatalWheelLayout(
        width=width,
        height=height,
        cx=cx,
        cy=cy,
        r_outer=r_outer,
        r_zodiac_inner=r_zodiac_inner,
        r_planet_label=r_planet_label,
        r_house_num=r_house_num,
        r_aspect=r_aspect,
        asc_longitude_deg=asc_lon,
        mc_longitude_deg=mc_lon,
        min_label_separation_target_deg=float(min_label_separation_deg),
        min_pairwise_label_separation_deg=min_sep_deg,
        min_pairwise_label_distance_px=min_dist_px,
        max_label_shift_deg=max_shift,
        signs=tuple(signs),
        cusps=tuple(cusps),
        asc=asc_marker,
        mc=mc_marker,
        planets=tuple(planets),
    )


def _fmt_deg_min(deg_in_sign: float) -> str:
    total_min = int(round(deg_in_sign * 60.0))
    d, m = divmod(total_min, 60)
    if d >= 30:
        d, m = 29, 59
    return f"{d}°{m:02d}'"


def _annular_sector_path(
    cx: float,
    cy: float,
    r_inner: float,
    r_outer: float,
    start_wheel_angle: float,
    end_wheel_angle: float,
) -> str:
    """Build SVG path for a counter-clockwise annular sector (30° zodiac slice)."""
    ox1, oy1 = wheel_angle_to_svg_xy(cx, cy, r_outer, start_wheel_angle)
    ox2, oy2 = wheel_angle_to_svg_xy(cx, cy, r_outer, end_wheel_angle)
    ix2, iy2 = wheel_angle_to_svg_xy(cx, cy, r_inner, end_wheel_angle)
    ix1, iy1 = wheel_angle_to_svg_xy(cx, cy, r_inner, start_wheel_angle)
    span = (end_wheel_angle - start_wheel_angle) % 360.0
    large_arc = 1 if span > 180.0 else 0
    # Outer arc counter-clockwise (sweep=0 in SVG screen coords), inner arc clockwise (sweep=1)
    return (
        f"M {ox1:.2f} {oy1:.2f} "
        f"A {r_outer:.2f} {r_outer:.2f} 0 {large_arc} 0 {ox2:.2f} {oy2:.2f} "
        f"L {ix2:.2f} {iy2:.2f} "
        f"A {r_inner:.2f} {r_inner:.2f} 0 {large_arc} 1 {ix1:.2f} {iy1:.2f} Z"
    )


def render_natal_chart_svg(
    reading_table: NatalReadingTable,
    *,
    title: str | None = None,
    width: int = 1180,
    height: int = 880,
    min_label_separation_deg: float = 13.0,
    show_aspects: bool = True,
    include_sidebar: bool = True,
) -> tuple[str, NatalWheelLayout]:
    """Render ``NatalReadingTable`` to an SVG string and return ``(svg_text, layout)``."""
    layout = build_natal_wheel_layout(
        reading_table=reading_table,
        width=width,
        height=height,
        min_label_separation_deg=min_label_separation_deg,
        include_sidebar=include_sidebar,
    )
    cx, cy = layout.cx, layout.cy
    esc = html.escape

    chart_title = title or (
        f"Natal Chart · {reading_table.local_datetime.strftime('%Y-%m-%d %H:%M %Z')}"
    )

    parts: list[str] = []
    parts.append('<?xml version="1.0" encoding="UTF-8"?>')
    parts.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="Segoe UI, Malgun Gothic, Arial, sans-serif">'
    )
    parts.append(
        f'  <rect x="0" y="0" width="{width}" height="{height}" fill="#fbfbfc"/>'
    )
    parts.append(
        f'  <text x="28" y="34" font-size="18" font-weight="700" fill="#1a202c">'
        f"{esc(chart_title)}</text>"
    )
    parts.append(
        f'  <text x="28" y="54" font-size="11.5" fill="#4a5568">'
        f"Tropical · Placidus · {esc(reading_table.ephemeris_file)} · "
        f"Lat {reading_table.latitude_deg:.4f}°, Lon {reading_table.longitude_deg:.4f}° · "
        f"UTC {esc(reading_table.utc_datetime.strftime('%Y-%m-%d %H:%M:%S'))}</text>"
    )

    # 1. Outer Zodiac Ring (12 signs)
    parts.append('  <g id="zodiac-ring">')
    for sec in layout.signs:
        path_d = _annular_sector_path(
            cx,
            cy,
            layout.r_zodiac_inner,
            layout.r_outer,
            sec.start_wheel_angle_deg,
            sec.end_wheel_angle_deg,
        )
        fill = ELEMENT_FILLS[sec.sign_index]
        accent = ELEMENT_STROKES[sec.sign_index % 4]
        gx, gy = wheel_angle_to_svg_xy(
            cx, cy, 0.5 * (layout.r_zodiac_inner + layout.r_outer) + 4.0, sec.mid_wheel_angle_deg
        )
        tx, ty = wheel_angle_to_svg_xy(
            cx, cy, 0.5 * (layout.r_zodiac_inner + layout.r_outer) - 11.0, sec.mid_wheel_angle_deg
        )
        parts.append(
            f'    <g class="zodiac-sign" data-sign-index="{sec.sign_index}" '
            f'data-sign="{esc(sec.sign)}" data-sign-ko="{esc(sec.sign_ko)}" '
            f'data-start-deg="{sec.start_longitude_deg:.6f}" '
            f'data-end-deg="{sec.end_longitude_deg:.6f}">'
        )
        parts.append(
            f'      <path d="{path_d}" fill="{fill}" stroke="#94a3b8" stroke-width="1"/>'
        )
        parts.append(
            f'      <text x="{gx:.2f}" y="{gy:.2f}" text-anchor="middle" '
            f'dominant-baseline="central" font-size="16" font-weight="600" fill="{accent}">'
            f"{sec.glyph}</text>"
        )
        parts.append(
            f'      <text x="{tx:.2f}" y="{ty:.2f}" text-anchor="middle" '
            f'dominant-baseline="central" font-size="9.5" fill="#334155">'
            f"{esc(sec.sign_ko)}</text>"
        )
        parts.append("    </g>")

    # 5-degree & 10-degree ecliptic ticks on inner zodiac boundary
    for deg in range(0, 360, 5):
        wa = longitude_to_wheel_angle_deg(float(deg), layout.asc_longitude_deg)
        tick_len = 8.0 if deg % 30 == 0 else (6.0 if deg % 10 == 0 else 3.5)
        x1, y1 = wheel_angle_to_svg_xy(cx, cy, layout.r_zodiac_inner, wa)
        x2, y2 = wheel_angle_to_svg_xy(cx, cy, layout.r_zodiac_inner + tick_len, wa)
        sw = "1.2" if deg % 30 == 0 else "0.7"
        parts.append(
            f'    <line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" '
            f'stroke="#64748b" stroke-width="{sw}"/>'
        )
    parts.append("  </g>")

    # Base circles
    parts.append(
        f'  <circle cx="{cx:.2f}" cy="{cy:.2f}" r="{layout.r_outer:.2f}" '
        f'fill="none" stroke="#334155" stroke-width="1.6"/>'
    )
    parts.append(
        f'  <circle cx="{cx:.2f}" cy="{cy:.2f}" r="{layout.r_zodiac_inner:.2f}" '
        f'fill="#ffffff" stroke="#334155" stroke-width="1.4"/>'
    )
    parts.append(
        f'  <circle cx="{cx:.2f}" cy="{cy:.2f}" r="{layout.r_aspect:.2f}" '
        f'fill="#f8fafc" stroke="#94a3b8" stroke-width="1.1"/>'
    )

    # 2. Placidus House Cusps & House Numbers (1..12)
    parts.append('  <g id="placidus-houses">')
    for cusp in layout.cusps:
        is_angle = cusp.house in (1, 4, 7, 10)
        stroke = "#0f172a" if is_angle else "#94a3b8"
        sw = "2.2" if is_angle else "1.0"
        dash = "" if is_angle else ' stroke-dasharray="3,2"'
        parts.append(
            f'    <g class="house-cusp" data-cusp-house="{cusp.house}" '
            f'data-longitude="{cusp.longitude_deg:.6f}" '
            f'data-wheel-angle="{cusp.wheel_angle_deg:.6f}">'
        )
        parts.append(
            f'      <line x1="{cusp.inner_x:.2f}" y1="{cusp.inner_y:.2f}" '
            f'x2="{cusp.outer_x:.2f}" y2="{cusp.outer_y:.2f}" '
            f'stroke="{stroke}" stroke-width="{sw}"{dash}/>'
        )
        parts.append(
            f'      <text x="{cusp.label_x:.2f}" y="{cusp.label_y:.2f}" text-anchor="middle" '
            f'dominant-baseline="central" font-size="11" font-weight="600" fill="#475569">'
            f"{cusp.house}</text>"
        )
        parts.append("    </g>")
    parts.append("  </g>")

    # 3. Inner Major Aspect Chords (optional)
    if show_aspects and reading_table.aspects:
        point_wheel_angles: dict[str, float] = {
            pm.name: pm.true_wheel_angle_deg for pm in layout.planets
        }
        point_wheel_angles["asc"] = layout.asc.wheel_angle_deg
        point_wheel_angles["mc"] = layout.mc.wheel_angle_deg

        parts.append('  <g id="natal-aspects">')
        for asp in reading_table.aspects:
            a_key = asp.body_a.lower()
            b_key = asp.body_b.lower()
            if a_key not in point_wheel_angles or b_key not in point_wheel_angles:
                continue
            x1, y1 = wheel_angle_to_svg_xy(cx, cy, layout.r_aspect, point_wheel_angles[a_key])
            x2, y2 = wheel_angle_to_svg_xy(cx, cy, layout.r_aspect, point_wheel_angles[b_key])
            color, dash_val, _ = ASPECT_STYLES.get(asp.aspect_name, ("#64748b", "", asp.aspect_name))
            dash_attr = f' stroke-dasharray="{dash_val}"' if dash_val else ""
            parts.append(
                f'    <line class="aspect-line" data-body-a="{esc(a_key)}" '
                f'data-body-b="{esc(b_key)}" data-aspect="{esc(asp.aspect_name)}" '
                f'data-orb="{asp.orb_deg:.6f}" '
                f'x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" '
                f'stroke="{color}" stroke-width="1.15" stroke-opacity="0.72"{dash_attr}/>'
            )
        parts.append("  </g>")

    # 4. ASC & MC Axis Callouts (plus subtle DSC/IC markers)
    parts.append('  <g id="chart-angles">')
    for marker, label_text, color in (
        (layout.asc, "ASC", "#b91c1c"),
        (layout.mc, "MC", "#1d4ed8"),
    ):
        ix, iy = wheel_angle_to_svg_xy(cx, cy, layout.r_aspect, marker.wheel_angle_deg)
        ox, oy = wheel_angle_to_svg_xy(cx, cy, layout.r_outer + 10.0, marker.wheel_angle_deg)
        parts.append(
            f'    <g class="chart-angle" data-angle="{marker.name}" '
            f'data-longitude="{marker.longitude_deg:.6f}" '
            f'data-sign="{esc(marker.sign)}" data-sign-ko="{esc(marker.sign_ko)}" '
            f'data-wheel-angle="{marker.wheel_angle_deg:.6f}">'
        )
        parts.append(
            f'      <line x1="{ix:.2f}" y1="{iy:.2f}" x2="{ox:.2f}" y2="{oy:.2f}" '
            f'stroke="{color}" stroke-width="2.4"/>'
        )
        parts.append(
            f'      <circle cx="{marker.rim_x:.2f}" cy="{marker.rim_y:.2f}" r="4.2" fill="{color}"/>'
        )
        parts.append(
            f'      <text x="{marker.badge_x:.2f}" y="{marker.badge_y - 6.0:.2f}" '
            f'text-anchor="middle" dominant-baseline="central" font-size="12" '
            f'font-weight="700" fill="{color}">{label_text}</text>'
        )
        parts.append(
            f'      <text x="{marker.badge_x:.2f}" y="{marker.badge_y + 8.0:.2f}" '
            f'text-anchor="middle" dominant-baseline="central" font-size="9.5" fill="#334155">'
            f"{esc(marker.sign_ko)} {_fmt_deg_min(marker.degree_in_sign)}</text>"
        )
        parts.append("    </g>")

    # Opposite DSC & IC subtle labels
    for opp_wa, opp_lbl in (
        (_normalize_degrees(layout.asc.wheel_angle_deg + 180.0), "DSC"),
        (_normalize_degrees(layout.mc.wheel_angle_deg + 180.0), "IC"),
    ):
        bx, by = wheel_angle_to_svg_xy(cx, cy, layout.r_outer + 18.0, opp_wa)
        parts.append(
            f'    <text x="{bx:.2f}" y="{by:.2f}" text-anchor="middle" '
            f'dominant-baseline="central" font-size="10.5" font-weight="600" fill="#64748b">'
            f"{opp_lbl}</text>"
        )
    parts.append("  </g>")

    # 5. Planets (exact tick + leader line + de-overlapped glyph & degree badge)
    parts.append('  <g id="natal-planets">')
    for pm in layout.planets:
        parts.append(
            f'    <g class="natal-planet" data-body="{esc(pm.name)}" '
            f'data-longitude="{pm.longitude_deg:.6f}" data-sign="{esc(pm.sign)}" '
            f'data-sign-ko="{esc(pm.sign_ko)}" data-house="{pm.house}" '
            f'data-true-angle="{pm.true_wheel_angle_deg:.6f}" '
            f'data-label-angle="{pm.label_wheel_angle_deg:.6f}" '
            f'data-label-x="{pm.label_x:.2f}" data-label-y="{pm.label_y:.2f}">'
        )
        # True ecliptic tick on inner zodiac rim
        parts.append(
            f'      <line x1="{pm.tick_outer_x:.2f}" y1="{pm.tick_outer_y:.2f}" '
            f'x2="{pm.tick_inner_x:.2f}" y2="{pm.tick_inner_y:.2f}" '
            f'stroke="#0f172a" stroke-width="1.8"/>'
        )
        parts.append(
            f'      <circle cx="{pm.tick_outer_x:.2f}" cy="{pm.tick_outer_y:.2f}" '
            f'r="2.6" fill="#0f172a"/>'
        )
        # Leader line from true tick to collision-free label position
        parts.append(
            f'      <line x1="{pm.tick_inner_x:.2f}" y1="{pm.tick_inner_y:.2f}" '
            f'x2="{pm.label_x:.2f}" y2="{pm.label_y:.2f}" '
            f'stroke="#94a3b8" stroke-width="0.9" stroke-dasharray="2,2"/>'
        )
        # Compact circular badge background so text never clashes with house lines
        parts.append(
            f'      <circle cx="{pm.label_x:.2f}" cy="{pm.label_y:.2f}" r="18.5" '
            f'fill="#ffffff" fill-opacity="0.93" stroke="#cbd5e1" stroke-width="1"/>'
        )
        parts.append(
            f'      <text x="{pm.label_x:.2f}" y="{pm.label_y - 4.5:.2f}" '
            f'text-anchor="middle" dominant-baseline="central" font-size="14" '
            f'font-weight="700" fill="#0f172a">{pm.glyph}</text>'
        )
        parts.append(
            f'      <text x="{pm.label_x:.2f}" y="{pm.label_y + 9.0:.2f}" '
            f'text-anchor="middle" dominant-baseline="central" font-size="8.5" fill="#334155">'
            f"{_fmt_deg_min(pm.degree_in_sign)}</text>"
        )
        parts.append("    </g>")
    parts.append("  </g>")

    # 6. Optional Right-Hand Reading Table Panel
    if include_sidebar:
        sx = 842
        parts.append('  <g id="reading-sidebar">')
        parts.append(
            f'    <rect x="{sx}" y="24" width="{width - sx - 20}" height="{height - 48}" '
            f'rx="8" fill="#ffffff" stroke="#cbd5e1" stroke-width="1"/>'
        )
        y = 50
        parts.append(
            f'    <text x="{sx + 16}" y="{y}" font-size="13.5" font-weight="700" fill="#0f172a">'
            "출생차트 판독표 (Placidus)</text>"
        )
        y += 22
        for marker, lbl in ((layout.asc, "ASC"), (layout.mc, "MC")):
            parts.append(
                f'    <text x="{sx + 16}" y="{y}" font-size="11" fill="#1e293b">'
                f"{lbl:4s} {marker.longitude_deg:8.4f}° · {esc(marker.sign_ko)} "
                f"{marker.degree_in_sign:5.2f}°</text>"
            )
            y += 18

        y += 8
        parts.append(
            f'    <text x="{sx + 16}" y="{y}" font-size="12" font-weight="700" fill="#334155">'
            "천체 배치 (10개 천체)</text>"
        )
        y += 18
        for pm in layout.planets:
            parts.append(
                f'    <text x="{sx + 16}" y="{y}" font-size="10.8" fill="#1e293b">'
                f"{pm.glyph} {esc(pm.name_ko):4s} {pm.longitude_deg:7.3f}° · "
                f"{esc(pm.sign_ko)} {pm.degree_in_sign:5.2f}° · {pm.house}H</text>"
            )
            y += 19

        y += 10
        parts.append(
            f'    <text x="{sx + 16}" y="{y}" font-size="12" font-weight="700" fill="#334155">'
            "Placidus 커스프</text>"
        )
        y += 18
        for idx in range(0, 12, 2):
            c1 = layout.cusps[idx]
            c2 = layout.cusps[idx + 1]
            parts.append(
                f'    <text x="{sx + 16}" y="{y}" font-size="10.2" fill="#475569">'
                f"{c1.house:2d}H {c1.longitude_deg:7.3f}°    "
                f"{c2.house:2d}H {c2.longitude_deg:7.3f}°</text>"
            )
            y += 16

        y += 10
        parts.append(
            f'    <text x="{sx + 16}" y="{y}" font-size="12" font-weight="700" fill="#334155">'
            f"출생 애스펙트 (orb ≤ {reading_table.max_orb_deg:g}°, {len(reading_table.aspects)}건)</text>"
        )
        y += 18
        for asp in reading_table.aspects[:15]:
            color, _, ko_lbl = ASPECT_STYLES.get(asp.aspect_name, ("#475569", "", asp.aspect_name))
            parts.append(
                f'    <text x="{sx + 16}" y="{y}" font-size="10.2" fill="{color}">'
                f"{esc(asp.body_a)} - {esc(asp.body_b)} {ko_lbl} (orb {asp.orb_deg:.3f}°)</text>"
            )
            y += 15
        if len(reading_table.aspects) > 15:
            parts.append(
                f'    <text x="{sx + 16}" y="{y}" font-size="9.8" fill="#64748b">'
                f"... 외 {len(reading_table.aspects) - 15}건</text>"
            )
        parts.append("  </g>")

    parts.append("</svg>")
    return "\n".join(parts) + "\n", layout


def write_natal_chart_svg(
    reading_table: NatalReadingTable,
    output_path: Path | str,
    *,
    title: str | None = None,
    width: int = 1180,
    height: int = 880,
    min_label_separation_deg: float = 13.0,
    show_aspects: bool = True,
    include_sidebar: bool = True,
) -> NatalWheelLayout:
    """Render and write a circular natal chart SVG file to ``output_path``."""
    svg_text, layout = render_natal_chart_svg(
        reading_table=reading_table,
        title=title,
        width=width,
        height=height,
        min_label_separation_deg=min_label_separation_deg,
        show_aspects=show_aspects,
        include_sidebar=include_sidebar,
    )
    out = Path(output_path)
    if out.parent and not out.parent.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(svg_text, encoding="utf-8")
    return layout
