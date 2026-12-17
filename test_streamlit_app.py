from __future__ import annotations

from pathlib import Path
import unittest

from streamlit.testing.v1 import AppTest


APP_PATH = Path(__file__).with_name("streamlit_app.py")


class StreamlitAppTests(unittest.TestCase):
    def test_income_screen_shows_status_and_hosting_privacy_notice(self) -> None:
        app = AppTest.from_file(str(APP_PATH)).run()

        self.assertEqual(len(app.exception), 0)
        self.assertEqual(app.title[0].value, "돈 버는 운")
        self.assertIn("연봉 인상 1건", app.warning[0].value)
        self.assertIn("성과급 0건", app.warning[0].value)
        self.assertIn("앱에 저장되지 않습니다", app.info[0].value)
        self.assertEqual(len(app.checkbox), 0)
        self.assertNotIn("회사", [widget.label for widget in app.text_input])
        self.assertFalse(any("출생지 위도" == widget.label for widget in app.text_input))
        self.assertFalse(any("출생지 경도" == widget.label for widget in app.text_input))
        self.assertFalse(any("출생지 시간대" == widget.label for widget in app.text_input))
        self.assertFalse(any("조회 시간대" == widget.label for widget in app.text_input))
        self.assertFalse(any("출생 오브" in widget.label for widget in app.text_input))
        self.assertFalse(any("시기 오브" in widget.label for widget in app.text_input))

    def test_event_type_change_switches_and_clears_reference_date(self) -> None:
        app = AppTest.from_file(str(APP_PATH)).run()
        reference_date = next(
            widget for widget in app.text_input if widget.key == "income_reference_date"
        )
        reference_date.set_value("2027-01-05")
        app.run()

        app.selectbox[0].select("성과급을 실제로 받은 날").run()
        reference_date = next(
            widget for widget in app.text_input if widget.key == "income_reference_date"
        )

        self.assertEqual(reference_date.label, "성과급을 실제로 받은 날")
        self.assertEqual(reference_date.value, "")
        self.assertEqual(len(app.exception), 0)

    def test_calculation_does_not_require_a_consent_checkbox(self) -> None:
        app = AppTest.from_file(str(APP_PATH)).run()
        app.form_submit_button[0].click().run()

        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(app.checkbox), 0)
        self.assertTrue(any("출생일을 YYYY-MM-DD 형식으로 입력" in item.value for item in app.error))

    def test_query_period_over_five_years_is_rejected(self) -> None:
        app = AppTest.from_file(str(APP_PATH)).run()
        for widget in app.text_input:
            if widget.label == "처음 보는 날":
                widget.set_value("2021-01-01")
            elif widget.label == "마지막 보는 날":
                widget.set_value("2026-01-01")
        app.form_submit_button[0].click().run()

        self.assertEqual(len(app.exception), 0)
        self.assertTrue(any("최대 5개 달력연도" in item.value for item in app.error))

    def test_five_calendar_years_are_allowed_from_leap_day_start(self) -> None:
        app = AppTest.from_file(str(APP_PATH)).run()
        for widget in app.text_input:
            if widget.label == "처음 보는 날":
                widget.set_value("2024-02-29")
            elif widget.label == "마지막 보는 날":
                widget.set_value("2029-02-27")
        app.form_submit_button[0].click().run()

        self.assertEqual(len(app.exception), 0)
        self.assertFalse(any("최대 5개 달력연도" in item.value for item in app.error))

    def test_calculation_has_ten_second_session_cooldown(self) -> None:
        app = AppTest.from_file(str(APP_PATH)).run()
        for widget in app.text_input:
            if widget.label == "처음 보는 날":
                widget.set_value("2027-01-01")
            elif widget.label == "마지막 보는 날":
                widget.set_value("2027-01-01")
        app.form_submit_button[0].click().run()
        self.assertEqual(len(app.exception), 0)

        app.form_submit_button[0].click().run()

        self.assertEqual(len(app.exception), 0)
        self.assertTrue(any("10초에 한 번만" in item.value for item in app.warning))


if __name__ == "__main__":
    unittest.main()
