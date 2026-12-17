"""C3 Traditional (Hellenistic) astrology calculation module.

Implements three decoupled traditional components while preserving the existing
Placidus baseline in ``ecliptic_calculator.py`` and ``career_report.py``:

1. Whole Sign career & income evidence (2nd, 10th, 11th places + traditional
   rulers, explicitly separated from meridian MC).
2. Day/Night sect (Skyfield unrefracted center altitude of the Sun) and the
   Hellenistic Lots of Fortune and Spirit.
3. ASC-based Annual Profections (Brennan's birthday convention with explicit
   project calendar-date and leap-day boundary decisions).

Literature references:
- Chris Brennan, *Hellenistic Astrology* (2017):
    - Whole Sign places, meridian MC distinction, traditional rulership:
      pp. 360-361, 366-369, 440-442, 455-457.
    - Sect & Lots of Fortune / Spirit: pp. 512-514, 525.
    - Annual Profections: pp. 536-538, 543-545.
- William Lilly, *Christian Astrology*, Book III, p. 716:
    - Contrasting annual boundary via Solar Return (exact return of Sun to
      natal longitude), recorded for distinction and excluded from this phase.
"""

from __future__ import annotations

import calendar
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from skyfield.api import Loader, wgs84

from ecliptic_calculator import (
    DEFAULT_EPHEMERIS_DIR,
    NATAL_CHART_EPHEMERIS_FILE,
    TRADITIONAL_SIGN_RULERS,
    ZODIAC_SIGNS,
    NatalChartResult,
    _get_timescale,
    _normalize_degrees,
    calculate_natal_chart,
    parse_birth_datetime_strict,
)

HOUSE_SYSTEM_WHOLE_SIGN = "whole_sign"
RULERSHIP_SYSTEM_TRADITIONAL = "traditional"
WHOLE_SIGN_CAREER_INCOME_HOUSES: tuple[int, ...] = (2, 10, 11)

SECT_ALTITUDE_TOLERANCE_DEG = 1e-8

RULE_ID_WHOLE_SIGN = "brennan_whole_sign_career_income_v1"
LITERATURE_REF_WHOLE_SIGN = (
    "Chris Brennan, Hellenistic Astrology, pp. 360-361, 366-369, 440-442, 455-457"
)

RULE_ID_LOTS = "brennan_hellenistic_lots_fortune_spirit_v1"
LITERATURE_REF_LOTS = "Chris Brennan, Hellenistic Astrology, pp. 512-514, 525"

RULE_ID_PROFECTION = "brennan_annual_profection_asc_birthday_v1"
LITERATURE_REF_PROFECTION = "Chris Brennan, Hellenistic Astrology, pp. 536-538, 543-545"
LITERATURE_NOTE_LILLY_SOLAR_RETURN = (
    "William Lilly, Christian Astrology, Book III, p. 716 uses the Solar Return "
    "instant (exact return of the Sun to its natal ecliptic longitude) as the annual "
    "boundary; this module implements Brennan's ASC profection with the project's "
    "birthplace local-birthday boundary rule instead."
)

PROFECTION_BOUNDARY_RULE = "birthplace_local_birthday_half_open_feb28_in_common_years"
PROFECTION_PROJECT_DECISIONS: tuple[str, ...] = (
    "연간 프로펙션 기간은 출생지 현지 달력 생일 시작(00:00:00, 포함)부터 다음 현지 생일 시작 직전(미포함)까지 [start_date, end_date)로 정의합니다.",
    "2월 29일 출생자는 평년에는 2월 28일을 연간 경계로 사용하고, 윤년에는 2월 29일로 복귀합니다.",
)


def normalize_longitude_deg(longitude_deg: float) -> float:
    """Normalize a tropical ecliptic longitude strictly into [0.0, 360.0)."""
    return _normalize_degrees(float(longitude_deg))


def longitude_to_sign_info(longitude_deg: float) -> tuple[float, int, str, str, float]:
    """Convert a tropical longitude into normalized degree, sign index (0..11), names, and degree in sign.

    Boundary longitudes such as 30.0, 60.0, ..., 360.0 map to the start (0.0°)
    of the next zodiac sign (360.0° wraps to 0.0° Aries).
    """
    norm = normalize_longitude_deg(longitude_deg)
    sign_index = int(norm // 30.0) % 12
    degree_in_sign = norm - (sign_index * 30.0)
    if degree_in_sign >= 30.0:
        sign_index = (sign_index + 1) % 12
        degree_in_sign = 0.0
    sign_en, sign_ko = ZODIAC_SIGNS[sign_index]
    return norm, sign_index, sign_en, sign_ko, degree_in_sign


def whole_sign_house_number(point_sign_index: int, asc_sign_index: int) -> int:
    """Compute Whole Sign house number (1..12) from sign indices (0..11)."""
    return ((point_sign_index - asc_sign_index) % 12) + 1


def traditional_ruler_for_sign_index(sign_index: int) -> str:
    """Return the traditional planetary ruler for a zodiac sign index (0..11)."""
    sign_en, _ = ZODIAC_SIGNS[sign_index % 12]
    return TRADITIONAL_SIGN_RULERS[sign_en]


@dataclass(frozen=True)
class WholeSignPointPlacement:
    """Tropical zodiac and Whole Sign house placement of a chart point or body."""

    name: str
    longitude_deg: float
    sign_index: int
    sign: str
    sign_ko: str
    degree_in_sign: float
    whole_sign_house: int

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "longitude_deg": self.longitude_deg,
            "sign_index": self.sign_index,
            "sign": self.sign,
            "sign_ko": self.sign_ko,
            "degree_in_sign": self.degree_in_sign,
            "whole_sign_house": self.whole_sign_house,
        }


