from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def seed_roles_and_permissions(apps, schema_editor):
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
    ]
    permission_objs = {}
    for name, code, category in permissions:
        permission_objs[code], _ = Permission.objects.get_or_create(code=code, defaults={'name': name, 'category': category, 'is_system': True})

    role_map = {
        'Admin': ['view_dashboard', 'log_issue', 'view_reports', 'export_report_pdf', 'manage_users', 'create_invites', 'assign_tickets', 'approve_qc_report', 'reject_qc_report', 'manage_roles'],
        'QC Admin': ['view_dashboard', 'assign_tickets', 'view_reports', 'approve_qc_report', 'reject_qc_report'],
        'QC': ['view_dashboard', 'view_assigned_jobs', 'submit_qc_report'],
        'User': ['view_dashboard', 'log_issue'],
    }
    for role_name, codes in role_map.items():
        role, _ = Role.objects.get_or_create(name=role_name, defaults={'is_system': True, 'is_active': True})
        role.permissions.set([permission_objs[c].id for c in codes])


class Migration(migrations.Migration):

    dependencies = [
        ('IMS', '0007_ticket_customer_complaint_ticket_customer_name_and_more'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Permission',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=120)),
                ('code', models.CharField(max_length=80, unique=True)),
                ('category', models.CharField(choices=[('dashboard', 'Dashboard'), ('tickets', 'Tickets'), ('qc', 'QC'), ('reports', 'Reports'), ('users', 'Users'), ('roles', 'Roles'), ('settings', 'Settings')], max_length=30)),
                ('description', models.TextField(blank=True, null=True)),
                ('is_system', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={'ordering': ['category', 'name']},
        ),
        migrations.CreateModel(
            name='Role',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=80, unique=True)),
                ('description', models.TextField(blank=True, null=True)),
                ('is_system', models.BooleanField(default=False)),
                ('is_active', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('permissions', models.ManyToManyField(blank=True, related_name='roles', to='IMS.permission')),
            ],
            options={'ordering': ['name']},
        ),
        migrations.CreateModel(
            name='UserProfile',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('must_change_password', models.BooleanField(default=False)),
                ('is_suspended', models.BooleanField(default=False)),
                ('suspended_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('role', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='users', to='IMS.role')),
                ('user', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='profile', to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name='QCReport',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('remarks', models.TextField(blank=True, null=True)),
                ('status', models.CharField(choices=[('Draft', 'Draft'), ('Submitted', 'Submitted'), ('Approved', 'Approved'), ('Rejected', 'Rejected')], default='Draft', max_length=20)),
                ('review_comment', models.TextField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('qc_user', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='qc_reports', to=settings.AUTH_USER_MODEL)),
                ('reviewer', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='reviewed_qc_reports', to=settings.AUTH_USER_MODEL)),
                ('ticket', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='qc_reports', to='IMS.ticket')),
            ],
            options={'ordering': ['-created_at']},
        ),
        migrations.CreateModel(
            name='QCReportPhoto',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('image', models.ImageField(upload_to='qc_reports/')),
                ('caption', models.CharField(blank=True, max_length=200, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('report', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='photos', to='IMS.qcreport')),
            ],
        ),
        migrations.CreateModel(
            name='PasswordResetAudit',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('temporary_password', models.CharField(max_length=128)),
                ('reset_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='password_reset_actions', to=settings.AUTH_USER_MODEL)),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='password_resets', to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.AddField(model_name='registrationinvite', name='invited_by', field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
        migrations.AlterField(model_name='registrationinvite', name='role', field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='invites', to='IMS.role')),
        migrations.AddField(model_name='ticket', name='approval_by', field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='approved_tickets', to=settings.AUTH_USER_MODEL)),
        migrations.AddField(model_name='ticket', name='assigned_by', field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='delegated_tickets', to=settings.AUTH_USER_MODEL)),
        migrations.AddField(model_name='ticket', name='assigned_to', field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='assigned_tickets', to=settings.AUTH_USER_MODEL)),
        migrations.AddField(model_name='ticket', name='appointment_time', field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name='ticket', name='created_by', field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='created_tickets', to=settings.AUTH_USER_MODEL)),
        migrations.AddField(model_name='ticket', name='customer_email', field=models.EmailField(blank=True, max_length=254, null=True)),
        migrations.AddField(model_name='ticket', name='rejection_reason', field=models.TextField(blank=True, null=True)),
        migrations.AddField(model_name='ticket', name='service_type', field=models.CharField(blank=True, max_length=50, null=True)),
        migrations.AddField(model_name='ticket', name='updated_at', field=models.DateTimeField(auto_now=True, null=True)),
        migrations.AlterField(model_name='ticket', name='status', field=models.CharField(choices=[('New', 'New'), ('Assigned', 'Assigned'), ('In Progress', 'In Progress'), ('Pending Approval', 'Pending Approval'), ('Complete', 'Complete'), ('Rejected', 'Rejected')], default='New', max_length=30)),
        migrations.RunPython(seed_roles_and_permissions, migrations.RunPython.noop),
    ]
