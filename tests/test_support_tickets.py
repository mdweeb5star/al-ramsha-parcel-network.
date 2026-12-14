from datetime import UTC, datetime, timedelta
from uuid import UUID

from app.core.security import hash_password
from app.models import Permission, Role, SupportTicket, User
from app.services.support_escalation import escalate_due_tickets


def make_user(db, email, role_key, permissions):
    role = db.query(Role).filter_by(key=role_key).first()
    if role is None:
        role = Role(key=role_key, name=role_key)
    role.permissions = [
        db.query(Permission).filter_by(key=key).first() or Permission(key=key, description=key)
        for key in permissions
    ]
    user = User(
        email=email,
        full_name=email.split("@")[0],
        password_hash=hash_password("test-support-password"),
        roles=[role],
    )
    db.add(user)
    db.commit()
    return user


def login(client, email):
    response = client.post(
        "/api/v1/auth/token",
        data={"username": email, "password": "test-support-password"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_requester_can_create_and_read_only_own_tickets(client, db_session):
    requester = make_user(
        db_session, "customer@example.test", "individual_customer", ["support.ticket.create"]
    )
    other = make_user(
        db_session, "other@example.test", "individual_customer", ["support.ticket.create"]
    )
    headers = login(client, requester.email)
    other_headers = login(client, other.email)

    created = client.post(
        "/api/v1/support/tickets",
        headers=headers,
        json={
            "subject": "Parcel not received",
            "message": "Please check delivery.",
            "priority": "standard",
        },
    )
    assert created.status_code == 201, created.text
    ticket = created.json()
    assert ticket["requester_id"] == str(requester.id)
    assert ticket["escalated_at"] is None
    assert ticket["escalation_due_at"] is not None
    assert len(ticket["messages"]) == 1
    assert client.get("/api/v1/support/tickets", headers=other_headers).json() == []
    assert (
        client.get(f"/api/v1/support/tickets/{ticket['id']}", headers=other_headers).status_code
        == 404
    )


def test_urgent_tickets_are_marked_immediately_escalated(client, db_session):
    user = make_user(
        db_session, "urgent@example.test", "individual_customer", ["support.ticket.create"]
    )
    response = client.post(
        "/api/v1/support/tickets",
        headers=login(client, user.email),
        json={
            "subject": "Service outage",
            "message": "Service is unavailable.",
            "priority": "urgent",
        },
    )
    assert response.status_code == 201
    assert response.json()["escalated_at"] is not None
    assert response.json()["escalation_due_at"] is None


def test_support_manager_can_triage_reply_and_escalate_overdue_ticket(client, db_session):
    customer = make_user(
        db_session, "requester@example.test", "individual_customer", ["support.ticket.create"]
    )
    support_user = make_user(
        db_session, "support@example.test", "customer_support", ["support.ticket.manage"]
    )
    customer_headers = login(client, customer.email)
    support_headers = login(client, support_user.email)
    created = client.post(
        "/api/v1/support/tickets",
        headers=customer_headers,
        json={"subject": "Question", "message": "Need help."},
    )
    ticket_id = created.json()["id"]
    overdue = db_session.get(SupportTicket, UUID(ticket_id))
    overdue.escalation_due_at = datetime.now(UTC) - timedelta(seconds=1)
    db_session.commit()

    listed = client.get("/api/v1/support/tickets", headers=support_headers)
    assert listed.status_code == 200
    assert listed.json()[0]["escalated_at"] is not None
    reply = client.post(
        f"/api/v1/support/tickets/{ticket_id}/messages",
        headers=support_headers,
        json={"body": "We are investigating."},
    )
    assert reply.status_code == 200
    assert reply.json()["status"] == "in_progress"
    assert len(reply.json()["messages"]) == 2
    resolved = client.patch(
        f"/api/v1/support/tickets/{ticket_id}",
        headers=support_headers,
        json={"status": "resolved"},
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"


def test_ticket_transition_and_unauthorized_management_are_rejected(client, db_session):
    user = make_user(
        db_session, "customer2@example.test", "individual_customer", ["support.ticket.create"]
    )
    headers = login(client, user.email)
    created = client.post(
        "/api/v1/support/tickets",
        headers=headers,
        json={"subject": "Question", "message": "Need help."},
    )
    ticket_id = created.json()["id"]
    assert (
        client.patch(
            f"/api/v1/support/tickets/{ticket_id}", headers=headers, json={"status": "resolved"}
        ).status_code
        == 403
    )
    forbidden_transition_user = make_user(
        db_session, "support2@example.test", "customer_support", ["support.ticket.manage"]
    )
    assert (
        client.patch(
            f"/api/v1/support/tickets/{ticket_id}",
            headers=login(client, forbidden_transition_user.email),
            json={"status": "resolved"},
        ).status_code
        == 409
    )


def test_scheduled_escalation_is_idempotent_and_skips_resolved_tickets(db_session):
    requester = make_user(
        db_session, "escalation@example.test", "individual_customer", ["support.ticket.create"]
    )
    now = datetime.now(UTC)
    overdue = SupportTicket(
        requester_id=requester.id,
        subject="Overdue request",
        priority="standard",
        status="open",
        escalation_due_at=now - timedelta(minutes=1),
    )
    resolved = SupportTicket(
        requester_id=requester.id,
        subject="Resolved request",
        priority="standard",
        status="resolved",
        escalation_due_at=now - timedelta(minutes=1),
    )
    db_session.add_all([overdue, resolved])
    db_session.commit()

    escalated_ids = escalate_due_tickets(db_session, now=now)
    db_session.commit()

    assert escalated_ids == [overdue.id]
    assert overdue.escalated_at == now
    assert resolved.escalated_at is None
    assert escalate_due_tickets(db_session, now=now) == []
