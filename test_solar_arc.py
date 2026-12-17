"""Tests for True Solar Arc direction calculations using Skyfield and JPL DE440s."""

from __future__ import annotations

import unittest
from datetime import datetime, timezone

from skyfield.api import Loader
from skyfield.framelib import ecliptic_frame

from ecliptic_calculator import (
    TROPICAL_YEAR_DAYS,
    calculate_natal_chart,
    calculate_true_solar_arc,
)

SEOUL_LAT = 37.5665
SEOUL_LON = 126.9780


def shortest_angular_diff_deg(a_deg: float, b_deg: float) -> float:
    """Return signed shortest angular difference (a - b) in [-180, 180)."""
    return ((a_deg - b_deg + 180.0) % 360.0) - 180.0


class TrueSolarArcTests(unittest.TestCase):
    """Verify True Solar Arc rules, Sun consistency, and 359° -> 0° wrap-around."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.seoul_natal = calculate_natal_chart(
            local_dt=datetime(2000, 1, 1, 12, 0, 0),
            latitude_deg=SEOUL_LAT,
            longitude_deg=SEOUL_LON,
            tz_name="Asia/Seoul",
        )

    def _direct_sun_longitude_deg(self, utc_dt: datetime) -> float:
        eph_path = self.seoul_natal.ephemeris_path
        load = Loader(str(eph_path.parent))
        ts = load.timescale()
        ephemeris = load(eph_path.name)
        try:
            t = ts.from_datetime(utc_dt)
            _, lon, _ = (
                ephemeris["earth"]
                .at(t)
                .observe(ephemeris["sun"])
                .apparent()
                .frame_latlon(ecliptic_frame)
            )
            return float(lon.degrees % 360.0)
        finally:
            ephemeris.close()

    def test_birth_time_solar_arc_is_zero(self) -> None:
        sa = calculate_true_solar_arc(
            self.seoul_natal,
            datetime(2000, 1, 1, 12, 0, 0),
            tz_name="Asia/Seoul",
        )
        self.assertEqual(sa.days_per_progressed_day, TROPICAL_YEAR_DAYS)
        self.assertEqual(sa.elapsed_days, 0.0)
        self.assertEqual(sa.progressed_days, 0.0)
        self.assertEqual(sa.progressed_utc_datetime, self.seoul_natal.utc_datetime)
        self.assertEqual(sa.solar_arc_deg, 0.0)
        self.assertEqual(len(sa.planets), 10)
        for p in sa.planets:
            self.assertEqual(p.progressed_longitude_deg, p.natal_longitude_deg)
        self.assertEqual(sa.asc.progressed_longitude_deg, self.seoul_natal.asc_longitude_deg)
        self.assertEqual(sa.mc.progressed_longitude_deg, self.seoul_natal.mc_longitude_deg)

    def test_seoul_2026_to_2029_monthly_solar_arc_and_direct_sun_match(self) -> None:
        prev_arc = 0.0
        for year in range(2026, 2030):
            for month in range(1, 13):
                dt = datetime(year, month, 1, 12, 0, 0)
                with self.subTest(date=dt.strftime("%Y-%m-%d")):
                    sa = calculate_true_solar_arc(self.seoul_natal, dt, tz_name="Asia/Seoul")
                    self.assertEqual(sa.ephemeris_path.name, "de440s.bsp")
                    self.assertEqual(sa.days_per_progressed_day, 365.2422)
                    self.assertGreater(sa.solar_arc_deg, prev_arc)
                    prev_arc = sa.solar_arc_deg

                    # Progressed Sun via Solar Arc must match directly computed Sun at progressed UTC
                    direct_sun = self._direct_sun_longitude_deg(sa.progressed_utc_datetime)
                    self.assertAlmostEqual(sa.progressed_sun_longitude_deg, direct_sun, places=12)
                    sun_diff = abs(
                        shortest_angular_diff_deg(
                            sa.planet("sun").progressed_longitude_deg,
                            direct_sun,
                        )
                    )
                    self.assertLess(sun_diff, 1e-12)

                    # Every planet + ASC + MC must shift by exact solar_arc_deg (mod 360)
                    for p in sa.planets:
                        self.assertGreaterEqual(p.progressed_longitude_deg, 0.0)
                        self.assertLess(p.progressed_longitude_deg, 360.0)
                        expected = (p.natal_longitude_deg + sa.solar_arc_deg) % 360.0
                        self.assertLess(
                            abs(shortest_angular_diff_deg(p.progressed_longitude_deg, expected)),
                            1e-12,
                        )
                    for angle in (sa.asc, sa.mc):
                        expected = (angle.natal_longitude_deg + sa.solar_arc_deg) % 360.0
                        self.assertLess(
                            abs(shortest_angular_diff_deg(angle.progressed_longitude_deg, expected)),
                            1e-12,
                        )

    def test_solar_arc_continuity_across_359_to_0_degrees(self) -> None:
        # Case 1: Seoul natal Sun (279.99°) progressed across the 359° -> 0° Vernal Equinox (~2078-2080)
        # 2000 is a leap year (Jan 1 -> Mar 20 = 79.19 days), so progressed UTC crosses 2000-03-20T07:35Z in Mar 2079.
        seoul_cross_dates = [
            datetime(2078, 6, 1, 12, 0, 0),
            datetime(2078, 12, 1, 12, 0, 0),
            datetime(2079, 3, 1, 12, 0, 0),
            datetime(2079, 6, 1, 12, 0, 0),
            datetime(2080, 1, 1, 12, 0, 0),
        ]
        seoul_results = [
            calculate_true_solar_arc(self.seoul_natal, dt, tz_name="Asia/Seoul")
            for dt in seoul_cross_dates
        ]
        # Verify Sun actually crossed from > 358° (2078-06-01) to < 2° (2080-01-01)
        self.assertGreater(seoul_results[0].progressed_sun_longitude_deg, 358.0)
        self.assertGreater(seoul_results[2].progressed_sun_longitude_deg, 359.0)
        self.assertLess(seoul_results[3].progressed_sun_longitude_deg, 1.0)
        self.assertLess(seoul_results[-1].progressed_sun_longitude_deg, 2.0)

        for prev, curr in zip(seoul_results[:-1], seoul_results[1:], strict=True):
            step = curr.solar_arc_deg - prev.solar_arc_deg
            self.assertGreater(step, 0.0)
            self.assertLess(step, 2.0)  # smooth progression without ±360° jump
            direct_sun = self._direct_sun_longitude_deg(curr.progressed_utc_datetime)
            self.assertLess(
                abs(shortest_angular_diff_deg(curr.planet("sun").progressed_longitude_deg, direct_sun)),
                1e-12,
            )

        # Case 2: Natal Sun just below 360° (2000-03-19 12:00 UTC -> Sun ~359.2°),
        # progressing across 359° -> 0° within 1-2 years
        vernal_natal = calculate_natal_chart(
            local_dt=datetime(2000, 3, 19, 12, 0, 0, tzinfo=timezone.utc),
            latitude_deg=SEOUL_LAT,
            longitude_deg=SEOUL_LON,
            tz_name="UTC",
        )
        self.assertGreater(vernal_natal.planet("sun").longitude_deg, 359.0)
        vernal_results = [
            calculate_true_solar_arc(
                vernal_natal,
                datetime(year, 3, 19, 12, 0, 0, tzinfo=timezone.utc),
                tz_name="UTC",
            )
            for year in (2000, 2001, 2002)
        ]
        self.assertEqual(vernal_results[0].solar_arc_deg, 0.0)
        self.assertLess(vernal_results[1].progressed_sun_longitude_deg, 1.0)
        self.assertGreater(vernal_results[1].solar_arc_deg, 0.9)
        self.assertLess(vernal_results[1].solar_arc_deg, 1.1)
        self.assertGreater(vernal_results[2].solar_arc_deg, vernal_results[1].solar_arc_deg)
        self.assertLess(vernal_results[2].solar_arc_deg - vernal_results[1].solar_arc_deg, 1.1)

        # Case 3: Natal Mars (327.67°) in Seoul chart crossing 359° -> 0° around 2031-2032
        sa_2031 = calculate_true_solar_arc(self.seoul_natal, datetime(2031, 6, 1, 12, 0, 0))
        sa_2032 = calculate_true_solar_arc(self.seoul_natal, datetime(2032, 6, 1, 12, 0, 0))
        self.assertGreater(sa_2031.planet("mars").progressed_longitude_deg, 359.0)
        self.assertLess(sa_2032.planet("mars").progressed_longitude_deg, 2.0)
        mars_delta = shortest_angular_diff_deg(
            sa_2032.planet("mars").progressed_longitude_deg,
            sa_2031.planet("mars").progressed_longitude_deg,
        )
        self.assertAlmostEqual(mars_delta, sa_2032.solar_arc_deg - sa_2031.solar_arc_deg, places=12)


if __name__ == "__main__":
    unittest.main()
