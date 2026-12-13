from app.core.workspaces import workspaces_for_roles


def test_platform_admin_can_open_operational_and_warehouse_workspaces():
    assert workspaces_for_roles(["platform_admin"]) == [
        "administration",
        "finance",
        "operations",
        "support",
        "warehouse",
    ]


def test_merchant_user_role_receives_merchant_workspace():
    assert workspaces_for_roles(["merchant_user"]) == ["merchant"]


def test_warehouse_roles_do_not_receive_unrelated_workspaces():
    assert workspaces_for_roles(["warehouse_employee", "warehouse_manager"]) == ["warehouse"]
