"""CLI tool to render an A5 circular natal chart (SVG) from NatalReadingTable."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from ecliptic_calculator import (
    AmbiguousLocalTimeError,
    MissingBirthTimeError,
    PlacidusCalculationError,
    build_natal_reading_table,
    calculate_natal_chart,
    parse_birth_datetime_strict,
)
from natal_chart_wheel import write_natal_chart_svg

SEOUL_EXAMPLE_BIRTH = "2000-01-01 12:00"
SEOUL_EXAMPLE_LAT = 37.5665
SEOUL_EXAMPLE_LON = 126.9780
SEOUL_EXAMPLE_TZ = "Asia/Seoul"


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "A5 원형 출생차트(SVG) 생성 도구: 기존 판독표(NatalReadingTable)의 "
            "천체 황경, Placidus 커스프, ASC·MC를 원형 차트로 출력합니다."
        )
    )
    parser.add_argument(
        "--seoul-example",
        action="store_true",
        help="서울 예제(2000-01-01 12:00 Asia/Seoul, 37.5665°N, 126.9780°E) 입력 사용",
    )
    parser.add_argument("--birth-datetime", default=None, help="현지 출생일시 (예: '2000-01-01 12:00')")
    parser.add_argument("--lat", type=float, default=None, help="출생지 위도 (북위 +, 남위 -)")
    parser.add_argument("--lon", type=float, default=None, help="출생지 경도 (동경 +, 서경 -)")
    parser.add_argument("--birth-tz", default=None, help="출생지 IANA 시간대 (예: Asia/Seoul)")
    parser.add_argument("--natal-orb", type=float, default=3.0, help="출생 애스펙트 오브 도수 (기본값: 3.0)")
    parser.add_argument("--fold", type=int, choices=(0, 1), default=None, help="DST 모호 시각 fold")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("reports/natal_chart.svg"),
        help="출력 SVG 파일 경로 (기본값: reports/natal_chart.svg)",
    )
    parser.add_argument("--title", default=None, help="차트 제목 (선택)")
    parser.add_argument(
        "--min-label-sep",
        type=float,
        default=13.0,
        help="천체 라벨 최소 각도 간격(도, 기본값: 13.0)",
    )
    parser.add_argument("--no-aspects", action="store_true", help="내부 애스펙트 선 숨기기")
    parser.add_argument("--no-sidebar", action="store_true", help="우측 판독표 패널 숨기기")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.seoul_example:
        birth_str = SEOUL_EXAMPLE_BIRTH
        lat = SEOUL_EXAMPLE_LAT
        lon = SEOUL_EXAMPLE_LON
        birth_tz = SEOUL_EXAMPLE_TZ
        title = args.title or "Seoul Example Natal Chart (2000-01-01 12:00 Asia/Seoul)"
    else:
        birth_str = args.birth_datetime
        lat = args.lat
        lon = args.lon
        birth_tz = args.birth_tz
        title = args.title

    try:
        if lat is None or lon is None or not birth_tz:
            raise ValueError(
                "--seoul-example을 지정하거나 --birth-datetime, --lat, --lon, --birth-tz를 모두 입력해 주세요."
            )
        birth_local = parse_birth_datetime_strict(
            birth_datetime_str=birth_str,
            birth_tz_name=birth_tz,
            fold=args.fold,
        )
        natal = calculate_natal_chart(
            local_dt=birth_local,
            latitude_deg=lat,
            longitude_deg=lon,
            tz_name=birth_tz,
        )
        table = build_natal_reading_table(natal_chart=natal, max_orb_deg=args.natal_orb)
        layout = write_natal_chart_svg(
            reading_table=table,
            output_path=args.output,
            title=title,
            min_label_separation_deg=args.min_label_sep,
            show_aspects=not args.no_aspects,
            include_sidebar=not args.no_sidebar,
        )
    except (
        MissingBirthTimeError,
        AmbiguousLocalTimeError,
        PlacidusCalculationError,
        ValueError,
    ) as exc:
        print(f"[입력 확인 필요] {exc}", file=sys.stderr)
        return 2

    print("=== A5 Circular Natal Chart Generated ===")
    print(f"Output SVG         : {args.output}")
    print(f"ASC                : {layout.asc.longitude_deg:.6f}° ({layout.asc.sign_ko} {layout.asc.degree_in_sign:.4f}°, wheel={layout.asc.wheel_angle_deg:.2f}°)")
    print(f"MC                 : {layout.mc.longitude_deg:.6f}° ({layout.mc.sign_ko} {layout.mc.degree_in_sign:.4f}°, wheel={layout.mc.wheel_angle_deg:.2f}°)")
    print(
        f"Label Spacing      : min_sep={layout.min_pairwise_label_separation_deg:.2f}° "
        f"(target >= {layout.min_label_separation_target_deg:.1f}°), "
        f"min_dist={layout.min_pairwise_label_distance_px:.1f}px, "
        f"max_shift={layout.max_label_shift_deg:.2f}°"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
