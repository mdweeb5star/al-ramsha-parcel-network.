"""Map authenticated roles to visible unified-client workspaces.

This mapping controls client navigation only. API permissions and resource scope
remain enforced independently by the backend permission dependencies.
"""

from collections.abc import Iterable

ROLE_WORKSPACES: dict[str, frozenset[str]] = {
    "platform_admin": frozenset(
        {"administration", "finance", "operations", "warehouse", "support"}
    ),
    "admin": frozenset({"administration", "finance", "operations", "warehouse", "support"}),
    "operations_manager": frozenset({"operations"}),
    "driver": frozenset({"driver"}),
    "driver_operator": frozenset({"driver"}),
    "warehouse_employee": frozenset({"warehouse"}),
    "warehouse_manager": frozenset({"warehouse"}),
    "merchant": frozenset({"merchant"}),
    "merchant_user": frozenset({"merchant"}),
    "individual_customer": frozenset({"customer"}),
    "finance_staff": frozenset({"finance"}),
    "finance_manager": frozenset({"finance"}),
    "customer_support": frozenset({"support"}),
}


def workspaces_for_roles(role_keys: Iterable[str]) -> list[str]:
    """Return the deduplicated workspace keys granted by the user's role keys."""
    return sorted(
        {
            workspace
            for role_key in role_keys
            for workspace in ROLE_WORKSPACES.get(role_key, frozenset())
        }
    )
