"""CLI tool to generate a western astrology career report (text and/or JSON).

Chains existing functions in order:
    calculate_natal_chart()
    -> extract_career_natal_evidence()
    -> build_aspect_timeline()
    -> build_career_timing_table()
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

from ecliptic_calculator import (
    AmbiguousLocalTimeError,
    CareerEventValidationResult,
    CareerReportResult,
    MissingBirthTimeError,
    PlacidusCalculationError,
    generate_career_report,
    validate_career_events_against_report,
)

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


def _configure_utf8_streams() -> None:
    """Keep CLI text and JSON Unicode stable on Windows console and pipes."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="strict")


def _fmt_dt(dt_utc: datetime | None, tz: ZoneInfo) -> str:
    if dt_utc is None:
        return "None"
    return dt_utc.astimezone(tz).strftime("%Y-%m-%d %H:%M")


def _fmt_obs(ev, tz: ZoneInfo) -> str:
    if ev is None:
        return "-"
    return f"{_fmt_dt(ev.observed_start_utc, tz)} ~ {_fmt_dt(ev.observed_end_utc, tz)}"


def _fmt_house(house: int | None) -> str:
    return f"{house}H" if house is not None else "-"


def format_career_report_text(report: CareerReportResult) -> str:
    """Format a CareerReportResult into a human-readable text report."""
    query_tz = ZoneInfo(report.query_tz_name)
    evd = report.career_evidence
    timing = report.career_timing
    counts = Counter(ev.technique for ev in timing.events)

    lines: list[str] = []
    lines.append("=== Western Astrology Career Report ===")
    lines.append(
        f"Birth local time   : {report.natal_chart.local_datetime.isoformat()} "
        f"(birth_tz={report.birth_tz_name})"
    )
    lines.append(f"Birth UTC time     : {report.natal_chart.utc_datetime.isoformat()}")
    lines.append(
        f"Birth location     : lat {report.natal_chart.latitude_deg:.4f}°, "
        f"lon {report.natal_chart.longitude_deg:.4f}°"
    )
    lines.append(
        f"Query date range   : {report.query_start_date} ~ {report.query_end_date} "
        f"(query_tz={report.query_tz_name}, full end-date included)"
    )
    lines.append(
        f"Query UTC window   : [{report.query_start_utc.isoformat()}, "
        f"{report.query_end_utc.isoformat()})"
    )
    lines.append(
        f"Settings           : natal_orb={report.natal_orb_deg}°, "
        f"timing_orb={report.timing_orb_deg}°, "
        f"rulership={evd.rulership_system}, ephemeris={evd.ephemeris_file}"
    )
    lines.append("")

    lines.append("=== 1. Natal Career Evidence (MC · 10th House · Ruler) ===")
    lines.append(
        f"MC                 : {evd.mc.longitude_deg:.6f}° "
        f"({evd.mc.sign} / {evd.mc.sign_ko} {evd.mc.degree_in_sign:.6f}°)"
    )
    lines.append(
        f"10th House Cusp    : {evd.tenth_house_cusp_longitude_deg:.6f}° "
        f"({evd.tenth_house_cusp_sign} / {evd.tenth_house_cusp_sign_ko})"
    )
    if evd.tenth_house_planets:
        p_str = ", ".join(
            f"{p.name} ({p.sign}/{p.sign_ko} {p.degree_in_sign:.6f}°, {p.house}H)"
            for p in evd.tenth_house_planets
        )
    else:
        p_str = "(없음 / 비어 있음)"
    lines.append(f"10th House Planets : {p_str}")
    ruler = evd.tenth_house_ruler
    lines.append(
        f"10th House Ruler   : {ruler.name} "
        f"({ruler.sign} / {ruler.sign_ko} {ruler.degree_in_sign:.6f}°, {ruler.house}H)"
    )

    lines.append(f"MC Aspects (<= {evd.max_orb_deg}°):")
    if evd.mc_aspects:
        for asp in evd.mc_aspects:
            lines.append(
                f"  - mc <-> {asp.other_body:8s} ({asp.other_body_sign}/{asp.other_body_sign_ko}, "
                f"{_fmt_house(asp.other_body_house)}): {ASPECT_LABELS[asp.aspect_name]}, "
                f"dist={asp.angular_distance_deg:.6f}°, orb={asp.orb_deg:.6f}°"
            )
    else:
        lines.append("  - (없음)")

    lines.append(f"10th House Ruler ({ruler.name}) Aspects (<= {evd.max_orb_deg}°):")
    if evd.tenth_house_ruler_aspects:
        for asp in evd.tenth_house_ruler_aspects:
            lines.append(
                f"  - {ruler.name} <-> {asp.other_body:8s} ({asp.other_body_sign}/{asp.other_body_sign_ko}, "
                f"{_fmt_house(asp.other_body_house)}): {ASPECT_LABELS[asp.aspect_name]}, "
                f"dist={asp.angular_distance_deg:.6f}°, orb={asp.orb_deg:.6f}°"
            )
    else:
        lines.append("  - (없음)")

    lines.append("")
    targets_str = ", ".join(
        f"{body} ({'+'.join(reasons)})" for body, reasons in timing.target_bodies
    )
    lines.append(
        f"=== 2. Career Timing Table (Total={len(timing.events)}: "
        f"True SA={counts['true_solar_arc']}, Naibod SA={counts['naibod_solar_arc']}, "
        f"SP Moon={counts['secondary_progressed_moon']}) ==="
    )
    lines.append(f"Career targets     : {targets_str}")
    lines.append(f"Display timezone   : {report.query_tz_name}")
    header = (
        f"{'#':>2s} | {'Tech':9s} | {'Prog':7s} | {'Natal':7s} | {'Aspect':10s} | {'Dir':>4s} | "
        f"{'Reason':12s} | {'Entry':16s} | {'Exact':16s} | {'Exit':16s} | {'Observed Period':35s}"
    )
    lines.append(header)
    lines.append("-" * len(header))
    for idx, ev in enumerate(timing.events, start=1):
        lines.append(
            f"{idx:2d} | {TECHNIQUE_LABELS[ev.technique]:9s} | "
            f"{ev.progressed_body:7s} | {ev.natal_body:7s} | "
            f"{ASPECT_LABELS[ev.aspect_name]:10s} | {ev.directed_angle_deg:4.0f} | "
            f"{'+'.join(ev.selection_reasons):12s} | "
            f"{_fmt_dt(ev.orb_entry_utc, query_tz):16s} | "
            f"{_fmt_dt(ev.exact_utc, query_tz):16s} | "
            f"{_fmt_dt(ev.orb_exit_utc, query_tz):16s} | "
            f"{_fmt_obs(ev, query_tz):35s}"
        )

    lines.append("")
    lines.append("=== 3. True vs Naibod Solar Arc Side-by-Side Comparison ===")
    cmp_header = (
        f"{'Prog':7s} | {'Natal':7s} | {'Aspect':10s} | {'Dir':>4s} | {'Reason':12s} | "
        f"{'True Exact':16s} | {'Naibod Exact':16s} | {'Δ(N-T)':>8s} | "
        f"{'True Observed':35s} | {'Naibod Observed':35s}"
    )
    lines.append(cmp_header)
    lines.append("-" * len(cmp_header))
    for cmp in timing.solar_arc_comparisons:
        t_ex = _fmt_dt(cmp.true_event.exact_utc, query_tz) if cmp.true_event else "-"
        n_ex = _fmt_dt(cmp.naibod_event.exact_utc, query_tz) if cmp.naibod_event else "-"
        diff_str = f"{cmp.exact_diff_days:+7.1f}d" if cmp.exact_diff_days is not None else "-"
        lines.append(
            f"{cmp.progressed_body:7s} | {cmp.natal_body:7s} | "
            f"{ASPECT_LABELS[cmp.aspect_name]:10s} | {cmp.directed_angle_deg:4.0f} | "
            f"{'+'.join(cmp.selection_reasons):12s} | "
            f"{t_ex:16s} | {n_ex:16s} | {diff_str:>8s} | "
            f"{_fmt_obs(cmp.true_event, query_tz):35s} | "
            f"{_fmt_obs(cmp.naibod_event, query_tz):35s}"
        )

    return "\n".join(lines)


