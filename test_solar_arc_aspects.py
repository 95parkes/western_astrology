"""Tests for Solar Arc-to-natal major aspect search."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from ecliptic_calculator import (
    calculate_natal_chart,
    calculate_true_solar_arc,
    find_solar_arc_natal_aspects,
)

SEOUL_LAT = 37.5665
SEOUL_LON = 126.9780


def shortest_angular_diff_deg(a_deg: float, b_deg: float) -> float:
    """Return signed shortest angular difference (a - b) in [-180, 180)."""
    return ((a_deg - b_deg + 180.0) % 360.0) - 180.0


class SolarArcAspectSearchTests(unittest.TestCase):
    """Verify Solar Arc aspect discovery, residuals, partial orbs, and 0°/360° wrap."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.seoul_natal = calculate_natal_chart(
            local_dt=datetime(2000, 1, 1, 12, 0, 0),
            latitude_deg=SEOUL_LAT,
            longitude_deg=SEOUL_LON,
            tz_name="Asia/Seoul",
        )

    def test_seoul_2026_2029_pluto_conjunct_sun_and_all_residuals(self) -> None:
        events = find_solar_arc_natal_aspects(
            natal_chart=self.seoul_natal,
            start_dt=datetime(2026, 1, 1, 0, 0, 0),
            end_dt=datetime(2029, 12, 31, 23, 59, 59),
            orb_deg=0.5,
            tz_name="Asia/Seoul",
        )
        self.assertGreater(len(events), 0)

        # Check SA Pluto conjunct Natal Sun (~28.545063°)
        pluto_sun = [
            ev
            for ev in events
            if ev.progressed_body == "pluto"
            and ev.natal_body == "sun"
            and ev.aspect_name == "conjunction"
        ]
        self.assertEqual(len(pluto_sun), 1)
        ps = pluto_sun[0]
        self.assertAlmostEqual(ps.target_solar_arc_deg, 28.545063, places=5)
        self.assertIsNotNone(ps.orb_entry_utc)
        self.assertIsNotNone(ps.exact_utc)
        self.assertIsNotNone(ps.orb_exit_utc)
        self.assertLess(ps.orb_entry_utc, ps.exact_utc)
        self.assertLess(ps.exact_utc, ps.orb_exit_utc)
        self.assertIsNotNone(ps.exact_residual_deg)
        self.assertLess(abs(ps.exact_residual_deg), 1e-8)

        # Verify every event's residuals and orb boundaries directly via calculate_true_solar_arc
        natal_map = {
            **{p.name: p.longitude_deg for p in self.seoul_natal.planets},
            "asc": self.seoul_natal.asc_longitude_deg,
            "mc": self.seoul_natal.mc_longitude_deg,
        }
        for ev in events:
            if ev.exact_utc is not None:
                self.assertIsNotNone(ev.exact_residual_deg)
                self.assertLess(abs(ev.exact_residual_deg), 1e-8)
                sa_ex = calculate_true_solar_arc(self.seoul_natal, ev.exact_utc, tz_name="UTC")
                prog_lon = (
                    sa_ex.asc.progressed_longitude_deg
                    if ev.progressed_body == "asc"
                    else sa_ex.mc.progressed_longitude_deg
                    if ev.progressed_body == "mc"
                    else sa_ex.planet(ev.progressed_body).progressed_longitude_deg
                )
                sep = (prog_lon - natal_map[ev.natal_body]) % 360.0
                err = abs(shortest_angular_diff_deg(sep, ev.directed_angle_deg))
                self.assertLess(err, 1e-8)
            else:
                self.assertIsNone(ev.exact_residual_deg)

            if ev.orb_entry_utc is not None:
                sa_en = calculate_true_solar_arc(self.seoul_natal, ev.orb_entry_utc, tz_name="UTC")
                self.assertAlmostEqual(
                    sa_en.solar_arc_deg, ev.target_solar_arc_deg - ev.orb_deg, places=7
                )
            if ev.orb_exit_utc is not None:
                sa_ex = calculate_true_solar_arc(self.seoul_natal, ev.orb_exit_utc, tz_name="UTC")
                self.assertAlmostEqual(
                    sa_ex.solar_arc_deg, ev.target_solar_arc_deg + ev.orb_deg, places=7
                )

        # Verify both directions of sextile/square/trine appear in full 2026-2029 results
        directed_seen = {ev.directed_angle_deg for ev in events}
        self.assertTrue({60.0, 300.0}.issubset(directed_seen))
        self.assertTrue({90.0, 270.0}.issubset(directed_seen))
        self.assertTrue({120.0, 240.0}.issubset(directed_seen))

    def test_orb_overlap_without_exact_inside_query_window(self) -> None:
        # First get exact window of SA Pluto conjunct Natal Sun (exact in Jan 2028)
        full_events = find_solar_arc_natal_aspects(
            natal_chart=self.seoul_natal,
            start_dt=datetime(2027, 1, 1, 0, 0, 0),
            end_dt=datetime(2029, 1, 1, 0, 0, 0),
            orb_deg=0.5,
            tz_name="Asia/Seoul",
        )
        ps_full = next(
            ev
            for ev in full_events
            if ev.progressed_body == "pluto"
            and ev.natal_body == "sun"
            and ev.aspect_name == "conjunction"
        )
        assert ps_full.orb_entry_utc is not None
        assert ps_full.exact_utc is not None
        assert ps_full.orb_exit_utc is not None

        # Sub-window 1: strictly BEFORE exact, overlapping entry only (entry known, exact=None, exit=None)
        w1_start = ps_full.orb_entry_utc - timedelta(days=30)
        w1_end = ps_full.exact_utc - timedelta(days=30)
        e1 = [
            ev
            for ev in find_solar_arc_natal_aspects(
                self.seoul_natal, w1_start, w1_end, orb_deg=0.5, tz_name="UTC"
            )
            if ev.progressed_body == "pluto"
            and ev.natal_body == "sun"
            and ev.aspect_name == "conjunction"
        ]
        self.assertEqual(len(e1), 1)
        self.assertIsNotNone(e1[0].orb_entry_utc)
        self.assertIsNone(e1[0].exact_utc)
        self.assertIsNone(e1[0].orb_exit_utc)
        self.assertIsNone(e1[0].exact_residual_deg)

        # Sub-window 2: strictly AFTER exact, overlapping exit only (entry=None, exact=None, exit known)
        w2_start = ps_full.exact_utc + timedelta(days=30)
        w2_end = ps_full.orb_exit_utc + timedelta(days=30)
        e2 = [
            ev
            for ev in find_solar_arc_natal_aspects(
                self.seoul_natal, w2_start, w2_end, orb_deg=0.5, tz_name="UTC"
            )
            if ev.progressed_body == "pluto"
            and ev.natal_body == "sun"
            and ev.aspect_name == "conjunction"
        ]
        self.assertEqual(len(e2), 1)
        self.assertIsNone(e2[0].orb_entry_utc)
        self.assertIsNone(e2[0].exact_utc)
        self.assertIsNotNone(e2[0].orb_exit_utc)

        # Sub-window 3: strictly inside the orb after exact (entry=None, exact=None, exit=None)
        w3_start = ps_full.exact_utc + timedelta(days=20)
        w3_end = ps_full.exact_utc + timedelta(days=60)
        e3 = [
            ev
            for ev in find_solar_arc_natal_aspects(
                self.seoul_natal, w3_start, w3_end, orb_deg=0.5, tz_name="UTC"
            )
            if ev.progressed_body == "pluto"
            and ev.natal_body == "sun"
            and ev.aspect_name == "conjunction"
        ]
        self.assertEqual(len(e3), 1)
        self.assertIsNone(e3[0].orb_entry_utc)
        self.assertIsNone(e3[0].exact_utc)
        self.assertIsNone(e3[0].orb_exit_utc)

    def test_zero_360_boundary_aspect_and_custom_orb(self) -> None:
        # Seoul Natal Mars = 327.672430°, Natal ASC = 3.378463°
        # SA Mars conjunct Natal ASC crosses 359° -> 0°!
        # Target SA = (3.378463 - 327.672430) % 360 = 35.706033° (around year 2035)
        events_default = find_solar_arc_natal_aspects(
            natal_chart=self.seoul_natal,
            start_dt=datetime(2034, 1, 1, 0, 0, 0),
            end_dt=datetime(2037, 1, 1, 0, 0, 0),
            orb_deg=0.5,
            tz_name="Asia/Seoul",
        )
        mars_asc = [
            ev
            for ev in events_default
            if ev.progressed_body == "mars"
            and ev.natal_body == "asc"
            and ev.aspect_name == "conjunction"
        ]
        self.assertEqual(len(mars_asc), 1)
        ev = mars_asc[0]
        expected_sa = (
            self.seoul_natal.asc_longitude_deg - self.seoul_natal.planet("mars").longitude_deg
        ) % 360.0
        self.assertAlmostEqual(ev.target_solar_arc_deg, expected_sa, places=10)
        self.assertIsNotNone(ev.exact_utc)
        self.assertLess(abs(ev.exact_residual_deg), 1e-8)

        # Custom orb (1.0°) must widen the orb duration around the exact same exact_utc
        events_wide = find_solar_arc_natal_aspects(
            natal_chart=self.seoul_natal,
            start_dt=datetime(2034, 1, 1, 0, 0, 0),
            end_dt=datetime(2037, 1, 1, 0, 0, 0),
            orb_deg=1.0,
            tz_name="Asia/Seoul",
        )
        ev_wide = next(
            e
            for e in events_wide
            if e.progressed_body == "mars"
            and e.natal_body == "asc"
            and e.aspect_name == "conjunction"
        )
        self.assertLess(ev_wide.orb_entry_utc, ev.orb_entry_utc)
        self.assertGreater(ev_wide.orb_exit_utc, ev.orb_exit_utc)
        self.assertLess(abs((ev_wide.exact_utc - ev.exact_utc).total_seconds()), 1.0)

        # Also test a chart with Natal Sun ~359.2° (2000-03-19 UTC) where Progressed Sun
        # crosses 359° -> 0° and conjuncts a body across 0° Aries
        vernal_natal = calculate_natal_chart(
            local_dt=datetime(2000, 3, 19, 12, 0, 0, tzinfo=timezone.utc),
            latitude_deg=SEOUL_LAT,
            longitude_deg=SEOUL_LON,
            tz_name="UTC",
        )
        # Verify SA Sun crossing 359° -> 0° conjuncts Natal Jupiter (~37.7°) or self-sextile/square cleanly,
        # and specifically test SA Sun conjunct Natal Sun at birth with orb=0.5° starting slightly after birth
        # (entry before start -> None, exact before start -> None, exit inside window -> known!)
        after_birth_events = find_solar_arc_natal_aspects(
            natal_chart=vernal_natal,
            start_dt=datetime(2000, 5, 1, 0, 0, 0, tzinfo=timezone.utc),
            end_dt=datetime(2001, 6, 1, 0, 0, 0, tzinfo=timezone.utc),
            orb_deg=0.5,
            tz_name="UTC",
        )
        sun_self = [
            e
            for e in after_birth_events
            if e.progressed_body == "sun"
            and e.natal_body == "sun"
            and e.aspect_name == "conjunction"
        ]
        self.assertEqual(len(sun_self), 1)
        self.assertIsNone(sun_self[0].orb_entry_utc)
        self.assertIsNone(sun_self[0].exact_utc)
        self.assertIsNotNone(sun_self[0].orb_exit_utc)


if __name__ == "__main__":
    unittest.main()
