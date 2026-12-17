"""Runnable example for career timing table (Seoul 2026-2029, orb 0.5°, Display: KST)."""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo

from ecliptic_calculator import (
    build_aspect_timeline,
    build_career_timing_table,
    build_natal_reading_table,
    calculate_natal_chart,
    extract_career_natal_evidence,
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
    return dt_utc.astimezone(SEOUL_TZ).strftime("%Y-%m-%d %H:%M")


def fmt_obs(ev) -> str:
    if ev is None:
        return "-"
    return f"{fmt_kst(ev.observed_start_utc)} ~ {fmt_kst(ev.observed_end_utc)}"


def main() -> None:
    natal = calculate_natal_chart(
        local_dt=datetime(2000, 1, 1, 12, 0, 0),
        latitude_deg=SEOUL_LATITUDE_DEG,
        longitude_deg=SEOUL_LONGITUDE_DEG,
        tz_name="Asia/Seoul",
    )
    reading_table = build_natal_reading_table(natal_chart=natal, max_orb_deg=3.0)
    career_evidence = extract_career_natal_evidence(reading_table)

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
    career_timing = build_career_timing_table(career_evidence, timeline)

    counts = Counter(ev.technique for ev in career_timing.events)
    print("=== Career Timing Table (Seoul 2026-2029, orb 0.5°, Display: KST) ===")
    print(f"Query window (KST) : {start_dt.isoformat()} ~ {end_dt.isoformat()}")
    targets_str = ", ".join(
        f"{body} ({'+'.join(reasons)})" for body, reasons in career_timing.target_bodies
    )
    print(f"Career targets     : {targets_str}")
    print(
        f"Selected events    : Total={len(career_timing.events)} "
        f"(True SA={counts['true_solar_arc']}, Naibod SA={counts['naibod_solar_arc']}, "
        f"SP Moon={counts['secondary_progressed_moon']})"
    )
    print()

    print("=== 1. Chronological Career Timing Events ===")
    header = (
        f"{'#':>2s} | {'Tech':9s} | {'Prog':7s} | {'Natal':7s} | {'Aspect':10s} | {'Dir':>4s} | "
        f"{'Reason':12s} | {'Entry (KST)':16s} | {'Exact (KST)':16s} | {'Exit (KST)':16s} | "
        f"{'Observed (KST)':35s}"
    )
    print(header)
    print("-" * len(header))
    for idx, ev in enumerate(career_timing.events, start=1):
        print(
            f"{idx:2d} | {TECHNIQUE_LABELS[ev.technique]:9s} | "
            f"{ev.progressed_body:7s} | {ev.natal_body:7s} | "
            f"{ASPECT_LABELS[ev.aspect_name]:10s} | {ev.directed_angle_deg:4.0f} | "
            f"{'+'.join(ev.selection_reasons):12s} | "
            f"{fmt_kst(ev.orb_entry_utc):16s} | {fmt_kst(ev.exact_utc):16s} | "
            f"{fmt_kst(ev.orb_exit_utc):16s} | {fmt_obs(ev):35s}"
        )

    print()
    print("=== 2. True vs Naibod Solar Arc Side-by-Side Comparison (Career Contacts) ===")
    cmp_header = (
        f"{'Prog':7s} | {'Natal':7s} | {'Aspect':10s} | {'Dir':>4s} | {'Reason':12s} | "
        f"{'True Exact (KST)':16s} | {'Naibod Exact (KST)':18s} | {'Δ(N-T)':>8s} | "
        f"{'True Obs (KST)':35s} | {'Naibod Obs (KST)':35s}"
    )
    print(cmp_header)
    print("-" * len(cmp_header))
    for cmp in career_timing.solar_arc_comparisons:
        t_ex = fmt_kst(cmp.true_event.exact_utc) if cmp.true_event else "-"
        n_ex = fmt_kst(cmp.naibod_event.exact_utc) if cmp.naibod_event else "-"
        diff_str = f"{cmp.exact_diff_days:+7.1f}d" if cmp.exact_diff_days is not None else "-"
        print(
            f"{cmp.progressed_body:7s} | {cmp.natal_body:7s} | "
            f"{ASPECT_LABELS[cmp.aspect_name]:10s} | {cmp.directed_angle_deg:4.0f} | "
            f"{'+'.join(cmp.selection_reasons):12s} | "
            f"{t_ex:16s} | {n_ex:18s} | {diff_str:>8s} | "
            f"{fmt_obs(cmp.true_event):35s} | {fmt_obs(cmp.naibod_event):35s}"
        )


if __name__ == "__main__":
    main()
