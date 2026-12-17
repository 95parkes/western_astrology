"""Tests for tropical natal chart calculation using Skyfield and JPL DE440s.

External chart reference values were generated offline in an isolated temporary
virtual environment outside this project using:
    - Engine: Swiss Ephemeris C library 2.10.03 (pysweph 2.10.3.6)
    - Planets: swe.calc(JD_TT=2451544.6257428704, body, FLG_MOSEPH)
      (Moshier ephemeris, tropical, geocentric apparent)
    - Houses: swe.houses(JD_UT1=2451544.625004113, 37.5665, 126.9780, b"P")

This test suite has zero dependency on Swiss Ephemeris and runs directly in the
project's Skyfield-only .venv.
"""

from __future__ import annotations

import unittest
from datetime import datetime, timezone

from ecliptic_calculator import (
    NATAL_PLANET_TARGETS,
    calculate_asc_mc,
    calculate_natal_chart,
    calculate_placidus_houses,
    calculate_sun_moon_ecliptic_longitudes,
)

SEOUL_LAT = 37.5665
SEOUL_LON = 126.9780

# Swiss Ephemeris C 2.10.03 (Moshier FLG_MOSEPH, TT = 2000-01-01 03:00:00 UTC + 64.184s)
SWISSEPH_MOSEPH_SEOUL_2000_PLANETS_DEG = {
    "sun": 279.98664337,
    "moon": 218.80491425,
    "mercury": 271.30605644,
    "venus": 241.11249339,
    "mars": 327.67244083,
    "jupiter": 25.23798214,
    "saturn": 40.40324667,
    "uranus": 314.79037553,
    "neptune": 303.17965811,
    "pluto": 251.44150867,
}

# Swiss Ephemeris C 2.10.03 swe.houses(JD_UT1=2451544.625004113, 37.5665, 126.9780, b'P')
SWISSEPH_SEOUL_2000_CUSPS_DEG = (
    3.37846365,
    42.83388503,
    69.72940110,
    91.89653307,
    114.36119134,
    142.29254710,
    183.37846365,
    222.83388503,
    249.72940110,
    271.89653307,
    294.36119134,
    322.29254710,
)


def shortest_angular_diff_arcsec(computed_deg: float, reference_deg: float) -> float:
    """Return signed shortest angular difference (computed - reference) in arcseconds."""
    diff_deg = ((computed_deg - reference_deg + 180.0) % 360.0) - 180.0
    return diff_deg * 3600.0