@dataclass(frozen=True)
class WholeSignPlaceEvidence:
    """Evidence for one Whole Sign place (2nd, 10th, or 11th), including its traditional ruler."""

    house_number: int
    sign_index: int
    sign: str
    sign_ko: str
    occupants: tuple[WholeSignPointPlacement, ...]
    traditional_ruler_name: str
    traditional_ruler: WholeSignPointPlacement | None

    def to_dict(self) -> dict[str, object]:
        return {
            "house_number": self.house_number,
            "sign_index": self.sign_index,
            "sign": self.sign,
            "sign_ko": self.sign_ko,
            "occupants": [p.to_dict() for p in self.occupants],
            "traditional_ruler_name": self.traditional_ruler_name,
            "traditional_ruler": (
                self.traditional_ruler.to_dict()
                if self.traditional_ruler is not None
                else None
            ),
        }


@dataclass(frozen=True)
class WholeSignCareerIncomeEvidence:
    """Whole Sign career & income evidence (2nd, 10th, 11th places) plus separate meridian MC."""

    house_system: str
    rulership_system: str
    rule_id: str
    literature_reference: str
    asc: WholeSignPointPlacement
    mc: WholeSignPointPlacement
    mc_matches_tenth_place: bool
    places: tuple[WholeSignPlaceEvidence, ...]
    all_placements: tuple[WholeSignPointPlacement, ...]
    local_datetime: datetime | None = None
    utc_datetime: datetime | None = None
    latitude_deg: float | None = None
    longitude_deg: float | None = None
    ephemeris_file: str | None = None

    def place(self, house_number: int) -> WholeSignPlaceEvidence:
        for item in self.places:
            if item.house_number == house_number:
                return item
        raise KeyError(f"Whole Sign place {house_number} is not included in places.")

    def to_dict(self) -> dict[str, object]:
        return {
            "house_system": self.house_system,
            "rulership_system": self.rulership_system,
            "rule_id": self.rule_id,
            "literature_reference": self.literature_reference,
            "local_datetime": (
                self.local_datetime.isoformat() if self.local_datetime is not None else None
            ),
            "utc_datetime": (
                self.utc_datetime.isoformat() if self.utc_datetime is not None else None
            ),
            "latitude_deg": self.latitude_deg,
            "longitude_deg": self.longitude_deg,
            "ephemeris_file": self.ephemeris_file,
            "asc": self.asc.to_dict(),
            "mc": self.mc.to_dict(),
            "mc_matches_tenth_place": self.mc_matches_tenth_place,
            "places": {
                str(pl.house_number): pl.to_dict() for pl in self.places
            },
            "all_placements": [p.to_dict() for p in self.all_placements],
        }


def _make_whole_sign_point(
    name: str,
    longitude_deg: float,
    asc_sign_index: int,
) -> WholeSignPointPlacement:
    norm, sign_idx, sign_en, sign_ko, deg_in_sign = longitude_to_sign_info(longitude_deg)
    return WholeSignPointPlacement(
        name=name,
        longitude_deg=norm,
        sign_index=sign_idx,
        sign=sign_en,
        sign_ko=sign_ko,
        degree_in_sign=deg_in_sign,
        whole_sign_house=whole_sign_house_number(sign_idx, asc_sign_index),
    )


