"""B4 birth-time sensitivity comparison and calculation limitation helpers.

Reuses the existing western_astrology calculation engine (``generate_career_report``,
``_shortest_angular_diff_deg``, ``_merge_utc_intervals``) and local calendar date
conversion (``profection_comparison._utc_intervals_to_local_date_set``) without
modifying core baseline files.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from ecliptic_calculator import (
    TIMELINE_TECHNIQUES,
    CareerReportResult,
    PlacidusCalculationError,
    _longitude_to_sign,
    _merge_utc_intervals,
    _shortest_angular_diff_deg,
    generate_career_report,
)
from profection_comparison import _utc_intervals_to_local_date_set

ALLOWED_TIME_OFFSET_MINUTES: tuple[int, ...] = (0, 5, 15, 30, 60)

SENSITIVITY_DISCLAIMER_KO = (
    "표시된 세 시각의 계산 결과를 비교합니다. "
    "그 사이의 모든 시각에 대한 결과 범위를 구한 것은 아닙니다."
)

MISSING_BIRTH_TIME_GUIDANCE_KO = (
    "출생시각을 확인하면 원형 차트와 승진·보직 참고 타임라인을 계산할 수 있습니다."
)

NO_EXACT_IN_QUERY_KO = "조회 기간 내 정확각 없음"

OMITTED_PLACIDUS_SCOPE_KO = (
    "Placidus 12하우스 커스프 · 원형 출생차트 · 10하우스 근거(10하우스 천체·전통 주인) · 승진·보직 후보 타임라인"
)

PLACIDUS_ACTION_GUIDANCE_KO = (
    "출생 장소(위도·경도)와 출생시각을 다시 확인해 주세요. "
    "현재 버전에서는 하우스 체계 자동 전환을 지원하지 않습니다."
)


def format_utc_offset(dt: datetime) -> str:
    """Format an aware datetime's UTC offset as ``UTC±HH:MM``."""
    offset = dt.utcoffset()
    if offset is None:
        return "UTC+00:00"
    total_minutes = int(round(offset.total_seconds() / 60.0))
    sign = "+" if total_minutes >= 0 else "-"
    abs_minutes = abs(total_minutes)
    hours, minutes = divmod(abs_minutes, 60)
    return f"UTC{sign}{hours:02d}:{minutes:02d}"


def format_local_datetime_display(dt: datetime) -> str:
    """Format an aware local datetime without dropping non-zero seconds."""
    if dt.second != 0:
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    return dt.strftime("%Y-%m-%d %H:%M")


def signed_circular_diff_deg(target_deg: float, base_deg: float) -> float:
    """Signed shortest circular angular difference ``target - base`` in ``[-180, 180)``."""
    return _shortest_angular_diff_deg(target_deg, base_deg)


def summarize_calculation_limitation(exc: Exception) -> dict[str, str]:
    """Build a sanitized, user-facing calculation limitation notice without echoing raw inputs."""
    raw = str(exc)
    raw_lower = raw.lower()

    if isinstance(exc, PlacidusCalculationError):
        if (
            "polar" in raw_lower
            or "circumpolar" in raw_lower
            or "semi-arcs" in raw_lower
            or "undefined at latitude" in raw_lower
        ):
            return {
                "code": "placidus_polar_undefined",
                "title": "Placidus 하우스 계산 제한 (극권 위도)",
                "reason": (
                    "현재 엔진은 극권(|위도| ≥ 약 66.56°) 등 주간·야간 반호가 정의되지 않는 "
                    "고위도에서 Placidus 하우스 계산을 지원하지 않습니다."
                ),
                "omitted_scope": OMITTED_PLACIDUS_SCOPE_KO,
                "action_guidance": PLACIDUS_ACTION_GUIDANCE_KO,
            }
        return {
            "code": "placidus_non_convergence",
            "title": "Placidus 하우스 수치 계산 제한",
            "reason": (
                "현재 엔진의 Placidus 하우스 수치 계산이 수렴하지 않아 "
                "하우스 커스프와 직업 근거를 산출할 수 없습니다."
            ),
            "omitted_scope": OMITTED_PLACIDUS_SCOPE_KO,
            "action_guidance": PLACIDUS_ACTION_GUIDANCE_KO,
        }

    if "ephemeris" in raw_lower or "de440" in raw_lower or "1849" in raw or "2150" in raw or "천체력" in raw:
        return {
            "code": "ephemeris_range_limitation",
            "title": "천체력 지원 범위 제한",
            "reason": (
                "계산에 필요한 시점이 현재 천체력(de440s.bsp) 지원 범위를 벗어나 "
                "결과를 산출할 수 없습니다."
            ),
            "omitted_scope": OMITTED_PLACIDUS_SCOPE_KO,
            "action_guidance": "출생일시와 조회 기간이 천체력 지원 범위 안에 있는지 확인해 주세요.",
        }

    return {
        "code": "calculation_unavailable",
        "title": "계산 제한 안내",
        "reason": "현재 엔진에서 해당 조건의 출생차트 및 타임라인을 계산할 수 없습니다.",
        "omitted_scope": OMITTED_PLACIDUS_SCOPE_KO,
        "action_guidance": PLACIDUS_ACTION_GUIDANCE_KO,
    }


