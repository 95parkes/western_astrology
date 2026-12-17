"""Geocentric apparent ecliptic longitudes, ASC/MC, Placidus houses, natal chart, and True Solar Arc."""

from __future__ import annotations

from collections.abc import Sequence
from functools import lru_cache
import math
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from skyfield.api import Loader
from skyfield.framelib import ecliptic_frame, true_equator_and_equinox_of_date

DEFAULT_EPHEMERIS_DIR = Path(__file__).resolve().parent / "ephemeris"
DEFAULT_EPHEMERIS_FILE = "de421.bsp"
NATAL_CHART_EPHEMERIS_FILE = "de440s.bsp"
TROPICAL_YEAR_DAYS = 365.2422
NAIBOD_ARC_PER_YEAR_DEG = 0.98564733
SOLAR_ARC_METHODS = ("true", "naibod")
TIMELINE_TECHNIQUES = (
    "true_solar_arc",
    "naibod_solar_arc",
    "secondary_progressed_moon",
)

# Ptolemaic major aspects: (aspect_name, aspect_angle_deg, directed_angles_deg)
# Sextile (60/300), Square (90/270), and Trine (120/240) include both directions.
MAJOR_ASPECTS: tuple[tuple[str, float, tuple[float, ...]], ...] = (
    ("conjunction", 0.0, (0.0,)),
    ("sextile", 60.0, (60.0, 300.0)),
    ("square", 90.0, (90.0, 270.0)),
    ("trine", 120.0, (120.0, 240.0)),
    ("opposition", 180.0, (180.0,)),
)

ZODIAC_SIGNS: tuple[tuple[str, str], ...] = (
    ("Aries", "양자리"),
    ("Taurus", "황소자리"),
    ("Gemini", "쌍둥이자리"),
    ("Cancer", "게자리"),
    ("Leo", "사자자리"),
    ("Virgo", "처녀자리"),
    ("Libra", "천칭자리"),
    ("Scorpio", "전갈자리"),
    ("Sagittarius", "사수자리"),
    ("Capricorn", "염소자리"),
    ("Aquarius", "물병자리"),
    ("Pisces", "물고기자리"),
)

TRADITIONAL_SIGN_RULERS: dict[str, str] = {
    "Aries": "mars",
    "Taurus": "venus",
    "Gemini": "mercury",
    "Cancer": "moon",
    "Leo": "sun",
    "Virgo": "mercury",
    "Libra": "venus",
    "Scorpio": "mars",
    "Sagittarius": "jupiter",
    "Capricorn": "saturn",
    "Aquarius": "saturn",
    "Pisces": "jupiter",
}


@lru_cache(maxsize=8)
def _get_timescale(ephemeris_dir_str: str):
    """Return cached built-in Skyfield Timescale for the given directory."""
    return Loader(ephemeris_dir_str).timescale()

# (canonical_name, de440s_skyfield_target_name, naif_id)
NATAL_PLANET_TARGETS: tuple[tuple[str, str, int], ...] = (
    ("sun", "sun", 10),
    ("moon", "moon", 301),
    ("mercury", "mercury", 199),
    ("venus", "venus", 299),
    ("mars", "mars barycenter", 4),
    ("jupiter", "jupiter barycenter", 5),
    ("saturn", "saturn barycenter", 6),
    ("uranus", "uranus barycenter", 7),
    ("neptune", "neptune barycenter", 8),
    ("pluto", "pluto barycenter", 9),
)


class PlacidusCalculationError(ValueError):
    """Raised when Placidus house cusps are undefined or fail to converge."""


class MissingBirthTimeError(ValueError):
    """Raised when birth datetime or its time-of-day component (HH:MM) is missing."""


class AmbiguousLocalTimeError(ValueError):
    """Raised when a local birth datetime maps to two distinct instants (DST fall-back) or none."""


def _normalize_degrees(degrees: float) -> float:
    """Normalize an angle in degrees strictly into the half-open range [0, 360)."""
    normalized = degrees % 360.0
    return 0.0 if normalized >= 360.0 else normalized


@dataclass(frozen=True)
class SunMoonEclipticResult:
    """Result of geocentric apparent ecliptic longitude (of date) calculation."""

    local_datetime: datetime
    utc_datetime: datetime
    sun_longitude_deg: float
    moon_longitude_deg: float
    ephemeris_path: Path


@dataclass(frozen=True)
class AscMcResult:
    """Result of tropical ASC and MC calculation (true ecliptic and equinox of date)."""

    utc_datetime: datetime
    latitude_deg: float
    longitude_deg: float
    local_apparent_sidereal_time_hours: float
    armc_deg: float
    true_obliquity_deg: float
    asc_longitude_deg: float
    mc_longitude_deg: float


@dataclass(frozen=True)
class PlacidusHousesResult:
    """Result of tropical Placidus house cusp calculation (true ecliptic of date)."""

    utc_datetime: datetime
    latitude_deg: float
    longitude_deg: float
    local_apparent_sidereal_time_hours: float
    armc_deg: float
    true_obliquity_deg: float
    asc_longitude_deg: float
    mc_longitude_deg: float
    cusps: tuple[float, ...]

    def cusp(self, house_number: int) -> float:
        """Return the ecliptic longitude in degrees [0, 360) for house 1..12."""
        if not (1 <= house_number <= 12):
            raise ValueError("house_number must be between 1 and 12.")
        return self.cusps[house_number - 1]


@dataclass(frozen=True)
class PlanetEclipticPosition:
    """Geocentric apparent tropical ecliptic longitude of a celestial body."""

    name: str
    ephemeris_target: str
    naif_id: int
    longitude_deg: float


@dataclass(frozen=True)
class NatalChartResult:
    """Tropical natal chart containing 10 planets, ASC/MC, and 12 Placidus cusps."""

    local_datetime: datetime
    utc_datetime: datetime
    latitude_deg: float
    longitude_deg: float
    local_apparent_sidereal_time_hours: float
    armc_deg: float
    true_obliquity_deg: float
    asc_longitude_deg: float
    mc_longitude_deg: float
    cusps: tuple[float, ...]
    planets: tuple[PlanetEclipticPosition, ...]
    ephemeris_path: Path

    def planet(self, name: str) -> PlanetEclipticPosition:
        """Look up a celestial body result by lowercase canonical name."""
        key = name.strip().lower()
        for item in self.planets:
            if item.name == key:
                return item
        raise KeyError(f"Unknown planet name: {name!r}")

    def cusp(self, house_number: int) -> float:
        """Return the ecliptic longitude in degrees [0, 360) for house 1..12."""
        if not (1 <= house_number <= 12):
            raise ValueError("house_number must be between 1 and 12.")
        return self.cusps[house_number - 1]


@dataclass(frozen=True)
class SecondaryProgressionResult:
    """Result of Secondary Progression (10 planetary tropical longitudes, DE440s).

    Progressed ASC/MC and houses are intentionally omitted in this stage.
    """

    natal_utc_datetime: datetime
    target_local_datetime: datetime
    target_utc_datetime: datetime
    elapsed_days: float
    days_per_progressed_day: float
    progressed_days: float
    progressed_utc_datetime: datetime
    planets: tuple[PlanetEclipticPosition, ...]
    ephemeris_path: Path

    def planet(self, name: str) -> PlanetEclipticPosition:
        """Look up a secondary-progressed planet by lowercase canonical name."""
        key = name.strip().lower()
        for item in self.planets:
            if item.name == key:
                return item
        raise KeyError(f"Unknown planet name: {name!r}")


@dataclass(frozen=True)
class SolarArcBodyPosition:
    """Natal and True Solar Arc progressed tropical longitude of a body or angle."""

    name: str
    natal_longitude_deg: float
    progressed_longitude_deg: float


@dataclass(frozen=True)
class TrueSolarArcResult:
    """Result of Solar Arc direction calculation (True or Naibod)."""

    natal_utc_datetime: datetime
    target_local_datetime: datetime
    target_utc_datetime: datetime
    elapsed_days: float
    days_per_progressed_day: float
    progressed_days: float
    progressed_utc_datetime: datetime
    natal_sun_longitude_deg: float
    progressed_sun_longitude_deg: float
    solar_arc_deg: float
    planets: tuple[SolarArcBodyPosition, ...]
    asc: SolarArcBodyPosition
    mc: SolarArcBodyPosition
    ephemeris_path: Path
    method: str = "true"

    def planet(self, name: str) -> SolarArcBodyPosition:
        """Look up a Solar Arc progressed planet by lowercase canonical name."""
        key = name.strip().lower()
        for item in self.planets:
            if item.name == key:
                return item
        raise KeyError(f"Unknown planet name: {name!r}")


SolarArcResult = TrueSolarArcResult


@dataclass(frozen=True)
class SolarArcAspectEvent:
    """A Solar Arc-to-natal aspect overlapping the queried time window.

    Boundary timestamps outside ``[query_start, query_end]`` are ``None``
    (unconfirmed / out of range).
    """

    progressed_body: str
    natal_body: str
    aspect_name: str
    aspect_angle_deg: float
    directed_angle_deg: float
    orb_deg: float
    target_solar_arc_deg: float
    orb_entry_utc: datetime | None
    exact_utc: datetime | None
    orb_exit_utc: datetime | None
    exact_residual_deg: float | None
    method: str = "true"


@dataclass(frozen=True)
class ProgressedMoonAspectEvent:
    """A Secondary Progressed Moon-to-natal aspect overlapping the queried window.

    Boundary timestamps outside ``[query_start, query_end]`` are ``None``.
    """

    natal_body: str
    aspect_name: str
    aspect_angle_deg: float
    directed_angle_deg: float
    orb_deg: float
    target_moon_longitude_deg: float
    orb_entry_utc: datetime | None
    exact_utc: datetime | None
    orb_exit_utc: datetime | None
    exact_residual_deg: float | None
    orb_entry_residual_deg: float | None = None
    orb_exit_residual_deg: float | None = None


@dataclass(frozen=True)
class TimelineAspectEvent:
    """Unified aspect event combining True Solar Arc, Naibod Solar Arc, and SP Moon.

    All timestamps are stored in UTC. Actual boundaries (``orb_entry_utc``,
    ``exact_utc``, ``orb_exit_utc``) remain ``None`` when they fall outside the
    queried range, while ``observed_start_utc`` and ``observed_end_utc`` are
    clamped to ``[query_start_utc, query_end_utc]``.
    """

    technique: str
    progressed_body: str
    natal_body: str
    aspect_name: str
    aspect_angle_deg: float
    directed_angle_deg: float
    orb_deg: float
    orb_entry_utc: datetime | None
    exact_utc: datetime | None
    orb_exit_utc: datetime | None
    observed_start_utc: datetime
    observed_end_utc: datetime
    exact_residual_deg: float | None = None


@dataclass(frozen=True)
class SajuAstrologyOverlap:
    """An astrology timeline event overlapping a Saju period (internal times in UTC)."""

    topic: str
    rationale: str
    technique: str
    progressed_body: str
    natal_body: str
    aspect_name: str
    aspect_angle_deg: float
    directed_angle_deg: float
    orb_deg: float
    overlap_start_utc: datetime
    overlap_end_utc: datetime
    exact_in_overlap: bool
    exact_utc: datetime | None
    orb_entry_utc: datetime | None
    orb_exit_utc: datetime | None


@dataclass(frozen=True)
class SajuOverlapResult:
    """Matched astrology timeline overlaps for a Saju period (inclusive KST end_date)."""

    topic: str
    start_date: date
    end_date: date
    rationale: str
    window_start_utc: datetime
    window_end_utc: datetime
    overlaps: tuple[SajuAstrologyOverlap, ...]


@dataclass(frozen=True)
class NatalBodyPlacement:
    """Tropical zodiac sign and Placidus house placement of a natal planet."""

    name: str
    longitude_deg: float
    sign: str
    sign_ko: str
    degree_in_sign: float
    house: int


@dataclass(frozen=True)
class NatalAnglePlacement:
    """Tropical zodiac sign placement of a natal chart angle (ASC or MC)."""

    name: str
    longitude_deg: float
    sign: str
    sign_ko: str
    degree_in_sign: float


@dataclass(frozen=True)
class NatalAspect:
    """A major natal aspect between two distinct chart points (planets or ASC/MC)."""

    body_a: str
    body_b: str
    aspect_name: str
    aspect_angle_deg: float
    angular_distance_deg: float
    orb_deg: float


@dataclass(frozen=True)
class NatalReadingTable:
    """Structured natal chart reading table containing calculated placements and aspects only."""

    local_datetime: datetime
    utc_datetime: datetime
    latitude_deg: float
    longitude_deg: float
    max_orb_deg: float
    ephemeris_file: str
    placements: tuple[NatalBodyPlacement, ...]
    angles: tuple[NatalAnglePlacement, ...]
    cusps: tuple[float, ...]
    aspects: tuple[NatalAspect, ...]

    def placement(self, name: str) -> NatalBodyPlacement:
        """Look up a natal planet placement by lowercase canonical name."""
        key = name.strip().lower()
        for item in self.placements:
            if item.name == key:
                return item
        raise KeyError(f"Unknown planet name: {name!r}")

    def to_dict(self) -> dict[str, object]:
        """Serialize the reading table into a JSON-compatible dictionary."""
        return {
            "local_datetime": self.local_datetime.isoformat(),
            "utc_datetime": self.utc_datetime.isoformat(),
            "latitude_deg": self.latitude_deg,
            "longitude_deg": self.longitude_deg,
            "max_orb_deg": self.max_orb_deg,
            "ephemeris_file": self.ephemeris_file,
            "placements": [
                {
                    "name": p.name,
                    "longitude_deg": p.longitude_deg,
                    "sign": p.sign,
                    "sign_ko": p.sign_ko,
                    "degree_in_sign": p.degree_in_sign,
                    "house": p.house,
                }
                for p in self.placements
            ],
            "angles": [
                {
                    "name": a.name,
                    "longitude_deg": a.longitude_deg,
                    "sign": a.sign,
                    "sign_ko": a.sign_ko,
                    "degree_in_sign": a.degree_in_sign,
                }
                for a in self.angles
            ],
            "cusps": [
                {"house": idx, "longitude_deg": cusp_deg}
                for idx, cusp_deg in enumerate(self.cusps, start=1)
            ],
            "aspects": [
                {
                    "body_a": asp.body_a,
                    "body_b": asp.body_b,
                    "aspect_name": asp.aspect_name,
                    "aspect_angle_deg": asp.aspect_angle_deg,
                    "angular_distance_deg": asp.angular_distance_deg,
                    "orb_deg": asp.orb_deg,
                }
                for asp in self.aspects
            ],
        }


@dataclass(frozen=True)
class CareerAspectEvidence:
    """An aspect involving MC or the 10th-house ruler, including partner house placement."""

    target_point: str
    other_body: str
    other_body_sign: str
    other_body_sign_ko: str
    other_body_longitude_deg: float
    other_body_house: int | None
    aspect_name: str
    aspect_angle_deg: float
    angular_distance_deg: float
    orb_deg: float


@dataclass(frozen=True)
class CareerNatalEvidence:
    """Calculated natal chart evidence for career/vocation (MC & 10th house)."""

    local_datetime: datetime
    utc_datetime: datetime
    latitude_deg: float
    longitude_deg: float
    ephemeris_file: str
    max_orb_deg: float
    rulership_system: str
    mc: NatalAnglePlacement
    tenth_house_cusp_longitude_deg: float
    tenth_house_cusp_sign: str
    tenth_house_cusp_sign_ko: str
    tenth_house_planets: tuple[NatalBodyPlacement, ...]
    tenth_house_ruler: NatalBodyPlacement
    mc_aspects: tuple[CareerAspectEvidence, ...]
    tenth_house_ruler_aspects: tuple[CareerAspectEvidence, ...]

    def to_dict(self) -> dict[str, object]:
        """Serialize career natal evidence into a JSON-compatible dictionary."""
        def _placement_dict(p: NatalBodyPlacement) -> dict[str, object]:
            return {
                "name": p.name,
                "longitude_deg": p.longitude_deg,
                "sign": p.sign,
                "sign_ko": p.sign_ko,
                "degree_in_sign": p.degree_in_sign,
                "house": p.house,
            }

        def _aspect_dict(a: CareerAspectEvidence) -> dict[str, object]:
            return {
                "target_point": a.target_point,
                "other_body": a.other_body,
                "other_body_sign": a.other_body_sign,
                "other_body_sign_ko": a.other_body_sign_ko,
                "other_body_longitude_deg": a.other_body_longitude_deg,
                "other_body_house": a.other_body_house,
                "aspect_name": a.aspect_name,
                "aspect_angle_deg": a.aspect_angle_deg,
                "angular_distance_deg": a.angular_distance_deg,
                "orb_deg": a.orb_deg,
            }

        return {
            "local_datetime": self.local_datetime.isoformat(),
            "utc_datetime": self.utc_datetime.isoformat(),
            "latitude_deg": self.latitude_deg,
            "longitude_deg": self.longitude_deg,
            "ephemeris_file": self.ephemeris_file,
            "max_orb_deg": self.max_orb_deg,
            "rulership_system": self.rulership_system,
            "mc": {
                "longitude_deg": self.mc.longitude_deg,
                "sign": self.mc.sign,
                "sign_ko": self.mc.sign_ko,
                "degree_in_sign": self.mc.degree_in_sign,
            },
            "tenth_house_cusp": {
                "longitude_deg": self.tenth_house_cusp_longitude_deg,
                "sign": self.tenth_house_cusp_sign,
                "sign_ko": self.tenth_house_cusp_sign_ko,
            },
            "tenth_house_planets": [_placement_dict(p) for p in self.tenth_house_planets],
            "tenth_house_ruler": _placement_dict(self.tenth_house_ruler),
            "mc_aspects": [_aspect_dict(a) for a in self.mc_aspects],
            "tenth_house_ruler_aspects": [
                _aspect_dict(a) for a in self.tenth_house_ruler_aspects
            ],
        }


