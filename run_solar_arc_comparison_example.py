"""Runnable comparison of True vs Naibod Solar Arc aspects (Seoul 2026-2029, orb 0.5°)."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from ecliptic_calculator import (
    NAIBOD_ARC_PER_YEAR_DEG,
    TROPICAL_YEAR_DAYS,
    SolarArcAspectEvent,
    calculate_natal_chart,
    find_solar_arc_natal_aspects,
)

SEOUL_LATITUDE_DEG = 37.5665
SEOUL_LONGITUDE_DEG = 126.9780
SEOUL_TZ = ZoneInfo("Asia/Seoul")

ASPECT_LABELS = {
    "conjunction": "합 (0°)",
    "sextile": "육각 (60°)",
    "square": "사각 (90°)",
    "trine": "삼각 (120°)",
    "opposition": "충 (180°)",
}


def fmt_kst(dt_utc: datetime | None) -> str:
    if dt_utc is None:
        return "미확인 (범위 밖)"
    return dt_utc.astimezone(SEOUL_TZ).strftime("%Y-%m-%d %H:%M:%S KST")


def fmt_kst_date(dt_utc: datetime | None) -> str:
    if dt_utc is None:
        return "미확인"
    return dt_utc.astimezone(SEOUL_TZ).strftime("%Y-%m-%d %H:%M")


def event_key(ev: SolarArcAspectEvent) -> tuple[str, str, float]:
    return (ev.progressed_body, ev.natal_body, ev.directed_angle_deg)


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

    true_events = find_solar_arc_natal_aspects(
        natal_chart=natal,
        start_dt=start_dt,
        end_dt=end_dt,
        orb_deg=orb_deg,
        tz_name="Asia/Seoul",
        method="true",
    )
    naibod_events = find_solar_arc_natal_aspects(
        natal_chart=natal,
        start_dt=start_dt,
        end_dt=end_dt,
        orb_deg=orb_deg,
        tz_name="Asia/Seoul",
        method="naibod",
    )

    true_map = {event_key(ev): ev for ev in true_events}
    naibod_map = {event_key(ev): ev for ev in naibod_events}

    all_keys = sorted(
        set(true_map) | set(naibod_map),
        key=lambda k: (
            (true_map.get(k) or naibod_map[k]).target_solar_arc_deg,
            k[0],
            k[1],
            k[2],
        ),
    )

    both_keys = [k for k in all_keys if k in true_map and k in naibod_map]
    true_only_keys = [k for k in all_keys if k in true_map and k not in naibod_map]
    naibod_only_keys = [k for k in all_keys if k not in true_map and k in naibod_map]

    print("=== True vs Naibod Solar Arc Aspect Comparison (Seoul 2026-2029, orb 0.5°) ===")
    print(f"Naibod formula : elapsed_days / {TROPICAL_YEAR_DAYS} * {NAIBOD_ARC_PER_YEAR_DEG}°")
    print(
        f"Counts         : True={len(true_events)}, Naibod={len(naibod_events)} "
        f"(Both={len(both_keys)}, True-only={len(true_only_keys)}, Naibod-only={len(naibod_only_keys)})"
    )
    print()

    print("=== 1. Common Events (Present in Both True & Naibod) ===")
    print(
        f"{'SA':8s} | {'Natal':8s} | {'Aspect':11s} | {'Dir':>4s} | {'Target SA':>10s} | "
        f"{'True Exact (KST)':16s} | {'Naibod Exact (KST)':18s} | {'Δ(N-T) days':>11s}"
    )
    print("-" * 105)
    for k in both_keys:
        t_ev = true_map[k]
        n_ev = naibod_map[k]
        if t_ev.exact_utc and n_ev.exact_utc:
            delta_days = f"{(n_ev.exact_utc - t_ev.exact_utc).total_seconds() / 86400.0:+10.2f}d"
        else:
            delta_days = "N/A"
        print(
            f"{t_ev.progressed_body:8s} | {t_ev.natal_body:8s} | "
            f"{ASPECT_LABELS[t_ev.aspect_name]:11s} | {t_ev.directed_angle_deg:4.0f} | "
            f"{t_ev.target_solar_arc_deg:9.6f}° | "
            f"{fmt_kst_date(t_ev.exact_utc):16s} | "
            f"{fmt_kst_date(n_ev.exact_utc):18s} | {delta_days:>11s}"
        )

    print()
    print("=== 2. True-Only Events in 2026-2029 ===")
    for k in true_only_keys:
        ev = true_map[k]
        print(
            f"  [{ev.method}] {ev.progressed_body:8s} -> {ev.natal_body:8s} "
            f"{ASPECT_LABELS[ev.aspect_name]} (dir {ev.directed_angle_deg:.0f}°, "
            f"SA {ev.target_solar_arc_deg:.6f}°): "
            f"entry={fmt_kst_date(ev.orb_entry_utc)}, exact={fmt_kst_date(ev.exact_utc)}, "
            f"exit={fmt_kst_date(ev.orb_exit_utc)}"
        )

    print()
    print("=== 3. Naibod-Only Events in 2026-2029 ===")
    for k in naibod_only_keys:
        ev = naibod_map[k]
        print(
            f"  [{ev.method}] {ev.progressed_body:8s} -> {ev.natal_body:8s} "
            f"{ASPECT_LABELS[ev.aspect_name]} (dir {ev.directed_angle_deg:.0f}°, "
            f"SA {ev.target_solar_arc_deg:.6f}°): "
            f"entry={fmt_kst_date(ev.orb_entry_utc)}, exact={fmt_kst_date(ev.exact_utc)}, "
            f"exit={fmt_kst_date(ev.orb_exit_utc)}"
        )

    print()
    print("=== 4. Highlight: SA Pluto conjunct Natal Sun (0°) ===")
    for label, ev in (("True", true_map[("pluto", "sun", 0.0)]), ("Naibod", naibod_map[("pluto", "sun", 0.0)])):
        print(
            f"  {label:6s} (method={ev.method}): SA={ev.target_solar_arc_deg:.6f}° | "
            f"entry={fmt_kst(ev.orb_entry_utc)} | exact={fmt_kst(ev.exact_utc)} | "
            f"exit={fmt_kst(ev.orb_exit_utc)} | residual={ev.exact_residual_deg:+.3e}°"
        )
    diff_d = (
        naibod_map[("pluto", "sun", 0.0)].exact_utc
        - true_map[("pluto", "sun", 0.0)].exact_utc
    ).total_seconds() / 86400.0
    print(f"  Naibod - True exact difference: {diff_d:+.2f} days")


if __name__ == "__main__":
    main()