def calculate_whole_sign_career_income_from_longitudes(
    asc_longitude_deg: float,
    mc_longitude_deg: float,
    planet_longitudes: Mapping[str, float],
    *,
    local_datetime: datetime | None = None,
    utc_datetime: datetime | None = None,
    latitude_deg: float | None = None,
    longitude_deg: float | None = None,
    ephemeris_file: str | None = None,
) -> WholeSignCareerIncomeEvidence:
    """Compute Whole Sign 2nd, 10th, and 11th place evidence from tropical longitudes.

    Keeps the meridian MC in a dedicated ``mc`` field with its own longitude,
    sign, and Whole Sign house number, distinct from the Whole Sign 10th place.
    """
    asc_norm, asc_sign_idx, asc_en, asc_ko, asc_deg = longitude_to_sign_info(asc_longitude_deg)
    asc_point = WholeSignPointPlacement(
        name="asc",
        longitude_deg=asc_norm,
        sign_index=asc_sign_idx,
        sign=asc_en,
        sign_ko=asc_ko,
        degree_in_sign=asc_deg,
        whole_sign_house=1,
    )
    mc_point = _make_whole_sign_point("mc", mc_longitude_deg, asc_sign_idx)

    placements_by_name: dict[str, WholeSignPointPlacement] = {}
    all_placements: list[WholeSignPointPlacement] = []
    for raw_name, raw_lon in planet_longitudes.items():
        key = raw_name.strip().lower()
        placement = _make_whole_sign_point(key, raw_lon, asc_sign_idx)
        placements_by_name[key] = placement
        all_placements.append(placement)

    places: list[WholeSignPlaceEvidence] = []
    for house_num in WHOLE_SIGN_CAREER_INCOME_HOUSES:
        sign_idx = (asc_sign_idx + house_num - 1) % 12
        sign_en, sign_ko = ZODIAC_SIGNS[sign_idx]
        occupants = tuple(p for p in all_placements if p.whole_sign_house == house_num)
        ruler_name = TRADITIONAL_SIGN_RULERS[sign_en]
        ruler_placement = placements_by_name.get(ruler_name)
        places.append(
            WholeSignPlaceEvidence(
                house_number=house_num,
                sign_index=sign_idx,
                sign=sign_en,
                sign_ko=sign_ko,
                occupants=occupants,
                traditional_ruler_name=ruler_name,
                traditional_ruler=ruler_placement,
            )
        )

    return WholeSignCareerIncomeEvidence(
        house_system=HOUSE_SYSTEM_WHOLE_SIGN,
        rulership_system=RULERSHIP_SYSTEM_TRADITIONAL,
        rule_id=RULE_ID_WHOLE_SIGN,
        literature_reference=LITERATURE_REF_WHOLE_SIGN,
        asc=asc_point,
        mc=mc_point,
        mc_matches_tenth_place=(mc_point.whole_sign_house == 10),
        places=tuple(places),
        all_placements=tuple(all_placements),
        local_datetime=local_datetime,
        utc_datetime=utc_datetime,
        latitude_deg=latitude_deg,
        longitude_deg=longitude_deg,
        ephemeris_file=ephemeris_file,
    )


def extract_whole_sign_career_income_evidence(
    natal_chart: NatalChartResult,
) -> WholeSignCareerIncomeEvidence:
    """Extract Whole Sign 2nd, 10th, and 11th place evidence from an existing NatalChartResult."""
    return calculate_whole_sign_career_income_from_longitudes(
        asc_longitude_deg=natal_chart.asc_longitude_deg,
        mc_longitude_deg=natal_chart.mc_longitude_deg,
        planet_longitudes={p.name: p.longitude_deg for p in natal_chart.planets},
        local_datetime=natal_chart.local_datetime,
        utc_datetime=natal_chart.utc_datetime,
        latitude_deg=natal_chart.latitude_deg,
        longitude_deg=natal_chart.longitude_deg,
        ephemeris_file=natal_chart.ephemeris_path.name,
    )


@dataclass(frozen=True)
class SectUncertaintyCheck:
    """Optional check whether a confirmed birth-time error bound crosses the day/night horizon."""

    uncertainty_minutes: float
    altitude_at_minus_deg: float
    altitude_at_plus_deg: float
    sect_at_minus: str
    sect_at_plus: str
    crosses_day_night_boundary: bool

    def to_dict(self) -> dict[str, object]:
        return {
            "uncertainty_minutes": self.uncertainty_minutes,
            "altitude_at_minus_deg": self.altitude_at_minus_deg,
            "altitude_at_plus_deg": self.altitude_at_plus_deg,
            "sect_at_minus": self.sect_at_minus,
            "sect_at_plus": self.sect_at_plus,
            "crosses_day_night_boundary": self.crosses_day_night_boundary,
        }


