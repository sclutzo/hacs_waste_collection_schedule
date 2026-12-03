"""Anne Arundel County, Maryland, curbside collection schedule."""

import logging
import re
from datetime import date, timedelta

import requests
from bs4 import BeautifulSoup
from waste_collection_schedule import Collection, Icons
from waste_collection_schedule.exceptions import (
    SourceArgumentException,
    SourceArgumentNotFound,
    SourceArgumentRequired,
)

TITLE = "Anne Arundel County"
DESCRIPTION = "Curbside collection schedules for Anne Arundel County, Maryland, US."
URL = "https://www.aacounty.org/public-works/waste-management/curbside-collection"
COUNTRY = "us"
# County-owned Andy Smith Equestrian Center, using the GIS service address.
TEST_CASES = {"Andy Smith Equestrian Center": {"address": "580 Broadneck Road, 21409"}}
GIS_URL = "https://gis.aacounty.org/arcgis/rest/services/OpenData/Utility_WMS_OpenData/FeatureServer/0/query"
HOLIDAY_URL = URL + "/holiday-collection-schedule"
_LOGGER = logging.getLogger(__name__)
WEEKDAYS = {
    name: i
    for i, name in enumerate(
        ("MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY")
    )
}
MONTHS = {
    name: i
    for i, name in enumerate(
        (
            "JAN",
            "FEB",
            "MAR",
            "APR",
            "MAY",
            "JUN",
            "JUL",
            "AUG",
            "SEP",
            "OCT",
            "NOV",
            "DEC",
        ),
        1,
    )
}
SUFFIXES = {
    "STREET": "ST",
    "ROAD": "RD",
    "DRIVE": "DR",
    "AVENUE": "AVE",
    "COURT": "CT",
    "LANE": "LN",
    "PLACE": "PL",
    "BOULEVARD": "BLVD",
    "CIRCLE": "CIR",
    "TERRACE": "TER",
    "PARKWAY": "PKWY",
    "TRAIL": "TRL",
}
HOW_TO_GET_ARGUMENTS_DESCRIPTION = {
    "en": "Enter the house number, street name, street type and five-digit ZIP code, separated from the street by a comma."
}
PARAM_TRANSLATIONS = {"en": {"address": "Street address and ZIP code"}}
PARAM_DESCRIPTIONS = {
    "en": {
        "address": "Enter the house number and street with its street type, then a comma and a five-digit ZIP code. City and state are optional. For example, 580 Broadneck Road, 21409."
    }
}


def parse_address(address):
    if not isinstance(address, str) or not address.strip():
        raise SourceArgumentRequired(
            "address", "A street address and ZIP code are required."
        )
    match = re.fullmatch(r"\s*(\d+)\s+([^,]+),\s*.*?(\d{5})(?:-\d{4})?\s*", address)
    if not match:
        raise SourceArgumentNotFound("address", address)
    number, street, zip_code = match.groups()
    parts = street.upper().replace(".", "").split()
    if len(parts) < 2:
        raise SourceArgumentNotFound("address", address)
    return (
        int(number),
        " ".join(parts[:-1]),
        SUFFIXES.get(parts[-1], parts[-1]),
        zip_code,
    )


def normalize_source_args(args):
    """Normalize arguments for duplicate property detection."""
    number, street, suffix, zip_code = parse_address(args.get("address"))
    return {"address": f"{number} {street} {suffix}, {zip_code}"}


def sql_string(value):
    return "'" + value.replace("'", "''") + "'"


