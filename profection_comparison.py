"""Experimental comparison of existing promotion candidate days vs Annual Profection (10H).

Reuses the existing Placidus career pipeline (``ecliptic_calculator``) and the
C3 traditional Annual Profection module (``traditional_astrology``) without
altering any existing CLI outputs or Placidus baseline logic.

Fixed calculation rules:
1. Existing techniques (True Solar Arc, Naibod Solar Arc, Secondary Progressed Moon)
   are evaluated at ``timing_orb_deg=0.5`` (default) via ``generate_career_report()``.
   Candidate local dates in ``query_tz`` follow half-open UTC interval overlap
   ``[s_utc, e_utc)`` matching ``_count_covered_local_dates()``.
2. Annual Profection active local dates are those where the ASC-based Brennan
   Annual Profection activates Whole Sign 10th place (``active_house == 10``).
   When ``query_tz == birth_tz``, this is evaluated directly on each local
   calendar date; when timezones differ, ``birth_tz`` profection intervals
   ``[period_start, period_end)`` are converted to UTC and overlapped with each
   ``query_tz`` local date.
3. For each observation window (overall query period and each event year),
   computes:
   - Profection 10H alone
   - Each existing technique alone
   - Date-set intersection (existing technique ∩ Profection 10H)
   including candidate days/percent, reduced days, actual event date inclusion,
   and events excluded specifically by the intersection.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from ecliptic_calculator import (
    DEFAULT_EPHEMERIS_DIR,
    NATAL_CHART_EPHEMERIS_FILE,
    TIMELINE_TECHNIQUES,
    CareerReportResult,
    _coerce_calendar_date,
    _merge_utc_intervals,
    generate_career_report,
)
from traditional_astrology import (
    PROFECTION_BOUNDARY_RULE,
    RULE_ID_PROFECTION,
    calculate_annual_profection,
)


def _utc_intervals_to_local_date_set(
    merged_utc_intervals: Sequence[tuple[datetime, datetime]],
    query_tz: ZoneInfo,
    window_start: date,
    window_end: date,
) -> set[date]:
    """Convert merged half-open UTC intervals [s, e) into overlapped local dates in [window_start, window_end]."""
    win_start_utc = datetime(
        window_start.year, window_start.month, window_start.day, 0, 0, 0, tzinfo=query_tz
    ).astimezone(timezone.utc)
    next_day = window_end + timedelta(days=1)
    win_end_utc = datetime(
        next_day.year, next_day.month, next_day.day, 0, 0, 0, tzinfo=query_tz
    ).astimezone(timezone.utc)

    covered: set[date] = set()
    for s_utc, e_utc in merged_utc_intervals:
        cs = max(s_utc, win_start_utc)
        ce = min(e_utc, win_end_utc)
        if cs >= ce:
            continue
        d_start = max(window_start, cs.astimezone(query_tz).date())
        d_end = min(window_end, (ce - timedelta(microseconds=1)).astimezone(query_tz).date())
        cur = d_start
        while cur <= d_end:
            covered.add(cur)
            cur += timedelta(days=1)
    return covered


def _collect_profection_active_dates_and_periods(
    report: CareerReportResult,
    window_start: date,
    window_end: date,
    target_house: int = 10,
) -> tuple[set[date], tuple[str, ...]]:
    """Collect query_tz local dates where Annual Profection activates ``target_house``."""
    birth_tz = ZoneInfo(report.birth_tz_name)
    query_tz = ZoneInfo(report.query_tz_name)
    birth_local_date = report.natal_chart.local_datetime.astimezone(birth_tz).date()

    if report.query_tz_name == report.birth_tz_name:
        active_dates: set[date] = set()
        periods_seen: list[str] = []
        periods_set: set[str] = set()

        cur = window_start
        while cur <= window_end:
            if cur >= birth_local_date:
                prof = calculate_annual_profection(
                    natal_chart=report.natal_chart,
                    birth_tz_name=report.birth_tz_name,
                    query_date_or_dt=cur,
                )
                if prof.active_house == target_house:
                    active_dates.add(cur)
                    if prof.period_notation not in periods_set:
                        periods_set.add(prof.period_notation)
                        periods_seen.append(prof.period_notation)
            cur += timedelta(days=1)
        return active_dates, tuple(periods_seen)

    # Cross-timezone case: map birth_tz profection periods [start, end) to UTC
    # and mark query_tz local dates with positive UTC overlap.
    win_start_utc = datetime(
        window_start.year, window_start.month, window_start.day, 0, 0, 0, tzinfo=query_tz
    ).astimezone(timezone.utc)
    next_day = window_end + timedelta(days=1)
    win_end_utc = datetime(
        next_day.year, next_day.month, next_day.day, 0, 0, 0, tzinfo=query_tz
    ).astimezone(timezone.utc)

    b_start = max(birth_local_date, win_start_utc.astimezone(birth_tz).date() - timedelta(days=1))
    b_end = win_end_utc.astimezone(birth_tz).date() + timedelta(days=1)

    utc_intervals: list[tuple[datetime, datetime]] = []
    periods_seen_x: list[str] = []
    periods_set_x: set[str] = set()

    cur_b = b_start
    while cur_b <= b_end:
        prof = calculate_annual_profection(
            natal_chart=report.natal_chart,
            birth_tz_name=report.birth_tz_name,
            query_date_or_dt=cur_b,
        )
        if prof.active_house == target_house and prof.period_notation not in periods_set_x:
            periods_set_x.add(prof.period_notation)
            periods_seen_x.append(prof.period_notation)
            p_start_utc = datetime(
                prof.period_start_date.year,
                prof.period_start_date.month,
                prof.period_start_date.day,
                0,
                0,
                0,
                tzinfo=birth_tz,
            ).astimezone(timezone.utc)
            p_end_utc = datetime(
                prof.period_end_date.year,
                prof.period_end_date.month,
                prof.period_end_date.day,
                0,
                0,
                0,
                tzinfo=birth_tz,
            ).astimezone(timezone.utc)
            utc_intervals.append((p_start_utc, p_end_utc))
        cur_b = prof.period_end_date

    merged = _merge_utc_intervals(utc_intervals)
    active_dates_x = _utc_intervals_to_local_date_set(
        merged_utc_intervals=merged,
        query_tz=query_tz,
        window_start=window_start,
        window_end=window_end,
    )
    return active_dates_x, tuple(periods_seen_x)


@dataclass(frozen=True)
class ProfectionOnlySummary:
    """Candidate date statistics and event checks for Annual Profection (10H) alone."""

    target_house: int
    candidate_days: int
    total_days: int
    coverage_percent: float
    active_periods: tuple[str, ...]
    included_events: tuple[date, ...]
    missed_events: tuple[date, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "target_house": self.target_house,
            "candidate_days": self.candidate_days,
            "total_days": self.total_days,
            "coverage_percent": self.coverage_percent,
            "active_periods": list(self.active_periods),
            "included_events": [d.isoformat() for d in self.included_events],
            "missed_events": [d.isoformat() for d in self.missed_events],
        }


@dataclass(frozen=True)
class TechniqueProfectionIntersection:
    """Comparison of one existing technique alone vs its intersection with Profection 10H."""

    technique: str
    total_days: int
    baseline_days: int
    baseline_percent: float
    intersection_days: int
    intersection_percent: float
    reduced_days: int
    reduction_percentage_points: float
    reduction_percent_of_baseline: float | None
    baseline_included_events: tuple[date, ...]
    baseline_missed_events: tuple[date, ...]
    intersection_included_events: tuple[date, ...]
    intersection_missed_events: tuple[date, ...]
    excluded_by_intersection_events: tuple[date, ...]
    already_missed_in_baseline_events: tuple[date, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "technique": self.technique,
            "total_days": self.total_days,
            "baseline_days": self.baseline_days,
            "baseline_percent": self.baseline_percent,
            "intersection_days": self.intersection_days,
            "intersection_percent": self.intersection_percent,
            "reduced_days": self.reduced_days,
            "reduction_percentage_points": self.reduction_percentage_points,
            "reduction_percent_of_baseline": self.reduction_percent_of_baseline,
            "baseline_included_events": [d.isoformat() for d in self.baseline_included_events],
            "baseline_missed_events": [d.isoformat() for d in self.baseline_missed_events],
            "intersection_included_events": [
                d.isoformat() for d in self.intersection_included_events
            ],
            "intersection_missed_events": [d.isoformat() for d in self.intersection_missed_events],
            "excluded_by_intersection_events": [
                d.isoformat() for d in self.excluded_by_intersection_events
            ],
            "already_missed_in_baseline_events": [
                d.isoformat() for d in self.already_missed_in_baseline_events
            ],
        }


@dataclass(frozen=True)
class WindowProfectionComparison:
    """Comparison across Profection alone, existing techniques alone, and intersections for one window."""

    label: str
    start_date: date
    end_date: date
    total_days: int
    event_dates: tuple[date, ...]
    profection_only: ProfectionOnlySummary
    by_technique: tuple[TechniqueProfectionIntersection, ...]

    def technique(self, name: str) -> TechniqueProfectionIntersection:
        for item in self.by_technique:
            if item.technique == name:
                return item
        raise KeyError(f"Unknown technique: {name!r}")

    def to_dict(self) -> dict[str, object]:
        return {
            "label": self.label,
            "start_date": self.start_date.isoformat(),
            "end_date": self.end_date.isoformat(),
            "total_days": self.total_days,
            "event_dates": [d.isoformat() for d in self.event_dates],
            "profection_only": self.profection_only.to_dict(),
            "by_technique": [t.to_dict() for t in self.by_technique],
        }


@dataclass(frozen=True)
class ProfectionComparisonReport:
    """Full experimental comparison report for one person / observation window."""

    case_label: str
    report: CareerReportResult
    target_profection_house: int
    event_dates: tuple[date, ...]
    overall: WindowProfectionComparison
    event_years: tuple[WindowProfectionComparison, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "mode": "experimental_profection_intersection_v1",
            "case_label": self.case_label,
            "rules": {
                "profection_rule_id": RULE_ID_PROFECTION,
                "profection_boundary_rule": PROFECTION_BOUNDARY_RULE,
                "target_profection_house": self.target_profection_house,
                "natal_orb_deg": self.report.natal_orb_deg,
                "timing_orb_deg": self.report.timing_orb_deg,
                "birth_timezone": self.report.birth_tz_name,
                "query_timezone": self.report.query_tz_name,
                "ephemeris_file": self.report.career_evidence.ephemeris_file,
            },
            "birth_info": {
                "local_datetime": self.report.natal_chart.local_datetime.isoformat(),
                "utc_datetime": self.report.natal_chart.utc_datetime.isoformat(),
                "latitude_deg": self.report.natal_chart.latitude_deg,
                "longitude_deg": self.report.natal_chart.longitude_deg,
            },
            "event_dates": [d.isoformat() for d in self.event_dates],
            "overall": self.overall.to_dict(),
            "event_years": [y.to_dict() for y in self.event_years],
        }


def _evaluate_window(
    report: CareerReportResult,
    merged_by_tech: dict[str, tuple[tuple[datetime, datetime], ...]],
    label: str,
    window_start: date,
    window_end: date,
    window_events: tuple[date, ...],
    target_profection_house: int,
) -> WindowProfectionComparison:
    query_tz = ZoneInfo(report.query_tz_name)
    total_days = (window_end - window_start).days + 1

    prof_dates, active_periods = _collect_profection_active_dates_and_periods(
        report=report,
        window_start=window_start,
        window_end=window_end,
        target_house=target_profection_house,
    )
    prof_included = tuple(d for d in window_events if d in prof_dates)
    prof_missed = tuple(d for d in window_events if d not in prof_dates)
    prof_only = ProfectionOnlySummary(
        target_house=target_profection_house,
        candidate_days=len(prof_dates),
        total_days=total_days,
        coverage_percent=(len(prof_dates) / total_days) * 100.0 if total_days > 0 else 0.0,
        active_periods=active_periods,
        included_events=prof_included,
        missed_events=prof_missed,
    )

    tech_results: list[TechniqueProfectionIntersection] = []
    for tech in TIMELINE_TECHNIQUES:
        base_dates = _utc_intervals_to_local_date_set(
            merged_utc_intervals=merged_by_tech[tech],
            query_tz=query_tz,
            window_start=window_start,
            window_end=window_end,
        )
        inter_dates = base_dates & prof_dates

        base_days = len(base_dates)
        inter_days = len(inter_dates)
        reduced = base_days - inter_days
        base_pct = (base_days / total_days) * 100.0 if total_days > 0 else 0.0
        inter_pct = (inter_days / total_days) * 100.0 if total_days > 0 else 0.0
        red_pct_of_base = (reduced / base_days) * 100.0 if base_days > 0 else None

        base_inc = tuple(d for d in window_events if d in base_dates)
        base_miss = tuple(d for d in window_events if d not in base_dates)
        inter_inc = tuple(d for d in window_events if d in inter_dates)
        inter_miss = tuple(d for d in window_events if d not in inter_dates)
        excluded_by_inter = tuple(
            d for d in window_events if (d in base_dates and d not in inter_dates)
        )
        already_missed = tuple(d for d in window_events if d not in base_dates)

        tech_results.append(
            TechniqueProfectionIntersection(
                technique=tech,
                total_days=total_days,
                baseline_days=base_days,
                baseline_percent=base_pct,
                intersection_days=inter_days,
                intersection_percent=inter_pct,
                reduced_days=reduced,
                reduction_percentage_points=base_pct - inter_pct,
                reduction_percent_of_baseline=red_pct_of_base,
                baseline_included_events=base_inc,
                baseline_missed_events=base_miss,
                intersection_included_events=inter_inc,
                intersection_missed_events=inter_miss,
                excluded_by_intersection_events=excluded_by_inter,
                already_missed_in_baseline_events=already_missed,
            )
        )

    return WindowProfectionComparison(
        label=label,
        start_date=window_start,
        end_date=window_end,
        total_days=total_days,
        event_dates=window_events,
        profection_only=prof_only,
        by_technique=tuple(tech_results),
    )


def compare_career_report_with_profection(
    report: CareerReportResult,
    event_dates: Sequence[date | str] = (),
    *,
    case_label: str = "",
    target_profection_house: int = 10,
    event_years: Sequence[int] | None = None,
) -> ProfectionComparisonReport:
    """Compare existing career candidate dates with Annual Profection active-house dates."""
    if not (1 <= target_profection_house <= 12):
        raise ValueError("target_profection_house must be between 1 and 12.")

    parsed_events: list[date] = []
    for idx, raw_d in enumerate(event_dates):
        d = _coerce_calendar_date(raw_d, f"event_dates[{idx}]")
        if not (report.query_start_date <= d <= report.query_end_date):
            raise ValueError(
                f"사건일({d.isoformat()})이 조회 범위"
                f"({report.query_start_date.isoformat()} ~ {report.query_end_date.isoformat()}) 밖입니다."
            )
        parsed_events.append(d)
    events_tuple = tuple(sorted(set(parsed_events)))

    merged_by_tech: dict[str, tuple[tuple[datetime, datetime], ...]] = {}
    for tech in TIMELINE_TECHNIQUES:
        raw_ivs = [
            (ev.observed_start_utc, ev.observed_end_utc)
            for ev in report.career_timing.events
            if ev.technique == tech
        ]
        merged_by_tech[tech] = _merge_utc_intervals(raw_ivs)

    overall = _evaluate_window(
        report=report,
        merged_by_tech=merged_by_tech,
        label=f"{report.query_start_date.isoformat()} ~ {report.query_end_date.isoformat()}",
        window_start=report.query_start_date,
        window_end=report.query_end_date,
        window_events=events_tuple,
        target_profection_house=target_profection_house,
    )

    years_to_eval = (
        sorted(set(event_years))
        if event_years is not None
        else sorted({d.year for d in events_tuple})
    )
    year_comparisons: list[WindowProfectionComparison] = []
    for yr in years_to_eval:
        y_start = max(report.query_start_date, date(yr, 1, 1))
        y_end = min(report.query_end_date, date(yr, 12, 31))
        if y_start > y_end:
            continue
        y_events = tuple(d for d in events_tuple if y_start <= d <= y_end)
        year_comparisons.append(
            _evaluate_window(
                report=report,
                merged_by_tech=merged_by_tech,
                label=f"{yr} ({y_start.isoformat()} ~ {y_end.isoformat()})",
                window_start=y_start,
                window_end=y_end,
                window_events=y_events,
                target_profection_house=target_profection_house,
            )
        )

    return ProfectionComparisonReport(
        case_label=case_label,
        report=report,
        target_profection_house=target_profection_house,
        event_dates=events_tuple,
        overall=overall,
        event_years=tuple(year_comparisons),
    )


def generate_profection_comparison_report(
    birth_datetime_str: str | None,
    latitude_deg: float,
    longitude_deg: float,
    birth_tz_name: str,
    start_date: date | str,
    end_date: date | str,
    *,
    query_tz_name: str = "Asia/Seoul",
    event_dates: Sequence[date | str] = (),
    natal_orb_deg: float = 3.0,
    timing_orb_deg: float = 0.5,
    target_profection_house: int = 10,
    event_years: Sequence[int] | None = None,
    case_label: str = "",
    fold: int | None = None,
    ephemeris_file: str = NATAL_CHART_EPHEMERIS_FILE,
    ephemeris_dir: Path | str = DEFAULT_EPHEMERIS_DIR,
) -> ProfectionComparisonReport:
    """End-to-end generator chaining ``generate_career_report()`` and 10H Profection intersection."""
    career_report = generate_career_report(
        birth_datetime_str=birth_datetime_str,
        latitude_deg=latitude_deg,
        longitude_deg=longitude_deg,
        birth_tz_name=birth_tz_name,
        start_date=start_date,
        end_date=end_date,
        query_tz_name=query_tz_name,
        natal_orb_deg=natal_orb_deg,
        timing_orb_deg=timing_orb_deg,
        fold=fold,
        ephemeris_file=ephemeris_file,
        ephemeris_dir=ephemeris_dir,
    )
    return compare_career_report_with_profection(
        report=career_report,
        event_dates=event_dates,
        case_label=case_label,
        target_profection_house=target_profection_house,
        event_years=event_years,
    )
