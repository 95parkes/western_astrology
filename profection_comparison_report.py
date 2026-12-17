"""Experimental CLI comparing existing career candidate days with 10H Annual Profection.

Runs completely independently of ``career_report.py`` (preserving the Placidus
regression baseline) and prints Profection-only, existing-technique-only, and
intersection results across both the overall observation window and event years.
"""

from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path
import sys

from ecliptic_calculator import (
    AmbiguousLocalTimeError,
    MissingBirthTimeError,
    PlacidusCalculationError,
)
from profection_comparison import (
    ProfectionComparisonReport,
    WindowProfectionComparison,
    generate_profection_comparison_report,
)

TECHNIQUE_LABELS = {
    "true_solar_arc": "True SA",
    "naibod_solar_arc": "Naibod SA",
    "secondary_progressed_moon": "SP Moon",
}


def _fmt_dates(dates: tuple[date, ...]) -> str:
    return ", ".join(d.isoformat() for d in dates) if dates else "-"


def _format_window_block(title: str, win: WindowProfectionComparison) -> list[str]:
    lines: list[str] = []
    lines.append(f"=== {title}: {win.label} (Total={win.total_days}d) ===")
    lines.append(
        f"Event Dates        : {_fmt_dates(win.event_dates)} "
        f"| Profection {win.profection_only.target_house}H Periods: "
        f"{', '.join(win.profection_only.active_periods) if win.profection_only.active_periods else '(없음)'}"
    )

    header = (
        f"{'Method':24s} | {'Days':>11s} | {'Rate':>7s} | {'Reduced':>9s} | "
        f"{'Included Events':18s} | {'Excluded by Inter':18s}"
    )
    lines.append(header)
    lines.append("-" * len(header))

    p = win.profection_only
    p_ratio = f"{p.candidate_days}/{p.total_days}"
    lines.append(
        f"{f'Profection {p.target_house}H Only':24s} | {p_ratio:>11s} | {p.coverage_percent:6.2f}% | "
        f"{'-':>9s} | {_fmt_dates(p.included_events):18s} | {'-':18s}"
    )

    for item in win.by_technique:
        t_lbl = TECHNIQUE_LABELS[item.technique]
        b_ratio = f"{item.baseline_days}/{item.total_days}"
        i_ratio = f"{item.intersection_days}/{item.total_days}"
        red_str = f"-{item.reduced_days}d"
        lines.append(
            f"{f'{t_lbl} Only':24s} | {b_ratio:>11s} | {item.baseline_percent:6.2f}% | "
            f"{'-':>9s} | {_fmt_dates(item.baseline_included_events):18s} | {'-':18s}"
        )
        lines.append(
            f"{f'{t_lbl} ∩ Prof {p.target_house}H':24s} | {i_ratio:>11s} | {item.intersection_percent:6.2f}% | "
            f"{red_str:>9s} | {_fmt_dates(item.intersection_included_events):18s} | "
            f"{_fmt_dates(item.excluded_by_intersection_events):18s}"
        )

    return lines


def format_profection_comparison_text(comp: ProfectionComparisonReport) -> str:
    """Format a ProfectionComparisonReport into readable tables."""
    rep = comp.report
    lines: list[str] = []
    title_suffix = f" ({comp.case_label})" if comp.case_label else ""
    lines.append(f"=== Experimental Promotion Candidate vs Annual Profection Report{title_suffix} ===")
    lines.append(
        f"Birth local time   : {rep.natal_chart.local_datetime.isoformat()} "
        f"(birth_tz={rep.birth_tz_name})"
    )
    lines.append(
        f"Birth location     : lat {rep.natal_chart.latitude_deg:.6f}°, "
        f"lon {rep.natal_chart.longitude_deg:.6f}°"
    )
    lines.append(
        f"Query window       : {rep.query_start_date.isoformat()} ~ {rep.query_end_date.isoformat()} "
        f"(query_tz={rep.query_tz_name})"
    )
    lines.append(
        f"Fixed rules        : natal_orb={rep.natal_orb_deg}°, timing_orb={rep.timing_orb_deg}°, "
        f"profection=Whole Sign {comp.target_profection_house}H (Brennan ASC birthday rule), "
        f"ephemeris={rep.career_evidence.ephemeris_file}"
    )
    lines.append("")
    lines.extend(_format_window_block("1. Overall Observation Window", comp.overall))

    for idx, yr_win in enumerate(comp.event_years, start=1):
        lines.append("")
        lines.extend(_format_window_block(f"2.{idx} Event Year Window", yr_win))

    return "\n".join(lines)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "실험용 비교 리포트: 기존 승진 후보일(True SA·Naibod SA·SP Moon, 오브 0.5°)과 "
            "ASC 기준 연간 프로펙션 10번째 장소 활성일의 교집합을 비교합니다."
        )
    )
    parser.add_argument("--case-label", default="", help="사례 이름 라벨 (선택)")
    parser.add_argument("--birth-datetime", default=None, help="현지 출생일시 (필수)")
    parser.add_argument("--lat", type=float, required=True, help="출생지 위도")
    parser.add_argument("--lon", type=float, required=True, help="출생지 경도")
    parser.add_argument("--birth-tz", required=True, help="출생지 IANA 시간대")
    parser.add_argument("--start-date", required=True, help="관찰 시작일 YYYY-MM-DD")
    parser.add_argument("--end-date", required=True, help="관찰 종료일 YYYY-MM-DD (포함)")
    parser.add_argument("--query-tz", default="Asia/Seoul", help="조회 기준 IANA 시간대")
    parser.add_argument(
        "--event-date",
        dest="event_dates",
        action="append",
        default=[],
        help="확인된 승진 효력일 YYYY-MM-DD (여러 번 지정 가능)",
    )
    parser.add_argument(
        "--natal-orb", type=float, default=3.0, help="출생차트 오브 도수 (기본값: 3.0)"
    )
    parser.add_argument(
        "--timing-orb", type=float, default=0.5, help="시기 탐색 오브 도수 (기본값: 0.5)"
    )
    parser.add_argument(
        "--profection-house",
        type=int,
        default=10,
        help="연간 프로펙션 대상 Whole Sign 장소 번호 (기본값: 10)",
    )
    parser.add_argument("--fold", type=int, choices=(0, 1), default=None)
    parser.add_argument(
        "--format",
        dest="output_format",
        choices=("text", "json", "both"),
        default="text",
    )
    parser.add_argument("--json-out", type=Path, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        comp = generate_profection_comparison_report(
            birth_datetime_str=args.birth_datetime,
            latitude_deg=args.lat,
            longitude_deg=args.lon,
            birth_tz_name=args.birth_tz,
            start_date=args.start_date,
            end_date=args.end_date,
            query_tz_name=args.query_tz,
            event_dates=args.event_dates,
            natal_orb_deg=args.natal_orb,
            timing_orb_deg=args.timing_orb,
            target_profection_house=args.profection_house,
            case_label=args.case_label,
            fold=args.fold,
        )
    except (
        MissingBirthTimeError,
        AmbiguousLocalTimeError,
        PlacidusCalculationError,
        ValueError,
    ) as exc:
        print(f"[입력 확인 필요] {exc}", file=sys.stderr)
        return 2

    json_text = json.dumps(comp.to_dict(), ensure_ascii=False, indent=2)
    if args.json_out is not None:
        args.json_out.write_text(json_text, encoding="utf-8")

    text_out = format_profection_comparison_text(comp)
    if args.output_format == "text":
        print(text_out)
    elif args.output_format == "json":
        print(json_text)
    else:
        print(text_out)
        print()
        print("=== JSON Report ===")
        print(json_text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
