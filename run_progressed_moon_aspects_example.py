"""Runnable example for Secondary Progressed Moon-to-natal major aspects (Seoul 2026-2029, orb 0.5°)."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from ecliptic_calculator import (
    calculate_natal_chart,
    find_secondary_progressed_moon_natal_aspects,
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
        return "None (범위 밖)"
    return dt_utc.astimezone(SEOUL_TZ).strftime("%Y-%m-%d %H:%M:%S KST")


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

    events = find_secondary_progressed_moon_natal_aspects(
        natal_chart=natal,
        start_dt=start_dt,
        end_dt=end_dt,
        orb_deg=orb_deg,
        tz_name="Asia/Seoul",
    )

    exact_events = [e for e in events if e.exact_utc is not None]
    orb_only = [e for e in events if e.exact_utc is None]
    max_exact_res = max(
        (abs(e.exact_residual_deg) for e in exact_events if e.exact_residual_deg is not None),
        default=0.0,
    )
    max_boundary_res = max(
        (
            abs(r)
            for e in events
            for r in (e.orb_entry_residual_deg, e.orb_exit_residual_deg)
            if r is not None
        ),
        default=0.0,
    )

    print("=== Secondary Progressed Moon vs Natal Major Aspects (Seoul 2026-2029) ===")
    print(f"Natal (Asia/Seoul) : {natal.local_datetime.isoformat()}")
    print(f"Query window (KST) : {start_dt.isoformat()} ~ {end_dt.isoformat()}")
    print(f"Orb                : {orb_deg}°")
    print(f"Total events found : {len(events)} (exact in window: {len(exact_events)}, orb-only: {len(orb_only)})")
    print(f"Max |exact res|    : {max_exact_res:.3e}° ({max_exact_res * 3600:.3e}\")")
    print(f"Max |boundary res| : {max_boundary_res:.3e}° ({max_boundary_res * 3600:.3e}\")")
    print()

    header = (
        f"{'Natal':8s} | {'Aspect':11s} | {'Dir°':>5s} | {'Target Lon':>10s} | "
        f"{'Orb Entry (KST)':23s} | {'Exact (KST)':23s} | "
        f"{'Orb Exit (KST)':23s} | {'Exact Res':>12s}"
    )
    print(header)
    print("-" * len(header))
    for ev in events:
        res_str = (
            f"{ev.exact_residual_deg:+.2e}°"
            if ev.exact_residual_deg is not None
            else "None"
        )
        print(
            f"{ev.natal_body:8s} | {ASPECT_LABELS[ev.aspect_name]:11s} | "
            f"{ev.directed_angle_deg:5.0f} | {ev.target_moon_longitude_deg:9.6f}° | "
            f"{fmt_kst(ev.orb_entry_utc):23s} | {fmt_kst(ev.exact_utc):23s} | "
            f"{fmt_kst(ev.orb_exit_utc):23s} | {res_str:>12s}"
        )

    moon_return = [
        e
        for e in events
        if e.natal_body == "moon" and e.aspect_name == "conjunction"
    ]
    print()
    print(f"=== Highlight: SP Moon conjunct Natal Moon (count={len(moon_return)}) ===")
    for ev in moon_return:
        print(f"Target Moon lon  : {ev.target_moon_longitude_deg:.6f}°")
        print(f"Orb entry (KST)  : {fmt_kst(ev.orb_entry_utc)} (res={ev.orb_entry_residual_deg:+.2e}°)")
        print(
            f"Exact     (KST)  : {fmt_kst(ev.exact_utc)} "
            f"(UTC: {ev.exact_utc.isoformat() if ev.exact_utc else 'None'}, "
            f"res={ev.exact_residual_deg:+.2e}°)"
        )
        print(f"Orb exit  (KST)  : {fmt_kst(ev.orb_exit_utc)} (res={ev.orb_exit_residual_deg:+.2e}°)")


if __name__ == "__main__":
    main()
