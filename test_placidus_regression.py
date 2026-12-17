"""Regression tests comparing Placidus house cusps against Swiss Ephemeris reference values.

External reference values were generated offline in an isolated temporary virtual
environment outside this project using:
    - Engine: Swiss Ephemeris C library 2.10.03 (Python binding: pysweph 2.10.3.6)
    - Function: swisseph.houses_armc(armc, latitude, epsilon, b"P")

This test suite has zero dependency on Swiss Ephemeris and runs directly in the
project's Skyfield-only .venv.
"""

from __future__ import annotations

import unittest
from datetime import datetime, timezone

from ecliptic_calculator import (
    PlacidusCalculationError,
    calculate_asc_mc,
    calculate_placidus_houses,
    calculate_sun_moon_ecliptic_longitudes,
)

REFERENCE_ENGINE = "Swiss Ephemeris C 2.10.03 (pysweph 2.10.3.6, swisseph.houses_armc(..., b'P'))"

# Tolerance: 0.001 arcseconds (~2.78e-7 deg); actual observed max diff is ~1.51e-6 arcsec.
MAX_ALLOWED_ERROR_ARCSEC = 1e-3

REFERENCE_CASES = (
    {
        "name": "Seoul (Northern Hemisphere)",
        "utc_datetime": datetime(2000, 1, 1, 3, 0, 0, tzinfo=timezone.utc),
        "latitude_deg": 37.5665,
        "longitude_deg": 126.9780,
        "expected_armc_deg": 272.06693922594087,
        "expected_true_obliquity_deg": 23.437679040149053,
        "swisseph_cusps_deg": (
            3.378463431370201,
            42.83388491655272,
            69.72940099062713,
            91.8965329270676,
            114.36119114871167,
            142.29254682132108,
            183.3784634313702,
            222.83388491655273,
            249.72940099062714,
            271.8965329270676,
            294.36119114871167,
            322.2925468213211,
        ),
    },
    {
        "name": "Sydney (Southern Hemisphere)",
        "utc_datetime": datetime(2000, 6, 21, 12, 0, 0, tzinfo=timezone.utc),
        "latitude_deg": -33.8688,
        "longitude_deg": 151.2093,
        "expected_armc_deg": 241.1982040538374,
        "expected_true_obliquity_deg": 23.43795604858779,
        "swisseph_cusps_deg": (
            335.77889536690344,
            1.0937690941669511,
            30.652835261981668,
            63.23213482628785,
            96.24004727675919,
            127.40389162268349,
            155.7788953669035,
            181.09376909416696,
            210.65283526198166,
            243.23213482628788,
            276.2400472767592,
            307.4038916226835,
        ),
    },
)


def shortest_angular_diff_deg(computed_deg: float, reference_deg: float) -> float:
    """Return signed shortest angular difference (computed - reference) in [-180, 180)."""
    return ((computed_deg - reference_deg + 180.0) % 360.0) - 180.0


class PlacidusRegressionTests(unittest.TestCase):
    """Verify Skyfield Placidus house cusps against recorded Swiss Ephemeris values."""

    def test_placidus_matches_swisseph_reference_cases(self) -> None:
        for case in REFERENCE_CASES:
            with self.subTest(case=case["name"]):
                asc_mc = calculate_asc_mc(
                    utc_dt=case["utc_datetime"],
                    latitude_deg=case["latitude_deg"],
                    longitude_deg=case["longitude_deg"],
                )
                self.assertAlmostEqual(asc_mc.armc_deg, case["expected_armc_deg"], places=12)
                self.assertAlmostEqual(
                    asc_mc.true_obliquity_deg,
                    case["expected_true_obliquity_deg"],
                    places=12,
                )

                result = calculate_placidus_houses(
                    utc_dt=case["utc_datetime"],
                    latitude_deg=case["latitude_deg"],
                    longitude_deg=case["longitude_deg"],
                )
                self.assertEqual(len(result.cusps), 12)
                self.assertEqual(result.cusp(1), asc_mc.asc_longitude_deg)
                self.assertEqual(result.cusp(10), asc_mc.mc_longitude_deg)

                for house_num, (computed, reference) in enumerate(
                    zip(result.cusps, case["swisseph_cusps_deg"], strict=True),
                    start=1,
                ):
                    self.assertGreaterEqual(computed, 0.0)
                    self.assertLess(computed, 360.0)
                    diff_arcsec = abs(shortest_angular_diff_deg(computed, reference)) * 3600.0
                    self.assertLess(
                        diff_arcsec,
                        MAX_ALLOWED_ERROR_ARCSEC,
                        msg=(
                            f"{case['name']} House {house_num}: "
                            f"computed={computed:.12f}°, ref={reference:.12f}°, "
                            f"diff={diff_arcsec:.6e}\" ({REFERENCE_ENGINE})"
                        ),
                    )

                for house_num in range(1, 7):
                    opp_diff = (result.cusp(house_num + 6) - result.cusp(house_num)) % 360.0
                    self.assertAlmostEqual(opp_diff, 180.0, places=12)

    def test_existing_seoul_sun_moon_unchanged(self) -> None:
        sm = calculate_sun_moon_ecliptic_longitudes(
            local_dt=datetime(2000, 1, 1, 12, 0, 0),
            tz_name="Asia/Seoul",
        )
        self.assertEqual(sm.utc_datetime, datetime(2000, 1, 1, 3, 0, 0, tzinfo=timezone.utc))
        self.assertAlmostEqual(sm.sun_longitude_deg, 279.9866419582893, places=10)
        self.assertAlmostEqual(sm.moon_longitude_deg, 218.80484822029914, places=10)

    def test_polar_circle_and_non_convergence_errors(self) -> None:
        utc_dt = datetime(2000, 1, 1, 3, 0, 0, tzinfo=timezone.utc)
        for lat in (67.0, -67.0):
            with self.assertRaises(PlacidusCalculationError):
                calculate_placidus_houses(utc_dt, lat, 126.9780)

        with self.assertRaises(PlacidusCalculationError):
            calculate_placidus_houses(
                utc_dt,
                37.5665,
                126.9780,
                max_iterations=1,
                tolerance_rad=1e-15,
            )


if __name__ == "__main__":
    unittest.main()
