from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from ..database import utcnow
from ..models import BrowserAccount, Channel, ChannelConnection, SocialAccount
from . import youtube

logger = logging.getLogger(__name__)


class ConnectionError(RuntimeError):
    pass


def connection_dict(db: Session, connection: ChannelConnection) -> dict:
    account = db.get(SocialAccount, connection.account_id) if connection.account_id else None
    browser = db.get(BrowserAccount, connection.browser_account_id) if connection.browser_account_id else None
    return {
        "id": connection.id,
        "channel_id": connection.channel_id,
        "platform": connection.platform,
        "display_name": connection.display_name
        or (account.account_name if account else browser.label if browser else ""),
        "account_id": connection.account_id,
        "browser_account_id": connection.browser_account_id,
        "remote_account_id": connection.remote_account_id,
        "account_name": account.account_name if account else "",
        "account_handle": account.handle if account else "",
        "account_status": account.status if account else browser.status if browser else "",
        "browser_label": browser.label if browser else "",
        "identity_verified": connection.identity_verified,
        "verified_at": connection.verified_at.isoformat() if connection.verified_at else None,
        "is_default": connection.is_default,
        "enabled": connection.enabled,
        "visibility": connection.visibility,
        "category": connection.category,
        "playlist_id": connection.playlist_id,
        "caption_template": connection.caption_template,
        "hashtags": connection.hashtags or [],
        "schedule_preferences": connection.schedule_preferences or {},
        "status": connection.status,
        "last_error": connection.last_error,
        "metadata": connection.metadata_json or {},
        "created_at": connection.created_at.isoformat() if connection.created_at else None,
    }


def list_connections(db: Session, channel_id: int | None = None) -> list[ChannelConnection]:
    query = db.query(ChannelConnection).order_by(ChannelConnection.created_at)
    if channel_id:
        query = query.filter(ChannelConnection.channel_id == channel_id)
    return query.all()


def create_connection(db: Session, channel: Channel, payload: dict) -> ChannelConnection:
    platform = payload.get("platform") or "youtube"
    account_id = payload.get("account_id")
    browser_account_id = payload.get("browser_account_id")
    if platform == "youtube" and not account_id:
        raise ConnectionError("Choose a connected YouTube account for this destination.")
    if platform == "instagram" and not browser_account_id:
        raise ConnectionError(
            "Choose an isolated Instagram browser profile. Instagram has no configured official publishing API in Katha Studio."
        )
    account = db.get(SocialAccount, account_id) if account_id else None
    browser = db.get(BrowserAccount, browser_account_id) if browser_account_id else None
    if account_id and (not account or account.provider != platform):
        raise ConnectionError("The selected social account does not match this platform.")
    if browser_account_id and (not browser or browser.platform != platform):
        raise ConnectionError("The selected browser profile does not match this platform.")
    if account and account.status not in {"connected"}:
        raise ConnectionError("Test and reconnect this account before assigning it to a channel.")
    if browser and browser.archived:
        raise ConnectionError("This browser profile is archived. Restore it before assigning it.")

    key = _connection_key(platform, account.id if account else None, browser.id if browser else None)
    existing_same = db.query(ChannelConnection).filter(ChannelConnection.connection_key == key).first()
    if existing_same:
        if existing_same.channel_id == channel.id:
            raise ConnectionError("This destination is already assigned to this channel.")
        raise ConnectionError("This destination is already assigned to another Katha channel.")
    mapped_elsewhere = (
        db.query(ChannelConnection)
        .filter(
            ChannelConnection.platform == platform,
            ChannelConnection.channel_id != channel.id,
            ChannelConnection.account_id == (account.id if account else None),
            ChannelConnection.browser_account_id == (browser.id if browser else None),
        )
        .first()
    )
    if mapped_elsewhere and not payload.get("confirm"):
        raise ConnectionError(
            "This account is already mapped to another Katha channel. Confirm explicitly if you really want to "
            "map the same account to this channel too. Katha will never cross-post silently."
        )

    if payload.get("is_default"):
        _clear_default(db, channel.id, platform)
    connection = ChannelConnection(
        channel_id=channel.id,
        platform=platform,
        connection_key=key,
        account_id=account.id if account else None,
        browser_account_id=browser.id if browser else None,
        display_name=payload.get("display_name")
        or (account.account_name if account else browser.label if browser else ""),
        remote_account_id=(account.account_id if account else browser.detected_identity if browser else ""),
        visibility=payload.get("visibility") or "private",
        category=str(payload.get("category") or "24"),
        playlist_id=payload.get("playlist_id") or "",
        caption_template=payload.get("caption_template") or "",
        hashtags=payload.get("hashtags") or [],
        schedule_preferences=_schedule_preferences(channel, payload.get("schedule_preferences") or {}),
        is_default=bool(payload.get("is_default")),
        enabled=bool(payload.get("enabled", True)),
        identity_verified=bool(
            account
            and account.status == "connected"
            and account.account_name
            and account.last_synced_at
            or browser
            and browser.identity_verified
        ),
        status="ready" if (account and account.status == "connected") else "needs_verification",
        metadata_json={"source": "oauth" if account else "isolated_browser"},
    )
    if connection.identity_verified:
        connection.verified_at = utcnow()
    db.add(connection)
    db.flush()
    if not db.query(ChannelConnection).filter(
        ChannelConnection.channel_id == channel.id,
        ChannelConnection.platform == platform,
        ChannelConnection.is_default.is_(True),
    ).first():
        connection.is_default = True
    db.commit()
    db.refresh(connection)
    return connection


