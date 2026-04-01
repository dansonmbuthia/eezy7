import os
import uuid
from django.conf import settings
from django.contrib.auth.models import User
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone


def qc_report_photo_upload_to(instance, filename):
    registration = (
        getattr(instance.report.ticket, "registration", "unregistered")
        or "unregistered"
    ).strip().upper().replace("/", "-")
    ts = timezone.now().strftime("%Y%m%d%H%M%S")
    return os.path.join("qc_reports", registration, f"{ts}_{filename}")


class Product(models.Model):
    name = models.CharField(max_length=200)
    sku = models.CharField(max_length=50, unique=True)
    quantity = models.IntegerField(default=0)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Permission(models.Model):
    CATEGORY_CHOICES = [
        ("dashboard", "Dashboard"),
        ("tickets", "Tickets"),
        ("qc", "QC"),
        ("reports", "Reports"),
        ("users", "Users"),
        ("roles", "Roles"),
        ("settings", "Settings"),
        ("logs", "Logs"),
    ]

    name = models.CharField(max_length=120)
    code = models.CharField(max_length=80, unique=True)
    category = models.CharField(max_length=30, choices=CATEGORY_CHOICES)
    description = models.TextField(blank=True, null=True)
    is_system = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["category", "name"]

    def __str__(self):
        return self.name


class Role(models.Model):
    name = models.CharField(max_length=80, unique=True)
    description = models.TextField(blank=True, null=True)
    is_system = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    permissions = models.ManyToManyField(
        Permission,
        blank=True,
        related_name="roles",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def has_permission(self, code):
        return self.permissions.filter(code=code).exists()


class UserProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    role = models.ForeignKey(
        Role,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="users",
    )
    must_change_password = models.BooleanField(default=False)
    is_suspended = models.BooleanField(default=False)
    suspended_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.username} profile"

    @property
    def role_name(self):
        return self.role.name if self.role else "Unassigned"

    def has_permission(self, code):
        return bool(self.role and self.role.has_permission(code))


class RegistrationInvite(models.Model):
    email = models.EmailField(unique=True)
    role = models.ForeignKey(
        Role,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="invites",
    )
    token = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    signed_token = models.TextField(blank=True, null=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    is_used = models.BooleanField(default=False)
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        status = "Used" if self.is_used else "Pending"
        role_name = self.role.name if self.role else "No Role"
        return f"Invite for {self.email} [{role_name}] ({status})"

    @property
    def is_pending(self):
        return bool(
            not self.is_used
            and self.expires_at
            and self.expires_at > timezone.now()
        )


class Ticket(models.Model):
    STATUS_NEW = "New"
    STATUS_ASSIGNED = "Assigned"
    STATUS_IN_PROGRESS = "In Progress"
    STATUS_PENDING_APPROVAL = "Pending Approval"
    STATUS_COMPLETE = "Complete"
    STATUS_REJECTED = "Rejected"

    STATUS_CHOICES = [
        (STATUS_NEW, STATUS_NEW),
        (STATUS_ASSIGNED, STATUS_ASSIGNED),
        (STATUS_IN_PROGRESS, STATUS_IN_PROGRESS),
        (STATUS_PENDING_APPROVAL, STATUS_PENDING_APPROVAL),
        (STATUS_COMPLETE, STATUS_COMPLETE),
        (STATUS_REJECTED, STATUS_REJECTED),
    ]

    registration = models.CharField(max_length=20, null=True, blank=True)
    customer_name = models.CharField(max_length=200, null=True, blank=True)
    phone_number = models.CharField(max_length=20, null=True, blank=True)
    customer_email = models.EmailField(blank=True, null=True)
    location = models.CharField(max_length=200, null=True, blank=True)
    service_type = models.CharField(max_length=50, blank=True, null=True)
    appointment_time = models.DateTimeField(blank=True, null=True)
    customer_complaint = models.TextField(null=True, blank=True)
    qc_comment = models.TextField(blank=True, null=True)
    status = models.CharField(
        max_length=30,
        choices=STATUS_CHOICES,
        default=STATUS_NEW,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_tickets",
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_tickets",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="delegated_tickets",
    )
    approval_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_tickets",
    )
    rejection_reason = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Ticket {self.id} - {self.registration}"

    @property
    def latest_report(self):
        return self.qc_reports.order_by("-created_at").first()