@dataclass(frozen=True)
class HellenisticLotsResult:
    """Day/Night sect and Hellenistic Lots of Fortune and Spirit."""

    rule_id: str
    literature_reference: str
    house_system: str
    sect: str
    sun_unrefracted_altitude_deg: float
    altitude_tolerance_deg: float
    altitude_tolerance_note: str
    observer_model: str
    elevation_m: float
    refraction_applied: bool
    solar_center_used: bool
    formula_used: str | None
    fortune: WholeSignPointPlacement | None
    spirit: WholeSignPointPlacement | None
    indeterminate_reason: str | None = None
    uncertainty_check: SectUncertaintyCheck | None = None
    ephemeris_file: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "rule_id": self.rule_id,
            "literature_reference": self.literature_reference,
            "house_system": self.house_system,
            "sect": self.sect,
            "sun_unrefracted_altitude_deg": self.sun_unrefracted_altitude_deg,
            "altitude_tolerance_deg": self.altitude_tolerance_deg,
            "altitude_tolerance_note": self.altitude_tolerance_note,
            "observer_settings": {
                "observer_model": self.observer_model,
                "elevation_m": self.elevation_m,
                "refraction_applied": self.refraction_applied,
                "solar_center_used": self.solar_center_used,
                "ephemeris_file": self.ephemeris_file,
            },
            "formula_used": self.formula_used,
            "fortune": self.fortune.to_dict() if self.fortune is not None else None,
            "spirit": self.spirit.to_dict() if self.spirit is not None else None,
            "indeterminate_reason": self.indeterminate_reason,
            "uncertainty_check": (
                self.uncertainty_check.to_dict()
                if self.uncertainty_check is not None
                else None
            ),
        }


def classify_sect_from_altitude(
    sun_altitude_deg: float,
    altitude_tolerance_deg: float = SECT_ALTITUDE_TOLERANCE_DEG,
) -> str:
    """Classify chart sect from the Sun center's unrefracted altitude in degrees."""
    if altitude_tolerance_deg < 0.0:
        raise ValueError("altitude_tolerance_deg must be non-negative.")
    if abs(sun_altitude_deg) <= altitude_tolerance_deg:
        return "indeterminate"
    return "day" if sun_altitude_deg > 0.0 else "night"


def calculate_sun_unrefracted_altitude(
    utc_dt: datetime,
    latitude_deg: float,
    longitude_deg: float,
    *,
    elevation_m: float = 0.0,
    ephemeris_file: str = NATAL_CHART_EPHEMERIS_FILE,
    ephemeris_dir: Path | str = DEFAULT_EPHEMERIS_DIR,
) -> float:
    """Compute topocentric apparent unrefracted altitude (deg) of the Sun's center via Skyfield.

    Uses a WGS84 topocentric observer at ``(latitude_deg, longitude_deg, elevation_m)``
    and calls ``altaz(temperature_C=None)`` so neither atmospheric refraction nor
    solar apparent semi-diameter is applied.
    """
    if utc_dt.tzinfo is None:
        raise ValueError("utc_dt must be a timezone-aware datetime (UTC).")
    if not (-90.0 <= latitude_deg <= 90.0):
        raise ValueError("latitude_deg must be between -90 and +90 degrees.")
    if not (-180.0 <= longitude_deg <= 180.0):
        raise ValueError("longitude_deg must be between -180 and +180 degrees.")

    utc_norm = utc_dt.astimezone(timezone.utc)
    eph_dir = Path(ephemeris_dir).resolve()
    load = Loader(str(eph_dir))
    ts = _get_timescale(str(eph_dir))
    ephemeris = load(ephemeris_file)
    try:
        t = ts.from_datetime(utc_norm)
        observer = ephemeris["earth"] + wgs84.latlon(
            latitude_deg,
            longitude_deg,
            elevation_m=float(elevation_m),
        )
        alt, _, _ = observer.at(t).observe(ephemeris["sun"]).apparent().altaz(
            temperature_C=None
        )
        return float(alt.degrees)
    finally:
        ephemeris.close()