def format_event_validation_text(validation: CareerEventValidationResult) -> str:
    """Format CareerEventValidationResult into readable coverage & hit-check tables."""
    query_tz = ZoneInfo(validation.report.query_tz_name)
    lines: list[str] = []

    lines.append("")
    lines.append(
        f"=== 4. Candidate Coverage (Time & Local-Date, Query: "
        f"{validation.report.query_start_date} ~ {validation.report.query_end_date} "
        f"{validation.report.query_tz_name}) ==="
    )
    cov_header = (
        f"{'Tech':9s} | {'Events':>6s} | {'Merged':>6s} | "
        f"{'Time (d)':>10s} | {'Time %':>8s} | {'Local Days':>13s} | {'Date %':>8s}"
    )
    lines.append(cov_header)
    lines.append("-" * len(cov_header))
    for cov in validation.query_coverage:
        days_ratio = f"{cov.covered_local_days}/{cov.total_local_days}"
        lines.append(
            f"{TECHNIQUE_LABELS[cov.technique]:9s} | {cov.raw_event_count:6d} | "
            f"{cov.merged_interval_count:6d} | {cov.covered_days:10.2f} | "
            f"{cov.coverage_percent:7.2f}% | {days_ratio:>13s} | "
            f"{cov.date_coverage_percent:7.2f}%"
        )

    if validation.event_checks:
        lines.append("")
        lines.append(
            f"=== 5. Event Date Validation ({validation.report.query_tz_name} Local Date Overlap) ==="
        )
        ev_header = (
            f"{'Event Date':10s} | {'Tech':9s} | {'Included':8s} | {'Hits':>4s} | "
            f"{'Nearest Exact':16s} | {'Dist (d)':>8s} | {'Time %':>8s} | {'Date %':>8s}"
        )
        lines.append(ev_header)
        lines.append("-" * len(ev_header))
        for ev_eval in validation.event_checks:
            for chk in ev_eval.by_technique:
                exact_str = _fmt_dt(chk.nearest_exact_utc, query_tz)
                dist_str = (
                    f"{chk.nearest_exact_distance_days}d"
                    if chk.nearest_exact_distance_days is not None
                    else "null"
                )
                lines.append(
                    f"{chk.event_date.isoformat():10s} | "
                    f"{TECHNIQUE_LABELS[chk.technique]:9s} | "
                    f"{str(chk.included):8s} | {chk.matching_event_count:4d} | "
                    f"{exact_str:16s} | {dist_str:>8s} | "
                    f"{chk.coverage_percent:7.2f}% | {chk.date_coverage_percent:7.2f}%"
                )

    if validation.control_periods:
        lines.append("")
        lines.append(
            f"=== 6. Control (No-Event) Comparison Periods ({validation.report.query_tz_name}) ==="
        )
        ctrl_header = (
            f"{'Control Period':23s} | {'Tech':9s} | {'Events':>6s} | {'Merged':>6s} | "
            f"{'Time (d)':>10s} | {'Time %':>8s} | {'Local Days':>13s} | {'Date %':>8s}"
        )
        lines.append(ctrl_header)
        lines.append("-" * len(ctrl_header))
        for ctrl in validation.control_periods:
            for cov in ctrl.by_technique:
                days_ratio = f"{cov.covered_local_days}/{cov.total_local_days}"
                lines.append(
                    f"{ctrl.label:23s} | {TECHNIQUE_LABELS[cov.technique]:9s} | "
                    f"{cov.raw_event_count:6d} | {cov.merged_interval_count:6d} | "
                    f"{cov.covered_days:10.2f} | {cov.coverage_percent:7.2f}% | "
                    f"{days_ratio:>13s} | {cov.date_coverage_percent:7.2f}%"
                )

    return "\n".join(lines)


