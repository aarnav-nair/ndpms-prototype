import json
from typing import Any

from sqlalchemy.orm import Session

from app.models.oversight import AuditEvent


def record_audit_event(
    db: Session,
    *,
    actor_user_id: str | None,
    actor_role: str,
    action: str,
    entity_type: str,
    entity_id: str,
    previous_state: Any = "",
    new_state: Any = "",
    correlation_id: str = "",
) -> AuditEvent:
    prev_str = (
        previous_state
        if isinstance(previous_state, str)
        else json.dumps(previous_state, default=str)
    )
    new_str = new_state if isinstance(new_state, str) else json.dumps(new_state, default=str)
    evt = AuditEvent(
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        previous_state=prev_str,
        new_state=new_str,
        correlation_id=correlation_id,
    )
    db.add(evt)
    return evt
