"""Tests for Secondary Progressed Moon-to-natal major aspect search."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from ecliptic_calculator import (
    calculate_natal_chart,
    calculate_secondary_progression,
    find_secondary_progressed_moon_natal_aspects,
)

SEOUL_LAT = 37.5665
SEOUL_LON = 126.9780
SEOUL_TZ = ZoneInfo("Asia/Seoul")


def shortest_angular_diff_deg(a_deg: float, b_deg: float) -> float:
    return ((a_deg - b_deg + 180.0) % 360.0) - 180.0


class ProgressedMoonAspectSearchTests(unittest.TestCase):
    """Verify SP Moon aspect discovery, Moon return, 0°/360° wrap, and orb-only overlap."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.seoul_natal = calculate_natal_chart(
            local_dt=datetime(2000, 1, 1, 12, 0, 0),
            latitude_deg=SEOUL_LAT,
            longitude_deg=SEOUL_LON,
            tz_name="Asia/Seoul",
        )

    def test_seoul_2026_2029_moon_return_and_all_residuals(self) -> None:
        events = find_secondary_progressed_moon_natal_aspects(
            natal_chart=self.seoul_natal,
            start_dt=datetime(2026, 1, 1, 0, 0, 0),
            end_dt=datetime(2029, 12, 31, 23, 59, 59),
            orb_deg=0.5,
            tz_name="Asia/Seoul",
        )
        self.assertGreater(len(events), 0)

        # SP Moon conjunct Natal Moon must occur exactly once between 2027-01-01 and 2027-07-01
        moon_conj = [
            ev
            for ev in events
            if ev.natal_body == "moon" and ev.aspect_name == "conjunction"
        ]
        self.assertEqual(len(moon_conj), 1)
        mr = moon_conj[0]
        self.assertIsNotNone(mr.orb_entry_utc)
        self.assertIsNotNone(mr.exact_utc)
        self.assertIsNotNone(mr.orb_exit_utc)
        exact_kst = mr.exact_utc.astimezone(SEOUL_TZ)
        self.assertGreater(exact_kst, datetime(2027, 1, 1, 0, 0, 0, tzinfo=SEOUL_TZ))
        self.assertLess(exact_kst, datetime(2027, 7, 1, 0, 0, 0, tzinfo=SEOUL_TZ))
        self.assertLess(mr.orb_entry_utc, mr.exact_utc)
        self.assertLess(mr.exact_utc, mr.orb_exit_utc)

        # Verify ALL events' exact & orb boundary residuals directly via calculate_secondary_progression
        natal_map = {
            **{p.name: p.longitude_deg for p in self.seoul_natal.planets},
            "asc": self.seoul_natal.asc_longitude_deg,
            "mc": self.seoul_natal.mc_longitude_deg,
        }
        for ev in events:
            if ev.exact_utc is not None:
                self.assertIsNotNone(ev.exact_residual_deg)
                self.assertLess(abs(ev.exact_residual_deg), 1e-8)
                sp = calculate_secondary_progression(self.seoul_natal, ev.exact_utc, tz_name="UTC")
                sep = (sp.planet("moon").longitude_deg - natal_map[ev.natal_body]) % 360.0
                self.assertLess(abs(shortest_angular_diff_deg(sep, ev.directed_angle_deg)), 1e-8)
            else:
                self.assertIsNone(ev.exact_residual_deg)

            if ev.orb_entry_utc is not None:
                self.assertIsNotNone(ev.orb_entry_residual_deg)
                self.assertLess(abs(ev.orb_entry_residual_deg), 1e-8)
            else:
                self.assertIsNone(ev.orb_entry_residual_deg)

            if ev.orb_exit_utc is not None:
                self.assertIsNotNone(ev.orb_exit_residual_deg)
                self.assertLess(abs(ev.orb_exit_residual_deg), 1e-8)
            else:
                self.assertIsNone(ev.orb_exit_residual_deg)

    def test_orb_overlap_without_exact_inside_window(self) -> None:
        # Use SP Moon conjunct Natal Moon (~April 2027, orb 0.5° spans ~1 month)
        full = find_secondary_progressed_moon_natal_aspects(
            self.seoul_natal,
            datetime(2027, 1, 1, 0, 0, 0),
            datetime(2027, 7, 1, 0, 0, 0),
            orb_deg=0.5,
            tz_name="Asia/Seoul",
        )
        mr = next(e for e in full if e.natal_body == "moon" and e.aspect_name == "conjunction")
        assert mr.orb_entry_utc is not None and mr.exact_utc is not None and mr.orb_exit_utc is not None

        # 1. Window ending before exact, containing entry only
        e1 = [
            e
            for e in find_secondary_progressed_moon_natal_aspects(
                self.seoul_natal,
                mr.orb_entry_utc - timedelta(days=5),
                mr.exact_utc - timedelta(days=3),
                orb_deg=0.5,
                tz_name="UTC",
            )
            if e.natal_body == "moon" and e.aspect_name == "conjunction"
        ]
        self.assertEqual(len(e1), 1)
        self.assertIsNotNone(e1[0].orb_entry_utc)
        self.assertIsNone(e1[0].exact_utc)
        self.assertIsNone(e1[0].orb_exit_utc)
        self.assertIsNone(e1[0].exact_residual_deg)

        # 2. Window starting after exact, containing exit only
        e2 = [
            e
            for e in find_secondary_progressed_moon_natal_aspects(
                self.seoul_natal,
                mr.exact_utc + timedelta(days=3),
                mr.orb_exit_utc + timedelta(days=5),
                orb_deg=0.5,
                tz_name="UTC",
            )
            if e.natal_body == "moon" and e.aspect_name == "conjunction"
        ]
        self.assertEqual(len(e2), 1)
        self.assertIsNone(e2[0].orb_entry_utc)
        self.assertIsNone(e2[0].exact_utc)
        self.assertIsNotNone(e2[0].orb_exit_utc)

        # 3. Window strictly inside orb after exact (all three boundaries None, still returned)
        e3 = [
            e
            for e in find_secondary_progressed_moon_natal_aspects(
                self.seoul_natal,
                mr.exact_utc + timedelta(days=2),
                mr.exact_utc + timedelta(days=6),
                orb_deg=0.5,
                tz_name="UTC",
            )
            if e.natal_body == "moon" and e.aspect_name == "conjunction"
        ]
        self.assertEqual(len(e3), 1)
        self.assertIsNone(e3[0].orb_entry_utc)
        self.assertIsNone(e3[0].exact_utc)
        self.assertIsNone(e3[0].orb_exit_utc)

    def test_zero_360_crossing_has_no_false_aspects_and_handles_boundary_orb(self) -> None:
        # For Seoul natal chart, SP Moon crosses 359° -> 0° during 2011 (progressed ~2000-01-12/13)
        # Check the crossing window 2011-01-01 .. 2012-06-01:
        sp_start = calculate_secondary_progression(self.seoul_natal, datetime(2011, 1, 1, 0, 0, 0))
        sp_end = calculate_secondary_progression(self.seoul_natal, datetime(2012, 6, 1, 0, 0, 0))
        self.assertGreater(sp_start.planet("moon").longitude_deg, 340.0)
        self.assertLess(sp_end.planet("moon").longitude_deg, 20.0)

        events = find_secondary_progressed_moon_natal_aspects(
            self.seoul_natal,
            datetime(2011, 1, 1, 0, 0, 0),
            datetime(2012, 6, 1, 0, 0, 0),
            orb_deg=0.5,
            tz_name="Asia/Seoul",
        )
        # Every returned event must be genuine (zero false crossings at 0°/360°)
        for ev in events:
            if ev.exact_utc is not None:
                self.assertLess(abs(ev.exact_residual_deg), 1e-8)
            if ev.orb_entry_utc is not None:
                self.assertLess(abs(ev.orb_entry_residual_deg), 1e-8)
            if ev.orb_exit_utc is not None:
                self.assertLess(abs(ev.orb_exit_residual_deg), 1e-8)

        # Specifically check SP Moon conjunct Natal ASC (3.378463°), right after 0° Aries
        asc_conj = [e for e in events if e.natal_body == "asc" and e.aspect_name == "conjunction"]
        self.assertEqual(len(asc_conj), 1)
        self.assertIsNotNone(asc_conj[0].exact_utc)
        self.assertLess(abs(asc_conj[0].exact_residual_deg), 1e-8)

        # Also check an aspect whose orb itself physically straddles 359° -> 0°:
        # Natal Sun = 279.986642°, Natal MC = 271.896533° -> square(90°) target = 1.896533°;
        # use orb=2.5° so orb_entry is at 359.3965° (< 360°) and exact is at 1.8965° (> 0°)!
        wide_events = find_secondary_progressed_moon_natal_aspects(
            self.seoul_natal,
            datetime(2011, 1, 1, 0, 0, 0),
            datetime(2012, 6, 1, 0, 0, 0),
            orb_deg=2.5,
            tz_name="Asia/Seoul",
        )
        mc_sq = [
            e
            for e in wide_events
            if e.natal_body == "mc"
            and e.aspect_name == "square"
            and e.directed_angle_deg == 90.0
        ]
        self.assertEqual(len(mc_sq), 1)
        sp_entry = calculate_secondary_progression(
            self.seoul_natal, mc_sq[0].orb_entry_utc, tz_name="UTC"
        )
        sp_exact = calculate_secondary_progression(
            self.seoul_natal, mc_sq[0].exact_utc, tz_name="UTC"
        )
        self.assertGreater(sp_entry.planet("moon").longitude_deg, 359.0)
        self.assertLess(sp_exact.planet("moon").longitude_deg, 2.0)
        self.assertLess(abs(mc_sq[0].orb_entry_residual_deg), 1e-8)
        self.assertLess(abs(mc_sq[0].exact_residual_deg), 1e-8)
        self.assertLess(abs(mc_sq[0].orb_exit_residual_deg), 1e-8)


if __name__ == "__main__":
    unittest.main()
