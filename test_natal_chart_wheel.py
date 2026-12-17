"""Tests for A5 circular natal chart SVG rendering, numerical parity, wrap-around, and label overlap."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
import io
import math
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

from ecliptic_calculator import (
    NatalAnglePlacement,
    NatalBodyPlacement,
    NatalReadingTable,
    ZODIAC_SIGNS,
    build_natal_reading_table,
    calculate_natal_chart,
)
from natal_chart_wheel import (
    build_natal_wheel_layout,
    circular_angular_distance_deg,
    circular_arc_midpoint_deg,
    longitude_to_wheel_angle_deg,
    render_natal_chart_svg,
    resolve_circular_label_angles,
)
import render_natal_chart

SVG_NS = {"svg": "http://www.w3.org/2000/svg"}


def _make_synthetic_reading_table(
    asc_deg: float,
    mc_deg: float,
    cusps: tuple[float, ...],
    planet_longitudes: dict[str, tuple[float, int]],
) -> NatalReadingTable:
    dt_local = datetime(2000, 1, 1, 12, 0, tzinfo=ZoneInfo("UTC"))

    def _sign_parts(lon: float) -> tuple[str, str, float]:
        norm = lon % 360.0
        idx = int(norm // 30.0) % 12
        return ZODIAC_SIGNS[idx][0], ZODIAC_SIGNS[idx][1], norm - idx * 30.0

    placements = []
    for name, (lon, house) in planet_longitudes.items():
        s_en, s_ko, deg_in = _sign_parts(lon)
        placements.append(
            NatalBodyPlacement(
                name=name,
                longitude_deg=lon % 360.0,
                sign=s_en,
                sign_ko=s_ko,
                degree_in_sign=deg_in,
                house=house,
            )
        )

    angles = []
    for a_name, a_lon in (("asc", asc_deg), ("mc", mc_deg)):
        s_en, s_ko, deg_in = _sign_parts(a_lon)
        angles.append(
            NatalAnglePlacement(
                name=a_name,
                longitude_deg=a_lon % 360.0,
                sign=s_en,
                sign_ko=s_ko,
                degree_in_sign=deg_in,
            )
        )

    return NatalReadingTable(
        local_datetime=dt_local,
        utc_datetime=dt_local.astimezone(timezone.utc),
        latitude_deg=37.5665,
        longitude_deg=126.9780,
        max_orb_deg=3.0,
        ephemeris_file="synthetic",
        placements=tuple(placements),
        angles=tuple(angles),
        cusps=cusps,
        aspects=(),
    )


class NatalChartWheelTests(unittest.TestCase):
    """Verify A5 circular natal chart SVG parity, 0°/360° wrap, and stellium de-overlapping."""

    def test_seoul_example_svg_matches_reading_table_numerically(self) -> None:
        """Seoul 2000-01-01 12:00 KST: signs, Placidus cusps, ASC/MC, and all 10 planets match reading table."""
        natal = calculate_natal_chart(
            local_dt=datetime(2000, 1, 1, 12, 0, 0),
            latitude_deg=37.5665,
            longitude_deg=126.9780,
            tz_name="Asia/Seoul",
        )
        table = build_natal_reading_table(natal_chart=natal, max_orb_deg=3.0)
        svg_text, layout = render_natal_chart_svg(table, min_label_separation_deg=13.0)

        root = ET.fromstring(svg_text)

        # 12 zodiac signs rendered
        sign_nodes = root.findall(".//svg:g[@class='zodiac-sign']", SVG_NS)
        self.assertEqual(len(sign_nodes), 12)
        self.assertEqual([n.attrib["data-sign"] for n in sign_nodes], [s[0] for s in ZODIAC_SIGNS])

        # 12 Placidus cusps match reading table exactly
        cusp_nodes = root.findall(".//svg:g[@class='house-cusp']", SVG_NS)
        self.assertEqual(len(cusp_nodes), 12)
        for idx, node in enumerate(cusp_nodes, start=1):
            self.assertEqual(int(node.attrib["data-cusp-house"]), idx)
            self.assertAlmostEqual(
                float(node.attrib["data-longitude"]),
                table.cusps[idx - 1],
                places=5,
            )

        # ASC at wheel 0° (left) and MC matches reading table exactly
        angle_nodes = {
            n.attrib["data-angle"]: n
            for n in root.findall(".//svg:g[@class='chart-angle']", SVG_NS)
        }
        self.assertEqual(set(angle_nodes.keys()), {"asc", "mc"})
        table_angles = {a.name: a for a in table.angles}
        self.assertAlmostEqual(
            float(angle_nodes["asc"].attrib["data-longitude"]),
            table_angles["asc"].longitude_deg,
            places=5,
        )
        self.assertAlmostEqual(float(angle_nodes["asc"].attrib["data-wheel-angle"]), 0.0, places=6)
        self.assertLess(layout.asc.rim_x, layout.cx)
        self.assertAlmostEqual(layout.asc.rim_y, layout.cy, places=6)

        self.assertAlmostEqual(
            float(angle_nodes["mc"].attrib["data-longitude"]),
            table_angles["mc"].longitude_deg,
            places=5,
        )
        expected_mc_wa = longitude_to_wheel_angle_deg(
            table_angles["mc"].longitude_deg, table_angles["asc"].longitude_deg
        )
        self.assertAlmostEqual(
            float(angle_nodes["mc"].attrib["data-wheel-angle"]), expected_mc_wa, places=5
        )
        self.assertLess(layout.mc.rim_y, layout.cy)  # MC in upper hemisphere

        # All 10 planets match reading table (longitude, sign, Placidus house) & have no label overlap
        planet_nodes = {
            n.attrib["data-body"]: n
            for n in root.findall(".//svg:g[@class='natal-planet']", SVG_NS)
        }
        self.assertEqual(len(planet_nodes), 10)
        for p in table.placements:
            node = planet_nodes[p.name]
            self.assertAlmostEqual(float(node.attrib["data-longitude"]), p.longitude_deg, places=5)
            self.assertEqual(node.attrib["data-sign"], p.sign)
            self.assertEqual(int(node.attrib["data-house"]), p.house)

        self.assertEqual(int(planet_nodes["sun"].attrib["data-house"]), 10)
        self.assertEqual(int(planet_nodes["moon"].attrib["data-house"]), 7)
        self.assertEqual(int(planet_nodes["mercury"].attrib["data-house"]), 9)
        self.assertEqual(int(planet_nodes["jupiter"].attrib["data-house"]), 1)

        # Zero label overlap (badge radius=18.5 -> diameter=37px)
        self.assertGreaterEqual(layout.min_pairwise_label_separation_deg, 13.0 - 1e-6)
        self.assertGreater(layout.min_pairwise_label_distance_px, 40.0)

    def test_zero_360_wrap_around_cusps_and_clustered_planets(self) -> None:
        """Placements and House 1 straddling 355° -> 0° -> 25° render cleanly without overlap."""
        cusps = tuple((355.0 + i * 30.0) % 360.0 for i in range(12))
        table = _make_synthetic_reading_table(
            asc_deg=355.0,
            mc_deg=265.0,
            cusps=cusps,
            planet_longitudes={
                "sun": (358.5, 1),
                "moon": (359.8, 1),
                "mercury": (0.2, 1),
                "venus": (1.5, 1),
                "mars": (2.0, 1),
                "jupiter": (90.0, 4),
                "saturn": (180.0, 7),
                "uranus": (265.5, 10),
                "neptune": (350.0, 12),
                "pluto": (354.5, 12),
            },
        )
        svg_text, layout = render_natal_chart_svg(table, min_label_separation_deg=13.0)
        ET.fromstring(svg_text)  # Must be valid XML

        # House 1 spans 355°..25° -> midpoint must be 10° ecliptic = wheel angle 15° (NOT 195°!)
        self.assertAlmostEqual(circular_arc_midpoint_deg(355.0, 25.0), 10.0, places=6)
        self.assertAlmostEqual(layout.cusps[0].mid_wheel_angle_deg, 15.0, places=6)

        # Aries (0°..30°) starts at wheel_angle = 5.0° when ASC = 355.0°
        self.assertAlmostEqual(layout.signs[0].start_wheel_angle_deg, 5.0, places=6)
        self.assertAlmostEqual(layout.signs[11].end_wheel_angle_deg, 5.0, places=6)

        # True ticks preserve exact wrap-around longitudes while labels stay separated >= 13°
        self.assertGreaterEqual(layout.min_pairwise_label_separation_deg, 13.0 - 1e-6)
        self.assertGreater(layout.min_pairwise_label_distance_px, 40.0)

        # Verify circular order around the wrap seam is preserved (neptune < pluto < sun < moon < mercury < venus < mars)
        pm_map = {pm.name: pm for pm in layout.planets}
        seam_names = ("neptune", "pluto", "sun", "moon", "mercury", "venus", "mars")
        seam_angles = [pm_map[name].label_wheel_angle_deg for name in seam_names]
        # Shift by +180° mod 360 so the wrap near 0° becomes centered near 180° and strictly increasing
        shifted = [(a + 180.0) % 360.0 for a in seam_angles]
        self.assertEqual(shifted, sorted(shifted))

    def test_dense_stellium_seven_planets_in_three_degrees_no_overlap(self) -> None:
        """Seven planets packed into 3° (including exact 0° conjunction) separate cleanly without overlap."""
        cusps = tuple((i * 30.0) % 360.0 for i in range(12))
        table = _make_synthetic_reading_table(
            asc_deg=0.0,
            mc_deg=270.0,
            cusps=cusps,
            planet_longitudes={
                "sun": (120.0, 5),
                "moon": (120.0, 5),       # exact conjunction with Sun
                "mercury": (120.4, 5),
                "venus": (121.0, 5),
                "mars": (121.5, 5),
                "jupiter": (122.2, 5),
                "saturn": (123.0, 5),
                "uranus": (240.0, 9),
                "neptune": (300.0, 11),
                "pluto": (359.5, 12),
            },
        )
        layout = build_natal_wheel_layout(table, min_label_separation_deg=14.0)

        # Exact true wheel angles unchanged
        pm_map = {pm.name: pm for pm in layout.planets}
        self.assertAlmostEqual(pm_map["sun"].true_wheel_angle_deg, 120.0, places=6)
        self.assertAlmostEqual(pm_map["moon"].true_wheel_angle_deg, 120.0, places=6)

        # All pairwise label separations >= 14.0° and Euclidean spacing > 50px (badge diameter 37px)
        self.assertGreaterEqual(layout.min_pairwise_label_separation_deg, 14.0 - 1e-6)
        expected_chord = 2.0 * layout.r_planet_label * math.sin(math.radians(14.0 / 2.0))
        self.assertGreaterEqual(layout.min_pairwise_label_distance_px, expected_chord - 0.1)
        self.assertGreater(layout.min_pairwise_label_distance_px, 50.0)

        # Verify pure circular solver directly on an identical-angle cluster
        identical_resolved = resolve_circular_label_angles([359.9, 359.9, 0.1, 0.1], 15.0)
        for i in range(len(identical_resolved)):
            for j in range(i + 1, len(identical_resolved)):
                self.assertGreaterEqual(
                    circular_angular_distance_deg(identical_resolved[i], identical_resolved[j]),
                    15.0 - 1e-6,
                )

    def test_cli_seoul_example_and_missing_birth_time_validation(self) -> None:
        """CLI writes valid SVG for Seoul example and rejects missing birth time."""
        with tempfile.TemporaryDirectory() as tmpdir:
            out_svg = Path(tmpdir) / "seoul_test.svg"
            out_buf = io.StringIO()
            with redirect_stdout(out_buf):
                rc = render_natal_chart.main(["--seoul-example", "--output", str(out_svg)])
            self.assertEqual(rc, 0)
            self.assertTrue(out_svg.exists())
            root = ET.fromstring(out_svg.read_text(encoding="utf-8"))
            self.assertEqual(len(root.findall(".//svg:g[@class='natal-planet']", SVG_NS)), 10)
            self.assertEqual(len(root.findall(".//svg:g[@class='house-cusp']", SVG_NS)), 12)

        err_buf = io.StringIO()
        with redirect_stderr(err_buf):
            rc_err = render_natal_chart.main(
                [
                    "--birth-datetime",
                    "2000-01-01",
                    "--lat",
                    "37.5665",
                    "--lon",
                    "126.9780",
                    "--birth-tz",
                    "Asia/Seoul",
                ]
            )
        self.assertEqual(rc_err, 2)
        self.assertIn("[입력 확인 필요]", err_buf.getvalue())


if __name__ == "__main__":
    unittest.main()