@dataclass(frozen=True)
class CareerTimingEvent:
    """A timeline aspect targeting a career-relevant natal point (MC, 10H planet, or 10H ruler)."""

    technique: str
    progressed_body: str
    natal_body: str
    aspect_name: str
    aspect_angle_deg: float
    directed_angle_deg: float
    orb_deg: float
    selection_reasons: tuple[str, ...]
    orb_entry_utc: datetime | None
    exact_utc: datetime | None
    orb_exit_utc: datetime | None
    observed_start_utc: datetime
    observed_end_utc: datetime
    exact_residual_deg: float | None = None


@dataclass(frozen=True)
class CareerSolarArcComparison:
    """Side-by-side comparison of True vs Naibod Solar Arc for the same career contact."""

    progressed_body: str
    natal_body: str
    aspect_name: str
    aspect_angle_deg: float
    directed_angle_deg: float
    selection_reasons: tuple[str, ...]
    true_event: CareerTimingEvent | None
    naibod_event: CareerTimingEvent | None
    exact_diff_days: float | None


@dataclass(frozen=True)
class CareerTimingTable:
    """Career-filtered predictive timing table combining natal career evidence and aspect timeline."""

    career_evidence: CareerNatalEvidence
    target_bodies: tuple[tuple[str, tuple[str, ...]], ...]
    events: tuple[CareerTimingEvent, ...]
    solar_arc_comparisons: tuple[CareerSolarArcComparison, ...]

    def to_dict(self) -> dict[str, object]:
        """Serialize the career timing table into a JSON-compatible dictionary."""
        def _dt_iso(dt: datetime | None) -> str | None:
            return dt.isoformat() if dt is not None else None

        def _event_dict(ev: CareerTimingEvent) -> dict[str, object]:
            return {
                "technique": ev.technique,
                "progressed_body": ev.progressed_body,
                "natal_body": ev.natal_body,
                "aspect_name": ev.aspect_name,
                "aspect_angle_deg": ev.aspect_angle_deg,
                "directed_angle_deg": ev.directed_angle_deg,
                "orb_deg": ev.orb_deg,
                "selection_reasons": list(ev.selection_reasons),
                "orb_entry_utc": _dt_iso(ev.orb_entry_utc),
                "exact_utc": _dt_iso(ev.exact_utc),
                "orb_exit_utc": _dt_iso(ev.orb_exit_utc),
                "observed_start_utc": ev.observed_start_utc.isoformat(),
                "observed_end_utc": ev.observed_end_utc.isoformat(),
                "exact_residual_deg": ev.exact_residual_deg,
            }

        return {
            "rulership_system": self.career_evidence.rulership_system,
            "target_bodies": [
                {"natal_body": body, "selection_reasons": list(reasons)}
                for body, reasons in self.target_bodies
            ],
            "events": [_event_dict(ev) for ev in self.events],
            "solar_arc_comparisons": [
                {
                    "progressed_body": cmp.progressed_body,
                    "natal_body": cmp.natal_body,
                    "aspect_name": cmp.aspect_name,
                    "aspect_angle_deg": cmp.aspect_angle_deg,
                    "directed_angle_deg": cmp.directed_angle_deg,
                    "selection_reasons": list(cmp.selection_reasons),
                    "true_event": _event_dict(cmp.true_event) if cmp.true_event is not None else None,
                    "naibod_event": _event_dict(cmp.naibod_event) if cmp.naibod_event is not None else None,
                    "exact_diff_days": cmp.exact_diff_days,
                }
                for cmp in self.solar_arc_comparisons
            ],
        }


@dataclass(frozen=True)
class CareerReportResult:
    """Complete career report combining natal career evidence and career timing table."""

    birth_tz_name: str
    query_tz_name: str
    query_start_date: date
    query_end_date: date
    query_start_utc: datetime
    query_end_utc: datetime
    natal_orb_deg: float
    timing_orb_deg: float
    natal_chart: NatalChartResult
    career_evidence: CareerNatalEvidence
    career_timing: CareerTimingTable

    def to_dict(self) -> dict[str, object]:
        """Serialize the full career report into a JSON-compatible dictionary.

        Explicitly separates ``observed_period`` (clamped to query window) from
        ``actual_boundaries`` (out-of-range boundaries remain ``None`` / JSON ``null``).
        """
        query_tz = ZoneInfo(self.query_tz_name)

        def _iso_utc(dt: datetime | None) -> str | None:
            return dt.isoformat() if dt is not None else None

        def _iso_query_tz(dt: datetime | None) -> str | None:
            return dt.astimezone(query_tz).isoformat() if dt is not None else None

        def _report_event_dict(ev: CareerTimingEvent) -> dict[str, object]:
            return {
                "technique": ev.technique,
                "progressed_body": ev.progressed_body,
                "natal_body": ev.natal_body,
                "aspect_name": ev.aspect_name,
                "aspect_angle_deg": ev.aspect_angle_deg,
                "directed_angle_deg": ev.directed_angle_deg,
                "orb_deg": ev.orb_deg,
                "selection_reasons": list(ev.selection_reasons),
                "actual_boundaries": {
                    "orb_entry_utc": _iso_utc(ev.orb_entry_utc),
                    "exact_utc": _iso_utc(ev.exact_utc),
                    "orb_exit_utc": _iso_utc(ev.orb_exit_utc),
                    "orb_entry_query_tz": _iso_query_tz(ev.orb_entry_utc),
                    "exact_query_tz": _iso_query_tz(ev.exact_utc),
                    "orb_exit_query_tz": _iso_query_tz(ev.orb_exit_utc),
                },
                "observed_period": {
                    "start_utc": ev.observed_start_utc.isoformat(),
                    "end_utc": ev.observed_end_utc.isoformat(),
                    "start_query_tz": ev.observed_start_utc.astimezone(query_tz).isoformat(),
                    "end_query_tz": ev.observed_end_utc.astimezone(query_tz).isoformat(),
                },
                "exact_residual_deg": ev.exact_residual_deg,
            }

        counts_by_technique = {
            "true_solar_arc": sum(
                1 for ev in self.career_timing.events if ev.technique == "true_solar_arc"
            ),
            "naibod_solar_arc": sum(
                1 for ev in self.career_timing.events if ev.technique == "naibod_solar_arc"
            ),
            "secondary_progressed_moon": sum(
                1 for ev in self.career_timing.events if ev.technique == "secondary_progressed_moon"
            ),
        }

        return {
            "birth_info": {
                "local_datetime": self.natal_chart.local_datetime.isoformat(),
                "utc_datetime": self.natal_chart.utc_datetime.isoformat(),
                "latitude_deg": self.natal_chart.latitude_deg,
                "longitude_deg": self.natal_chart.longitude_deg,
                "birth_timezone": self.birth_tz_name,
            },
            "settings": {
                "birth_timezone": self.birth_tz_name,
                "query_timezone": self.query_tz_name,
                "query_start_date": self.query_start_date.isoformat(),
                "query_end_date": self.query_end_date.isoformat(),
                "query_start_utc": self.query_start_utc.isoformat(),
                "query_end_utc": self.query_end_utc.isoformat(),
                "natal_orb_deg": self.natal_orb_deg,
                "timing_orb_deg": self.timing_orb_deg,
                "rulership_system": self.career_evidence.rulership_system,
                "ephemeris_file": self.career_evidence.ephemeris_file,
            },
            "career_natal_evidence": self.career_evidence.to_dict(),
            "career_timing": {
                "target_bodies": [
                    {"natal_body": body, "selection_reasons": list(reasons)}
                    for body, reasons in self.career_timing.target_bodies
                ],
                "counts": {
                    **counts_by_technique,
                    "total": len(self.career_timing.events),
                },
                "events": [_report_event_dict(ev) for ev in self.career_timing.events],
                "solar_arc_comparisons": [
                    {
                        "progressed_body": cmp.progressed_body,
                        "natal_body": cmp.natal_body,
                        "aspect_name": cmp.aspect_name,
                        "aspect_angle_deg": cmp.aspect_angle_deg,
                        "directed_angle_deg": cmp.directed_angle_deg,
                        "selection_reasons": list(cmp.selection_reasons),
                        "true_event": (
                            _report_event_dict(cmp.true_event)
                            if cmp.true_event is not None
                            else None
                        ),
                        "naibod_event": (
                            _report_event_dict(cmp.naibod_event)
                            if cmp.naibod_event is not None
                            else None
                        ),
                        "exact_diff_days": cmp.exact_diff_days,
                    }
                    for cmp in self.career_timing.solar_arc_comparisons
                ],
            },
        }


@dataclass(frozen=True)
class TechniqueCoverageSummary:
    """Merged candidate-interval coverage statistics (time-based and local-date-based)."""

    technique: str
    window_start_utc: datetime
    window_end_utc: datetime
    window_days: float
    raw_event_count: int
    merged_interval_count: int
    covered_days: float
    coverage_percent: float
    merged_intervals_utc: tuple[tuple[datetime, datetime], ...]
    covered_local_days: int = 0
    total_local_days: int = 0
    date_coverage_percent: float = 0.0


@dataclass(frozen=True)
class EventDateTechniqueCheck:
    """Validation result of one local event date against one technique's candidate intervals."""

    technique: str
    event_date: date
    included: bool
    matching_event_count: int
    matching_events: tuple[CareerTimingEvent, ...]
    nearest_exact_utc: datetime | None
    nearest_exact_distance_days: int | None
    nearest_exact_signed_days: int | None
    nearest_exact_event: CareerTimingEvent | None
    coverage_percent: float
    covered_local_days: int = 0
    total_local_days: int = 0
    date_coverage_percent: float = 0.0


@dataclass(frozen=True)
class EventDateEvaluation:
    """Validation results for one local event date across all three techniques."""

    event_date: date
    label: str
    by_technique: tuple[EventDateTechniqueCheck, ...]


@dataclass(frozen=True)
class ControlPeriodCoverage:
    """Candidate-interval coverage for a no-event control comparison period."""

    start_date: date
    end_date: date
    label: str
    window_start_utc: datetime
    window_end_utc: datetime
    by_technique: tuple[TechniqueCoverageSummary, ...]


@dataclass(frozen=True)
class CareerEventValidationResult:
    """Comparison of external career event dates & control periods against a career report."""

    report: CareerReportResult
    query_coverage: tuple[TechniqueCoverageSummary, ...]
    event_checks: tuple[EventDateEvaluation, ...]
    control_periods: tuple[ControlPeriodCoverage, ...]

    def to_dict(self) -> dict[str, object]:
        """Serialize validation results into a JSON-compatible dictionary."""
        query_tz = ZoneInfo(self.report.query_tz_name)

        def _cov_dict(cov: TechniqueCoverageSummary) -> dict[str, object]:
            return {
                "technique": cov.technique,
                "window_start_utc": cov.window_start_utc.isoformat(),
                "window_end_utc": cov.window_end_utc.isoformat(),
                "window_days": cov.window_days,
                "raw_event_count": cov.raw_event_count,
                "merged_interval_count": cov.merged_interval_count,
                "covered_days": cov.covered_days,
                "coverage_percent": cov.coverage_percent,
                "covered_local_days": cov.covered_local_days,
                "total_local_days": cov.total_local_days,
                "date_coverage_percent": cov.date_coverage_percent,
                "merged_intervals": [
                    {
                        "start_utc": s.isoformat(),
                        "end_utc": e.isoformat(),
                        "start_query_tz": s.astimezone(query_tz).isoformat(),
                        "end_query_tz": e.astimezone(query_tz).isoformat(),
                    }
                    for s, e in cov.merged_intervals_utc
                ],
            }

        def _check_dict(chk: EventDateTechniqueCheck) -> dict[str, object]:
            return {
                "technique": chk.technique,
                "event_date": chk.event_date.isoformat(),
                "included": chk.included,
                "matching_event_count": chk.matching_event_count,
                "matching_contacts": [
                    {
                        "progressed_body": ev.progressed_body,
                        "natal_body": ev.natal_body,
                        "aspect_name": ev.aspect_name,
                        "directed_angle_deg": ev.directed_angle_deg,
                        "selection_reasons": list(ev.selection_reasons),
                    }
                    for ev in chk.matching_events
                ],
                "nearest_exact_utc": (
                    chk.nearest_exact_utc.isoformat()
                    if chk.nearest_exact_utc is not None
                    else None
                ),
                "nearest_exact_query_tz": (
                    chk.nearest_exact_utc.astimezone(query_tz).isoformat()
                    if chk.nearest_exact_utc is not None
                    else None
                ),
                "nearest_exact_distance_days": chk.nearest_exact_distance_days,
                "nearest_exact_signed_days": chk.nearest_exact_signed_days,
                "nearest_exact_contact": (
                    {
                        "progressed_body": chk.nearest_exact_event.progressed_body,
                        "natal_body": chk.nearest_exact_event.natal_body,
                        "aspect_name": chk.nearest_exact_event.aspect_name,
                        "directed_angle_deg": chk.nearest_exact_event.directed_angle_deg,
                    }
                    if chk.nearest_exact_event is not None
                    else None
                ),
                "coverage_percent": chk.coverage_percent,
                "covered_local_days": chk.covered_local_days,
                "total_local_days": chk.total_local_days,
                "date_coverage_percent": chk.date_coverage_percent,
            }

        return {
            "query_timezone": self.report.query_tz_name,
            "query_start_date": self.report.query_start_date.isoformat(),
            "query_end_date": self.report.query_end_date.isoformat(),
            "query_coverage": [_cov_dict(c) for c in self.query_coverage],
            "event_checks": [
                {
                    "event_date": ev_eval.event_date.isoformat(),
                    "label": ev_eval.label,
                    "by_technique": [_check_dict(c) for c in ev_eval.by_technique],
                }
                for ev_eval in self.event_checks
            ],
            "control_periods": [
                {
                    "label": ctrl.label,
                    "start_date": ctrl.start_date.isoformat(),
                    "end_date": ctrl.end_date.isoformat(),
                    "window_start_utc": ctrl.window_start_utc.isoformat(),
                    "window_end_utc": ctrl.window_end_utc.isoformat(),
                    "by_technique": [_cov_dict(c) for c in ctrl.by_technique],
                }
                for ctrl in self.control_periods
            ],
        }


def to_utc_datetime(local_dt: datetime, tz_name: str = "Asia/Seoul") -> tuple[datetime, datetime]:
    """Attach timezone if naive and convert a local datetime to UTC.

    Args:
        local_dt: Local datetime (naive or timezone-aware).
        tz_name: IANA timezone name used when ``local_dt`` is naive.

    Returns:
        A tuple of ``(localized_datetime, utc_datetime)``.
    """
    tz = ZoneInfo(tz_name)
    if local_dt.tzinfo is None:
        localized = local_dt.replace(tzinfo=tz)
    else:
        localized = local_dt.astimezone(tz)
    utc_dt = localized.astimezone(timezone.utc)
    return localized, utc_dt


