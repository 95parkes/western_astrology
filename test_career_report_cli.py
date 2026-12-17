"""Tests for the career_report CLI and strict birth datetime validation."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import unittest

from ecliptic_calculator import (
    AmbiguousLocalTimeError,
    MissingBirthTimeError,
    parse_birth_datetime_strict,
)

PROJECT_DIR = Path(__file__).resolve().parent
CLI_SCRIPT = PROJECT_DIR / "career_report.py"


class CareerReportCliTests(unittest.TestCase):
    """Verify CLI execution, Seoul reproduction, non-Seoul case, and error guidance."""

    def _run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(CLI_SCRIPT), *args],
            cwd=str(PROJECT_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

    def test_seoul_example_reproduces_15_events_and_json_null_boundaries(self) -> None:
        proc = self._run_cli(
            "--birth-datetime", "2000-01-01 12:00",
            "--lat", "37.5665",
            "--lon", "126.9780",
            "--birth-tz", "Asia/Seoul",
            "--start-date", "2026-01-01",
            "--end-date", "2029-12-31",
            "--query-tz", "Asia/Seoul",
            "--format", "json",
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        data = json.loads(proc.stdout)

        # Settings & timezones explicitly recorded
        self.assertEqual(data["birth_info"]["birth_timezone"], "Asia/Seoul")
        self.assertEqual(data["settings"]["birth_timezone"], "Asia/Seoul")
        self.assertEqual(data["settings"]["query_timezone"], "Asia/Seoul")
        self.assertEqual(data["settings"]["natal_orb_deg"], 3.0)
        self.assertEqual(data["settings"]["timing_orb_deg"], 0.5)

        # Exact counts: 15 (True 6, Naibod 6, SP Moon 3)
        counts = data["career_timing"]["counts"]
        self.assertEqual(counts["true_solar_arc"], 6)
        self.assertEqual(counts["naibod_solar_arc"], 6)
        self.assertEqual(counts["secondary_progressed_moon"], 3)
        self.assertEqual(counts["total"], 15)

        # Verify observed_period vs actual_boundaries separation and null preservation
        events = data["career_timing"]["events"]
        venus_mc = next(
            ev
            for ev in events
            if ev["technique"] == "true_solar_arc"
            and ev["progressed_body"] == "venus"
            and ev["natal_body"] == "mc"
        )
        self.assertIsNotNone(venus_mc["actual_boundaries"]["orb_entry_utc"])
        self.assertIsNone(venus_mc["actual_boundaries"]["exact_utc"])
        self.assertIsNone(venus_mc["actual_boundaries"]["orb_exit_utc"])
        self.assertIsNotNone(venus_mc["observed_period"]["start_utc"])
        self.assertEqual(
            venus_mc["observed_period"]["end_utc"],
            data["settings"]["query_end_utc"],
        )

        # Text output also includes all 3 sections cleanly
        proc_txt = self._run_cli(
            "--birth-datetime", "2000-01-01 12:00",
            "--lat", "37.5665",
            "--lon", "126.9780",
            "--birth-tz", "Asia/Seoul",
            "--start-date", "2026-01-01",
            "--end-date", "2029-12-31",
            "--query-tz", "Asia/Seoul",
            "--format", "text",
        )
        self.assertEqual(proc_txt.returncode, 0, msg=proc_txt.stderr)
        self.assertIn("Total=15: True SA=6, Naibod SA=6, SP Moon=3", proc_txt.stdout)
        self.assertIn("True vs Naibod Solar Arc Side-by-Side Comparison", proc_txt.stdout)

    def test_non_seoul_birth_case_with_separate_birth_and_query_timezones(self) -> None:
        # New York birth (America/New_York), queried in Asia/Seoul, custom orbs
        proc = self._run_cli(
            "--birth-datetime", "1995-07-15 14:30",
            "--lat", "40.7128",
            "--lon", "-74.0060",
            "--birth-tz", "America/New_York",
            "--start-date", "2026-01-01",
            "--end-date", "2029-12-31",
            "--query-tz", "Asia/Seoul",
            "--natal-orb", "4.0",
            "--timing-orb", "0.75",
            "--format", "json",
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["birth_info"]["birth_timezone"], "America/New_York")
        self.assertEqual(data["settings"]["query_timezone"], "Asia/Seoul")
        self.assertEqual(data["birth_info"]["utc_datetime"], "1995-07-15T18:30:00+00:00")
        self.assertEqual(data["settings"]["natal_orb_deg"], 4.0)
        self.assertEqual(data["settings"]["timing_orb_deg"], 0.75)
        self.assertEqual(data["career_natal_evidence"]["rulership_system"], "traditional")
        self.assertGreater(data["career_timing"]["counts"]["total"], 0)

    def test_missing_birth_time_and_ambiguous_dst_messages(self) -> None:
        # 1. Omitted --birth-datetime
        proc_missing = self._run_cli(
            "--lat", "37.5665",
            "--lon", "126.9780",
            "--birth-tz", "Asia/Seoul",
            "--start-date", "2026-01-01",
            "--end-date", "2029-12-31",
        )
        self.assertNotEqual(proc_missing.returncode, 0)
        self.assertIn("출생일시", proc_missing.stderr)

        # 2. Date-only --birth-datetime without HH:MM
        proc_date_only = self._run_cli(
            "--birth-datetime", "2000-01-01",
            "--lat", "37.5665",
            "--lon", "126.9780",
            "--birth-tz", "Asia/Seoul",
            "--start-date", "2026-01-01",
            "--end-date", "2029-12-31",
        )
        self.assertNotEqual(proc_date_only.returncode, 0)
        self.assertIn("출생시각", proc_date_only.stderr)

        # 3. Ambiguous DST fall-back time (America/New_York 2024-11-03 01:30 occurs twice)
        proc_ambig = self._run_cli(
            "--birth-datetime", "2024-11-03 01:30",
            "--lat", "40.7128",
            "--lon", "-74.0060",
            "--birth-tz", "America/New_York",
            "--start-date", "2026-01-01",
            "--end-date", "2026-12-31",
        )
        self.assertNotEqual(proc_ambig.returncode, 0)
        self.assertIn("두 순간", proc_ambig.stderr)
        self.assertIn("fold=0", proc_ambig.stderr)
        self.assertIn("fold=1", proc_ambig.stderr)

        # Disambiguating with fold=0 vs fold=1 yields two distinct UTC instants
        dt0 = parse_birth_datetime_strict("2024-11-03 01:30", "America/New_York", fold=0)
        dt1 = parse_birth_datetime_strict("2024-11-03 01:30", "America/New_York", fold=1)
        self.assertEqual(dt0.isoformat(), "2024-11-03T01:30:00-04:00")
        self.assertEqual(dt1.isoformat(), "2024-11-03T01:30:00-05:00")

        # 4. Non-existent DST spring-forward gap
        with self.assertRaises(AmbiguousLocalTimeError):
            parse_birth_datetime_strict("2024-03-10 02:30", "America/New_York")

        # 5. Direct MissingBirthTimeError check
        with self.assertRaises(MissingBirthTimeError):
            parse_birth_datetime_strict(None, "Asia/Seoul")


if __name__ == "__main__":
    unittest.main()
