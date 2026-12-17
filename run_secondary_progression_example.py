"""Runnable example for Secondary Progression 10 planetary longitudes (Seoul, birth + 2026-2029 monthly)."""

from __future__ import annotations

from datetime import datetime

from ecliptic_calculator import (
    TROPICAL_YEAR_DAYS,
    calculate_natal_chart,
    calculate_secondary_progression,
    calculate_true_solar_arc,
)

SEOUL_LATITUDE_DEG = 37.5665
SEOUL_LONGITUDE_DEG = 126.9780


def shortest_angular_diff_deg(a_deg: float, b_deg: float) -> float:
    return ((a_deg - b_deg + 180.0) % 360.0) - 180.0


def main() -> None:
    natal_dt = datetime(2000, 1, 1, 12, 0, 0)
    natal_chart = calculate_natal_chart(
        local_dt=natal_dt,
        latitude_deg=SEOUL_LATITUDE_DEG,
        longitude_deg=SEOUL_LONGITUDE_DEG,
        tz_name="Asia/Seoul",
    )

    query_dates = [natal_dt] + [
        datetime(year, month, 1, 12, 0, 0)
        for year in range(2026, 2030)
        for month in range(1, 13)
    ]

    print("=== Secondary Progression (10 Planets, Skyfield + JPL DE440s) ===")
    print(f"Natal (Asia/Seoul) : {natal_chart.local_datetime.isoformat()}")
    print(f"Natal (UTC)        : {natal_chart.utc_datetime.isoformat()}")
    print(f"Conversion rule    : 1 progressed day per {TROPICAL_YEAR_DAYS} elapsed days")
    print(f"Ephemeris          : {natal_chart.ephemeris_path}")
    print()

    header = (
        f"{'Query (Asia/Seoul)':25s} | {'Progressed (UTC)':32s} | "
        f"{'SP Sun':>10s} | {'SA Sun':>10s} | {'|Sun Diff|':>10s} | "
        f"{'SP Moon':>10s} | {'SA Moon':>10s} | {'SP Mercury':>10s} | {'SP Venus':>10s}"
    )
    print(header)
    print("-" * len(header))

    max_sun_diff_deg = 0.0
    for dt in query_dates:
        sp = calculate_secondary_progression(natal_chart, dt, tz_name="Asia/Seoul")
        sa = calculate_true_solar_arc(natal_chart, dt, tz_name="Asia/Seoul")
        sun_diff = abs(
            shortest_angular_diff_deg(
                sp.planet("sun").longitude_deg,
                sa.planet("sun").progressed_longitude_deg,
            )
        )
        max_sun_diff_deg = max(max_sun_diff_deg, sun_diff)
        print(
            f"{sp.target_local_datetime.isoformat():25s} | "
            f"{sp.progressed_utc_datetime.isoformat():32s} | "
            f"{sp.planet('sun').longitude_deg:9.6f}° | "
            f"{sa.planet('sun').progressed_longitude_deg:9.6f}° | "
            f"{sun_diff:9.2e}° | "
            f"{sp.planet('moon').longitude_deg:9.6f}° | "
            f"{sa.planet('moon').progressed_longitude_deg:9.6f}° | "
            f"{sp.planet('mercury').longitude_deg:9.6f}° | "
            f"{sp.planet('venus').longitude_deg:9.6f}°"
        )

    print()
    print(f"Max |SP Sun - True SA Sun| across all {len(query_dates)} dates: {max_sun_diff_deg:.3e}°")

    for sample_dt in (natal_dt, datetime(2026, 1, 1, 12, 0, 0), datetime(2029, 12, 1, 12, 0, 0)):
        sp = calculate_secondary_progression(natal_chart, sample_dt, tz_name="Asia/Seoul")
        sa = calculate_true_solar_arc(natal_chart, sample_dt, tz_name="Asia/Seoul")
        print()
        print(
            f"=== 10 Planets Detail: {sp.target_local_datetime.isoformat()} "
            f"(Progressed UTC: {sp.progressed_utc_datetime.isoformat()}) ==="
        )
        print(f"  {'Body':8s} | {'Natal':>11s} | {'SP (DE440s)':>11s} | {'True SA':>11s}")
        print("  " + "-" * 50)
        for p in sp.planets:
            natal_lon = natal_chart.planet(p.name).longitude_deg
            sa_lon = sa.planet(p.name).progressed_longitude_deg
            print(
                f"  {p.name.capitalize():8s} | {natal_lon:10.6f}° | "
                f"{p.longitude_deg:10.6f}° | {sa_lon:10.6f}°"
            )


if __name__ == "__main__":
    main()