def calculate_sun_moon_ecliptic_longitudes(
    local_dt: datetime,
    tz_name: str = "Asia/Seoul",
    ephemeris_file: str = DEFAULT_EPHEMERIS_FILE,
    ephemeris_dir: Path | str = DEFAULT_EPHEMERIS_DIR,
) -> SunMoonEclipticResult:
    """Calculate geocentric apparent ecliptic longitudes (of date) for the Sun and Moon.

    Uses Skyfield and a JPL SPK ephemeris (e.g., ``de421.bsp``) to compute
    geocentric apparent positions in the true ecliptic and equinox of date
    reference frame (``skyfield.framelib.ecliptic_frame``).

    Args:
        local_dt: Observation time in local timezone (naive or timezone-aware).
        tz_name: IANA timezone name (default: ``"Asia/Seoul"``).
        ephemeris_file: JPL ephemeris filename (default: ``"de421.bsp"``).
        ephemeris_dir: Directory inside the project where ephemeris files are stored.

    Returns:
        ``SunMoonEclipticResult`` containing local/UTC times, Sun & Moon longitudes
        in degrees ``[0, 360)``, and the resolved ephemeris file path.
    """
    localized_dt, utc_dt = to_utc_datetime(local_dt, tz_name=tz_name)

    eph_dir = Path(ephemeris_dir).resolve()
    if not eph_dir.exists():
        eph_dir.mkdir(parents=True, exist_ok=True)

    load = Loader(str(eph_dir))
    ts = load.timescale()
    ephemeris = load(ephemeris_file)
    try:
        t = ts.from_datetime(utc_dt)
        earth = ephemeris["earth"]
        sun = ephemeris["sun"]
        moon = ephemeris["moon"]

        _, sun_lon, _ = earth.at(t).observe(sun).apparent().frame_latlon(ecliptic_frame)
        _, moon_lon, _ = earth.at(t).observe(moon).apparent().frame_latlon(ecliptic_frame)
    finally:
        ephemeris.close()

    return SunMoonEclipticResult(
        local_datetime=localized_dt,
        utc_datetime=utc_dt,
        sun_longitude_deg=float(sun_lon.degrees % 360.0),
        moon_longitude_deg=float(moon_lon.degrees % 360.0),
        ephemeris_path=eph_dir / ephemeris_file,
    )


def calculate_asc_mc(
    utc_dt: datetime,
    latitude_deg: float,
    longitude_deg: float,
    ephemeris_dir: Path | str = DEFAULT_EPHEMERIS_DIR,
) -> AscMcResult:
    """Calculate tropical Ascendant (ASC) and Midheaven (MC) using Skyfield.

    Computes the Local Apparent Sidereal Time (LAST) and true obliquity of the
    ecliptic of date from Skyfield's dynamical reference frames
    (``true_equator_and_equinox_of_date`` and ``ecliptic_frame``), then solves
    for the tropical MC and eastern-horizon ASC in degrees ``[0, 360)``.

    Args:
        utc_dt: Timezone-aware datetime (converted to UTC if another offset is given).
        latitude_deg: Geographic (geodetic) latitude in degrees, North positive
            (strictly between -90 and +90).
        longitude_deg: Geographic longitude in degrees, East positive
            (between -180 and +180).
        ephemeris_dir: Directory inside the project used for Skyfield's Loader.

    Returns:
        ``AscMcResult`` containing UTC time, coordinates, LAST, ARMC, true obliquity,
        and tropical ASC & MC longitudes in degrees ``[0, 360)``.
    """
    if utc_dt.tzinfo is None:
        raise ValueError("utc_dt must be a timezone-aware datetime (UTC).")
    if not (-90.0 < latitude_deg < 90.0):
        raise ValueError("latitude_deg must be strictly between -90 and +90 degrees.")
    if not (-180.0 <= longitude_deg <= 180.0):
        raise ValueError("longitude_deg must be between -180 and +180 degrees.")

    utc_normalized = utc_dt.astimezone(timezone.utc)

    eph_dir = Path(ephemeris_dir).resolve()
    if not eph_dir.exists():
        eph_dir.mkdir(parents=True, exist_ok=True)

    load = Loader(str(eph_dir))
    ts = load.timescale()
    t = ts.from_datetime(utc_normalized)

    # Extract true obliquity of date directly from Skyfield's public frame matrices:
    # R_tete_to_ecl = R_ecl @ R_tete.T = rot_x(-true_obliquity)
    r_tete = true_equator_and_equinox_of_date.rotation_at(t)
    r_ecl = ecliptic_frame.rotation_at(t)
    r_tete_to_ecl = r_ecl @ r_tete.T
    true_obliquity_rad = math.atan2(float(r_tete_to_ecl[1, 2]), float(r_tete_to_ecl[1, 1]))

    # Local Apparent Sidereal Time (LAST) in hours and ARMC in radians
    last_hours = float((t.gast + longitude_deg / 15.0) % 24.0)
    armc_deg = (last_hours * 15.0) % 360.0
    theta = math.radians(armc_deg)
    phi = math.radians(latitude_deg)

    # Midheaven (MC): upper meridian intersection with the true ecliptic of date
    mc_rad = math.atan2(
        math.sin(theta),
        math.cos(theta) * math.cos(true_obliquity_rad),
    )
    mc_deg = math.degrees(mc_rad) % 360.0

    # Ascendant (ASC): eastern horizon intersection with the true ecliptic of date
    asc_rad = math.atan2(
        math.cos(theta),
        -(math.sin(theta) * math.cos(true_obliquity_rad) + math.tan(phi) * math.sin(true_obliquity_rad)),
    )
    # Ensure the point is on the eastern half of the horizon (dot with East vector >= 0)
    east_component = (
        -math.cos(asc_rad) * math.sin(theta)
        + math.sin(asc_rad) * math.cos(true_obliquity_rad) * math.cos(theta)
    )
    if east_component < 0.0:
        asc_rad += math.pi
    asc_deg = math.degrees(asc_rad) % 360.0

    return AscMcResult(
        utc_datetime=utc_normalized,
        latitude_deg=float(latitude_deg),
        longitude_deg=float(longitude_deg),
        local_apparent_sidereal_time_hours=last_hours,
        armc_deg=armc_deg,
        true_obliquity_deg=math.degrees(true_obliquity_rad),
        asc_longitude_deg=_normalize_degrees(asc_deg),
        mc_longitude_deg=_normalize_degrees(mc_deg),
    )


def _solve_placidus_intermediate_cusp(
    house_number: int,
    armc_rad: float,
    latitude_rad: float,
    obliquity_rad: float,
    offset_deg: float,
    semi_arc_weight: float,
    max_iterations: int,
    tolerance_rad: float,
) -> float:
    """Solve for an intermediate Placidus cusp (House 11, 12, 2, or 3) in degrees [0, 360).

    Solves the semi-arc trisection equation for right ascension ``alpha``:
        f(alpha) = alpha - (ARMC + offset) - w * asin(tan(phi) * tan(eps) * sin(alpha)) = 0
    where ``tan(delta) = tan(eps) * sin(alpha)`` on the ecliptic (beta = 0), and
    converts the converged right ascension ``alpha`` to ecliptic longitude ``lambda``.
    """
    k = math.tan(latitude_rad) * math.tan(obliquity_rad)
    alpha0 = armc_rad + math.radians(offset_deg)
    alpha = alpha0

    converged = False
    residual = float("inf")

    for _ in range(max_iterations):
        s = k * math.sin(alpha)
        if abs(s) >= 1.0:
            raise PlacidusCalculationError(
                f"Placidus house {house_number} cusp is undefined: "
                f"|tan(latitude) * tan(declination)| = {abs(s):.6f} >= 1 "
                "(circumpolar ecliptic point has no diurnal/nocturnal semi-arc)."
            )

        f = alpha - alpha0 - semi_arc_weight * math.asin(s)
        residual = abs(f)
        if residual <= tolerance_rad:
            converged = True
            break

        df = 1.0 - semi_arc_weight * k * math.cos(alpha) / math.sqrt(1.0 - s * s)
        if not math.isfinite(df) or abs(df) <= 1e-12:
            raise PlacidusCalculationError(
                f"Placidus house {house_number} cusp solver encountered a singular derivative "
                f"(df/dalpha = {df:.3e})."
            )

        step = f / df
        alpha -= step
        if not math.isfinite(alpha):
            raise PlacidusCalculationError(
                f"Placidus house {house_number} cusp solver diverged to a non-finite value."
            )

        if abs(step) <= tolerance_rad:
            s_check = k * math.sin(alpha)
            if abs(s_check) < 1.0:
                residual = abs(alpha - alpha0 - semi_arc_weight * math.asin(s_check))
                if residual <= tolerance_rad * 10.0:
                    converged = True
                    break

    if not converged:
        raise PlacidusCalculationError(
            f"Placidus house {house_number} cusp did not converge within "
            f"{max_iterations} iterations (final residual = {residual:.3e} rad)."
        )

    longitude_rad = math.atan2(math.sin(alpha), math.cos(alpha) * math.cos(obliquity_rad))
    return _normalize_degrees(math.degrees(longitude_rad))


def calculate_placidus_houses(
    utc_dt: datetime,
    latitude_deg: float,
    longitude_deg: float,
    ephemeris_dir: Path | str = DEFAULT_EPHEMERIS_DIR,
    max_iterations: int = 100,
    tolerance_rad: float = 1e-13,
) -> PlacidusHousesResult:
    """Calculate the 12 tropical Placidus house cusps (Houses 1..12) using Skyfield.

    Reuses the Local Apparent Sidereal Time (ARMC), true obliquity of date, ASC,
    and MC from ``calculate_asc_mc()``. Computes intermediate cusps 11, 12, 2, and 3
    by directly solving the Placidus diurnal/nocturnal semi-arc trisection equations
    (Placidus de Titis; Munkasey, *An Astrological House Formulary*, 1994) via
    Newton-Raphson iteration, and derives opposite cusps by adding 180°.

    Args:
        utc_dt: Timezone-aware datetime (converted to UTC if another offset is given).
        latitude_deg: Geographic (geodetic) latitude in degrees, North positive.
        longitude_deg: Geographic longitude in degrees, East positive.
        ephemeris_dir: Directory inside the project used for Skyfield's Loader.
        max_iterations: Maximum Newton-Raphson iterations per intermediate cusp.
        tolerance_rad: Convergence tolerance in radians.

    Returns:
        ``PlacidusHousesResult`` with ``cusps`` containing 12 tropical ecliptic
        longitudes in degrees ``[0, 360)`` ordered from House 1 through House 12.

    Raises:
        PlacidusCalculationError: If Placidus is undefined at the given latitude
            (at or inside the polar circles, ``|lat| >= 90° - true obliquity``)
            or if the numerical solver fails to converge.
    """
    if max_iterations < 1:
        raise ValueError("max_iterations must be at least 1.")
    if tolerance_rad <= 0.0:
        raise ValueError("tolerance_rad must be positive.")

    asc_mc = calculate_asc_mc(
        utc_dt=utc_dt,
        latitude_deg=latitude_deg,
        longitude_deg=longitude_deg,
        ephemeris_dir=ephemeris_dir,
    )

    armc_rad = math.radians(asc_mc.armc_deg)
    latitude_rad = math.radians(asc_mc.latitude_deg)
    obliquity_rad = math.radians(asc_mc.true_obliquity_deg)

    polar_circle_deg = 90.0 - asc_mc.true_obliquity_deg
    tan_product = abs(math.tan(latitude_rad) * math.tan(obliquity_rad))
    if abs(asc_mc.latitude_deg) >= polar_circle_deg or tan_product >= 1.0:
        raise PlacidusCalculationError(
            f"Placidus house system is undefined at latitude {asc_mc.latitude_deg:.4f}° "
            f"(|latitude| >= {polar_circle_deg:.4f}° = 90° - true obliquity "
            f"{asc_mc.true_obliquity_deg:.4f}°; |tan(lat) * tan(obliquity)| = "
            f"{tan_product:.6f} >= 1): circumpolar ecliptic degrees do not rise or set, "
            "so diurnal/nocturnal semi-arcs are undefined."
        )

    cusp_1 = asc_mc.asc_longitude_deg
    cusp_10 = asc_mc.mc_longitude_deg

    # Diurnal semi-arc trisections between MC (10) and ASC (1):
    #   House 11: alpha = ARMC + (1/3) * DSA = ARMC + 30° + (1/3) * AD
    #   House 12: alpha = ARMC + (2/3) * DSA = ARMC + 60° + (2/3) * AD
    cusp_11 = _solve_placidus_intermediate_cusp(
        house_number=11,
        armc_rad=armc_rad,
        latitude_rad=latitude_rad,
        obliquity_rad=obliquity_rad,
        offset_deg=30.0,
        semi_arc_weight=1.0 / 3.0,
        max_iterations=max_iterations,
        tolerance_rad=tolerance_rad,
    )
    cusp_12 = _solve_placidus_intermediate_cusp(
        house_number=12,
        armc_rad=armc_rad,
        latitude_rad=latitude_rad,
        obliquity_rad=obliquity_rad,
        offset_deg=60.0,
        semi_arc_weight=2.0 / 3.0,
        max_iterations=max_iterations,
        tolerance_rad=tolerance_rad,
    )

    # Nocturnal semi-arc trisections between ASC (1) and IC (4):
    #   House 2: alpha = (ARMC + 180°) - (2/3) * NSA = ARMC + 120° + (2/3) * AD
    #   House 3: alpha = (ARMC + 180°) - (1/3) * NSA = ARMC + 150° + (1/3) * AD
    cusp_2 = _solve_placidus_intermediate_cusp(
        house_number=2,
        armc_rad=armc_rad,
        latitude_rad=latitude_rad,
        obliquity_rad=obliquity_rad,
        offset_deg=120.0,
        semi_arc_weight=2.0 / 3.0,
        max_iterations=max_iterations,
        tolerance_rad=tolerance_rad,
    )
    cusp_3 = _solve_placidus_intermediate_cusp(
        house_number=3,
        armc_rad=armc_rad,
        latitude_rad=latitude_rad,
        obliquity_rad=obliquity_rad,
        offset_deg=150.0,
        semi_arc_weight=1.0 / 3.0,
        max_iterations=max_iterations,
        tolerance_rad=tolerance_rad,
    )

    cusps = (
        cusp_1,
        cusp_2,
        cusp_3,
        _normalize_degrees(cusp_10 + 180.0),
        _normalize_degrees(cusp_11 + 180.0),
        _normalize_degrees(cusp_12 + 180.0),
        _normalize_degrees(cusp_1 + 180.0),
        _normalize_degrees(cusp_2 + 180.0),
        _normalize_degrees(cusp_3 + 180.0),
        cusp_10,
        cusp_11,
        cusp_12,
    )

    return PlacidusHousesResult(
        utc_datetime=asc_mc.utc_datetime,
        latitude_deg=asc_mc.latitude_deg,
        longitude_deg=asc_mc.longitude_deg,
        local_apparent_sidereal_time_hours=asc_mc.local_apparent_sidereal_time_hours,
        armc_deg=asc_mc.armc_deg,
        true_obliquity_deg=asc_mc.true_obliquity_deg,
        asc_longitude_deg=asc_mc.asc_longitude_deg,
        mc_longitude_deg=asc_mc.mc_longitude_deg,
        cusps=cusps,
    )


def _compute_body_longitude_from_ephemeris(
    ephemeris,
    ts,
    utc_dt: datetime,
    target_name: str,
) -> float:
    """Compute geocentric apparent tropical ecliptic longitude (of date) for one body."""
    t = ts.from_datetime(utc_dt)
    _, lon, _ = (
        ephemeris["earth"]
        .at(t)
        .observe(ephemeris[target_name])
        .apparent()
        .frame_latlon(ecliptic_frame)
    )
    return _normalize_degrees(float(lon.degrees))


def _compute_ten_planet_longitudes(
    utc_dt: datetime,
    ephemeris_path: Path,
) -> tuple[PlanetEclipticPosition, ...]:
    """Compute geocentric apparent tropical ecliptic longitudes (of date) for 10 bodies."""
    eph_path = ephemeris_path.resolve()
    load = Loader(str(eph_path.parent))
    ts = _get_timescale(str(eph_path.parent))
    ephemeris = load(eph_path.name)
    try:
        t = ts.from_datetime(utc_dt)
        earth_at_t = ephemeris["earth"].at(t)

        planet_positions: list[PlanetEclipticPosition] = []
        for canonical_name, target_name, naif_id in NATAL_PLANET_TARGETS:
            _, lon, _ = earth_at_t.observe(ephemeris[target_name]).apparent().frame_latlon(
                ecliptic_frame
            )
            planet_positions.append(
                PlanetEclipticPosition(
                    name=canonical_name,
                    ephemeris_target=target_name,
                    naif_id=naif_id,
                    longitude_deg=_normalize_degrees(float(lon.degrees)),
                )
            )
    finally:
        ephemeris.close()
    return tuple(planet_positions)


def _compute_progressed_time(
    natal_utc_dt: datetime,
    target_dt: datetime,
    tz_name: str,
    days_per_progressed_day: float,
) -> tuple[datetime, datetime, float, float, datetime]:
    """Convert a query datetime to progressed UTC via the 1-day-per-year rule."""
    if days_per_progressed_day <= 0.0:
        raise ValueError("days_per_progressed_day must be positive.")

    target_local_dt, target_utc_dt = to_utc_datetime(target_dt, tz_name=tz_name)
    elapsed_days = (target_utc_dt - natal_utc_dt).total_seconds() / 86400.0
    progressed_days = elapsed_days / days_per_progressed_day
    progressed_utc_dt = natal_utc_dt + timedelta(days=progressed_days)
    return target_local_dt, target_utc_dt, elapsed_days, progressed_days, progressed_utc_dt


