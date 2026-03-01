import random
import datetime

from control_logic import decide_outputs
from models import insert_measurement, insert_measurement_at


def simulate():
    """
    Luo yhden mittauspisteen "nyt" ajalle ja tallentaa sen tietokantaan.
    """
    temperature = round(random.uniform(18.0, 26.5), 1)
    humidity = round(random.uniform(25.0, 70.0), 1)
    co2 = int(random.uniform(420, 1600))

    ventilation, heating = decide_outputs(temperature, humidity, co2)

    insert_measurement(temperature, humidity, co2, ventilation, heating)

    print(
        f"[CTRL] Ventilation={ventilation} Heating={heating} "
        f"(T={temperature}C RH={humidity}% CO2={co2}ppm)"
    )
    return {
        "temperature": temperature,
        "humidity": humidity,
        "co2": co2,
        "ventilation": ventilation,
        "heating": heating,
    }


def backfill(days: int = 365, step_minutes: int = 10):
    """
    Luo historiadataa menneisyyteen ja tallentaa tietokantaan aikaleiman kanssa.

    - days: montako päivää taaksepäin generoidaan
    - step_minutes: mittausväli minuuteissa (10 min => 144 pistettä/päivä)
    """
    now = datetime.datetime.now().replace(second=0, microsecond=0)
    start = now - datetime.timedelta(days=days)

    # lähtötaso (järkevät sisäilman arvot)
    t = 21.0
    h = 45.0
    c = 650

    inserted = 0
    ts = start

    while ts <= now:
        # kevyt random-walk: arvot muuttuu pikkuhiljaa
        t += random.uniform(-0.15, 0.15)
        h += random.uniform(-0.40, 0.40)
        c += int(random.uniform(-15, 15))

        # rajoitetaan järkeviin arvoihin
        t = max(17.0, min(27.0, t))
        h = max(20.0, min(75.0, h))
        c = max(380, min(1800, c))

        temperature = round(t, 1)
        humidity = round(h, 1)
        co2 = int(c)

        ventilation, heating = decide_outputs(temperature, humidity, co2)

        insert_measurement_at(
            ts.isoformat(timespec="seconds"),
            temperature,
            humidity,
            co2,
            ventilation,
            heating,
        )
        inserted += 1
        ts += datetime.timedelta(minutes=step_minutes)

    print(f"[BACKFILL] inserted {inserted} rows ({days} days, step {step_minutes} min)")
    return {"inserted": inserted, "days": days, "step_minutes": step_minutes}
