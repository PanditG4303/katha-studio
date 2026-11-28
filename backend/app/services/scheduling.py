from __future__ import annotations

import logging
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.orm import Session

from ..database import utcnow
from ..models import Channel, ChannelConnection, Publication, Video

logger = logging.getLogger(__name__)


class ScheduleError(RuntimeError):
    pass


def channel_timezone(channel: Channel | None, preferences: dict | None = None) -> ZoneInfo:
    name = (preferences or {}).get("timezone") or (channel.timezone if channel else "") or "local"
    if name in {"", "local"}:
        return datetime.now().astimezone().tzinfo  # type: ignore[return-value]
    try:
        return ZoneInfo(str(name))
    except (ZoneInfoNotFoundError, ValueError):
        logger.warning("Unknown timezone %r; using this computer's local timezone.", name)
        return datetime.now().astimezone().tzinfo  # type: ignore[return-value]


def next_slot(
    db: Session,
    video: Video,
    connection: ChannelConnection,
    channel: Channel | None,
    *,
    after: datetime | None = None,
    preferences: dict | None = None,
) -> datetime:
    prefs = {**(connection.schedule_preferences or {}), **(preferences or {})}
    tz = channel_timezone(channel, prefs)
    now = (after or utcnow()).astimezone(timezone.utc)
    minimum_lead = int(prefs.get("minimum_lead_minutes") or 15)
    if now < utcnow().astimezone(timezone.utc) + timedelta(minutes=minimum_lead):
        now = utcnow().astimezone(timezone.utc) + timedelta(minutes=minimum_lead)
    days = prefs.get("days") or [0, 1, 2, 3, 4]
    try:
        days = sorted({int(day) for day in days if 0 <= int(day) <= 6})
    except (TypeError, ValueError):
        days = [0, 1, 2, 3, 4]
    if not days:
        days = [0, 1, 2, 3, 4]
    windows = prefs.get("windows") or [{"start": "18:00", "end": "21:00"}]
    windows = _valid_windows(windows)
    if not windows:
        windows = [(time(18, 0), time(21, 0))]
    minimum_interval = float(
        (prefs.get("shorts_minimum_interval_hours") or 8)
        if (video.video_type or "long_form") == "short"
        else (prefs.get("minimum_interval_hours") or 18)
    )
    minimum_interval = max(0.0, minimum_interval)

    existing = (
        db.query(Publication)
        .filter(
            Publication.connection_id == connection.id,
            Publication.status.in_(["scheduled", "published", "uploaded", "confirmed"]),
            Publication.scheduled_at.is_not(None),
        )
        .order_by(Publication.scheduled_at)
        .all()
    )
    existing_times = [item.scheduled_at.replace(tzinfo=timezone.utc) if item.scheduled_at.tzinfo is None else item.scheduled_at.astimezone(timezone.utc) for item in existing]

    local_now = now.astimezone(tz)
    for day_offset in range(0, 90):
        local_date = (local_now + timedelta(days=day_offset)).date()
        if local_date.weekday() not in days:
            continue
        for start, end in windows:
            candidate_local = datetime.combine(local_date, start, tzinfo=tz)
            if candidate_local.astimezone(timezone.utc) <= now:
                continue
            candidate = candidate_local.astimezone(timezone.utc)
            if any(abs((candidate - item).total_seconds()) < 60 for item in existing_times):
                continue
            if any(abs((candidate - item).total_seconds()) < minimum_interval * 3600 for item in existing_times):
                continue
            return candidate
    raise ScheduleError(
        "No valid publishing slot was found in the next 90 days. Check the channel's preferred days, time windows and minimum interval."
    )


def validate_requested_slot(
    db: Session,
    video: Video,
    connection: ChannelConnection,
    slot: datetime,
    *,
    preferences: dict | None = None,
) -> datetime:
    """Validate a reviewer-chosen time against past times, duplicates and spacing.

    Preferred days and windows are not enforced for an explicit choice: the
    reviewer is deliberately overriding them. Duplicate slots, past times and
    the connection's minimum interval are always enforced.
    """
    prefs = {**(connection.schedule_preferences or {}), **(preferences or {})}
    slot_utc = slot.astimezone(timezone.utc) if slot.tzinfo else slot.replace(tzinfo=timezone.utc)
    now = utcnow().astimezone(timezone.utc)
    if slot_utc <= now:
        raise ScheduleError("Choose a future publication time.")
    minimum_interval = float(
        (prefs.get("shorts_minimum_interval_hours") or 8)
        if (video.video_type or "long_form") == "short"
        else (prefs.get("minimum_interval_hours") or 18)
    )
    minimum_interval = max(0.0, minimum_interval)
    existing = (
        db.query(Publication)
        .filter(
            Publication.connection_id == connection.id,
            Publication.status.in_(["scheduled", "published", "uploaded", "confirmed"]),
            Publication.scheduled_at.is_not(None),
        )
        .all()
    )
    for item in existing:
        existing_time = item.scheduled_at
        if existing_time.tzinfo is None:
            existing_time = existing_time.replace(tzinfo=timezone.utc)
        else:
            existing_time = existing_time.astimezone(timezone.utc)
        gap = abs((slot_utc - existing_time).total_seconds())
        if gap < 60:
            raise ScheduleError(
                "Another video is already scheduled on this destination at that time. Choose a different slot."
            )
        if gap < minimum_interval * 3600:
            raise ScheduleError(
                f"Keep at least {minimum_interval:g} hours between publications on this destination. Choose a later time."
            )
    return slot_utc


def _valid_windows(windows: list) -> list[tuple[time, time]]:
    result = []
    for window in windows if isinstance(windows, list) else []:
        if not isinstance(window, dict):
            continue
        try:
            start = time.fromisoformat(str(window.get("start") or "18:00"))
            end = time.fromisoformat(str(window.get("end") or "21:00"))
        except ValueError:
            continue
        if end <= start:
            continue
        result.append((start, end))
    return result


def schedule_preview(
    db: Session,
    video: Video,
    connection: ChannelConnection,
    channel: Channel | None,
    count: int = 5,
) -> list[dict]:
    slots = []
    after = utcnow()
    for _ in range(max(1, min(10, count))):
        slot = next_slot(db, video, connection, channel, after=after)
        slots.append(
            {
                "scheduled_at": slot.isoformat(),
                "local": slot.astimezone(channel_timezone(channel, connection.schedule_preferences or {})).isoformat(),
            }
        )
        after = slot + timedelta(minutes=1)
    return slots
