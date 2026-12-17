"""Tests for unified chronological aspect timeline (True SA, Naibod SA, SP Moon)."""

from __future__ import annotations

import unittest
from collections import Counter
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from ecliptic_calculator import (
    build_aspect_timeline,
    calculate_natal_chart,
    find_secondary_progressed_moon_natal_aspects,
    find_solar_arc_natal_aspects,
)

SEOUL_LAT = 37.5665
SEOUL_LON = 126.9780
SEOUL_TZ = ZoneInfo("Asia/Seoul")


class AspectTimelineTests(unittest.TestCase):
    """Verify unified aspect timeline counts, sorting, UTC storage, clamping, and parity."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.seoul_natal = calculate_natal_chart(
            local_dt=datetime(2000, 1, 1, 12, 0, 0),
            latitude_deg=SEOUL_LAT,
            longitude_deg=SEOUL_LON,
            tz_name="Asia/Seoul",
        )

    def test_seoul_2026_2029_counts_sorting_clamping_and_individual_parity(self) -> None:
        start_dt = datetime(2026, 1, 1, 0, 0, 0)
        end_dt = datetime(2029, 12, 31, 23, 59, 59)
        start_utc = start_dt.replace(tzinfo=SEOUL_TZ).astimezone(timezone.utc)
        end_utc = end_dt.replace(tzinfo=SEOUL_TZ).astimezone(timezone.utc)
        orb_deg = 0.5

        timeline = build_aspect_timeline(
            natal_chart=self.seoul_natal,
            start_dt=start_dt,
            end_dt=end_dt,
            orb_deg=orb_deg,
            tz_name="Asia/Seoul",
        )

        # 1. Exact counts: True 18, Naibod 16, SP Moon 14 => Total 48
        counts = Counter(ev.technique for ev in timeline)
        self.assertEqual(counts["true_solar_arc"], 18)
        self.assertEqual(counts["naibod_solar_arc"], 16)
        self.assertEqual(counts["secondary_progressed_moon"], 14)
        self.assertEqual(len(timeline), 48)

        # 2. Chronological order (observed_start_utc non-decreasing) & UTC storage & clamping
        for prev, curr in zip(timeline[:-1], timeline[1:], strict=True):
            self.assertLessEqual(prev.observed_start_utc, curr.observed_start_utc)

        for ev in timeline:
            self.assertEqual(ev.orb_deg, orb_deg)
            self.assertEqual(ev.observed_start_utc.tzinfo, timezone.utc)
            self.assertEqual(ev.observed_end_utc.tzinfo, timezone.utc)
            self.assertGreaterEqual(ev.observed_start_utc, start_utc)
            self.assertLessEqual(ev.observed_end_utc, end_utc)
            self.assertLessEqual(ev.observed_start_utc, ev.observed_end_utc)

            if ev.orb_entry_utc is None:
                self.assertEqual(ev.observed_start_utc, start_utc)
            else:
                self.assertEqual(ev.orb_entry_utc.tzinfo, timezone.utc)
                self.assertEqual(ev.observed_start_utc, ev.orb_entry_utc)

            if ev.orb_exit_utc is None:
                self.assertEqual(ev.observed_end_utc, end_utc)
            else:
                self.assertEqual(ev.orb_exit_utc.tzinfo, timezone.utc)
                self.assertEqual(ev.observed_end_utc, ev.orb_exit_utc)

            if ev.exact_utc is not None:
                self.assertEqual(ev.exact_utc.tzinfo, timezone.utc)
                self.assertGreaterEqual(ev.exact_utc, ev.observed_start_utc)
                self.assertLessEqual(ev.exact_utc, ev.observed_end_utc)

        # 3. Exact timestamp parity against individual search functions
        ind_true = find_solar_arc_natal_aspects(
            self.seoul_natal, start_dt, end_dt, orb_deg=orb_deg, tz_name="Asia/Seoul", method="true"
        )
        ind_naibod = find_solar_arc_natal_aspects(
            self.seoul_natal, start_dt, end_dt, orb_deg=orb_deg, tz_name="Asia/Seoul", method="naibod"
        )
        ind_sp_moon = find_secondary_progressed_moon_natal_aspects(
            self.seoul_natal, start_dt, end_dt, orb_deg=orb_deg, tz_name="Asia/Seoul"
        )

        expected_map: dict[tuple[str, str, str, float], tuple[datetime | None, datetime | None, datetime | None]] = {}
        for ev in ind_true:
            expected_map[("true_solar_arc", ev.progressed_body, ev.natal_body, ev.directed_angle_deg)] = (
                ev.orb_entry_utc,
                ev.exact_utc,
                ev.orb_exit_utc,
            )
        for ev in ind_naibod:
            expected_map[("naibod_solar_arc", ev.progressed_body, ev.natal_body, ev.directed_angle_deg)] = (
                ev.orb_entry_utc,
                ev.exact_utc,
                ev.orb_exit_utc,
            )
        for ev in ind_sp_moon:
            expected_map[("secondary_progressed_moon", "moon", ev.natal_body, ev.directed_angle_deg)] = (
                ev.orb_entry_utc,
                ev.exact_utc,
                ev.orb_exit_utc,
            )

        self.assertEqual(len(expected_map), len(timeline))
        for ev in timeline:
            key = (ev.technique, ev.progressed_body, ev.natal_body, ev.directed_angle_deg)
            self.assertIn(key, expected_map)
            exp_entry, exp_exact, exp_exit = expected_map[key]
            self.assertEqual(ev.orb_entry_utc, exp_entry)
            self.assertEqual(ev.exact_utc, exp_exact)
            self.assertEqual(ev.orb_exit_utc, exp_exit)

        # 4. Specific check: SP Moon conjunct Natal Pluto (0°)
        sp_pluto = [
            ev
            for ev in timeline
            if ev.technique == "secondary_progressed_moon"
            and ev.progressed_body == "moon"
            and ev.natal_body == "pluto"
            and ev.aspect_name == "conjunction"
            and ev.directed_angle_deg == 0.0
        ]
        self.assertEqual(len(sp_pluto), 1)
        mp = sp_pluto[0]
        self.assertIsNotNone(mp.orb_entry_utc)
        self.assertEqual(mp.orb_entry_utc.astimezone(SEOUL_TZ).date().isoformat(), "2029-12-23")
        self.assertIsNone(mp.exact_utc)
        self.assertIsNone(mp.orb_exit_utc)
        self.assertEqual(mp.observed_start_utc, mp.orb_entry_utc)
        self.assertEqual(mp.observed_end_utc, end_utc)

    def test_interior_orb_clamps_both_observed_ends_while_keeping_actuals_none(self) -> None:
        # Query window strictly inside True SA Pluto conjunct Natal Sun orb after exact (~Feb-Mar 2028)
        w_start = datetime(2028, 2, 1, 0, 0, 0, tzinfo=timezone.utc)
        w_end = datetime(2028, 3, 1, 0, 0, 0, tzinfo=timezone.utc)
        timeline = build_aspect_timeline(
            self.seoul_natal,
            w_start,
            w_end,
            orb_deg=0.5,
            tz_name="UTC",
            techniques=("true_solar_arc",),
        )
        ps = [
            ev
            for ev in timeline
            if ev.progressed_body == "pluto"
            and ev.natal_body == "sun"
            and ev.aspect_name == "conjunction"
        ]
        self.assertEqual(len(ps), 1)
        self.assertIsNone(ps[0].orb_entry_utc)
        self.assertIsNone(ps[0].exact_utc)
        self.assertIsNone(ps[0].orb_exit_utc)
        self.assertEqual(ps[0].observed_start_utc, w_start)
        self.assertEqual(ps[0].observed_end_utc, w_end)

    def test_invalid_technique_raises(self) -> None:
        with self.assertRaises(ValueError):
            build_aspect_timeline(
                self.seoul_natal,
                datetime(2026, 1, 1, 0, 0, 0),
                datetime(2026, 2, 1, 0, 0, 0),
                techniques=("unknown_method",),
            )


if __name__ == "__main__":
    unittest.main()