def calculate_natal_chart(
    local_dt: datetime,
    latitude_deg: float,
    longitude_deg: float,
    tz_name: str = "Asia/Seoul",
    ephemeris_file: str = NATAL_CHART_EPHEMERIS_FILE,
    ephemeris_dir: Path | str = DEFAULT_EPHEMERIS_DIR,
    max_iterations: int = 100,
    tolerance_rad: float = 1e-13,
) -> NatalChartResult:
    """Calculate a tropical natal chart using Skyfield and JPL DE440s.

    Computes geocentric apparent ecliptic longitudes (true ecliptic and equinox
    of date) for the 10 major bodies (Sun, Moon, Mercury, Venus, Mars, Jupiter,
    Saturn, Uranus, Neptune, Pluto), together with tropical ASC, MC, and 12
    Placidus house cusps.

    Args:
        local_dt: Birth datetime (naive interpreted in ``tz_name``, or timezone-aware).
        latitude_deg: Birthplace geographic latitude in degrees (North positive).
        longitude_deg: Birthplace geographic longitude in degrees (East positive).
        tz_name: IANA timezone name (default: ``"Asia/Seoul"``).
        ephemeris_file: JPL ephemeris filename (default: ``"de440s.bsp"``).
        ephemeris_dir: Directory inside the project where ephemeris files are stored.
        max_iterations: Maximum iterations for Placidus intermediate cusp solver.
        tolerance_rad: Convergence tolerance in radians for Placidus solver.

    Returns:
        ``NatalChartResult`` containing timestamps, coordinates, LAST/ARMC,
        true obliquity, ASC, MC, 12 Placidus cusps, 10 planetary longitudes
        with their ephemeris targets, and the resolved ephemeris file path.
    """
    localized_dt, utc_dt = to_utc_datetime(local_dt, tz_name=tz_name)

    eph_dir = Path(ephemeris_dir).resolve()
    if not eph_dir.exists():
        eph_dir.mkdir(parents=True, exist_ok=True)

    placidus = calculate_placidus_houses(
        utc_dt=utc_dt,
        latitude_deg=latitude_deg,
        longitude_deg=longitude_deg,
        ephemeris_dir=eph_dir,
        max_iterations=max_iterations,
        tolerance_rad=tolerance_rad,
    )

    eph_path = eph_dir / ephemeris_file
    planet_positions = _compute_ten_planet_longitudes(utc_dt=utc_dt, ephemeris_path=eph_path)

    return NatalChartResult(
        local_datetime=localized_dt,
        utc_datetime=utc_dt,
        latitude_deg=placidus.latitude_deg,
        longitude_deg=placidus.longitude_deg,
        local_apparent_sidereal_time_hours=placidus.local_apparent_sidereal_time_hours,
        armc_deg=placidus.armc_deg,
        true_obliquity_deg=placidus.true_obliquity_deg,
        asc_longitude_deg=placidus.asc_longitude_deg,
        mc_longitude_deg=placidus.mc_longitude_deg,
        cusps=placidus.cusps,
        planets=planet_positions,
        ephemeris_path=eph_path,
    )


def calculate_secondary_progression(
    natal_chart: NatalChartResult,
    target_dt: datetime,
    tz_name: str = "Asia/Seoul",
    days_per_progressed_day: float = TROPICAL_YEAR_DAYS,
) -> SecondaryProgressionResult:
    """Calculate Secondary Progression tropical ecliptic longitudes for 10 planets.

    Reuses the 1-progressed-day-per-365.2422-elapsed-days conversion rule and
    directly computes geocentric apparent tropical ecliptic longitudes (true
    ecliptic of date) for Sun through Pluto at the progressed UTC instant using
    Skyfield and the natal chart's JPL ephemeris (``de440s.bsp``).

    Progressed ASC/MC and houses are intentionally omitted in this stage.

    Args:
        natal_chart: Previously computed ``NatalChartResult`` (DE440s).
        target_dt: Target query datetime (naive interpreted in ``tz_name``, or
            timezone-aware).
        tz_name: IANA timezone name used when ``target_dt`` is naive.
        days_per_progressed_day: Elapsed days per 1 progressed day (default:
            ``365.2422``).

    Returns:
        ``SecondaryProgressionResult`` containing query time, progressed UTC
        time, and 10 planetary longitudes in degrees ``[0, 360)``.
    """
    (
        target_local_dt,
        target_utc_dt,
        elapsed_days,
        progressed_days,
        progressed_utc_dt,
    ) = _compute_progressed_time(
        natal_utc_dt=natal_chart.utc_datetime,
        target_dt=target_dt,
        tz_name=tz_name,
        days_per_progressed_day=days_per_progressed_day,
    )

    eph_path = natal_chart.ephemeris_path.resolve()
    planets = _compute_ten_planet_longitudes(utc_dt=progressed_utc_dt, ephemeris_path=eph_path)

    return SecondaryProgressionResult(
        natal_utc_datetime=natal_chart.utc_datetime,
        target_local_datetime=target_local_dt,
        target_utc_datetime=target_utc_dt,
        elapsed_days=elapsed_days,
        days_per_progressed_day=days_per_progressed_day,
        progressed_days=progressed_days,
        progressed_utc_datetime=progressed_utc_dt,
        planets=planets,
        ephemeris_path=eph_path,
    )


def calculate_true_solar_arc(
    natal_chart: NatalChartResult,
    target_dt: datetime,
    tz_name: str = "Asia/Seoul",
    days_per_progressed_day: float = TROPICAL_YEAR_DAYS,
) -> TrueSolarArcResult:
    """Calculate True Solar Arc progressed positions for 10 planets and ASC/MC.

    Converts elapsed time between ``natal_chart.utc_datetime`` and ``target_dt``
    using the 1-day-for-1-year rule (default: 1 progressed day per 365.2422
    elapsed days). Computes the progressed Sun's geocentric apparent tropical
    ecliptic longitude (true ecliptic of date) at the progressed UTC instant
    using Skyfield and the same JPL ephemeris as ``natal_chart`` (``de440s.bsp``),
    derives the continuous True Solar Arc, and adds it to all 10 natal planets
    plus ASC and MC.

    Progressed house cusp recalculation and event interpretation are intentionally
    omitted in this stage.

    Args:
        natal_chart: Previously computed ``NatalChartResult`` (DE440s).
        target_dt: Target query datetime (naive interpreted in ``tz_name``, or
            timezone-aware).
        tz_name: IANA timezone name used when ``target_dt`` is naive.
        days_per_progressed_day: Conversion constant (default: ``365.2422``
            elapsed days per 1 progressed day).

    Returns:
        ``TrueSolarArcResult`` containing progressed UTC datetime, continuous
        True Solar Arc in degrees, and progressed tropical longitudes in
        ``[0, 360)`` for all 10 planets, ASC, and MC.
    """
    (
        target_local_dt,
        target_utc_dt,
        elapsed_days,
        progressed_days,
        progressed_utc_dt,
    ) = _compute_progressed_time(
        natal_utc_dt=natal_chart.utc_datetime,
        target_dt=target_dt,
        tz_name=tz_name,
        days_per_progressed_day=days_per_progressed_day,
    )

    eph_path = natal_chart.ephemeris_path.resolve()
    load = Loader(str(eph_path.parent))
    ts = _get_timescale(str(eph_path.parent))
    ephemeris = load(eph_path.name)
    try:
        t_prog = ts.from_datetime(progressed_utc_dt)
        _, prog_sun_lon, _ = (
            ephemeris["earth"]
            .at(t_prog)
            .observe(ephemeris["sun"])
            .apparent()
            .frame_latlon(ecliptic_frame)
        )
        progressed_sun_lon_deg = _normalize_degrees(float(prog_sun_lon.degrees))
    finally:
        ephemeris.close()

    natal_sun_lon_deg = natal_chart.planet("sun").longitude_deg
    if elapsed_days == 0.0:
        solar_arc_deg = 0.0
    else:
        raw_diff = (progressed_sun_lon_deg - natal_sun_lon_deg) % 360.0
        approx_arc = progressed_days * (360.0 / days_per_progressed_day)
        revolutions = round((approx_arc - raw_diff) / 360.0)
        solar_arc_deg = raw_diff + 360.0 * revolutions

    progressed_planets = tuple(
        SolarArcBodyPosition(
            name=p.name,
            natal_longitude_deg=p.longitude_deg,
            progressed_longitude_deg=_normalize_degrees(p.longitude_deg + solar_arc_deg),
        )
        for p in natal_chart.planets
    )
    progressed_asc = SolarArcBodyPosition(
        name="asc",
        natal_longitude_deg=natal_chart.asc_longitude_deg,
        progressed_longitude_deg=_normalize_degrees(natal_chart.asc_longitude_deg + solar_arc_deg),
    )
    progressed_mc = SolarArcBodyPosition(
        name="mc",
        natal_longitude_deg=natal_chart.mc_longitude_deg,
        progressed_longitude_deg=_normalize_degrees(natal_chart.mc_longitude_deg + solar_arc_deg),
    )

    return TrueSolarArcResult(
        natal_utc_datetime=natal_chart.utc_datetime,
        target_local_datetime=target_local_dt,
        target_utc_datetime=target_utc_dt,
        elapsed_days=elapsed_days,
        days_per_progressed_day=days_per_progressed_day,
        progressed_days=progressed_days,
        progressed_utc_datetime=progressed_utc_dt,
        natal_sun_longitude_deg=natal_sun_lon_deg,
        progressed_sun_longitude_deg=progressed_sun_lon_deg,
        solar_arc_deg=solar_arc_deg,
        planets=progressed_planets,
        asc=progressed_asc,
        mc=progressed_mc,
        ephemeris_path=eph_path,
        method="true",
    )


def calculate_naibod_solar_arc(
    natal_chart: NatalChartResult,
    target_dt: datetime,
    tz_name: str = "Asia/Seoul",
    days_per_progressed_day: float = TROPICAL_YEAR_DAYS,
    naibod_arc_per_year_deg: float = NAIBOD_ARC_PER_YEAR_DEG,
) -> TrueSolarArcResult:
    """Calculate Naibod Solar Arc progressed positions for 10 planets and ASC/MC.

    Computes the linear Naibod Solar Arc:
        solar_arc_deg = (elapsed_days / 365.2422) * 0.98564733°
    and adds it to all 10 natal planets plus ASC and MC.

    Args:
        natal_chart: Previously computed ``NatalChartResult``.
        target_dt: Target query datetime (naive interpreted in ``tz_name``, or
            timezone-aware).
        tz_name: IANA timezone name used when ``target_dt`` is naive.
        days_per_progressed_day: Elapsed days per progressed day / tropical year
            (default: ``365.2422``).
        naibod_arc_per_year_deg: Naibod mean solar arc rate in degrees per
            progressed day (default: ``0.98564733``).

    Returns:
        ``TrueSolarArcResult`` with ``method="naibod"``, linear Naibod Solar Arc,
        and progressed tropical longitudes in ``[0, 360)`` for all 10 planets,
        ASC, and MC.
    """
    if days_per_progressed_day <= 0.0:
        raise ValueError("days_per_progressed_day must be positive.")
    if naibod_arc_per_year_deg <= 0.0:
        raise ValueError("naibod_arc_per_year_deg must be positive.")

    target_local_dt, target_utc_dt = to_utc_datetime(target_dt, tz_name=tz_name)
    elapsed_days = (target_utc_dt - natal_chart.utc_datetime).total_seconds() / 86400.0
    progressed_days = elapsed_days / days_per_progressed_day
    progressed_utc_dt = natal_chart.utc_datetime + timedelta(days=progressed_days)

    solar_arc_deg = 0.0 if elapsed_days == 0.0 else progressed_days * naibod_arc_per_year_deg
    natal_sun_lon_deg = natal_chart.planet("sun").longitude_deg
    progressed_sun_lon_deg = _normalize_degrees(natal_sun_lon_deg + solar_arc_deg)

    progressed_planets = tuple(
        SolarArcBodyPosition(
            name=p.name,
            natal_longitude_deg=p.longitude_deg,
            progressed_longitude_deg=_normalize_degrees(p.longitude_deg + solar_arc_deg),
        )
        for p in natal_chart.planets
    )
    progressed_asc = SolarArcBodyPosition(
        name="asc",
        natal_longitude_deg=natal_chart.asc_longitude_deg,
        progressed_longitude_deg=_normalize_degrees(natal_chart.asc_longitude_deg + solar_arc_deg),
    )
    progressed_mc = SolarArcBodyPosition(
        name="mc",
        natal_longitude_deg=natal_chart.mc_longitude_deg,
        progressed_longitude_deg=_normalize_degrees(natal_chart.mc_longitude_deg + solar_arc_deg),
    )

    return TrueSolarArcResult(
        natal_utc_datetime=natal_chart.utc_datetime,
        target_local_datetime=target_local_dt,
        target_utc_datetime=target_utc_dt,
        elapsed_days=elapsed_days,
        days_per_progressed_day=days_per_progressed_day,
        progressed_days=progressed_days,
        progressed_utc_datetime=progressed_utc_dt,
        natal_sun_longitude_deg=natal_sun_lon_deg,
        progressed_sun_longitude_deg=progressed_sun_lon_deg,
        solar_arc_deg=solar_arc_deg,
        planets=progressed_planets,
        asc=progressed_asc,
        mc=progressed_mc,
        ephemeris_path=natal_chart.ephemeris_path.resolve(),
        method="naibod",
    )


def _normalize_solar_arc_method(method: str) -> str:
    """Validate and normalize Solar Arc calculation method ('true' or 'naibod')."""
    normalized = method.strip().lower()
    if normalized not in SOLAR_ARC_METHODS:
        raise ValueError(
            f"Unsupported Solar Arc method: {method!r}. Expected one of {SOLAR_ARC_METHODS}."
        )
    return normalized


def _calculate_solar_arc_by_method(
    natal_chart: NatalChartResult,
    target_dt: datetime,
    method: str,
    tz_name: str,
    days_per_progressed_day: float,
    naibod_arc_per_year_deg: float,
) -> TrueSolarArcResult:
    """Dispatch to True or Naibod Solar Arc calculation."""
    if method == "true":
        return calculate_true_solar_arc(
            natal_chart=natal_chart,
            target_dt=target_dt,
            tz_name=tz_name,
            days_per_progressed_day=days_per_progressed_day,
        )
    return calculate_naibod_solar_arc(
        natal_chart=natal_chart,
        target_dt=target_dt,
        tz_name=tz_name,
        days_per_progressed_day=days_per_progressed_day,
        naibod_arc_per_year_deg=naibod_arc_per_year_deg,
    )


def _natal_chart_points(natal_chart: NatalChartResult) -> tuple[tuple[str, float], ...]:
    """Return all 12 natal points (10 planets + ASC + MC) as (name, longitude_deg)."""
    return (
        *[(p.name, p.longitude_deg) for p in natal_chart.planets],
        ("asc", natal_chart.asc_longitude_deg),
        ("mc", natal_chart.mc_longitude_deg),
    )


def _solar_arc_body_longitude(sa_result: TrueSolarArcResult, body_name: str) -> float:
    """Extract the progressed longitude (deg) of a planet or angle from TrueSolarArcResult."""
    if body_name == "asc":
        return sa_result.asc.progressed_longitude_deg
    if body_name == "mc":
        return sa_result.mc.progressed_longitude_deg
    return sa_result.planet(body_name).progressed_longitude_deg