def parse_holidays(html):
    """Return date-to-date adjustments and years found in official tables."""
    soup = BeautifulSoup(html, "html.parser")
    shifts, years = {}, set()
    for table in soup.find_all("table"):
        headers = [th.get_text(" ", strip=True).lower() for th in table.find_all("th")]
        if "curbside collection" not in headers:
            continue
        heading = table.find_previous(
            lambda tag: (
                tag.name in ("h1", "h2", "h3", "h4")
                and re.search(r"\b20\d{2}\b", tag.get_text(" ", strip=True))
            )
        )
        if not heading:
            raise ValueError("Holiday schedule year not found")
        year = int(re.search(r"\b20\d{2}\b", heading.get_text(" ", strip=True)).group())
        years.add(year)
        for row in table.find_all("tr"):
            cells = row.find_all("td")
            if not cells:
                continue
            if len(cells) < 3:
                raise ValueError("Unexpected holiday table row")
            holiday_text = cells[0].get_text(" ", strip=True)
            match = re.search(
                r"\b(JAN\w*|FEB\w*|MAR\w*|APR\w*|MAY|JUN\w*|JUL\w*|AUG\w*|SEP\w*|OCT\w*|NOV\w*|DEC\w*)\s+(\d{1,2})\b",
                holiday_text,
                re.I,
            )
            if not match:
                raise ValueError("Holiday date not recognized: " + holiday_text)
            holiday = date(year, MONTHS[match[1][:3].upper()], int(match[2]))
            text = cells[2].get_text(" ", strip=True)
            if re.search(
                r"normal collections will occur|no collection changes", text, re.I
            ):
                continue
            pairs = re.findall(
                r"(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\s+collections\s+occur\s+(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)",
                text,
                re.I,
            )
            if not pairs:
                raise ValueError("Unrecognized curbside holiday rule: " + text)
            for original, replacement in pairs:
                src, dst = WEEKDAYS[original.upper()], WEEKDAYS[replacement.upper()]
                original_date = holiday + timedelta(days=(src - holiday.weekday()) % 7)
                replacement_date = original_date + timedelta(days=(dst - src) % 7)
                if (
                    original_date in shifts
                    and shifts[original_date] != replacement_date
                ):
                    raise ValueError("Conflicting holiday rules")
                shifts[original_date] = replacement_date
    if not years:
        raise ValueError("No curbside holiday schedule table found")
    return shifts, years


def collection_dates(weekday, today, shifts, weeks=12):
    start = today - timedelta(days=6)
    first = start + timedelta(days=(weekday - start.weekday()) % 7)
    end = today + timedelta(weeks=weeks)
    result = set()
    while first < end:
        actual = shifts.get(first, first)
        if today <= actual < end:
            result.add(actual)
        first += timedelta(days=7)
    return sorted(result)


class Source:
    def __init__(self, address: str):
        self._service_information = {}
        self._address = address
        self._parsed = parse_address(address)

    @property
    def service_information(self):
        """Return provider-specific service information."""
        return self._service_information.copy()

    def fetch(self):
        number, street, suffix, zip_code = self._parsed
        where = (
            f"ASST_HOUSE_NO={number} AND ASST_STREET_NAME={sql_string(street)} "
            f"AND ASST_STREET_TYPE={sql_string(suffix)} AND ASST_ZIP_CODE={sql_string(zip_code)}"
        )
        response = requests.get(
            GIS_URL,
            params={
                "where": where,
                "outFields": "COLLECTION_DAY,SERVICE_AREA",
                "returnGeometry": "false",
                "f": "json",
            },
            timeout=30,
        )
        response.raise_for_status()
        data = response.json()
        if "error" in data or data.get("exceededTransferLimit"):
            raise ValueError("County GIS query failed or returned incomplete results")
        days = {
            str(f["attributes"].get("COLLECTION_DAY", "")).strip().upper()
            for f in data["features"]
        }
        if days == {"NOT SERVICED"}:
            raise SourceArgumentException(
                "address",
                "This property does not receive Anne Arundel County "
                "curbside waste collection.",
            )

        if len(days) != 1 or not days.issubset(WEEKDAYS):
            raise SourceArgumentNotFound("address", self._address)
        areas = {
            str(f["attributes"].get("SERVICE_AREA") or "").strip()
            for f in data["features"]
        }
        if len(areas) != 1 or not next(iter(areas)).isdigit():
            raise ValueError("County GIS returned missing or conflicting service areas")
        location = f"Service Area {next(iter(areas))}"
        weekday = WEEKDAYS[next(iter(days))]
        response = requests.get(HOLIDAY_URL, timeout=30)
        response.raise_for_status()
        shifts, years = parse_holidays(response.text)
        today = date.today()
        dates = collection_dates(weekday, today, shifts)
        missing = {d.year for d in dates} - years
        if missing:
            _LOGGER.warning(
                "Anne Arundel County holiday schedule not available for %s; those dates are provisional",
                sorted(missing),
            )
        self._service_information = {
            "collection_address": self._address,
            "service_area": next(iter(areas)),
            "regular_collection_day": next(iter(days)).title(),
        }
        return [
            Collection(date=d, t=kind, icon=icon, location=location)
            for d in dates
            for kind, icon in (
                ("Trash", Icons.GENERAL_WASTE),
                ("Recycling", Icons.RECYCLING),
                ("Yard Waste", Icons.GARDEN),
            )
        ]
