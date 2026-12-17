"""Runnable example matching a virtual Saju period against the Seoul unified timeline."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from ecliptic_calculator import (
    build_aspect_timeline,
    calculate_natal_chart,
    match_saju_period_with_timeline,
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

    # Reuse the 2026~2029 unified timeline (orb 0.5°)
    timeline = build_aspect_timeline(
        natal_chart=natal,
        start_dt=datetime(2026, 1, 1, 0, 0, 0),
        end_dt=datetime(2029, 12, 31, 23, 59, 59),
        orb_deg=0.5,
        tz_name="Asia/Seoul",
    )

    # 1. Verify actual orb_exit_utc is None items in the 2026~2029 timeline
    exit_none_items = [(idx, ev) for idx, ev in enumerate(timeline, start=1) if ev.orb_exit_utc is None]
    print(f"=== Timeline orb_exit_utc is None Check (count={len(exit_none_items)}) ===")
    print("Item numbers:", [idx for idx, _ in exit_none_items])
    print()

    # 2. Match virtual Saju period: 2027-10-01 ~ 2027-10-31 KST (inclusive full end_date)
    result = match_saju_period_with_timeline(
        topic="가상 사주 검증: 2027년 10월 변동 구간",
        start_date=date(2027, 10, 1),
        end_date=date(2027, 10, 31),
        rationale="가상 입력 (세운·월운 교차 구간 예시)",
        timeline=timeline,
    )

    print("=== Virtual Saju Period vs Unified Astrology Timeline ===")
    print(f"Topic            : {result.topic}")
    print(f"Rationale        : {result.rationale}")
    print(f"KST Date Range   : {result.start_date} ~ {result.end_date} (종료일 하루 전체 포함)")
    print(
        f"Window (KST)     : [{fmt_kst(result.window_start_utc)}, "
        f"{fmt_kst(result.window_end_utc)})"
    )
    print(
        f"Window (UTC)     : [{result.window_start_utc.isoformat()}, "
        f"{result.window_end_utc.isoformat()})"
    )
    exact_cnt = sum(1 for ov in result.overlaps if ov.exact_in_overlap)
    print(f"Overlapping items: {len(result.overlaps)} (exact_in_overlap=True: {exact_cnt})")
    print()

    header = (
        f"{'#':>2s} | {'Tech':9s} | {'Prog':7s} | {'Natal':7s} | {'Aspect':10s} | {'Dir':>4s} | "
        f"{'Overlap Start (KST)':19s} | {'Overlap End (KST)':19s} | "
        f"{'ExactIn':7s} | {'Exact (KST)':19s}"
    )
    print(header)
    print("-" * len(header))
    for idx, ov in enumerate(result.overlaps, start=1):
        print(
            f"{idx:2d} | {TECHNIQUE_LABELS[ov.technique]:9s} | "
            f"{ov.progressed_body:7s} | {ov.natal_body:7s} | "
            f"{ASPECT_LABELS[ov.aspect_name]:10s} | {ov.directed_angle_deg:4.0f} | "
            f"{fmt_kst(ov.overlap_start_utc):19s} | {fmt_kst(ov.overlap_end_utc):19s} | "
            f"{str(ov.exact_in_overlap):7s} | {fmt_kst(ov.exact_utc):19s}"
        )


if __name__ == "__main__":
    main()