def _solve_time_for_solar_arc(
    natal_chart: NatalChartResult,
    target_solar_arc_deg: float,
    t_lo: datetime,
    s_lo: float,
    t_hi: datetime,
    s_hi: float,
    days_per_progressed_day: float,
    tolerance_deg: float,
    max_iterations: int = 50,
) -> datetime:
    """Numerically solve ``S(t) = target_solar_arc_deg`` on ``[t_lo, t_hi]``.

    Reuses ``calculate_true_solar_arc()`` with bracketed secant interpolation
    and bisection fallback, leveraging the strict monotonicity of True Solar Arc.
    """
    if abs(s_lo - target_solar_arc_deg) <= tolerance_deg:
        return t_lo
    if abs(s_hi - target_solar_arc_deg) <= tolerance_deg:
        return t_hi

    lo_dt, lo_s = t_lo, s_lo
    hi_dt, hi_s = t_hi, s_hi

    for iteration in range(max_iterations):
        span_seconds = (hi_dt - lo_dt).total_seconds()
        if span_seconds <= 1e-4:
            return lo_dt + timedelta(seconds=0.5 * span_seconds)

        s_span = hi_s - lo_s
        if s_span <= 0.0:
            return lo_dt + timedelta(seconds=0.5 * span_seconds)

        # Secant interpolation with safe interior clamping, falling back to bisection
        if iteration % 4 == 3:
            frac = 0.5
        else:
            raw_frac = (target_solar_arc_deg - lo_s) / s_span
            frac = min(max(raw_frac, 0.02), 0.98)

        mid_dt = lo_dt + timedelta(seconds=frac * span_seconds)
        mid_sa = calculate_true_solar_arc(
            natal_chart=natal_chart,
            target_dt=mid_dt,
            tz_name="UTC",
            days_per_progressed_day=days_per_progressed_day,
        )
        mid_s = mid_sa.solar_arc_deg
        err = mid_s - target_solar_arc_deg

        if abs(err) <= tolerance_deg:
            return mid_dt

        if err < 0.0:
            lo_dt, lo_s = mid_dt, mid_s
        else:
            hi_dt, hi_s = mid_dt, mid_s

    return lo_dt + timedelta(seconds=0.5 * (hi_dt - lo_dt).total_seconds())


def find_solar_arc_natal_aspects(
    natal_chart: NatalChartResult,
    start_dt: datetime,
    end_dt: datetime,
    orb_deg: float = 0.5,
    tz_name: str = "Asia/Seoul",
    method: str = "true",
    days_per_progressed_day: float = TROPICAL_YEAR_DAYS,
    naibod_arc_per_year_deg: float = NAIBOD_ARC_PER_YEAR_DEG,
    tolerance_deg: float = 1e-9,
) -> list[SolarArcAspectEvent]:
    """Search for Solar Arc-to-natal major aspects within ``[start_dt, end_dt]``.

    Supports both ``method="true"`` (default, reusing ``calculate_true_solar_arc()``
    with numerical root finding) and ``method="naibod"`` (reusing the same pair,
    aspect, orb, and boundary logic with analytical inversion of the linear Naibod
    rate ``elapsed_days / 365.2422 * 0.98564733°``).

    Evaluates all 12 progressed points (10 planets + ASC + MC) against all 12
    natal points for conjunction (0°), sextile (60°/300°), square (90°/270°),
    trine (120°/240°), and opposition (180°).

    - Events whose orb interval overlaps ``[start_dt, end_dt]`` are returned even
      when the exact aspect lies outside the query window.
    - Any boundary (orb entry, exact aspect, orb exit) outside ``[start_dt, end_dt]``
      is returned as ``None`` (unconfirmed / out of range).
    - Whenever ``exact_utc`` is inside the query window, the chosen Solar Arc
      function is re-evaluated at ``exact_utc`` to verify the angular residual.

    Args:
        natal_chart: Base ``NatalChartResult`` (DE440s).
        start_dt: Query window start (naive interpreted in ``tz_name``, or aware).
        end_dt: Query window end (naive interpreted in ``tz_name``, or aware).
        orb_deg: Aspect orb in degrees (default: ``0.5``). Must be non-negative.
        tz_name: IANA timezone name for naive ``start_dt``/``end_dt``.
        method: Solar Arc method, ``"true"`` (default) or ``"naibod"``.
        days_per_progressed_day: Solar Arc time scale (default: ``365.2422``).
        naibod_arc_per_year_deg: Naibod mean arc per year (default: ``0.98564733``).
        tolerance_deg: Root-finding / boundary tolerance in degrees (default: ``1e-9``).

    Returns:
        Chronologically ordered list of ``SolarArcAspectEvent`` instances, each
        recording its applied ``method``.
    """
    method_key = _normalize_solar_arc_method(method)
    if orb_deg < 0.0:
        raise ValueError("orb_deg must be non-negative.")
    if tolerance_deg <= 0.0:
        raise ValueError("tolerance_deg must be positive.")
    if days_per_progressed_day <= 0.0:
        raise ValueError("days_per_progressed_day must be positive.")
    if naibod_arc_per_year_deg <= 0.0:
        raise ValueError("naibod_arc_per_year_deg must be positive.")

    _, start_utc = to_utc_datetime(start_dt, tz_name=tz_name)
    _, end_utc = to_utc_datetime(end_dt, tz_name=tz_name)
    if start_utc > end_utc:
        raise ValueError("start_dt must not be later than end_dt.")

    sa_start = _calculate_solar_arc_by_method(
        natal_chart=natal_chart,
        target_dt=start_utc,
        method=method_key,
        tz_name="UTC",
        days_per_progressed_day=days_per_progressed_day,
        naibod_arc_per_year_deg=naibod_arc_per_year_deg,
    )
    sa_end = _calculate_solar_arc_by_method(
        natal_chart=natal_chart,
        target_dt=end_utc,
        method=method_key,
        tz_name="UTC",
        days_per_progressed_day=days_per_progressed_day,
        naibod_arc_per_year_deg=naibod_arc_per_year_deg,
    )
    s_start = sa_start.solar_arc_deg
    s_end = sa_end.solar_arc_deg

    points = _natal_chart_points(natal_chart)
    events: list[SolarArcAspectEvent] = []

    def solve_if_in_window(target_s: float) -> datetime | None:
        if target_s < s_start - tolerance_deg or target_s > s_end + tolerance_deg:
            return None
        clamped_s = min(max(target_s, s_start), s_end)
        if method_key == "naibod":
            elapsed_days = (clamped_s / naibod_arc_per_year_deg) * days_per_progressed_day
            solved = natal_chart.utc_datetime + timedelta(days=elapsed_days)
            if solved < start_utc:
                return start_utc
            if solved > end_utc:
                return end_utc
            return solved
        return _solve_time_for_solar_arc(
            natal_chart=natal_chart,
            target_solar_arc_deg=clamped_s,
            t_lo=start_utc,
            s_lo=s_start,
            t_hi=end_utc,
            s_hi=s_end,
            days_per_progressed_day=days_per_progressed_day,
            tolerance_deg=tolerance_deg,
        )

    for prog_name, prog_natal_lon in points:
        for natal_name, natal_lon in points:
            for aspect_name, aspect_angle_deg, directed_angles in MAJOR_ASPECTS:
                for directed_angle in directed_angles:
                    base_arc = (natal_lon - prog_natal_lon + directed_angle) % 360.0
                    k_min = math.ceil((s_start - orb_deg - base_arc - tolerance_deg) / 360.0)
                    k_max = math.floor((s_end + orb_deg - base_arc + tolerance_deg) / 360.0)

                    for k in range(k_min, k_max + 1):
                        target_arc = base_arc + 360.0 * k
                        entry_arc = target_arc - orb_deg
                        exit_arc = target_arc + orb_deg

                        # Overlap check: [entry_arc, exit_arc] intersects [s_start, s_end]
                        if exit_arc < s_start - tolerance_deg or entry_arc > s_end + tolerance_deg:
                            continue

                        orb_entry_utc = solve_if_in_window(entry_arc)
                        exact_utc = solve_if_in_window(target_arc)
                        orb_exit_utc = solve_if_in_window(exit_arc)

                        exact_residual_deg: float | None = None
                        if exact_utc is not None:
                            sa_exact = _calculate_solar_arc_by_method(
                                natal_chart=natal_chart,
                                target_dt=exact_utc,
                                method=method_key,
                                tz_name="UTC",
                                days_per_progressed_day=days_per_progressed_day,
                                naibod_arc_per_year_deg=naibod_arc_per_year_deg,
                            )
                            actual_prog_lon = _solar_arc_body_longitude(sa_exact, prog_name)
                            actual_sep = (actual_prog_lon - natal_lon) % 360.0
                            exact_residual_deg = (
                                ((actual_sep - directed_angle + 180.0) % 360.0) - 180.0
                            )

                        events.append(
                            SolarArcAspectEvent(
                                progressed_body=prog_name,
                                natal_body=natal_name,
                                aspect_name=aspect_name,
                                aspect_angle_deg=aspect_angle_deg,
                                directed_angle_deg=directed_angle,
                                orb_deg=orb_deg,
                                target_solar_arc_deg=target_arc,
                                orb_entry_utc=orb_entry_utc,
                                exact_utc=exact_utc,
                                orb_exit_utc=orb_exit_utc,
                                exact_residual_deg=exact_residual_deg,
                                method=method_key,
                            )
                        )

    events.sort(
        key=lambda ev: (
            ev.target_solar_arc_deg,
            ev.progressed_body,
            ev.natal_body,
            ev.directed_angle_deg,
        )
    )
    return events


def _shortest_angular_diff_deg(a_deg: float, b_deg: float) -> float:
    """Return signed shortest angular difference (a - b) in [-180, 180)."""
    return ((a_deg - b_deg + 180.0) % 360.0) - 180.0


def _solve_time_for_unwrapped_moon(
    eval_unwrapped_moon,
    target_unwrapped_deg: float,
    t_lo: datetime,
    m_lo: float,
    t_hi: datetime,
    m_hi: float,
    tolerance_deg: float,
    max_iterations: int = 50,
) -> datetime:
    """Solve ``unwrapped_moon(t) = target_unwrapped_deg`` on ``[t_lo, t_hi]``."""
    if abs(m_lo - target_unwrapped_deg) <= tolerance_deg:
        return t_lo
    if abs(m_hi - target_unwrapped_deg) <= tolerance_deg:
        return t_hi

    lo_dt, lo_m = t_lo, m_lo
    hi_dt, hi_m = t_hi, m_hi

    for iteration in range(max_iterations):
        span_seconds = (hi_dt - lo_dt).total_seconds()
        if span_seconds <= 1e-4:
            return lo_dt + timedelta(seconds=0.5 * span_seconds)

        m_span = hi_m - lo_m
        if m_span <= 0.0:
            return lo_dt + timedelta(seconds=0.5 * span_seconds)

        if iteration % 4 == 3:
            frac = 0.5
        else:
            raw_frac = (target_unwrapped_deg - lo_m) / m_span
            frac = min(max(raw_frac, 0.02), 0.98)

        mid_dt = lo_dt + timedelta(seconds=frac * span_seconds)
        mid_m = eval_unwrapped_moon(mid_dt, lo_m)
        err = mid_m - target_unwrapped_deg

        if abs(err) <= tolerance_deg:
            return mid_dt

        if err < 0.0:
            lo_dt, lo_m = mid_dt, mid_m
        else:
            hi_dt, hi_m = mid_dt, mid_m

    return lo_dt + timedelta(seconds=0.5 * (hi_dt - lo_dt).total_seconds())


def find_secondary_progressed_moon_natal_aspects(
    natal_chart: NatalChartResult,
    start_dt: datetime,
    end_dt: datetime,
    orb_deg: float = 0.5,
    tz_name: str = "Asia/Seoul",
    days_per_progressed_day: float = TROPICAL_YEAR_DAYS,
    tolerance_deg: float = 1e-9,
) -> list[ProgressedMoonAspectEvent]:
    """Search for Secondary Progressed Moon-to-natal major aspects in ``[start_dt, end_dt]``.

    Reuses the 1-progressed-day-per-365.2422-elapsed-days time conversion and
    Skyfield + JPL DE440s geocentric apparent Moon longitude (``ecliptic_frame``).
    Unwraps the strictly forward-moving progressed Moon longitude across coarse
    sub-intervals (<= 1 year, where the Moon moves <= 16° << 180°) so that
    0°/360° crossings never produce false roots.

    Evaluates all 12 natal points (10 planets + ASC + MC) for conjunction (0°),
    sextile (60°/300°), square (90°/270°), trine (120°/240°), and opposition
    (180°). Any boundary outside ``[start_dt, end_dt]`` is returned as ``None``,
    and every found boundary (entry, exact, exit) is re-verified by recalculating
    the progressed Moon longitude via ``calculate_secondary_progression()``.

    Args:
        natal_chart: Base ``NatalChartResult`` (DE440s).
        start_dt: Query window start (naive interpreted in ``tz_name``, or aware).
        end_dt: Query window end (naive interpreted in ``tz_name``, or aware).
        orb_deg: Aspect orb in degrees (default: ``0.5``). Must be non-negative.
        tz_name: IANA timezone name for naive ``start_dt``/``end_dt``.
        days_per_progressed_day: Elapsed days per 1 progressed day (default:
            ``365.2422``).
        tolerance_deg: Numerical root-finding tolerance in degrees (default: ``1e-9``).

    Returns:
        Chronologically ordered list of ``ProgressedMoonAspectEvent`` instances.
    """
    if orb_deg < 0.0:
        raise ValueError("orb_deg must be non-negative.")
    if tolerance_deg <= 0.0:
        raise ValueError("tolerance_deg must be positive.")
    if days_per_progressed_day <= 0.0:
        raise ValueError("days_per_progressed_day must be positive.")

    _, start_utc = to_utc_datetime(start_dt, tz_name=tz_name)
    _, end_utc = to_utc_datetime(end_dt, tz_name=tz_name)
    if start_utc > end_utc:
        raise ValueError("start_dt must not be later than end_dt.")

    eph_path = natal_chart.ephemeris_path.resolve()
    load = Loader(str(eph_path.parent))
    ts = _get_timescale(str(eph_path.parent))
    ephemeris = load(eph_path.name)

    # Build a coarse unwrapped progressed-Moon grid (step <= 365 days -> <= 16° motion << 180°).
    try:
        def raw_progressed_moon_deg(query_utc: datetime) -> float:
            _, _, _, _, prog_utc = _compute_progressed_time(
                natal_utc_dt=natal_chart.utc_datetime,
                target_dt=query_utc,
                tz_name="UTC",
                days_per_progressed_day=days_per_progressed_day,
            )
            return _compute_body_longitude_from_ephemeris(ephemeris, ts, prog_utc, "moon")

        total_days = (end_utc - start_utc).total_seconds() / 86400.0
        num_steps = max(1, math.ceil(total_days / 365.0)) if total_days > 0.0 else 0
        grid_times: list[datetime] = [start_utc]
        if num_steps > 0:
            step_seconds = (end_utc - start_utc).total_seconds() / num_steps
            for i in range(1, num_steps):
                grid_times.append(start_utc + timedelta(seconds=step_seconds * i))
            grid_times.append(end_utc)

        grid_unwrapped: list[float] = []
        for idx, gt in enumerate(grid_times):
            raw_lon = raw_progressed_moon_deg(gt)
            if idx == 0:
                grid_unwrapped.append(raw_lon)
            else:
                prev_m = grid_unwrapped[-1]
                # Step <= 1 year => Moon moves forward by ~12-16° (strictly in [0, 30°]).
                delta = (raw_lon - (prev_m % 360.0)) % 360.0
                grid_unwrapped.append(prev_m + delta)

        m_start = grid_unwrapped[0]
        m_end = grid_unwrapped[-1]

        def eval_unwrapped_in_bracket(query_utc: datetime, ref_unwrapped_m: float) -> float:
            raw_lon = raw_progressed_moon_deg(query_utc)
            return ref_unwrapped_m + _shortest_angular_diff_deg(raw_lon, ref_unwrapped_m % 360.0)

        def solve_if_in_window(target_m: float) -> datetime | None:
            if target_m < m_start - tolerance_deg or target_m > m_end + tolerance_deg:
                return None
            clamped_m = min(max(target_m, m_start), m_end)
            if len(grid_times) == 1:
                return start_utc
            # Locate the unique coarse bracket containing clamped_m
            lo_idx = 0
            hi_idx = len(grid_unwrapped) - 1
            while hi_idx - lo_idx > 1:
                mid = (lo_idx + hi_idx) // 2
                if grid_unwrapped[mid] <= clamped_m:
                    lo_idx = mid
                else:
                    hi_idx = mid
            return _solve_time_for_unwrapped_moon(
                eval_unwrapped_moon=eval_unwrapped_in_bracket,
                target_unwrapped_deg=clamped_m,
                t_lo=grid_times[lo_idx],
                m_lo=grid_unwrapped[lo_idx],
                t_hi=grid_times[hi_idx],
                m_hi=grid_unwrapped[hi_idx],
                tolerance_deg=tolerance_deg,
            )

        candidates: list[tuple[float, str, str, float, float, float, datetime | None, datetime | None, datetime | None]] = []
        natal_points = _natal_chart_points(natal_chart)

        for natal_name, natal_lon in natal_points:
            for aspect_name, aspect_angle_deg, directed_angles in MAJOR_ASPECTS:
                for directed_angle in directed_angles:
                    base_target_lon = (natal_lon + directed_angle) % 360.0
                    k_min = math.ceil((m_start - orb_deg - base_target_lon - tolerance_deg) / 360.0)
                    k_max = math.floor((m_end + orb_deg - base_target_lon + tolerance_deg) / 360.0)

                    for k in range(k_min, k_max + 1):
                        target_m = base_target_lon + 360.0 * k
                        entry_m = target_m - orb_deg
                        exit_m = target_m + orb_deg

                        if exit_m < m_start - tolerance_deg or entry_m > m_end + tolerance_deg:
                            continue

                        orb_entry_utc = solve_if_in_window(entry_m)
                        exact_utc = solve_if_in_window(target_m)
                        orb_exit_utc = solve_if_in_window(exit_m)

                        candidates.append(
                            (
                                target_m,
                                natal_name,
                                aspect_name,
                                aspect_angle_deg,
                                directed_angle,
                                base_target_lon,
                                orb_entry_utc,
                                exact_utc,
                                orb_exit_utc,
                            )
                        )
    finally:
        ephemeris.close()

    # Re-verify every found boundary by recalculating Moon longitude via calculate_secondary_progression()
    natal_lon_map = dict(_natal_chart_points(natal_chart))
    events: list[tuple[float, ProgressedMoonAspectEvent]] = []

    for (
        target_m,
        natal_name,
        aspect_name,
        aspect_angle_deg,
        directed_angle,
        base_target_lon,
        orb_entry_utc,
        exact_utc,
        orb_exit_utc,
    ) in candidates:
        natal_lon = natal_lon_map[natal_name]

        def verify_residual(dt_utc: datetime | None, expected_sep_deg: float) -> float | None:
            if dt_utc is None:
                return None
            sp = calculate_secondary_progression(
                natal_chart=natal_chart,
                target_dt=dt_utc,
                tz_name="UTC",
                days_per_progressed_day=days_per_progressed_day,
            )
            moon_lon = sp.planet("moon").longitude_deg
            actual_sep = (moon_lon - natal_lon) % 360.0
            return _shortest_angular_diff_deg(actual_sep, expected_sep_deg % 360.0)

        entry_res = verify_residual(orb_entry_utc, directed_angle - orb_deg)
        exact_res = verify_residual(exact_utc, directed_angle)
        exit_res = verify_residual(orb_exit_utc, directed_angle + orb_deg)

        events.append(
            (
                target_m,
                ProgressedMoonAspectEvent(
                    natal_body=natal_name,
                    aspect_name=aspect_name,
                    aspect_angle_deg=aspect_angle_deg,
                    directed_angle_deg=directed_angle,
                    orb_deg=orb_deg,
                    target_moon_longitude_deg=base_target_lon,
                    orb_entry_utc=orb_entry_utc,
                    exact_utc=exact_utc,
                    orb_exit_utc=orb_exit_utc,
                    exact_residual_deg=exact_res,
                    orb_entry_residual_deg=entry_res,
                    orb_exit_residual_deg=exit_res,
                ),
            )
        )

    events.sort(
        key=lambda item: (
            item[0],
            item[1].natal_body,
            item[1].directed_angle_deg,
        )
    )
    return [ev for _, ev in events]


