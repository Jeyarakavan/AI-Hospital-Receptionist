"""Personal Health Number, following Sri Lanka's National Digital Health Guidelines (v2, section 7.1):
4-character point of issue + 6 random characters + 1 check digit."""
import secrets

ALPHABET = "2346789BCDFGHJKMPQRTVWXY"  # no characters that are easily misread


def check_digit(body):
    """Regenstrief modified Luhn check digit for alphanumeric identifiers."""
    total = 0
    for i, char in enumerate(reversed(body.upper())):
        value = ord(char) - 48
        total += value * 2 - (value // 5) * 9 if i % 2 == 0 else value
    return str((10 - (abs(total) + 10) % 10) % 10)


def generate(poi):
    body = poi.upper() + "".join(secrets.choice(ALPHABET) for _ in range(6))
    return body + check_digit(body)


def normalise(value):
    return "".join(c for c in (value or "").upper() if c.isalnum())


def is_valid(value):
    value = normalise(value)
    return len(value) == 11 and check_digit(value[:-1]) == value[-1]
