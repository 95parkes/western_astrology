"""Runnable example for building a natal chart reading table (human-readable + JSON)."""

from __future__ import annotations

import json
from datetime import datetime

from ecliptic_calculator import (
    build_natal_reading_table,
    calculate_natal_chart,
)

SEOUL_LATITUDE_DEG = 37.5665
SEOUL_LONGITUDE_DEG = 126.9780

ASPECT_LABELS = {
    "conjunction": "합 (0°)",
    "sextile": "육각 (60°)",
    "square": "사각 (90°)",
    "trine": "삼각 (120°)",
    "opposition": "충 (180°)",
}


def format_dms(degrees: float) -> str:
    total_seconds = degrees * 3600.0
    d = int(total_seconds // 3600)
    rem = total_seconds - d * 3600
    m = int(rem // 60)
    s = rem - m * 60
    return f"{d:2d}° {m:02d}' {s:05.2f}\""


def main() -> None:
    natal = calculate_natal_chart(
        local_dt=datetime(2000, 1, 1, 12, 0, 0),
        latitude_deg=SEOUL_LATITUDE_DEG,
        longitude_deg=SEOUL_LONGITUDE_DEG,
        tz_name="Asia/Seoul",
    )
    table = build_natal_reading_table(natal_chart=natal, max_orb_deg=3.0)

    print("=== Natal Chart Reading Table (Seoul Example, orb <= 3.0°) ===")
    print(f"Local (Asia/Seoul) : {table.local_datetime.isoformat()}")
    print(f"UTC                : {table.utc_datetime.isoformat()}")
    print(f"Location           : {table.latitude_deg:.4f}°N, {table.longitude_deg:.4f}°E")
    print(f"Ephemeris          : {table.ephemeris_file}")
    print()

    print("=== 1. Planetary Placements (Tropical + Placidus House) ===")
    print(f"{'Body':8s} | {'Longitude':>11s} | {'Sign':18s} | {'In Sign':>12s} | {'House':>5s}")
    print("-" * 66)
    for p in table.placements:
        sign_label = f"{p.sign} ({p.sign_ko})"
        print(
            f"{p.name:8s} | {p.longitude_deg:10.6f}° | {sign_label:18s} | "
            f"{p.degree_in_sign:10.6f}° | {p.house:5d}"
        )

    print()
    print("=== 2. Angles (ASC / MC) ===")
    for a in table.angles:
        print(
            f"{a.name.upper():8s} | {a.longitude_deg:10.6f}° | "
            f"{a.sign} ({a.sign_ko}) {format_dms(a.degree_in_sign)}"
        )

    print()
    print(f"=== 3. Natal Major Aspects (count={len(table.aspects)}, orb <= {table.max_orb_deg}°) ===")
    print(
        f"{'Body A':8s} | {'Body B':8s} | {'Aspect':11s} | "
        f"{'Exact°':>6s} | {'Distance':>11s} | {'Orb Dev':>10s}"
    )
    print("-" * 68)
    for asp in table.aspects:
        print(
            f"{asp.body_a:8s} | {asp.body_b:8s} | {ASPECT_LABELS[asp.aspect_name]:11s} | "
            f"{asp.aspect_angle_deg:5.0f}° | {asp.angular_distance_deg:10.6f}° | "
            f"{asp.orb_deg:9.6f}°"
        )

    print()
    print("=== 4. JSON Output ===")
    print(json.dumps(table.to_dict(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
