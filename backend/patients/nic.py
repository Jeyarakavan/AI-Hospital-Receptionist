"""Sri Lankan National Identity Card (NIC) numbers: the unique key of a patient.

Old cards: YY DDD SSSS + V or X. New cards: YYYY DDD SSSSS. DDD is the day of the year, plus 500 for women,
and always counts February as 29 days. The Department for Registration of Persons turns an old number into a new
one by adding 19 in front and a 0 before the last four digits. We store that 12-digit form as the key, so the
same person's old and new card open one record.

There is no published check digit, so a number that reads correctly here may still not exist. Look at the card.
For another country, replace `parse`.
"""
import re
from datetime import date, timedelta
from typing import NamedTuple

CARD_AGE = 16  # Below this age we ask for a parent or guardian instead.


class Nic(NamedTuple):
    key: str
    born: date | None
    sex: str


def clean(value):
    return re.sub(r"[\s-]", "", value or "").upper()


def parse(value):
    """Return the key, birth date and sex in a NIC number, or raise ValueError with words for the user."""
    number = clean(value)
    if re.fullmatch(r"[0-9]{9}[VX]", number):
        key = f"19{number[:5]}0{number[5:9]}"
    elif re.fullmatch(r"[0-9]{12}", number):
        key = number
    else:
        raise ValueError("A NIC number has 12 digits, or 9 digits and the letter V or X.")
    year, day = int(key[:4]), int(key[4:7])
    sex, day = ("female", day - 500) if day > 500 else ("male", day)
    if not (1900 <= year <= date.today().year and 1 <= day <= 366):
        raise ValueError("This NIC number is not possible. Check each digit against the card.")
    leap = date(2000, 1, 1) + timedelta(days=day - 1)  # 2000 is a leap year, like the NIC calendar.
    try:
        born = leap.replace(year=year)
    except ValueError:  # 29 February in a year that has none.
        born = None
    if born and born > date.today():
        raise ValueError("This NIC number gives a birth date in the future. Check each digit against the card.")
    return Nic(key, born, sex)


def key_of(value):
    """The key for searching, or an empty string when the text is not a NIC number."""
    try:
        return parse(value).key
    except ValueError:
        return ""