def dates_to_compact_spans(sorted_dates: Sequence[date]) -> list[str]:
    """Compress sorted calendar dates into compact inclusive ``YYYY-MM-DD`` or ``start~end`` spans."""
    if not sorted_dates:
        return []
    spans: list[str] = []
    span_start = sorted_dates[0]
    span_end = sorted_dates[0]
    for cur in sorted_dates[1:]:
        if cur == span_end + timedelta(days=1):
            span_end = cur
        else:
            spans.append(
                span_start.isoformat()
                if span_start == span_end
                else f"{span_start.isoformat()}~{span_end.isoformat()}"
            )
            span_start = cur
            span_end = cur
    spans.append(
        span_start.isoformat()
        if span_start == span_end
        else f"{span_start.isoformat()}~{span_end.isoformat()}"
    )
    return spans


def extract_technique_local_date_sets(report: CareerReportResult) -> dict[str, set[date]]:
    """Convert each technique's career candidate intervals into deduplicated ``query_tz`` date sets.

    Reuses ``_merge_utc_intervals`` and ``profection_comparison._utc_intervals_to_local_date_set``.
    """
    query_tz = ZoneInfo(report.query_tz_name)
    by_tech: dict[str, set[date]] = {}
    for tech in TIMELINE_TECHNIQUES:
        raw_intervals = [
            (ev.observed_start_utc, ev.observed_end_utc)
            for ev in report.career_timing.events
            if ev.technique == tech
        ]
        merged = _merge_utc_intervals(raw_intervals)
        by_tech[tech] = _utc_intervals_to_local_date_set(
            merged_utc_intervals=merged,
            query_tz=query_tz,
            window_start=report.query_start_date,
            window_end=report.query_end_date,
        )
    return by_tech


def compare_local_date_sets(base_dates: set[date], variant_dates: set[date]) -> dict[str, Any]:
    """Compare deduplicated local candidate date sets against the center (input) baseline."""
    common = sorted(base_dates & variant_dates)
    added = sorted(variant_dates - base_dates)
    dropped = sorted(base_dates - variant_dates)
    return {
        "candidate_days": len(variant_dates),
        "common_days": len(common),
        "added_days": len(added),
        "dropped_days": len(dropped),
        "added_spans": dates_to_compact_spans(added),
        "dropped_spans": dates_to_compact_spans(dropped),
    }


