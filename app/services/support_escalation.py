from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.support import SupportTicket


def escalate_due_tickets(
    db: Session, *, now: datetime | None = None, ticket_ids: list[UUID] | None = None
) -> list[UUID]:
    """Mark overdue standard tickets once; row locks make concurrent workers safe."""
    current = now or datetime.now(UTC)
    query = (
        select(SupportTicket)
        .where(
            SupportTicket.priority == "standard",
            SupportTicket.status.in_(("open", "in_progress")),
            SupportTicket.escalated_at.is_(None),
            SupportTicket.escalation_due_at.is_not(None),
            SupportTicket.escalation_due_at <= current,
        )
        .order_by(SupportTicket.escalation_due_at, SupportTicket.id)
        .with_for_update(skip_locked=True)
    )
    if ticket_ids is not None:
        if not ticket_ids:
            return []
        query = query.where(SupportTicket.id.in_(ticket_ids))

    tickets = list(db.scalars(query))
    for ticket in tickets:
        ticket.escalated_at = current
        ticket.updated_at = current
    db.flush()
    return [ticket.id for ticket in tickets]
