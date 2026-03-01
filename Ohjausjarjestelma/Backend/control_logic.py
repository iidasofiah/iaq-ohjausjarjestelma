def decide_outputs(temperature: float, humidity: float, co2: int):
    """
    Demo logic:
    - Ventilation ON if CO2 >= 1000 OR humidity >= 65
    - Heating ON if temperature <= 20
    """
    ventilation = 1 if (co2 >= 1000 or humidity >= 65.0) else 0
    heating = 1 if (temperature <= 20.0) else 0
    return ventilation, heating
