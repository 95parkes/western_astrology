# D4 · GE 잭 웰치 퇴직 사례 검증

## 판정 요약

- **D4 판정**: 포함. 일 단위로 확인된 퇴직 효력일 후보 `2001-09-07`을 대조했습니다.
- **퇴직 유형**: 정년 퇴직. *Los Angeles Times* 부고는 Welch가 “mandatory age 65 retirement”를 거의 1년 미뤘다고 기록합니다. 자발 퇴사나 비자발 종료로 분류하지 않았습니다.
- **예정일**: 2001년 7월 AP 보도에 따르면 4월 퇴직 계획은 Honeywell 합병 추진 때문에 연기됐고, 이후 9월 7일 이사회에서 퇴직한다고 발표했습니다. 4월의 정확한 날짜는 미확인입니다.
- **실제 GE 퇴직/직책 종료일**: `2001-09-07`. AP의 예정 보도와 별도로, *Los Angeles Times* 부고는 9·11 나흘 전에 Welch가 GE에서 물러났다고 기록합니다. CBS는 GE가 그의 퇴직일을 9월 7일로 지칭했다고 보도합니다. 다만 법적 고용관계가 끝난 별도 날짜가 있는지는 확인하지 못했으므로, 이 날짜를 “법적 고용관계 종료일”로 확대 해석하지 않았습니다.
- **퇴직 후 자문**: SEC는 고용 및 퇴직 후 자문 계약을 확인했고, CBS는 Welch가 GE 자문·강의를 계속한다고 보도했습니다. 이후 파트타임 자문, 투자회사 파트너, 기업 컨설턴트 활동도 확인됩니다. 각 자문 역할의 시작일은 미확인이며 퇴직 효력일과 합치지 않았습니다.

## 화면 입력 및 대조 범위

| 입력 | 값 |
|---|---|
| 사례 | General Electric (GE) · Chairman and CEO |
| 출생일시 | `1935-11-19 10:30` (`America/New_York`) |
| 출생 좌표 | Peabody, Massachusetts · `42.533333, -70.933333` |
| 조회 기간 | `2001-01-01` ~ `2001-12-31` (`America/New_York`, 365일) |
| 오브 | 출생 `3.0°` · 시기 `0.5°` |
| D4 퇴직 유형 | 정년 퇴직 |
| 실제 퇴직/직책 종료일 | `2001-09-07` (GE 퇴직으로 보도, 별도 법적 고용 종료일은 미확인) |
| 퇴직 효력일 | `2001-09-07` · 날짜 정밀도 일 |

조회 기간은 별도 지정이 없어 사건 연도 전체로 설정했습니다. 출생 입력은 기존 [P01 보고서](./C3_P01_Jack_Welch.md) 및 P01 회귀 테스트 값을 그대로 재사용했습니다.

## 점성술 대조 결과

| 기법 | 효력일 후보 포함 | 최근접 정확각 | 2001년 후보일 |
|---|---:|---:|---:|
| True Solar Arc | 미포함 | 조회 기간 내 정확각 없음 | 84 / 365일 |
| Naibod Solar Arc | 포함 | `+55일` · `2001-11-01` | 365 / 365일 |
| 이차 진행 달 | 미포함 | `-74일` · `2001-06-25` | 53 / 365일 |
| 전체 (기법 간 중복 제거) | — | — | 365 / 365일 |

수치는 D4 화면에서 `2001-09-07`을 퇴직 효력일로 넣어 산출했습니다. 정확각 거리의 부호는 효력일 기준으로 정확각이 뒤(+) 또는 앞(-)에 있음을 뜻합니다. 화면 검증 중 기간을 1년으로 설정해도 열 제목이 `3년 후보일`로 고정되는 표시 오류를 발견해 `조회 기간 후보일`로 바로잡았습니다.

## 근거 출처

- [Los Angeles Times / Associated Press, “Welch to Retire as GE Chief in Sept.” (2001-07-13)](https://www.latimes.com/archives/la-xpm-2001-jul-13-fi-21776-story.html) — 4월 예정 은퇴 연기와 9월 7일 이사회 퇴직 예정 발표.
- [Los Angeles Times / Bloomberg, “Jack Welch, much-imitated manager who reshaped GE, dies at 84” (2020-03-02)](https://www.latimes.com/obituaries/story/2020-03-02/jack-welch-dead) — 65세 정년 퇴직을 미룬 사실, 9월 11일 나흘 전 GE를 떠난 사실, 퇴직 후 자문·파트너·컨설턴트 활동.
- [CBS News, “GE: SEC Probing Welch's Compensation” (2002-09-16)](https://www.cbsnews.com/news/ge-sec-probing-welchs-compensation/) — GE가 퇴직일을 `2001-09-07`로 지칭하고, 퇴직 후 자문·강의를 계속한다고 보도.
- [SEC, “General Electric Settles SEC Action…” (2004-09-23)](https://www.sec.gov/newsroom/press-releases/2004-135-general-electric-settles-sec-action-disclosure-failures-connection-its-former-ceos-benefits-under) — 고용 및 퇴직 후 자문 계약과 퇴직 후 혜택을 확인.

## 회귀 검증

- 실행 명령: `.\.venv\Scripts\python.exe -m unittest discover`
- 전체: 79건 · 통과 79 · 실패 0 (2026-12-04 실행)
- 기존 전체 회귀 기준 76건보다 3건 증가했습니다. 현재 웹 앱 회귀에는 D4 및 추가 사건 메뉴 회귀도 포함됩니다.
- 직전 단계의 10건은 전체 회귀가 아니라 `.\.venv\Scripts\python.exe -m unittest test_web_app.py`로 실행한 웹 앱 통합 테스트 묶음이었습니다. 현재 `test_web_app.py`는 12건이며, 이전 10건 실행 시점에는 H1/H2 소득 사건 테스트가 추가되기 전이었습니다.
