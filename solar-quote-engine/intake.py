"""Read Zorays enquiry text. All user data stays in the current request."""
import re
from decimal import Decimal

LABELS = ("Name", "Application", "Structure Type", "Meter", "Load", "System Type",
          "Address (City)", "E-mail", "WhatsApp", "Average Monthly Units",
          "Battery Bank", "Inverters")
FIELD = re.compile(r"^(" + "|".join(map(re.escape, LABELS)) +
                   r")(?:[ \t]*:[ \t]*|[ \t]+)(.+)$", re.I)


def parse(text):
    fields = {}
    for line in text.splitlines():
        match = FIELD.fullmatch(line.strip())
        if match:
            label, value = match.groups()
            key = label.lower()
            if key in fields and fields[key] != value.strip():
                raise ValueError("Conflicting entries for " + label)
            fields[key] = value.strip()
    greeting = re.search(r"^Dear\s+([^,\n]+),", text, re.M | re.I)
    if greeting:
        fields.setdefault("name", greeting[1].strip())
    raw = fields.get("load", "")
    match = re.fullmatch(r"(\d+(?:,\d{3})*(?:\.\d+)?)\s*(kw|w)?", raw, re.I)
    if not match:
        raise ValueError("Enter a numeric Load, optionally followed by W or kW.")
    value = Decimal(match[1].replace(",", ""))
    unit = (match[2] or "").lower()
    commercial = fields.get("application", "").lower() in ("commercial", "industrial")
    inferred_kw = not unit and value < (100 if commercial else 30)
    watts = value * (1000 if unit == "kw" or inferred_kw else 1)
    if watts <= 0 or watts != watts.to_integral_value():
        raise ValueError("Load must resolve to a positive whole number of watts.")
    fields["load_watts"] = int(watts)
    fields["load_unit_inferred"] = not bool(unit)
    raw_phone = fields.get("whatsapp", "")
    number = re.sub(r"[\s()./-]", "", raw_phone)
    if number.startswith("+"):
        number = number[1:]
    elif number.startswith("00"):
        number = number[2:]
    elif re.fullmatch(r"03\d{9}", number):
        number = "92" + number[1:]
    elif re.fullmatch(r"3\d{9}", number):
        number = "92" + number
    if number and not re.fullmatch(r"[1-9]\d{6,14}", number):
        raise ValueError("Check the WhatsApp number and country code.")
    fields["whatsapp_digits"] = number
    return fields