def build_aspect_timeline(
    natal_chart: NatalChartResult,
    start_dt: datetime,
    end_dt: datetime,
    orb_deg: float = 0.5,
    tz_name: str = "Asia/Seoul",
    techniques: tuple[str, ...] = TIMELINE_TECHNIQUES,
    days_per_progressed_day: float = TROPICAL_YEAR_DAYS,
    naibod_arc_per_year_deg: float = NAIBOD_ARC_PER_YEAR_DEG,
    tolerance_deg: float = 1e-9,
) -> list[TimelineAspectEvent]:
    """Build a unified chronological aspect timeline across predictive techniques.

    Calls the existing individual aspect search functions:
      - ``find_solar_arc_natal_aspects(..., method="true")``
      - ``find_solar_arc_natal_aspects(..., method="naibod")``
      - ``find_secondary_progressed_moon_natal_aspects(...)``

    Preserves out-of-range actual boundaries (``orb_entry_utc``, ``exact_utc``,
    ``orb_exit_utc``) as ``None``, while clamping ``observed_start_utc`` and
    ``observed_end_utc`` to the queried UTC range ``[start_utc, end_utc]``.

    Args:
        natal_chart: Base ``NatalChartResult`` (DE440s).
        start_dt: Query window start (naive interpreted in ``tz_name``, or aware).
        end_dt: Query window end (naive interpreted in ``tz_name``, or aware).
        orb_deg: Aspect orb in degrees (default: ``0.5``).
        tz_name: IANA timezone name for naive ``start_dt``/``end_dt``.
        techniques: Subset/ordering of ``TIMELINE_TECHNIQUES`` to include.
        days_per_progressed_day: Elapsed days per 1 progressed day (default: ``365.2422``).
        naibod_arc_per_year_deg: Naibod mean arc per year (default: ``0.98564733``).
        tolerance_deg: Numerical solver tolerance in degrees (default: ``1e-9``).

    Returns:
        Chronologically sorted list of ``TimelineAspectEvent`` instances in UTC.
    """
    normalized_techniques: list[str] = []
    for tech in techniques:
        key = tech.strip().lower()
        if key not in TIMELINE_TECHNIQUES:
            raise ValueError(
                f"Unsupported timeline technique: {tech!r}. "
                f"Expected one of {TIMELINE_TECHNIQUES}."
            )
        if key not in normalized_techniques:
            normalized_techniques.append(key)

    _, start_utc = to_utc_datetime(start_dt, tz_name=tz_name)
    _, end_utc = to_utc_datetime(end_dt, tz_name=tz_name)
    if start_utc > end_utc:
        raise ValueError("start_dt must not be later than end_dt.")

    timeline: list[TimelineAspectEvent] = []

    if "true_solar_arc" in normalized_techniques:
        for ev in find_solar_arc_natal_aspects(
            natal_chart=natal_chart,
            start_dt=start_utc,
            end_dt=end_utc,
            orb_deg=orb_deg,
            tz_name="UTC",
            method="true",
            days_per_progressed_day=days_per_progressed_day,
            tolerance_deg=tolerance_deg,
        ):
            timeline.append(
                TimelineAspectEvent(
                    technique="true_solar_arc",
                    progressed_body=ev.progressed_body,
                    natal_body=ev.natal_body,
                    aspect_name=ev.aspect_name,
                    aspect_angle_deg=ev.aspect_angle_deg,
                    directed_angle_deg=ev.directed_angle_deg,
                    orb_deg=ev.orb_deg,
                    orb_entry_utc=ev.orb_entry_utc,
                    exact_utc=ev.exact_utc,
                    orb_exit_utc=ev.orb_exit_utc,
                    observed_start_utc=ev.orb_entry_utc if ev.orb_entry_utc is not None else start_utc,
                    observed_end_utc=ev.orb_exit_utc if ev.orb_exit_utc is not None else end_utc,
                    exact_residual_deg=ev.exact_residual_deg,
                )
            )

    if "naibod_solar_arc" in normalized_techniques:
        for ev in find_solar_arc_natal_aspects(
            natal_chart=natal_chart,
            start_dt=start_utc,
            end_dt=end_utc,
            orb_deg=orb_deg,
            tz_name="UTC",
            method="naibod",
            days_per_progressed_day=days_per_progressed_day,
            naibod_arc_per_year_deg=naibod_arc_per_year_deg,
            tolerance_deg=tolerance_deg,
        ):
            timeline.append(
                TimelineAspectEvent(
                    technique="naibod_solar_arc",
                    progressed_body=ev.progressed_body,
                    natal_body=ev.natal_body,
                    aspect_name=ev.aspect_name,
                    aspect_angle_deg=ev.aspect_angle_deg,
                    directed_angle_deg=ev.directed_angle_deg,
                    orb_deg=ev.orb_deg,
                    orb_entry_utc=ev.orb_entry_utc,
                    exact_utc=ev.exact_utc,
                    orb_exit_utc=ev.orb_exit_utc,
                    observed_start_utc=ev.orb_entry_utc if ev.orb_entry_utc is not None else start_utc,
                    observed_end_utc=ev.orb_exit_utc if ev.orb_exit_utc is not None else end_utc,
                    exact_residual_deg=ev.exact_residual_deg,
                )
            )

    if "secondary_progressed_moon" in normalized_techniques:
        for ev in find_secondary_progressed_moon_natal_aspects(
            natal_chart=natal_chart,
            start_dt=start_utc,
            end_dt=end_utc,
            orb_deg=orb_deg,
            tz_name="UTC",
            days_per_progressed_day=days_per_progressed_day,
            tolerance_deg=tolerance_deg,
        ):
            timeline.append(
                TimelineAspectEvent(
                    technique="secondary_progressed_moon",
                    progressed_body="moon",
                    natal_body=ev.natal_body,
                    aspect_name=ev.aspect_name,
                    aspect_angle_deg=ev.aspect_angle_deg,
                    directed_angle_deg=ev.directed_angle_deg,
                    orb_deg=ev.orb_deg,
                    orb_entry_utc=ev.orb_entry_utc,
                    exact_utc=ev.exact_utc,
                    orb_exit_utc=ev.orb_exit_utc,
                    observed_start_utc=ev.orb_entry_utc if ev.orb_entry_utc is not None else start_utc,
                    observed_end_utc=ev.orb_exit_utc if ev.orb_exit_utc is not None else end_utc,
                    exact_residual_deg=ev.exact_residual_deg,
                )
            )

    timeline.sort(
        key=lambda ev: (
            ev.observed_start_utc,
            ev.exact_utc if ev.exact_utc is not None else ev.observed_end_utc,
            ev.observed_end_utc,
            ev.technique,
            ev.progressed_body,
            ev.natal_body,
            ev.directed_angle_deg,
        )
    )
    return timeline


def _coerce_calendar_date(value: date | str, field_name: str) -> date:
    """Convert an ISO YYYY-MM-DD string or datetime.date (not datetime) to date."""
    if isinstance(value, datetime):
        raise TypeError(
            f"{field_name} must be a calendar date (datetime.date or 'YYYY-MM-DD'), not datetime."
        )
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return date.fromisoformat(value)
    raise TypeError(f"{field_name} must be a datetime.date or 'YYYY-MM-DD' string.")


def match_saju_period_with_timeline(
    topic: str,
    start_date: date | str,
    end_date: date | str,
    rationale: str,
    *,
    timeline: Sequence[TimelineAspectEvent] | None = None,
    natal_chart: NatalChartResult | None = None,
    orb_deg: float = 0.5,
    techniques: tuple[str, ...] = TIMELINE_TECHNIQUES,
    tz_name: str = "Asia/Seoul",
    days_per_progressed_day: float = TROPICAL_YEAR_DAYS,
    naibod_arc_per_year_deg: float = NAIBOD_ARC_PER_YEAR_DEG,
    tolerance_deg: float = 1e-9,
) -> SajuOverlapResult:
    """Match a Saju-supplied KST calendar date period against the unified aspect timeline.

    Interprets ``start_date`` and ``end_date`` as calendar dates in ``tz_name``
    (default ``"Asia/Seoul"``), including the entire ``end_date`` day via the
    half-open UTC interval ``[start_date 00:00:00 KST, (end_date + 1 day) 00:00:00 KST)``.

    Reuses an existing ``timeline`` from ``build_aspect_timeline()`` when provided,
    or builds one via ``build_aspect_timeline()`` from ``natal_chart``. Returns
    every astrology item whose orb overlaps the Saju period, even when the exact
    aspect is outside the overlap or ``None``.

    Args:
        topic: Topic label provided by the Saju program (e.g., ``"직업·환경 변화"``).
        start_date: Inclusive start calendar date in ``tz_name`` (``date`` or ``"YYYY-MM-DD"``).
        end_date: Inclusive end calendar date in ``tz_name`` (entire day included).
        rationale: Judgement rationale provided by the Saju program.
        timeline: Precomputed sequence of ``TimelineAspectEvent`` to reuse.
        natal_chart: Optional ``NatalChartResult`` used to call ``build_aspect_timeline()``
            if ``timeline`` is not supplied. Exactly one of ``timeline`` or ``natal_chart``
            must be provided.
        orb_deg: Aspect orb in degrees when building from ``natal_chart`` (default: ``0.5``).
        techniques: Techniques to include when building from ``natal_chart``.
        tz_name: IANA timezone name for ``start_date``/``end_date`` (default: ``"Asia/Seoul"``).
        days_per_progressed_day: Elapsed days per 1 progressed day (default: ``365.2422``).
        naibod_arc_per_year_deg: Naibod mean arc per year (default: ``0.98564733``).
        tolerance_deg: Numerical solver tolerance when building from ``natal_chart``.

    Returns:
        ``SajuOverlapResult`` containing the normalized UTC window and chronologically
        ordered ``SajuAstrologyOverlap`` items.
    """
    if (timeline is None) == (natal_chart is None):
        raise ValueError("Provide exactly one of 'timeline' or 'natal_chart'.")

    start_d = _coerce_calendar_date(start_date, "start_date")
    end_d = _coerce_calendar_date(end_date, "end_date")
    if start_d > end_d:
        raise ValueError("start_date must not be later than end_date.")

    tz = ZoneInfo(tz_name)
    window_start_utc = datetime(
        start_d.year, start_d.month, start_d.day, 0, 0, 0, tzinfo=tz
    ).astimezone(timezone.utc)
    next_day = end_d + timedelta(days=1)
    window_end_utc = datetime(
        next_day.year, next_day.month, next_day.day, 0, 0, 0, tzinfo=tz
    ).astimezone(timezone.utc)

    if timeline is not None:
        source_timeline: Sequence[TimelineAspectEvent] = timeline
    else:
        assert natal_chart is not None
        source_timeline = build_aspect_timeline(
            natal_chart=natal_chart,
            start_dt=window_start_utc,
            end_dt=window_end_utc,
            orb_deg=orb_deg,
            tz_name="UTC",
            techniques=techniques,
            days_per_progressed_day=days_per_progressed_day,
            naibod_arc_per_year_deg=naibod_arc_per_year_deg,
            tolerance_deg=tolerance_deg,
        )

    overlaps: list[SajuAstrologyOverlap] = []
    for ev in source_timeline:
        overlap_start = max(ev.observed_start_utc, window_start_utc)
        overlap_end = min(ev.observed_end_utc, window_end_utc)

        if ev.observed_start_utc == ev.observed_end_utc:
            has_overlap = window_start_utc <= ev.observed_start_utc < window_end_utc
        else:
            has_overlap = overlap_start < overlap_end

        if not has_overlap:
            continue

        exact_in_overlap = (
            ev.exact_utc is not None
            and overlap_start <= ev.exact_utc <= overlap_end
            and ev.exact_utc < window_end_utc
        )

        overlaps.append(
            SajuAstrologyOverlap(
                topic=topic,
                rationale=rationale,
                technique=ev.technique,
                progressed_body=ev.progressed_body,
                natal_body=ev.natal_body,
                aspect_name=ev.aspect_name,
                aspect_angle_deg=ev.aspect_angle_deg,
                directed_angle_deg=ev.directed_angle_deg,
                orb_deg=ev.orb_deg,
                overlap_start_utc=overlap_start,
                overlap_end_utc=overlap_end,
                exact_in_overlap=exact_in_overlap,
                exact_utc=ev.exact_utc,
                orb_entry_utc=ev.orb_entry_utc,
                orb_exit_utc=ev.orb_exit_utc,
            )
        )

    overlaps.sort(
        key=lambda ov: (
            ov.overlap_start_utc,
            ov.exact_utc if ov.exact_utc is not None else ov.overlap_end_utc,
            ov.overlap_end_utc,
            ov.technique,
            ov.progressed_body,
            ov.natal_body,
            ov.directed_angle_deg,
        )
    )

    return SajuOverlapResult(
        topic=topic,
        start_date=start_d,
        end_date=end_d,
        rationale=rationale,
        window_start_utc=window_start_utc,
        window_end_utc=window_end_utc,
        overlaps=tuple(overlaps),
    )


