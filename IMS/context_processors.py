from .utils import user_has_permission


PERMISSION_CODES = [
    "view_dashboard",
    "log_issue",
    "view_reports",
    "export_report_pdf",
    "manage_users",
    "create_invites",
    "assign_tickets",
    "view_assigned_jobs",
    "submit_qc_report",
    "approve_qc_report",
    "reject_qc_report",
    "manage_roles",
    "view_logs",
]


def ims_permissions(request):
    if not request.user.is_authenticated:
        return {"nav_permissions": {}, "current_role_name": "Guest"}
    nav_permissions = {code: user_has_permission(request.user, code) for code in PERMISSION_CODES}
    role_name = getattr(getattr(request.user, "profile", None), "role_name", "Unassigned")
    return {"nav_permissions": nav_permissions, "current_role_name": role_name}