def _summarize_column_from_report(
    *,
    key: str,
    label: str,
    actual_delta_minutes: int,
    shifted_local: datetime,
    shifted_utc: datetime,
    report: CareerReportResult,
    center_report: CareerReportResult,
    center_date_sets: dict[str, set[date]],
) -> dict[str, Any]:
    """Build structured comparison metrics for one successfully calculated column."""
    query_tz = ZoneInfo(report.query_tz_name)
    center_asc = center_report.natal_chart.asc_longitude_deg
    center_mc = center_report.natal_chart.mc_longitude_deg
    center_cusp10 = center_report.natal_chart.cusps[9]
    center_asc_sign = _longitude_to_sign(center_asc)[0]
    center_mc_sign = center_report.career_evidence.mc.sign
    center_10h_names = [p.name for p in center_report.career_evidence.tenth_house_planets]
    center_ruler_name = center_report.career_evidence.tenth_house_ruler.name

    asc_lon = report.natal_chart.asc_longitude_deg
    asc_sign_en, asc_sign_ko, asc_deg_in = _longitude_to_sign(asc_lon)
    mc_ev = report.career_evidence.mc
    cusp10_lon = report.natal_chart.cusps[9]
    cusp10_en, cusp10_ko, cusp10_deg_in = _longitude_to_sign(cusp10_lon)

    tenth_planets = [
        {
            "name": p.name,
            "longitude_deg": p.longitude_deg,
            "sign": p.sign,
            "sign_ko": p.sign_ko,
            "degree_in_sign": p.degree_in_sign,
            "house": p.house,
        }
        for p in report.career_evidence.tenth_house_planets
    ]
    ruler = report.career_evidence.tenth_house_ruler
    ruler_dict = {
        "name": ruler.name,
        "longitude_deg": ruler.longitude_deg,
        "sign": ruler.sign,
        "sign_ko": ruler.sign_ko,
        "degree_in_sign": ruler.degree_in_sign,
        "house": ruler.house,
    }

    variant_date_sets = extract_technique_local_date_sets(report)
    techniques_payload: dict[str, dict[str, Any]] = {}
    for tech in TIMELINE_TECHNIQUES:
        diff_info = compare_local_date_sets(center_date_sets[tech], variant_date_sets[tech])
        tech_events = []
        for ev in report.career_timing.events:
            if ev.technique != tech:
                continue
            entry_qtz = ev.orb_entry_utc.astimezone(query_tz) if ev.orb_entry_utc is not None else None
            exact_qtz = ev.exact_utc.astimezone(query_tz) if ev.exact_utc is not None else None
            exit_qtz = ev.orb_exit_utc.astimezone(query_tz) if ev.orb_exit_utc is not None else None
            obs_s_qtz = ev.observed_start_utc.astimezone(query_tz)
            obs_e_qtz = ev.observed_end_utc.astimezone(query_tz)
            tech_events.append(
                {
                    "progressed_body": ev.progressed_body,
                    "natal_body": ev.natal_body,
                    "aspect_name": ev.aspect_name,
                    "directed_angle_deg": ev.directed_angle_deg,
                    "selection_reasons": list(ev.selection_reasons),
                    "orb_entry_query_tz": entry_qtz.isoformat() if entry_qtz is not None else None,
                    "orb_entry_display": (
                        entry_qtz.strftime("%Y-%m-%d %H:%M") if entry_qtz is not None else None
                    ),
                    "exact_query_tz": exact_qtz.isoformat() if exact_qtz is not None else None,
                    "exact_status_text": (
                        exact_qtz.strftime("%Y-%m-%d %H:%M")
                        if exact_qtz is not None
                        else NO_EXACT_IN_QUERY_KO
                    ),
                    "has_exact_in_query": exact_qtz is not None,
                    "orb_exit_query_tz": exit_qtz.isoformat() if exit_qtz is not None else None,
                    "orb_exit_display": (
                        exit_qtz.strftime("%Y-%m-%d %H:%M") if exit_qtz is not None else None
                    ),
                    "observed_start_display": obs_s_qtz.strftime("%Y-%m-%d %H:%M"),
                    "observed_end_display": obs_e_qtz.strftime("%Y-%m-%d %H:%M"),
                    "clipped_start": ev.orb_entry_utc is None,
                    "clipped_end": ev.orb_exit_utc is None,
                }
            )
        techniques_payload[tech] = {
            "status": "ok",
            "event_count": len(tech_events),
            **diff_info,
            "events": tech_events,
        }

    return {
        "key": key,
        "label": label,
        "status": "ok",
        "limitation": None,
        "actual_delta_minutes": actual_delta_minutes,
        "local_datetime_iso": shifted_local.isoformat(),
        "local_datetime_display": format_local_datetime_display(shifted_local),
        "utc_offset": format_utc_offset(shifted_local),
        "utc_datetime_iso": shifted_utc.isoformat(),
        "asc": {
            "longitude_deg": asc_lon,
            "sign": asc_sign_en,
            "sign_ko": asc_sign_ko,
            "degree_in_sign": asc_deg_in,
            "delta_from_center_deg": (
                0.0 if key == "center" else signed_circular_diff_deg(asc_lon, center_asc)
            ),
        },
        "mc": {
            "longitude_deg": mc_ev.longitude_deg,
            "sign": mc_ev.sign,
            "sign_ko": mc_ev.sign_ko,
            "degree_in_sign": mc_ev.degree_in_sign,
            "delta_from_center_deg": (
                0.0
                if key == "center"
                else signed_circular_diff_deg(mc_ev.longitude_deg, center_mc)
            ),
        },
        "tenth_house_cusp": {
            "longitude_deg": cusp10_lon,
            "sign": cusp10_en,
            "sign_ko": cusp10_ko,
            "degree_in_sign": cusp10_deg_in,
            "delta_from_center_deg": (
                0.0 if key == "center" else signed_circular_diff_deg(cusp10_lon, center_cusp10)
            ),
        },
        "tenth_house_planets": tenth_planets,
        "tenth_house_ruler": ruler_dict,
        "total_events": len(report.career_timing.events),
        "changes_vs_center": {
            "asc_sign_changed": asc_sign_en != center_asc_sign,
            "mc_sign_changed": mc_ev.sign != center_mc_sign,
            "tenth_house_planets_changed": [p["name"] for p in tenth_planets] != center_10h_names,
            "tenth_house_ruler_changed": ruler.name != center_ruler_name,
        },
        "techniques": techniques_payload,
    }


