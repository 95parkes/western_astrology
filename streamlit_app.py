from __future__ import annotations

from datetime import date, timedelta
import time

import streamlit as st

from web_app import WebValidationError, compute_web_report_payload


TECHNIQUE_LABELS = {
    "true_solar_arc": "True Solar Arc",
    "naibod_solar_arc": "Naibod Solar Arc",
    "secondary_progressed_moon": "이차 진행 달",
}
MAX_QUERY_YEARS = 5
RATE_LIMIT_SECONDS = 10


def _query_period_limit_error(start_raw: str, end_raw: str) -> str | None:
    start_text = start_raw.strip()
    end_text = end_raw.strip()
    try:
        start = date.fromisoformat(start_text)
        end = date.fromisoformat(end_text)
    except ValueError:
        return None

    if start.isoformat() != start_text or end.isoformat() != end_text or end < start:
        return None

    if start.year + MAX_QUERY_YEARS > date.max.year:
        return None

    try:
        anniversary = start.replace(year=start.year + MAX_QUERY_YEARS)
    except ValueError:
        anniversary = start.replace(year=start.year + MAX_QUERY_YEARS, day=28)

    latest_end = anniversary - timedelta(days=1)
    if end > latest_end:
        return (
            f"공개 운영 부하 제한으로 조회 기간은 최대 {MAX_QUERY_YEARS}개 "
            f"달력연도까지입니다. 종료일을 {latest_end.isoformat()} 이하로 "
            "조정해 주세요."
        )
    return None


def _session_calculation_rate_limited() -> bool:
    last_calculation_at = st.session_state.get("last_calculation_at")
    return (
        last_calculation_at is not None
        and time.monotonic() - last_calculation_at < RATE_LIMIT_SECONDS
    )


def _clear_income_reference_date() -> None:
    st.session_state["income_reference_date"] = ""


def _render_income_result(income: dict, query_days: int) -> None:
    st.subheader("대조 결과")
    st.write(f"**판정:** {income['judgment']}")
    st.write(income["judgment_reason"])
    st.write(f"**통보일:** {income['notice_date']} · **결정일:** {income['decision_date']}")

    reference_label = (
        "연봉 인상 효력일" if income["event_type"] == "연봉 인상"
        else "성과급 실제 지급일" if income["event_type"] == "성과급 지급"
        else "기준일"
    )
    reference_value = (
        income["salary_effective_date"] if income["event_type"] == "연봉 인상"
        else income["bonus_payment_date"] if income["event_type"] == "성과급 지급"
        else "해당 없음"
    )
    st.write(f"**{reference_label}:** {reference_value}")

    if income["basis_date"] is None:
        st.info("일 단위 기준일이 확인되지 않아 날짜 대조를 보류했습니다.")
        return

    comparison = income["astrology_comparison"]
    st.write(f"**대조 기준일:** {comparison['basis_date']} · {comparison['status']}")
    st.write(f"**조회 기간 전체 후보일:** {comparison['candidate_days']}일 (기법 간 중복 제거)")

    for technique, result in comparison["candidate_days_by_technique"].items():
        signed_days = result["nearest_exact_signed_days"]
        if signed_days is None:
            nearest_exact = "미산출 (조회 기간 내 정확각 없음)"
        else:
            nearest_exact = (
                f"{signed_days:+d}일 · {result['nearest_exact_date']}"
            )
        candidate_days = result["candidate_days"]
        percentage = candidate_days / query_days * 100 if query_days else 0
        with st.container(border=True):
            st.markdown(f"**{TECHNIQUE_LABELS.get(technique, technique)}**")
            st.write(f"기준일 포함: {'포함' if result['included'] else '미포함'}")
            st.write(f"최근접 정확각: {nearest_exact}")
            st.write(
                f"후보일: {candidate_days} / {result['query_days']}일 "
                f"({percentage:.2f}%)"
            )


st.set_page_config(page_title="돈 버는 운", page_icon=":material/savings:")
st.title("돈 버는 운")
st.caption("연봉 인상 효력일과 성과급 실제 지급일을 기존 H1·H2 기준으로 대조합니다.")
st.warning(
    "실제 사례 검증 중 — 연봉 인상 적격 사례 1건 · 성과급 실제 지급 적격 사례 0건. "
    "화면 검수에는 합성 사례를 사용합니다."
)
st.info(
    "계산을 위해 출생일시·출생지·사건 날짜가 Streamlit 호스팅 서버로 전송됩니다. "
    "앱 코드는 입력·결과를 파일이나 데이터베이스에 저장하거나 캐시하지 않습니다. "
    "입력 위젯 값은 세션이 유지되는 동안 메모리에 남을 수 있으며, 호스팅 플랫폼의 "
    "운영·로그 처리는 해당 플랫폼 정책을 따릅니다."
)
st.caption(
    "이 결과는 점성술 계산 기준을 확인하는 참고 정보이며, 소득이나 재정 결과를 예측하거나 "
    "재무 조언을 제공하지 않습니다."
)
st.caption("요청 제한: 동일 세션에서는 계산을 10초 간격으로만 요청할 수 있습니다.")

