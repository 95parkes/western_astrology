"""Tests for career timing table combining career natal evidence and aspect timeline."""

from __future__ import annotations

import json
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from ecliptic_calculator import (
    build_aspect_timeline,
    build_career_timing_table,
    build_natal_reading_table,
    calculate_natal_chart,
    extract_career_natal_evidence,
)

SEOUL_LAT = 37.5665
SEOUL_LON = 126.9780
SEOUL_TZ = ZoneInfo("Asia/Seoul")


class CareerTimingTableTests(unittest.TestCase):
    """Verify career target filtering, multi-reason merging, True/Naibod pairing, and empty 10H."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.seoul_natal = calculate_natal_chart(
            local_dt=datetime(2000, 1, 1, 12, 0, 0),
            latitude_deg=SEOUL_LAT,
            longitude_deg=SEOUL_LON,
            tz_name="Asia/Seoul",
        )

    def test_seoul_2026_2029_career_targets_key_events_and_comparisons(self) -> None:
        reading = build_natal_reading_table(self.seoul_natal, max_orb_deg=3.0)
        evidence = extract_career_natal_evidence(reading)
        timeline = build_aspect_timeline(
            natal_chart=self.seoul_natal,
            start_dt=datetime(2026, 1, 1, 0, 0, 0),
            end_dt=datetime(2029, 12, 31, 23, 59, 59),
            orb_deg=0.5,
            tz_name="Asia/Seoul",
        )
        career_timing = build_career_timing_table(evidence, timeline)

        # Targets must be MC, Sun (10H planet), Saturn (10H ruler)
        self.assertEqual(
            dict(career_timing.target_bodies),
            {
                "mc": ("MC",),
                "sun": ("10하우스 천체",),
                "saturn": ("10하우스 주인",),
            },
        )
        self.assertGreater(len(career_timing.events), 0)
        self.assertTrue(
            all(ev.natal_body in {"mc", "sun", "saturn"} for ev in career_timing.events)
        )

        # Chronological order preserved
        for prev, curr in zip(career_timing.events[:-1], career_timing.events[1:], strict=True):
            self.assertLessEqual(prev.observed_start_utc, curr.observed_start_utc)

        # Required key event 1: True SA Pluto conjunct Natal Sun (2028-01-13 KST)
        pluto_sun_true = [
            ev
            for ev in career_timing.events
            if ev.technique == "true_solar_arc"
            and ev.progressed_body == "pluto"
            and ev.natal_body == "sun"
            and ev.aspect_name == "conjunction"
        ]
        self.assertEqual(len(pluto_sun_true), 1)
        self.assertEqual(pluto_sun_true[0].selection_reasons, ("10하우스 천체",))
        self.assertIsNotNone(pluto_sun_true[0].exact_utc)
        self.assertEqual(
            pluto_sun_true[0].exact_utc.astimezone(SEOUL_TZ).date().isoformat(),
            "2028-01-13",
        )

        # Required key event 2: SP Moon sextile Natal MC (2026-09-26 KST)
        sp_moon_mc = [
            ev
            for ev in career_timing.events
            if ev.technique == "secondary_progressed_moon"
            and ev.progressed_body == "moon"
            and ev.natal_body == "mc"
            and ev.aspect_name == "sextile"
        ]
        self.assertEqual(len(sp_moon_mc), 1)
        self.assertEqual(sp_moon_mc[0].selection_reasons, ("MC",))
        self.assertIsNotNone(sp_moon_mc[0].exact_utc)
        self.assertEqual(
            sp_moon_mc[0].exact_utc.astimezone(SEOUL_TZ).date().isoformat(),
            "2026-09-26",
        )

        # Orb-only events (exact_utc is None) must still be included (e.g., True SA venus->mc conj)
        orb_only = [ev for ev in career_timing.events if ev.exact_utc is None]
        self.assertGreater(len(orb_only), 0)
        self.assertTrue(
            any(
                ev.technique == "true_solar_arc"
                and ev.progressed_body == "venus"
                and ev.natal_body == "mc"
                and ev.aspect_name == "conjunction"
                for ev in orb_only
            )
        )

        # Side-by-side True vs Naibod comparison includes Pluto->Sun conjunction with both sides
        pluto_sun_cmp = [
            c
            for c in career_timing.solar_arc_comparisons
            if c.progressed_body == "pluto"
            and c.natal_body == "sun"
            and c.directed_angle_deg == 0.0
        ]
        self.assertEqual(len(pluto_sun_cmp), 1)
        self.assertIsNotNone(pluto_sun_cmp[0].true_event)
        self.assertIsNotNone(pluto_sun_cmp[0].naibod_event)
        self.assertIsNotNone(pluto_sun_cmp[0].exact_diff_days)
        self.assertAlmostEqual(pluto_sun_cmp[0].exact_diff_days, 339.01, places=1)

        # JSON serialization round-trip
        payload = json.loads(json.dumps(career_timing.to_dict(), ensure_ascii=False))
        self.assertEqual(len(payload["events"]), len(career_timing.events))
        self.assertEqual(
            len(payload["solar_arc_comparisons"]),
            len(career_timing.solar_arc_comparisons),
        )

    def test_empty_tenth_house_still_returns_mc_and_ruler_contacts(self) -> None:
        # Seoul 2000-01-01 06:00 KST: MC in Libra, 10H is EMPTY, traditional ruler is Venus
        seoul_morning = calculate_natal_chart(
            local_dt=datetime(2000, 1, 1, 6, 0, 0),
            latitude_deg=SEOUL_LAT,
            longitude_deg=SEOUL_LON,
            tz_name="Asia/Seoul",
        )
        evidence = extract_career_natal_evidence(natal_chart=seoul_morning, max_orb_deg=3.0)
        self.assertEqual(evidence.tenth_house_planets, ())
        self.assertEqual(evidence.tenth_house_ruler.name, "venus")

        timeline = build_aspect_timeline(
            natal_chart=seoul_morning,
            start_dt=datetime(2026, 1, 1, 0, 0, 0),
            end_dt=datetime(2029, 12, 31, 23, 59, 59),
            orb_deg=0.5,
            tz_name="Asia/Seoul",
        )
        career_timing = build_career_timing_table(evidence, timeline)
        self.assertEqual(
            dict(career_timing.target_bodies),
            {"mc": ("MC",), "venus": ("10하우스 주인",)},
        )
        natal_bodies_found = {ev.natal_body for ev in career_timing.events}
        self.assertIn("mc", natal_bodies_found)
        self.assertIn("venus", natal_bodies_found)

    def test_multi_reason_combined_when_tenth_house_ruler_is_in_tenth_house(self) -> None:
        # 2000-08-05 12:00 KST Seoul: Sun (~133°) is in Leo AND inside House 10, MC (~124°) is in Leo!
        # Therefore Sun satisfies BOTH "10하우스 천체" and "10하우스 주인" in a single item.
        leo_noon = calculate_natal_chart(
            local_dt=datetime(2000, 8, 5, 12, 0, 0),
            latitude_deg=SEOUL_LAT,
            longitude_deg=SEOUL_LON,
            tz_name="Asia/Seoul",
        )
        evidence = extract_career_natal_evidence(natal_chart=leo_noon, max_orb_deg=3.0)
        self.assertEqual(evidence.tenth_house_cusp_sign, "Leo")
        self.assertEqual(evidence.tenth_house_ruler.name, "sun")
        self.assertEqual(evidence.tenth_house_ruler.house, 10)
        self.assertIn("sun", [p.name for p in evidence.tenth_house_planets])

        timeline = build_aspect_timeline(
            natal_chart=leo_noon,
            start_dt=datetime(2026, 1, 1, 0, 0, 0),
            end_dt=datetime(2029, 12, 31, 23, 59, 59),
            orb_deg=0.5,
            tz_name="Asia/Seoul",
        )
        career_timing = build_career_timing_table(evidence, timeline)
        self.assertEqual(
            dict(career_timing.target_bodies)["sun"],
            ("10하우스 천체", "10하우스 주인"),
        )
        sun_events = [ev for ev in career_timing.events if ev.natal_body == "sun"]
        self.assertGreater(len(sun_events), 0)
        # Ensure no duplicate items for the same (technique, progressed_body, natal_body, directed_angle)
        keys = [
            (ev.technique, ev.progressed_body, ev.natal_body, ev.directed_angle_deg)
            for ev in sun_events
        ]
        self.assertEqual(len(keys), len(set(keys)))
        for ev in sun_events:
            self.assertEqual(ev.selection_reasons, ("10하우스 천체", "10하우스 주인"))


if __name__ == "__main__":
    unittest.main()
