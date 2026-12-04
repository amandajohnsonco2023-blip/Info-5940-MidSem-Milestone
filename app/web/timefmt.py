"""Date and time display in America/New_York, without platform strftime codes (U1-UX-5)."""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

DISPLAY_TZ = ZoneInfo("America/New_York")
_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def to_local(moment: datetime) -> datetime:
    """Stored times are UTC; a naive value is read as UTC."""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(DISPLAY_TZ)


def format_calendar_date(day: date) -> str:
    """'Tue, Sep 2'. Used as-is for outline dates, which are calendar dates (no conversion)."""
    return f"{_DAYS[day.weekday()]}, {_MONTHS[day.month - 1]} {day.day}"


def local_date(moment: datetime) -> str:
    return format_calendar_date(to_local(moment).date())


def local_time(moment: datetime) -> str:
    """'3:05 PM'."""
    local = to_local(moment)
    hour = local.hour % 12 or 12
    suffix = "AM" if local.hour < 12 else "PM"
    return f"{hour}:{local.minute:02d} {suffix}"


def local_datetime(moment: datetime) -> str:
    """'Tue, Sep 2, 3:05 PM'."""
    return f"{local_date(moment)}, {local_time(moment)}"