class QCReport(models.Model):
    STATUS_DRAFT = "Draft"
    STATUS_SUBMITTED = "Submitted"
    STATUS_APPROVED = "Approved"
    STATUS_REJECTED = "Rejected"

    STATUS_CHOICES = [
        (STATUS_DRAFT, "Draft"),
        (STATUS_SUBMITTED, "Submitted"),
        (STATUS_APPROVED, "Approved"),
        (STATUS_REJECTED, "Rejected"),
    ]

    ticket = models.ForeignKey(
        Ticket,
        on_delete=models.CASCADE,
        related_name="qc_reports",
    )
    qc_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="qc_reports",
    )
    diagnosis = models.TextField(blank=True, null=True)
    findings = models.TextField(blank=True, null=True)
    actions_taken = models.TextField(blank=True, null=True)
    recommendations = models.TextField(blank=True, null=True)
    qc_admin_notes = models.TextField(blank=True, null=True)
    remarks = models.TextField(blank=True, null=True)
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_DRAFT,
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_qc_reports",
    )
    review_comment = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        parts = [
            self.diagnosis,
            self.findings,
            self.actions_taken,
            self.recommendations,
            self.qc_admin_notes,
        ]
        self.remarks = "\n\n".join(
            [part.strip() for part in parts if part and part.strip()]
        )
        super().save(*args, **kwargs)


class QCReportPhoto(models.Model):
    report = models.ForeignKey(
        QCReport,
        on_delete=models.CASCADE,
        related_name="photos",
    )
    image = models.ImageField(upload_to=qc_report_photo_upload_to)
    caption = models.CharField(max_length=200, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)


class PasswordResetAudit(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="password_resets",
    )
    reset_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="password_reset_actions",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    temporary_password = models.CharField(max_length=128)


class ProcessLog(models.Model):
    LEVEL_INFO = "INFO"
    LEVEL_WARNING = "WARNING"
    LEVEL_ERROR = "ERROR"

    LEVEL_CHOICES = [
        (LEVEL_INFO, "Info"),
        (LEVEL_WARNING, "Warning"),
        (LEVEL_ERROR, "Error"),
    ]

    module = models.CharField(max_length=80)
    action = models.CharField(max_length=120)
    level = models.CharField(
        max_length=20,
        choices=LEVEL_CHOICES,
        default=LEVEL_INFO,
    )
    ticket = models.ForeignKey(
        Ticket,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="logs",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="process_logs",
    )
    message = models.TextField()
    details = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.level} - {self.module} - {self.action}"


class Valuation(models.Model):
    registration_id = models.CharField(
        max_length=20,
        primary_key=True,
        db_column="registration_id",
    )
    f_name = models.CharField(max_length=100, db_column="f_name")
    l_name = models.CharField(max_length=100, db_column="l_name", null=True)
    phone = models.CharField(max_length=20, db_column="phone")
    email = models.CharField(max_length=255, db_column="email", null=True)

    class Meta:
        managed = False
        db_table = "valuation"


class UnscheduledFT(models.Model):
    reg_no = models.CharField(
        max_length=20,
        primary_key=True,
        db_column="registration_id",
    )
    cust_name = models.CharField(max_length=100, db_column="f_name")
    phone = models.CharField(max_length=20, db_column="phone")
    email = models.CharField(max_length=255, db_column="email", null=True)

    class Meta:
        managed = False
        db_table = "unscheduled_ft"


@receiver(post_save, sender=User)
def create_or_update_user_profile(sender, instance, created, **kwargs):
    profile, _ = UserProfile.objects.get_or_create(user=instance)
    if created and not profile.role:
        default_role = Role.objects.filter(name__iexact="User").first()
        if default_role:
            profile.role = default_role
            profile.save(update_fields=["role"])