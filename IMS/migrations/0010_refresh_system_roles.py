from django.db import migrations


def refresh_system_roles(apps, schema_editor):
    Permission = apps.get_model("IMS", "Permission")
    Role = apps.get_model("IMS", "Role")

    role_map = {
        "Admin": [
            "view_dashboard", "log_issue", "view_reports", "export_report_pdf",
            "manage_users", "create_invites", "assign_tickets",
            "approve_qc_report", "reject_qc_report", "manage_roles",
        ],
        "QC Admin": [
            "view_dashboard", "log_issue", "view_reports", "export_report_pdf",
            "create_invites", "assign_tickets", "approve_qc_report",
            "reject_qc_report", "manage_roles",
        ],
        "QC": [
            "view_dashboard", "view_assigned_jobs", "submit_qc_report",
        ],
        "User": [
            "view_dashboard", "log_issue",
        ],
    }

    for role_name, codes in role_map.items():
        role = Role.objects.filter(name=role_name).first()
        if not role:
            continue
        perms = list(Permission.objects.filter(code__in=codes).values_list("id", flat=True))
        role.permissions.set(perms)


class Migration(migrations.Migration):

    dependencies = [
        ("IMS", "0009_qcreport_sections"),
    ]

    operations = [
        migrations.RunPython(refresh_system_roles, migrations.RunPython.noop),
    ]