def calculate_lots_from_longitudes(
    asc_longitude_deg: float,
    sun_longitude_deg: float,
    moon_longitude_deg: float,
    sun_altitude_deg: float,
    *,
    altitude_tolerance_deg: float = SECT_ALTITUDE_TOLERANCE_DEG,
    observer_model: str = "synthetic",
    elevation_m: float = 0.0,
    ephemeris_file: str | None = None,
    uncertainty_check: SectUncertaintyCheck | None = None,
) -> HellenisticLotsResult:
    """Compute Lots of Fortune and Spirit from tropical ASC/Sun/Moon longitudes and Sun altitude."""
    asc_norm, asc_sign_idx, _, _, _ = longitude_to_sign_info(asc_longitude_deg)
    sun_norm = normalize_longitude_deg(sun_longitude_deg)
    moon_norm = normalize_longitude_deg(moon_longitude_deg)

    sect = classify_sect_from_altitude(
        sun_altitude_deg=sun_altitude_deg,
        altitude_tolerance_deg=altitude_tolerance_deg,
    )
    tolerance_note = (
        f"수치적 부동소수점 경계 허용값(|고도| <= {altitude_tolerance_deg:g}°)이며 "
        "출생시각 오차 범위와는 별개입니다."
    )

    if sect == "indeterminate":
        return HellenisticLotsResult(
            rule_id=RULE_ID_LOTS,
            literature_reference=LITERATURE_REF_LOTS,
            house_system=HOUSE_SYSTEM_WHOLE_SIGN,
            sect=sect,
            sun_unrefracted_altitude_deg=float(sun_altitude_deg),
            altitude_tolerance_deg=float(altitude_tolerance_deg),
            altitude_tolerance_note=tolerance_note,
            observer_model=observer_model,
            elevation_m=float(elevation_m),
            refraction_applied=False,
            solar_center_used=True,
            formula_used=None,
            fortune=None,
            spirit=None,
            indeterminate_reason=(
                f"태양 중심 무굴절 고도({sun_altitude_deg:.10f}°)가 주야 경계 수치 허용값"
                f"(|고도| <= {altitude_tolerance_deg:g}°) 이내여서 주야 섹트를 확정할 수 없어 "
                "포르투나와 스피릿을 null로 유지했습니다."
            ),
            uncertainty_check=uncertainty_check,
            ephemeris_file=ephemeris_file,
        )

    if sect == "day":
        fortune_lon = normalize_longitude_deg(asc_norm + moon_norm - sun_norm)
        spirit_lon = normalize_longitude_deg(asc_norm + sun_norm - moon_norm)
        formula_used = "day: fortune=(ASC+Moon-Sun)%360, spirit=(ASC+Sun-Moon)%360"
    else:
        fortune_lon = normalize_longitude_deg(asc_norm + sun_norm - moon_norm)
        spirit_lon = normalize_longitude_deg(asc_norm + moon_norm - sun_norm)
        formula_used = "night: fortune=(ASC+Sun-Moon)%360, spirit=(ASC+Moon-Sun)%360"

    return HellenisticLotsResult(
        rule_id=RULE_ID_LOTS,
        literature_reference=LITERATURE_REF_LOTS,
        house_system=HOUSE_SYSTEM_WHOLE_SIGN,
        sect=sect,
        sun_unrefracted_altitude_deg=float(sun_altitude_deg),
        altitude_tolerance_deg=float(altitude_tolerance_deg),
        altitude_tolerance_note=tolerance_note,
        observer_model=observer_model,
        elevation_m=float(elevation_m),
        refraction_applied=False,
        solar_center_used=True,
        formula_used=formula_used,
        fortune=_make_whole_sign_point("fortune", fortune_lon, asc_sign_idx),
        spirit=_make_whole_sign_point("spirit", spirit_lon, asc_sign_idx),
        indeterminate_reason=None,
        uncertainty_check=uncertainty_check,
        ephemeris_file=ephemeris_file,
    )


def calculate_hellenistic_lots(
    natal_chart: NatalChartResult,
    *,
    elevation_m: float = 0.0,
    altitude_tolerance_deg: float = SECT_ALTITUDE_TOLERANCE_DEG,
    time_uncertainty_minutes: float | None = None,
) -> HellenisticLotsResult:
    """Compute day/night sect and Lots of Fortune & Spirit for an existing NatalChartResult.

    Reuses the natal chart's tropical longitudes for ASC, Sun, and Moon, and
    evaluates the Sun center's unrefracted topocentric altitude using Skyfield
    and the same ephemeris file.
    """
    eph_dir = natal_chart.ephemeris_path.parent
    eph_file = natal_chart.ephemeris_path.name

    sun_alt = calculate_sun_unrefracted_altitude(
        utc_dt=natal_chart.utc_datetime,
        latitude_deg=natal_chart.latitude_deg,
        longitude_deg=natal_chart.longitude_deg,
        elevation_m=elevation_m,
        ephemeris_file=eph_file,
        ephemeris_dir=eph_dir,
    )

    uncertainty_check: SectUncertaintyCheck | None = None
    if time_uncertainty_minutes is not None:
        if time_uncertainty_minutes <= 0.0:
            raise ValueError("time_uncertainty_minutes must be positive when provided.")
        delta = timedelta(minutes=float(time_uncertainty_minutes))
        alt_minus = calculate_sun_unrefracted_altitude(
            utc_dt=natal_chart.utc_datetime - delta,
            latitude_deg=natal_chart.latitude_deg,
            longitude_deg=natal_chart.longitude_deg,
            elevation_m=elevation_m,
            ephemeris_file=eph_file,
            ephemeris_dir=eph_dir,
        )
        alt_plus = calculate_sun_unrefracted_altitude(
            utc_dt=natal_chart.utc_datetime + delta,
            latitude_deg=natal_chart.latitude_deg,
            longitude_deg=natal_chart.longitude_deg,
            elevation_m=elevation_m,
            ephemeris_file=eph_file,
            ephemeris_dir=eph_dir,
        )
        sect_minus = classify_sect_from_altitude(alt_minus, altitude_tolerance_deg)
        sect_plus = classify_sect_from_altitude(alt_plus, altitude_tolerance_deg)
        low_alt = min(alt_minus, sun_alt, alt_plus)
        high_alt = max(alt_minus, sun_alt, alt_plus)
        crosses = (
            sect_minus != sect_plus
            or sect_minus == "indeterminate"
            or sect_plus == "indeterminate"
            or (low_alt <= altitude_tolerance_deg and high_alt >= -altitude_tolerance_deg)
        )
        uncertainty_check = SectUncertaintyCheck(
            uncertainty_minutes=float(time_uncertainty_minutes),
            altitude_at_minus_deg=alt_minus,
            altitude_at_plus_deg=alt_plus,
            sect_at_minus=sect_minus,
            sect_at_plus=sect_plus,
            crosses_day_night_boundary=crosses,
        )

    return calculate_lots_from_longitudes(
        asc_longitude_deg=natal_chart.asc_longitude_deg,
        sun_longitude_deg=natal_chart.planet("sun").longitude_deg,
        moon_longitude_deg=natal_chart.planet("moon").longitude_deg,
        sun_altitude_deg=sun_alt,
        altitude_tolerance_deg=altitude_tolerance_deg,
        observer_model="topocentric_wgs84",
        elevation_m=elevation_m,
        ephemeris_file=eph_file,
        uncertainty_check=uncertainty_check,
    )


