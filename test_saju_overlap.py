"""Tests for matching virtual Saju KST date periods against the unified aspect timeline."""

from __future__ import annotations

import unittest
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from ecliptic_calculator import (
    build_aspect_timeline,
    calculate_natal_chart,
    match_saju_period_with_timeline,
)

SEOUL_LAT = 37.5665
SEOUL_LON = 126.9780
SEOUL_TZ = ZoneInfo("Asia/Seoul")


class SajuTimelineOverlapTests(unittest.TestCase):
    """Verify Saju KST full-day window matching, boundary handling, and empty overlaps."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.seoul_natal = calculate_natal_chart(
            local_dt=datetime(2000, 1, 1, 12, 0, 0),
            latitude_deg=SEOUL_LAT,
            longitude_deg=SEOUL_LON,
            tz_name="Asia/Seoul",
        )
        cls.seoul_timeline_2026_2029 = build_aspect_timeline(
            natal_chart=cls.seoul_natal,
            start_dt=datetime(2026, 1, 1, 0, 0, 0),
            end_dt=datetime(2029, 12, 31, 23, 59, 59),
            orb_deg=0.5,
            tz_name="Asia/Seoul",
        )

    def test_timeline_orb_exit_none_exact_count_and_indices(self) -> None:
        exit_none_indices = [
            idx
            for idx, ev in enumerate(self.seoul_timeline_2026_2029, start=1)
            if ev.orb_exit_utc is None
        ]
        self.assertEqual(len(exit_none_indices), 8)
        self.assertEqual(exit_none_indices, [39, 40, 43, 44, 45, 46, 47, 48])

    def test_seoul_virtual_saju_oct_2027_overlaps_and_exact_flags(self) -> None:
        res = match_saju_period_with_timeline(
            topic="재물·환경 변동",
            start_date=date(2027, 10, 1),
            end_date=date(2027, 10, 31),
            rationale="가상 사주 입력: 2027년 10월 월운 구간",
            timeline=self.seoul_timeline_2026_2029,
        )

        self.assertEqual(res.topic, "재물·환경 변동")
        self.assertEqual(res.start_date, date(2027, 10, 1))
        self.assertEqual(res.end_date, date(2027, 10, 31))
        self.assertEqual(res.rationale, "가상 사주 입력: 2027년 10월 월운 구간")
        # Full KST day inclusion: [2027-10-01 00:00 KST, 2027-11-01 00:00 KST)
        self.assertEqual(res.window_start_utc, datetime(2027, 9, 30, 15, 0, 0, tzinfo=timezone.utc))
        self.assertEqual(res.window_end_utc, datetime(2027, 10, 31, 15, 0, 0, tzinfo=timezone.utc))
        self.assertEqual((res.window_end_utc - res.window_start_utc).days, 31)

        self.assertEqual(len(res.overlaps), 10)
        exact_true = [ov for ov in res.overlaps if ov.exact_in_overlap]
        exact_false = [ov for ov in res.overlaps if not ov.exact_in_overlap]
        self.assertEqual(len(exact_true), 2)
        self.assertEqual(len(exact_false), 8)

        exact_keys = {(ov.technique, ov.progressed_body, ov.natal_body, ov.aspect_name) for ov in exact_true}
        self.assertEqual(
            exact_keys,
            {
                ("naibod_solar_arc", "pluto", "moon", "sextile"),
                ("secondary_progressed_moon", "moon", "uranus", "square"),
            },
        )

        # Verify all internal times are UTC, bounded by the window, and ordered
        for prev, curr in zip(res.overlaps[:-1], res.overlaps[1:], strict=True):
            self.assertLessEqual(prev.overlap_start_utc, curr.overlap_start_utc)

        for ov in res.overlaps:
            self.assertEqual(ov.overlap_start_utc.tzinfo, timezone.utc)
            self.assertEqual(ov.overlap_end_utc.tzinfo, timezone.utc)
            self.assertGreaterEqual(ov.overlap_start_utc, res.window_start_utc)
            self.assertLessEqual(ov.overlap_end_utc, res.window_end_utc)
            self.assertLess(ov.overlap_start_utc, ov.overlap_end_utc)

        # Naibod neptune->venus square enters at 2027-11-01 00:23:00 KST (just after Oct 31!)
        # It must NOT appear in Oct 1~31, and MUST appear when end_date is extended to Nov 1.
        self.assertFalse(
            any(
                ov.technique == "naibod_solar_arc"
                and ov.progressed_body == "neptune"
                and ov.natal_body == "venus"
                for ov in res.overlaps
            )
        )
        res_with_nov1 = match_saju_period_with_timeline(
            topic="경계 확장 확인",
            start_date="2027-10-01",
            end_date="2027-11-01",
            rationale="11월 1일 하루 전체 포함 시 00:23 KST 진입 항목 포함 확인",
            timeline=self.seoul_timeline_2026_2029,
        )
        nov1_entry = [
            ov
            for ov in res_with_nov1.overlaps
            if ov.technique == "naibod_solar_arc"
            and ov.progressed_body == "neptune"
            and ov.natal_body == "venus"
        ]
        self.assertEqual(len(nov1_entry), 1)
        self.assertEqual(nov1_entry[0].overlap_start_utc.astimezone(SEOUL_TZ).date(), date(2027, 11, 1))
        self.assertFalse(nov1_entry[0].exact_in_overlap)

    def test_query_boundary_cases_with_none_exact_and_none_exit(self) -> None:
        # 1. End boundary of 2026~2029 timeline: 2029-12-23 ~ 2029-12-31 KST
        # Includes SP Moon conjunct Natal Pluto (entered 2029-12-23 00:50:32 KST, exact=None, exit=None)
        res_end = match_saju_period_with_timeline(
            topic="연말 경계 구간",
            start_date=date(2029, 12, 23),
            end_date=date(2029, 12, 31),
            rationale="정확각·이탈 None 항목 겹침 검증",
            timeline=self.seoul_timeline_2026_2029,
        )
        sp_pluto = [
            ov
            for ov in res_end.overlaps
            if ov.technique == "secondary_progressed_moon"
            and ov.natal_body == "pluto"
            and ov.aspect_name == "conjunction"
        ]
        self.assertEqual(len(sp_pluto), 1)
        self.assertIsNone(sp_pluto[0].exact_utc)
        self.assertIsNone(sp_pluto[0].orb_exit_utc)
        self.assertFalse(sp_pluto[0].exact_in_overlap)
        self.assertEqual(sp_pluto[0].overlap_start_utc.astimezone(SEOUL_TZ).date(), date(2029, 12, 23))

        # 2. Start boundary of 2026~2029 timeline: 2026-01-01 ~ 2026-01-10 KST
        # Includes Naibod uranus->sun sextile (entry=None, exact=None, exit=2026-01-26 KST)
        res_start = match_saju_period_with_timeline(
            topic="연초 경계 구간",
            start_date=date(2026, 1, 1),
            end_date=date(2026, 1, 10),
            rationale="진입·정확각 None 항목 겹침 검증",
            timeline=self.seoul_timeline_2026_2029,
        )
        naibod_ur_sun = [
            ov
            for ov in res_start.overlaps
            if ov.technique == "naibod_solar_arc"
            and ov.progressed_body == "uranus"
            and ov.natal_body == "sun"
            and ov.aspect_name == "sextile"
        ]
        self.assertEqual(len(naibod_ur_sun), 1)
        self.assertIsNone(naibod_ur_sun[0].orb_entry_utc)
        self.assertIsNone(naibod_ur_sun[0].exact_utc)
        self.assertFalse(naibod_ur_sun[0].exact_in_overlap)
        self.assertEqual(naibod_ur_sun[0].overlap_start_utc, res_start.window_start_utc)
        self.assertEqual(naibod_ur_sun[0].overlap_end_utc, res_start.window_end_utc)

        # 3. Direct natal_chart mode (automatically invokes build_aspect_timeline)
        res_direct = match_saju_period_with_timeline(
            topic="직접 계산 확인",
            start_date=date(2027, 4, 19),
            end_date=date(2027, 4, 19),
            rationale="단일 날짜(하루 전체) 진행 달-출생 달 합 정확각 포함 검증",
            natal_chart=self.seoul_natal,
            orb_deg=0.5,
            techniques=("secondary_progressed_moon",),
        )
        self.assertEqual(len(res_direct.overlaps), 1)
        self.assertEqual(res_direct.overlaps[0].natal_body, "moon")
        self.assertEqual(res_direct.overlaps[0].aspect_name, "conjunction")
        self.assertTrue(res_direct.overlaps[0].exact_in_overlap)

    def test_no_overlap_cases_and_validation(self) -> None:
        # Case A: SP Moon has zero hits in Jan~Feb 2026 (first entry is 2026-03-01 18:21 KST)
        sp_only_timeline = [
            ev
            for ev in self.seoul_timeline_2026_2029
            if ev.technique == "secondary_progressed_moon"
        ]
        empty_sp = match_saju_period_with_timeline(
            topic="겹침 없음 (SP Moon)",
            start_date=date(2026, 1, 1),
            end_date=date(2026, 2, 15),
            rationale="2026년 3월 1일 이전 구간",
            timeline=sp_only_timeline,
        )
        self.assertEqual(empty_sp.overlaps, ())

        # Case B: Saju period completely outside timeline range (2025 vs 2026~2029 timeline)
        empty_outside = match_saju_period_with_timeline(
            topic="겹침 없음 (범위 밖)",
            start_date=date(2025, 6, 1),
            end_date=date(2025, 6, 30),
            rationale="타임라인 범위 이전 구간",
            timeline=self.seoul_timeline_2026_2029,
        )
        self.assertEqual(empty_outside.overlaps, ())

        # Validation errors
        with self.assertRaises(ValueError):
            match_saju_period_with_timeline(
                topic="역전 날짜",
                start_date=date(2027, 10, 31),
                end_date=date(2027, 10, 1),
                rationale="오류 검증",
                timeline=self.seoul_timeline_2026_2029,
            )
        with self.assertRaises(ValueError):
            match_saju_period_with_timeline(
                topic="소스 누락",
                start_date=date(2027, 10, 1),
                end_date=date(2027, 10, 31),
                rationale="오류 검증",
            )
        with self.assertRaises(TypeError):
            match_saju_period_with_timeline(
                topic="datetime 거부",
                start_date=datetime(2027, 10, 1, 0, 0, 0),
                end_date=date(2027, 10, 31),
                rationale="날짜 타입만 허용",
                timeline=self.seoul_timeline_2026_2029,
            )


if __name__ == "__main__":
    unittest.main()
