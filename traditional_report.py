"""CLI tool for the C3 Traditional (Hellenistic) astrology calculation module.

Runs independently of ``career_report.py`` (the Placidus regression baseline)
and outputs:
  1. Whole Sign career & income evidence (2nd, 10th, 11th places + meridian MC)
  2. Day/Night sect & Hellenistic Lots (Fortune, Spirit)
  3. ASC-based Annual Profection (optional when --query-date / --query-datetime is provided)
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from ecliptic_calculator import (
    AmbiguousLocalTimeError,
    MissingBirthTimeError,
    PlacidusCalculationError,
)
from traditional_astrology import (
    TraditionalReportResult,
    WholeSignPointPlacement,
    generate_traditional_report,
)


def _fmt_point(pt: WholeSignPointPlacement | None) -> str:
    if pt is None:
        return "null"
    return (
        f"{pt.longitude_deg:.6f}° "
        f"({pt.sign} / {pt.sign_ko} {pt.degree_in_sign:.6f}°, Whole Sign {pt.whole_sign_house}H)"
    )


def format_traditional_report_text(report: TraditionalReportResult) -> str:
    """Format a TraditionalReportResult into a readable text report."""
    ws = report.whole_sign
    lots = report.lots
    prof = report.annual_profection

    lines: list[str] = []
    lines.append("=== Traditional (Hellenistic) Astrology Report [C3 Experimental] ===")
    lines.append(
        f"Birth local time   : {report.natal_chart.local_datetime.isoformat()} "
        f"(birth_tz={report.birth_tz_name})"
    )
    lines.append(f"Birth UTC time     : {report.natal_chart.utc_datetime.isoformat()}")
    lines.append(
        f"Birth location     : lat {report.natal_chart.latitude_deg:.6f}°, "
        f"lon {report.natal_chart.longitude_deg:.6f}°"
    )
    lines.append(
        f"Ephemeris / System : {report.natal_chart.ephemeris_path.name} | "
        f"house_system={ws.house_system}, rulership={ws.rulership_system}"
    )
    lines.append("")

    lines.append(f"=== 1. Whole Sign Career & Income Evidence (2H · 10H · 11H) ===")
    lines.append(f"Rule ID            : {ws.rule_id}")
    lines.append(f"Literature Ref     : {ws.literature_reference}")
    lines.append(f"ASC (1st Place)    : {_fmt_point(ws.asc)}")
    lines.append(
        f"Meridian MC        : {_fmt_point(ws.mc)} "
        f"(matches Whole Sign 10H={ws.mc_matches_tenth_place})"
    )
    for pl in ws.places:
        occ_str = (
            ", ".join(
                f"{p.name} ({p.sign}/{p.sign_ko} {p.degree_in_sign:.4f}°)"
                for p in pl.occupants
            )
            if pl.occupants
            else "(없음 / 비어 있음)"
        )
        lines.append(
            f"  - Whole Sign {pl.house_number:2d}H : {pl.sign} / {pl.sign_ko} | "
            f"재실 천체: {occ_str}"
        )
        lines.append(
            f"    전통 주인      : {pl.traditional_ruler_name} -> {_fmt_point(pl.traditional_ruler)}"
        )

    lines.append("")
    lines.append("=== 2. Day/Night Sect & Hellenistic Lots (Fortune · Spirit) ===")
    lines.append(f"Rule ID            : {lots.rule_id}")
    lines.append(f"Literature Ref     : {lots.literature_reference}")
    lines.append(
        f"Observer / Alt     : {lots.observer_model}, elevation={lots.elevation_m}m, "
        f"refraction={lots.refraction_applied}, solar_center={lots.solar_center_used}"
    )
    lines.append(
        f"Sun Altitude / Sect: {lots.sun_unrefracted_altitude_deg:+.6f}° -> sect={lots.sect} "
        f"(numerical tolerance=±{lots.altitude_tolerance_deg:g}°)"
    )
    if lots.uncertainty_check is not None:
        uc = lots.uncertainty_check
        lines.append(
            f"Uncertainty Check  : ±{uc.uncertainty_minutes:g}m | "
            f"alt(-)= {uc.altitude_at_minus_deg:+.6f}° ({uc.sect_at_minus}), "
            f"alt(+)= {uc.altitude_at_plus_deg:+.6f}° ({uc.sect_at_plus}), "
            f"crosses_boundary={uc.crosses_day_night_boundary}"
        )
    if lots.sect == "indeterminate":
        lines.append(f"Lot of Fortune     : null")
        lines.append(f"Lot of Spirit      : null")
        lines.append(f"Reason             : {lots.indeterminate_reason}")
    else:
        lines.append(f"Formula            : {lots.formula_used}")
        lines.append(f"Lot of Fortune     : {_fmt_point(lots.fortune)}")
        lines.append(f"Lot of Spirit      : {_fmt_point(lots.spirit)}")

    if prof is not None:
        lines.append("")
        lines.append("=== 3. Annual Profection (ASC-based, Brennan Birthday Rule) ===")
        lines.append(f"Rule ID            : {prof.rule_id}")
        lines.append(f"Literature Ref     : {prof.literature_reference}")
        lines.append(f"Alternative Note   : {prof.alternative_literature_note}")
        lines.append(f"Boundary Rule      : {prof.boundary_rule} (tz={prof.birth_tz_name})")
        for idx, decision in enumerate(prof.project_boundary_decisions, start=1):
            lines.append(f"Project Decision {idx} : {decision}")
        lines.append(
            f"Query Date (Local) : {prof.query_local_date.isoformat()} "
            f"(Completed Age={prof.completed_age})"
        )
        lines.append(
            f"Active Place       : Whole Sign {prof.active_house}H "
            f"({prof.active_sign} / {prof.active_sign_ko})"
        )
        lines.append(
            f"Lord of the Year   : {prof.lord_of_year_name} -> {_fmt_point(prof.lord_of_year)}"
        )
        lines.append(
            f"Active Period      : {prof.period_notation} "
            f"(start_inclusive={prof.period_start_inclusive}, end_inclusive={prof.period_end_inclusive})"
        )

    return "\n".join(lines)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "C3 전통 점성술 계산 모듈: Whole Sign 2·10·11번째 장소, "
            "주야 섹트 및 포르투나·스피릿, 연간 프로펙션을 계산합니다."
        )
    )
    parser.add_argument(
        "--birth-datetime",
        default=None,
        help="현지 출생일시 (필수, 예: '1935-11-19 10:30')",
    )
    parser.add_argument("--lat", type=float, required=True, help="출생지 위도 (북위 +, 남위 -)")
    parser.add_argument("--lon", type=float, required=True, help="출생지 경도 (동경 +, 서경 -)")
    parser.add_argument(
        "--birth-tz",
        required=True,
        help="출생지 IANA 시간대 (예: America/New_York, Asia/Seoul)",
    )
    parser.add_argument(
        "--query-date",
        default=None,
        help="연간 프로펙션 조회 날짜 또는 ISO 일시 (예: '1981-04-01' 또는 '1980-11-19T05:00:00Z')",
    )
    parser.add_argument(
        "--query-tz",
        default=None,
        help="오프셋이 없는 조회 일시를 해석할 IANA 시간대 (기본값: --birth-tz)",
    )
    parser.add_argument(
        "--elevation-m",
        type=float,
        default=0.0,
        help="태양 무굴절 고도 계산용 관측점 표고(m, WGS84 기본값: 0.0)",
    )
    parser.add_argument(
        "--time-uncertainty-minutes",
        type=float,
        default=None,
        help="확인된 출생시각 오차 범위(±분, 선택). 지정 시 주야 경계 교차 여부를 보고",
    )
    parser.add_argument(
        "--fold",
        type=int,
        choices=(0, 1),
        default=None,
        help="DST 해제 구간 모호 출생시각의 fold (0 또는 1)",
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
        help="JSON 결과를 별도 파일로 저장할 경로 (선택)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        report = generate_traditional_report(
            birth_datetime_str=args.birth_datetime,
            latitude_deg=args.lat,
            longitude_deg=args.lon,
            birth_tz_name=args.birth_tz,
            query_date_or_dt=args.query_date,
            query_tz_name=args.query_tz,
            elevation_m=args.elevation_m,
            time_uncertainty_minutes=args.time_uncertainty_minutes,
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

    payload = report.to_dict()
    json_text = json.dumps(payload, ensure_ascii=False, indent=2)

    if args.json_out is not None:
        args.json_out.write_text(json_text, encoding="utf-8")

    text_output = format_traditional_report_text(report)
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
