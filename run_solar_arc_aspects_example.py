"""Runnable example for Solar Arc-to-natal aspect search (Seoul 2026-2029, orb 0.5°)."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from ecliptic_calculator import (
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
    """Format a UTC datetime in Asia/Seoul or mark as unconfirmed if None."""
    if dt_utc is None:
        return "미확인 (범위 밖)"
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

    events = find_solar_arc_natal_aspects(
        natal_chart=natal,
        start_dt=start_dt,
        end_dt=end_dt,
        orb_deg=orb_deg,
        tz_name="Asia/Seoul",
    )

    print("=== Solar Arc vs Natal Major Aspects (Seoul Example, 2026-2029) ===")
    print(f"Natal (Asia/Seoul) : {natal.local_datetime.isoformat()}")
    print(f"Query window (KST) : {start_dt.isoformat()} ~ {end_dt.isoformat()}")
    print(f"Orb                : {orb_deg}°")
    print(f"Total events found : {len(events)}")
    exact_events = [e for e in events if e.exact_utc is not None]
    partial_only = [e for e in events if e.exact_utc is None]
    max_residual_deg = max(
        (abs(e.exact_residual_deg) for e in exact_events if e.exact_residual_deg is not None),
        default=0.0,
    )
    print(
        f"Exact in window    : {len(exact_events)} "
        f"(max |residual| = {max_residual_deg:.3e} deg / {max_residual_deg * 3600:.3e}\")"
    )
    print(f"Orb-only (no exact): {len(partial_only)}")
    print()

    header = (
        f"{'SA Body':8s} | {'Natal':8s} | {'Aspect':11s} | {'Dir°':>5s} | "
        f"{'Target SA':>10s} | {'Orb Entry (KST)':23s} | "
        f"{'Exact (KST)':23s} | {'Orb Exit (KST)':23s} | {'Residual':>12s}"
    )
    print(header)
    print("-" * len(header))
    for ev in events:
        res_str = (
            f"{ev.exact_residual_deg:+.2e}°"
            if ev.exact_residual_deg is not None
            else "N/A"
        )
        print(
            f"{ev.progressed_body:8s} | {ev.natal_body:8s} | "
            f"{ASPECT_LABELS[ev.aspect_name]:11s} | {ev.directed_angle_deg:5.0f} | "
            f"{ev.target_solar_arc_deg:9.6f}° | {fmt_kst(ev.orb_entry_utc):23s} | "
            f"{fmt_kst(ev.exact_utc):23s} | {fmt_kst(ev.orb_exit_utc):23s} | {res_str:>12s}"
        )

    pluto_sun = [
        ev
        for ev in events
        if ev.progressed_body == "pluto"
        and ev.natal_body == "sun"
        and ev.aspect_name == "conjunction"
    ]
    if pluto_sun:
        ev = pluto_sun[0]
        print()
        print("=== Highlight: SA Pluto conjunct Natal Sun ===")
        print(f"Target Solar Arc : {ev.target_solar_arc_deg:.6f}°")
        print(f"Orb entry (KST)  : {fmt_kst(ev.orb_entry_utc)}")
        print(f"Exact     (KST)  : {fmt_kst(ev.exact_utc)} (UTC: {ev.exact_utc.isoformat() if ev.exact_utc else 'None'})")
        print(f"Orb exit  (KST)  : {fmt_kst(ev.orb_exit_utc)}")
        print(f"Exact residual   : {ev.exact_residual_deg:+.3e}° ({ev.exact_residual_deg * 3600:+.3e}\")")


if __name__ == "__main__":
    main()
