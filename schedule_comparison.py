"""Verification aggregation comparing existing career candidate intervals with company schedules.

Converts both pre-confirmed company regular personnel-transfer periods and
existing ``career_report.py`` candidate UTC intervals into the same local
calendar date sets (``query_tz``), counting overlapping dates once.

Key metrics (when company schedule is confirmed):
- ``additional_reduced_days = schedule_candidate_days - intersection_candidate_days``
- ``additional_missed_count`` = count of promotion effective dates that WERE inside
  the company schedule but dropped by the intersection with astrology candidates
- ``schedule_missed_count`` = count of promotion effective dates missed by the
  company schedule itself (reported separately)

When the company schedule is unconfirmed (``None`` or empty), marks the result
as ``uncomparable`` (``비교 불가``) without fabricating a schedule window.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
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
from profection_comparison import _utc_intervals_to_local_date_set

STATUS_COMPARABLE = "comparable"
STATUS_UNCOMPARABLE = "uncomparable"


def _expand_inclusive_date_spans(
    spans: Sequence[tuple[date | str, date | str]],
    *,
    field_name: str,
    window_start: date | None = None,
    window_end: date | None = None,
) -> set[date]:
    """Expand inclusive (start_date, end_date) spans into a deduplicated set of dates."""
    result: set[date] = set()
    for idx, (raw_start, raw_end) in enumerate(spans):
        start_d = _coerce_calendar_date(raw_start, f"{field_name}[{idx}].start")
        end_d = _coerce_calendar_date(raw_end, f"{field_name}[{idx}].end")
        if start_d > end_d:
            raise ValueError(
                f"{field_name}[{idx}] 시작일({start_d.isoformat()})이 "
                f"종료일({end_d.isoformat()})보다 늦을 수 없습니다."
            )
        if window_start is not None:
            start_d = max(start_d, window_start)
        if window_end is not None:
            end_d = min(end_d, window_end)
        if start_d > end_d:
            continue
        cur = start_d
        while cur <= end_d:
            result.add(cur)
            cur += timedelta(days=1)
    return result


def _coerce_event_dates(event_dates: Sequence[date | str]) -> tuple[date, ...]:
    parsed = [
        _coerce_calendar_date(raw_d, f"event_dates[{idx}]")
        for idx, raw_d in enumerate(event_dates)
    ]
    return tuple(sorted(set(parsed)))


@dataclass(frozen=True)
class ScheduleIntersectionMetrics:
    """Comparison metrics between a company schedule and one astrology candidate set."""

    technique: str
    comparison_status: str
    status_note: str
    total_window_days: int | None
    schedule_candidate_days: int | None
    astrology_candidate_days: int
    intersection_candidate_days: int | None
    additional_reduced_days: int | None
    event_dates: tuple[date, ...]
    astrology_included_events: tuple[date, ...]
    schedule_included_events: tuple[date, ...]
    schedule_missed_events: tuple[date, ...]
    retained_events: tuple[date, ...]
    additional_missed_events: tuple[date, ...]

    @property
    def schedule_missed_count(self) -> int | None:
        if self.comparison_status != STATUS_COMPARABLE:
            return None
        return len(self.schedule_missed_events)

    @property
    def retained_count(self) -> int | None:
        if self.comparison_status != STATUS_COMPARABLE:
            return None
        return len(self.retained_events)

    @property
    def additional_missed_count(self) -> int | None:
        if self.comparison_status != STATUS_COMPARABLE:
            return None
        return len(self.additional_missed_events)

    def to_dict(self) -> dict[str, object]:
        return {
            "technique": self.technique,
            "comparison_status": self.comparison_status,
            "status_note": self.status_note,
            "total_window_days": self.total_window_days,
            "schedule_candidate_days": self.schedule_candidate_days,
            "astrology_candidate_days": self.astrology_candidate_days,
            "intersection_candidate_days": self.intersection_candidate_days,
            "additional_reduced_days": self.additional_reduced_days,
            "event_dates": [d.isoformat() for d in self.event_dates],
            "astrology_included_events": [d.isoformat() for d in self.astrology_included_events],
            "schedule_included_events": [d.isoformat() for d in self.schedule_included_events],
            "schedule_missed_events": [d.isoformat() for d in self.schedule_missed_events],
            "schedule_missed_count": self.schedule_missed_count,
            "retained_events": [d.isoformat() for d in self.retained_events],
            "retained_count": self.retained_count,
            "additional_missed_events": [d.isoformat() for d in self.additional_missed_events],
            "additional_missed_count": self.additional_missed_count,
        }


def compare_date_sets_with_schedule(
    schedule_dates: set[date] | None,
    astrology_dates: set[date],
    event_dates: Sequence[date | str] = (),
    *,
    technique: str = "astrology",
    total_window_days: int | None = None,
    uncomparable_reason: str = "회사 정기인사 일정 미확인으로 비교 불가",
) -> ScheduleIntersectionMetrics:
    """Compute schedule vs astrology intersection metrics from deduplicated local date sets."""
    events = _coerce_event_dates(event_dates)
    astro_inc = tuple(d for d in events if d in astrology_dates)

    if schedule_dates is None:
        return ScheduleIntersectionMetrics(
            technique=technique,
            comparison_status=STATUS_UNCOMPARABLE,
            status_note=uncomparable_reason,
            total_window_days=total_window_days,
            schedule_candidate_days=None,
            astrology_candidate_days=len(astrology_dates),
            intersection_candidate_days=None,
            additional_reduced_days=None,
            event_dates=events,
            astrology_included_events=astro_inc,
            schedule_included_events=(),
            schedule_missed_events=(),
            retained_events=(),
            additional_missed_events=(),
        )

    inter_dates = schedule_dates & astrology_dates
    sched_days = len(schedule_dates)
    inter_days = len(inter_dates)
    reduced_days = sched_days - inter_days

    sched_inc = tuple(d for d in events if d in schedule_dates)
    sched_miss = tuple(d for d in events if d not in schedule_dates)
    retained = tuple(d for d in events if (d in schedule_dates and d in inter_dates))
    add_missed = tuple(d for d in events if (d in schedule_dates and d not in inter_dates))

    return ScheduleIntersectionMetrics(
        technique=technique,
        comparison_status=STATUS_COMPARABLE,
        status_note="비교 가능",
        total_window_days=total_window_days,
        schedule_candidate_days=sched_days,
        astrology_candidate_days=len(astrology_dates),
        intersection_candidate_days=inter_days,
        additional_reduced_days=reduced_days,
        event_dates=events,
        astrology_included_events=astro_inc,
        schedule_included_events=sched_inc,
        schedule_missed_events=sched_miss,
        retained_events=retained,
        additional_missed_events=add_missed,
    )


def compare_astrology_date_spans_with_schedule(
    schedule_periods: Sequence[tuple[date | str, date | str]] | None,
    astrology_spans: Sequence[tuple[date | str, date | str]],
    event_dates: Sequence[date | str] = (),
    *,
    technique: str = "synthetic",
    window_start: date | str | None = None,
    window_end: date | str | None = None,
) -> ScheduleIntersectionMetrics:
    """Compare inclusive local date spans of a company schedule and astrology candidates.

    Overlapping dates within either ``schedule_periods`` or ``astrology_spans`` are
    deduplicated and counted once. Passing ``schedule_periods=None`` or an empty
    sequence marks the comparison as ``uncomparable`` (비교 불가).
    """
    win_s = _coerce_calendar_date(window_start, "window_start") if window_start is not None else None
    win_e = _coerce_calendar_date(window_end, "window_end") if window_end is not None else None
    if win_s is not None and win_e is not None and win_s > win_e:
        raise ValueError("window_start must not be after window_end.")
    total_days = (win_e - win_s).days + 1 if (win_s is not None and win_e is not None) else None

    astro_dates = _expand_inclusive_date_spans(
        astrology_spans,
        field_name="astrology_spans",
        window_start=win_s,
        window_end=win_e,
    )

    if schedule_periods is None or len(schedule_periods) == 0:
        return compare_date_sets_with_schedule(
            schedule_dates=None,
            astrology_dates=astro_dates,
            event_dates=event_dates,
            technique=technique,
            total_window_days=total_days,
        )

    sched_dates = _expand_inclusive_date_spans(
        schedule_periods,
        field_name="schedule_periods",
        window_start=win_s,
        window_end=win_e,
    )
    return compare_date_sets_with_schedule(
        schedule_dates=sched_dates,
        astrology_dates=astro_dates,
        event_dates=event_dates,
        technique=technique,
        total_window_days=total_days,
    )


@dataclass(frozen=True)
class CareerScheduleComparisonResult:
    """Comparison of all three career_report.py techniques against a company schedule."""

    case_label: str
    query_tz_name: str
    window_start: date
    window_end: date
    total_window_days: int
    comparison_status: str
    schedule_label: str
    schedule_periods: tuple[tuple[date, date], ...]
    event_dates: tuple[date, ...]
    by_technique: tuple[ScheduleIntersectionMetrics, ...]

    def technique(self, name: str) -> ScheduleIntersectionMetrics:
        for item in self.by_technique:
            if item.technique == name:
                return item
        raise KeyError(f"Unknown technique: {name!r}")

    def to_dict(self) -> dict[str, object]:
        return {
            "case_label": self.case_label,
            "query_timezone": self.query_tz_name,
            "window_start": self.window_start.isoformat(),
            "window_end": self.window_end.isoformat(),
            "total_window_days": self.total_window_days,
            "comparison_status": self.comparison_status,
            "schedule_label": self.schedule_label,
            "schedule_periods": [
                {"start_date": s.isoformat(), "end_date": e.isoformat()}
                for s, e in self.schedule_periods
            ],
            "event_dates": [d.isoformat() for d in self.event_dates],
            "by_technique": [t.to_dict() for t in self.by_technique],
        }


def compare_career_report_with_schedule(
    report: CareerReportResult,
    schedule_periods: Sequence[tuple[date | str, date | str]] | None,
    event_dates: Sequence[date | str] = (),
    *,
    window_start: date | str | None = None,
    window_end: date | str | None = None,
    case_label: str = "",
    schedule_label: str = "",
) -> CareerScheduleComparisonResult:
    """Intersect existing career_report.py candidate intervals with a company schedule.

    Converts each technique's merged UTC candidate intervals into local calendar dates
    in ``report.query_tz_name`` using the exact half-open overlap rule ``[s_utc, e_utc)``,
    deduplicating overlapping dates.
    """
    win_s = (
        _coerce_calendar_date(window_start, "window_start")
        if window_start is not None
        else report.query_start_date
    )
    win_e = (
        _coerce_calendar_date(window_end, "window_end")
        if window_end is not None
        else report.query_end_date
    )
    if win_s > win_e:
        raise ValueError("window_start must not be after window_end.")
    if win_s < report.query_start_date or win_e > report.query_end_date:
        raise ValueError(
            f"비교 기간({win_s.isoformat()} ~ {win_e.isoformat()})은 "
            f"리포트 조회 범위({report.query_start_date.isoformat()} ~ "
            f"{report.query_end_date.isoformat()}) 안에 있어야 합니다."
        )

    query_tz = ZoneInfo(report.query_tz_name)
    total_days = (win_e - win_s).days + 1
    parsed_events = _coerce_event_dates(event_dates)

    if schedule_periods is None or len(schedule_periods) == 0:
        parsed_periods: tuple[tuple[date, date], ...] = ()
        sched_dates: set[date] | None = None
        comp_status = STATUS_UNCOMPARABLE
    else:
        parsed_periods = tuple(
            (
                _coerce_calendar_date(s, f"schedule_periods[{i}].start"),
                _coerce_calendar_date(e, f"schedule_periods[{i}].end"),
            )
            for i, (s, e) in enumerate(schedule_periods)
        )
        sched_dates = _expand_inclusive_date_spans(
            parsed_periods,
            field_name="schedule_periods",
            window_start=win_s,
            window_end=win_e,
        )
        comp_status = STATUS_COMPARABLE

    results: list[ScheduleIntersectionMetrics] = []
    for tech in TIMELINE_TECHNIQUES:
        raw_ivs = [
            (ev.observed_start_utc, ev.observed_end_utc)
            for ev in report.career_timing.events
            if ev.technique == tech
        ]
        merged_ivs = _merge_utc_intervals(raw_ivs)
        astro_dates = _utc_intervals_to_local_date_set(
            merged_utc_intervals=merged_ivs,
            query_tz=query_tz,
            window_start=win_s,
            window_end=win_e,
        )
        results.append(
            compare_date_sets_with_schedule(
                schedule_dates=sched_dates,
                astrology_dates=astro_dates,
                event_dates=parsed_events,
                technique=tech,
                total_window_days=total_days,
            )
        )

    return CareerScheduleComparisonResult(
        case_label=case_label,
        query_tz_name=report.query_tz_name,
        window_start=win_s,
        window_end=win_e,
        total_window_days=total_days,
        comparison_status=comp_status,
        schedule_label=schedule_label or ("정기인사 일정 미확인 (비교 불가)" if sched_dates is None else "사전 확인 일정"),
        schedule_periods=parsed_periods,
        event_dates=parsed_events,
        by_technique=tuple(results),
    )


def generate_schedule_comparison_report(
    birth_datetime_str: str | None,
    latitude_deg: float,
    longitude_deg: float,
    birth_tz_name: str,
    start_date: date | str,
    end_date: date | str,
    *,
    query_tz_name: str = "Asia/Seoul",
    schedule_periods: Sequence[tuple[date | str, date | str]] | None = None,
    event_dates: Sequence[date | str] = (),
    window_start: date | str | None = None,
    window_end: date | str | None = None,
    natal_orb_deg: float = 3.0,
    timing_orb_deg: float = 0.5,
    case_label: str = "",
    schedule_label: str = "",
    fold: int | None = None,
    ephemeris_file: str = NATAL_CHART_EPHEMERIS_FILE,
    ephemeris_dir: Path | str = DEFAULT_EPHEMERIS_DIR,
) -> CareerScheduleComparisonResult:
    """Run ``generate_career_report()`` and compare its candidate dates against a company schedule."""
    report = generate_career_report(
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
    return compare_career_report_with_schedule(
        report=report,
        schedule_periods=schedule_periods,
        event_dates=event_dates,
        window_start=window_start,
        window_end=window_end,
        case_label=case_label,
        schedule_label=schedule_label,
    )
