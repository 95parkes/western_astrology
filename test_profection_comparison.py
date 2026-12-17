"""Regression and verification tests for experimental Profection 10H intersection comparison."""

from __future__ import annotations

from contextlib import redirect_stdout
from datetime import date
import io
import json
import unittest

from profection_comparison import generate_profection_comparison_report
import profection_comparison_report


class ProfectionComparisonTests(unittest.TestCase):
    """Tests for comparing existing promotion candidates with 10H Annual Profection."""

    def test_jack_welch_p01_1981_and_1980_1982_verification(self) -> None:
        """P01 check: 1981 True/Naibod 365->322d (88.22%) with 1981-04-01 included; SP Moon excludes 1981-04-01."""
        comp = generate_profection_comparison_report(
            birth_datetime_str="1935-11-19 10:30",
            latitude_deg=42.533333,
            longitude_deg=-70.933333,
            birth_tz_name="America/New_York",
            start_date="1980-01-01",
            end_date="1982-12-31",
            query_tz_name="America/New_York",
            event_dates=("1981-04-01",),
            natal_orb_deg=3.0,
            timing_orb_deg=0.5,
            case_label="P01 Jack Welch",
        )
        ev_date = date(1981, 4, 1)

        # Overall 1980-01-01 ~ 1982-12-31 (1,096 days)
        ov = comp.overall
        self.assertEqual(ov.total_days, 1096)
        self.assertEqual(ov.profection_only.candidate_days, 365)
        self.assertEqual(ov.profection_only.active_periods, ("[1980-11-19, 1981-11-19)",))
        self.assertEqual(ov.profection_only.included_events, (ev_date,))

        ov_true = ov.technique("true_solar_arc")
        self.assertEqual(ov_true.baseline_days, 1096)
        self.assertEqual(ov_true.intersection_days, 365)
        self.assertEqual(ov_true.reduced_days, 731)
        self.assertEqual(ov_true.intersection_included_events, (ev_date,))
        self.assertEqual(ov_true.excluded_by_intersection_events, ())

        ov_naibod = ov.technique("naibod_solar_arc")
        self.assertEqual(ov_naibod.baseline_days, 1032)
        self.assertEqual(ov_naibod.intersection_days, 365)
        self.assertEqual(ov_naibod.reduced_days, 667)
        self.assertEqual(ov_naibod.intersection_included_events, (ev_date,))
        self.assertEqual(ov_naibod.excluded_by_intersection_events, ())

        ov_sp = ov.technique("secondary_progressed_moon")
        self.assertEqual(ov_sp.baseline_days, 139)
        self.assertEqual(ov_sp.intersection_days, 84)
        self.assertEqual(ov_sp.reduced_days, 55)
        self.assertEqual(ov_sp.baseline_included_events, ())
        self.assertEqual(ov_sp.intersection_included_events, ())
        self.assertEqual(ov_sp.intersection_missed_events, (ev_date,))
        self.assertEqual(ov_sp.already_missed_in_baseline_events, (ev_date,))

        # Event year 1981 (365 days): True & Naibod 365 -> 322d (88.22%), 1981-04-01 included
        self.assertEqual(len(comp.event_years), 1)
        y81 = comp.event_years[0]
        self.assertEqual(y81.total_days, 365)
        self.assertEqual(y81.profection_only.candidate_days, 322)
        self.assertAlmostEqual(y81.profection_only.coverage_percent, (322 / 365) * 100.0, places=6)

        for tech_name in ("true_solar_arc", "naibod_solar_arc"):
            t = y81.technique(tech_name)
            self.assertEqual(t.baseline_days, 365)
            self.assertEqual(t.intersection_days, 322)
            self.assertEqual(t.reduced_days, 43)
            self.assertAlmostEqual(t.intersection_percent, 88.219178, places=4)
            self.assertEqual(t.intersection_included_events, (ev_date,))
            self.assertEqual(t.excluded_by_intersection_events, ())

        y81_sp = y81.technique("secondary_progressed_moon")
        self.assertEqual(y81_sp.baseline_days, 84)
        self.assertEqual(y81_sp.intersection_days, 84)
        self.assertEqual(y81_sp.reduced_days, 0)
        self.assertEqual(y81_sp.intersection_included_events, ())
        self.assertEqual(y81_sp.intersection_missed_events, (ev_date,))

    def test_event_excluded_by_intersection_when_profection_not_10h(self) -> None:
        """When baseline includes event date but Profection 10H is inactive, event is marked excluded_by_intersection."""
        # 1976-12-11 19:00 Asia/Seoul, 2014-06-21 is age 37 -> Profection 2H (not 10H).
        # True SA & Naibod SA include 2014-06-21 alone, so intersection drops 2014-06-21!
        comp = generate_profection_comparison_report(
            birth_datetime_str="1976-12-11 19:00",
            latitude_deg=35.68924,
            longitude_deg=126.88850,
            birth_tz_name="Asia/Seoul",
            start_date="2014-01-01",
            end_date="2014-12-31",
            query_tz_name="Asia/Seoul",
            event_dates=("2014-06-21",),
            natal_orb_deg=3.0,
            timing_orb_deg=0.5,
        )
        ev_date = date(2014, 6, 21)
        ov = comp.overall
        self.assertEqual(ov.profection_only.candidate_days, 0)
        self.assertEqual(ov.profection_only.included_events, ())

        t_true = ov.technique("true_solar_arc")
        self.assertEqual(t_true.baseline_included_events, (ev_date,))
        self.assertEqual(t_true.intersection_days, 0)
        self.assertEqual(t_true.intersection_included_events, ())
        self.assertEqual(t_true.excluded_by_intersection_events, (ev_date,))

        t_naibod = ov.technique("naibod_solar_arc")
        self.assertEqual(t_naibod.baseline_included_events, (ev_date,))
        self.assertEqual(t_naibod.intersection_days, 0)
        self.assertEqual(t_naibod.intersection_included_events, ())
        self.assertEqual(t_naibod.excluded_by_intersection_events, (ev_date,))

        t_sp = ov.technique("secondary_progressed_moon")
        self.assertEqual(t_sp.baseline_included_events, ())
        self.assertEqual(t_sp.excluded_by_intersection_events, ())
        self.assertEqual(t_sp.already_missed_in_baseline_events, (ev_date,))

    def test_cli_json_and_text_output_structure(self) -> None:
        """CLI runs cleanly and serializes expected overall and event_years comparison fields."""
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = profection_comparison_report.main(
                [
                    "--case-label",
                    "P01 Jack Welch",
                    "--birth-datetime",
                    "1935-11-19 10:30",
                    "--lat",
                    "42.533333",
                    "--lon",
                    "-70.933333",
                    "--birth-tz",
                    "America/New_York",
                    "--start-date",
                    "1980-01-01",
                    "--end-date",
                    "1982-12-31",
                    "--query-tz",
                    "America/New_York",
                    "--event-date",
                    "1981-04-01",
                    "--format",
                    "json",
                ]
            )
        self.assertEqual(rc, 0)
        payload = json.loads(buf.getvalue())
        self.assertEqual(payload["overall"]["total_days"], 1096)
        self.assertEqual(payload["event_years"][0]["total_days"], 365)
        y81_techs = {t["technique"]: t for t in payload["event_years"][0]["by_technique"]}
        self.assertEqual(y81_techs["true_solar_arc"]["intersection_days"], 322)
        self.assertEqual(y81_techs["naibod_solar_arc"]["intersection_days"], 322)
        self.assertEqual(y81_techs["secondary_progressed_moon"]["intersection_days"], 84)


if __name__ == "__main__":
    unittest.main()