def _parse_control_period_arg(raw: str) -> tuple[str, str]:
    """Parse 'YYYY-MM-DD:YYYY-MM-DD' into (start_date_str, end_date_str)."""
    parts = raw.split(":")
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise ValueError(
            f"비교 기간(--control-period) 형식이 올바르지 않습니다(입력값: {raw!r}). "
            "'YYYY-MM-DD:YYYY-MM-DD' 형식으로 입력해 주세요."
        )
    return parts[0].strip(), parts[1].strip()


def build_arg_parser() -> argparse.ArgumentParser:
    _configure_utf8_streams()
    parser = argparse.ArgumentParser(
        description=(
            "출생정보와 조회 기간을 입력받아 서양 점성술 직업 리포트"
            "(출생 근거 · 직업 시기표 · True/Naibod 비교표)를 출력합니다."
        )
    )
    parser.add_argument(
        "--birth-datetime",
        default=None,
        help="현지 출생일시 (필수, 예: '2000-01-01 12:00' 또는 '2000-01-01T12:00:00')",
    )
    parser.add_argument(
        "--lat",
        type=float,
        required=True,
        help="출생지 위도 (북위 +, 남위 -, 예: 37.5665)",
    )
    parser.add_argument(
        "--lon",
        type=float,
        required=True,
        help="출생지 경도 (동경 +, 서경 -, 예: 126.9780)",
    )
    parser.add_argument(
        "--birth-tz",
        required=True,
        help="출생지 IANA 시간대 (예: Asia/Seoul, America/New_York)",
    )
    parser.add_argument(
        "--start-date",
        required=True,
        help="조회 시작일 YYYY-MM-DD (조회 기준 시간대 기준)",
    )
    parser.add_argument(
        "--end-date",
        required=True,
        help="조회 종료일 YYYY-MM-DD (종료일 하루 전체 포함)",
    )
    parser.add_argument(
        "--query-tz",
        default="Asia/Seoul",
        help="조회·출력 기준 IANA 시간대 (기본값: Asia/Seoul)",
    )
    parser.add_argument(
        "--natal-orb",
        type=float,
        default=3.0,
        help="출생차트 애스펙트 오브 도수 (기본값: 3.0)",
    )
    parser.add_argument(
        "--timing-orb",
        type=float,
        default=0.5,
        help="시기 탐색 애스펙트 오브 도수 (기본값: 0.5)",
    )
    parser.add_argument(
        "--fold",
        type=int,
        choices=(0, 1),
        default=None,
        help="DST 해제 구간처럼 현지 출생시각이 두 순간으로 해석될 때 0(해제 전) 또는 1(해제 후) 선택",
    )
    parser.add_argument(
        "--format",
        dest="output_format",
        choices=("text", "json", "both"),
        default="text",
        help="출력 형식: text(기본값), json, both",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=None,
        help="JSON 리포트를 별도 파일로 저장할 경로 (선택)",
    )
    parser.add_argument(
        "--event-date",
        dest="event_dates",
        action="append",
        default=[],
        help="대조할 과거/가상 발령일 YYYY-MM-DD (조회 기준 시간대, 여러 번 지정 가능)",
    )
    parser.add_argument(
        "--control-period",
        dest="control_periods",
        action="append",
        default=[],
        help="사건 없는 비교 기간 YYYY-MM-DD:YYYY-MM-DD (여러 번 지정 가능)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        # 1. Generate career report strictly from birth info + query window only
        report = generate_career_report(
            birth_datetime_str=args.birth_datetime,
            latitude_deg=args.lat,
            longitude_deg=args.lon,
            birth_tz_name=args.birth_tz,
            start_date=args.start_date,
            end_date=args.end_date,
            query_tz_name=args.query_tz,
            natal_orb_deg=args.natal_orb,
            timing_orb_deg=args.timing_orb,
            fold=args.fold,
        )

        # 2. Optionally validate separate event dates & control periods against that report
        validation: CareerEventValidationResult | None = None
        if args.event_dates or args.control_periods:
            parsed_controls = [_parse_control_period_arg(c) for c in args.control_periods]
            validation = validate_career_events_against_report(
                report=report,
                event_dates=args.event_dates,
                control_periods=parsed_controls,
            )
    except (
        MissingBirthTimeError,
        AmbiguousLocalTimeError,
        PlacidusCalculationError,
        ValueError,
    ) as exc:
        print(f"[입력 확인 필요] {exc}", file=sys.stderr)
        return 2

    payload = report.to_dict()
    if validation is not None:
        payload["event_validation"] = validation.to_dict()

    json_text = json.dumps(payload, ensure_ascii=False, indent=2)

    if args.json_out is not None:
        args.json_out.write_text(json_text, encoding="utf-8")

    text_output = format_career_report_text(report)
    if validation is not None:
        text_output = text_output + "\n" + format_event_validation_text(validation)

    if args.output_format == "text":
        print(text_output)
    elif args.output_format == "json":
        print(json_text)
    else:
        print(text_output)
        print()
        print("=== JSON Report ===")
        print(json_text)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
