"""Regression and specification tests for the C3 Traditional Astrology module."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime, timezone
import io
import json
import unittest
from zoneinfo import ZoneInfo

from ecliptic_calculator import (
    MissingBirthTimeError,
    calculate_natal_chart,
    parse_birth_datetime_strict,
)
from traditional_astrology import (
    HOUSE_SYSTEM_WHOLE_SIGN,
    LITERATURE_NOTE_LILLY_SOLAR_RETURN,
    LITERATURE_REF_LOTS,
    LITERATURE_REF_PROFECTION,
    LITERATURE_REF_WHOLE_SIGN,
    RULE_ID_LOTS,
    RULE_ID_PROFECTION,
    RULE_ID_WHOLE_SIGN,
    SECT_ALTITUDE_TOLERANCE_DEG,
    calculate_annual_profection,
    calculate_annual_profection_from_asc,
    calculate_hellenistic_lots,
    calculate_lots_from_longitudes,
    calculate_whole_sign_career_income_from_longitudes,
    extract_whole_sign_career_income_evidence,
    generate_traditional_report,
    longitude_to_sign_info,
)
import traditional_report


class TraditionalAstrologyTests(unittest.TestCase):
    """Tests for Whole Sign 2/10/11 places, Fortune/Spirit lots, and Annual Profections."""

    def test_brennan_book_example_cancer_asc_profection_cycle(self) -> None:
        """Brennan pp. 536-537: Cancer ASC -> ages 0, 1, 2, 12."""
        birth_dt = datetime(1990, 5, 10, 8, 0, tzinfo=ZoneInfo("UTC"))
        cancer_asc = 95.0  # Cancer 5°
        planets = {
            "moon": 100.0,
            "sun": 50.0,
            "mercury": 40.0,
            "venus": 15.0,
            "mars": 310.0,
            "jupiter": 105.0,
            "saturn": 290.0,
        }

        cases = [
            (date(1990, 5, 10), 0, 1, "Cancer", "moon"),
            (date(1991, 5, 10), 1, 2, "Leo", "sun"),
            (date(1992, 5, 10), 2, 3, "Virgo", "mercury"),
            (date(2002, 5, 10), 12, 1, "Cancer", "moon"),
        ]
        for query_d, exp_age, exp_house, exp_sign, exp_lord in cases:
            with self.subTest(age=exp_age, query_date=query_d.isoformat()):
                res = calculate_annual_profection_from_asc(
                    birth_local_dt=birth_dt,
                    birth_tz_name="UTC",
                    asc_longitude_deg=cancer_asc,
                    query_date_or_dt=query_d,
                    planet_longitudes=planets,
                )
                self.assertEqual(res.completed_age, exp_age)
                self.assertEqual(res.active_house, exp_house)
                self.assertEqual(res.active_sign, exp_sign)
                self.assertEqual(res.lord_of_year_name, exp_lord)
                self.assertIsNotNone(res.lord_of_year)
                self.assertEqual(res.rule_id, RULE_ID_PROFECTION)
                self.assertEqual(res.literature_reference, LITERATURE_REF_PROFECTION)
                self.assertIn("p. 716", res.alternative_literature_note)

    def test_synthetic_lot_angles_day_and_night(self) -> None:
        """ASC 350°, Sun 20°, Moon 40° -> Day F=10°/S=330°, Night F=330°/S=10°."""
        day_res = calculate_lots_from_longitudes(
            asc_longitude_deg=350.0,
            sun_longitude_deg=20.0,
            moon_longitude_deg=40.0,
            sun_altitude_deg=15.0,
        )
        self.assertEqual(day_res.sect, "day")
        self.assertIsNotNone(day_res.fortune)
        self.assertIsNotNone(day_res.spirit)
        self.assertAlmostEqual(day_res.fortune.longitude_deg, 10.0, places=9)
        self.assertEqual(day_res.fortune.sign, "Aries")
        self.assertEqual(day_res.fortune.whole_sign_house, 2)
        self.assertAlmostEqual(day_res.spirit.longitude_deg, 330.0, places=9)
        self.assertEqual(day_res.spirit.sign, "Pisces")
        self.assertEqual(day_res.spirit.whole_sign_house, 1)

        night_res = calculate_lots_from_longitudes(
            asc_longitude_deg=350.0,
            sun_longitude_deg=20.0,
            moon_longitude_deg=40.0,
            sun_altitude_deg=-15.0,
        )
        self.assertEqual(night_res.sect, "night")
        self.assertIsNotNone(night_res.fortune)
        self.assertIsNotNone(night_res.spirit)
        self.assertAlmostEqual(night_res.fortune.longitude_deg, 330.0, places=9)
        self.assertEqual(night_res.fortune.sign, "Pisces")
        self.assertEqual(night_res.fortune.whole_sign_house, 1)
        self.assertAlmostEqual(night_res.spirit.longitude_deg, 10.0, places=9)
        self.assertEqual(night_res.spirit.sign, "Aries")
        self.assertEqual(night_res.spirit.whole_sign_house, 2)

    def test_synthetic_sign_boundaries_and_zero_altitude_indeterminate_lots(self) -> None:
        """Check 29.999999°, 30°, 359.999999°, 360° and 0° Sun altitude indeterminate rule."""
        boundary_cases = [
            (29.999999, 0, "Aries", "양자리"),
            (30.0, 1, "Taurus", "황소자리"),
            (359.999999, 11, "Pisces", "물고기자리"),
            (360.0, 0, "Aries", "양자리"),
        ]
        for deg, exp_idx, exp_en, exp_ko in boundary_cases:
            with self.subTest(longitude=deg):
                norm, sign_idx, sign_en, sign_ko, _ = longitude_to_sign_info(deg)
                self.assertGreaterEqual(norm, 0.0)
                self.assertLess(norm, 360.0)
                self.assertEqual(sign_idx, exp_idx)
                self.assertEqual(sign_en, exp_en)
                self.assertEqual(sign_ko, exp_ko)

        # Sun altitude 0° and within numerical tolerance <= 1e-8° -> both lots null
        for alt in (0.0, SECT_ALTITUDE_TOLERANCE_DEG, -SECT_ALTITUDE_TOLERANCE_DEG):
            res = calculate_lots_from_longitudes(
                asc_longitude_deg=350.0,
                sun_longitude_deg=20.0,
                moon_longitude_deg=40.0,
                sun_altitude_deg=alt,
            )
            self.assertEqual(res.sect, "indeterminate")
            self.assertIsNone(res.fortune)
            self.assertIsNone(res.spirit)
            self.assertIsNotNone(res.indeterminate_reason)
            payload = json.loads(json.dumps(res.to_dict(), ensure_ascii=False))
            self.assertIsNone(payload["fortune"])
            self.assertIsNone(payload["spirit"])
            self.assertEqual(payload["sect"], "indeterminate")

        # Slightly outside tolerance resolves cleanly
        day_edge = calculate_lots_from_longitudes(350.0, 20.0, 40.0, 2e-8)
        night_edge = calculate_lots_from_longitudes(350.0, 20.0, 40.0, -2e-8)
        self.assertEqual(day_edge.sect, "day")
        self.assertEqual(night_edge.sect, "night")

    def test_whole_sign_capricorn_asc_scorpio_mc_empty_tenth_place(self) -> None:
        """Capricorn ASC, Scorpio MC, empty Whole Sign 10th place -> 2H Aq/Sat, 10H Lib/Ven, 11H Sco/Mar."""
        planets = {
            "sun": 236.0,      # Scorpio (11H)
            "moon": 164.0,     # Virgo (9H)
            "mercury": 224.0,  # Scorpio (11H)
            "venus": 160.0,    # Virgo (9H) -> ruler of empty 10H Libra
            "mars": 286.0,     # Capricorn (1H) -> ruler of 11H Scorpio
            "jupiter": 242.0,  # Sagittarius (12H)
            "saturn": 333.0,   # Pisces (3H) -> ruler of 2H Aquarius
        }
        ev = calculate_whole_sign_career_income_from_longitudes(
            asc_longitude_deg=285.0,  # Capricorn
            mc_longitude_deg=221.0,   # Scorpio
            planet_longitudes=planets,
        )
        self.assertEqual(ev.house_system, HOUSE_SYSTEM_WHOLE_SIGN)
        self.assertEqual(ev.rule_id, RULE_ID_WHOLE_SIGN)
        self.assertEqual(ev.literature_reference, LITERATURE_REF_WHOLE_SIGN)

        p2 = ev.place(2)
        self.assertEqual(p2.sign, "Aquarius")
        self.assertEqual(p2.traditional_ruler_name, "saturn")
        self.assertEqual(p2.occupants, ())
        self.assertIsNotNone(p2.traditional_ruler)
        self.assertEqual(p2.traditional_ruler.sign, "Pisces")
        self.assertEqual(p2.traditional_ruler.whole_sign_house, 3)

        p10 = ev.place(10)
        self.assertEqual(p10.sign, "Libra")
        self.assertEqual(p10.occupants, ())
        self.assertEqual(p10.traditional_ruler_name, "venus")
        self.assertIsNotNone(p10.traditional_ruler)
        self.assertEqual(p10.traditional_ruler.sign, "Virgo")
        self.assertEqual(p10.traditional_ruler.whole_sign_house, 9)

        p11 = ev.place(11)
        self.assertEqual(p11.sign, "Scorpio")
        self.assertEqual(p11.traditional_ruler_name, "mars")
        self.assertEqual([o.name for o in p11.occupants], ["sun", "mercury"])
        self.assertIsNotNone(p11.traditional_ruler)
        self.assertEqual(p11.traditional_ruler.sign, "Capricorn")
        self.assertEqual(p11.traditional_ruler.whole_sign_house, 1)

        # Meridian MC separated from Whole Sign 10th place
        self.assertEqual(ev.mc.sign, "Scorpio")
        self.assertEqual(ev.mc.whole_sign_house, 11)
        self.assertFalse(ev.mc_matches_tenth_place)

    def test_birthplace_local_date_boundary_local_and_utc_parity(self) -> None:
        """New York birth: local eve 23:59:59 vs birthday 00:00:00, identical when passed in UTC."""
        ny = ZoneInfo("America/New_York")
        birth_dt = datetime(1935, 11, 19, 10, 30, tzinfo=ny)
        asc_capricorn = 285.677233

        eve_local = datetime(1980, 11, 18, 23, 59, 59, tzinfo=ny)
        bday_local = datetime(1980, 11, 19, 0, 0, 0, tzinfo=ny)
        eve_utc = eve_local.astimezone(timezone.utc)    # 1980-11-19 04:59:59 UTC (next UTC day!)
        bday_utc = bday_local.astimezone(timezone.utc)  # 1980-11-19 05:00:00 UTC

        self.assertEqual(eve_utc.date(), date(1980, 11, 19))

        res_eve_local = calculate_annual_profection_from_asc(
            birth_dt, "America/New_York", asc_capricorn, eve_local
        )
        res_eve_utc = calculate_annual_profection_from_asc(
            birth_dt, "America/New_York", asc_capricorn, eve_utc
        )
        res_bday_local = calculate_annual_profection_from_asc(
            birth_dt, "America/New_York", asc_capricorn, bday_local
        )
        res_bday_utc = calculate_annual_profection_from_asc(
            birth_dt, "America/New_York", asc_capricorn, bday_utc
        )

        self.assertEqual(res_eve_local.completed_age, 44)
        self.assertEqual(res_eve_local.active_house, 9)
        self.assertEqual(res_eve_local.active_sign, "Virgo")
        self.assertEqual(res_eve_utc.completed_age, res_eve_local.completed_age)
        self.assertEqual(res_eve_utc.active_house, res_eve_local.active_house)
        self.assertEqual(res_eve_utc.query_local_date, date(1980, 11, 18))

        self.assertEqual(res_bday_local.completed_age, 45)
        self.assertEqual(res_bday_local.active_house, 10)
        self.assertEqual(res_bday_local.active_sign, "Libra")
        self.assertEqual(res_bday_utc.completed_age, res_bday_local.completed_age)
        self.assertEqual(res_bday_utc.active_house, res_bday_local.active_house)
        self.assertEqual(res_bday_utc.query_local_date, date(1980, 11, 19))

        # Birth day is age 0; instant strictly before birth is rejected
        same_day = calculate_annual_profection_from_asc(
            birth_dt, "America/New_York", asc_capricorn, date(1935, 11, 19)
        )
        self.assertEqual(same_day.completed_age, 0)

        with self.assertRaises(ValueError):
            calculate_annual_profection_from_asc(
                birth_dt,
                "America/New_York",
                asc_capricorn,
                datetime(1935, 11, 19, 10, 29, 59, tzinfo=ny),
            )
        with self.assertRaises(ValueError):
            calculate_annual_profection_from_asc(
                birth_dt, "America/New_York", asc_capricorn, date(1935, 11, 18)
            )

    def test_leap_day_feb29_birthday_boundaries(self) -> None:
        """2000-02-29 birth -> 2001-02-27 (0) -> 02-28 (1), 2004-02-28 (3) -> 02-29 (4)."""
        birth_dt = datetime(2000, 2, 29, 12, 0, tzinfo=ZoneInfo("Asia/Seoul"))
        asc_aries = 10.0

        cases = [
            (date(2001, 2, 27), 0, date(2000, 2, 29), date(2001, 2, 28)),
            (date(2001, 2, 28), 1, date(2001, 2, 28), date(2002, 2, 28)),
            (date(2004, 2, 28), 3, date(2003, 2, 28), date(2004, 2, 29)),
            (date(2004, 2, 29), 4, date(2004, 2, 29), date(2005, 2, 28)),
        ]
        for qd, exp_age, exp_start, exp_end in cases:
            with self.subTest(query_date=qd.isoformat()):
                res = calculate_annual_profection_from_asc(
                    birth_dt, "Asia/Seoul", asc_aries, qd
                )
                self.assertEqual(res.completed_age, exp_age)
                self.assertEqual(res.period_start_date, exp_start)
                self.assertEqual(res.period_end_date, exp_end)
                self.assertTrue(res.period_start_inclusive)
                self.assertFalse(res.period_end_inclusive)

    def test_jack_welch_p01_integration(self) -> None:
        """Jack Welch P01: verify natal ASC/MC, Whole Sign 2/10/11, Lots, and 1981-04-01 Profection."""
        birth_dt = parse_birth_datetime_strict("1935-11-19 10:30", "America/New_York")
        natal = calculate_natal_chart(
            local_dt=birth_dt,
            latitude_deg=42.533333,
            longitude_deg=-70.933333,
            tz_name="America/New_York",
        )

        # 1. Confirm ASC Capricorn & MC Scorpio on existing natal chart
        _, asc_idx, asc_sign, _, _ = longitude_to_sign_info(natal.asc_longitude_deg)
        _, mc_idx, mc_sign, _, _ = longitude_to_sign_info(natal.mc_longitude_deg)
        self.assertEqual(asc_sign, "Capricorn")
        self.assertEqual(asc_idx, 9)
        self.assertEqual(mc_sign, "Scorpio")
        self.assertEqual(mc_idx, 7)

        # 2. Whole Sign career & income evidence
        ws = extract_whole_sign_career_income_evidence(natal)
        self.assertEqual(ws.house_system, "whole_sign")
        self.assertEqual(ws.place(2).sign, "Aquarius")
        self.assertEqual(ws.place(2).traditional_ruler_name, "saturn")
        self.assertEqual(ws.place(10).sign, "Libra")
        self.assertEqual(ws.place(10).traditional_ruler_name, "venus")
        self.assertEqual(ws.place(11).sign, "Scorpio")
        self.assertEqual(ws.place(11).traditional_ruler_name, "mars")
        self.assertEqual(ws.mc.sign, "Scorpio")
        self.assertEqual(ws.mc.whole_sign_house, 11)
        self.assertFalse(ws.mc_matches_tenth_place)

        # 3. Sect & Lots (daytime birth at 10:30 EST -> Sun altitude > 26°)
        lots = calculate_hellenistic_lots(natal, time_uncertainty_minutes=15.0)
        self.assertEqual(lots.sect, "day")
        self.assertGreater(lots.sun_unrefracted_altitude_deg, 20.0)
        self.assertFalse(lots.refraction_applied)
        self.assertTrue(lots.solar_center_used)
        self.assertIsNotNone(lots.fortune)
        self.assertIsNotNone(lots.spirit)
        self.assertIsNotNone(lots.uncertainty_check)
        self.assertFalse(lots.uncertainty_check.crosses_day_night_boundary)
        self.assertEqual(lots.rule_id, RULE_ID_LOTS)
        self.assertEqual(lots.literature_reference, LITERATURE_REF_LOTS)

        # 4. Annual Profection on 1981-04-01
        prof = calculate_annual_profection(
            natal_chart=natal,
            birth_tz_name="America/New_York",
            query_date_or_dt="1981-04-01",
        )
        self.assertEqual(prof.completed_age, 45)
        self.assertEqual(prof.active_house, 10)
        self.assertEqual(prof.active_sign, "Libra")
        self.assertEqual(prof.lord_of_year_name, "venus")
        self.assertIsNotNone(prof.lord_of_year)
        self.assertEqual(prof.lord_of_year.sign, "Libra")
        self.assertEqual(prof.lord_of_year.whole_sign_house, 10)
        self.assertEqual(prof.period_start_date, date(1980, 11, 19))
        self.assertEqual(prof.period_end_date, date(1981, 11, 19))
        self.assertEqual(prof.period_notation, "[1980-11-19, 1981-11-19)")
        self.assertEqual(prof.alternative_literature_note, LITERATURE_NOTE_LILLY_SOLAR_RETURN)

    def test_strict_missing_time_and_cli_execution(self) -> None:
        """Missing birth time is rejected via strict validation; CLI outputs valid JSON & text."""
        with self.assertRaises(MissingBirthTimeError):
            generate_traditional_report(
                birth_datetime_str="1935-11-19",
                latitude_deg=42.533333,
                longitude_deg=-70.933333,
                birth_tz_name="America/New_York",
                query_date_or_dt="1981-04-01",
            )

        err_buf = io.StringIO()
        with redirect_stderr(err_buf):
            rc = traditional_report.main(
                [
                    "--birth-datetime",
                    "1935-11-19",
                    "--lat",
                    "42.533333",
                    "--lon",
                    "-70.933333",
                    "--birth-tz",
                    "America/New_York",
                    "--query-date",
                    "1981-04-01",
                ]
            )
        self.assertEqual(rc, 2)
        self.assertIn("[입력 확인 필요]", err_buf.getvalue())

        out_buf = io.StringIO()
        with redirect_stdout(out_buf):
            rc_ok = traditional_report.main(
                [
                    "--birth-datetime",
                    "1935-11-19 10:30",
                    "--lat",
                    "42.533333",
                    "--lon",
                    "-70.933333",
                    "--birth-tz",
                    "America/New_York",
                    "--query-date",
                    "1981-04-01",
                    "--format",
                    "json",
                ]
            )
        self.assertEqual(rc_ok, 0)
        payload = json.loads(out_buf.getvalue())
        self.assertEqual(payload["whole_sign_career_income"]["house_system"], "whole_sign")
        self.assertEqual(
            payload["whole_sign_career_income"]["places"]["10"]["sign"], "Libra"
        )
        self.assertEqual(
            payload["whole_sign_career_income"]["places"]["10"]["traditional_ruler_name"],
            "venus",
        )
        self.assertEqual(payload["whole_sign_career_income"]["mc"]["whole_sign_house"], 11)
        self.assertEqual(payload["annual_profection"]["completed_age"], 45)
        self.assertEqual(payload["annual_profection"]["period"]["notation"], "[1980-11-19, 1981-11-19)")

    def test_sunrise_uncertainty_crossing_and_indeterminate_sect_preserves_whole_sign_and_profection(
        self,
    ) -> None:
        """At sect boundary, lots are null while Whole Sign & Profection remain available; sunrise uncertainty crosses."""
        # Peabody, MA 1935-11-19 around geometric sunrise (~06:44 EST): ±15m crosses day/night boundary
        sunrise_report = generate_traditional_report(
            birth_datetime_str="1935-11-19 06:44",
            latitude_deg=42.533333,
            longitude_deg=-70.933333,
            birth_tz_name="America/New_York",
            query_date_or_dt="1981-04-01",
            time_uncertainty_minutes=15.0,
        )
        self.assertIsNotNone(sunrise_report.lots.uncertainty_check)
        self.assertTrue(sunrise_report.lots.uncertainty_check.crosses_day_night_boundary)

        # Force indeterminate sect via wide tolerance on the same chart -> lots null, Whole Sign & Profection intact
        indet_report = generate_traditional_report(
            birth_datetime_str="1935-11-19 06:44",
            latitude_deg=42.533333,
            longitude_deg=-70.933333,
            birth_tz_name="America/New_York",
            query_date_or_dt="1981-04-01",
            altitude_tolerance_deg=5.0,
        )
        self.assertEqual(indet_report.lots.sect, "indeterminate")
        self.assertIsNone(indet_report.lots.fortune)
        self.assertIsNone(indet_report.lots.spirit)
        self.assertIsNotNone(indet_report.lots.indeterminate_reason)
        self.assertIsNotNone(indet_report.whole_sign.place(10).traditional_ruler)
        self.assertIsNotNone(indet_report.annual_profection)
        self.assertEqual(indet_report.annual_profection.completed_age, 45)
        d = json.loads(json.dumps(indet_report.to_dict(), ensure_ascii=False))
        self.assertIsNone(d["hellenistic_lots"]["fortune"])
        self.assertIsNone(d["hellenistic_lots"]["spirit"])
        self.assertEqual(d["whole_sign_career_income"]["house_system"], "whole_sign")
        self.assertEqual(d["annual_profection"]["completed_age"], 45)


if __name__ == "__main__":
    unittest.main()
