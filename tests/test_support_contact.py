from types import SimpleNamespace


def test_support_contact_exposes_owner_hours_and_escalation(client, monkeypatch):
    from app.api.v1 import health

    monkeypatch.setattr(
        health,
        "get_settings",
        lambda: SimpleNamespace(
            support_owner_email="mdweeb5star@gmail.com",
            support_escalation_email="mdweeb5star@gmail.com",
            support_coverage_timezone="Africa/Tripoli",
            support_coverage_start="09:00",
            support_coverage_end="19:00",
        ),
    )

    response = client.get("/api/v1/public/support-contact")

    assert response.status_code == 200
    assert response.json() == {
        "owner_role": "manager",
        "owner_email": "mdweeb5star@gmail.com",
        "coverage_timezone": "Africa/Tripoli",
        "coverage_start": "09:00",
        "coverage_end": "19:00",
        "escalation_role": "platform_administrator",
        "escalation_email": "mdweeb5star@gmail.com",
        "escalation_policy": (
            "urgent_incidents_immediate; "
            "standard_unresolved_after_one_coverage_hour"
        ),
    }