def _longitude_to_sign(longitude_deg: float) -> tuple[str, str, float]:
    """Convert tropical ecliptic longitude in [0, 360) to (sign_en, sign_ko, degree_in_sign)."""
    lon = _normalize_degrees(longitude_deg)
    sign_idx = int(lon // 30.0) % 12
    sign_en, sign_ko = ZODIAC_SIGNS[sign_idx]
    degree_in_sign = lon - sign_idx * 30.0
    return sign_en, sign_ko, degree_in_sign


def assign_placidus_house(longitude_deg: float, cusps: Sequence[float]) -> int:
    """Assign a tropical ecliptic longitude to Placidus house 1..12.

    A longitude exactly equal to cusp ``h`` is assigned to house ``h`` (the house
    started by that cusp). Handles houses spanning across the 360° -> 0° boundary.

    Args:
        longitude_deg: Ecliptic longitude in degrees.
        cusps: 12 counterclockwise house cusps ordered House 1..12.

    Returns:
        1-based Placidus house number (1..12).
    """
    if len(cusps) != 12:
        raise ValueError("cusps must contain exactly 12 longitudes (House 1..12).")

    lon = _normalize_degrees(longitude_deg)
    norm_cusps = tuple(_normalize_degrees(c) for c in cusps)

    # Exact cusp match always belongs to the house started by that cusp.
    for house_idx, start_cusp in enumerate(norm_cusps, start=1):
        if lon == start_cusp:
            return house_idx

    for house_idx in range(12):
        start_cusp = norm_cusps[house_idx]
        end_cusp = norm_cusps[(house_idx + 1) % 12]
        span = _normalize_degrees(end_cusp - start_cusp)
        offset = _normalize_degrees(lon - start_cusp)
        if span > 0.0 and 0.0 <= offset < span:
            return house_idx + 1

    raise ValueError(
        f"Could not assign longitude {longitude_deg}° to any house for cusps {norm_cusps}."
    )


def build_natal_reading_table(
    natal_chart: NatalChartResult,
    max_orb_deg: float = 3.0,
) -> NatalReadingTable:
    """Build a natal chart reading table from an existing ``NatalChartResult``.

    Reuses the precomputed planetary longitudes, ASC/MC, and Placidus house cusps:
      1. Assigns zodiac sign, degree within sign, and Placidus house (1..12) to each
         of the 10 natal planets.
      2. Finds major natal aspects (conjunction 0°, sextile 60°, square 90°,
         trine 120°, opposition 180°) across all unique pairs of the 10 planets
         and ASC/MC within ``max_orb_deg``. Each unordered pair is returned at most
         once, recording actual angular separation and deviation from exactness.

    Contains calculated placements and aspects only (no interpretive text).

    Args:
        natal_chart: Output of ``calculate_natal_chart()``.
        max_orb_deg: Maximum allowed orb in degrees (default: ``3.0``).

    Returns:
        ``NatalReadingTable`` with placements, angles, cusps, and aspects.
    """
    if max_orb_deg < 0.0:
        raise ValueError("max_orb_deg must be non-negative.")

    placements: list[NatalBodyPlacement] = []
    for planet in natal_chart.planets:
        sign_en, sign_ko, deg_in_sign = _longitude_to_sign(planet.longitude_deg)
        house_num = assign_placidus_house(planet.longitude_deg, natal_chart.cusps)
        placements.append(
            NatalBodyPlacement(
                name=planet.name,
                longitude_deg=planet.longitude_deg,
                sign=sign_en,
                sign_ko=sign_ko,
                degree_in_sign=deg_in_sign,
                house=house_num,
            )
        )

    angles: list[NatalAnglePlacement] = []
    for angle_name, angle_lon in (
        ("asc", natal_chart.asc_longitude_deg),
        ("mc", natal_chart.mc_longitude_deg),
    ):
        sign_en, sign_ko, deg_in_sign = _longitude_to_sign(angle_lon)
        angles.append(
            NatalAnglePlacement(
                name=angle_name,
                longitude_deg=angle_lon,
                sign=sign_en,
                sign_ko=sign_ko,
                degree_in_sign=deg_in_sign,
            )
        )

    points = _natal_chart_points(natal_chart)
    aspects: list[NatalAspect] = []
    for i in range(len(points)):
        name_a, lon_a = points[i]
        for j in range(i + 1, len(points)):
            name_b, lon_b = points[j]
            raw_diff = abs(lon_a - lon_b) % 360.0
            angular_distance = 360.0 - raw_diff if raw_diff > 180.0 else raw_diff

            best_match: tuple[float, str, float] | None = None
            for aspect_name, exact_angle, _ in MAJOR_ASPECTS:
                orb_dev = abs(angular_distance - exact_angle)
                if orb_dev <= max_orb_deg:
                    if best_match is None or orb_dev < best_match[0]:
                        best_match = (orb_dev, aspect_name, exact_angle)

            if best_match is not None:
                orb_dev, aspect_name, exact_angle = best_match
                aspects.append(
                    NatalAspect(
                        body_a=name_a,
                        body_b=name_b,
                        aspect_name=aspect_name,
                        aspect_angle_deg=exact_angle,
                        angular_distance_deg=angular_distance,
                        orb_deg=orb_dev,
                    )
                )

    aspects.sort(key=lambda asp: (asp.orb_deg, asp.body_a, asp.body_b))

    return NatalReadingTable(
        local_datetime=natal_chart.local_datetime,
        utc_datetime=natal_chart.utc_datetime,
        latitude_deg=natal_chart.latitude_deg,
        longitude_deg=natal_chart.longitude_deg,
        max_orb_deg=float(max_orb_deg),
        ephemeris_file=natal_chart.ephemeris_path.name,
        placements=tuple(placements),
        angles=tuple(angles),
        cusps=natal_chart.cusps,
        aspects=tuple(aspects),
    )


def extract_career_natal_evidence(
    reading_table: NatalReadingTable | None = None,
    *,
    natal_chart: NatalChartResult | None = None,
    max_orb_deg: float = 3.0,
    rulership_system: str = "traditional",
) -> CareerNatalEvidence:
    """Extract calculated natal chart evidence for career/vocation (10th house & MC).

    Reuses ``build_natal_reading_table()`` (either a precomputed ``reading_table``
    or built from ``natal_chart``) and its aspect orb setting:
      - MC longitude and zodiac sign
      - Planets located in the 10th Placidus house (may be empty)
      - 10th-house ruler determined dynamically from the 10th-house cusp sign
        using the ``"traditional"`` rulership system, plus its sign and house
      - Natal aspects involving MC and involving the 10th-house ruler, including
        each partner body's sign, longitude, and house placement (``None`` for angles)

    Contains calculated evidence only (no interpretive prose).

    Args:
        reading_table: Precomputed ``NatalReadingTable`` to reuse directly.
        natal_chart: Optional ``NatalChartResult`` used to invoke
            ``build_natal_reading_table()`` when ``reading_table`` is not provided.
            Exactly one of ``reading_table`` or ``natal_chart`` must be given.
        max_orb_deg: Orb passed to ``build_natal_reading_table()`` only when
            building from ``natal_chart`` (ignored when reusing ``reading_table``).
        rulership_system: Sign rulership system (currently ``"traditional"``).

    Returns:
        ``CareerNatalEvidence`` with structured evidence and JSON serialization.
    """
    if (reading_table is None) == (natal_chart is None):
        raise ValueError("Provide exactly one of 'reading_table' or 'natal_chart'.")

    system_key = rulership_system.strip().lower()
    if system_key != "traditional":
        raise ValueError(
            f"Unsupported rulership_system: {rulership_system!r}. Expected 'traditional'."
        )

    table = (
        reading_table
        if reading_table is not None
        else build_natal_reading_table(natal_chart=natal_chart, max_orb_deg=max_orb_deg)
    )

    mc_angle = next((a for a in table.angles if a.name == "mc"), None)
    if mc_angle is None:
        raise ValueError("reading_table does not contain an 'mc' angle.")

    cusp10_lon = table.cusps[9]
    cusp10_sign, cusp10_sign_ko, _ = _longitude_to_sign(cusp10_lon)
    ruler_name = TRADITIONAL_SIGN_RULERS[cusp10_sign]
    ruler_placement = table.placement(ruler_name)

    tenth_house_planets = tuple(p for p in table.placements if p.house == 10)

    # Lookup map for partner body sign/longitude/house metadata
    point_info: dict[str, tuple[str, str, float, int | None]] = {
        p.name: (p.sign, p.sign_ko, p.longitude_deg, p.house) for p in table.placements
    }
    for a in table.angles:
        point_info[a.name] = (a.sign, a.sign_ko, a.longitude_deg, None)

    def _collect_aspects_for(target: str) -> tuple[CareerAspectEvidence, ...]:
        matched: list[CareerAspectEvidence] = []
        for asp in table.aspects:
            if asp.body_a == target:
                other = asp.body_b
            elif asp.body_b == target:
                other = asp.body_a
            else:
                continue
            other_sign, other_sign_ko, other_lon, other_house = point_info[other]
            matched.append(
                CareerAspectEvidence(
                    target_point=target,
                    other_body=other,
                    other_body_sign=other_sign,
                    other_body_sign_ko=other_sign_ko,
                    other_body_longitude_deg=other_lon,
                    other_body_house=other_house,
                    aspect_name=asp.aspect_name,
                    aspect_angle_deg=asp.aspect_angle_deg,
                    angular_distance_deg=asp.angular_distance_deg,
                    orb_deg=asp.orb_deg,
                )
            )
        matched.sort(key=lambda item: (item.orb_deg, item.other_body, item.aspect_name))
        return tuple(matched)

    mc_aspects = _collect_aspects_for("mc")
    ruler_aspects = _collect_aspects_for(ruler_name)

    return CareerNatalEvidence(
        local_datetime=table.local_datetime,
        utc_datetime=table.utc_datetime,
        latitude_deg=table.latitude_deg,
        longitude_deg=table.longitude_deg,
        ephemeris_file=table.ephemeris_file,
        max_orb_deg=table.max_orb_deg,
        rulership_system=system_key,
        mc=mc_angle,
        tenth_house_cusp_longitude_deg=cusp10_lon,
        tenth_house_cusp_sign=cusp10_sign,
        tenth_house_cusp_sign_ko=cusp10_sign_ko,
        tenth_house_planets=tenth_house_planets,
        tenth_house_ruler=ruler_placement,
        mc_aspects=mc_aspects,
        tenth_house_ruler_aspects=ruler_aspects,
    )


def build_career_timing_table(
    career_evidence: CareerNatalEvidence,
    timeline: Sequence[TimelineAspectEvent],
) -> CareerTimingTable:
    """Build a career-related timing table by joining career natal evidence and a timeline.

    Selects every event from ``timeline`` whose ``natal_body`` is one of:
      - natal MC (reason: ``"MC"``)
      - a planet in the 10th Placidus house (reason: ``"10하우스 천체"``)
      - the traditional 10th-house ruler (reason: ``"10하우스 주인"``)

    When a single natal body satisfies multiple criteria (e.g., the 10th-house
    ruler is also placed in the 10th house), each matching timeline event appears
    once with all applicable reasons combined in ``selection_reasons``.
    Also builds side-by-side True vs Naibod Solar Arc comparisons for identical
    ``(progressed_body, natal_body, directed_angle_deg)`` contacts.

    Args:
        career_evidence: Output of ``extract_career_natal_evidence()``.
        timeline: Output of ``build_aspect_timeline()``.

    Returns:
        ``CareerTimingTable`` with chronologically ordered career timing events
        and True/Naibod side-by-side comparison pairs.
    """
    reason_map: dict[str, list[str]] = {}

    def _add_reason(body_name: str, reason: str) -> None:
        reasons = reason_map.setdefault(body_name, [])
        if reason not in reasons:
            reasons.append(reason)

    _add_reason("mc", "MC")
    for planet in career_evidence.tenth_house_planets:
        _add_reason(planet.name, "10하우스 천체")
    _add_reason(career_evidence.tenth_house_ruler.name, "10하우스 주인")

    target_bodies = tuple((body, tuple(reasons)) for body, reasons in reason_map.items())
    target_reason_tuples = dict(target_bodies)

    selected_events: list[CareerTimingEvent] = []
    for ev in timeline:
        if ev.natal_body not in target_reason_tuples:
            continue
        selected_events.append(
            CareerTimingEvent(
                technique=ev.technique,
                progressed_body=ev.progressed_body,
                natal_body=ev.natal_body,
                aspect_name=ev.aspect_name,
                aspect_angle_deg=ev.aspect_angle_deg,
                directed_angle_deg=ev.directed_angle_deg,
                orb_deg=ev.orb_deg,
                selection_reasons=target_reason_tuples[ev.natal_body],
                orb_entry_utc=ev.orb_entry_utc,
                exact_utc=ev.exact_utc,
                orb_exit_utc=ev.orb_exit_utc,
                observed_start_utc=ev.observed_start_utc,
                observed_end_utc=ev.observed_end_utc,
                exact_residual_deg=ev.exact_residual_deg,
            )
        )

    # Pair True Solar Arc and Naibod Solar Arc events for identical contacts
    true_sa_map: dict[tuple[str, str, float], CareerTimingEvent] = {}
    naibod_sa_map: dict[tuple[str, str, float], CareerTimingEvent] = {}
    for ev in selected_events:
        key = (ev.progressed_body, ev.natal_body, ev.directed_angle_deg)
        if ev.technique == "true_solar_arc":
            true_sa_map[key] = ev
        elif ev.technique == "naibod_solar_arc":
            naibod_sa_map[key] = ev

    sa_keys = sorted(
        set(true_sa_map) | set(naibod_sa_map),
        key=lambda k: (
            (true_sa_map.get(k) or naibod_sa_map[k]).observed_start_utc,
            k[0],
            k[1],
            k[2],
        ),
    )

    comparisons: list[CareerSolarArcComparison] = []
    for key in sa_keys:
        t_ev = true_sa_map.get(key)
        n_ev = naibod_sa_map.get(key)
        ref = t_ev if t_ev is not None else n_ev
        assert ref is not None
        exact_diff_days: float | None = None
        if (
            t_ev is not None
            and n_ev is not None
            and t_ev.exact_utc is not None
            and n_ev.exact_utc is not None
        ):
            exact_diff_days = (n_ev.exact_utc - t_ev.exact_utc).total_seconds() / 86400.0
        comparisons.append(
            CareerSolarArcComparison(
                progressed_body=ref.progressed_body,
                natal_body=ref.natal_body,
                aspect_name=ref.aspect_name,
                aspect_angle_deg=ref.aspect_angle_deg,
                directed_angle_deg=ref.directed_angle_deg,
                selection_reasons=ref.selection_reasons,
                true_event=t_ev,
                naibod_event=n_ev,
                exact_diff_days=exact_diff_days,
            )
        )

    return CareerTimingTable(
        career_evidence=career_evidence,
        target_bodies=target_bodies,
        events=tuple(selected_events),
        solar_arc_comparisons=tuple(comparisons),
    )


_DATETIME_WITH_TIME_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})?$"
)


def parse_birth_datetime_strict(
    birth_datetime_str: str | None,
    birth_tz_name: str,
    fold: int | None = None,
) -> datetime:
    """Parse a local birth datetime string strictly with DST ambiguity/gap checks.

    Rejects missing/empty strings and date-only strings without ``HH:MM``.
    For naive datetimes in ``birth_tz_name``, detects:
      - Ambiguous DST fall-back times (two distinct UTC instants) unless
        ``fold`` (0 or 1) or an explicit UTC offset is provided.
      - Non-existent DST spring-forward times (clock skipped forward).

    Returns:
        Timezone-aware ``datetime`` in ``ZoneInfo(birth_tz_name)``.
    """
    if birth_datetime_str is None or not birth_datetime_str.strip():
        raise MissingBirthTimeError(
            "출생일시(--birth-datetime)가 입력되지 않았습니다. "
            "MC·10하우스·Placidus 커스프 계산에는 출생시각(예: '2000-01-01 12:00')이 필요합니다."
        )

    raw = birth_datetime_str.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        raise MissingBirthTimeError(
            f"출생시각이 누락되었습니다(입력값: {raw!r}). "
            "날짜만으로는 MC와 10하우스를 계산할 수 없으므로 'YYYY-MM-DD HH:MM' 형식으로 시각까지 입력해 주세요."
        )
    if not _DATETIME_WITH_TIME_RE.match(raw):
        raise ValueError(
            f"올바른 출생일시 형식이 아닙니다(입력값: {raw!r}). "
            "'YYYY-MM-DD HH:MM' 또는 'YYYY-MM-DDTHH:MM:SS' 형식으로 입력해 주세요."
        )

    try:
        tz = ZoneInfo(birth_tz_name)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"알 수 없는 출생지 시간대입니다: {birth_tz_name!r}") from exc

    parsed = datetime.fromisoformat(raw)
    if parsed.tzinfo is not None:
        return parsed.astimezone(tz)

    dt_fold0 = parsed.replace(tzinfo=tz, fold=0)
    dt_fold1 = parsed.replace(tzinfo=tz, fold=1)
    utc0 = dt_fold0.astimezone(timezone.utc)
    utc1 = dt_fold1.astimezone(timezone.utc)

    # Check DST fall-back ambiguity (same wall clock occurs twice)
    if utc0 != utc1:
        if fold not in (0, 1):
            raise AmbiguousLocalTimeError(
                f"현지 출생일시 {raw!r} ({birth_tz_name})는 서머타임 해제(DST)로 두 순간으로 해석됩니다:\n"
                f"  - fold=0 (해제 전): {dt_fold0.isoformat()} (UTC {utc0.isoformat()})\n"
                f"  - fold=1 (해제 후): {dt_fold1.isoformat()} (UTC {utc1.isoformat()})\n"
                "정확한 출생 순간을 확인한 뒤 '--fold 0' 또는 '--fold 1'을 지정하거나 "
                "오프셋을 포함한 ISO 일시로 다시 입력해 주세요."
            )
        return dt_fold0 if fold == 0 else dt_fold1

    # Check DST spring-forward gap (wall clock never existed)
    if utc0.astimezone(tz).replace(tzinfo=None) != parsed:
        raise AmbiguousLocalTimeError(
            f"현지 출생일시 {raw!r} ({birth_tz_name})는 서머타임 시작(DST) 구간으로 존재하지 않는 시각입니다. "
            "현지 시각을 다시 확인해 주세요."
        )

    return dt_fold0


