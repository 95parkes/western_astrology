"""Tests for Secondary Progression (10 planetary tropical longitudes, Skyfield + DE440s)."""

from __future__ import annotations

import unittest
from datetime import datetime

from ecliptic_calculator import (
    NATAL_PLANET_TARGETS,
    TROPICAL_YEAR_DAYS,
    calculate_natal_chart,
    calculate_secondary_progression,
    calculate_true_solar_arc,
)

SEOUL_LAT = 37.5665
SEOUL_LON = 126.9780


def shortest_angular_diff_deg(a_deg: float, b_deg: float) -> float:
    return ((a_deg - b_deg + 180.0) % 360.0) - 180.0


class SecondaryProgressionTests(unittest.TestCase):
    """Verify Secondary Progression 10-planet longitudes against natal chart and True Solar Arc."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.seoul_natal = calculate_natal_chart(
            local_dt=datetime(2000, 1, 1, 12, 0, 0),
            latitude_deg=SEOUL_LAT,
            longitude_deg=SEOUL_LON,
            tz_name="Asia/Seoul",
        )

    def test_birth_time_matches_natal_chart_all_10_planets(self) -> None:
        sp = calculate_secondary_progression(
            self.seoul_natal,
            datetime(2000, 1, 1, 12, 0, 0),
            tz_name="Asia/Seoul",
        )
        self.assertEqual(sp.ephemeris_path.name, "de440s.bsp")
        self.assertEqual(sp.days_per_progressed_day, TROPICAL_YEAR_DAYS)
        self.assertEqual(sp.elapsed_days, 0.0)
        self.assertEqual(sp.progressed_days, 0.0)
        self.assertEqual(sp.progressed_utc_datetime, self.seoul_natal.utc_datetime)
        self.assertEqual(len(sp.planets), 10)

        expected_meta = [(n, t, nid) for n, t, nid in NATAL_PLANET_TARGETS]
        actual_meta = [(p.name, p.ephemeris_target, p.naif_id) for p in sp.planets]
        self.assertEqual(actual_meta, expected_meta)

        for natal_p, sp_p in zip(self.seoul_natal.planets, sp.planets, strict=True):
            self.assertEqual(sp_p.name, natal_p.name)
            self.assertEqual(sp_p.longitude_deg, natal_p.longitude_deg)

    def test_seoul_2026_2029_monthly_sp_sun_matches_true_solar_arc(self) -> None:
        moon_longitudes: list[float] = []
        for year in range(2026, 2030):
            for month in range(1, 13):
                dt = datetime(year, month, 1, 12, 0, 0)
                with self.subTest(date=dt.strftime("%Y-%m-%d")):
                    sp = calculate_secondary_progression(
                        self.seoul_natal, dt, tz_name="Asia/Seoul"
                    )
                    sa = calculate_true_solar_arc(
                        self.seoul_natal, dt, tz_name="Asia/Seoul"
                    )
                    self.assertEqual(sp.progressed_utc_datetime, sa.progressed_utc_datetime)
                    self.assertEqual(sp.ephemeris_path.name, "de440s.bsp")
                    self.assertEqual(len(sp.planets), 10)
                    for p in sp.planets:
                        self.assertGreaterEqual(p.longitude_deg, 0.0)
                        self.assertLess(p.longitude_deg, 360.0)

                    # Secondary progressed Sun must match True Solar Arc Sun identically
                    sun_diff = abs(
                        shortest_angular_diff_deg(
                            sp.planet("sun").longitude_deg,
                            sa.planet("sun").progressed_longitude_deg,
                        )
                    )
                    self.assertLess(sun_diff, 1e-12)
                    moon_longitudes.append(sp.planet("moon").longitude_deg)

        # SP Moon advances ~1°/month (~12-14°/year), total ~48-55° over 47 months (distinct from SA Moon's ~4°)
        total_moon_motion = sum(
            (b - a) % 360.0
            for a, b in zip(moon_longitudes[:-1], moon_longitudes[1:], strict=True)
        )
        self.assertGreater(total_moon_motion, 45.0)
        self.assertLess(total_moon_motion, 60.0)

    def test_invalid_conversion_rate_raises(self) -> None:
        with self.assertRaises(ValueError):
            calculate_secondary_progression(
                self.seoul_natal,
                datetime(2026, 1, 1, 12, 0, 0),
                days_per_progressed_day=0.0,
            )


if __name__ == "__main__":
    unittest.main()
