"""cities, zones, stations, merchants, drivers, vehicles, parcel labels and contents"""

import uuid

import sqlalchemy as sa
from sqlalchemy import Uuid

from alembic import op

revision = "0005_network_master_data"
down_revision = "0004_driver_operations"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "service_cities",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column("code", sa.String(40), nullable=False, unique=True),
        sa.Column("name_en", sa.String(120), nullable=False),
        sa.Column("name_ar", sa.String(120)),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_table(
        "service_zones",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column(
            "city_id",
            Uuid(),
            sa.ForeignKey("service_cities.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("name_en", sa.String(120), nullable=False),
        sa.Column("name_ar", sa.String(120)),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.UniqueConstraint("city_id", "code", name="uq_service_zone_city_code"),
    )
    op.create_table(
        "mobile_station_profiles",
        sa.Column(
            "station_id", Uuid(), sa.ForeignKey("stations.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column(
            "zone_id",
            Uuid(),
            sa.ForeignKey("service_zones.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("address_text", sa.String(500)),
        sa.Column("latitude", sa.Numeric(9, 6)),
        sa.Column("longitude", sa.Numeric(9, 6)),
        sa.Column("parcel_capacity", sa.Integer()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_table(
        "station_schedules",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column(
            "station_id", Uuid(), sa.ForeignKey("stations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("service_type", sa.String(20), nullable=False),
        sa.Column("weekday", sa.Integer(), nullable=False),
        sa.Column("starts_at", sa.Time(), nullable=False),
        sa.Column("ends_at", sa.Time(), nullable=False),
        sa.Column("effective_from", sa.Date()),
        sa.Column("effective_to", sa.Date()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint(
            "station_id", "service_type", "weekday", "starts_at", name="uq_station_schedule_start"
        ),
    )
    op.create_table(
        "merchants",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column("code", sa.String(40), nullable=False, unique=True),
        sa.Column("legal_name", sa.String(180), nullable=False),
        sa.Column("trading_name", sa.String(180)),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_table(
        "merchant_contacts",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column(
            "merchant_id", Uuid(), sa.ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("email", sa.String(320)),
        sa.Column("phone", sa.String(40)),
        sa.Column("contact_role", sa.String(80)),
    )
    op.create_table(
        "merchant_users",
        sa.Column(
            "merchant_id",
            Uuid(),
            sa.ForeignKey("merchants.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "user_id", Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
        ),
    )
    op.create_table(
        "drivers",
        sa.Column(
            "user_id", Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("license_number", sa.String(80), unique=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_table(
        "vehicles",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column("plate_number", sa.String(40), nullable=False, unique=True),
        sa.Column("make", sa.String(80)),
        sa.Column("model", sa.String(80)),
        sa.Column("color", sa.String(40)),
        sa.Column("parcel_capacity", sa.Integer()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_table(
        "driver_vehicle_assignments",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column(
            "driver_id",
            Uuid(),
            sa.ForeignKey("drivers.user_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "vehicle_id", Uuid(), sa.ForeignKey("vehicles.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_by", Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
        ),
    )

    op.add_column("parcels", sa.Column("merchant_id", Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_parcels_merchant_id_merchants",
        "parcels",
        "merchants",
        ["merchant_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.add_column("parcels", sa.Column("destination_zone_id", Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_parcels_destination_zone_service_zones",
        "parcels",
        "service_zones",
        ["destination_zone_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_table(
        "parcel_items",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column(
            "parcel_id", Uuid(), sa.ForeignKey("parcels.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("description", sa.String(300), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"),
    )
    op.create_table(
        "parcel_dimensions",
        sa.Column(
            "parcel_id", Uuid(), sa.ForeignKey("parcels.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("length_mm", sa.Integer()),
        sa.Column("width_mm", sa.Integer()),
        sa.Column("height_mm", sa.Integer()),
        sa.Column("weight_g", sa.Integer()),
    )
    op.create_table(
        "parcel_labels",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column(
            "parcel_id",
            Uuid(),
            sa.ForeignKey("parcels.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("barcode_value", sa.String(64), nullable=False, unique=True),
        sa.Column("qr_payload", sa.String(64), nullable=False, unique=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )

    permission_rows = sa.table(
        "permissions",
        sa.column("id", Uuid()),
        sa.column("key", sa.String()),
        sa.column("description", sa.String()),
    )
    op.bulk_insert(
        permission_rows,
        [
            {
                "id": uuid.UUID("09a78261-8830-4d5f-a003-000000000001"),
                "key": "network.read",
                "description": "Read network master data",
            },
            {
                "id": uuid.UUID("09a78261-8830-4d5f-a003-000000000002"),
                "key": "network.manage",
                "description": "Manage cities, zones, and mobile stations",
            },
            {
                "id": uuid.UUID("09a78261-8830-4d5f-a003-000000000003"),
                "key": "schedule.manage",
                "description": "Manage mobile station schedules and capacity",
            },
            {
                "id": uuid.UUID("09a78261-8830-4d5f-a003-000000000004"),
                "key": "merchant.manage",
                "description": "Manage merchant records and access",
            },
            {
                "id": uuid.UUID("09a78261-8830-4d5f-a003-000000000005"),
                "key": "fleet.manage",
                "description": "Manage driver and vehicle records",
            },
        ],
    )
    op.execute(
        sa.text(
            "INSERT INTO role_permissions (role_id, permission_id) "
            "SELECT r.id, p.id FROM roles r CROSS JOIN permissions p "
            "WHERE r.key = 'platform_admin' AND p.key IN "
            "('network.read', 'network.manage', 'schedule.manage', 'merchant.manage', "
            "'fleet.manage')"
        )
    )


def downgrade():
    op.execute(
        sa.text(
            "DELETE FROM role_permissions WHERE permission_id IN "
            "(SELECT id FROM permissions WHERE key IN "
            "('network.read', 'network.manage', 'schedule.manage', 'merchant.manage', "
            "'fleet.manage'))"
        )
    )
    op.execute(
        sa.text(
            "DELETE FROM permissions WHERE key IN "
            "('network.read', 'network.manage', 'schedule.manage', 'merchant.manage', "
            "'fleet.manage')"
        )
    )
    op.drop_table("parcel_labels")
    op.drop_table("parcel_dimensions")
    op.drop_table("parcel_items")
    op.drop_constraint("fk_parcels_destination_zone_service_zones", "parcels", type_="foreignkey")
    op.drop_column("parcels", "destination_zone_id")
    op.drop_constraint("fk_parcels_merchant_id_merchants", "parcels", type_="foreignkey")
    op.drop_column("parcels", "merchant_id")
    op.drop_table("driver_vehicle_assignments")
    op.drop_table("vehicles")
    op.drop_table("drivers")
    op.drop_table("merchant_users")
    op.drop_table("merchant_contacts")
    op.drop_table("merchants")
    op.drop_table("station_schedules")
    op.drop_table("mobile_station_profiles")
    op.drop_table("service_zones")
    op.drop_table("service_cities")
