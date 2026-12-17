"""Runnable example for True Solar Arc directions (Seoul natal chart, birth + 2026-2029 monthly)."""

from __future__ import annotations

from datetime import datetime

from ecliptic_calculator import (
    TROPICAL_YEAR_DAYS,
    calculate_natal_chart,
    calculate_true_solar_arc,
)

SEOUL_LATITUDE_DEG = 37.5665
SEOUL_LONGITUDE_DEG = 126.9780


def main() -> None:
    natal_dt = datetime(2000, 1, 1, 12, 0, 0)
    natal_chart = calculate_natal_chart(
        local_dt=natal_dt,
        latitude_deg=SEOUL_LATITUDE_DEG,
        longitude_deg=SEOUL_LONGITUDE_DEG,
        tz_name="Asia/Seoul",
    )

    print("=== True Solar Arc Directions (Skyfield + JPL DE440s) ===")
    print(f"Natal (Asia/Seoul) : {natal_chart.local_datetime.isoformat()}")
    print(f"Natal (UTC)        : {natal_chart.utc_datetime.isoformat()}")
    print(f"Conversion rule    : 1 progressed day per {TROPICAL_YEAR_DAYS} elapsed days")
    print(f"Ephemeris          : {natal_chart.ephemeris_path}")
    print()

    query_dates = [natal_dt] + [
        datetime(year, month, 1, 12, 0, 0)
        for year in range(2026, 2030)
        for month in range(1, 13)
    ]

    print(
        f"{'Query (Asia/Seoul)':25s} | {'Progressed (UTC)':32s} | "
        f"{'Solar Arc':>10s} | {'SA Sun':>10s} | {'SA Moon':>10s} | "
        f"{'SA Mars':>10s} | {'SA ASC':>10s} | {'SA MC':>10s}"
    )
    print("-" * 138)
    for dt in query_dates:
        sa = calculate_true_solar_arc(natal_chart, dt, tz_name="Asia/Seoul")
        print(
            f"{sa.target_local_datetime.isoformat():25s} | "
            f"{sa.progressed_utc_datetime.isoformat():32s} | "
            f"{sa.solar_arc_deg:9.6f}° | "
            f"{sa.planet('sun').progressed_longitude_deg:9.6f}° | "
            f"{sa.planet('moon').progressed_longitude_deg:9.6f}° | "
            f"{sa.planet('mars').progressed_longitude_deg:9.6f}° | "
            f"{sa.asc.progressed_longitude_deg:9.6f}° | "
            f"{sa.mc.progressed_longitude_deg:9.6f}°"
        )

    # Print full 10 planets + ASC/MC detail for 2026-01-01 and 2029-12-01
    for sample_dt in (datetime(2026, 1, 1, 12, 0, 0), datetime(2029, 12, 1, 12, 0, 0)):
        sa = calculate_true_solar_arc(natal_chart, sample_dt, tz_name="Asia/Seoul")
        print()
        print(
            f"=== Detail for {sa.target_local_datetime.isoformat()} "
            f"(Progressed UTC: {sa.progressed_utc_datetime.isoformat()}, "
            f"Solar Arc: {sa.solar_arc_deg:.6f}°) ==="
        )
        for p in sa.planets:
            print(
                f"  {p.name.capitalize():8s}: natal {p.natal_longitude_deg:10.6f}° -> "
                f"SA {p.progressed_longitude_deg:10.6f}°"
            )
        print(
            f"  {'ASC':8s}: natal {sa.asc.natal_longitude_deg:10.6f}° -> "
            f"SA {sa.asc.progressed_longitude_deg:10.6f}°"
        )
        print(
            f"  {'MC':8s}: natal {sa.mc.natal_longitude_deg:10.6f}° -> "
            f"SA {sa.mc.progressed_longitude_deg:10.6f}°"
        )


if __name__ == "__main__":
    main()
