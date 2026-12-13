from datetime import UTC, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import get_current_user
from app.core.config import get_settings
from app.db.session import get_db
from app.models.identity import User
from app.models.support import SupportMessage, SupportTicket
from app.schemas.support import (
    SupportMessageCreate,
    SupportTicketCreate,
    SupportTicketRead,
    SupportTicketUpdate,
)

router = APIRouter(prefix="/support/tickets", tags=["customer support"])
MANAGE = "support.ticket.manage"
CREATE = "support.ticket.create"
TRANSITIONS = {
    "open": {"in_progress", "closed"},
    "in_progress": {"open", "resolved", "closed"},
    "resolved": {"in_progress", "closed"},
    "closed": set(),
}


def _permission_keys(user: User) -> set[str]:
    return {permission.key for role in user.roles for permission in role.permissions}


def _coverage_deadline(start: datetime) -> datetime:
    """Add one support coverage hour, assuming daily coverage (no holiday calendar exists)."""
    settings = get_settings()
    zone = ZoneInfo(settings.support_coverage_timezone)
    local = start.astimezone(zone)
    opening = time.fromisoformat(settings.support_coverage_start)
    closing = time.fromisoformat(settings.support_coverage_end)
    cursor = local
    if cursor.time() < opening or cursor.time() >= closing:
        next_day = cursor.date() + timedelta(days=1) if cursor.time() >= closing else cursor.date()
        cursor = datetime.combine(next_day, opening, zone)
    remaining = timedelta(hours=1)
    while remaining:
        close_at = datetime.combine(cursor.date(), closing, zone)
        available = close_at - cursor
        if available >= remaining:
            cursor += remaining
            remaining = timedelta(0)
        else:
            remaining -= available
            cursor = datetime.combine(cursor.date() + timedelta(days=1), opening, zone)
    return cursor.astimezone(UTC)


def _authorize_ticket(db: Session, ticket_id: UUID, user: User) -> tuple[SupportTicket, bool]:
    ticket = db.scalar(
        select(SupportTicket)
        .options(selectinload(SupportTicket.messages))
        .where(SupportTicket.id == ticket_id)
    )
    if ticket is None:
        raise HTTPException(status_code=404, detail="support_ticket_not_found")
    manager = MANAGE in _permission_keys(user)
    if not manager and ticket.requester_id != user.id:
        raise HTTPException(status_code=404, detail="support_ticket_not_found")
    return ticket, manager


def _apply_due_escalation(db: Session, tickets: list[SupportTicket]) -> None:
    now = datetime.now(UTC)
    changed = False
    for ticket in tickets:
        due = ticket.escalation_due_at
        if (
            ticket.priority == "standard"
            and ticket.status in {"open", "in_progress"}
            and ticket.escalated_at is None
            and due is not None
            and (due.replace(tzinfo=UTC) if due.tzinfo is None else due.astimezone(UTC)) <= now
        ):
            ticket.escalated_at = now
            changed = True
    if changed:
        db.commit()


@router.post("", response_model=SupportTicketRead, status_code=status.HTTP_201_CREATED)
def create_ticket(
    payload: SupportTicketCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if CREATE not in _permission_keys(user):
        raise HTTPException(status_code=403, detail="permission_denied")
    now = datetime.now(UTC)
    ticket = SupportTicket(
        requester_id=user.id,
        subject=payload.subject.strip(),
        priority=payload.priority,
        status="open",
        escalation_due_at=None if payload.priority == "urgent" else _coverage_deadline(now),
        escalated_at=now if payload.priority == "urgent" else None,
    )
    ticket.messages.append(SupportMessage(author_id=user.id, body=payload.message.strip()))
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return db.scalar(
        select(SupportTicket)
        .options(selectinload(SupportTicket.messages))
        .where(SupportTicket.id == ticket.id)
    )


@router.get("", response_model=list[SupportTicketRead])
def list_tickets(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    keys = _permission_keys(user)
    if not keys.intersection({CREATE, MANAGE}):
        raise HTTPException(status_code=403, detail="permission_denied")
    query = select(SupportTicket).options(selectinload(SupportTicket.messages))
    if MANAGE not in keys:
        query = query.where(SupportTicket.requester_id == user.id)
    tickets = list(db.scalars(query.order_by(SupportTicket.updated_at.desc())))
    _apply_due_escalation(db, tickets)
    return tickets


@router.get("/{ticket_id}", response_model=SupportTicketRead)
def get_ticket(
    ticket_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    ticket, _ = _authorize_ticket(db, ticket_id, user)
    _apply_due_escalation(db, [ticket])
    return ticket


@router.post("/{ticket_id}/messages", response_model=SupportTicketRead)
def add_ticket_message(
    ticket_id: UUID,
    payload: SupportMessageCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    ticket, manager = _authorize_ticket(db, ticket_id, user)
    if ticket.status == "closed":
        raise HTTPException(status_code=409, detail="support_ticket_closed")
    ticket.messages.append(SupportMessage(author_id=user.id, body=payload.body.strip()))
    if manager:
        ticket.status = "in_progress"
    elif ticket.status == "resolved":
        ticket.status = "open"
        ticket.escalation_due_at = _coverage_deadline(datetime.now(UTC))
        ticket.escalated_at = None
    ticket.updated_at = datetime.now(UTC)
    db.commit()
    return db.scalar(
        select(SupportTicket)
        .options(selectinload(SupportTicket.messages))
        .where(SupportTicket.id == ticket_id)
    )


@router.patch("/{ticket_id}", response_model=SupportTicketRead)
def update_ticket(
    ticket_id: UUID,
    payload: SupportTicketUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if MANAGE not in _permission_keys(user):
        raise HTTPException(status_code=403, detail="permission_denied")
    ticket, _ = _authorize_ticket(db, ticket_id, user)
    if payload.status not in TRANSITIONS[ticket.status]:
        raise HTTPException(status_code=409, detail="invalid_support_ticket_transition")
    ticket.status = payload.status
    ticket.updated_at = datetime.now(UTC)
    db.commit()
    return db.scalar(
        select(SupportTicket)
        .options(selectinload(SupportTicket.messages))
        .where(SupportTicket.id == ticket_id)
    )