def update_connection(db: Session, connection: ChannelConnection, payload: dict) -> ChannelConnection:
    if payload.get("is_default"):
        _clear_default(db, connection.channel_id, connection.platform)
    for field in [
        "display_name",
        "visibility",
        "category",
        "playlist_id",
        "caption_template",
        "hashtags",
        "schedule_preferences",
        "is_default",
        "enabled",
    ]:
        if field in payload and payload[field] is not None:
            setattr(connection, field, payload[field])
    if payload.get("confirm") and not connection.enabled:
        connection.enabled = False
    db.commit()
    db.refresh(connection)
    return connection


def delete_connection(db: Session, connection: ChannelConnection, confirm: bool) -> None:
    if not confirm:
        raise ConnectionError("Confirm removing this channel destination.")
    was_default = connection.is_default
    channel_id = connection.channel_id
    platform = connection.platform
    db.delete(connection)
    db.flush()
    if was_default:
        replacement = (
            db.query(ChannelConnection)
            .filter(
                ChannelConnection.channel_id == channel_id,
                ChannelConnection.platform == platform,
                ChannelConnection.enabled.is_(True),
            )
            .first()
        )
        if replacement:
            replacement.is_default = True
    db.commit()


def test_connection(db: Session, connection: ChannelConnection) -> dict:
    """Verify the real identity behind a destination. Never fakes success."""
    if connection.platform == "youtube":
        account = db.get(SocialAccount, connection.account_id) if connection.account_id else None
        if not account:
            connection.status = "error"
            connection.identity_verified = False
            connection.last_error = "The YouTube account is missing. Reconnect it."
            db.commit()
            raise ConnectionError(connection.last_error)
        try:
            result = youtube.test_account(db, account)
        except Exception as exc:
            connection.status = "error"
            connection.identity_verified = False
            connection.last_error = str(exc)[:1000]
            db.commit()
            raise ConnectionError(str(exc)) from exc
        connection.identity_verified = True
        connection.verified_at = utcnow()
        connection.status = "ready"
        connection.last_error = ""
        connection.display_name = connection.display_name or account.account_name
        connection.remote_account_id = account.account_id
        db.commit()
        return {"ok": True, "platform": "youtube", "account_name": account.account_name, "verified": True}

    browser = db.get(BrowserAccount, connection.browser_account_id) if connection.browser_account_id else None
    if not browser:
        connection.status = "error"
        connection.identity_verified = False
        connection.last_error = "The isolated Instagram browser profile is missing."
        db.commit()
        raise ConnectionError(connection.last_error)
    if not browser.identity_verified:
        connection.identity_verified = False
        connection.status = "needs_verification"
        connection.last_error = (
            "Open and test this isolated browser profile in Settings → Browser Profiles. "
            "Katha does not read cookies or bypass Instagram security checks."
        )
        db.commit()
        raise ConnectionError(connection.last_error)
    connection.identity_verified = True
    connection.verified_at = utcnow()
    connection.status = "browser_ready"
    connection.last_error = ""
    connection.display_name = connection.display_name or browser.detected_identity or browser.label
    db.commit()
    return {
        "ok": True,
        "platform": "instagram",
        "account_name": browser.detected_identity or browser.label,
        "verified": True,
        "publishing_mode": "guided_browser",
        "note": "Instagram publishing remains guided and requires real confirmation on the website.",
    }


def available_destinations(db: Session, channel_id: int) -> dict:
    accounts = db.query(SocialAccount).filter(SocialAccount.provider == "youtube").order_by(SocialAccount.created_at).all()
    browsers = (
        db.query(BrowserAccount)
        .filter(BrowserAccount.platform == "instagram", BrowserAccount.archived.is_(False))
        .order_by(BrowserAccount.created_at)
        .all()
    )
    assigned = {conn.connection_key for conn in list_connections(db, channel_id)}
    return {
        "youtube_accounts": [
            {
                "id": account.id,
                "name": account.account_name,
                "handle": account.handle,
                "status": account.status,
                "verified": account.status == "connected" and bool(account.account_name),
                "assigned": _connection_key("youtube", account.id, None) in assigned,
            }
            for account in accounts
        ],
        "instagram_profiles": [
            {
                "id": browser.id,
                "name": browser.detected_identity or browser.label,
                "status": browser.status,
                "identity_verified": browser.identity_verified,
                "assigned": _connection_key("instagram", None, browser.id) in assigned,
            }
            for browser in browsers
        ],
        "security_note": (
            "Katha stores only destination metadata and verification state. Passwords, OAuth tokens and cookies "
            "remain in Windows Credential Manager or the isolated browser profile, never in React."
        ),
    }


def _connection_key(platform: str, account_id: int | None, browser_account_id: int | None) -> str:
    return f"{platform}:account:{account_id}" if account_id else f"{platform}:browser:{browser_account_id}"


def _clear_default(db: Session, channel_id: int, platform: str) -> None:
    db.query(ChannelConnection).filter(
        ChannelConnection.channel_id == channel_id,
        ChannelConnection.platform == platform,
    ).update({ChannelConnection.is_default: False}, synchronize_session=False)


def _schedule_preferences(channel: Channel, values: dict[str, Any]) -> dict[str, Any]:
    defaults = {
        "timezone": channel.timezone or "local",
        "days": [0, 1, 2, 3, 4],
        "windows": [{"start": "18:00", "end": "21:00"}],
        "minimum_interval_hours": 18,
        "shorts_minimum_interval_hours": 8,
        "allow_weekends": False,
        "prefer_next_slot": True,
    }
    return {**defaults, **(values or {})}
