"""Minimal transactional audit, independent of resettable prototype history."""
from datetime import datetime, timezone
from app.models.entities import AuditEvent


def record(db, action, details):
    db.add(AuditEvent(timestamp=datetime.now(timezone.utc), action=action,
                      actor=dict(db.info.get("actor", {"source": "cli"})), details=details))
