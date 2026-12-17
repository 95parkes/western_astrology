"""Tests for natal chart reading table (placements, Placidus houses, and natal aspects)."""

from __future__ import annotations

import json
import unittest
from datetime import datetime

from ecliptic_calculator import (
    assign_placidus_house,
    build_natal_reading_table,
    calculate_natal_chart,
)

SEOUL_LAT = 37.5665
SEOUL_LON = 126.9780


class NatalReadingTableTests(unittest.TestCase):
    """Verify zodiac placements, Placidus house assignment, and natal aspects."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.seoul_natal = calculate_natal_chart(
            local_dt=datetime(2000, 1, 1, 12, 0, 0),
            latitude_deg=SEOUL_LAT,
            longitude_deg=SEOUL_LON,
            tz_name="Asia/Seoul",
        )

    def test_seoul_2000_placements_houses_and_mercury_mc_conjunction(self) -> None:
        table = build_natal_reading_table(self.seoul_natal, max_orb_deg=3.0)

        self.assertEqual(len(table.placements), 10)
        self.assertEqual(len(table.angles), 2)
        self.assertEqual(len(table.cusps), 12)
        self.assertEqual(table.max_orb_deg, 3.0)

        # Required Seoul house checks
        self.assertEqual(table.placement("sun").house, 10)
        self.assertEqual(table.placement("sun").sign, "Capricorn")
        self.assertAlmostEqual(table.placement("sun").degree_in_sign, 9.986642, places=5)

        self.assertEqual(table.placement("moon").house, 7)
        self.assertEqual(table.placement("moon").sign, "Scorpio")

        self.assertEqual(table.placement("mercury").house, 9)
        self.assertEqual(table.placement("mercury").sign, "Capricorn")

        self.assertEqual(table.placement("jupiter").house, 1)
        self.assertEqual(table.placement("jupiter").sign, "Aries")

        # Mars (327.67°) sits inside House 12 (322.29° -> 3.38° crossing 360° -> 0°)
        self.assertEqual(table.placement("mars").house, 12)

        # Every unordered pair appears at most once
        pairs = [tuple(sorted((a.body_a, a.body_b))) for a in table.aspects]
        self.assertEqual(len(pairs), len(set(pairs)))
        for asp in table.aspects:
            self.assertNotEqual(asp.body_a, asp.body_b)
            self.assertGreaterEqual(asp.angular_distance_deg, 0.0)
            self.assertLessEqual(asp.angular_distance_deg, 180.0)
            self.assertAlmostEqual(
                asp.orb_deg,
                abs(asp.angular_distance_deg - asp.aspect_angle_deg),
                places=12,
            )
            self.assertLessEqual(asp.orb_deg, 3.0)

        # Mercury-MC conjunction orb ~0.590475°
        merc_mc = [
            asp
            for asp in table.aspects
            if {asp.body_a, asp.body_b} == {"mercury", "mc"}
            and asp.aspect_name == "conjunction"
        ]
        self.assertEqual(len(merc_mc), 1)
        self.assertAlmostEqual(merc_mc[0].orb_deg, 0.590475, places=5)
        self.assertAlmostEqual(merc_mc[0].angular_distance_deg, 0.590475, places=5)

        # JSON serialization round-trip contains calculated placements & aspects
        payload = json.loads(json.dumps(table.to_dict(), ensure_ascii=False))
        self.assertEqual(len(payload["placements"]), 10)
        self.assertEqual(len(payload["cusps"]), 12)
        self.assertEqual(len(payload["aspects"]), len(table.aspects))

    def test_exact_cusp_and_360_to_0_house_assignment(self) -> None:
        cusps = self.seoul_natal.cusps
        # House 12 spans 322.292547° -> 3.378463° (crosses 360° -> 0°)
        self.assertEqual(assign_placidus_house(359.9999, cusps), 12)
        self.assertEqual(assign_placidus_house(0.0, cusps), 12)
        self.assertEqual(assign_placidus_house(360.0, cusps), 12)
        self.assertEqual(assign_placidus_house(3.3784, cusps), 12)

        # Exact equality to cusp h must always map to house h
        for house_num, cusp_lon in enumerate(cusps, start=1):
            self.assertEqual(assign_placidus_house(cusp_lon, cusps), house_num)

        # Also test a Southern Hemisphere chart where House 1 itself crosses 360° -> 0°
        # (Sydney 2000-06-21 12:00 UTC: House 1 = 335.78° -> House 2 = 1.09°)
        sydney = calculate_natal_chart(
            local_dt=datetime(2000, 6, 21, 12, 0, 0),
            latitude_deg=-33.8688,
            longitude_deg=151.2093,
            tz_name="UTC",
        )
        self.assertGreater(sydney.cusp(1), 330.0)
        self.assertLess(sydney.cusp(2), 5.0)
        self.assertEqual(assign_placidus_house(359.5, sydney.cusps), 1)
        self.assertEqual(assign_placidus_house(0.0, sydney.cusps), 1)
        self.assertEqual(assign_placidus_house(0.5, sydney.cusps), 1)
        self.assertEqual(assign_placidus_house(sydney.cusp(2), sydney.cusps), 2)

    def test_custom_orb_and_validation(self) -> None:
        tight = build_natal_reading_table(self.seoul_natal, max_orb_deg=1.0)
        wide = build_natal_reading_table(self.seoul_natal, max_orb_deg=6.0)
        self.assertLessEqual(len(tight.aspects), len(wide.aspects))
        self.assertTrue(all(a.orb_deg <= 1.0 for a in tight.aspects))
        # Mercury-MC (0.59°) must still be present at orb=1.0°
        self.assertTrue(
            any({a.body_a, a.body_b} == {"mercury", "mc"} for a in tight.aspects)
        )

        with self.assertRaises(ValueError):
            build_natal_reading_table(self.seoul_natal, max_orb_deg=-0.1)
        with self.assertRaises(ValueError):
            assign_placidus_house(10.0, (0.0, 30.0))


if __name__ == "__main__":
    unittest.main()
