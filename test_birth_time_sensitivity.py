"""Tests for B4 birth-time sensitivity comparison and calculation limitation guidance."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import json
import unittest
from zoneinfo import ZoneInfo

import birth_time_sensitivity as bts
from ecliptic_calculator import (
    PlacidusCalculationError,
    TIMELINE_TECHNIQUES,
    _merge_utc_intervals,
    generate_career_report,
)
from profection_comparison import _utc_intervals_to_local_date_set
from test_web_app import _dispatch_http, _post_api


class BirthTimeSensitivityTests(unittest.TestCase):
    """Verify B4 sensitivity comparison, time/angle/date boundaries, and calculation limitations."""

    def test_default_disabled_mode_and_html_controls(self) -> None:
        """Default UI shows '비교 안 함' + ±5/15/30/60 options; offset=0 preserves B3 single report."""
        status, _, body, _ = _dispatch_http("GET", "/")
        self.assertEqual(status, 200)
        html_text = body.decode("utf-8")
        self.assertIn('<option value="0" selected>비교 안 함</option>', html_text)
        self.assertIn('<option value="5">±5분</option>', html_text)
        self.assertIn('<option value="15">±15분</option>', html_text)
        self.assertIn('<option value="30">±30분</option>', html_text)
        self.assertIn('<option value="60">±60분</option>', html_text)

        st, data, logs = _post_api(
            {
                "birth_date": "2000-01-01",
                "birth_time": "12:00",
                "lat": "37.5665",
                "lon": "126.9780",
                "birth_tz": "Asia/Seoul",
                "start_date": "2026-01-01",
                "end_date": "2029-12-31",
                "query_tz": "Asia/Seoul",
                "natal_orb": "3.0",
                "timing_orb": "0.5",
                "time_offset_minutes": "0",
            }
        )
        self.assertEqual(st, 200)
        self.assertIsNone(data["time_sensitivity"])
        self.assertEqual(data["report_json"]["career_timing"]["counts"]["total"], 15)
        self.assertNotIn("2000-01-01", logs)

        # Invalid offset value rejected cleanly
        st_bad, err_bad, _ = _post_api(
            {
                "birth_date": "2000-01-01",
                "birth_time": "12:00",
                "lat": "37.5665",
                "lon": "126.9780",
                "birth_tz": "Asia/Seoul",
                "start_date": "2026-01-01",
                "end_date": "2029-12-31",
                "query_tz": "Asia/Seoul",
                "time_offset_minutes": "45",
            }
        )
        self.assertEqual(st_bad, 400)
        self.assertIn("time_offset_minutes", err_bad["field_errors"])

    def test_seoul_15min_sensitivity_matches_independent_engine_and_shows_10h_and_date_shifts(
        self,
    ) -> None:
        """Seoul 2000-01-01 12:00 ±15min: matches independent engine runs and shifts 10H & candidate days."""
        st, web_data, logs = _post_api(
            {
                "birth_date": "2000-01-01",
                "birth_time": "12:00",
                "lat": "37.5665",
                "lon": "126.9780",
                "birth_tz": "Asia/Seoul",
                "start_date": "2026-01-01",
                "end_date": "2029-12-31",
                "query_tz": "Asia/Seoul",
                "natal_orb": "3.0",
                "timing_orb": "0.5",
                "time_offset_minutes": "15",
            }
        )
        self.assertEqual(st, 200)
        self.assertNotIn("2000-01-01", logs)
        self.assertNotIn("37.5665", logs)

        # Base single-report JSON remains untouched (15 events)
        self.assertEqual(web_data["report_json"]["career_timing"]["counts"]["total"], 15)

        sens = web_data["time_sensitivity"]
        self.assertIsNotNone(sens)
        self.assertTrue(sens["enabled"])
        self.assertEqual(sens["offset_minutes"], 15)
        self.assertEqual(sens["disclaimer"], bts.SENSITIVITY_DISCLAIMER_KO)
        self.assertFalse(sens["has_unavailable_column"])

        # Independent engine calculation for the three exact timestamps
        independent = {
            "early": generate_career_report(
                "2000-01-01T11:45:00+09:00", 37.5665, 126.9780, "Asia/Seoul",
                "2026-01-01", "2029-12-31", "Asia/Seoul", 3.0, 0.5,
            ),
            "center": generate_career_report(
                "2000-01-01T12:00:00+09:00", 37.5665, 126.9780, "Asia/Seoul",
                "2026-01-01", "2029-12-31", "Asia/Seoul", 3.0, 0.5,
            ),
            "late": generate_career_report(
                "2000-01-01T12:15:00+09:00", 37.5665, 126.9780, "Asia/Seoul",
                "2026-01-01", "2029-12-31", "Asia/Seoul", 3.0, 0.5,
            ),
        }

        cols = {c["key"]: c for c in sens["columns"]}
        self.assertEqual([c["key"] for c in sens["columns"]], ["early", "center", "late"])

        for key, ref_report in independent.items():
            col = cols[key]
            self.assertEqual(col["status"], "ok")
            self.assertEqual(col["utc_offset"], "UTC+09:00")
            self.assertAlmostEqual(
                col["asc"]["longitude_deg"], ref_report.natal_chart.asc_longitude_deg, places=6
            )
            self.assertAlmostEqual(
                col["mc"]["longitude_deg"], ref_report.career_evidence.mc.longitude_deg, places=6
            )
            self.assertEqual(
                [p["name"] for p in col["tenth_house_planets"]],
                [p.name for p in ref_report.career_evidence.tenth_house_planets],
            )
            self.assertEqual(
                col["tenth_house_ruler"]["name"],
                ref_report.career_evidence.tenth_house_ruler.name,
            )
            self.assertEqual(col["total_events"], len(ref_report.career_timing.events))

            # Candidate date sets match independent engine counts
            ref_date_sets = bts.extract_technique_local_date_sets(ref_report)
            base_date_sets = bts.extract_technique_local_date_sets(independent["center"])
            for tech in TIMELINE_TECHNIQUES:
                t_info = col["techniques"][tech]
                self.assertEqual(t_info["candidate_days"], len(ref_date_sets[tech]))
                self.assertEqual(t_info["common_days"], len(base_date_sets[tech] & ref_date_sets[tech]))
                self.assertEqual(t_info["added_days"], len(ref_date_sets[tech] - base_date_sets[tech]))
                self.assertEqual(t_info["dropped_days"], len(base_date_sets[tech] - ref_date_sets[tech]))

        # Concrete 10H & 0°/360° ASC sensitivity verified on Seoul ±15min
        self.assertTrue(sens["change_highlights"]["asc_sign_changed"])
        self.assertTrue(sens["change_highlights"]["mc_sign_changed"])
        self.assertTrue(sens["change_highlights"]["tenth_house_planets_changed"])
        self.assertTrue(sens["change_highlights"]["tenth_house_ruler_changed"])
        self.assertTrue(sens["change_highlights"]["candidate_dates_changed"])

        # Early ASC (~357.23°) vs Center ASC (~3.38°): shortest circular diff is ~ -6.15°, not +353.85°
        self.assertLess(cols["early"]["asc"]["delta_from_center_deg"], -5.0)
        self.assertGreater(cols["early"]["asc"]["delta_from_center_deg"], -7.0)
        self.assertEqual(cols["early"]["mc"]["sign_ko"], "사수자리")
        self.assertEqual(cols["center"]["mc"]["sign_ko"], "염소자리")
        self.assertEqual(cols["early"]["tenth_house_ruler"]["name"], "jupiter")
        self.assertEqual(cols["center"]["tenth_house_ruler"]["name"], "saturn")
        self.assertEqual([p["name"] for p in cols["early"]["tenth_house_planets"]], ["sun", "mercury"])

        # Events with no exact inside query window preserve null + exact_status_text
        center_naibod_events = cols["center"]["techniques"]["naibod_solar_arc"]["events"]
        no_exact_ev = [e for e in center_naibod_events if not e["has_exact_in_query"]]
        self.assertGreater(len(no_exact_ev), 0)
        for ev in no_exact_ev:
            self.assertIsNone(ev["exact_query_tz"])
            self.assertEqual(ev["exact_status_text"], bts.NO_EXACT_IN_QUERY_KO)

    def test_midnight_and_dst_transition_boundaries(self) -> None:
        """Midnight, DST fall-back, and DST spring-forward shifts preserve exact UTC elapsed minutes & offsets."""
        # 1. Midnight crossing: 2000-01-01 00:10 KST ±30min -> 1999-12-31 23:40 / 00:10 / 00:40
        st_mid, data_mid, _ = _post_api(
            {
                "birth_date": "2000-01-01",
                "birth_time": "00:10",
                "lat": "37.5665",
                "lon": "126.9780",
                "birth_tz": "Asia/Seoul",
                "start_date": "2026-01-01",
                "end_date": "2026-06-30",
                "query_tz": "Asia/Seoul",
                "time_offset_minutes": "30",
            }
        )
        self.assertEqual(st_mid, 200)
        mid_cols = data_mid["time_sensitivity"]["columns"]
        self.assertEqual(mid_cols[0]["local_datetime_display"], "1999-12-31 23:40")
        self.assertEqual(mid_cols[0]["utc_offset"], "UTC+09:00")
        self.assertEqual(mid_cols[1]["local_datetime_display"], "2000-01-01 00:10")
        self.assertEqual(mid_cols[2]["local_datetime_display"], "2000-01-01 00:40")
        self._assert_exact_utc_deltas(mid_cols, (-30, 0, 30))

        # 2. DST fall-back crossing: 2023-11-05 01:30 America/New_York (fold=0, -04:00) ±60min
        #    -> 00:30 UTC-04:00 / 01:30 UTC-04:00 / 01:30 UTC-05:00
        st_fb, data_fb, _ = _post_api(
            {
                "birth_date": "2023-11-05",
                "birth_time": "01:30",
                "fold": "0",
                "lat": "40.7128",
                "lon": "-74.0060",
                "birth_tz": "America/New_York",
                "start_date": "2026-01-01",
                "end_date": "2026-06-30",
                "query_tz": "America/New_York",
                "time_offset_minutes": "60",
            }
        )
        self.assertEqual(st_fb, 200)
        fb_cols = data_fb["time_sensitivity"]["columns"]
        self.assertEqual(
            [(c["local_datetime_display"], c["utc_offset"]) for c in fb_cols],
            [
                ("2023-11-05 00:30", "UTC-04:00"),
                ("2023-11-05 01:30", "UTC-04:00"),
                ("2023-11-05 01:30", "UTC-05:00"),
            ],
        )
        self._assert_exact_utc_deltas(fb_cols, (-60, 0, 60))

        # 3. DST spring-forward crossing: 2023-03-12 01:45 America/New_York (-05:00) ±30min
        #    -> 01:15 UTC-05:00 / 01:45 UTC-05:00 / 03:15 UTC-04:00 (2:xx skipped)
        st_sf, data_sf, _ = _post_api(
            {
                "birth_date": "2023-03-12",
                "birth_time": "01:45",
                "lat": "40.7128",
                "lon": "-74.0060",
                "birth_tz": "America/New_York",
                "start_date": "2026-01-01",
                "end_date": "2026-06-30",
                "query_tz": "America/New_York",
                "time_offset_minutes": "30",
            }
        )
        self.assertEqual(st_sf, 200)
        sf_cols = data_sf["time_sensitivity"]["columns"]
        self.assertEqual(
            [(c["local_datetime_display"], c["utc_offset"]) for c in sf_cols],
            [
                ("2023-03-12 01:15", "UTC-05:00"),
                ("2023-03-12 01:45", "UTC-05:00"),
                ("2023-03-12 03:15", "UTC-04:00"),
            ],
        )
        self._assert_exact_utc_deltas(sf_cols, (-30, 0, 30))

    def _assert_exact_utc_deltas(self, cols: list[dict], expected_minutes: tuple[int, int, int]) -> None:
        center_utc = datetime.fromisoformat(cols[1]["utc_datetime_iso"])
        for col, exp_min in zip(cols, expected_minutes):
            cur_utc = datetime.fromisoformat(col["utc_datetime_iso"])
            actual_min = (cur_utc - center_utc).total_seconds() / 60.0
            self.assertAlmostEqual(actual_min, exp_min, places=6)
            self.assertEqual(col["actual_delta_minutes"], exp_min)

    def test_circular_angle_wrap_and_overlapping_candidate_date_deduplication(self) -> None:
        """Shortest circular diff handles 359°<->1° as ±2°; overlapping candidate spans count once."""
        self.assertAlmostEqual(bts.signed_circular_diff_deg(1.0, 359.0), 2.0, places=9)
        self.assertAlmostEqual(bts.signed_circular_diff_deg(359.0, 1.0), -2.0, places=9)
        self.assertAlmostEqual(bts.signed_circular_diff_deg(0.0, 360.0), 0.0, places=9)
        self.assertAlmostEqual(bts.signed_circular_diff_deg(357.232, 3.378), -6.146, places=6)

        # Synthetic overlapping UTC intervals in Asia/Seoul (UTC+9):
        # Base: Jan 10 00:00..Jan 13 00:00 (Jan 10, 11, 12) + overlapping Jan 11 12:00..Jan 14 12:00 (Jan 11..14)
        #   -> deduplicated 5 days: Jan 10, 11, 12, 13, 14
        # Variant: Jan 12 06:00..Jan 16 00:00 (Jan 12..15) + overlapping Jan 13 00:00..Jan 15 23:00 (Jan 13..15)
        #   -> deduplicated 4 days: Jan 12, 13, 14, 15
        kst = ZoneInfo("Asia/Seoul")
        base_merged = _merge_utc_intervals(
            [
                (
                    datetime(2027, 1, 10, 0, 0, tzinfo=kst).astimezone(timezone.utc),
                    datetime(2027, 1, 13, 0, 0, tzinfo=kst).astimezone(timezone.utc),
                ),
                (
                    datetime(2027, 1, 11, 12, 0, tzinfo=kst).astimezone(timezone.utc),
                    datetime(2027, 1, 14, 12, 0, tzinfo=kst).astimezone(timezone.utc),
                ),
            ]
        )
        var_merged = _merge_utc_intervals(
            [
                (
                    datetime(2027, 1, 12, 6, 0, tzinfo=kst).astimezone(timezone.utc),
                    datetime(2027, 1, 16, 0, 0, tzinfo=kst).astimezone(timezone.utc),
                ),
                (
                    datetime(2027, 1, 13, 0, 0, tzinfo=kst).astimezone(timezone.utc),
                    datetime(2027, 1, 15, 23, 0, tzinfo=kst).astimezone(timezone.utc),
                ),
            ]
        )
        base_dates = _utc_intervals_to_local_date_set(
            base_merged, kst, date(2027, 1, 1), date(2027, 1, 31)
        )
        var_dates = _utc_intervals_to_local_date_set(
            var_merged, kst, date(2027, 1, 1), date(2027, 1, 31)
        )
        diff = bts.compare_local_date_sets(base_dates, var_dates)
        self.assertEqual(len(base_dates), 5)
        self.assertEqual(diff["candidate_days"], 4)
        self.assertEqual(diff["common_days"], 3)  # Jan 12, 13, 14
        self.assertEqual(diff["added_days"], 1)   # Jan 15
        self.assertEqual(diff["dropped_days"], 2)  # Jan 10, 11
        self.assertEqual(diff["added_spans"], ["2027-01-15"])
        self.assertEqual(diff["dropped_spans"], ["2027-01-10~2027-01-11"])

    def test_missing_birth_time_polar_limitation_and_partial_column_unavailable_never_zero(
        self,
    ) -> None:
        """Missing time guidance, polar Placidus limitation (no PII), and partial column failure != 0 days."""
        # 1. Missing birth time exact required guidance & no raw birth date leaked
        st_miss, err_miss, logs_miss = _post_api(
            {
                "birth_date": "1995-07-19",
                "birth_time": "",
                "lat": "37.5665",
                "lon": "126.9780",
                "birth_tz": "Asia/Seoul",
                "start_date": "2026-01-01",
                "end_date": "2026-12-31",
                "query_tz": "Asia/Seoul",
            }
        )
        self.assertEqual(st_miss, 400)
        self.assertIn(
            "출생시각을 확인하면 원형 차트와 승진·보직 참고 타임라인을 계산할 수 있습니다",
            err_miss["field_errors"]["birth_time"],
        )
        self.assertNotIn("1995-07-19", json.dumps(err_miss, ensure_ascii=False))
        self.assertNotIn("1995-07-19", logs_miss)

        # 2. Polar circle latitude (Tromsø 69.6492°N): Placidus limitation guidance, no raw coordinates echoed
        st_pol, err_pol, logs_pol = _post_api(
            {
                "birth_date": "2000-01-01",
                "birth_time": "12:00",
                "lat": "69.6492",
                "lon": "18.9553",
                "birth_tz": "Europe/Oslo",
                "start_date": "2026-01-01",
                "end_date": "2026-12-31",
                "query_tz": "Europe/Oslo",
                "time_offset_minutes": "15",
            }
        )
        self.assertEqual(st_pol, 422)
        self.assertIn("lat", err_pol["field_errors"])
        self.assertEqual(err_pol["limitation"]["code"], "placidus_polar_undefined")
        self.assertIn("Placidus", err_pol["limitation"]["reason"])
        self.assertIn("하우스 체계 자동 전환을 지원하지 않습니다", err_pol["limitation"]["action_guidance"])
        err_pol_dump = json.dumps(err_pol, ensure_ascii=False)
        self.assertNotIn("69.6492", err_pol_dump)
        self.assertNotIn("18.9553", err_pol_dump)
        self.assertNotIn("2000-01-01", err_pol_dump)
        self.assertNotIn("69.6492", logs_pol)

        # 3. Partial comparison column failure: only the failed column is 'unavailable' and NEVER counted as 0 days
        center_report = generate_career_report(
            "2000-01-01 12:00", 37.5665, 126.9780, "Asia/Seoul",
            "2026-01-01", "2026-12-31", "Asia/Seoul", 3.0, 0.5,
        )

        def _fail_only_late(*, birth_datetime_str: str, **kwargs):
            if "12:15" in birth_datetime_str:
                raise PlacidusCalculationError("Placidus intermediate cusp failed to converge")
            return generate_career_report(birth_datetime_str=birth_datetime_str, **kwargs)

        partial = bts.build_birth_time_sensitivity(
            center_report,
            15,
            report_builder=_fail_only_late,
        )
        self.assertTrue(partial["has_unavailable_column"])
        self.assertEqual(partial["unavailable_columns"], ["late"])
        cols = {c["key"]: c for c in partial["columns"]}
        self.assertEqual(cols["early"]["status"], "ok")
        self.assertEqual(cols["center"]["status"], "ok")
        self.assertEqual(cols["late"]["status"], "unavailable")
        self.assertEqual(cols["late"]["limitation"]["code"], "placidus_non_convergence")
        self.assertIsNone(cols["late"]["total_events"])
        for tech in TIMELINE_TECHNIQUES:
            t_late = cols["late"]["techniques"][tech]
            self.assertEqual(t_late["status"], "unavailable")
            self.assertIsNone(t_late["candidate_days"])
            self.assertIsNone(t_late["common_days"])
            self.assertIsNone(t_late["added_days"])
            self.assertIsNone(t_late["dropped_days"])
            self.assertIsNone(t_late["event_count"])


if __name__ == "__main__":
    unittest.main()
