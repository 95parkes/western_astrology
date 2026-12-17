"""Tests for Naibod Solar Arc calculation and True vs Naibod aspect comparison."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from ecliptic_calculator import (
    NAIBOD_ARC_PER_YEAR_DEG,
    TROPICAL_YEAR_DAYS,
    calculate_naibod_solar_arc,
    calculate_natal_chart,
    find_solar_arc_natal_aspects,
)

SEOUL_LAT = 37.5665
SEOUL_LON = 126.9780
SEOUL_TZ = ZoneInfo("Asia/Seoul")


def shortest_angular_diff_deg(a_deg: float, b_deg: float) -> float:
    return ((a_deg - b_deg + 180.0) % 360.0) - 180.0


class NaibodSolarArcTests(unittest.TestCase):
    """Verify Naibod Solar Arc formula, exact linear inversion, and True vs Naibod diffs."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.seoul_natal = calculate_natal_chart(
            local_dt=datetime(2000, 1, 1, 12, 0, 0),
            latitude_deg=SEOUL_LAT,
            longitude_deg=SEOUL_LON,
            tz_name="Asia/Seoul",
        )

    def test_naibod_formula_and_birth_time_zero(self) -> None:
        # At birth: solar arc must be 0.0 and method == "naibod"
        sa0 = calculate_naibod_solar_arc(
            self.seoul_natal,
            datetime(2000, 1, 1, 12, 0, 0),
            tz_name="Asia/Seoul",
        )
        self.assertEqual(sa0.method, "naibod")
        self.assertEqual(sa0.solar_arc_deg, 0.0)
        self.assertEqual(sa0.progressed_sun_longitude_deg, sa0.natal_sun_longitude_deg)

        # At 2028-01-01 12:00 KST: verify exact linear formula
        target = datetime(2028, 1, 1, 12, 0, 0)
        sa = calculate_naibod_solar_arc(self.seoul_natal, target, tz_name="Asia/Seoul")
        self.assertEqual(sa.method, "naibod")
        expected_elapsed = (
            datetime(2028, 1, 1, 3, 0, 0, tzinfo=timezone.utc) - self.seoul_natal.utc_datetime
        ).total_seconds() / 86400.0
        expected_arc = (expected_elapsed / TROPICAL_YEAR_DAYS) * NAIBOD_ARC_PER_YEAR_DEG
        self.assertAlmostEqual(sa.solar_arc_deg, expected_arc, places=14)
        for p in sa.planets:
            expected_lon = (p.natal_longitude_deg + expected_arc) % 360.0
            self.assertAlmostEqual(p.progressed_longitude_deg, expected_lon, places=12)

    def test_seoul_2026_2029_naibod_pluto_sun_and_linear_inversion(self) -> None:
        start_dt = datetime(2026, 1, 1, 0, 0, 0)
        end_dt = datetime(2029, 12, 31, 23, 59, 59)

        naibod_events = find_solar_arc_natal_aspects(
            natal_chart=self.seoul_natal,
            start_dt=start_dt,
            end_dt=end_dt,
            orb_deg=0.5,
            tz_name="Asia/Seoul",
            method="naibod",
        )
        self.assertGreater(len(naibod_events), 0)

        for ev in naibod_events:
            self.assertEqual(ev.method, "naibod")
            # Verify linear inversion for entry, exact, and exit
            if ev.orb_entry_utc is not None:
                sa_en = calculate_naibod_solar_arc(self.seoul_natal, ev.orb_entry_utc, tz_name="UTC")
                self.assertAlmostEqual(
                    sa_en.solar_arc_deg, ev.target_solar_arc_deg - ev.orb_deg, places=10
                )
            if ev.exact_utc is not None:
                self.assertIsNotNone(ev.exact_residual_deg)
                self.assertLess(abs(ev.exact_residual_deg), 1e-11)
                sa_ex = calculate_naibod_solar_arc(self.seoul_natal, ev.exact_utc, tz_name="UTC")
                self.assertAlmostEqual(sa_ex.solar_arc_deg, ev.target_solar_arc_deg, places=10)
            else:
                self.assertIsNone(ev.exact_residual_deg)
            if ev.orb_exit_utc is not None:
                sa_out = calculate_naibod_solar_arc(self.seoul_natal, ev.orb_exit_utc, tz_name="UTC")
                self.assertAlmostEqual(
                    sa_out.solar_arc_deg, ev.target_solar_arc_deg + ev.orb_deg, places=10
                )

        # Verify SA Pluto conjunct Natal Sun exact date is 2028-12-17 KST
        ps = next(
            ev
            for ev in naibod_events
            if ev.progressed_body == "pluto"
            and ev.natal_body == "sun"
            and ev.aspect_name == "conjunction"
        )
        self.assertAlmostEqual(ps.target_solar_arc_deg, 28.545063, places=5)
        self.assertIsNotNone(ps.exact_utc)
        exact_kst = ps.exact_utc.astimezone(SEOUL_TZ)
        self.assertEqual(exact_kst.date().isoformat(), "2028-12-17")

    def test_true_vs_naibod_comparison_and_method_exclusive_events(self) -> None:
        start_dt = datetime(2026, 1, 1, 0, 0, 0)
        end_dt = datetime(2029, 12, 31, 23, 59, 59)

        # Default method must remain "true"
        default_events = find_solar_arc_natal_aspects(
            self.seoul_natal, start_dt, end_dt, orb_deg=0.5, tz_name="Asia/Seoul"
        )
        self.assertTrue(all(ev.method == "true" for ev in default_events))

        naibod_events = find_solar_arc_natal_aspects(
            self.seoul_natal,
            start_dt,
            end_dt,
            orb_deg=0.5,
            tz_name="Asia/Seoul",
            method="naibod",
        )
        self.assertTrue(all(ev.method == "naibod" for ev in naibod_events))

        true_keys = {(e.progressed_body, e.natal_body, e.directed_angle_deg) for e in default_events}
        naibod_keys = {(e.progressed_body, e.natal_body, e.directed_angle_deg) for e in naibod_events}

        # Both sets overlap strongly, yet each has window-exclusive hits due to ~0.92° arc offset
        self.assertGreater(len(true_keys & naibod_keys), 0)
        self.assertGreater(len(true_keys - naibod_keys), 0)
        self.assertGreater(len(naibod_keys - true_keys), 0)

        # Partial orb without exact under method="naibod"
        ps = next(
            ev
            for ev in naibod_events
            if ev.progressed_body == "pluto"
            and ev.natal_body == "sun"
            and ev.aspect_name == "conjunction"
        )
        assert ps.orb_entry_utc is not None and ps.exact_utc is not None
        partial = [
            ev
            for ev in find_solar_arc_natal_aspects(
                self.seoul_natal,
                ps.orb_entry_utc - timedelta(days=20),
                ps.exact_utc - timedelta(days=20),
                orb_deg=0.5,
                tz_name="UTC",
                method="naibod",
            )
            if ev.progressed_body == "pluto"
            and ev.natal_body == "sun"
            and ev.aspect_name == "conjunction"
        ]
        self.assertEqual(len(partial), 1)
        self.assertEqual(partial[0].method, "naibod")
        self.assertIsNotNone(partial[0].orb_entry_utc)
        self.assertIsNone(partial[0].exact_utc)
        self.assertIsNone(partial[0].orb_exit_utc)

        # Unsupported method raises ValueError
        with self.assertRaises(ValueError):
            find_solar_arc_natal_aspects(
                self.seoul_natal, start_dt, end_dt, method="mean_invalid"
            )


if __name__ == "__main__":
    unittest.main()
