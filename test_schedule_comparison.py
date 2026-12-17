"""Verification and regression tests for company regular-schedule intersection comparison."""

from __future__ import annotations

from datetime import date
import json
import unittest

from schedule_comparison import (
    STATUS_COMPARABLE,
    STATUS_UNCOMPARABLE,
    compare_astrology_date_spans_with_schedule,
    compare_career_report_with_schedule,
    generate_schedule_comparison_report,
)
from ecliptic_calculator import generate_career_report


class ScheduleComparisonTests(unittest.TestCase):
    """Tests for intersecting career_report.py candidate dates with company schedules."""

    def test_synthetic_jan10_20_schedule_dedup_reduction_and_event_classification(self) -> None:
        """Synthetic check: schedule Jan 10-20 (11d), astro Jan 12-15 & 14-17 (6d) -> reduced 5d; 14 kept, 19 extra-miss, 22 sched-miss."""
        schedule = [("2025-01-10", "2025-01-20")]
        astro_spans = [("2025-01-12", "2025-01-15"), ("2025-01-14", "2025-01-17")]

        # Single-event checks: 14 (retained), 19 (additional miss), 22 (schedule miss)
        m14 = compare_astrology_date_spans_with_schedule(
            schedule_periods=schedule,
            astrology_spans=astro_spans,
            event_dates=("2025-01-14",),
        )
        self.assertEqual(m14.comparison_status, STATUS_COMPARABLE)
        self.assertEqual(m14.schedule_candidate_days, 11)
        self.assertEqual(m14.astrology_candidate_days, 6)
        self.assertEqual(m14.intersection_candidate_days, 6)
        self.assertEqual(m14.additional_reduced_days, 5)
        self.assertEqual(m14.retained_events, (date(2025, 1, 14),))
        self.assertEqual(m14.retained_count, 1)
        self.assertEqual(m14.additional_missed_events, ())
        self.assertEqual(m14.additional_missed_count, 0)
        self.assertEqual(m14.schedule_missed_events, ())
        self.assertEqual(m14.schedule_missed_count, 0)

        m19 = compare_astrology_date_spans_with_schedule(
            schedule_periods=schedule,
            astrology_spans=astro_spans,
            event_dates=("2025-01-19",),
        )
        self.assertEqual(m19.schedule_candidate_days, 11)
        self.assertEqual(m19.intersection_candidate_days, 6)
        self.assertEqual(m19.additional_reduced_days, 5)
        self.assertEqual(m19.retained_count, 0)
        self.assertEqual(m19.additional_missed_events, (date(2025, 1, 19),))
        self.assertEqual(m19.additional_missed_count, 1)
        self.assertEqual(m19.schedule_missed_count, 0)

        m22 = compare_astrology_date_spans_with_schedule(
            schedule_periods=schedule,
            astrology_spans=astro_spans,
            event_dates=("2025-01-22",),
        )
        self.assertEqual(m22.retained_count, 0)
        self.assertEqual(m22.additional_missed_count, 0)
        self.assertEqual(m22.schedule_missed_events, (date(2025, 1, 22),))
        self.assertEqual(m22.schedule_missed_count, 1)

        # Combined check with all 3 events simultaneously + overlapping schedule windows
        m_all = compare_astrology_date_spans_with_schedule(
            schedule_periods=[("2025-01-10", "2025-01-16"), ("2025-01-15", "2025-01-20")],
            astrology_spans=astro_spans,
            event_dates=("2025-01-14", "2025-01-19", "2025-01-22"),
        )
        self.assertEqual(m_all.schedule_candidate_days, 11)
        self.assertEqual(m_all.intersection_candidate_days, 6)
        self.assertEqual(m_all.additional_reduced_days, 5)
        self.assertEqual(m_all.retained_events, (date(2025, 1, 14),))
        self.assertEqual(m_all.additional_missed_events, (date(2025, 1, 19),))
        self.assertEqual(m_all.schedule_missed_events, (date(2025, 1, 22),))

    def test_unconfirmed_schedule_marked_uncomparable(self) -> None:
        """Missing/empty company schedule returns uncomparable status with null schedule metrics."""
        for empty_sched in (None, ()):
            res = compare_astrology_date_spans_with_schedule(
                schedule_periods=empty_sched,
                astrology_spans=[("2025-01-12", "2025-01-15")],
                event_dates=("2025-01-14",),
            )
            self.assertEqual(res.comparison_status, STATUS_UNCOMPARABLE)
            self.assertIsNone(res.schedule_candidate_days)
            self.assertIsNone(res.intersection_candidate_days)
            self.assertIsNone(res.additional_reduced_days)
            self.assertIsNone(res.additional_missed_count)
            self.assertIsNone(res.schedule_missed_count)
            self.assertEqual(res.astrology_candidate_days, 4)
            self.assertEqual(res.astrology_included_events, (date(2025, 1, 14),))
            payload = json.loads(json.dumps(res.to_dict(), ensure_ascii=False))
            self.assertEqual(payload["comparison_status"], "uncomparable")
            self.assertIsNone(payload["additional_reduced_days"])
            self.assertIsNone(payload["additional_missed_count"])

    def test_p05_lagarde_reproduction_with_fixed_handover_schedule(self) -> None:
        """P05 Lagarde: schedule 1d -> True SA 1d (reduced 0, miss 0), Naibod 1d (reduced 0, miss 0), SP Moon 0d (reduced 1, additional miss 1)."""
        report = generate_career_report(
            birth_datetime_str="1956-01-01 13:40",
            latitude_deg=48.876897,
            longitude_deg=2.337460,
            birth_tz_name="Europe/Paris",
            start_date="2018-01-01",
            end_date="2020-12-31",
            query_tz_name="Europe/Berlin",
            natal_orb_deg=3.0,
            timing_orb_deg=0.5,
        )

        # Verify both 3-year window (2018~2020) and event year (2019)
        for win_s, win_e, expected_total in (
            ("2018-01-01", "2020-12-31", 1096),
            ("2019-01-01", "2019-12-31", 365),
        ):
            with self.subTest(window=f"{win_s}~{win_e}"):
                comp = compare_career_report_with_schedule(
                    report=report,
                    schedule_periods=[("2019-11-01", "2019-11-01")],
                    event_dates=("2019-11-01",),
                    window_start=win_s,
                    window_end=win_e,
                    case_label="P05 Christine Lagarde",
                    schedule_label="EU Treaty 8-year statutory handover date",
                )
                self.assertEqual(comp.comparison_status, STATUS_COMPARABLE)
                self.assertEqual(comp.total_window_days, expected_total)

                t_true = comp.technique("true_solar_arc")
                self.assertEqual(t_true.schedule_candidate_days, 1)
                self.assertEqual(t_true.intersection_candidate_days, 1)
                self.assertEqual(t_true.additional_reduced_days, 0)
                self.assertEqual(t_true.retained_events, (date(2019, 11, 1),))
                self.assertEqual(t_true.additional_missed_count, 0)
                self.assertEqual(t_true.schedule_missed_count, 0)

                t_naibod = comp.technique("naibod_solar_arc")
                self.assertEqual(t_naibod.schedule_candidate_days, 1)
                self.assertEqual(t_naibod.intersection_candidate_days, 1)
                self.assertEqual(t_naibod.additional_reduced_days, 0)
                self.assertEqual(t_naibod.retained_events, (date(2019, 11, 1),))
                self.assertEqual(t_naibod.additional_missed_count, 0)
                self.assertEqual(t_naibod.schedule_missed_count, 0)

                t_sp = comp.technique("secondary_progressed_moon")
                self.assertEqual(t_sp.schedule_candidate_days, 1)
                self.assertEqual(t_sp.intersection_candidate_days, 0)
                self.assertEqual(t_sp.additional_reduced_days, 1)
                self.assertEqual(t_sp.retained_events, ())
                self.assertEqual(t_sp.additional_missed_events, (date(2019, 11, 1),))
                self.assertEqual(t_sp.additional_missed_count, 1)
                self.assertEqual(t_sp.schedule_missed_count, 0)

        # Also verify uncomparable status on a real CareerReportResult when schedule is None
        uncomp = compare_career_report_with_schedule(
            report=report,
            schedule_periods=None,
            event_dates=("2019-11-01",),
            case_label="P05 Unconfirmed Schedule Check",
        )
        self.assertEqual(uncomp.comparison_status, STATUS_UNCOMPARABLE)
        self.assertIsNone(uncomp.technique("true_solar_arc").additional_reduced_days)
        self.assertEqual(
            uncomp.technique("true_solar_arc").astrology_included_events,
            (date(2019, 11, 1),),
        )


if __name__ == "__main__":
    unittest.main()