def _unavailable_column(
    *,
    key: str,
    label: str,
    actual_delta_minutes: int,
    shifted_local: datetime,
    shifted_utc: datetime,
    exc: Exception,
) -> dict[str, Any]:
    """Build a structured ``unavailable`` column without ever reporting 0 candidate days."""
    limitation = summarize_calculation_limitation(exc)
    return {
        "key": key,
        "label": label,
        "status": "unavailable",
        "limitation": limitation,
        "actual_delta_minutes": actual_delta_minutes,
        "local_datetime_iso": shifted_local.isoformat(),
        "local_datetime_display": format_local_datetime_display(shifted_local),
        "utc_offset": format_utc_offset(shifted_local),
        "utc_datetime_iso": shifted_utc.isoformat(),
        "asc": None,
        "mc": None,
        "tenth_house_cusp": None,
        "tenth_house_planets": None,
        "tenth_house_ruler": None,
        "total_events": None,
        "changes_vs_center": None,
        "techniques": {
            tech: {
                "status": "unavailable",
                "event_count": None,
                "candidate_days": None,
                "common_days": None,
                "added_days": None,
                "dropped_days": None,
                "added_spans": None,
                "dropped_spans": None,
                "events": None,
            }
            for tech in TIMELINE_TECHNIQUES
        },
    }


