from django.db import migrations, models
import django.db.models.deletion
from django.conf import settings


def seed_updated_permissions(apps, schema_editor):
    Permission = apps.get_model('IMS', 'Permission')
    Role = apps.get_model('IMS', 'Role')

    permissions = [
        ('View Dashboard', 'view_dashboard', 'dashboard'),
        ('Log Issue', 'log_issue', 'tickets'),
        ('View Reports', 'view_reports', 'reports'),
        ('Export Report PDF', 'export_report_pdf', 'reports'),
        ('Manage Users', 'manage_users', 'users'),
        ('Create Invites', 'create_invites', 'users'),
        ('Assign Tickets', 'assign_tickets', 'tickets'),
        ('View Assigned Jobs', 'view_assigned_jobs', 'qc'),
        ('Submit QC Report', 'submit_qc_report', 'qc'),
        ('Approve QC Report', 'approve_qc_report', 'qc'),
        ('Reject QC Report', 'reject_qc_report', 'qc'),
        ('Manage Roles', 'manage_roles', 'roles'),
        ('View Logs', 'view_logs', 'logs'),
    ]
    permission_objs = {}
    for name, code, category in permissions:
        permission_objs[code], _ = Permission.objects.get_or_create(code=code, defaults={'name': name, 'category': category, 'is_system': True})

    role_map = {
        'Admin': ['view_dashboard', 'log_issue', 'view_reports', 'export_report_pdf', 'manage_users', 'create_invites', 'assign_tickets', 'approve_qc_report', 'reject_qc_report', 'manage_roles', 'view_logs'],
        'QC Admin': ['view_dashboard', 'view_reports', 'export_report_pdf', 'manage_users', 'create_invites', 'approve_qc_report', 'reject_qc_report', 'view_logs'],
        'QC': ['view_dashboard', 'view_assigned_jobs', 'submit_qc_report'],
        'User': ['view_dashboard', 'log_issue'],
    }
    for role_name, codes in role_map.items():
        role, _ = Role.objects.get_or_create(name=role_name, defaults={'is_system': True, 'is_active': True})
        role.permissions.set([permission_objs[c].id for c in codes])

class Migration(migrations.Migration):
    dependencies = [
        ('IMS', '0011_alter_ticket_options_alter_ticket_updated_at'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='registrationinvite',
            name='signed_token',
            field=models.TextField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='registrationinvite',
            name='expires_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='qcreport',
            name='qc_admin_notes',
            field=models.TextField(blank=True, null=True),
        ),
        migrations.CreateModel(
            name='ProcessLog',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('module', models.CharField(max_length=80)),
                ('action', models.CharField(max_length=120)),
                ('level', models.CharField(choices=[('INFO', 'Info'), ('WARNING', 'Warning'), ('ERROR', 'Error')], default='INFO', max_length=20)),
                ('message', models.TextField()),
                ('details', models.TextField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('ticket', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='logs', to='IMS.ticket')),
                ('user', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='process_logs', to=settings.AUTH_USER_MODEL)),
            ],
            options={'ordering': ['-created_at']},
        ),
        migrations.AlterField(
            model_name='qcreportphoto',
            name='image',
            field=models.ImageField(upload_to='qc_reports/'),
        ),
        migrations.RunPython(seed_updated_permissions, migrations.RunPython.noop),
    ]
