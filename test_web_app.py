"""Integration and regression tests for B3 local web UI (web_app.py)."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
import json
import unittest
import xml.etree.ElementTree as ET

import career_report
import web_app

SVG_NS = {"svg": "http://www.w3.org/2000/svg"}


class _InMemorySocket:
    """Minimal socket adapter to exercise CareerWebRequestHandler over HTTP/1.1 bytes."""

    def __init__(self, raw_request: bytes) -> None:
        self._rfile = io.BytesIO(raw_request)
        self._wfile = io.BytesIO()

    def makefile(self, mode: str, *args, **kwargs):  # noqa: ANN002, ANN003
        if "r" in mode:
            return self._rfile
        return self._wfile

    def sendall(self, data: bytes) -> None:
        self._wfile.write(data)

    def raw_response(self) -> bytes:
        return self._wfile.getvalue()


class _DummyServer:
    server_name = "127.0.0.1"
    server_port = 8000


def _dispatch_http(
    method: str,
    target: str,
    body_obj: dict | None = None,
) -> tuple[int, dict[str, str], bytes, str]:
    """Send an HTTP/1.1 request through CareerWebRequestHandler and capture response + logs."""
    body_bytes = (
        json.dumps(body_obj, ensure_ascii=False).encode("utf-8")
        if body_obj is not None
        else b""
    )
    headers = [f"{method} {target} HTTP/1.1", "Host: 127.0.0.1:8000"]
    if body_obj is not None:
        headers.append("Content-Type: application/json")
        headers.append(f"Content-Length: {len(body_bytes)}")
    raw_req = ("\r\n".join(headers) + "\r\n\r\n").encode("ascii") + body_bytes

    sock = _InMemorySocket(raw_req)
    stderr_buf = io.StringIO()
    with redirect_stderr(stderr_buf):
        web_app.CareerWebRequestHandler(sock, ("127.0.0.1", 50000), _DummyServer())

    raw_resp = sock.raw_response()
    head_bytes, _, resp_body = raw_resp.partition(b"\r\n\r\n")
    head_lines = head_bytes.decode("iso-8859-1").split("\r\n")
    status_code = int(head_lines[0].split(" ", 2)[1])
    resp_headers: dict[str, str] = {}
    for line in head_lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            resp_headers[k.strip().lower()] = v.strip()
    return status_code, resp_headers, resp_body, stderr_buf.getvalue()


def _post_api(payload: dict) -> tuple[int, dict, str]:
    status, _, body, logs = _dispatch_http("POST", "/api/report", payload)
    return status, json.loads(body.decode("utf-8")), logs


class CareerWebAppTests(unittest.TestCase):
    """End-to-end HTTP handler & API parity tests for B3 local web UI."""

    def test_index_html_required_copy_privacy_and_no_profection(self) -> None:
        """GET / returns required title, copy, default orbs, POST form, and excludes Profections."""
        status, headers, body, logs = _dispatch_http(
            "GET", "/?birth_date=2000-01-01&lat=37.5665"
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("cache-control"), "no-store")
        # Query parameters containing birth info must be stripped from server logs
        self.assertNotIn("2000-01-01", logs)
        self.assertNotIn("37.5665", logs)
        self.assertIn("GET /", logs)

        html_text = body.decode("utf-8")
        self.assertIn("승진·보직 참고 타임라인", html_text)
        self.assertIn(
            "설정한 오브 안에서 점성술 각이 형성되는 기간입니다.",
            html_text,
        )
        self.assertIn("표시 기준 더 보기", html_text)
        self.assertIn("<h2>조회 결과</h2>", html_text)
        self.assertIn('method="post"', html_text)
        self.assertIn('value="3.0"', html_text)
        self.assertIn('value="0.5"', html_text)
        self.assertIn(
            'id="job-change-result" class="job-change-result hidden"',
            html_text,
        )
        result_style = html_text.split(".job-change-result {", 1)[1].split("}", 1)[0]
        self.assertNotIn("display:", result_style)
        self.assertNotIn("프로펙션", html_text)
        self.assertIn('data-tech="true_solar_arc" checked', html_text)
        self.assertIn('data-tech="naibod_solar_arc" checked', html_text)
        self.assertIn('data-tech="secondary_progressed_moon" checked', html_text)

        # Health endpoint & strict 127.0.0.1 bind check
        h_status, _, h_body, _ = _dispatch_http("GET", "/health")
        self.assertEqual(h_status, 200)
        self.assertEqual(json.loads(h_body.decode("utf-8")), {"status": "ok"})
        with self.assertRaises(ValueError):
            web_app.create_server(host="0.0.0.0", port=0)

    def test_seoul_example_web_matches_cli_and_cross_year_and_clipped_cases(self) -> None:
        """Seoul example: web SVG, timeline, and downloadable JSON match career_report.py CLI verbatim."""
        # 1. Run CLI career_report.py --format json
        cli_buf = io.StringIO()
        with redirect_stdout(cli_buf):
            rc = career_report.main(
                [
                    "--birth-datetime", "2000-01-01 12:00",
                    "--lat", "37.5665",
                    "--lon", "126.9780",
                    "--birth-tz", "Asia/Seoul",
                    "--start-date", "2026-01-01",
                    "--end-date", "2029-12-31",
                    "--query-tz", "Asia/Seoul",
                    "--natal-orb", "3.0",
                    "--timing-orb", "0.5",
                    "--format", "json",
                ]
            )
        self.assertEqual(rc, 0)
        cli_json = json.loads(cli_buf.getvalue())

        # 2. Call POST /api/report and confirm zero PII in server logs
        status, web_data, log_text = _post_api(
            {
                "birth_date": "2000-01-01",
                "birth_time": "12:00",
                "lat": "37.5665",
                "lon": "126.9780",
                "birth_tz": "Asia/Seoul",
                "start_date": "2026-01-01",
                "end_date": "2029-12-31",
                "query_tz": "Asia/Seoul",
                "natal_orb": "3.0",
                "timing_orb": "0.5",
            }
        )
        self.assertEqual(status, 200)
        self.assertNotIn("2000-01-01", log_text)
        self.assertNotIn("12:00", log_text)
        self.assertNotIn("37.5665", log_text)
        self.assertNotIn("126.9780", log_text)

        # Full downloadable JSON matches CLI verbatim
        self.assertEqual(web_data["report_json"], cli_json)
        self.assertEqual(
            web_data["report_json"]["career_timing"]["counts"],
            {"true_solar_arc": 6, "naibod_solar_arc": 6, "secondary_progressed_moon": 3, "total": 15},
        )

        # SVG chart matches natal reading table & CLI career_natal_evidence (10 planets + ASC/MC + 12 houses)
        svg_root = ET.fromstring(web_data["chart_svg"])
        planets_svg = {
            n.attrib["data-body"]: float(n.attrib["data-longitude"])
            for n in svg_root.findall(".//svg:g[@class='natal-planet']", SVG_NS)
        }
        self.assertEqual(len(planets_svg), 10)
        for p in web_data["natal_reading"]["placements"]:
            self.assertAlmostEqual(planets_svg[p["name"]], p["longitude_deg"], places=5)

        angles_svg = {
            n.attrib["data-angle"]: float(n.attrib["data-longitude"])
            for n in svg_root.findall(".//svg:g[@class='chart-angle']", SVG_NS)
        }
        angles_tbl = {a["name"]: a["longitude_deg"] for a in web_data["natal_reading"]["angles"]}
        self.assertAlmostEqual(angles_svg["asc"], angles_tbl["asc"], places=5)
        self.assertAlmostEqual(angles_svg["mc"], angles_tbl["mc"], places=5)
        self.assertAlmostEqual(
            angles_svg["mc"],
            cli_json["career_natal_evidence"]["mc"]["longitude_deg"],
            places=5,
        )
        self.assertAlmostEqual(
            planets_svg[cli_json["career_natal_evidence"]["tenth_house_ruler"]["name"]],
            cli_json["career_natal_evidence"]["tenth_house_ruler"]["longitude_deg"],
            places=5,
        )

        houses_svg = {
            int(n.attrib["data-cusp-house"]): float(n.attrib["data-longitude"])
            for n in svg_root.findall(".//svg:g[@class='house-cusp']", SVG_NS)
        }
        self.assertEqual(len(houses_svg), 12)
        for cusp in web_data["natal_reading"]["cusps"]:
            self.assertAlmostEqual(houses_svg[cusp["house"]], cusp["longitude_deg"], places=5)

        # Verify multi-year switching structure (2026..2029) & cross-year event splitting
        cal = web_data["calendar"]
        self.assertEqual(cal["years"], [2026, 2027, 2028, 2029])
        self.assertFalse(cal["has_company_schedule"])

        # True SA pluto->sun conjunction (exact 2028-01-13 KST) spans 2027 -> 2028
        pluto_sun = [
            ev for ev in cal["events_by_id"].values()
            if ev["technique"] == "true_solar_arc"
            and ev["progressed_body"] == "pluto"
            and ev["natal_body"] == "sun"
        ]
        self.assertEqual(len(pluto_sun), 1)
        ps_id = pluto_sun[0]["id"]
        self.assertEqual(pluto_sun[0]["exact_date"], "2028-01-13")
        segs_2027 = [s for s in cal["year_views"]["2027"]["rows"]["true_solar_arc"] if s["event_id"] == ps_id]
        segs_2028 = [s for s in cal["year_views"]["2028"]["rows"]["true_solar_arc"] if s["event_id"] == ps_id]
        self.assertEqual(len(segs_2027), 1)
        self.assertEqual(len(segs_2028), 1)
        self.assertTrue(segs_2027[0]["continues_to_next_year"])
        self.assertFalse(segs_2027[0]["exact_in_year"])
        self.assertTrue(segs_2028[0]["continues_from_prev_year"])
        self.assertTrue(segs_2028[0]["exact_in_year"])
        self.assertIsNotNone(segs_2028[0]["exact_pct"])

        # Verify query-boundary clipped interval (clipped_end=True at 2029-12-31)
        clipped_2029 = [
            s for tech in ("true_solar_arc", "naibod_solar_arc")
            for s in cal["year_views"]["2029"]["rows"][tech]
            if s["clipped_end"]
        ]
        self.assertGreater(len(clipped_2029), 0)

    def test_query_start_date_cannot_precede_birth_date_in_query_timezone(self) -> None:
        """Web requests reject pre-birth query dates using the query timezone's birth date."""
        base_req = {
            "birth_date": "2028-01-01",
            "birth_time": "12:00",
            "lat": "37.5665",
            "lon": "126.9780",
            "birth_tz": "Asia/Seoul",
            "start_date": "2026-01-01",
            "end_date": "2029-12-31",
            "query_tz": "Asia/Seoul",
            "natal_orb": "3.0",
            "timing_orb": "0.5",
        }
        error_text = "조회 시작일은 출생일과 같거나 이후여야 합니다."

        # This used to calculate and return candidates from before the birth date.
        status_before, data_before, _ = _post_api(base_req)
        self.assertEqual(status_before, 400)
        self.assertEqual(data_before["field_errors"]["start_date"], error_text)
        self.assertEqual(data_before["error"], error_text)

        # Starting on the birth date remains valid.
        status_same_day, _, _ = _post_api(
            {**base_req, "start_date": "2028-01-01", "end_date": "2028-01-01"}
        )
        self.assertEqual(status_same_day, 200)

        # Tokyo birth time is still the previous calendar date in Los Angeles.
        boundary_req = {
            **base_req,
            "birth_date": "2000-01-01",
            "birth_time": "00:30",
            "birth_tz": "Asia/Tokyo",
            "start_date": "1999-12-31",
            "end_date": "1999-12-31",
            "query_tz": "America/Los_Angeles",
        }
        status_query_birth_day, _, _ = _post_api(boundary_req)
        self.assertEqual(status_query_birth_day, 200)

        status_before_query_birth_day, data_before_query_birth_day, _ = _post_api(
            {**boundary_req, "start_date": "1999-12-30", "end_date": "1999-12-30"}
        )
        self.assertEqual(status_before_query_birth_day, 400)
        self.assertEqual(
            data_before_query_birth_day["field_errors"]["start_date"],
            error_text,
        )

    def test_dst_ambiguous_nonexistent_and_missing_birth_time_field_errors(self) -> None:
        """Missing birth time, DST fall-back ambiguous, and spring-forward non-existent map to field errors."""
        base_req = {
            "birth_date": "2023-11-05",
            "birth_time": "01:30",
            "lat": "40.7128",
            "lon": "-74.0060",
            "birth_tz": "America/New_York",
            "start_date": "2026-01-01",
            "end_date": "2026-12-31",
            "query_tz": "America/New_York",
        }

        # 1. DST fall-back ambiguous without fold -> HTTP 400 + birth_time & fold field errors
        st_amb, data_amb, _ = _post_api(base_req)
        self.assertEqual(st_amb, 400)
        self.assertIn("birth_time", data_amb["field_errors"])
        self.assertIn("fold", data_amb["field_errors"])

        # With explicit fold=1 -> succeeds (HTTP 200)
        st_ok, _, _ = _post_api({**base_req, "fold": "1"})
        self.assertEqual(st_ok, 200)

        # 2. DST spring-forward non-existent time -> HTTP 400 + birth_time field error
        st_gap, data_gap, _ = _post_api(
            {**base_req, "birth_date": "2023-03-12", "birth_time": "02:30"}
        )
        self.assertEqual(st_gap, 400)
        self.assertIn("birth_time", data_gap["field_errors"])

        # 3. Missing birth time -> HTTP 400 + birth_time field error
        st_miss, data_miss, _ = _post_api({**base_req, "birth_time": ""})
        self.assertEqual(st_miss, 400)
        self.assertIn("birth_time", data_miss["field_errors"])

    def test_no_exact_inside_query_window_and_optional_company_schedule_row(self) -> None:
        """Query window overlapping orb without exact displays '조회 기간 내 정확각 없음' and optional schedule row."""
        # Seoul 2000-01-01 12:00 queried on 2027-08-01 ~ 2027-11-30:
        # True SA pluto->sun enters before 2027-08-01, exact is 2028-01-13 (outside window), exits in 2028.
        status, data, _ = _post_api(
            {
                "birth_date": "2000-01-01",
                "birth_time": "12:00",
                "lat": "37.5665",
                "lon": "126.9780",
                "birth_tz": "Asia/Seoul",
                "start_date": "2027-08-01",
                "end_date": "2027-11-30",
                "query_tz": "Asia/Seoul",
                "natal_orb": "3.0",
                "timing_orb": "0.5",
                "schedule_periods": "2027-10-01~2027-10-15",
            }
        )
        self.assertEqual(status, 200)
        cal = data["calendar"]
        no_exact_events = [
            ev for ev in cal["events_by_id"].values() if not ev["has_exact_in_query"]
        ]
        self.assertGreater(len(no_exact_events), 0)
        for ev in no_exact_events:
            self.assertIsNone(ev["exact_query_tz"])
            self.assertEqual(ev["exact_status_text"], "조회 기간 내 정확각 없음")

        # Both start and end clipped for an interior window inside a 1-year Solar Arc orb
        clipped_both = [
            s for s in cal["year_views"]["2027"]["rows"]["true_solar_arc"]
            if s["clipped_start"] and s["clipped_end"] and not s["exact_in_year"]
        ]
        self.assertGreater(len(clipped_both), 0)

        # Confirmed company schedule row appears ONLY when provided
        self.assertTrue(cal["has_company_schedule"])
        sched_segs = cal["year_views"]["2027"]["schedule_segments"]
        self.assertEqual(len(sched_segs), 1)
        self.assertEqual(sched_segs[0]["start_date"], "2027-10-01")
        self.assertEqual(sched_segs[0]["end_date"], "2027-10-15")

    def test_d3_job_change_menu_applies_d1_judgment_and_does_not_guess_month_dates(self) -> None:
        status, _, body, _ = _dispatch_http("GET", "/")
        self.assertEqual(status, 200)
        html_text = body.decode("utf-8")
        self.assertIn("이직 메뉴", html_text)
        self.assertIn("실제 직무 시작일 (YYYY-MM-DD)", html_text)
        self.assertIn("이직 사례 판정 및 대조", html_text)
        self.assertIn("조회 기간 전체 후보일", html_text)
        self.assertIn("최근접 정확각", html_text)

        base = {
            "birth_date": "2000-01-01",
            "birth_time": "12:00",
            "lat": "37.5665",
            "lon": "126.9780",
            "birth_tz": "Asia/Seoul",
            "start_date": "2026-01-01",
            "end_date": "2029-12-31",
            "query_tz": "Asia/Seoul",
            "natal_orb": "3.0",
            "timing_orb": "0.5",
        }

        st_exact, exact, _ = _post_api({
            **base,
            "job_change": {
                "event_type": "외부 회사 이직",
                "company_relation": "별도 회사",
                "previous_company": "가상 A사",
                "new_company": "가상 B사",
                "actual_start_date": "2028-01-13",
                "effective_start_date": "",
                "date_precision": "일",
                "timezone": "Asia/Seoul",
                "source_url": "미확인",
            },
        })
        self.assertEqual(st_exact, 200)
        self.assertEqual(exact["job_change"]["judgment"], "포함")
        self.assertEqual(exact["job_change"]["basis_date"], "2028-01-13")
        exact_comparison = exact["job_change"]["astrology_comparison"]
        self.assertIn("true_solar_arc", exact_comparison["exact_matches"])
        self.assertTrue(exact_comparison["event_in_candidate_period"])
        self.assertEqual(exact_comparison["nearest_exact_distance_days"], 0)
        self.assertGreater(exact_comparison["candidate_days"], 0)
        self.assertEqual(
            exact_comparison["candidate_days_by_technique"]["true_solar_arc"]["candidate_days"],
            746,
        )

        screened_case = web_app._evaluate_job_change_event({
            "event_type": "외부 회사 이직",
            "company_relation": "별도 회사",
            "previous_company": "WJZ-TV",
            "new_company": "WLS-TV",
            "date_precision": "연도",
            "timezone": "미확인",
            "source_url": "https://en.wikipedia.org/wiki/Oprah_Winfrey",
        })
        self.assertEqual(
            screened_case["judgment"],
            "날짜 정밀도 부족으로 일 단위 대조 보류",
        )
        self.assertIsNone(screened_case["basis_date"])

        st_month, month, _ = _post_api({
            **base,
            "job_change": {
                "event_type": "외부 회사 이직",
                "company_relation": "별도 회사",
                "actual_start_date": "",
                "effective_start_date": "",
                "date_precision": "월",
            },
        })
        self.assertEqual(st_month, 200)
        self.assertEqual(month["job_change"]["judgment"], "날짜 정밀도 부족으로 일 단위 대조 보류")
        self.assertIsNone(month["job_change"]["basis_date"])

        st_internal, internal, _ = _post_api({
            **base,
            "job_change": {
                "event_type": "동일 회사 내부 승진·보직 이동",
                "company_relation": "동일 회사",
                "actual_start_date": "2027-07-01",
                "effective_start_date": "2027-07-01",
                "date_precision": "일",
            },
        })
        self.assertEqual(st_internal, 200)
        self.assertEqual(internal["job_change"]["judgment"], "첫 검증 범위 제외")

    def test_d3_p04_reproduces_c3_baseline_metrics(self) -> None:
        status, data, _ = _post_api({
            "birth_date": "1975-05-30",
            "birth_time": "05:10",
            "lat": "44.9591",
            "lon": "-89.6301",
            "birth_tz": "America/Chicago",
            "start_date": "2011-01-01",
            "end_date": "2013-12-31",
            "query_tz": "America/Los_Angeles",
            "natal_orb": "3.0",
            "timing_orb": "0.5",
            "job_change": {
                "event_type": "외부 회사 이직",
                "company_relation": "별도 회사",
                "previous_company": "Google",
                "new_company": "Yahoo!",
                "effective_start_date": "2012-07-17",
                "actual_start_date": "",
                "date_precision": "일",
                "timezone": "America/Los_Angeles",
                "source_url": "SEC Form 8-K",
            },
        })
        self.assertEqual(status, 200)
        self.assertEqual(data["job_change"]["judgment"], "포함")
        self.assertEqual(data["job_change"]["basis_date"], "2012-07-17")

        comparison = data["job_change"]["astrology_comparison"]
        expected = {
            "true_solar_arc": (False, 321, 470),
            "naibod_solar_arc": (True, -18, 513),
            "secondary_progressed_moon": (True, 3, 58),
        }
        for technique, (included, signed_days, candidate_days) in expected.items():
            result = comparison["candidate_days_by_technique"][technique]
            self.assertEqual(result["included"], included)
            self.assertEqual(result["nearest_exact_signed_days"], signed_days)
            self.assertEqual(result["candidate_days"], candidate_days)
            self.assertEqual(result["query_days"], 1096)
        self.assertEqual(comparison["candidate_days"], 892)

    def test_d4_retirement_menu_distinguishes_types_and_does_not_guess_dates(self) -> None:
        status, _, body, _ = _dispatch_http("GET", "/")
        self.assertEqual(status, 200)
        html_text = body.decode("utf-8")
        self.assertIn("퇴직 메뉴", html_text)
        self.assertIn("자발 퇴사", html_text)
        self.assertIn("정년 퇴직", html_text)
        self.assertIn("비자발 종료", html_text)
        self.assertIn("퇴직 사례 판정 및 대조", html_text)
        self.assertIn("조회 기간 후보일", html_text)

        base = {
            "birth_date": "2000-01-01",
            "birth_time": "12:00",
            "lat": "37.5665",
            "lon": "126.9780",
            "birth_tz": "Asia/Seoul",
            "start_date": "2026-01-01",
            "end_date": "2029-12-31",
            "query_tz": "Asia/Seoul",
            "natal_orb": "3.0",
            "timing_orb": "0.5",
        }

        st_exact, exact, _ = _post_api({
            **base,
            "retirement": {
                "event_type": "자발 퇴사",
                "previous_company": "가상 A사",
                "previous_role": "제품 책임자",
                "actual_retirement_date": "2028-01-13",
                "effective_retirement_date": "",
                "date_precision": "일",
                "timezone": "Asia/Seoul",
                "source_url": "미확인",
            },
        })
        self.assertEqual(st_exact, 200)
        self.assertEqual(exact["retirement"]["judgment"], "포함")
        self.assertEqual(exact["retirement"]["basis_date"], "2028-01-13")
        exact_comparison = exact["retirement"]["astrology_comparison"]
        self.assertIn("true_solar_arc", exact_comparison["exact_matches"])
        self.assertEqual(exact_comparison["nearest_exact_distance_days"], 0)

        st_month, month, _ = _post_api({
            **base,
            "retirement": {
                "event_type": "정년 퇴직",
                "actual_retirement_date": "",
                "effective_retirement_date": "",
                "date_precision": "월",
            },
        })
        self.assertEqual(st_month, 200)
        self.assertEqual(
            month["retirement"]["judgment"],
            "날짜 정밀도 부족으로 일 단위 대조 보류",
        )
        self.assertIsNone(month["retirement"]["basis_date"])

        screened = web_app._evaluate_retirement_event({
            "event_type": "비자발 종료",
            "previous_company": "가상 B사",
            "previous_role": "재무 담당자",
            "effective_retirement_date": "2027-12-31",
            "date_precision": "일",
            "timezone": "Asia/Seoul",
            "source_url": "미확인",
        })
        self.assertEqual(screened["judgment"], "포함")
        self.assertEqual(screened["basis_date"], "2027-12-31")

        other = web_app._evaluate_retirement_event({
            "event_type": "기타",
            "date_precision": "일",
        })
        self.assertEqual(other["judgment"], "사건 유형 확인 필요")

        unclassified_retirement = web_app._evaluate_retirement_event({
            "event_type": "유형 미확정",
            "effective_retirement_date": "2001-09-07",
            "date_precision": "일",
        })
        self.assertEqual(unclassified_retirement["judgment"], "퇴직 유형 미확정")
        self.assertEqual(unclassified_retirement["basis_date"], "2001-09-07")

    def test_h1_income_event_uses_type_specific_reference_dates(self) -> None:
        status, _, body, _ = _dispatch_http("GET", "/")
        self.assertEqual(status, 200)
        html_text = body.decode("utf-8")
        self.assertIn("돈 버는 운", html_text)
        self.assertIn("실제 사례 검증 중", html_text)
        self.assertIn("연봉 인상 적격 사례 1건", html_text)
        self.assertIn("성과급 실제 지급 적격 사례 0건", html_text)
        self.assertIn("연봉 인상 효력일", html_text)
        self.assertIn("성과급 실제 지급일", html_text)
        self.assertIn('id="income-raise-date-field"', html_text)
        self.assertIn('id="income-bonus-date-field"', html_text)
        self.assertIn('class="field hidden"', html_text)
        self.assertIn('incomeEventType.addEventListener("change"', html_text)
        self.assertIn("통보일", html_text)
        self.assertIn("결정일", html_text)
        self.assertIn("소득 사건 판정 및 대조", html_text)

        base = {
            "birth_date": "2000-01-01",
            "birth_time": "12:00",
            "lat": "37.5665",
            "lon": "126.9780",
            "birth_tz": "Asia/Seoul",
            "start_date": "2026-01-01",
            "end_date": "2029-12-31",
            "query_tz": "Asia/Seoul",
            "natal_orb": "3.0",
            "timing_orb": "0.5",
        }

        st_raise, raise_result, _ = _post_api({
            **base,
            "income_event": {
                "event_type": "연봉 인상",
                "notice_date": "2027-12-20",
                "decision_date": "2027-12-15",
                "salary_effective_date": "2028-01-13",
                "bonus_payment_date": "",
                "date_precision": "일",
            },
        })
        self.assertEqual(st_raise, 200)
        salary_event = raise_result["income_event"]
        self.assertEqual(salary_event["judgment"], "포함")
        self.assertEqual(salary_event["notice_date"], "2027-12-20")
        self.assertEqual(salary_event["decision_date"], "2027-12-15")
        self.assertEqual(salary_event["basis_date"], "2028-01-13")
        self.assertEqual(
            salary_event["astrology_comparison"]["basis_date"],
            "2028-01-13",
        )

        st_bonus, bonus_result, _ = _post_api({
            **base,
            "income_event": {
                "event_type": "성과급 지급",
                "notice_date": "2027-02-25",
                "decision_date": "2027-02-20",
                "salary_effective_date": "",
                "bonus_payment_date": "2027-06-17",
                "date_precision": "일",
            },
        })
        self.assertEqual(st_bonus, 200)
        bonus_event = bonus_result["income_event"]
        self.assertEqual(bonus_event["judgment"], "포함")
        self.assertEqual(bonus_event["basis_date"], "2027-06-17")
        self.assertEqual(bonus_event["decision_date"], "2027-02-20")

        st_unpaid, unpaid_result, _ = _post_api({
            **base,
            "income_event": {
                "event_type": "성과급 지급",
                "notice_date": "2027-02-25",
                "decision_date": "2027-02-20",
                "bonus_payment_date": "",
                "date_precision": "일",
            },
        })
        self.assertEqual(st_unpaid, 200)
        self.assertEqual(
            unpaid_result["income_event"]["judgment"],
            "근거 부족으로 판정 보류",
        )
        self.assertIsNone(unpaid_result["income_event"]["basis_date"])
        self.assertEqual(
            unpaid_result["income_event"]["astrology_comparison"]["status"],
            "대조 미대상",
        )

        st_month, month_result, _ = _post_api({
            **base,
            "income_event": {
                "event_type": "연봉 인상",
                "salary_effective_date": "",
                "date_precision": "월",
            },
        })
        self.assertEqual(st_month, 200)
        self.assertEqual(
            month_result["income_event"]["judgment"],
            "날짜 정밀도 부족으로 일 단위 대조 보류",
        )
        self.assertIsNone(month_result["income_event"]["basis_date"])

        st_bad_date, bad_date_result, _ = _post_api({
            **base,
            "income_event": {
                "event_type": "연봉 인상",
                "salary_effective_date": "2028-02-30",
                "date_precision": "일",
            },
        })
        self.assertEqual(st_bad_date, 400)
        self.assertIn("income_event.salary_effective_date", bad_date_result["field_errors"])

    def test_h2_income_reference_report_reuses_all_three_timing_methods(self) -> None:
        status, _, body, _ = _dispatch_http("GET", "/")
        self.assertEqual(status, 200)
        html_text = body.decode("utf-8")
        self.assertIn("기법별 계산 근거 보기", html_text)
        self.assertIn("미산출 (조회 기간 내 정확각 없음)", html_text)

        base = {
            "birth_date": "2000-01-01",
            "birth_time": "12:00",
            "lat": "37.5665",
            "lon": "126.9780",
            "birth_tz": "Asia/Seoul",
            "start_date": "2026-01-01",
            "end_date": "2029-12-31",
            "query_tz": "Asia/Seoul",
            "natal_orb": "3.0",
            "timing_orb": "0.5",
        }
        expected_techniques = {
            "true_solar_arc",
            "naibod_solar_arc",
            "secondary_progressed_moon",
        }
        synthetic_cases = (
            ("연봉 인상", "salary_effective_date", "2028-01-13"),
            ("성과급 지급", "bonus_payment_date", "2027-06-17"),
        )
        for event_type, date_field, reference_date in synthetic_cases:
            status, result, _ = _post_api({
                **base,
                "income_event": {
                    "event_type": event_type,
                    date_field: reference_date,
                    "date_precision": "일",
                },
            })
            self.assertEqual(status, 200)
            income = result["income_event"]
            self.assertEqual(income["basis_date"], reference_date)
            calculation_basis = income["calculation_basis"]
            self.assertEqual(
                calculation_basis["interpretation_status"],
                "소득 사건별 선택 규칙 검토 중",
            )
            events_by_technique = calculation_basis["candidate_events_by_technique"]
            self.assertEqual(set(events_by_technique), expected_techniques)
            for events in events_by_technique.values():
                self.assertTrue(events)
                self.assertIn("candidate_period", events[0])
                self.assertIn("aspect_label", events[0])
                self.assertIn("exact_display", events[0])
                self.assertIn("selection_reasons", events[0])

            for result_by_technique in income["astrology_comparison"][
                "candidate_days_by_technique"
            ].values():
                self.assertIn("included", result_by_technique)
                self.assertIn("candidate_days", result_by_technique)
                self.assertIn("query_days", result_by_technique)
                if result_by_technique["nearest_exact_date"] is None:
                    self.assertIsNone(result_by_technique["nearest_exact_distance_days"])
                    self.assertIsNone(result_by_technique["nearest_exact_signed_days"])

        status, month_result, _ = _post_api({
            **base,
            "income_event": {
                "event_type": "연봉 인상",
                "salary_effective_date": "2027-06",
                "date_precision": "월",
            },
        })
        self.assertEqual(status, 200)
        month_income = month_result["income_event"]
        self.assertEqual(month_income["salary_effective_date"], "2027-06")
        self.assertIsNone(month_income["basis_date"])
        self.assertEqual(
            month_income["judgment"],
            "날짜 정밀도 부족으로 일 단위 대조 보류",
        )
        self.assertEqual(
            set(month_income["calculation_basis"]["candidate_events_by_technique"]),
            expected_techniques,
        )

        no_exact_base = {
            **base,
            "start_date": "2027-10-15",
            "end_date": "2027-10-15",
            "income_event": {
                "event_type": "성과급 지급",
                "bonus_payment_date": "2027-10-15",
                "date_precision": "일",
            },
        }
        status, no_exact_result, _ = _post_api(no_exact_base)
        self.assertEqual(status, 200)
        no_exact = no_exact_result["income_event"]["astrology_comparison"]
        missing_exact_rows = [
            result
            for result in no_exact["candidate_days_by_technique"].values()
            if result["nearest_exact_date"] is None
        ]
        self.assertTrue(missing_exact_rows)
        self.assertEqual(no_exact["candidate_days"] >= 0, True)
        for result_by_technique in missing_exact_rows:
            self.assertIsNone(result_by_technique["nearest_exact_distance_days"])
            self.assertIsNone(result_by_technique["nearest_exact_signed_days"])

    def test_c5_beta_copy_guardrails_and_zero_candidate_state(self) -> None:
        """C5 core copy, forbidden-claim guardrails, and zero-candidate query state."""
        status, _, body, _ = _dispatch_http("GET", "/")
        self.assertEqual(status, 200)
        html_text = body.decode("utf-8")

        # Required C5 legend & verification status copy
        self.assertIn("설정한 오브 안에서 점성술 각이 형성되는 기간입니다.", html_text)
        self.assertIn(
            "설정한 각도가 정확히 성립하는 시점입니다. 승진이나 발령의 예정일로 해석하지 않습니다.",
            html_text,
        )
        self.assertIn(
            "정확각은 점성술 계산상 각도가 성립하는 시점입니다. 실제 인사 시기를 좁히는 데 도움이 되는지는 검증 중입니다.",
            html_text,
        )
        self.assertIn("선택한 조회 기간에 표시할 후보 구간이 없습니다.", html_text)
        self.assertIn("조회 기간 중 후보일 비율", html_text)

        # Forbidden overclaiming expressions must not appear anywhere in UI
        for forbidden in ("승진 확정", "승진 가능성", "적중률"):
            self.assertNotIn(forbidden, html_text)

        # Zero-candidate query window (Seoul 2026-07-01 ~ 2026-08-31)
        st_empty, data_empty, _ = _post_api(
            {
                "birth_date": "2000-01-01",
                "birth_time": "12:00",
                "lat": "37.5665",
                "lon": "126.9780",
                "birth_tz": "Asia/Seoul",
                "start_date": "2026-07-01",
                "end_date": "2026-08-31",
                "query_tz": "Asia/Seoul",
                "natal_orb": "3.0",
                "timing_orb": "0.5",
            }
        )
        self.assertEqual(st_empty, 200)
        self.assertEqual(data_empty["report_json"]["career_timing"]["counts"]["total"], 0)
        self.assertEqual(data_empty["calendar"]["events_by_id"], {})
        self.assertEqual(data_empty["calendar"]["years"], [2026])
        self.assertEqual(data_empty["calendar"]["months_index"], ["2026-07", "2026-08"])

    def test_result_first_redesign_monthly_list_clipped_copy_and_order(self) -> None:
        """Result-first order (timeline before chart), mobile monthly view, clipped plain copy, 16px/44px."""
        status, _, body, _ = _dispatch_http("GET", "/")
        self.assertEqual(status, 200)
        html_text = body.decode("utf-8")

        # Required lead copy & mobile/desktop structure
        self.assertIn(
            "정확각은 점성술 계산상 각도가 성립하는 시점입니다. 실제 인사 시기를 좁히는 데 도움이 되는지는 검증 중입니다.",
            html_text,
        )
        self.assertIn("고급 설정", html_text)
        self.assertIn("조회 조건 변경", html_text)
        self.assertIn("정확각 ·", html_text)
        self.assertIn("다른 달의 정확각 ·", html_text)
        self.assertIn("조회 기간 내 정확각 없음", html_text)
        self.assertIn("이전 달부터 진행 중", html_text)
        self.assertIn("조회 시작 전부터 진행 중", html_text)
        self.assertIn("대상 · 기법", html_text)
        self.assertIn("표시 기준 더 보기", html_text)
        self.assertIn("font-size: 16px;", html_text)
        self.assertIn("min-height: 44px;", html_text)
        self.assertIn("가로 타임라인 보기 (보조 보기)", html_text)
        self.assertIn("차트 확대 보기", html_text)
        self.assertIn("출생차트 판독표", html_text)

        # Result-first ordering: timeline section appears BEFORE natal chart section in DOM
        self.assertLess(html_text.index('id="timeline-card"'), html_text.index('id="chart-evidence-card"'))

        # Verify monthly list API (chronological, ongoing multi-month candidates, plain clipped copy)
        st, data, _ = _post_api(
            {
                "birth_date": "2000-01-01",
                "birth_time": "12:00",
                "lat": "37.5665",
                "lon": "126.9780",
                "birth_tz": "Asia/Seoul",
                "start_date": "2026-01-01",
                "end_date": "2029-12-31",
                "query_tz": "Asia/Seoul",
                "natal_orb": "3.0",
                "timing_orb": "0.5",
            }
        )
        self.assertEqual(st, 200)
        cal = data["calendar"]
        self.assertEqual(len(cal["months_index"]), 48)
        self.assertEqual(cal["months_index"][0], "2026-01")
        self.assertEqual(cal["months_index"][-1], "2029-12")

        # 2026-01 has the 2 clipped-start Naibod events phrased as '조회 시작 전부터 진행 중'
        jan_2026_items = cal["month_views"]["2026-01"]["items"]
        self.assertEqual(len(jan_2026_items), 2)
        for it in jan_2026_items:
            ev = cal["events_by_id"][str(it["event_id"])]
            self.assertIn("조회 시작 전부터 진행 중", ev["candidate_period_text"])

        # 2028-01 includes ongoing True SA events started in 2027 (pluto->sun exact 2028-01-13)
        jan_2028_items = cal["month_views"]["2028-01"]["items"]
        self.assertGreaterEqual(len(jan_2028_items), 4)
        self.assertTrue(any(it["is_ongoing_from_prev_month"] and it["exact_in_month"] for it in jan_2028_items))


if __name__ == "__main__":
    unittest.main()