def _profection_birthday_for_year(birth_date: date, year: int) -> date:
    """Return the profection anniversary date in ``year`` under the project leap-day rule.

    For Feb 29 births: uses Feb 28 in non-leap years and returns to Feb 29 in leap years.
    """
    if birth_date.month == 2 and birth_date.day == 29 and not calendar.isleap(year):
        return date(year, 2, 28)
    return date(year, birth_date.month, birth_date.day)


def _resolve_query_for_profection(
    birth_local_dt: datetime,
    birth_tz: ZoneInfo,
    query_date_or_dt: date | datetime | str,
    query_tz_name: str | None = None,
) -> tuple[date, datetime | None]:
    """Resolve query date/datetime into birthplace local calendar date and optional UTC instant.

    - If a datetime (with time-of-day) is provided, rejects instants strictly earlier
      than ``birth_local_dt`` and converts to ``birth_tz`` to read the local calendar date.
    - If a calendar date (without time-of-day) is provided, treats it as a date in
      ``birth_tz`` and rejects dates earlier than ``birth_local_dt.date()``.
    """
    birth_utc = birth_local_dt.astimezone(timezone.utc)
    birth_local_date = birth_local_dt.astimezone(birth_tz).date()

    if isinstance(query_date_or_dt, datetime):
        if query_date_or_dt.tzinfo is None:
            q_tz = ZoneInfo(query_tz_name) if query_tz_name else birth_tz
            q_aware = query_date_or_dt.replace(tzinfo=q_tz)
        else:
            q_aware = query_date_or_dt
        q_utc = q_aware.astimezone(timezone.utc)
        if q_utc < birth_utc:
            raise ValueError(
                f"조회 시각({q_aware.isoformat()})이 출생 순간({birth_local_dt.isoformat()})보다 앞설 수 없습니다."
            )
        return q_utc.astimezone(birth_tz).date(), q_utc

    if isinstance(query_date_or_dt, date):
        if query_date_or_dt < birth_local_date:
            raise ValueError(
                f"조회 날짜({query_date_or_dt.isoformat()})가 출생일({birth_local_date.isoformat()})보다 앞설 수 없습니다."
            )
        return query_date_or_dt, None

    if isinstance(query_date_or_dt, str):
        raw = query_date_or_dt.strip()
        if not raw:
            raise ValueError("조회 날짜 또는 시각이 비어 있습니다.")
        # Date-only string YYYY-MM-DD
        if len(raw) == 10 and raw[4] == "-" and raw[7] == "-":
            parsed_d = date.fromisoformat(raw)
            if parsed_d < birth_local_date:
                raise ValueError(
                    f"조회 날짜({parsed_d.isoformat()})가 출생일({birth_local_date.isoformat()})보다 앞설 수 없습니다."
                )
            return parsed_d, None
        # Datetime string (ISO-8601, optionally ending in 'Z')
        parsed_dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return _resolve_query_for_profection(
            birth_local_dt=birth_local_dt,
            birth_tz=birth_tz,
            query_date_or_dt=parsed_dt,
            query_tz_name=query_tz_name,
        )

    raise TypeError(f"Unsupported query_date_or_dt type: {type(query_date_or_dt)!r}")


