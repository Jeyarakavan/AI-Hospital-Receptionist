"""National Early Warning Score 2 (Royal College of Physicians, 2017, Chart 1) and the
WHO/ICRC/MSF Interagency Integrated Triage Tool high-risk vital signs for age 12 and over.

These support clinical judgement. They do not replace it."""

NEWS2_MIN_AGE = 16
IITT_MIN_AGE = 12


def _band(value, bands):
    for limit, score in bands:
        if value <= limit:
            return score
    return bands[-1][1]


INF = float("inf")
RESP = [(8, 3), (11, 1), (20, 0), (24, 2), (INF, 3)]
SPO2_1 = [(91, 3), (93, 2), (95, 1), (INF, 0)]
SYSTOLIC = [(90, 3), (100, 2), (110, 1), (219, 0), (INF, 3)]
PULSE = [(40, 3), (50, 1), (90, 0), (110, 1), (130, 2), (INF, 3)]
TEMP = [(35.0, 3), (36.0, 1), (38.0, 0), (39.0, 1), (INF, 2)]


def _spo2_scale_2(spo2, on_oxygen):
    if spo2 <= 83:
        return 3
    if spo2 <= 85:
        return 2
    if spo2 <= 87:
        return 1
    if spo2 <= 92 or not on_oxygen:
        return 0
    return 1 if spo2 <= 94 else 2 if spo2 <= 96 else 3


def news2(*, age, pregnant, respiratory_rate, spo2, on_oxygen, systolic, pulse, consciousness,
          temperature, spo2_scale_2=False):
    """Return (score, risk), or (None, "") when it does not apply or a reading is missing."""
    readings = (respiratory_rate, spo2, systolic, pulse, temperature)
    if age is None or age < NEWS2_MIN_AGE or pregnant or not consciousness or any(r is None for r in readings):
        return None, ""
    parts = [
        _band(respiratory_rate, RESP),
        _spo2_scale_2(spo2, on_oxygen) if spo2_scale_2 else _band(spo2, SPO2_1),
        2 if on_oxygen else 0,
        _band(systolic, SYSTOLIC),
        _band(pulse, PULSE),
        0 if consciousness == "A" else 3,
        _band(float(temperature), TEMP),
    ]
    total = sum(parts)
    if total >= 7:
        return total, "high"
    if total >= 5:
        return total, "medium"
    return total, "low_medium" if 3 in parts else "low"


def high_risk_signs(*, age, pulse, respiratory_rate, temperature, spo2, consciousness):
    """Signs that mean a yellow or green patient needs up-triage or a clinician's review."""
    if age is not None and age < IITT_MIN_AGE:
        return []
    signs = []
    if pulse is not None and (pulse < 60 or pulse > 130):
        signs.append(f"Pulse {pulse}")
    if respiratory_rate is not None and (respiratory_rate < 10 or respiratory_rate > 30):
        signs.append(f"Breathing rate {respiratory_rate}")
    if temperature is not None and (temperature < 36 or temperature > 39):
        signs.append(f"Temperature {temperature} °C")
    if spo2 is not None and spo2 < 92:
        signs.append(f"Oxygen saturation {spo2}%")
    if consciousness and consciousness != "A":
        signs.append("Not fully alert")
    return signs
