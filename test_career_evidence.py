"""Tests for career/vocation natal chart evidence extraction (MC & 10th house)."""

from __future__ import annotations

import json
import unittest
from datetime import datetime

from ecliptic_calculator import (
    TRADITIONAL_SIGN_RULERS,
    ZODIAC_SIGNS,
    build_natal_reading_table,
    calculate_natal_chart,
    extract_career_natal_evidence,
)

SEOUL_LAT = 37.5665
SEOUL_LON = 126.9780


class CareerNatalEvidenceTests(unittest.TestCase):
    """Verify MC, 10th house, traditional rulership, aspects, and edge cases."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.seoul_natal = calculate_natal_chart(
            local_dt=datetime(2000, 1, 1, 12, 0, 0),
            latitude_deg=SEOUL_LAT,
            longitude_deg=SEOUL_LON,
            tz_name="Asia/Seoul",
        )

    def test_seoul_2000_career_evidence_and_mercury_9h_mc_conjunction(self) -> None:
        table = build_natal_reading_table(self.seoul_natal, max_orb_deg=3.0)
        ev = extract_career_natal_evidence(table)

        self.assertEqual(ev.rulership_system, "traditional")
        self.assertEqual(ev.max_orb_deg, 3.0)

        # MC Capricorn
        self.assertEqual(ev.mc.sign, "Capricorn")
        self.assertEqual(ev.mc.sign_ko, "염소자리")
        self.assertAlmostEqual(ev.mc.longitude_deg, 271.896533, places=5)
        self.assertEqual(ev.tenth_house_cusp_sign, "Capricorn")

        # 10th house planets: Sun only (Mercury is in 9H, NOT 10H)
        self.assertEqual([p.name for p in ev.tenth_house_planets], ["sun"])
        self.assertEqual(ev.tenth_house_planets[0].house, 10)

        # 10th house traditional ruler: Saturn in Taurus, House 1
        self.assertEqual(ev.tenth_house_ruler.name, "saturn")
        self.assertEqual(ev.tenth_house_ruler.sign, "Taurus")
        self.assertEqual(ev.tenth_house_ruler.sign_ko, "황소자리")
        self.assertEqual(ev.tenth_house_ruler.house, 1)

        # MC aspects must show Mercury conjunct MC (~0.590475°) AND Mercury in House 9
        merc_mc = [
            a
            for a in ev.mc_aspects
            if a.other_body == "mercury" and a.aspect_name == "conjunction"
        ]
        self.assertEqual(len(merc_mc), 1)
        self.assertAlmostEqual(merc_mc[0].orb_deg, 0.590475, places=5)
        self.assertEqual(merc_mc[0].other_body_house, 9)

        # Ruler (Saturn) aspects: Sun trine (0.42°, 10H) and Moon opposition (1.60°, 7H)
        ruler_partners = {(a.other_body, a.aspect_name, a.other_body_house) for a in ev.tenth_house_ruler_aspects}
        self.assertIn(("sun", "trine", 10), ruler_partners)
        self.assertIn(("moon", "opposition", 7), ruler_partners)

        # JSON output preserves all fields including Mercury's 9th house & ~0.590475° orb
        payload = json.loads(json.dumps(ev.to_dict(), ensure_ascii=False))
        self.assertEqual(payload["rulership_system"], "traditional")
        self.assertEqual(payload["mc"]["sign"], "Capricorn")
        self.assertEqual([p["name"] for p in payload["tenth_house_planets"]], ["sun"])
        self.assertEqual(payload["tenth_house_ruler"]["name"], "saturn")
        self.assertEqual(payload["tenth_house_ruler"]["sign"], "Taurus")
        self.assertEqual(payload["tenth_house_ruler"]["house"], 1)
        json_merc_mc = [
            a for a in payload["mc_aspects"] if a["other_body"] == "mercury"
        ]
        self.assertEqual(len(json_merc_mc), 1)
        self.assertEqual(json_merc_mc[0]["other_body_house"], 9)
        self.assertAlmostEqual(json_merc_mc[0]["orb_deg"], 0.590475, places=5)

    def test_non_capricorn_rulers_and_empty_tenth_house(self) -> None:
        # 1. Verify all 12 zodiac signs are mapped in TRADITIONAL_SIGN_RULERS
        self.assertEqual(len(TRADITIONAL_SIGN_RULERS), 12)
        for sign_en, _ in ZODIAC_SIGNS:
            self.assertIn(sign_en, TRADITIONAL_SIGN_RULERS)

        # 2. Sydney 2000-06-21 12:00 UTC: MC in Sagittarius -> traditional ruler is Jupiter (not Saturn)
        sydney = calculate_natal_chart(
            local_dt=datetime(2000, 6, 21, 12, 0, 0),
            latitude_deg=-33.8688,
            longitude_deg=151.2093,
            tz_name="UTC",
        )
        ev_sydney = extract_career_natal_evidence(natal_chart=sydney, max_orb_deg=3.0)
        self.assertEqual(ev_sydney.rulership_system, "traditional")
        self.assertEqual(ev_sydney.tenth_house_cusp_sign, "Sagittarius")
        self.assertEqual(ev_sydney.tenth_house_ruler.name, "jupiter")

        # 3. Seoul 2000-01-01 06:00 KST (6 hours earlier): MC in Libra -> ruler is Venus,
        # and House 10 (~181°..213°) has ZERO planets (empty 10th house!)
        seoul_morning = calculate_natal_chart(
            local_dt=datetime(2000, 1, 1, 6, 0, 0),
            latitude_deg=SEOUL_LAT,
            longitude_deg=SEOUL_LON,
            tz_name="Asia/Seoul",
        )
        ev_empty = extract_career_natal_evidence(natal_chart=seoul_morning, max_orb_deg=3.0)
        self.assertEqual(ev_empty.tenth_house_planets, ())
        self.assertEqual(ev_empty.mc.sign, "Libra")
        self.assertEqual(ev_empty.tenth_house_cusp_sign, "Libra")
        self.assertEqual(ev_empty.tenth_house_ruler.name, "venus")
        self.assertEqual(ev_empty.tenth_house_ruler.sign, "Sagittarius")
        self.assertIsInstance(ev_empty.tenth_house_ruler.house, int)

        # Verify custom orb reuse from reading_table (orb=0.5° drops Mercury-MC 0.59°)
        tight_table = build_natal_reading_table(self.seoul_natal, max_orb_deg=0.5)
        ev_tight = extract_career_natal_evidence(tight_table)
        self.assertEqual(ev_tight.max_orb_deg, 0.5)
        self.assertEqual(ev_tight.mc_aspects, ())
        self.assertTrue(
            all(a.orb_deg <= 0.5 for a in ev_tight.tenth_house_ruler_aspects)
        )

    def test_validation_errors(self) -> None:
        table = build_natal_reading_table(self.seoul_natal, max_orb_deg=3.0)
        with self.assertRaises(ValueError):
            extract_career_natal_evidence()
        with self.assertRaises(ValueError):
            extract_career_natal_evidence(table, natal_chart=self.seoul_natal)
        with self.assertRaises(ValueError):
            extract_career_natal_evidence(table, rulership_system="modern")


if __name__ == "__main__":
    unittest.main()