@dataclass(frozen=True)
class AnnualProfectionResult:
    """ASC-based Annual Profection result under Brennan's scheme and project date boundaries."""

    rule_id: str
    literature_reference: str
    alternative_literature_note: str
    house_system: str
    rulership_system: str
    boundary_rule: str
    project_boundary_decisions: tuple[str, ...]
    birth_tz_name: str
    birth_local_date: date
    query_local_date: date
    query_utc_datetime: datetime | None
    completed_age: int
    active_house: int
    active_sign_index: int
    active_sign: str
    active_sign_ko: str
    lord_of_year_name: str
    lord_of_year: WholeSignPointPlacement | None
    period_start_date: date
    period_end_date: date
    period_start_inclusive: bool
    period_end_inclusive: bool

    @property
    def period_notation(self) -> str:
        left = "[" if self.period_start_inclusive else "("
        right = "]" if self.period_end_inclusive else ")"
        return f"{left}{self.period_start_date.isoformat()}, {self.period_end_date.isoformat()}{right}"

    def to_dict(self) -> dict[str, object]:
        return {
            "rule_id": self.rule_id,
            "literature_reference": self.literature_reference,
            "alternative_literature_note": self.alternative_literature_note,
            "house_system": self.house_system,
            "rulership_system": self.rulership_system,
            "boundary_rule": self.boundary_rule,
            "project_boundary_decisions": list(self.project_boundary_decisions),
            "applied_timezone": self.birth_tz_name,
            "birth_local_date": self.birth_local_date.isoformat(),
            "query_local_date": self.query_local_date.isoformat(),
            "query_utc_datetime": (
                self.query_utc_datetime.isoformat()
                if self.query_utc_datetime is not None
                else None
            ),
            "completed_age": self.completed_age,
            "active_house": self.active_house,
            "active_sign_index": self.active_sign_index,
            "active_sign": self.active_sign,
            "active_sign_ko": self.active_sign_ko,
            "lord_of_year_name": self.lord_of_year_name,
            "lord_of_year": (
                self.lord_of_year.to_dict() if self.lord_of_year is not None else None
            ),
            "period": {
                "start_date": self.period_start_date.isoformat(),
                "end_date": self.period_end_date.isoformat(),
                "start_inclusive": self.period_start_inclusive,
                "end_inclusive": self.period_end_inclusive,
                "notation": self.period_notation,
            },
        }


def calculate_annual_profection_from_asc(
    birth_local_dt: datetime,
    birth_tz_name: str,
    asc_longitude_deg: float,
    query_date_or_dt: date | datetime | str,
    *,
    planet_longitudes: Mapping[str, float] | None = None,
    query_tz_name: str | None = None,
) -> AnnualProfectionResult:
    """Calculate ASC-based Annual Profection from birth datetime, ASC longitude, and query date/datetime."""
    try:
        birth_tz = ZoneInfo(birth_tz_name)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"알 수 없는 출생지 시간대입니다: {birth_tz_name!r}") from exc

    if birth_local_dt.tzinfo is None:
        birth_aware = birth_local_dt.replace(tzinfo=birth_tz)
    else:
        birth_aware = birth_local_dt.astimezone(birth_tz)

    query_local_date, query_utc = _resolve_query_for_profection(
        birth_local_dt=birth_aware,
        birth_tz=birth_tz,
        query_date_or_dt=query_date_or_dt,
        query_tz_name=query_tz_name,
    )

    birth_local_date = birth_aware.date()
    anniversary_this_year = _profection_birthday_for_year(birth_local_date, query_local_date.year)
    if query_local_date >= anniversary_this_year:
        completed_age = query_local_date.year - birth_local_date.year
    else:
        completed_age = query_local_date.year - birth_local_date.year - 1

    period_start = _profection_birthday_for_year(
        birth_local_date, birth_local_date.year + completed_age
    )
    period_end = _profection_birthday_for_year(
        birth_local_date, birth_local_date.year + completed_age + 1
    )

    _, asc_sign_idx, _, _, _ = longitude_to_sign_info(asc_longitude_deg)
    active_house = (completed_age % 12) + 1
    active_sign_idx = (asc_sign_idx + completed_age) % 12
    active_sign_en, active_sign_ko = ZODIAC_SIGNS[active_sign_idx]
    lord_name = TRADITIONAL_SIGN_RULERS[active_sign_en]

    lord_placement: WholeSignPointPlacement | None = None
    if planet_longitudes is not None:
        lowered = {k.strip().lower(): v for k, v in planet_longitudes.items()}
        if lord_name in lowered:
            lord_placement = _make_whole_sign_point(lord_name, lowered[lord_name], asc_sign_idx)

    return AnnualProfectionResult(
        rule_id=RULE_ID_PROFECTION,
        literature_reference=LITERATURE_REF_PROFECTION,
        alternative_literature_note=LITERATURE_NOTE_LILLY_SOLAR_RETURN,
        house_system=HOUSE_SYSTEM_WHOLE_SIGN,
        rulership_system=RULERSHIP_SYSTEM_TRADITIONAL,
        boundary_rule=PROFECTION_BOUNDARY_RULE,
        project_boundary_decisions=PROFECTION_PROJECT_DECISIONS,
        birth_tz_name=birth_tz_name,
        birth_local_date=birth_local_date,
        query_local_date=query_local_date,
        query_utc_datetime=query_utc,
        completed_age=completed_age,
        active_house=active_house,
        active_sign_index=active_sign_idx,
        active_sign=active_sign_en,
        active_sign_ko=active_sign_ko,
        lord_of_year_name=lord_name,
        lord_of_year=lord_placement,
        period_start_date=period_start,
        period_end_date=period_end,
        period_start_inclusive=True,
        period_end_inclusive=False,
    )


