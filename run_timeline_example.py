"""Runnable example for unified predictive aspect timeline (Seoul 2026-2029, orb 0.5°)."""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo

from ecliptic_calculator import (
    build_aspect_timeline,
    calculate_natal_chart,
    find_secondary_progressed_moon_natal_aspects,
    find_solar_arc_natal_aspects,
)

SEOUL_LATITUDE_DEG = 37.5665
SEOUL_LONGITUDE_DEG = 126.9780
SEOUL_TZ = ZoneInfo("Asia/Seoul")

TECHNIQUE_LABELS = {
    "true_solar_arc": "True SA",
    "naibod_solar_arc": "Naibod SA",
    "secondary_progressed_moon": "SP Moon",
}

ASPECT_LABELS = {
    "conjunction": "합 (0°)",
    "sextile": "육각 (60°)",
    "square": "사각 (90°)",
    "trine": "삼각 (120°)",
    "opposition": "충 (180°)",
}


def fmt_kst(dt_utc: datetime | None) -> str:
    if dt_utc is None:
        return "None"
    return dt_utc.astimezone(SEOUL_TZ).strftime("%Y-%m-%d %H:%M:%S")


def main() -> None:
    natal = calculate_natal_chart(
        local_dt=datetime(2000, 1, 1, 12, 0, 0),
        latitude_deg=SEOUL_LATITUDE_DEG,
        longitude_deg=SEOUL_LONGITUDE_DEG,
        tz_name="Asia/Seoul",
    )

    start_dt = datetime(2026, 1, 1, 0, 0, 0)
    end_dt = datetime(2029, 12, 31, 23, 59, 59)
    orb_deg = 0.5

    timeline = build_aspect_timeline(
        natal_chart=natal,
        start_dt=start_dt,
        end_dt=end_dt,
        orb_deg=orb_deg,
        tz_name="Asia/Seoul",
    )

    # Cross-check against individual searches
    ind_true = find_solar_arc_natal_aspects(natal, start_dt, end_dt, orb_deg=orb_deg, tz_name="Asia/Seoul", method="true")
    ind_naibod = find_solar_arc_natal_aspects(natal, start_dt, end_dt, orb_deg=orb_deg, tz_name="Asia/Seoul", method="naibod")
    ind_sp_moon = find_secondary_progressed_moon_natal_aspects(natal, start_dt, end_dt, orb_deg=orb_deg, tz_name="Asia/Seoul")

    counts = Counter(ev.technique for ev in timeline)
    print("=== Unified Predictive Aspect Timeline (Seoul 2026-2029, orb 0.5°, Display: KST) ===")
    print(f"Query window (KST) : {start_dt.isoformat()} ~ {end_dt.isoformat()}")
    print(
        f"Counts             : True SA={counts['true_solar_arc']} (ind={len(ind_true)}), "
        f"Naibod SA={counts['naibod_solar_arc']} (ind={len(ind_naibod)}), "
        f"SP Moon={counts['secondary_progressed_moon']} (ind={len(ind_sp_moon)}), "
        f"Total={len(timeline)}"
    )
    print()

    header = (
        f"{'#':>2s} | {'Tech':9s} | {'Prog':7s} | {'Natal':7s} | {'Aspect':10s} | {'Dir':>4s} | "
        f"{'Obs Start (KST)':19s} | {'Obs End (KST)':19s} | "
        f"{'Entry (KST)':19s} | {'Exact (KST)':19s} | {'Exit (KST)':19s}"
    )
    print(header)
    print("-" * len(header))
    for idx, ev in enumerate(timeline, start=1):
        print(
            f"{idx:2d} | {TECHNIQUE_LABELS[ev.technique]:9s} | "
            f"{ev.progressed_body:7s} | {ev.natal_body:7s} | "
            f"{ASPECT_LABELS[ev.aspect_name]:10s} | {ev.directed_angle_deg:4.0f} | "
            f"{fmt_kst(ev.observed_start_utc):19s} | {fmt_kst(ev.observed_end_utc):19s} | "
            f"{fmt_kst(ev.orb_entry_utc):19s} | {fmt_kst(ev.exact_utc):19s} | "
            f"{fmt_kst(ev.orb_exit_utc):19s}"
        )

    sp_moon_pluto = [
        ev
        for ev in timeline
        if ev.technique == "secondary_progressed_moon"
        and ev.natal_body == "pluto"
        and ev.aspect_name == "conjunction"
    ]
    if sp_moon_pluto:
        ev = sp_moon_pluto[0]
        print()
        print("=== Highlight: SP Moon conjunct Natal Pluto (0°) ===")
        print(f"Actual entry (KST)    : {fmt_kst(ev.orb_entry_utc)} (UTC: {ev.orb_entry_utc.isoformat() if ev.orb_entry_utc else 'None'})")
        print(f"Actual exact          : {ev.exact_utc}")
        print(f"Actual exit           : {ev.orb_exit_utc}")
        print(f"Observed start (KST)  : {fmt_kst(ev.observed_start_utc)}")
        print(f"Observed end   (KST)  : {fmt_kst(ev.observed_end_utc)}")


if __name__ == "__main__":
    main()