def build_birth_time_sensitivity(
    center_report: CareerReportResult,
    offset_minutes: int,
    *,
    report_builder: Callable[..., CareerReportResult] = generate_career_report,
) -> dict[str, Any]:
    """Compare early (-N min), center (input), and late (+N min) birth times.

    - Reuses ``center_report`` directly (never duplicates the center calculation).
    - Shifts the confirmed UTC birth instant by exact elapsed minutes and converts
      back to ``birth_tz_name`` so midnight and DST transitions preserve exact
      local date, wall clock, UTC offset, and elapsed minutes.
    - If early or late hits a calculation limitation (e.g., ``PlacidusCalculationError``),
      that column is marked ``unavailable`` and is never counted as 0 candidate days.
    """
    if offset_minutes not in ALLOWED_TIME_OFFSET_MINUTES or offset_minutes == 0:
        raise ValueError(
            "출생시각 오차 비교는 ±5분, ±15분, ±30분, ±60분 중에서 지정해 주세요."
        )

    birth_tz = ZoneInfo(center_report.birth_tz_name)
    center_utc = center_report.natal_chart.utc_datetime.astimezone(timezone.utc)
    center_local = center_utc.astimezone(birth_tz)
    center_date_sets = extract_technique_local_date_sets(center_report)

    specs = (
        ("early", f"이른 경우 (-{offset_minutes}분)", -offset_minutes),
        ("center", "입력 시각 (기준)", 0),
        ("late", f"늦은 경우 (+{offset_minutes}분)", offset_minutes),
    )

    columns: list[dict[str, Any]] = []
    for key, label, delta_min in specs:
        if key == "center":
            columns.append(
                _summarize_column_from_report(
                    key=key,
                    label=label,
                    actual_delta_minutes=0,
                    shifted_local=center_local,
                    shifted_utc=center_utc,
                    report=center_report,
                    center_report=center_report,
                    center_date_sets=center_date_sets,
                )
            )
            continue

        shifted_utc = center_utc + timedelta(minutes=delta_min)
        shifted_local = shifted_utc.astimezone(birth_tz)
        try:
            variant_report = report_builder(
                birth_datetime_str=shifted_local.isoformat(),
                latitude_deg=center_report.natal_chart.latitude_deg,
                longitude_deg=center_report.natal_chart.longitude_deg,
                birth_tz_name=center_report.birth_tz_name,
                start_date=center_report.query_start_date,
                end_date=center_report.query_end_date,
                query_tz_name=center_report.query_tz_name,
                natal_orb_deg=center_report.natal_orb_deg,
                timing_orb_deg=center_report.timing_orb_deg,
                ephemeris_file=center_report.career_evidence.ephemeris_file,
            )
        except (PlacidusCalculationError, ValueError) as exc:
            columns.append(
                _unavailable_column(
                    key=key,
                    label=label,
                    actual_delta_minutes=delta_min,
                    shifted_local=shifted_local,
                    shifted_utc=shifted_utc,
                    exc=exc,
                )
            )
        else:
            columns.append(
                _summarize_column_from_report(
                    key=key,
                    label=label,
                    actual_delta_minutes=delta_min,
                    shifted_local=shifted_local,
                    shifted_utc=shifted_utc,
                    report=variant_report,
                    center_report=center_report,
                    center_date_sets=center_date_sets,
                )
            )

    available_variants = [c for c in columns if c["key"] != "center" and c["status"] == "ok"]
    unavailable_keys = [c["key"] for c in columns if c["status"] != "ok"]

    total_query_days = (center_report.query_end_date - center_report.query_start_date).days + 1
    return {
        "enabled": True,
        "offset_minutes": offset_minutes,
        "disclaimer": SENSITIVITY_DISCLAIMER_KO,
        "birth_timezone": center_report.birth_tz_name,
        "query_timezone": center_report.query_tz_name,
        "query_start_date": center_report.query_start_date.isoformat(),
        "query_end_date": center_report.query_end_date.isoformat(),
        "total_query_days": total_query_days,
        "has_unavailable_column": len(unavailable_keys) > 0,
        "unavailable_columns": unavailable_keys,
        "change_highlights": {
            "asc_sign_changed": any(
                c["changes_vs_center"]["asc_sign_changed"] for c in available_variants
            ),
            "mc_sign_changed": any(
                c["changes_vs_center"]["mc_sign_changed"] for c in available_variants
            ),
            "tenth_house_planets_changed": any(
                c["changes_vs_center"]["tenth_house_planets_changed"] for c in available_variants
            ),
            "tenth_house_ruler_changed": any(
                c["changes_vs_center"]["tenth_house_ruler_changed"] for c in available_variants
            ),
            "candidate_dates_changed": any(
                c["techniques"][t]["added_days"] > 0 or c["techniques"][t]["dropped_days"] > 0
                for c in available_variants
                for t in TIMELINE_TECHNIQUES
            ),
        },
        "columns": columns,
    }
