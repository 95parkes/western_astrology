"""Local Web UI (http.server) connecting compact birth input, result-first
career reference timeline (desktop horizontal + mobile monthly list),
birth-time sensitivity comparison, zoomable A5 SVG natal chart + plain-text
reading table, calculation evidence, and full CLI-compatible JSON export.

Design & privacy constraints:
- Uses only Python standard library (http.server, json, urllib, etc.) + existing
  project modules (ecliptic_calculator, natal_chart_wheel, birth_time_sensitivity).
- Binds strictly to 127.0.0.1.
- Accepts birth data only via HTTP POST JSON body (never in URL query strings)
  and suppresses birth parameters/bodies from server logs and error messages.
- Preserves existing career_report.py / ecliptic_calculator.py untouched; JSON
  downloads reuse CareerReportResult.to_dict() verbatim regardless of UI toggles.
- Annual Profections are intentionally excluded from this default screen.
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import sys
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from birth_time_sensitivity import (
    ALLOWED_TIME_OFFSET_MINUTES,
    MISSING_BIRTH_TIME_GUIDANCE_KO,
    build_birth_time_sensitivity,
    summarize_calculation_limitation,
)
from ecliptic_calculator import (
    AmbiguousLocalTimeError,
    CareerReportResult,
    MissingBirthTimeError,
    PlacidusCalculationError,
    TIMELINE_TECHNIQUES,
    _coerce_calendar_date,
    build_natal_reading_table,
    generate_career_report,
    parse_birth_datetime_strict,
    validate_career_events_against_report,
)
from natal_chart_wheel import render_natal_chart_svg
from web_ui_template import INDEX_HTML

TECHNIQUE_LABELS_KO = {
    "true_solar_arc": "True Solar Arc",
    "naibod_solar_arc": "Naibod Solar Arc",
    "secondary_progressed_moon": "이차 진행 달 (SP Moon)",
}

ASPECT_LABELS_KO = {
    "conjunction": "합 (0°)",
    "sextile": "육각 (60°)",
    "square": "사각 (90°)",
    "trine": "삼각 (120°)",
    "opposition": "충 (180°)",
}


class WebValidationError(ValueError):
    """Structured input validation or calculation limitation error for UI fields."""

    def __init__(
        self,
        field_errors: dict[str, str],
        message: str | None = None,
        *,
        limitation: dict[str, str] | None = None,
        status_code: int = HTTPStatus.BAD_REQUEST,
    ) -> None:
        self.field_errors = field_errors
        self.limitation = limitation
        self.status_code = int(status_code)
        summary = message or next(iter(field_errors.values()), "입력값을 확인해 주세요.")
        super().__init__(summary)


def _evaluate_job_change_event(
    raw: Any,
    report: CareerReportResult | None = None,
) -> dict[str, Any] | None:
    """Apply D1 external job-change criteria and optionally compare with calculated timing."""
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise WebValidationError({"job_change": "이직 사례 형식이 올바르지 않습니다."})

    def text(key: str) -> str:
        value = str(raw.get(key, "") or "").strip()
        return value if value else "미확인"

    event_type = text("event_type")
    relation = text("company_relation")
    previous_company = text("previous_company")
    new_company = text("new_company")
    precision = text("date_precision")
    timezone_name = text("timezone")
    source_url = text("source_url")

    actual_raw = str(raw.get("actual_start_date", "") or "").strip()
    effective_raw = str(raw.get("effective_start_date", "") or "").strip()

    actual_date: date | None = None
    effective_date: date | None = None
    field_errors: dict[str, str] = {}

    if actual_raw:
        try:
            actual_date = _coerce_calendar_date(actual_raw, "job_change.actual_start_date")
        except ValueError as exc:
            field_errors["job_change.actual_start_date"] = str(exc)
    if effective_raw:
        try:
            effective_date = _coerce_calendar_date(effective_raw, "job_change.effective_start_date")
        except ValueError as exc:
            field_errors["job_change.effective_start_date"] = str(exc)

    if event_type not in ("외부 회사 이직", "동일 회사 내부 승진·보직 이동", "계열사 전적",
                          "합병에 따른 소속 변경", "퇴직 후 첫 취업", "기타"):
        field_errors["job_change.event_type"] = "유효한 이직 사건 유형을 선택해 주세요."
    if precision not in ("일", "월", "연도", "기간", "미확인"):
        field_errors["job_change.date_precision"] = "날짜 정밀도는 일/월/연도/기간/미확인 중 하나여야 합니다."
    if field_errors:
        raise WebValidationError(field_errors)

    excluded_types = {
        "동일 회사 내부 승진·보직 이동",
        "계열사 전적",
        "합병에 따른 소속 변경",
        "퇴직 후 첫 취업",
    }
    if event_type in excluded_types:
        judgment = "첫 검증 범위 제외"
        reason = "이 사건은 새 회사로 이동한 외부 이직이 아니므로 첫 검증 표본에 포함하지 않습니다."
        basis_date = None
    elif event_type == "외부 회사 이직" and relation not in ("별도 회사", "미확인"):
        judgment = "근거 부족으로 판정 보류"
        reason = "이전 회사와 새 회사가 별도 고용주인지 확인되지 않아 외부 이직을 판정할 수 없습니다."
        basis_date = None
    elif relation == "미확인":
        judgment = "근거 부족으로 판정 보류"
        reason = "이전 회사와 새 회사의 관계가 확인되지 않았습니다."
        basis_date = None
    elif precision != "일":
        judgment = "날짜 정밀도 부족으로 일 단위 대조 보류"
        reason = "입사일이 일 단위로 확인되지 않아 정확한 날짜 대조를 수행하지 않습니다."
        basis_date = None
    else:
        basis_date = actual_date or effective_date
        if basis_date is None:
            judgment = "근거 부족으로 판정 보류"
            reason = "일 정밀도의 실제 직무 시작일 또는 입사 효력일이 확인되지 않았습니다."
        else:
            judgment = "포함"
            reason = "외부 회사 이직과 일 정밀도 입사일이 확인되어 대조 기준으로 사용할 수 있습니다."

    astrology_comparison: dict[str, Any] = {
        "exact_matches": [],
        "basis_date": basis_date.isoformat() if basis_date else None,
        "status": "대조 미대상",
    }
    if basis_date and report is not None:
        if report.query_start_date <= basis_date <= report.query_end_date:
            validation = validate_career_events_against_report(report, event_dates=[basis_date])
            event_check = validation.event_checks[0]
            technique_results: dict[str, dict[str, Any]] = {}
            exact_matches: list[str] = []
            orb_matches: list[dict[str, str]] = []
            exact_distances: list[tuple[int, str, str | None]] = []

            for check in event_check.by_technique:
                nearest_date = (
                    check.nearest_exact_utc.astimezone(ZoneInfo(report.query_tz_name)).date().isoformat()
                    if check.nearest_exact_utc is not None
                    else None
                )
                technique_results[check.technique] = {
                    "included": check.included,
                    "matching_event_count": check.matching_event_count,
                    "nearest_exact_date": nearest_date,
                    "nearest_exact_distance_days": check.nearest_exact_distance_days,
                    "nearest_exact_signed_days": check.nearest_exact_signed_days,
                    "candidate_days": check.covered_local_days,
                    "query_days": check.total_local_days,
                }
                if check.nearest_exact_distance_days is not None:
                    exact_distances.append((
                        check.nearest_exact_distance_days,
                        check.technique,
                        nearest_date,
                    ))
                for event in check.matching_events:
                    orb_matches.append({
                        "technique": event.technique,
                        "progressed_body": event.progressed_body,
                        "natal_body": event.natal_body,
                        "aspect_name": event.aspect_name,
                    })
                for event in report.career_timing.events:
                    if (
                        event.technique == check.technique
                        and event.exact_utc is not None
                        and event.exact_utc.astimezone(ZoneInfo(report.query_tz_name)).date() == basis_date
                    ):
                        exact_matches.append(check.technique)

            query_tz = ZoneInfo(report.query_tz_name)
            candidate_dates: set[date] = set()
            for offset in range((report.query_end_date - report.query_start_date).days + 1):
                current_date = report.query_start_date + timedelta(days=offset)
                day_start = datetime(
                    current_date.year, current_date.month, current_date.day, tzinfo=query_tz
                ).astimezone(timezone.utc)
                next_date = current_date + timedelta(days=1)
                day_end = datetime(
                    next_date.year, next_date.month, next_date.day, tzinfo=query_tz
                ).astimezone(timezone.utc)
                if any(
                    max(event.observed_start_utc, day_start) < min(event.observed_end_utc, day_end)
                    for event in report.career_timing.events
                ):
                    candidate_dates.add(current_date)

            closest = min(exact_distances, default=None)
            event_in_candidates = any(result["included"] for result in technique_results.values())
            astrology_comparison = {
                "exact_matches": sorted(set(exact_matches)),
                "orb_period_matches": orb_matches,
                "event_in_candidate_period": event_in_candidates,
                "nearest_exact_distance_days": closest[0] if closest else None,
                "nearest_exact_technique": closest[1] if closest else None,
                "nearest_exact_date": closest[2] if closest else None,
                "candidate_days": len(candidate_dates),
                "candidate_days_by_technique": technique_results,
                "basis_date": basis_date.isoformat(),
                "status": (
                    "정확일 일치" if exact_matches
                    else ("오브 기간 일치" if event_in_candidates else "일치 후보 없음")
                ),
            }
        else:
            astrology_comparison = {
                **astrology_comparison,
                "status": "입사일이 조회기간 밖이라 대조할 수 없습니다.",
            }

    return {
        "event_type": event_type,
        "previous_company": previous_company,
        "new_company": new_company,
        "company_relation": relation,
        "actual_start_date": actual_date.isoformat() if actual_date else "미확인",
        "effective_start_date": effective_date.isoformat() if effective_date else "미확인",
        "date_precision": precision,
        "timezone": timezone_name,
        "source_url": source_url,
        "judgment": judgment,
        "judgment_reason": reason,
        "basis_date": basis_date.isoformat() if basis_date else None,
        "astrology_comparison": astrology_comparison,
    }


def _compare_astrology_basis(
    report: CareerReportResult | None,
    basis_date: date,
) -> dict[str, Any]:
    """Compare one confirmed career event date with all career timing techniques."""
    astrology_comparison: dict[str, Any] = {
        "exact_matches": [],
        "orb_period_matches": [],
        "event_in_candidate_period": False,
        "nearest_exact_distance_days": None,
        "nearest_exact_technique": None,
        "nearest_exact_date": None,
        "candidate_days": 0,
        "candidate_days_by_technique": {},
        "basis_date": basis_date.isoformat(),
        "status": "대조 미대상",
    }
    if report is None:
        return astrology_comparison
    if not report.query_start_date <= basis_date <= report.query_end_date:
        astrology_comparison["status"] = "기준일이 조회 기간 밖이라 대조할 수 없습니다."
        return astrology_comparison

    validation = validate_career_events_against_report(report, event_dates=[basis_date])
    event_check = validation.event_checks[0]
    technique_results: dict[str, dict[str, Any]] = {}
    exact_matches: list[str] = []
    orb_matches: list[dict[str, str]] = []
    exact_distances: list[tuple[int, str, str | None]] = []

    for check in event_check.by_technique:
        nearest_date = (
            check.nearest_exact_utc.astimezone(ZoneInfo(report.query_tz_name)).date().isoformat()
            if check.nearest_exact_utc is not None
            else None
        )
        technique_results[check.technique] = {
            "included": check.included,
            "matching_event_count": check.matching_event_count,
            "nearest_exact_date": nearest_date,
            "nearest_exact_distance_days": check.nearest_exact_distance_days,
            "nearest_exact_signed_days": check.nearest_exact_signed_days,
            "candidate_days": check.covered_local_days,
            "query_days": check.total_local_days,
        }
        if check.nearest_exact_distance_days is not None:
            exact_distances.append((check.nearest_exact_distance_days, check.technique, nearest_date))
        for event in check.matching_events:
            orb_matches.append({
                "technique": event.technique,
                "progressed_body": event.progressed_body,
                "natal_body": event.natal_body,
                "aspect_name": event.aspect_name,
            })
        for event in report.career_timing.events:
            if (
                event.technique == check.technique
                and event.exact_utc is not None
                and event.exact_utc.astimezone(ZoneInfo(report.query_tz_name)).date() == basis_date
            ):
                exact_matches.append(check.technique)

    query_tz = ZoneInfo(report.query_tz_name)
    candidate_dates: set[date] = set()
    for offset in range((report.query_end_date - report.query_start_date).days + 1):
        current_date = report.query_start_date + timedelta(days=offset)
        day_start = datetime(
            current_date.year, current_date.month, current_date.day, tzinfo=query_tz
        ).astimezone(timezone.utc)
        day_end = datetime(
            (current_date + timedelta(days=1)).year,
            (current_date + timedelta(days=1)).month,
            (current_date + timedelta(days=1)).day,
            tzinfo=query_tz,
        ).astimezone(timezone.utc)
        if any(
            max(event.observed_start_utc, day_start) < min(event.observed_end_utc, day_end)
            for event in report.career_timing.events
        ):
            candidate_dates.add(current_date)

    closest = min(exact_distances, default=None)
    event_in_candidates = any(result["included"] for result in technique_results.values())
    return {
        "exact_matches": sorted(set(exact_matches)),
        "orb_period_matches": orb_matches,
        "event_in_candidate_period": event_in_candidates,
        "nearest_exact_distance_days": closest[0] if closest else None,
        "nearest_exact_technique": closest[1] if closest else None,
        "nearest_exact_date": closest[2] if closest else None,
        "candidate_days": len(candidate_dates),
        "candidate_days_by_technique": technique_results,
        "basis_date": basis_date.isoformat(),
        "status": (
            "정확일 일치" if exact_matches
            else ("오브 기간 일치" if event_in_candidates else "일치 후보 없음")
        ),
    }


def _evaluate_retirement_event(
    raw: Any,
    report: CareerReportResult | None = None,
) -> dict[str, Any] | None:
    """Apply D4 retirement criteria and compare a confirmed effective date."""
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise WebValidationError({"retirement": "퇴직 사례 형식이 올바르지 않습니다."})

    def text(key: str) -> str:
        value = str(raw.get(key, "") or "").strip()
        return value if value else "미확인"

    event_type = text("event_type")
    previous_company = text("previous_company")
    previous_role = text("previous_role")
    precision = text("date_precision")
    timezone_name = text("timezone")
    source_url = text("source_url")
    field_errors: dict[str, str] = {}

    actual_raw = str(raw.get("actual_retirement_date", "") or "").strip()
    effective_raw = str(raw.get("effective_retirement_date", "") or "").strip()
    actual_date: date | None = None
    effective_date: date | None = None
    if actual_raw:
        try:
            actual_date = _coerce_calendar_date(actual_raw, "retirement.actual_retirement_date")
        except ValueError as exc:
            field_errors["retirement.actual_retirement_date"] = str(exc)
    if effective_raw:
        try:
            effective_date = _coerce_calendar_date(effective_raw, "retirement.effective_retirement_date")
        except ValueError as exc:
            field_errors["retirement.effective_retirement_date"] = str(exc)

    if event_type not in ("자발 퇴사", "정년 퇴직", "비자발 종료", "유형 미확정", "기타"):
        field_errors["retirement.event_type"] = "유효한 퇴직 사건 유형을 선택해 주세요."
    if precision not in ("일", "월", "연도", "기간", "미확인"):
        field_errors["retirement.date_precision"] = "날짜 정밀도는 일/월/연도/기간/미확인 중 하나여야 합니다."
    if field_errors:
        raise WebValidationError(field_errors)

    basis_date: date | None = None
    if event_type == "유형 미확정":
        if precision == "일":
            basis_date = actual_date or effective_date
        judgment = "퇴직 유형 미확정"
        reason = "퇴직 사실과 날짜는 대조할 수 있지만, 공개 근거만으로 자발·정년·비자발 유형을 구분하지 않습니다."
    elif event_type == "기타":
        judgment = "사건 유형 확인 필요"
        reason = "자발 퇴사, 정년 퇴직, 비자발 종료로 분류할 수 없는 퇴직은 별도 확인이 필요합니다."
    elif precision != "일":
        judgment = "날짜 정밀도 부족으로 일 단위 대조 보류"
        reason = "퇴직일이 일 단위로 확인되지 않아 정확한 날짜 대조를 수행하지 않습니다."
    else:
        basis_date = actual_date or effective_date
        if basis_date is None:
            judgment = "근거 부족으로 판정 보류"
            reason = "일 정밀도의 실제 퇴직일 또는 퇴직 효력일이 확인되지 않았습니다."
        else:
            judgment = "포함"
            reason = "퇴직 유형과 일 정밀도 퇴직 효력일이 확인되어 대조 기준으로 사용할 수 있습니다."

    astrology_comparison = (
        _compare_astrology_basis(report, basis_date)
        if basis_date is not None
        else {
            "exact_matches": [],
            "orb_period_matches": [],
            "event_in_candidate_period": False,
            "nearest_exact_distance_days": None,
            "nearest_exact_technique": None,
            "nearest_exact_date": None,
            "candidate_days": 0,
            "candidate_days_by_technique": {},
            "basis_date": None,
            "status": "대조 미대상",
        }
    )
    return {
        "event_type": event_type,
        "previous_company": previous_company,
        "previous_role": previous_role,
        "actual_retirement_date": actual_date.isoformat() if actual_date else "미확인",
        "effective_retirement_date": effective_date.isoformat() if effective_date else "미확인",
        "date_precision": precision,
        "timezone": timezone_name,
        "source_url": source_url,
        "judgment": judgment,
        "judgment_reason": reason,
        "basis_date": basis_date.isoformat() if basis_date else None,
        "astrology_comparison": astrology_comparison,
    }


def _evaluate_income_event(
    raw: Any,
    report: CareerReportResult | None = None,
) -> dict[str, Any] | None:
    """Apply H1 income-event criteria and compare its confirmed reference date."""
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise WebValidationError({"income_event": "소득 사례 형식이 올바르지 않습니다."})

    def text(key: str) -> str:
        value = str(raw.get(key, "") or "").strip()
        return value if value else "미확인"

    event_type = text("event_type")
    employer = text("employer")
    role = text("role")
    precision = text("date_precision")
    timezone_name = text("timezone")
    source_url = text("source_url")
    basis_key = (
        "salary_effective_date" if event_type == "연봉 인상"
        else ("bonus_payment_date" if event_type == "성과급 지급" else None)
    )
    date_fields = (
        "notice_date",
        "decision_date",
        "salary_effective_date",
        "bonus_payment_date",
    )
    dates: dict[str, date | str | None] = {}
    field_errors: dict[str, str] = {}
    for key in date_fields:
        raw_date = str(raw.get(key, "") or "").strip()
        parsed_date: date | str | None = None
        if raw_date:
            try:
                if key == basis_key and precision == "월" and len(raw_date) == 7 and raw_date[4] == "-":
                    parsed_date = datetime.strptime(raw_date, "%Y-%m").strftime("%Y-%m")
                elif key == basis_key and precision == "연도" and len(raw_date) == 4:
                    parsed_date = datetime.strptime(raw_date, "%Y").strftime("%Y")
                elif key == basis_key and precision == "기간" and "~" in raw_date:
                    start_raw, end_raw = (part.strip() for part in raw_date.split("~", maxsplit=1))
                    start_date = _coerce_calendar_date(start_raw, f"income_event.{key}.start")
                    end_date = _coerce_calendar_date(end_raw, f"income_event.{key}.end")
                    if start_date > end_date:
                        raise ValueError("기간 시작일은 종료일보다 늦을 수 없습니다.")
                    parsed_date = f"{start_date.isoformat()} ~ {end_date.isoformat()}"
                else:
                    parsed_date = _coerce_calendar_date(raw_date, f"income_event.{key}")
            except ValueError as exc:
                field_errors[f"income_event.{key}"] = str(exc)
        dates[key] = parsed_date

    if event_type not in ("연봉 인상", "성과급 지급", "기타"):
        field_errors["income_event.event_type"] = "유효한 소득 사건 유형을 선택해 주세요."
    if precision not in ("일", "월", "연도", "기간", "미확인"):
        field_errors["income_event.date_precision"] = "날짜 정밀도는 일/월/연도/기간/미확인 중 하나여야 합니다."
    if field_errors:
        raise WebValidationError(field_errors)

    basis_date: date | None = None
    if event_type == "기타":
        judgment = "사건 유형 확인 필요"
        reason = "연봉 인상 또는 성과급 지급으로 분류할 수 없는 소득 사건은 별도 확인이 필요합니다."
    elif precision != "일":
        judgment = "날짜 정밀도 부족으로 일 단위 대조 보류"
        reason = "소득 사건의 기준일이 일 단위로 확인되지 않아 정확한 날짜 대조를 수행하지 않습니다."
    else:
        basis_value = dates[basis_key] if basis_key is not None else None
        basis_date = basis_value if isinstance(basis_value, date) else None
        if basis_date is None:
            judgment = "근거 부족으로 판정 보류"
            reason = (
                "일 정밀도의 연봉 인상 효력일이 확인되지 않았습니다."
                if event_type == "연봉 인상"
                else "일 정밀도의 성과급 실제 지급일이 확인되지 않았습니다."
            )
        else:
            judgment = "포함"
            reason = (
                "연봉 인상 효력일이 일 단위로 확인되어 대조 기준으로 사용할 수 있습니다."
                if event_type == "연봉 인상"
                else "성과급 실제 지급일이 일 단위로 확인되어 대조 기준으로 사용할 수 있습니다."
            )

    astrology_comparison = (
        _compare_astrology_basis(report, basis_date)
        if basis_date is not None
        else {
            "exact_matches": [],
            "orb_period_matches": [],
            "event_in_candidate_period": False,
            "nearest_exact_distance_days": None,
            "nearest_exact_technique": None,
            "nearest_exact_date": None,
            "candidate_days": 0,
            "candidate_days_by_technique": {},
            "basis_date": None,
            "status": "대조 미대상",
        }
    )
    def display_date(value: date | str | None) -> str:
        if isinstance(value, date):
            return value.isoformat()
        return value or "미확인"

    return {
        "event_type": event_type,
        "employer": employer,
        "role": role,
        "notice_date": display_date(dates["notice_date"]),
        "decision_date": display_date(dates["decision_date"]),
        "salary_effective_date": display_date(dates["salary_effective_date"]),
        "bonus_payment_date": display_date(dates["bonus_payment_date"]),
        "date_precision": precision,
        "timezone": timezone_name,
        "source_url": source_url,
        "judgment": judgment,
        "judgment_reason": reason,
        "basis_date": basis_date.isoformat() if basis_date else None,
        "astrology_comparison": astrology_comparison,
        "calculation_basis": _build_income_calculation_basis(report),
    }


def _build_income_calculation_basis(
    report: CareerReportResult | None,
) -> dict[str, Any]:
    """Expose existing career-timing periods without implying income-specific validation."""
    events_by_technique: dict[str, list[dict[str, Any]]] = {
        technique: [] for technique in TIMELINE_TECHNIQUES
    }
    if report is not None:
        query_tz = ZoneInfo(report.query_tz_name)
        for event in report.career_timing.events:
            start_local = event.observed_start_utc.astimezone(query_tz)
            end_local = event.observed_end_utc.astimezone(query_tz)
            clipped_start = event.orb_entry_utc is None
            clipped_end = event.orb_exit_utc is None
            start_text = start_local.strftime("%Y-%m-%d")
            end_text = end_local.strftime("%Y-%m-%d")
            if clipped_start and clipped_end:
                period_text = "조회 시작 전부터 진행 중 ~ 조회 종료 후에도 계속 진행"
            elif clipped_start:
                period_text = f"조회 시작 전부터 진행 중 ~ {end_text}"
            elif clipped_end:
                period_text = f"{start_text} ~ 조회 종료 후에도 계속 진행"
            else:
                period_text = f"{start_text} ~ {end_text}"

            exact_local = (
                event.exact_utc.astimezone(query_tz)
                if event.exact_utc is not None
                else None
            )
            events_by_technique[event.technique].append({
                "progressed_body": event.progressed_body,
                "natal_body": event.natal_body,
                "aspect_name": event.aspect_name,
                "aspect_label": ASPECT_LABELS_KO[event.aspect_name],
                "candidate_period": period_text,
                "candidate_start_date": start_local.date().isoformat(),
                "candidate_end_date": end_local.date().isoformat(),
                "exact_display": (
                    exact_local.strftime("%Y-%m-%d %H:%M")
                    if exact_local is not None
                    else "조회 기간 내 정확각 없음"
                ),
                "orb_deg": event.orb_deg,
                "selection_reasons": list(event.selection_reasons),
            })

    return {
        "interpretation_status": "소득 사건별 선택 규칙 검토 중",
        "interpretation_note": (
            "아래 후보 기간과 정확각은 기존 직업 시기 계산 엔진의 전체 결과입니다. "
            "소득 사건에 적용할 차트 지점·기법 선택 규칙은 아직 검증되지 않았습니다."
        ),
        "candidate_events_by_technique": events_by_technique,
    }


def _parse_optional_schedule_periods(raw: Any) -> list[tuple[date, date]]:
    """Parse optional confirmed company schedule periods from list or text lines."""
    if raw is None:
        return []
    periods: list[tuple[date, date]] = []

    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return []
        tokens = [line.strip() for line in text.replace(",", "\n").splitlines() if line.strip()]
        for idx, tok in enumerate(tokens):
            sep = "~" if "~" in tok else (":" if ":" in tok else None)
            if sep is None:
                d = _coerce_calendar_date(tok, f"schedule_periods[{idx}]")
                periods.append((d, d))
            else:
                parts = [p.strip() for p in tok.split(sep)]
                if len(parts) != 2 or not parts[0] or not parts[1]:
                    raise ValueError(
                        f"회사 일정 형식 오류({tok!r}): 'YYYY-MM-DD~YYYY-MM-DD' 형식으로 입력해 주세요."
                    )
                s = _coerce_calendar_date(parts[0], f"schedule_periods[{idx}].start")
                e = _coerce_calendar_date(parts[1], f"schedule_periods[{idx}].end")
                if s > e:
                    raise ValueError(
                        f"회사 일정 시작일({s.isoformat()})이 종료일({e.isoformat()})보다 늦습니다."
                    )
                periods.append((s, e))
        return periods

    if isinstance(raw, list):
        for idx, item in enumerate(raw):
            if isinstance(item, dict):
                s = _coerce_calendar_date(item.get("start_date", ""), f"schedule_periods[{idx}].start")
                e = _coerce_calendar_date(item.get("end_date", ""), f"schedule_periods[{idx}].end")
            elif isinstance(item, (list, tuple)) and len(item) == 2:
                s = _coerce_calendar_date(item[0], f"schedule_periods[{idx}].start")
                e = _coerce_calendar_date(item[1], f"schedule_periods[{idx}].end")
            else:
                raise ValueError(f"회사 일정 항목 형식이 올바르지 않습니다(index={idx}).")
            if s > e:
                raise ValueError(
                    f"회사 일정 시작일({s.isoformat()})이 종료일({e.isoformat()})보다 늦습니다."
                )
            periods.append((s, e))
        return periods

    raise ValueError("회사 일정 입력 형식이 올바르지 않습니다.")


def _build_yearly_calendar_model(
    report: CareerReportResult,
    schedule_periods: list[tuple[date, date]],
) -> dict[str, Any]:
    """Slice timing events and optional company schedules into yearly & monthly views."""
    query_tz = ZoneInfo(report.query_tz_name)
    start_year = report.query_start_date.year
    end_year = report.query_end_date.year
    years = list(range(start_year, end_year + 1))

    events_catalog: list[dict[str, Any]] = []
    for idx, ev in enumerate(report.career_timing.events, start=1):
        entry_qtz = ev.orb_entry_utc.astimezone(query_tz) if ev.orb_entry_utc is not None else None
        exact_qtz = ev.exact_utc.astimezone(query_tz) if ev.exact_utc is not None else None
        exit_qtz = ev.orb_exit_utc.astimezone(query_tz) if ev.orb_exit_utc is not None else None
        obs_s_qtz = ev.observed_start_utc.astimezone(query_tz)
        obs_e_qtz = ev.observed_end_utc.astimezone(query_tz)

        clipped_start = ev.orb_entry_utc is None
        clipped_end = ev.orb_exit_utc is None
        obs_s_date = obs_s_qtz.strftime("%Y-%m-%d")
        obs_e_date = obs_e_qtz.strftime("%Y-%m-%d")
        if clipped_start and clipped_end:
            candidate_period_text = "조회 시작 전부터 진행 중 ~ 조회 종료 후에도 계속 진행"
        elif clipped_start:
            candidate_period_text = f"조회 시작 전부터 진행 중 ~ {obs_e_date}"
        elif clipped_end:
            candidate_period_text = f"{obs_s_date} ~ 조회 종료 후에도 계속 진행"
        else:
            candidate_period_text = f"{obs_s_date} ~ {obs_e_date}"

        events_catalog.append(
            {
                "id": idx,
                "technique": ev.technique,
                "technique_label": TECHNIQUE_LABELS_KO[ev.technique],
                "progressed_body": ev.progressed_body,
                "natal_body": ev.natal_body,
                "aspect_name": ev.aspect_name,
                "aspect_label": ASPECT_LABELS_KO[ev.aspect_name],
                "aspect_angle_deg": ev.aspect_angle_deg,
                "directed_angle_deg": ev.directed_angle_deg,
                "orb_deg": ev.orb_deg,
                "selection_reasons": list(ev.selection_reasons),
                "orb_entry_query_tz": entry_qtz.isoformat() if entry_qtz is not None else None,
                "orb_entry_display": (
                    entry_qtz.strftime("%Y-%m-%d %H:%M") if entry_qtz is not None else None
                ),
                "exact_query_tz": exact_qtz.isoformat() if exact_qtz is not None else None,
                "exact_display": (
                    exact_qtz.strftime("%Y-%m-%d %H:%M") if exact_qtz is not None else None
                ),
                "exact_date": exact_qtz.date().isoformat() if exact_qtz is not None else None,
                "has_exact_in_query": exact_qtz is not None,
                "exact_status_text": (
                    exact_qtz.strftime("%Y-%m-%d %H:%M")
                    if exact_qtz is not None
                    else "조회 기간 내 정확각 없음"
                ),
                "orb_exit_query_tz": exit_qtz.isoformat() if exit_qtz is not None else None,
                "orb_exit_display": (
                    exit_qtz.strftime("%Y-%m-%d %H:%M") if exit_qtz is not None else None
                ),
                "observed_start_display": obs_s_qtz.strftime("%Y-%m-%d %H:%M"),
                "observed_end_display": obs_e_qtz.strftime("%Y-%m-%d %H:%M"),
                "candidate_period_text": candidate_period_text,
                "clipped_start": clipped_start,
                "clipped_end": clipped_end,
            }
        )

    year_views: dict[str, Any] = {}
    for yr in years:
        y_start_local = datetime(yr, 1, 1, 0, 0, 0, tzinfo=query_tz)
        y_end_local = datetime(yr + 1, 1, 1, 0, 0, 0, tzinfo=query_tz)
        y_start_utc = y_start_local.astimezone(timezone.utc)
        y_end_utc = y_end_local.astimezone(timezone.utc)
        y_total_sec = (y_end_utc - y_start_utc).total_seconds()

        months: list[dict[str, Any]] = []
        for m in range(1, 13):
            m_start = datetime(yr, m, 1, 0, 0, 0, tzinfo=query_tz).astimezone(timezone.utc)
            if m == 12:
                m_end = y_end_utc
            else:
                m_end = datetime(yr, m + 1, 1, 0, 0, 0, tzinfo=query_tz).astimezone(timezone.utc)
            left_pct = ((m_start - y_start_utc).total_seconds() / y_total_sec) * 100.0
            width_pct = ((m_end - m_start).total_seconds() / y_total_sec) * 100.0
            months.append(
                {
                    "month": m,
                    "label": f"{m}월",
                    "left_pct": round(left_pct, 6),
                    "width_pct": round(width_pct, 6),
                }
            )

        q_clip_s = max(report.query_start_utc, y_start_utc)
        q_clip_e = min(report.query_end_utc, y_end_utc)
        query_left_pct = ((q_clip_s - y_start_utc).total_seconds() / y_total_sec) * 100.0
        query_width_pct = max(0.0, ((q_clip_e - q_clip_s).total_seconds() / y_total_sec) * 100.0)

        rows: dict[str, list[dict[str, Any]]] = {tech: [] for tech in TIMELINE_TECHNIQUES}
        for ev, meta in zip(report.career_timing.events, events_catalog):
            seg_s = max(ev.observed_start_utc, y_start_utc)
            seg_e = min(ev.observed_end_utc, y_end_utc)
            if seg_s >= seg_e:
                continue

            left_pct = ((seg_s - y_start_utc).total_seconds() / y_total_sec) * 100.0
            width_pct = ((seg_e - seg_s).total_seconds() / y_total_sec) * 100.0

            exact_in_year = (
                ev.exact_utc is not None and y_start_utc <= ev.exact_utc < y_end_utc
            )
            exact_pct = (
                round(((ev.exact_utc - y_start_utc).total_seconds() / y_total_sec) * 100.0, 6)
                if exact_in_year and ev.exact_utc is not None
                else None
            )

            continues_from_prev_year = ev.observed_start_utc < y_start_utc
            continues_to_next_year = ev.observed_end_utc > y_end_utc
            clipped_left_edge = meta["clipped_start"] and not continues_from_prev_year
            clipped_right_edge = meta["clipped_end"] and not continues_to_next_year

            rows[ev.technique].append(
                {
                    "event_id": meta["id"],
                    "label": f"{ev.progressed_body}→{ev.natal_body} {ASPECT_LABELS_KO[ev.aspect_name].split()[0]}",
                    "left_pct": round(left_pct, 6),
                    "width_pct": round(width_pct, 6),
                    "exact_in_year": exact_in_year,
                    "exact_pct": exact_pct,
                    "has_exact_in_query": meta["has_exact_in_query"],
                    "clipped_start": clipped_left_edge,
                    "clipped_end": clipped_right_edge,
                    "continues_from_prev_year": continues_from_prev_year,
                    "continues_to_next_year": continues_to_next_year,
                }
            )

        lane_counts: dict[str, int] = {}
        for tech in TIMELINE_TECHNIQUES:
            segs = sorted(rows[tech], key=lambda s: (s["left_pct"], s["width_pct"]))
            lane_ends: list[float] = []
            for seg in segs:
                placed_lane = None
                for li, end_pos in enumerate(lane_ends):
                    if seg["left_pct"] >= end_pos - 1e-6:
                        placed_lane = li
                        lane_ends[li] = seg["left_pct"] + seg["width_pct"]
                        break
                if placed_lane is None:
                    placed_lane = len(lane_ends)
                    lane_ends.append(seg["left_pct"] + seg["width_pct"])
                seg["lane"] = placed_lane
            rows[tech] = segs
            lane_counts[tech] = max(1, len(lane_ends))

        schedule_segments: list[dict[str, Any]] = []
        for s_d, e_d in schedule_periods:
            sp_s_utc = datetime(s_d.year, s_d.month, s_d.day, 0, 0, 0, tzinfo=query_tz).astimezone(
                timezone.utc
            )
            e_next = e_d + timedelta(days=1)
            sp_e_utc = datetime(
                e_next.year, e_next.month, e_next.day, 0, 0, 0, tzinfo=query_tz
            ).astimezone(timezone.utc)
            cs = max(sp_s_utc, y_start_utc, report.query_start_utc)
            ce = min(sp_e_utc, y_end_utc, report.query_end_utc)
            if cs >= ce:
                continue
            schedule_segments.append(
                {
                    "start_date": s_d.isoformat(),
                    "end_date": e_d.isoformat(),
                    "label": (
                        s_d.isoformat() if s_d == e_d else f"{s_d.isoformat()} ~ {e_d.isoformat()}"
                    ),
                    "left_pct": round(((cs - y_start_utc).total_seconds() / y_total_sec) * 100.0, 6),
                    "width_pct": round(((ce - cs).total_seconds() / y_total_sec) * 100.0, 6),
                }
            )

        year_views[str(yr)] = {
            "year": yr,
            "days_in_year": (date(yr + 1, 1, 1) - date(yr, 1, 1)).days,
            "months": months,
            "query_left_pct": round(query_left_pct, 6),
            "query_width_pct": round(query_width_pct, 6),
            "rows": rows,
            "lane_counts": lane_counts,
            "schedule_segments": schedule_segments,
        }

    # Chronological month-by-month candidate lists (primary view on mobile)
    months_index: list[str] = []
    month_views: dict[str, Any] = {}
    cur_yr, cur_mo = report.query_start_date.year, report.query_start_date.month
    end_yr, end_mo = report.query_end_date.year, report.query_end_date.month
    while (cur_yr, cur_mo) <= (end_yr, end_mo):
        m_key = f"{cur_yr:04d}-{cur_mo:02d}"
        months_index.append(m_key)
        m_start_utc = datetime(cur_yr, cur_mo, 1, 0, 0, 0, tzinfo=query_tz).astimezone(timezone.utc)
        if cur_mo == 12:
            m_end_utc = datetime(cur_yr + 1, 1, 1, 0, 0, 0, tzinfo=query_tz).astimezone(timezone.utc)
        else:
            m_end_utc = datetime(cur_yr, cur_mo + 1, 1, 0, 0, 0, tzinfo=query_tz).astimezone(
                timezone.utc
            )

        month_items: list[tuple[tuple[datetime, datetime, int], dict[str, Any]]] = []
        for ev, meta in zip(report.career_timing.events, events_catalog):
            seg_s = max(ev.observed_start_utc, m_start_utc)
            seg_e = min(ev.observed_end_utc, m_end_utc)
            if seg_s >= seg_e:
                continue
            ongoing_from_prev = ev.observed_start_utc < m_start_utc
            continues_next = ev.observed_end_utc > m_end_utc
            exact_in_month = ev.exact_utc is not None and m_start_utc <= ev.exact_utc < m_end_utc
            sort_primary = ev.observed_start_utc
            sort_secondary = ev.exact_utc if ev.exact_utc is not None else ev.observed_end_utc
            month_items.append(
                (
                    (sort_primary, sort_secondary, meta["id"]),
                    {
                        "event_id": meta["id"],
                        "technique": ev.technique,
                        "is_ongoing_from_prev_month": ongoing_from_prev,
                        "continues_to_next_month": continues_next,
                        "exact_in_month": exact_in_month,
                    },
                )
            )
        month_items.sort(key=lambda pair: pair[0])

        month_schedules: list[dict[str, str]] = []
        for s_d, e_d in sorted(schedule_periods):
            sp_s_utc = datetime(s_d.year, s_d.month, s_d.day, 0, 0, 0, tzinfo=query_tz).astimezone(
                timezone.utc
            )
            e_next = e_d + timedelta(days=1)
            sp_e_utc = datetime(
                e_next.year, e_next.month, e_next.day, 0, 0, 0, tzinfo=query_tz
            ).astimezone(timezone.utc)
            if max(sp_s_utc, m_start_utc, report.query_start_utc) < min(
                sp_e_utc, m_end_utc, report.query_end_utc
            ):
                month_schedules.append(
                    {
                        "start_date": s_d.isoformat(),
                        "end_date": e_d.isoformat(),
                        "label": (
                            s_d.isoformat() if s_d == e_d else f"{s_d.isoformat()} ~ {e_d.isoformat()}"
                        ),
                    }
                )

        month_views[m_key] = {
            "key": m_key,
            "year": cur_yr,
            "month": cur_mo,
            "label": f"{cur_yr}년 {cur_mo}월",
            "items": [item for _, item in month_items],
            "schedule_items": month_schedules,
        }

        if cur_mo == 12:
            cur_yr += 1
            cur_mo = 1
        else:
            cur_mo += 1

    return {
        "years": years,
        "months_index": months_index,
        "query_timezone": report.query_tz_name,
        "has_company_schedule": len(schedule_periods) > 0,
        "events_by_id": {str(ev["id"]): ev for ev in events_catalog},
        "year_views": year_views,
        "month_views": month_views,
    }


def compute_web_report_payload(request_data: dict[str, Any]) -> dict[str, Any]:
    """Validate form inputs and build the complete web response payload."""
    field_errors: dict[str, str] = {}

    birth_date_str = str(request_data.get("birth_date", "") or "").strip()
    birth_time_str = str(request_data.get("birth_time", "") or "").strip()
    raw_birth_dt = str(request_data.get("birth_datetime", "") or "").strip()

    if raw_birth_dt:
        combined_birth = raw_birth_dt
    else:
        if not birth_date_str:
            field_errors["birth_date"] = "출생일을 YYYY-MM-DD 형식으로 입력해 주세요."
        if not birth_time_str:
            field_errors["birth_time"] = MISSING_BIRTH_TIME_GUIDANCE_KO
        combined_birth = f"{birth_date_str} {birth_time_str}".strip()

    birth_tz = str(request_data.get("birth_tz", "") or "").strip()
    if not birth_tz:
        field_errors["birth_tz"] = "출생 시간대(예: Asia/Seoul)를 입력해 주세요."
    else:
        try:
            ZoneInfo(birth_tz)
        except ZoneInfoNotFoundError:
            field_errors["birth_tz"] = (
                "알 수 없는 출생 시간대입니다. 올바른 IANA 시간대(예: Asia/Seoul)를 입력해 주세요."
            )

    query_tz = str(request_data.get("query_tz", "") or "").strip()
    if not query_tz:
        field_errors["query_tz"] = "조회 시간대(예: Asia/Seoul)를 입력해 주세요."
    else:
        try:
            ZoneInfo(query_tz)
        except ZoneInfoNotFoundError:
            field_errors["query_tz"] = (
                "알 수 없는 조회 시간대입니다. 올바른 IANA 시간대(예: Asia/Seoul)를 입력해 주세요."
            )

    def _parse_float(key: str, label: str, default: float | None = None) -> float | None:
        raw_v = request_data.get(key)
        if raw_v is None or str(raw_v).strip() == "":
            if default is not None:
                return default
            field_errors[key] = f"{label}을(를) 입력해 주세요."
            return None
        try:
            return float(raw_v)
        except (TypeError, ValueError):
            field_errors[key] = f"{label}은(는) 숫자로 입력해 주세요."
            return None

    lat = _parse_float("lat", "출생지 위도")
    lon = _parse_float("lon", "출생지 경도")
    natal_orb = _parse_float("natal_orb", "출생 오브", default=3.0)
    timing_orb = _parse_float("timing_orb", "시기 오브", default=0.5)

    if lat is not None and not (-90.0 < lat < 90.0):
        field_errors["lat"] = "위도는 -90° 초과, +90° 미만이어야 합니다."
    if lon is not None and not (-180.0 <= lon <= 180.0):
        field_errors["lon"] = "경도는 -180° 이상, +180° 이하이어야 합니다."
    if natal_orb is not None and natal_orb <= 0.0:
        field_errors["natal_orb"] = "출생 오브는 0보다 커야 합니다."
    if timing_orb is not None and timing_orb <= 0.0:
        field_errors["timing_orb"] = "시기 오브는 0보다 커야 합니다."

    start_date_str = str(request_data.get("start_date", "") or "").strip()
    end_date_str = str(request_data.get("end_date", "") or "").strip()
    parsed_start: date | None = None
    parsed_end: date | None = None
    if not start_date_str:
        field_errors["start_date"] = "조회 시작일(YYYY-MM-DD)을 입력해 주세요."
    else:
        try:
            parsed_start = _coerce_calendar_date(start_date_str, "start_date")
        except ValueError:
            field_errors["start_date"] = "조회 시작일을 YYYY-MM-DD 형식으로 입력해 주세요."
    if not end_date_str:
        field_errors["end_date"] = "조회 종료일(YYYY-MM-DD)을 입력해 주세요."
    else:
        try:
            parsed_end = _coerce_calendar_date(end_date_str, "end_date")
        except ValueError:
            field_errors["end_date"] = "조회 종료일을 YYYY-MM-DD 형식으로 입력해 주세요."
    if parsed_start is not None and parsed_end is not None and parsed_start > parsed_end:
        field_errors["end_date"] = "조회 종료일은 시작일보다 빠를 수 없습니다."

    fold_raw = request_data.get("fold")
    fold: int | None = None
    if fold_raw is not None and str(fold_raw).strip() != "":
        try:
            fold_int = int(fold_raw)
            if fold_int not in (0, 1):
                raise ValueError()
            fold = fold_int
        except (TypeError, ValueError):
            field_errors["fold"] = "DST fold 값은 비워두거나 0 또는 1만 지정할 수 있습니다."

    offset_raw = request_data.get("time_offset_minutes", 0)
    time_offset_minutes = 0
    if offset_raw is not None and str(offset_raw).strip() != "":
        try:
            offset_int = int(offset_raw)
            if offset_int not in ALLOWED_TIME_OFFSET_MINUTES:
                raise ValueError()
            time_offset_minutes = offset_int
        except (TypeError, ValueError):
            field_errors["time_offset_minutes"] = (
                "출생시각 오차 비교는 비교 안 함(0), ±5분, ±15분, ±30분, ±60분 중에서 선택해 주세요."
            )

    schedule_periods: list[tuple[date, date]] = []
    try:
        schedule_periods = _parse_optional_schedule_periods(request_data.get("schedule_periods"))
    except ValueError as exc:
        field_errors["schedule_periods"] = str(exc)

    job_change_assessment: dict[str, Any] | None = None
    try:
        job_change_assessment = _evaluate_job_change_event(request_data.get("job_change"))
    except WebValidationError as exc:
        field_errors.update(exc.field_errors)
    retirement_assessment: dict[str, Any] | None = None
    try:
        retirement_assessment = _evaluate_retirement_event(request_data.get("retirement"))
    except WebValidationError as exc:
        field_errors.update(exc.field_errors)
    income_event_assessment: dict[str, Any] | None = None
    try:
        income_event_assessment = _evaluate_income_event(request_data.get("income_event"))
    except WebValidationError as exc:
        field_errors.update(exc.field_errors)

    if field_errors:
        raise WebValidationError(field_errors)

    assert lat is not None and lon is not None and natal_orb is not None and timing_orb is not None
    assert parsed_start is not None

    try:
        birth_local_datetime = parse_birth_datetime_strict(
            combined_birth,
            birth_tz,
            fold=fold,
        )
        query_birth_date = birth_local_datetime.astimezone(ZoneInfo(query_tz)).date()
        if parsed_start < query_birth_date:
            raise WebValidationError(
                {"start_date": "조회 시작일은 출생일과 같거나 이후여야 합니다."}
            )

        report = generate_career_report(
            birth_datetime_str=combined_birth,
            latitude_deg=lat,
            longitude_deg=lon,
            birth_tz_name=birth_tz,
            start_date=start_date_str,
            end_date=end_date_str,
            query_tz_name=query_tz,
            natal_orb_deg=natal_orb,
            timing_orb_deg=timing_orb,
            fold=fold,
        )
    except WebValidationError:
        raise
    except MissingBirthTimeError as exc:
        raise WebValidationError(
            {"birth_time": MISSING_BIRTH_TIME_GUIDANCE_KO},
            MISSING_BIRTH_TIME_GUIDANCE_KO,
        ) from exc
    except AmbiguousLocalTimeError as exc:
        msg = str(exc)
        if "fold=0" in msg:
            safe_msg = (
                "입력한 현지 출생시각은 서머타임 해제(DST) 중복 구간입니다. "
                "해제 전(fold=0) 또는 해제 후(fold=1) 시각을 확인해 선택해 주세요."
            )
            err_map = {
                "birth_time": safe_msg,
                "fold": "서머타임 해제 중복 시각입니다. fold=0(해제 전) 또는 fold=1(해제 후)을 선택해 주세요.",
            }
            raise WebValidationError(err_map, safe_msg) from exc
        safe_msg = (
            "입력한 현지 출생시각은 서머타임 시작(DST) 구간으로 존재하지 않는 시각입니다. "
            "현지 시각을 다시 확인해 주세요."
        )
        raise WebValidationError({"birth_time": safe_msg}, safe_msg) from exc
    except PlacidusCalculationError as exc:
        limitation = summarize_calculation_limitation(exc)
        safe_msg = f"{limitation['reason']} {limitation['action_guidance']}"
        raise WebValidationError(
            {"lat": safe_msg},
            safe_msg,
            limitation=limitation,
            status_code=HTTPStatus.UNPROCESSABLE_ENTITY,
        ) from exc
    except ValueError as exc:
        msg = str(exc)
        if "출생일시" in msg:
            safe_msg = (
                "올바른 출생일시 형식이 아닙니다. 출생일(YYYY-MM-DD)과 현지 출생시각(HH:MM)을 다시 확인해 주세요."
            )
            raise WebValidationError({"birth_time": safe_msg}, safe_msg) from exc
        if "출생지 시간대" in msg:
            safe_msg = "알 수 없는 출생 시간대입니다. 올바른 IANA 시간대를 입력해 주세요."
            raise WebValidationError({"birth_tz": safe_msg}, safe_msg) from exc
        if "조회 기준 시간대" in msg:
            safe_msg = "알 수 없는 조회 시간대입니다. 올바른 IANA 시간대를 입력해 주세요."
            raise WebValidationError({"query_tz": safe_msg}, safe_msg) from exc
        limitation = summarize_calculation_limitation(exc)
        safe_msg = f"{limitation['reason']} {limitation['action_guidance']}"
        raise WebValidationError(
            {"form": safe_msg},
            safe_msg,
            limitation=limitation,
            status_code=HTTPStatus.UNPROCESSABLE_ENTITY,
        ) from exc

    # Pure circular wheel SVG (860x880); plain-text reading table rendered in HTML alongside/below
    reading_table = build_natal_reading_table(
        natal_chart=report.natal_chart,
        max_orb_deg=report.natal_orb_deg,
    )
    svg_text, wheel_layout = render_natal_chart_svg(
        reading_table=reading_table,
        title=f"Natal Chart · {report.natal_chart.local_datetime.strftime('%Y-%m-%d %H:%M')} ({report.birth_tz_name})",
        width=860,
        height=880,
        show_aspects=True,
        include_sidebar=False,
    )

    report_json = report.to_dict()
    calendar_model = _build_yearly_calendar_model(report, schedule_periods)
    job_change_assessment = _evaluate_job_change_event(request_data.get("job_change"), report)
    retirement_assessment = _evaluate_retirement_event(request_data.get("retirement"), report)
    income_event_assessment = _evaluate_income_event(request_data.get("income_event"), report)
    time_sensitivity = (
        build_birth_time_sensitivity(report, time_offset_minutes)
        if time_offset_minutes > 0
        else None
    )

    return {
        "report_json": report_json,
        "job_change": job_change_assessment,
        "retirement": retirement_assessment,
        "income_event": income_event_assessment,
        "natal_reading": reading_table.to_dict(),
        "chart_svg": svg_text,
        "chart_meta": {
            "min_pairwise_label_separation_deg": wheel_layout.min_pairwise_label_separation_deg,
            "min_pairwise_label_distance_px": wheel_layout.min_pairwise_label_distance_px,
            "max_label_shift_deg": wheel_layout.max_label_shift_deg,
        },
        "calendar": calendar_model,
        "time_sensitivity": time_sensitivity,
    }


class CareerWebRequestHandler(BaseHTTPRequestHandler):
    """Privacy-preserving local HTTP handler (no birth info in URL or logs)."""

    quiet_logs: bool = False

    def log_message(self, format: str, *args: Any) -> None:
        """Log only sanitized path without query parameters or request body PII."""
        if self.quiet_logs:
            return
        safe_path = urlsplit(getattr(self, "path", "") or "").path
        cmd = getattr(self, "command", "-")
        sys.stderr.write(f"[web_app] {cmd} {safe_path}\n")

    def _send_bytes(self, status: int, content_type: str, payload: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def _send_json(self, status: int, data: dict[str, Any]) -> None:
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self._send_bytes(status, "application/json; charset=utf-8", raw)

    def do_GET(self) -> None:  # noqa: N802
        path = urlsplit(self.path).path
        if path in ("/", "/index.html"):
            self._send_bytes(
                HTTPStatus.OK,
                "text/html; charset=utf-8",
                INDEX_HTML.encode("utf-8"),
            )
            return
        if path == "/health":
            self._send_json(HTTPStatus.OK, {"status": "ok"})
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    def do_POST(self) -> None:  # noqa: N802
        path = urlsplit(self.path).path
        if path != "/api/report":
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return

        try:
            content_len = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid Content-Length"})
            return
        if content_len <= 0 or content_len > 1_000_000:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "요청 본문이 비어 있거나 너무 큽니다."})
            return

        raw_body = self.rfile.read(content_len)
        try:
            req_data = json.loads(raw_body.decode("utf-8"))
            if not isinstance(req_data, dict):
                raise ValueError("JSON object expected")
        except (UnicodeDecodeError, ValueError):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "올바른 JSON 요청이 아닙니다."})
            return

        try:
            result = compute_web_report_payload(req_data)
        except WebValidationError as exc:
            err_payload: dict[str, Any] = {
                "error": str(exc),
                "field_errors": exc.field_errors,
            }
            if exc.limitation is not None:
                err_payload["limitation"] = exc.limitation
            self._send_json(exc.status_code, err_payload)
            return

        self._send_json(HTTPStatus.OK, result)


def create_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    *,
    quiet_logs: bool = False,
) -> ThreadingHTTPServer:
    """Create a ThreadingHTTPServer bound strictly to localhost (127.0.0.1)."""
    if host != "127.0.0.1":
        raise ValueError("보안상 로컬 웹 서버는 127.0.0.1에서만 실행할 수 있습니다.")

    class _Handler(CareerWebRequestHandler):
        pass

    _Handler.quiet_logs = quiet_logs
    return ThreadingHTTPServer((host, port), _Handler)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="로컬 웹 화면 서버 (127.0.0.1): 승진·보직 참고 타임라인 · 출생차트(SVG) · JSON 다운로드"
    )
    parser.add_argument("--port", type=int, default=8000, help="로컬 포트 번호 (기본값: 8000)")
    parser.add_argument("--quiet", action="store_true", help="요청 로그 숨기기")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    server = create_server(host="127.0.0.1", port=args.port, quiet_logs=args.quiet)
    actual_port = server.server_address[1]
    print(f"승진·보직 참고 타임라인 서버 실행 중: http://127.0.0.1:{actual_port}/")
    print("종료하려면 Ctrl+C를 누르세요.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n서버를 종료합니다.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
