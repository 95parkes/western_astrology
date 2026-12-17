"""Runnable example for career/vocation natal chart evidence (human-readable + JSON)."""

from __future__ import annotations

import json
from datetime import datetime

from ecliptic_calculator import (
    build_natal_reading_table,
    calculate_natal_chart,
    extract_career_natal_evidence,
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


def fmt_house(house: int | None) -> str:
    return f"{house}H" if house is not None else "-"


def main() -> None:
    natal = calculate_natal_chart(
        local_dt=datetime(2000, 1, 1, 12, 0, 0),
        latitude_deg=SEOUL_LATITUDE_DEG,
        longitude_deg=SEOUL_LONGITUDE_DEG,
        tz_name="Asia/Seoul",
    )
    reading_table = build_natal_reading_table(natal_chart=natal, max_orb_deg=3.0)
    evidence = extract_career_natal_evidence(reading_table)

    print("=== Career / Vocation Natal Evidence (Seoul Example) ===")
    print(f"Local (Asia/Seoul) : {evidence.local_datetime.isoformat()}")
    print(f"UTC                : {evidence.utc_datetime.isoformat()}")
    print(f"Rulership system   : {evidence.rulership_system}")
    print(f"Aspect orb setting : <= {evidence.max_orb_deg}° (reused from reading table)")
    print()

    print("=== 1. MC & 10th House Summary ===")
    print(
        f"MC                 : {evidence.mc.longitude_deg:.6f}° "
        f"({evidence.mc.sign} / {evidence.mc.sign_ko} {evidence.mc.degree_in_sign:.6f}°)"
    )
    print(
        f"10th House Cusp    : {evidence.tenth_house_cusp_longitude_deg:.6f}° "
        f"({evidence.tenth_house_cusp_sign} / {evidence.tenth_house_cusp_sign_ko})"
    )
    if evidence.tenth_house_planets:
        planets_str = ", ".join(
            f"{p.name} ({p.sign}/{p.sign_ko} {p.degree_in_sign:.6f}°, {p.house}H)"
            for p in evidence.tenth_house_planets
        )
    else:
        planets_str = "(없음 / 비어 있음)"
    print(f"10th House Planets : {planets_str}")
    r = evidence.tenth_house_ruler
    print(
        f"10th House Ruler   : {r.name} "
        f"({r.sign} / {r.sign_ko} {r.degree_in_sign:.6f}°, {r.house}H)"
    )

    print()
    print(f"=== 2. MC Aspects (count={len(evidence.mc_aspects)}, orb <= {evidence.max_orb_deg}°) ===")
    print(
        f"{'Target':7s} | {'Partner':8s} | {'Partner Sign':18s} | {'House':>5s} | "
        f"{'Aspect':11s} | {'Distance':>11s} | {'Orb':>10s}"
    )
    print("-" * 86)
    for asp in evidence.mc_aspects:
        sign_lbl = f"{asp.other_body_sign} ({asp.other_body_sign_ko})"
        print(
            f"{asp.target_point:7s} | {asp.other_body:8s} | {sign_lbl:18s} | "
            f"{fmt_house(asp.other_body_house):>5s} | {ASPECT_LABELS[asp.aspect_name]:11s} | "
            f"{asp.angular_distance_deg:10.6f}° | {asp.orb_deg:9.6f}°"
        )

    print()
    print(
        f"=== 3. 10th House Ruler ({r.name}) Aspects "
        f"(count={len(evidence.tenth_house_ruler_aspects)}, orb <= {evidence.max_orb_deg}°) ==="
    )
    print(
        f"{'Target':7s} | {'Partner':8s} | {'Partner Sign':18s} | {'House':>5s} | "
        f"{'Aspect':11s} | {'Distance':>11s} | {'Orb':>10s}"
    )
    print("-" * 86)
    for asp in evidence.tenth_house_ruler_aspects:
        sign_lbl = f"{asp.other_body_sign} ({asp.other_body_sign_ko})"
        print(
            f"{asp.target_point:7s} | {asp.other_body:8s} | {sign_lbl:18s} | "
            f"{fmt_house(asp.other_body_house):>5s} | {ASPECT_LABELS[asp.aspect_name]:11s} | "
            f"{asp.angular_distance_deg:10.6f}° | {asp.orb_deg:9.6f}°"
        )

    print()
    print("=== 4. JSON Output ===")
    print(json.dumps(evidence.to_dict(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