class NatalChartTests(unittest.TestCase):
    """Verify full natal chart calculation on JPL DE440s and boundary dates."""

    def test_seoul_2000_natal_chart_and_external_reference(self) -> None:
        chart = calculate_natal_chart(
            local_dt=datetime(2000, 1, 1, 12, 0, 0),
            latitude_deg=SEOUL_LAT,
            longitude_deg=SEOUL_LON,
            tz_name="Asia/Seoul",
        )

        self.assertEqual(chart.ephemeris_path.name, "de440s.bsp")
        self.assertEqual(chart.utc_datetime, datetime(2000, 1, 1, 3, 0, 0, tzinfo=timezone.utc))
        self.assertEqual(len(chart.planets), 10)
        self.assertEqual(len(chart.cusps), 12)

        # Verify exact target names & NAIF IDs
        expected_meta = [(name, target, naif_id) for name, target, naif_id in NATAL_PLANET_TARGETS]
        actual_meta = [(p.name, p.ephemeris_target, p.naif_id) for p in chart.planets]
        self.assertEqual(actual_meta, expected_meta)

        # Verify all 10 planets agree with Swiss Ephemeris Moshier within 0.5 arcseconds
        for planet in chart.planets:
            self.assertGreaterEqual(planet.longitude_deg, 0.0)
            self.assertLess(planet.longitude_deg, 360.0)
            ref_deg = SWISSEPH_MOSEPH_SEOUL_2000_PLANETS_DEG[planet.name]
            diff_as = abs(shortest_angular_diff_arcsec(planet.longitude_deg, ref_deg))
            self.assertLess(
                diff_as,
                0.5,
                msg=f"{planet.name}: computed={planet.longitude_deg:.6f}°, ref={ref_deg:.6f}°, diff={diff_as:.4f}\"",
            )

        # Verify ASC/MC and all 12 Placidus cusps agree with Swiss Ephemeris (JD_UT1) within 0.01 arcseconds
        self.assertEqual(chart.cusp(1), chart.asc_longitude_deg)
        self.assertEqual(chart.cusp(10), chart.mc_longitude_deg)
        for house_num, (computed, ref_deg) in enumerate(
            zip(chart.cusps, SWISSEPH_SEOUL_2000_CUSPS_DEG, strict=True),
            start=1,
        ):
            diff_as = abs(shortest_angular_diff_arcsec(computed, ref_deg))
            self.assertLess(
                diff_as,
                0.01,
                msg=f"House {house_num}: computed={computed:.6f}°, ref={ref_deg:.6f}°, diff={diff_as:.4f}\"",
            )

        # Verify legacy functions remain unchanged and consistent
        legacy_sm = calculate_sun_moon_ecliptic_longitudes(
            local_dt=datetime(2000, 1, 1, 12, 0, 0),
            tz_name="Asia/Seoul",
        )
        self.assertEqual(legacy_sm.ephemeris_path.name, "de421.bsp")
        self.assertLess(
            abs(shortest_angular_diff_arcsec(chart.planet("sun").longitude_deg, legacy_sm.sun_longitude_deg)),
            0.001,
        )
        self.assertLess(
            abs(shortest_angular_diff_arcsec(chart.planet("moon").longitude_deg, legacy_sm.moon_longitude_deg)),
            0.001,
        )

        legacy_am = calculate_asc_mc(chart.utc_datetime, SEOUL_LAT, SEOUL_LON)
        legacy_pl = calculate_placidus_houses(chart.utc_datetime, SEOUL_LAT, SEOUL_LON)
        self.assertEqual(chart.asc_longitude_deg, legacy_am.asc_longitude_deg)
        self.assertEqual(chart.mc_longitude_deg, legacy_am.mc_longitude_deg)
        self.assertEqual(chart.cusps, legacy_pl.cusps)

    def test_de440s_boundary_dates_1900_and_2100(self) -> None:
        boundary_cases = (
            ("1900-01-01 UTC", datetime(1900, 1, 1, 0, 0, 0, tzinfo=timezone.utc), "UTC"),
            ("1900-01-01 Seoul", datetime(1900, 1, 1, 12, 0, 0), "Asia/Seoul"),
            ("2100-12-31 Seoul", datetime(2100, 12, 31, 12, 0, 0), "Asia/Seoul"),
            ("2100-12-31 UTC", datetime(2100, 12, 31, 23, 59, 59, tzinfo=timezone.utc), "UTC"),
        )
        for label, dt, tz_name in boundary_cases:
            with self.subTest(case=label):
                chart = calculate_natal_chart(
                    local_dt=dt,
                    latitude_deg=SEOUL_LAT,
                    longitude_deg=SEOUL_LON,
                    tz_name=tz_name,
                )
                self.assertEqual(chart.ephemeris_path.name, "de440s.bsp")
                self.assertEqual(len(chart.planets), 10)
                self.assertEqual(len(chart.cusps), 12)
                for p in chart.planets:
                    self.assertGreaterEqual(p.longitude_deg, 0.0)
                    self.assertLess(p.longitude_deg, 360.0)
                for h in chart.cusps:
                    self.assertGreaterEqual(h, 0.0)
                    self.assertLess(h, 360.0)
                self.assertEqual(chart.cusp(1), chart.asc_longitude_deg)
                self.assertEqual(chart.cusp(10), chart.mc_longitude_deg)
                for house_num in range(1, 7):
                    opp_diff = (chart.cusp(house_num + 6) - chart.cusp(house_num)) % 360.0
                    self.assertAlmostEqual(opp_diff, 180.0, places=12)


if __name__ == "__main__":
    unittest.main()
