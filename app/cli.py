"""Local-only administration helpers for initial development setup."""

import argparse
from getpass import getpass

from sqlalchemy import func, select, text

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.identity import Permission, Role, Station, User
from app.services.support_escalation import escalate_due_tickets

ADMIN_PERMISSION_CATALOG = {
    "customer.create": "Create customer records",
    "customer.read": "Read customer records",
    "parcel.create": "Register parcels",
    "parcel.read": "Read parcels",
    "parcel.transition": "Record parcel lifecycle transitions",
    "collection.manage": "Manage station collection batches",
    "warehouse.receive": "Receive parcels at stations",
    "warehouse.sort": "Sort parcels at stations",
    "manifest.manage": "Create and dispatch warehouse manifests",
    "manifest.read": "Read warehouse manifests and variances",
    "warehouse.inventory.read": "Read current station warehouse inventory",
    "warehouse.inventory.network.read": "Read warehouse inventory across stations",
    "delivery.manage": "Plan and dispatch driver delivery runs",
    "delivery.operate": "Record assigned driver delivery attempts",
    "return.record": "Record customer return authorization",
    "return.dispatch": "Dispatch customer-authorized returns",
    "finance.read": "Read financial records",
    "finance.configure": "Configure financial policies and accounts",
    "finance.post": "Post financial transactions",
    "finance.reverse": "Propose and approve exact journal reversals",
    "finance.approve": "Approve cash handovers, plans, and settlements",
    "cod.collect": "Record COD collection against assigned delivery work",
    "user.read": "List users and their assigned roles",
    "user.manage": "Create and manage user accounts",
    "role.read": "Read roles and permission assignments",
    "role.manage": "Manage role permission assignments",
}


def _require_postgresql(session) -> None:
    if session.bind.dialect.name != "postgresql":
        raise SystemExit("This setup command requires PostgreSQL.")


def bootstrap_admin() -> None:
    email = input("Administrator email: ").strip().lower()
    full_name = input("Administrator full name: ").strip()
    password = getpass("Administrator password: ")
    confirmation = getpass("Confirm password: ")
    if not email or not full_name or not password:
        raise SystemExit("Email, full name, and password are required.")
    if password != confirmation:
        raise SystemExit("Passwords do not match.")

    with SessionLocal() as session, session.begin():
        _require_postgresql(session)
        # Serialize concurrent bootstrap attempts while the users table is empty.
        session.execute(text("SELECT pg_advisory_xact_lock(713542101)"))
        if session.scalar(select(func.count()).select_from(User)):
            raise SystemExit("Bootstrap is allowed only before the first user is created.")

        role = session.scalar(select(Role).where(Role.key == "platform_admin"))
        if role is None:
            role = Role(key="platform_admin", name="Platform Administrator")
            session.add(role)
            session.flush()

        for key, description in ADMIN_PERMISSION_CATALOG.items():
            permission = session.scalar(select(Permission).where(Permission.key == key))
            if permission is None:
                permission = Permission(key=key, description=description)
                session.add(permission)
                session.flush()
            if permission not in role.permissions:
                role.permissions.append(permission)

        user = User(
            email=email,
            full_name=full_name,
            password_hash=hash_password(password),
            is_active=True,
            roles=[role],
        )
        session.add(user)
        session.flush()
        user_id = user.id
    print(f"Created platform administrator {email} (id: {user_id}).")


def create_station(code: str, name: str) -> None:
    station_code = code.strip()
    station_name = name.strip()
    if not station_code or not station_name:
        raise SystemExit("Station code and name are required.")
    with SessionLocal() as session, session.begin():
        _require_postgresql(session)
        if session.scalar(select(Station).where(Station.code == station_code)):
            raise SystemExit(f"Station code {station_code!r} already exists.")
        station = Station(code=station_code, name=station_name)
        session.add(station)
        session.flush()
        station_id = station.id
    print(f"Created station {station_code} (id: {station_id}).")


def create_user(
    email: str,
    full_name: str,
    role_key: str,
    station_code: str | None = None,
) -> None:
    normalized_email = email.strip().lower()
    display_name = full_name.strip()
    password = getpass("New user password: ")
    confirmation = getpass("Confirm password: ")
    if not normalized_email or not display_name or not password:
        raise SystemExit("Email, full name, and password are required.")
    if password != confirmation:
        raise SystemExit("Passwords do not match.")
    with SessionLocal() as session, session.begin():
        _require_postgresql(session)
        if session.scalar(select(User).where(User.email == normalized_email)):
            raise SystemExit("A user with this email already exists.")
        role = session.scalar(select(Role).where(Role.key == role_key))
        if role is None:
            raise SystemExit(f"Role {role_key!r} does not exist. Apply migrations first.")
        station = None
        if station_code:
            station = session.scalar(select(Station).where(Station.code == station_code.strip()))
            if station is None:
                raise SystemExit(f"Station {station_code!r} does not exist.")
        user = User(
            email=normalized_email,
            full_name=display_name,
            password_hash=hash_password(password),
            is_active=True,
            station_id=station.id if station else None,
            roles=[role],
        )
        session.add(user)
        session.flush()
        user_id = user.id
    print(f"Created {role_key} user {normalized_email} (id: {user_id}).")


def escalate_support_tickets() -> None:
    with SessionLocal() as session, session.begin():
        _require_postgresql(session)
        escalated_ids = escalate_due_tickets(session)
    print(f"Escalated {len(escalated_ids)} overdue support ticket(s).")


def main() -> None:
    parser = argparse.ArgumentParser(description="Local Al-Ramsha setup utilities")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("bootstrap-admin", help="Create the first admin on an empty database")
    station_parser = commands.add_parser("create-station", help="Create a station")
    station_parser.add_argument("--code", required=True)
    station_parser.add_argument("--name", required=True)
    user_parser = commands.add_parser(
        "create-user", help="Create a local user with an existing role"
    )
    user_parser.add_argument("--email", required=True)
    user_parser.add_argument("--full-name", required=True)
    user_parser.add_argument("--role", required=True)
    user_parser.add_argument("--station-code")
    commands.add_parser(
        "escalate-support-tickets", help="Flag overdue support tickets for manager escalation"
    )
    args = parser.parse_args()

    if args.command == "bootstrap-admin":
        bootstrap_admin()
    elif args.command == "create-station":
        create_station(args.code, args.name)
    elif args.command == "create-user":
        create_user(args.email, args.full_name, args.role, args.station_code)
    elif args.command == "escalate-support-tickets":
        escalate_support_tickets()


if __name__ == "__main__":
    main()
