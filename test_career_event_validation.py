"""Tests for career event date validation, merged coverage %, and control periods."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import subprocess
import sys
import unittest
from zoneinfo import ZoneInfo

from ecliptic_calculator import (
    _count_covered_local_dates,
    generate_career_report,
    validate_career_events_against_report,
)

PROJECT_DIR = Path(__file__).resolve().parent
CLI_SCRIPT = PROJECT_DIR / "career_report.py"


class CareerEventValidationTests(unittest.TestCase):
    """Verify hit/miss checks, overlapping interval merging, null exact distance, and controls."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.seoul_report = generate_career_report(
            birth_datetime_str="2000-01-01 12:00",
            latitude_deg=37.5665,
            longitude_deg=126.9780,
            birth_tz_name="Asia/Seoul",
            start_date="2026-01-01",
            end_date="2029-12-31",
            query_tz_name="Asia/Seoul",
            natal_orb_deg=3.0,
            timing_orb_deg=0.5,
        )

    def test_virtual_dates_hit_miss_and_overlapping_candidate_merge(self) -> None:
        # 2028-01-13: inside 4 overlapping True SA intervals (exact Pluto-Sun 0d), outside Naibod/SP Moon
        # 2026-09-26: inside SP Moon (exact Moon-MC 0d), outside True/Naibod
        # 2026-08-01: outside all 3 techniques (miss)
        val = validate_career_events_against_report(
            report=self.seoul_report,
            event_dates=[date(2028, 1, 13), date(2026, 9, 26), date(2026, 8, 1)],
            control_periods=[
                ("2022~2025 비교기간", "2022-01-01", "2025-12-31"),
                ("2026 상반기 비교", "2026-01-01", "2026-08-31"),
            ],
        )

        # 1. Merged interval check: True SA has 6 raw events in 2026-2029,
        # of which 4 overlap continuously (2027-07-07..2028-12-07) and 2 overlap (2029-05-20..2030-01-01)
        # => merged into ONLY 2 disjoint intervals, strictly < raw sum!
        cov_map = {c.technique: c for c in val.query_coverage}
        true_cov = cov_map["true_solar_arc"]
        self.assertEqual(true_cov.raw_event_count, 6)
        self.assertEqual(true_cov.merged_interval_count, 2)
        self.assertGreater(true_cov.coverage_percent, 0.0)
        self.assertLess(true_cov.coverage_percent, 100.0)
        # Raw sum of the 6 True SA intervals exceeds 1700 days (> 100% of 1461 days);
        # merged coverage MUST stay strictly <= 100% (~51%!)
        raw_days_sum = sum(
            (ev.observed_end_utc - ev.observed_start_utc).total_seconds() / 86400.0
            for ev in self.seoul_report.career_timing.events
            if ev.technique == "true_solar_arc"
        )
        self.assertGreater(raw_days_sum, true_cov.covered_days * 2.0)

        # Naibod has 6 raw events -> 3 merged intervals (2 overlapping in early 2026 + 4 overlapping in 2028-2029)
        naibod_cov = cov_map["naibod_solar_arc"]
        self.assertEqual(naibod_cov.raw_event_count, 6)
        self.assertEqual(naibod_cov.merged_interval_count, 2)

        # SP Moon has 3 events (two overlap in May-Jun 2027) -> 2 merged intervals
        sp_cov = cov_map["secondary_progressed_moon"]
        self.assertEqual(sp_cov.raw_event_count, 3)
        self.assertEqual(sp_cov.merged_interval_count, 2)

        # 2. Check 2028-01-13 (overlapping True SA hit with 4 concurrent aspects, exact dist 0d)
        ev_2028 = {c.technique: c for c in val.event_checks[0].by_technique}
        self.assertTrue(ev_2028["true_solar_arc"].included)
        self.assertEqual(ev_2028["true_solar_arc"].matching_event_count, 4)
        self.assertEqual(ev_2028["true_solar_arc"].nearest_exact_distance_days, 0)
        self.assertFalse(ev_2028["naibod_solar_arc"].included)
        self.assertFalse(ev_2028["secondary_progressed_moon"].included)

        # 3. Check 2026-09-26 (SP Moon exact hit 0d, True/Naibod miss)
        ev_2026_09 = {c.technique: c for c in val.event_checks[1].by_technique}
        self.assertFalse(ev_2026_09["true_solar_arc"].included)
        self.assertFalse(ev_2026_09["naibod_solar_arc"].included)
        self.assertTrue(ev_2026_09["secondary_progressed_moon"].included)
        self.assertEqual(ev_2026_09["secondary_progressed_moon"].nearest_exact_distance_days, 0)

        # 4. Check 2026-08-01 (all 3 techniques miss, all have positive finite nearest exact distance)
        ev_miss = {c.technique: c for c in val.event_checks[2].by_technique}
        for tech in ("true_solar_arc", "naibod_solar_arc", "secondary_progressed_moon"):
            self.assertFalse(ev_miss[tech].included)
            self.assertEqual(ev_miss[tech].matching_event_count, 0)
            self.assertIsNotNone(ev_miss[tech].nearest_exact_distance_days)
            self.assertGreater(ev_miss[tech].nearest_exact_distance_days, 0)

        # 5. Control periods computed cleanly for both external (2022-2025) and sub-window (2026-01..08)
        self.assertEqual(len(val.control_periods), 2)
        for ctrl in val.control_periods:
            self.assertEqual(len(ctrl.by_technique), 3)
            for cov in ctrl.by_technique:
                self.assertGreaterEqual(cov.coverage_percent, 0.0)
                self.assertLessEqual(cov.coverage_percent, 100.0)

    def test_null_nearest_exact_distance_when_no_exact_in_query_window(self) -> None:
        # In 2029-12-01 ~ 2029-12-31 KST:
        # - True SA has sun->saturn (exact Nov 2029, outside) & venus->mc (exact 2030, outside) => included=True, exact=None!
        # - Naibod SA has 0 events => included=False, exact=None!
        # - SP Moon has 0 career events => included=False, exact=None!
        dec_report = generate_career_report(
            birth_datetime_str="2000-01-01 12:00",
            latitude_deg=37.5665,
            longitude_deg=126.9780,
            birth_tz_name="Asia/Seoul",
            start_date="2029-12-01",
            end_date="2029-12-31",
            query_tz_name="Asia/Seoul",
            natal_orb_deg=3.0,
            timing_orb_deg=0.5,
        )
        val = validate_career_events_against_report(dec_report, event_dates=["2029-12-15"])
        payload = json.loads(json.dumps(val.to_dict(), ensure_ascii=False))

        checks = {c["technique"]: c for c in payload["event_checks"][0]["by_technique"]}
        self.assertTrue(checks["true_solar_arc"]["included"])
        self.assertIsNone(checks["true_solar_arc"]["nearest_exact_distance_days"])
        self.assertIsNone(checks["true_solar_arc"]["nearest_exact_utc"])

        self.assertFalse(checks["naibod_solar_arc"]["included"])
        self.assertIsNone(checks["naibod_solar_arc"]["nearest_exact_distance_days"])

        self.assertFalse(checks["secondary_progressed_moon"]["included"])
        self.assertIsNone(checks["secondary_progressed_moon"]["nearest_exact_distance_days"])

    def test_cli_with_event_dates_and_control_period_preserves_json_structure(self) -> None:
        proc = subprocess.run(
            [
                sys.executable,
                str(CLI_SCRIPT),
                "--birth-datetime", "2000-01-01 12:00",
                "--lat", "37.5665",
                "--lon", "126.9780",
                "--birth-tz", "Asia/Seoul",
                "--start-date", "2026-01-01",
                "--end-date", "2029-12-31",
                "--query-tz", "Asia/Seoul",
                "--event-date", "2028-01-13",
                "--event-date", "2026-08-01",
                "--control-period", "2022-01-01:2025-12-31",
                "--format", "json",
            ],
            cwd=str(PROJECT_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["career_timing"]["counts"]["total"], 15)
        self.assertIn("event_validation", data)
        self.assertEqual(len(data["event_validation"]["event_checks"]), 2)
        self.assertEqual(len(data["event_validation"]["control_periods"]), 1)

        # Event date outside query range must fail cleanly with exit code 2
        proc_bad = subprocess.run(
            [
                sys.executable,
                str(CLI_SCRIPT),
                "--birth-datetime", "2000-01-01 12:00",
                "--lat", "37.5665",
                "--lon", "126.9780",
                "--birth-tz", "Asia/Seoul",
                "--start-date", "2026-01-01",
                "--end-date", "2029-12-31",
                "--event-date", "2025-01-01",
            ],
            cwd=str(PROJECT_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(proc_bad.returncode, 2)
        self.assertIn("조회 기간", proc_bad.stderr)

    def test_local_date_coverage_midnight_end_partial_day_and_same_day_dedup(self) -> None:
        kst = ZoneInfo("Asia/Seoul")

        def kst_utc(y: int, m: int, d: int, hh: int = 0, mm: int = 0, ss: int = 0) -> datetime:
            return datetime(y, m, d, hh, mm, ss, tzinfo=kst).astimezone(timezone.utc)

        # 1. Interval ending at EXACT local midnight (2026-03-11 00:00:00 KST) must NOT count 2026-03-11
        midnight_end = [(kst_utc(2026, 3, 10, 9, 0, 0), kst_utc(2026, 3, 11, 0, 0, 0))]
        self.assertEqual(
            _count_covered_local_dates(midnight_end, kst, date(2026, 3, 1), date(2026, 3, 31)),
            1,
        )

        # 2. Interval ending 1 second after midnight (2026-03-11 00:00:01 KST) DOES overlap 2026-03-11 => 2 days
        one_sec_past = [(kst_utc(2026, 3, 10, 9, 0, 0), kst_utc(2026, 3, 11, 0, 0, 1))]
        self.assertEqual(
            _count_covered_local_dates(one_sec_past, kst, date(2026, 3, 1), date(2026, 3, 31)),
            2,
        )

        # 3. Partial-day overlap (only 30 minutes inside one local day) counts as 1 full local day
        partial_day = [(kst_utc(2026, 3, 15, 23, 30, 0), kst_utc(2026, 3, 16, 0, 0, 0))]
        self.assertEqual(
            _count_covered_local_dates(partial_day, kst, date(2026, 3, 1), date(2026, 3, 31)),
            1,
        )

        # 4. Multiple disjoint intervals inside the SAME local day count as ONLY 1 day
        same_day_two_ivs = [
            (kst_utc(2026, 3, 15, 1, 0, 0), kst_utc(2026, 3, 15, 4, 0, 0)),
            (kst_utc(2026, 3, 15, 18, 0, 0), kst_utc(2026, 3, 15, 22, 0, 0)),
        ]
        self.assertEqual(
            _count_covered_local_dates(same_day_two_ivs, kst, date(2026, 3, 1), date(2026, 3, 31)),
            1,
        )

        # 5. Direct day-by-day equivalence with validate_career_events_against_report() on real Seoul data:
        # SP Moon in 2026-09-01 ~ 2026-10-31 KST (Moon-MC enters 2026-09-12 03:05, exits 2026-10-11 13:11)
        # Overlapped dates: Sep 12..Sep 30 (19 days) + Oct 1..Oct 11 (11 days) = 30 local days out of 61!
        sep_oct_report = generate_career_report(
            birth_datetime_str="2000-01-01 12:00",
            latitude_deg=37.5665,
            longitude_deg=126.9780,
            birth_tz_name="Asia/Seoul",
            start_date="2026-09-01",
            end_date="2026-10-31",
            query_tz_name="Asia/Seoul",
            natal_orb_deg=3.0,
            timing_orb_deg=0.5,
        )
        all_days = [date(2026, 9, 1) + timedelta(days=i) for i in range(61)]
        val = validate_career_events_against_report(sep_oct_report, event_dates=all_days)
        sp_cov = next(c for c in val.query_coverage if c.technique == "secondary_progressed_moon")
        sp_included_count = sum(
            1
            for ev_eval in val.event_checks
            for chk in ev_eval.by_technique
            if chk.technique == "secondary_progressed_moon" and chk.included
        )
        self.assertEqual(sp_cov.total_local_days, 61)
        self.assertEqual(sp_cov.covered_local_days, 30)
        self.assertEqual(sp_cov.covered_local_days, sp_included_count)
        self.assertAlmostEqual(sp_cov.date_coverage_percent, (30 / 61) * 100.0, places=10)
        # Date coverage % (30/61 = 49.18%) must exceed continuous time coverage % (~29.42/61 = 48.23%)
        self.assertGreater(sp_cov.date_coverage_percent, sp_cov.coverage_percent)

        # Also verify Seoul 2026-2029 total_local_days == 1461 and JSON fields present
        val_full = validate_career_events_against_report(
            self.seoul_report, event_dates=[date(2028, 1, 13)]
        )
        payload = json.loads(json.dumps(val_full.to_dict(), ensure_ascii=False))
        for cov in payload["query_coverage"]:
            self.assertEqual(cov["total_local_days"], 1461)
            self.assertGreaterEqual(cov["date_coverage_percent"], cov["coverage_percent"])
            self.assertLessEqual(cov["date_coverage_percent"], 100.0)


if __name__ == "__main__":
    unittest.main()
