"""Read and write cookie amounts the way the game shows them."""

import math
import re

NAMES = ["", "thousand", "million", "billion", "trillion", "quadrillion", "quintillion", "sextillion",
         "septillion", "octillion", "nonillion"]
NAMES += [first + last
          for last in ("decillion", "vigintillion", "trigintillion", "quadragintillion", "quinquagintillion",
                       "sexagintillion", "septuagintillion", "octogintillion", "nonagintillion")
          for first in ("", "un", "duo", "tre", "quattuor", "quin", "sex", "septen", "octo", "novem")]


def parse_cookies(text):
    """Turn '7,919 cookies' or '1.234 million cookies' into a number, or None."""
    found = re.match(r"\s*([\d,]+(?:\.\d+)?)\s*([a-z]+)?", text, re.IGNORECASE)
    if not found:
        return None
    word = (found[2] or "").lower()
    if word in ("cookie", "cookies"):
        word = ""
    if word not in NAMES:
        return None
    return float(found[1].replace(",", "")) * 1000 ** NAMES.index(word)


def short(amount):
    """Turn a number into '7,919' or '1.23 million'."""
    if amount is None or math.isnan(amount):
        return "?"
    if math.isinf(amount):
        return "endless"
    if amount < 1_000_000:
        return f"{amount:,.0f}"
    step = 0
    while amount >= 999.995 and step < len(NAMES) - 1:
        amount /= 1000
        step += 1
    return f"{amount:.2f} {NAMES[step]}"
