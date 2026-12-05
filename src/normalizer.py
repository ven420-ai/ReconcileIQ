
import re
import unicodedata
import pandas as pd
from dateutil import parser


# Common company-name abbreviations
NAME_REPLACEMENTS = {
    "intl": "international",
    "int": "international",
    "bros": "brothers",
    "pvt": "private",
    "ltd": "limited",
    "inc": "incorporated",
    "corp": "corporation",
    "co": "company",
    "mfg": "manufacturing",
    "ind": "industries",
    "tech": "technologies",
    "svcs": "services",
}


def remove_accents(value):
    """Convert accented characters into plain ASCII."""
    value = unicodedata.normalize("NFKD", value)
    return "".join(
        char for char in value
        if not unicodedata.combining(char)
    )



def normalize_text(value):
    """General text normalization."""
    if pd.isna(value) or not str(value).strip():
        return ""

    value = remove_accents(str(value).lower())

    # Treat ampersand and 'and' identically
    value = value.replace("&", " and ")

    # Remove punctuation
    value = re.sub(r"[^a-z0-9]+", " ", value)

    return " ".join(value.split())



def normalize_name(value):
    """Normalize company names and common abbreviations."""
    text = normalize_text(value)

    if not text:
        return ""

    tokens = text.split()

    tokens = [
        NAME_REPLACEMENTS.get(token, token)
        for token in tokens
    ]

    return " ".join(tokens)


def normalize_city(value):
    """Normalize city names."""
    return normalize_text(value)


def normalize_address(value):
    """Normalize company addresses."""
    text = normalize_text(value)

    replacements = {
        "street": "st",
        "road": "rd",
        "avenue": "ave",
        "building": "bldg",
        "centre": "center",
    }

    tokens = [
        replacements.get(token, token)
        for token in text.split()
    ]

    return " ".join(tokens)


def normalize_jurisdiction(value):
    """Normalize country/jurisdiction codes."""
    if pd.isna(value):
        return ""

    return str(value).strip().upper()


def normalize_date_candidates(value):
    """
    Return possible date interpretations.

    Ambiguous numeric dates may have two valid interpretations.
    Year-only values remain year-only.
    """
    if pd.isna(value) or not str(value).strip():
        return set()

    text = str(value).strip()

    # Preserve year-only values
    if re.fullmatch(r"\d{4}", text):
        return {text}

    candidates = set()

    for dayfirst in (False, True):
        try:
            parsed = parser.parse(
                text,
                dayfirst=dayfirst,
                fuzzy=False,
                default=parser.parse("2000-01-01")
            )

            candidates.add(parsed.strftime("%Y-%m-%d"))

        except (ValueError, OverflowError, TypeError):
            continue

    return candidates


def normalize_record(record):
    """Normalize all relevant company fields."""
    return {
        "name": normalize_name(record.get("name")),
        "jurisdiction": normalize_jurisdiction(
            record.get("jurisdiction")
        ),
        "city": normalize_city(record.get("city")),
        "address": normalize_address(
            record.get("address_line")
        ),
        "dates": normalize_date_candidates(
            record.get("incorporated")
        ),
    }