def generate_career_report(
    birth_datetime_str: str | None,
    latitude_deg: float,
    longitude_deg: float,
    birth_tz_name: str,
    start_date: date | str,
    end_date: date | str,
    query_tz_name: str = "Asia/Seoul",
    natal_orb_deg: float = 3.0,
    timing_orb_deg: float = 0.5,
    fold: int | None = None,
    ephemeris_file: str = NATAL_CHART_EPHEMERIS_FILE,
    ephemeris_dir: Path | str = DEFAULT_EPHEMERIS_DIR,
) -> CareerReportResult:
    """Generate a full career report by chaining the existing western_astrology pipeline.

    Calls in sequence:
      1. ``calculate_natal_chart()``
      2. ``extract_career_natal_evidence()`` (via ``build_natal_reading_table()``)
      3. ``build_aspect_timeline()``
      4. ``build_career_timing_table()``

    Args:
        birth_datetime_str: Local birth datetime with time (e.g. ``"2000-01-01 12:00"``).
        latitude_deg: Birthplace geographic latitude (North positive).
        longitude_deg: Birthplace geographic longitude (East positive).
        birth_tz_name: IANA timezone name for birthplace.
        start_date: Inclusive query start date in ``query_tz_name`` (``YYYY-MM-DD``).
        end_date: Inclusive query end date in ``query_tz_name`` (full day included).
        query_tz_name: IANA timezone name for query window & display (default: ``"Asia/Seoul"``).
        natal_orb_deg: Orb for natal chart aspects (default: ``3.0``).
        timing_orb_deg: Orb for timing aspect search (default: ``0.5``).
        fold: Optional ``0`` or ``1`` to disambiguate a DST fall-back birth time.
        ephemeris_file: JPL ephemeris file (default: ``"de440s.bsp"``).
        ephemeris_dir: Directory containing ephemeris files.

    Returns:
        ``CareerReportResult`` supporting structured inspection and JSON serialization.
    """
    birth_local_dt = parse_birth_datetime_strict(
        birth_datetime_str=birth_datetime_str,
        birth_tz_name=birth_tz_name,
        fold=fold,
    )

    try:
        query_tz = ZoneInfo(query_tz_name)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"알 수 없는 조회 기준 시간대입니다: {query_tz_name!r}") from exc

    start_d = _coerce_calendar_date(start_date, "start_date")
    end_d = _coerce_calendar_date(end_date, "end_date")
    if start_d > end_d:
        raise ValueError("조회 시작일(--start-date)은 종료일(--end-date)보다 늦을 수 없습니다.")

    query_start_utc = datetime(
        start_d.year, start_d.month, start_d.day, 0, 0, 0, tzinfo=query_tz
    ).astimezone(timezone.utc)
    next_day = end_d + timedelta(days=1)
    query_end_utc = datetime(
        next_day.year, next_day.month, next_day.day, 0, 0, 0, tzinfo=query_tz
    ).astimezone(timezone.utc)

    # 1. Natal chart
    natal_chart = calculate_natal_chart(
        local_dt=birth_local_dt,
        latitude_deg=latitude_deg,
        longitude_deg=longitude_deg,
        tz_name=birth_tz_name,
        ephemeris_file=ephemeris_file,
        ephemeris_dir=ephemeris_dir,
    )

    # 2. Career natal evidence (via build_natal_reading_table)
    reading_table = build_natal_reading_table(
        natal_chart=natal_chart,
        max_orb_deg=natal_orb_deg,
    )
    career_evidence = extract_career_natal_evidence(reading_table)

    # 3. Unified predictive timeline
    timeline = build_aspect_timeline(
        natal_chart=natal_chart,
        start_dt=query_start_utc,
        end_dt=query_end_utc,
        orb_deg=timing_orb_deg,
        tz_name="UTC",
    )

    # 4. Career timing table
    career_timing = build_career_timing_table(
        career_evidence=career_evidence,
        timeline=timeline,
    )

    return CareerReportResult(
        birth_tz_name=birth_tz_name,
        query_tz_name=query_tz_name,
        query_start_date=start_d,
        query_end_date=end_d,
        query_start_utc=query_start_utc,
        query_end_utc=query_end_utc,
        natal_orb_deg=float(natal_orb_deg),
        timing_orb_deg=float(timing_orb_deg),
        natal_chart=natal_chart,
        career_evidence=career_evidence,
        career_timing=career_timing,
    )


def _merge_utc_intervals(
    intervals: Sequence[tuple[datetime, datetime]],
) -> tuple[tuple[datetime, datetime], ...]:
    """Merge overlapping or adjacent UTC intervals [start, end)."""
    valid = [(s, e) for s, e in intervals if s < e]
    if not valid:
        return ()
    sorted_ivs = sorted(valid, key=lambda iv: (iv[0], iv[1]))
    merged: list[tuple[datetime, datetime]] = [sorted_ivs[0]]
    for start, end in sorted_ivs[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    return tuple(merged)


def _count_covered_local_dates(
    merged_utc_intervals: Sequence[tuple[datetime, datetime]],
    query_tz: ZoneInfo,
    start_date: date,
    end_date: date,
) -> int:
    """Count distinct local calendar dates in [start_date, end_date] overlapped by intervals.

    Uses half-open semantics [s_utc, e_utc): an interval ending at exact local
    midnight (00:00:00) of date D has zero overlap with date D and stops on D - 1.
    Multiple intervals overlapping the same calendar date are counted once.
    """
    date_spans: list[tuple[date, date]] = []
    for s_utc, e_utc in merged_utc_intervals:
        if s_utc >= e_utc:
            continue
        first_d = max(start_date, s_utc.astimezone(query_tz).date())
        last_d = min(
            end_date,
            (e_utc - timedelta(microseconds=1)).astimezone(query_tz).date(),
        )
        if first_d <= last_d:
            date_spans.append((first_d, last_d))

    if not date_spans:
        return 0

    date_spans.sort()
    merged_spans: list[tuple[date, date]] = [date_spans[0]]
    for ds, de in date_spans[1:]:
        ps, pe = merged_spans[-1]
        if ds <= pe + timedelta(days=1):
            merged_spans[-1] = (ps, max(pe, de))
        else:
            merged_spans.append((ds, de))
    return sum((de - ds).days + 1 for ds, de in merged_spans)


def _compute_technique_coverage(
    technique: str,
    events: Sequence[CareerTimingEvent],
    window_start_utc: datetime,
    window_end_utc: datetime,
    query_tz: ZoneInfo,
    start_date: date,
    end_date: date,
) -> TechniqueCoverageSummary:
    """Compute merged time-based and local-date-based coverage for one technique."""
    tech_events = [ev for ev in events if ev.technique == technique]
    clipped: list[tuple[datetime, datetime]] = []
    for ev in tech_events:
        s = max(ev.observed_start_utc, window_start_utc)
        e = min(ev.observed_end_utc, window_end_utc)
        if s < e:
            clipped.append((s, e))

    merged = _merge_utc_intervals(clipped)
    window_seconds = (window_end_utc - window_start_utc).total_seconds()
    covered_seconds = sum((e - s).total_seconds() for s, e in merged)
    coverage_percent = (
        (covered_seconds / window_seconds) * 100.0 if window_seconds > 0.0 else 0.0
    )

    total_local_days = (end_date - start_date).days + 1
    covered_local_days = _count_covered_local_dates(
        merged_utc_intervals=merged,
        query_tz=query_tz,
        start_date=start_date,
        end_date=end_date,
    )
    date_coverage_percent = (
        (covered_local_days / total_local_days) * 100.0 if total_local_days > 0 else 0.0
    )

    return TechniqueCoverageSummary(
        technique=technique,
        window_start_utc=window_start_utc,
        window_end_utc=window_end_utc,
        window_days=window_seconds / 86400.0,
        raw_event_count=len(clipped),
        merged_interval_count=len(merged),
        covered_days=covered_seconds / 86400.0,
        coverage_percent=coverage_percent,
        merged_intervals_utc=merged,
        covered_local_days=covered_local_days,
        total_local_days=total_local_days,
        date_coverage_percent=date_coverage_percent,
    )


def validate_career_events_against_report(
    report: CareerReportResult,
    event_dates: Sequence[date | str | tuple[str, date | str]] = (),
    control_periods: Sequence[
        tuple[date | str, date | str] | tuple[str, date | str, date | str]
    ] = (),
) -> CareerEventValidationResult:
    """Validate historical/virtual career event dates against a pre-generated CareerReportResult.

    Operates strictly on an already-generated ``report`` (produced from birth info
    and query range alone), evaluating each technique (``true_solar_arc``,
    ``naibod_solar_arc``, ``secondary_progressed_moon``):
      - Merges overlapping candidate intervals before computing coverage %.
      - Interprets each ``event_date`` as a full local calendar day in
        ``report.query_tz_name`` and checks overlap with candidate intervals.
      - Computes the calendar-day distance to the nearest in-range exact aspect
        (or ``None`` if no exact aspect exists in the report's query window).
      - Evaluates optional no-event ``control_periods`` under the exact same
        candidate-interval coverage rules (reusing ``report.career_timing`` when
        contained in ``report``'s query window, or computing with identical
        ``career_evidence`` and ``timing_orb_deg`` otherwise).

    Args:
        report: Pre-generated ``CareerReportResult``.
        event_dates: Sequence of dates (``date`` or ``"YYYY-MM-DD"``) or
            ``(label, date)`` pairs in ``report.query_tz_name``.
        control_periods: Sequence of ``(start_date, end_date)`` or
            ``(label, start_date, end_date)`` inclusive local date ranges in
            ``report.query_tz_name``.

    Returns:
        ``CareerEventValidationResult`` with per-technique coverage, per-event
        hit/distance evaluations, and control-period coverage comparisons.
    """
    query_tz = ZoneInfo(report.query_tz_name)

    query_coverage = tuple(
        _compute_technique_coverage(
            technique=tech,
            events=report.career_timing.events,
            window_start_utc=report.query_start_utc,
            window_end_utc=report.query_end_utc,
            query_tz=query_tz,
            start_date=report.query_start_date,
            end_date=report.query_end_date,
        )
        for tech in TIMELINE_TECHNIQUES
    )
    coverage_by_tech = {cov.technique: cov for cov in query_coverage}

    events_by_tech: dict[str, list[CareerTimingEvent]] = {
        tech: [ev for ev in report.career_timing.events if ev.technique == tech]
        for tech in TIMELINE_TECHNIQUES
    }

    event_checks: list[EventDateEvaluation] = []
    for raw_item in event_dates:
        if isinstance(raw_item, tuple):
            label, raw_date = raw_item
        else:
            raw_date = raw_item
            label = ""
        ev_date = _coerce_calendar_date(raw_date, "event_date")
        if ev_date < report.query_start_date or ev_date > report.query_end_date:
            raise ValueError(
                f"사건 날짜 {ev_date.isoformat()}가 리포트 조회 기간 "
                f"({report.query_start_date.isoformat()} ~ {report.query_end_date.isoformat()}) 밖입니다."
            )

        day_start_utc = datetime(
            ev_date.year, ev_date.month, ev_date.day, 0, 0, 0, tzinfo=query_tz
        ).astimezone(timezone.utc)
        next_day = ev_date + timedelta(days=1)
        day_end_utc = datetime(
            next_day.year, next_day.month, next_day.day, 0, 0, 0, tzinfo=query_tz
        ).astimezone(timezone.utc)
        day_mid_utc = day_start_utc + timedelta(hours=12)

        tech_checks: list[EventDateTechniqueCheck] = []
        for tech in TIMELINE_TECHNIQUES:
            tech_events = events_by_tech[tech]
            matching = tuple(
                ev
                for ev in tech_events
                if max(ev.observed_start_utc, day_start_utc)
                < min(ev.observed_end_utc, day_end_utc)
            )

            exact_candidates = [ev for ev in tech_events if ev.exact_utc is not None]
            nearest_ev: CareerTimingEvent | None = None
            nearest_exact_utc: datetime | None = None
            nearest_dist_days: int | None = None
            nearest_signed_days: int | None = None

            if exact_candidates:
                nearest_ev = min(
                    exact_candidates,
                    key=lambda ev: (
                        abs((ev.exact_utc.astimezone(query_tz).date() - ev_date).days),
                        abs((ev.exact_utc - day_mid_utc).total_seconds()),
                    ),
                )
                assert nearest_ev.exact_utc is not None
                nearest_exact_utc = nearest_ev.exact_utc
                nearest_signed_days = (
                    nearest_exact_utc.astimezone(query_tz).date() - ev_date
                ).days
                nearest_dist_days = abs(nearest_signed_days)

            cov_summary = coverage_by_tech[tech]
            tech_checks.append(
                EventDateTechniqueCheck(
                    technique=tech,
                    event_date=ev_date,
                    included=len(matching) > 0,
                    matching_event_count=len(matching),
                    matching_events=matching,
                    nearest_exact_utc=nearest_exact_utc,
                    nearest_exact_distance_days=nearest_dist_days,
                    nearest_exact_signed_days=nearest_signed_days,
                    nearest_exact_event=nearest_ev,
                    coverage_percent=cov_summary.coverage_percent,
                    covered_local_days=cov_summary.covered_local_days,
                    total_local_days=cov_summary.total_local_days,
                    date_coverage_percent=cov_summary.date_coverage_percent,
                )
            )

        event_checks.append(
            EventDateEvaluation(
                event_date=ev_date,
                label=label or ev_date.isoformat(),
                by_technique=tuple(tech_checks),
            )
        )

    control_results: list[ControlPeriodCoverage] = []
    for raw_ctrl in control_periods:
        if len(raw_ctrl) == 3:
            ctrl_label, raw_s, raw_e = raw_ctrl
        elif len(raw_ctrl) == 2:
            raw_s, raw_e = raw_ctrl
            ctrl_label = ""
        else:
            raise ValueError("control_periods entries must be (start, end) or (label, start, end).")

        ctrl_s = _coerce_calendar_date(raw_s, "control_start_date")
        ctrl_e = _coerce_calendar_date(raw_e, "control_end_date")
        if ctrl_s > ctrl_e:
            raise ValueError("비교 기간의 시작일은 종료일보다 늦을 수 없습니다.")

        ctrl_start_utc = datetime(
            ctrl_s.year, ctrl_s.month, ctrl_s.day, 0, 0, 0, tzinfo=query_tz
        ).astimezone(timezone.utc)
        ctrl_next = ctrl_e + timedelta(days=1)
        ctrl_end_utc = datetime(
            ctrl_next.year, ctrl_next.month, ctrl_next.day, 0, 0, 0, tzinfo=query_tz
        ).astimezone(timezone.utc)

        if ctrl_start_utc >= report.query_start_utc and ctrl_end_utc <= report.query_end_utc:
            ctrl_events = report.career_timing.events
        else:
            ctrl_timeline = build_aspect_timeline(
                natal_chart=report.natal_chart,
                start_dt=ctrl_start_utc,
                end_dt=ctrl_end_utc,
                orb_deg=report.timing_orb_deg,
                tz_name="UTC",
            )
            ctrl_events = build_career_timing_table(
                career_evidence=report.career_evidence,
                timeline=ctrl_timeline,
            ).events

        ctrl_cov = tuple(
            _compute_technique_coverage(
                technique=tech,
                events=ctrl_events,
                window_start_utc=ctrl_start_utc,
                window_end_utc=ctrl_end_utc,
                query_tz=query_tz,
                start_date=ctrl_s,
                end_date=ctrl_e,
            )
            for tech in TIMELINE_TECHNIQUES
        )
        control_results.append(
            ControlPeriodCoverage(
                start_date=ctrl_s,
                end_date=ctrl_e,
                label=ctrl_label or f"{ctrl_s.isoformat()} ~ {ctrl_e.isoformat()}",
                window_start_utc=ctrl_start_utc,
                window_end_utc=ctrl_end_utc,
                by_technique=ctrl_cov,
            )
        )

    return CareerEventValidationResult(
        report=report,
        query_coverage=query_coverage,
        event_checks=tuple(event_checks),
        control_periods=tuple(control_results),
    )