event_type = st.selectbox(
    "소득 사건 유형",
    ("연봉 인상", "성과급 지급", "기타"),
    key="income_event_type",
    on_change=_clear_income_reference_date,
)

with st.form("income_event_form"):
    st.subheader("출생자료")
    birth_left, birth_right = st.columns(2)
    with birth_left:
        birth_date = st.text_input("출생일", placeholder="YYYY-MM-DD")
        birth_time = st.text_input("현지 출생시각", placeholder="HH:MM")
        birth_timezone = st.text_input("출생지 시간대", placeholder="예: Asia/Seoul")
    with birth_right:
        latitude = st.text_input("출생지 위도", placeholder="예: 37.5665")
        longitude = st.text_input("출생지 경도", placeholder="예: 126.9780")
        query_timezone = st.text_input("조회 시간대", placeholder="예: Asia/Seoul")

    st.subheader("조회 조건")
    st.caption("공개 운영 부하 제한: 조회 기간은 최대 5개 달력연도입니다.")
    period_left, period_right = st.columns(2)
    with period_left:
        start_date = st.text_input("조회 시작일", placeholder="YYYY-MM-DD")
        natal_orb = st.text_input("출생 오브 (도)", value="3.0")
    with period_right:
        end_date = st.text_input("조회 종료일", placeholder="YYYY-MM-DD")
        timing_orb = st.text_input("시기 오브 (도)", value="0.5")

    st.subheader("소득 사건")
    event_left, event_right = st.columns(2)
    with event_left:
        notice_date = st.text_input(
            "통보일 (있으면 YYYY-MM-DD, 미확인 시 비움)",
            placeholder="선택 입력",
        )
        reference_label = (
            "연봉 인상 효력일" if event_type == "연봉 인상"
            else "성과급 실제 지급일" if event_type == "성과급 지급"
            else "기타 사건의 기준일 (대조에 사용하지 않음)"
        )
        reference_date = st.text_input(
            reference_label,
            key="income_reference_date",
            placeholder="일: YYYY-MM-DD · 월: YYYY-MM · 연도: YYYY",
            disabled=event_type == "기타",
        )
    with event_right:
        role = st.text_input("직무", placeholder="선택 입력")
        decision_date = st.text_input(
            "결정일 (있으면 YYYY-MM-DD, 미확인 시 비움)",
            placeholder="선택 입력",
        )
        date_precision = st.selectbox(
            "기준일 정밀도",
            ("일", "월", "연도", "기간", "미확인"),
        )
        event_timezone = st.text_input("사건 근무지 시간대", placeholder="예: Asia/Seoul")

    source_url = st.text_input("사건 날짜 출처 링크", placeholder="선택 입력")
    submitted = st.form_submit_button("계산 및 대조", type="primary")

if submitted:
    if period_limit_error := _query_period_limit_error(start_date, end_date):
        st.error(period_limit_error)
    elif _session_calculation_rate_limited():
        st.warning("계산 요청은 동일 세션에서 10초에 한 번만 가능합니다. 잠시 후 다시 시도해 주세요.")
    else:
        st.session_state["last_calculation_at"] = time.monotonic()
        income_event = {
            "event_type": event_type,
            "role": role,
            "notice_date": notice_date,
            "decision_date": decision_date,
            "salary_effective_date": reference_date if event_type == "연봉 인상" else "",
            "bonus_payment_date": reference_date if event_type == "성과급 지급" else "",
            "date_precision": date_precision,
            "timezone": event_timezone,
            "source_url": source_url,
        }
        request_data = {
            "birth_date": birth_date,
            "birth_time": birth_time,
            "lat": latitude,
            "lon": longitude,
            "birth_tz": birth_timezone,
            "start_date": start_date,
            "end_date": end_date,
            "query_tz": query_timezone,
            "natal_orb": natal_orb,
            "timing_orb": timing_orb,
            "time_offset_minutes": 0,
            "income_event": income_event,
        }
        with st.spinner("입력 자료를 검증하고 대조를 계산합니다."):
            try:
                result = compute_web_report_payload(request_data)
            except WebValidationError as exc:
                st.error(str(exc))
                for field_name, message in exc.field_errors.items():
                    st.write(f"- {field_name}: {message}")
            else:
                income_result = result["income_event"]
                if income_result is None:
                    st.error("소득 사건 결과를 만들 수 없습니다.")
                else:
                    query_start = date.fromisoformat(start_date)
                    query_end = date.fromisoformat(end_date)
                    query_days = (query_end - query_start).days + 1
                    _render_income_result(income_result, query_days)
