"""Date the current published weekly planning using the pharmacy's local clock."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.core.config import settings
from app.rules.engine import DUREE_SHIFT_APRES_MIDI, DUREE_SHIFT_MATIN, JOURS_OUVERTURE


def local_date(instant):
    return instant.astimezone(ZoneInfo(settings.pharmacy_timezone)).date()


def week_start(day):
    return day - timedelta(days=day.weekday())


def occurrence(key):
    day_text, shift = key.split("/")
    day = date.fromisoformat(day_text)
    if day.isoformat() != day_text or day.weekday() >= len(JOURS_OUVERTURE):
        raise ValueError("Date de créneau invalide")
    if shift not in {"matin", "apres_midi"}:
        raise ValueError("Créneau invalide")
    if shift == "matin":
        hour = settings.saturday_morning if day.weekday() == 5 else settings.weekday_morning
        duration = DUREE_SHIFT_MATIN
    else:
        hour = settings.saturday_afternoon if day.weekday() == 5 else settings.weekday_afternoon
        duration = DUREE_SHIFT_APRES_MIDI
    starts = datetime.combine(day, hour, ZoneInfo(settings.pharmacy_timezone)).astimezone(timezone.utc)
    return day, JOURS_OUVERTURE[day.weekday()], shift, starts, starts + timedelta(hours=duration)


def published_shifts(planning, day):
    monday = week_start(day)
    for index, weekday in enumerate(JOURS_OUVERTURE):
        for half, team in planning.get(weekday, {}).items():
            key = f"{monday + timedelta(days=index)}/{half}"
            if half in {"matin", "apres_midi"}:
                yield key, occurrence(key), team
