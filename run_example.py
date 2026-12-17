"""Runnable example for full tropical natal chart (10 planets, ASC/MC, Placidus houses)."""

from __future__ import annotations

from datetime import datetime

from ecliptic_calculator import (
    calculate_asc_mc,
    calculate_natal_chart,
    calculate_placidus_houses,
    calculate_sun_moon_ecliptic_longitudes,
)

SEOUL_LATITUDE_DEG = 37.5665
SEOUL_LONGITUDE_DEG = 126.9780

ZODIAC_SIGNS = (
    "Aries",
    "Taurus",
    "Gemini",
    "Cancer",
    "Leo",
    "Virgo",
    "Libra",
    "Scorpio",
    "Sagittarius",
    "Capricorn",
    "Aquarius",
    "Pisces",
)


def format_dms(degrees: float) -> str:
    """Format decimal degrees into degrees, arcminutes, and arcseconds."""
    total_seconds = degrees * 3600.0
    d = int(total_seconds // 3600)
    rem = total_seconds - d * 3600
    m = int(rem // 60)
    s = rem - m * 60
    return f"{d}° {m:02d}' {s:05.2f}\""


def format_zodiac(degrees: float) -> str:
    """Format tropical ecliptic longitude as sign + degree within sign."""
    sign_idx = int(degrees // 30.0) % 12
    deg_in_sign = degrees - sign_idx * 30.0
    return f"{ZODIAC_SIGNS[sign_idx]:11s} {format_dms(deg_in_sign)}"


def format_hms(hours: float) -> str:
    """Format decimal hours into HHh MMm SS.sss."""
    total_seconds = hours * 3600.0
    h = int(total_seconds // 3600)
    rem = total_seconds - h * 3600
    m = int(rem // 60)
    s = rem - m * 60
    return f"{h:02d}h {m:02d}m {s:06.3f}s"


def main() -> None:
    target_local_dt = datetime(2000, 1, 1, 12, 0, 0)

    # Full natal chart using JPL DE440s
    chart = calculate_natal_chart(
        local_dt=target_local_dt,
        latitude_deg=SEOUL_LATITUDE_DEG,
        longitude_deg=SEOUL_LONGITUDE_DEG,
        tz_name="Asia/Seoul",
    )

    # Verify legacy functions remain compatible
    legacy_sun_moon = calculate_sun_moon_ecliptic_longitudes(
        local_dt=target_local_dt,
        tz_name="Asia/Seoul",
    )
    legacy_asc_mc = calculate_asc_mc(
        utc_dt=chart.utc_datetime,
        latitude_deg=SEOUL_LATITUDE_DEG,
        longitude_deg=SEOUL_LONGITUDE_DEG,
    )
    legacy_placidus = calculate_placidus_houses(
        utc_dt=chart.utc_datetime,
        latitude_deg=SEOUL_LATITUDE_DEG,
        longitude_deg=SEOUL_LONGITUDE_DEG,
    )

    print("=== Natal Chart: Seoul Example ===")
    print(f"Local time (Asia/Seoul) : {chart.local_datetime.isoformat()}")
    print(f"UTC time                : {chart.utc_datetime.isoformat()}")
    print(
        f"Observer (Seoul)        : {chart.latitude_deg:.4f}°N, "
        f"{chart.longitude_deg:.4f}°E"
    )
    print(f"Ephemeris file          : {chart.ephemeris_path}")
    print(
        f"Local Apparent ST (LAST): {format_hms(chart.local_apparent_sidereal_time_hours)} "
        f"({chart.local_apparent_sidereal_time_hours:.6f} h, ARMC {chart.armc_deg:.6f}°)"
    )
    print(f"True obliquity          : {chart.true_obliquity_deg:.6f}°")

    print()
    print("=== 10 Planets (Geocentric Apparent Tropical Ecliptic of Date, DE440s) ===")
    for p in chart.planets:
        print(
            f"{p.name.capitalize():8s} [{p.ephemeris_target:18s} / NAIF {p.naif_id:3d}]: "
            f"{p.longitude_deg:10.6f}° ({format_dms(p.longitude_deg):>13s} | {format_zodiac(p.longitude_deg)})"
        )

    print()
    print("=== Angles (Tropical, True Ecliptic of Date) ===")
    print(
        f"ASC (Ascendant)         : {chart.asc_longitude_deg:10.6f}° "
        f"({format_dms(chart.asc_longitude_deg)} | {format_zodiac(chart.asc_longitude_deg)})"
    )
    print(
        f"MC  (Midheaven)         : {chart.mc_longitude_deg:10.6f}° "
        f"({format_dms(chart.mc_longitude_deg)} | {format_zodiac(chart.mc_longitude_deg)})"
    )

    print()
    print("=== Placidus House Cusps (Houses 1..12) ===")
    for house_num, cusp_deg in enumerate(chart.cusps, start=1):
        print(
            f"House {house_num:2d}                : {cusp_deg:10.6f}° "
            f"({format_dms(cusp_deg):>13s} | {format_zodiac(cusp_deg)})"
        )

    print()
    print("=== Legacy API Compatibility Check ===")
    print(
        f"DE421 vs DE440s |Sun|   : "
        f"{abs(legacy_sun_moon.sun_longitude_deg - chart.planet('sun').longitude_deg) * 3600:.6f}\""
    )
    print(
        f"DE421 vs DE440s |Moon|  : "
        f"{abs(legacy_sun_moon.moon_longitude_deg - chart.planet('moon').longitude_deg) * 3600:.6f}\""
    )
    print(f"|ASC legacy - chart|    : {abs(legacy_asc_mc.asc_longitude_deg - chart.asc_longitude_deg):.12f}°")
    print(f"|MC  legacy - chart|    : {abs(legacy_asc_mc.mc_longitude_deg - chart.mc_longitude_deg):.12f}°")
    max_cusp_diff = max(abs(a - b) for a, b in zip(legacy_placidus.cusps, chart.cusps, strict=True))
    print(f"Max |Placidus diff|     : {max_cusp_diff:.12f}°")


if __name__ == "__main__":
    main()