def calculate_annual_profection(
    natal_chart: NatalChartResult,
    birth_tz_name: str,
    query_date_or_dt: date | datetime | str,
    *,
    query_tz_name: str | None = None,
) -> AnnualProfectionResult:
    """Calculate ASC-based Annual Profection for an existing NatalChartResult."""
    return calculate_annual_profection_from_asc(
        birth_local_dt=natal_chart.local_datetime,
        birth_tz_name=birth_tz_name,
        asc_longitude_deg=natal_chart.asc_longitude_deg,
        query_date_or_dt=query_date_or_dt,
        planet_longitudes={p.name: p.longitude_deg for p in natal_chart.planets},
        query_tz_name=query_tz_name,
    )


@dataclass(frozen=True)
class TraditionalReportResult:
    """Combined C3 traditional report (Whole Sign 2/10/11 + Fortune/Spirit + Annual Profection)."""

    birth_tz_name: str
    natal_chart: NatalChartResult
    whole_sign: WholeSignCareerIncomeEvidence
    lots: HellenisticLotsResult
    annual_profection: AnnualProfectionResult | None

    def to_dict(self) -> dict[str, object]:
        return {
            "mode": "traditional_experimental_c3",
            "birth_info": {
                "local_datetime": self.natal_chart.local_datetime.isoformat(),
                "utc_datetime": self.natal_chart.utc_datetime.isoformat(),
                "latitude_deg": self.natal_chart.latitude_deg,
                "longitude_deg": self.natal_chart.longitude_deg,
                "birth_timezone": self.birth_tz_name,
                "ephemeris_file": self.natal_chart.ephemeris_path.name,
            },
            "whole_sign_career_income": self.whole_sign.to_dict(),
            "hellenistic_lots": self.lots.to_dict(),
            "annual_profection": (
                self.annual_profection.to_dict()
                if self.annual_profection is not None
                else None
            ),
        }


def generate_traditional_report(
    birth_datetime_str: str | None,
    latitude_deg: float,
    longitude_deg: float,
    birth_tz_name: str,
    *,
    query_date_or_dt: date | datetime | str | None = None,
    query_tz_name: str | None = None,
    elevation_m: float = 0.0,
    altitude_tolerance_deg: float = SECT_ALTITUDE_TOLERANCE_DEG,
    time_uncertainty_minutes: float | None = None,
    fold: int | None = None,
    ephemeris_file: str = NATAL_CHART_EPHEMERIS_FILE,
    ephemeris_dir: Path | str = DEFAULT_EPHEMERIS_DIR,
) -> TraditionalReportResult:
    """Generate the C3 traditional astrology report without modifying Placidus baseline outputs.

    Reuses ``parse_birth_datetime_strict()`` and ``calculate_natal_chart()`` from
    ``ecliptic_calculator.py`` so missing birth times and ambiguous DST inputs
    follow the same strict confirmation workflow.
    """
    birth_local_dt = parse_birth_datetime_strict(
        birth_datetime_str=birth_datetime_str,
        birth_tz_name=birth_tz_name,
        fold=fold,
    )
    natal_chart = calculate_natal_chart(
        local_dt=birth_local_dt,
        latitude_deg=latitude_deg,
        longitude_deg=longitude_deg,
        tz_name=birth_tz_name,
        ephemeris_file=ephemeris_file,
        ephemeris_dir=ephemeris_dir,
    )
    whole_sign = extract_whole_sign_career_income_evidence(natal_chart)
    lots = calculate_hellenistic_lots(
        natal_chart=natal_chart,
        elevation_m=elevation_m,
        altitude_tolerance_deg=altitude_tolerance_deg,
        time_uncertainty_minutes=time_uncertainty_minutes,
    )
    profection = (
        calculate_annual_profection(
            natal_chart=natal_chart,
            birth_tz_name=birth_tz_name,
            query_date_or_dt=query_date_or_dt,
            query_tz_name=query_tz_name,
        )
        if query_date_or_dt is not None
        else None
    )
    return TraditionalReportResult(
        birth_tz_name=birth_tz_name,
        natal_chart=natal_chart,
        whole_sign=whole_sign,
        lots=lots,
        annual_profection=profection,
    )
