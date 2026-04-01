import os
import secrets
from io import BytesIO

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import User
from django.core import signing
from django.core.mail import EmailMessage, EmailMultiAlternatives, send_mail
from django.db.models import Count
from django.http import FileResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.text import slugify
from django.utils.timezone import is_naive, make_aware
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from .forms import RoleForm
from .models import (
    PasswordResetAudit,
    ProcessLog,
    QCReport,
    QCReportPhoto,
    RegistrationInvite,
    Role,
    Ticket,
    UnscheduledFT,
    UserProfile,
    Valuation,
)
from .utils import log_event, permission_required, user_has_permission


def _invite_minutes_left(invite):
    if not invite.expires_at:
        return 0
    return max(0, int((invite.expires_at - timezone.now()).total_seconds() // 60))


def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        username = (request.POST.get("username") or "").strip()
        password = request.POST.get("password") or ""
        user = authenticate(request, username=username, password=password)

        if user is None and "@" in username:
            linked_user = User.objects.filter(email__iexact=username).first()
            if linked_user:
                user = authenticate(request, username=linked_user.username, password=password)

        if user is not None:
            login(request, user)
            messages.success(request, f"Welcome back, {user.first_name or user.username}.")
            return redirect("dashboard")

        log_event("auth", "login", "Failed login attempt", level="WARNING", details=f"username={username}")
        messages.error(request, "Invalid email/username or password.")

    return render(request, "IMS/login.html")


def logout_view(request):
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect("login")


def _resolve_invite(token):
    token = (token or "").strip()
    if not token:
        return None

    try:
        payload = signing.loads(
            token,
            salt="eezy-register",
            max_age=settings.INVITE_EXPIRY_MINUTES * 60,
        )
    except signing.SignatureExpired:
        return None
    except signing.BadSignature:
        return None

    invite_token = str(payload.get("token") or "").strip()
    invite_email = (payload.get("email") or "").strip()

    if not invite_token or not invite_email:
        return None

    invite = (
        RegistrationInvite.objects.filter(
            token=invite_token,
            email__iexact=invite_email,
            is_used=False,
        )
        .select_related("role")
        .first()
    )

    if not invite:
        return None

    if invite.signed_token != token:
        return None

    if not invite.expires_at or invite.expires_at <= timezone.now():
        return None

    return invite


def register_view(request):
    token = (request.GET.get("token") or request.POST.get("token") or "").strip()
    invite = _resolve_invite(token)

    if not invite:
        messages.error(request, "This registration link is invalid, expired, or has already been used.")
        return redirect("login")

    invite_role = invite.role
    invite_email = (invite.email or "").strip().lower()

    if request.method == "POST":
        first_name = (request.POST.get("first_name") or "").strip()
        last_name = (request.POST.get("last_name") or "").strip()
        password = request.POST.get("password") or ""
        re_password = request.POST.get("re_password") or ""
        email = (request.POST.get("email") or "").strip().lower()

        if not all([first_name, last_name, password, re_password, email]):
            messages.error(request, "All fields are required.")
        elif email != invite_email:
            messages.error(request, "You must register using the invited email address.")
        elif password != re_password:
            messages.error(request, "Passwords do not match.")
        elif User.objects.filter(username__iexact=email).exists() or User.objects.filter(email__iexact=email).exists():
            messages.error(request, "A user with this email already exists.")
        else:
            user = User.objects.create_user(
                username=email,
                email=email,
                password=password,
                first_name=first_name,
                last_name=last_name,
                is_staff=bool(invite_role and invite_role.name in ["Admin", "QC Admin"]),
            )

            profile, _ = UserProfile.objects.get_or_create(user=user)
            profile.role = invite_role
            profile.must_change_password = False
            profile.save()

            invite.is_used = True
            invite.save(update_fields=["is_used"])

            log_event("users", "register", f"Invite used by {email}", user=user)

            messages.success(request, "Registration complete. You can now sign in.")
            return redirect("login")

    return render(
        request,
        "IMS/register.html",
        {
            "invite_email": invite_email,
            "invite_role": invite_role.name if invite_role else "User",
            "email": invite_email,
            "token": token,
        },
    )


@login_required
@permission_required("view_dashboard")
def dashboard(request):
    is_qc_only = user_has_permission(request.user, "view_assigned_jobs") and not any(
        [
            user_has_permission(request.user, "assign_tickets"),
            user_has_permission(request.user, "manage_users"),
            user_has_permission(request.user, "view_reports"),
            user_has_permission(request.user, "approve_qc_report"),
        ]
    )

    if is_qc_only:
        return redirect("qc_jobs")

    tickets = (
        Ticket.objects.select_related("assigned_to", "approval_by", "created_by", "assigned_by")
        .all()
        .order_by("-id")
    )

    stats = {status: 0 for status, _ in Ticket.STATUS_CHOICES}
    for row in tickets.values("status").annotate(total=Count("id")):
        stats[row["status"]] = row["total"]

    qc_users = (
        User.objects.filter(profile__role__permissions__code="submit_qc_report", is_active=True)
        .distinct()
        .order_by("first_name", "last_name", "username")
    )

    return render(
        request,
        "IMS/dashboard.html",
        {"tickets": tickets, "stats": stats, "qc_users": qc_users},
    )


@login_required
@permission_required("log_issue")
def log_issue_view(request):
    if request.method == "POST":
        registration = (request.POST.get("registration") or "").strip().upper()
        customer_name = (request.POST.get("customer_name") or "").strip()
        phone_number = (request.POST.get("phone_number") or request.POST.get("phone") or "").strip()
        customer_email = (request.POST.get("customer_email") or request.POST.get("email") or "").strip()
        location = (request.POST.get("location") or "").strip()
        service_type = (request.POST.get("service_type") or "").strip()
        customer_complaint = (request.POST.get("notes") or request.POST.get("customer_complaint") or "").strip()

        if not registration:
            messages.error(request, "Registration is required.")
            return redirect("log_issue")

        if not service_type:
            messages.error(request, "Service type is required.")
            return redirect("log_issue")

        ticket = Ticket.objects.create(
            registration=registration,
            customer_name=customer_name,
            phone_number=phone_number,
            customer_email=customer_email,
            location=location,
            service_type=service_type,
            customer_complaint=customer_complaint,
            created_by=request.user,
            status=Ticket.STATUS_NEW,
        )
        log_event("tickets", "create", f"Ticket logged for {registration}", ticket=ticket, user=request.user)
        messages.success(request, f"Ticket #{ticket.id} logged successfully.")
        return redirect("dashboard")

    return render(request, "IMS/log_issue.html")


@login_required
@permission_required("assign_tickets")
def assign_ticket(request):
    if request.method != "POST":
        messages.error(request, "Invalid request method.")
        return redirect("dashboard")

    ticket_id = (request.POST.get("ticket_id") or "").strip()
    assigned_to_id = (request.POST.get("assigned_to") or "").strip()
    location = (request.POST.get("location") or "").strip()
    service_type = (request.POST.get("service_type") or "").strip()
    appointment_time_raw = (request.POST.get("appointment_time") or "").strip()
    qc_comment = (request.POST.get("qc_comment") or "").strip()

    if not ticket_id:
        messages.error(request, "Please click the assign icon on a ticket first.")
        return redirect("dashboard")

    if not assigned_to_id:
        messages.error(request, "Please select a QC user.")
        return redirect("dashboard")

    ticket = get_object_or_404(Ticket, id=int(ticket_id))
    assignee = get_object_or_404(User, id=int(assigned_to_id), is_active=True)

    ticket.assigned_to = assignee
    ticket.assigned_by = request.user
    ticket.qc_comment = qc_comment

    if location:
        ticket.location = location
    if service_type:
        ticket.service_type = service_type
    if appointment_time_raw:
        parsed_dt = parse_datetime(appointment_time_raw)
        if parsed_dt is not None:
            if is_naive(parsed_dt):
                parsed_dt = make_aware(parsed_dt)
            ticket.appointment_time = parsed_dt

    ticket.status = Ticket.STATUS_ASSIGNED
    ticket.save()

    log_event(
        "tickets",
        "assign",
        f"Ticket assigned to {assignee.username}",
        ticket=ticket,
        user=request.user,
        details=f"qc_comment={qc_comment}" if qc_comment else None,
    )

    messages.success(request, f"Ticket #{ticket.id} assigned to {assignee.get_full_name() or assignee.username}.")
    return redirect("dashboard")


@login_required
@permission_required("view_assigned_jobs")
def qc_jobs(request):
    tickets = Ticket.objects.filter(assigned_to=request.user).select_related("assigned_by")

    submitted_count = QCReport.objects.filter(qc_user=request.user).count()
    pending_review_count = QCReport.objects.filter(qc_user=request.user, status=QCReport.STATUS_SUBMITTED).count()
    awaiting_report_count = tickets.exclude(status__in=[Ticket.STATUS_PENDING_APPROVAL, Ticket.STATUS_COMPLETE]).count()

    return render(
        request,
        "IMS/qc_jobs.html",
        {
            "tickets": tickets.exclude(status=Ticket.STATUS_COMPLETE),
            "submitted_count": submitted_count,
            "pending_review_count": pending_review_count,
            "awaiting_report_count": awaiting_report_count,
        },
    )


@login_required
@permission_required("submit_qc_report")
def submit_qc_report(request, ticket_id):
    ticket = get_object_or_404(Ticket, id=ticket_id, assigned_to=request.user)
    existing_report = ticket.latest_report

    if request.method == "POST":
        try:
            report = QCReport.objects.create(
                ticket=ticket,
                qc_user=request.user,
                diagnosis=(request.POST.get("diagnosis") or "").strip(),
                findings=(request.POST.get("findings") or "").strip(),
                actions_taken=(request.POST.get("actions_taken") or "").strip(),
                recommendations=(request.POST.get("recommendations") or "").strip(),
                qc_admin_notes=(request.POST.get("qc_admin_notes") or "").strip(),
                status=QCReport.STATUS_SUBMITTED,
            )

            photo_map = {
                "photo_1": "Vehicle Overview",
                "photo_2": "Damage / Close-up",
                "photo_3": "Interior / Dashboard",
                "photo_4": "Extra Evidence",
            }
            for field, caption in photo_map.items():
                photo = request.FILES.get(field)
                if photo:
                    QCReportPhoto.objects.create(report=report, image=photo, caption=caption)

            ticket.status = Ticket.STATUS_PENDING_APPROVAL
            ticket.save(update_fields=["status", "updated_at"])
            log_event(
                "reports",
                "submit",
                f"QC report submitted with {report.photos.count()} photo(s)",
                ticket=ticket,
                user=request.user,
            )
            messages.success(request, f"QC report submitted for ticket #{ticket.id}.")
            return redirect("qc_jobs")
        except Exception as exc:
            log_event(
                "reports",
                "submit",
                "QC report submission failed",
                level="ERROR",
                ticket=ticket,
                user=request.user,
                details=str(exc),
            )
            messages.error(request, f"Failed to submit report: {exc}")

    return render(
        request,
        "IMS/qc_submit.html",
        {"ticket": ticket, "existing_report": existing_report},
    )


@login_required
@permission_required("approve_qc_report")
def review_reports(request):
    reports = QCReport.objects.select_related("ticket", "qc_user").filter(status=QCReport.STATUS_SUBMITTED)
    return render(request, "IMS/review_reports.html", {"reports": reports})


@login_required
@permission_required("approve_qc_report")
def review_report_action(request, report_id, action):
    report = get_object_or_404(QCReport.objects.select_related("ticket"), id=report_id)
    ticket = report.ticket
    comment = (request.POST.get("review_comment") or "").strip()

    report.reviewer = request.user
    report.review_comment = comment

    if action == "approve":
        report.status = QCReport.STATUS_APPROVED
        ticket.status = Ticket.STATUS_COMPLETE
        ticket.approval_by = request.user
        ticket.rejection_reason = ""

        ticket.save(update_fields=["status", "approval_by", "rejection_reason", "updated_at"])
        report.save(update_fields=["reviewer", "review_comment", "status", "updated_at"])

        _email_completed_report(request, ticket, report)
        log_event("reports", "approve", "QC report approved", ticket=ticket, user=request.user)
        messages.success(request, f"Report for ticket #{ticket.id} approved.")

    elif action == "reject":
        report.status = QCReport.STATUS_REJECTED
        ticket.status = Ticket.STATUS_REJECTED
        ticket.rejection_reason = comment or "Rejected by reviewer"

        ticket.save(update_fields=["status", "rejection_reason", "updated_at"])
        report.save(update_fields=["reviewer", "review_comment", "status", "updated_at"])

        log_event("reports", "reject", ticket.rejection_reason, level="WARNING", ticket=ticket, user=request.user)
        messages.warning(request, f"Report for ticket #{ticket.id} rejected.")

    return redirect("review_reports")


@login_required
@permission_required("view_reports")
def reports_view(request):
    tickets = Ticket.objects.filter(status=Ticket.STATUS_COMPLETE).select_related("assigned_to", "approval_by")
    return render(request, "IMS/reports.html", {"tickets": tickets})


@login_required
@permission_required("export_report_pdf")
def export_report_pdf(request, ticket_id):
    ticket = get_object_or_404(Ticket, id=ticket_id)
    report = ticket.latest_report

    try:
        buffer = _build_pdf(ticket, report)
        filename = f"{slugify(ticket.registration or f'ticket-{ticket.id}')}_report.pdf"
        log_event("reports", "export_pdf", f"Exported {filename}", ticket=ticket, user=request.user)
        return FileResponse(buffer, as_attachment=True, filename=filename)
    except Exception as exc:
        log_event(
            "reports",
            "export_pdf",
            "PDF generation failed",
            level="ERROR",
            ticket=ticket,
            user=request.user,
            details=str(exc),
        )
        messages.error(request, f"Failed to export PDF: {exc}")
        return redirect("reports")


@login_required
@permission_required("manage_users")
def admin_users_view(request):
    generated_link = request.session.pop("generated_invite_link", None)

    if request.method == "POST" and request.POST.get("send_link"):
        email = (request.POST.get("email") or "").strip().lower()
        role = get_object_or_404(Role, id=request.POST.get("role_id"))

        active_invite = RegistrationInvite.objects.filter(
            email=email,
            is_used=False,
            expires_at__gt=timezone.now(),
        ).first()

        if active_invite:
            generated_link = request.build_absolute_uri(
                reverse("register") + f"?token={active_invite.signed_token}"
            )
            request.session["generated_invite_link"] = generated_link
            minutes_left = _invite_minutes_left(active_invite)
            messages.warning(
                request,
                f"A pending invite already exists for {email}. It expires in about {minutes_left} minute(s).",
            )
            log_event(
                "users",
                "invite_pending",
                f"Invite not regenerated for {email}",
                level="WARNING",
                user=request.user,
            )
            return redirect("admin_users")

        invite, _ = RegistrationInvite.objects.update_or_create(
            email=email,
            defaults={
                "role": role,
                "is_used": False,
                "invited_by": request.user,
            },
        )

        signed_token = signing.dumps(
            {"token": str(invite.token), "email": invite.email},
            salt="eezy-register",
        )

        invite.signed_token = signed_token
        invite.expires_at = timezone.now() + timezone.timedelta(minutes=settings.INVITE_EXPIRY_MINUTES)
        invite.save(update_fields=["role", "is_used", "invited_by", "signed_token", "expires_at"])

        generated_link = request.build_absolute_uri(reverse("register") + f"?token={signed_token}")
        request.session["generated_invite_link"] = generated_link

        try:
            _send_invite_email(invite, generated_link)
            log_event("users", "invite_created", f"Invite generated for {email}", user=request.user)
            messages.success(request, "Invite link generated, displayed on screen, and emailed.")
        except Exception as exc:
            log_event(
                "users",
                "invite_created",
                "Invite email failed",
                level="ERROR",
                user=request.user,
                details=str(exc),
            )
            messages.error(request, f"Invite generated but email sending failed: {exc}")

        return redirect("admin_users")

    users = User.objects.select_related("profile", "profile__role").order_by("-date_joined")
    roles = Role.objects.filter(is_active=True)
    return render(
        request,
        "IMS/users.html",
        {"users": users, "roles": roles, "generated_link": generated_link},
    )


@login_required
@permission_required("manage_users")
def bulk_user_action(request):
    action = request.POST.get("action")
    user_ids = request.POST.getlist("user_ids")
    queryset = User.objects.filter(id__in=user_ids).exclude(id=request.user.id)
    count = queryset.count()

    if action == "suspend":
        queryset.update(is_active=False)
        UserProfile.objects.filter(user__in=queryset).update(is_suspended=True, suspended_at=timezone.now())
        messages.warning(request, f"{count} user(s) suspended.")
    elif action == "activate":
        queryset.update(is_active=True)
        UserProfile.objects.filter(user__in=queryset).update(is_suspended=False, suspended_at=None)
        messages.success(request, f"{count} user(s) activated.")
    elif action == "delete":
        queryset.delete()
        messages.error(request, f"{count} user(s) deleted.")

    log_event("users", f"bulk_{action}", f"Bulk action affected {count} user(s)", user=request.user)
    return redirect("admin_users")


@login_required
@permission_required("manage_users")
def user_action(request, user_id, action):
    target = get_object_or_404(User, id=user_id)
    profile, _ = UserProfile.objects.get_or_create(user=target)

    if action == "suspend":
        target.is_active = False
        target.save(update_fields=["is_active"])
        profile.is_suspended = True
        profile.suspended_at = timezone.now()
        profile.save(update_fields=["is_suspended", "suspended_at"])
        messages.warning(request, f"{target.username} suspended.")

    elif action == "activate":
        target.is_active = True
        target.save(update_fields=["is_active"])
        profile.is_suspended = False
        profile.suspended_at = None
        profile.save(update_fields=["is_suspended", "suspended_at"])
        messages.success(request, f"{target.username} activated.")

    elif action == "reset-password":
        temp_password = secrets.token_urlsafe(8)
        target.password = make_password(temp_password)
        target.save(update_fields=["password"])
        profile.must_change_password = True
        profile.save(update_fields=["must_change_password"])
        PasswordResetAudit.objects.create(user=target, reset_by=request.user, temporary_password=temp_password)
        send_mail(
            "Eezy IMS Password Reset",
            f"Your temporary password is: {temp_password}\nPlease log in and change it immediately.",
            settings.DEFAULT_FROM_EMAIL,
            [target.email],
            fail_silently=True,
        )
        messages.success(request, f"Temporary password generated for {target.username} and emailed.")

    elif action == "delete":
        if target == request.user:
            messages.error(request, "You cannot delete your own account.")
            return redirect("admin_users")
        username = target.username
        target.delete()
        messages.error(request, f"{username} deleted.")

    log_event(
        "users",
        action,
        f"User action executed on {target.username if action != 'delete' else user_id}",
        user=request.user,
    )
    return redirect("admin_users")


@login_required
@permission_required("manage_users")
def update_user_role(request, user_id):
    target = get_object_or_404(User, id=user_id)
    role = get_object_or_404(Role, id=request.POST.get("role_id"))

    profile, _ = UserProfile.objects.get_or_create(user=target)
    profile.role = role
    profile.save(update_fields=["role"])

    target.is_staff = role.name in ["Admin", "QC Admin"]
    target.save(update_fields=["is_staff"])

    log_event("users", "change_role", f"{target.username} updated to role {role.name}", user=request.user)
    messages.success(request, f"{target.username} updated to role {role.name}.")
    return redirect("admin_users")


@login_required
@permission_required("manage_roles")
def role_list(request):
    roles = Role.objects.prefetch_related("permissions").all()
    return render(request, "IMS/roles.html", {"roles": roles})


@login_required
@permission_required("manage_roles")
def role_create(request):
    form = RoleForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Role created successfully.")
        return redirect("role_list")

    return render(request, "IMS/role_form.html", {"form": form, "mode": "Create"})


@login_required
@permission_required("manage_roles")
def role_edit(request, role_id):
    role = get_object_or_404(Role, id=role_id)
    form = RoleForm(request.POST or None, instance=role)

    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Role updated successfully.")
        return redirect("role_list")

    return render(request, "IMS/role_form.html", {"form": form, "mode": "Edit", "role": role})


@login_required
@permission_required("manage_roles")
def role_delete(request, role_id):
    role = get_object_or_404(Role, id=role_id)

    if role.is_system:
        messages.error(request, "System roles cannot be deleted.")
    else:
        role.delete()
        messages.success(request, "Role deleted.")

    return redirect("role_list")


@login_required
@permission_required("view_logs")
def logs_view(request):
    logs = ProcessLog.objects.select_related("ticket", "user")[:200]
    return render(request, "IMS/logs.html", {"logs": logs})


@login_required
def fetch_external_vehicle(request):
    reg_no = (request.GET.get("reg_no") or "").strip().upper()
    service = (request.GET.get("service") or "valuation").strip().lower()

    if not reg_no:
        return JsonResponse({"success": False, "message": "Registration number is required."}, status=400)

    try:
        if service == "tracking":
            record = UnscheduledFT.objects.using("external_db").filter(reg_no__iexact=reg_no).first()
            if record:
                return JsonResponse(
                    {
                        "success": True,
                        "customer_name": record.cust_name,
                        "phone": record.phone,
                        "email": record.email or "",
                    }
                )
        else:
            record = Valuation.objects.using("external_db").filter(registration_id__iexact=reg_no).first()
            if record:
                full_name = " ".join(part for part in [record.f_name, record.l_name] if part)
                return JsonResponse(
                    {
                        "success": True,
                        "customer_name": full_name,
                        "phone": record.phone,
                        "email": record.email or "",
                    }
                )
    except Exception as exc:
        log_event(
            "external",
            "fetch_vehicle",
            "External vehicle lookup failed",
            level="ERROR",
            user=request.user if request.user.is_authenticated else None,
            details=str(exc),
        )
        return JsonResponse({"success": False, "message": str(exc)}, status=500)

    return JsonResponse({"success": False, "message": "No matching record found."}, status=404)


def _send_invite_email(invite, generated_link):
    subject = "EEZY QC IMS Registration Invite"
    role_name = invite.role.name if invite.role else "User"
    branded_from = getattr(settings, "INVITE_FROM_EMAIL", None) or f"EEZY QC IMS <{settings.DEFAULT_FROM_EMAIL}>"

    context = {
        "invite": invite,
        "generated_link": generated_link,
        "role_name": role_name,
    }
    text_body = render_to_string("IMS/emails/invite_created.txt", context)
    html_body = render_to_string("IMS/emails/invite_created.html", context)

    email = EmailMultiAlternatives(
        subject=subject,
        body=text_body,
        from_email=branded_from,
        to=[invite.email],
    )
    email.attach_alternative(html_body, "text/html")
    email.send(fail_silently=False)


def _pdf_line(p, value, x, y, width=78):
    text = str(value or "-")
    chunks = [text[i:i + width] for i in range(0, len(text), width)] or ["-"]

    for chunk in chunks:
        p.drawString(x, y, chunk)
        y -= 13

    return y


def _draw_report_header(p, y):
    logo_path = os.path.join(settings.BASE_DIR, "IMS", "static", "IMS", "img", "logo-primary.png")
    logo_mark_path = os.path.join(settings.BASE_DIR, "IMS", "static", "IMS", "img", "logo-mark.png")

    if os.path.exists(logo_path):
        p.drawImage(ImageReader(logo_path), 40, y - 10, width=90, height=40, preserveAspectRatio=True, mask="auto")
    if os.path.exists(logo_mark_path):
        p.drawImage(ImageReader(logo_mark_path), 490, y - 8, width=50, height=38, preserveAspectRatio=True, mask="auto")

    p.setFont("Helvetica-Bold", 14)
    p.drawString(145, y + 12, "EEZY QC IMS")
    p.setFont("Helvetica", 10)
    p.drawString(145, y - 2, "Completed QC Report")
    return y - 28


def _render_photos(p, photos, y):
    photos = list(photos[:4])
    if not photos:
        return y

    p.setFont("Helvetica-Bold", 11)
    p.drawString(42, y, "Photo Evidence")
    y -= 12

    x_positions = [42, 300]
    box_w = 220
    box_h = 135
    current_x_index = 0
    row_start_y = y

    for index, photo in enumerate(photos, start=1):
        x = x_positions[current_x_index]
        current_y = row_start_y
        if current_y < 170:
            p.showPage()
            row_start_y = 740
            current_y = row_start_y

        p.rect(x, current_y - box_h, box_w, box_h)
        try:
            p.drawImage(
                ImageReader(photo.image.path),
                x + 4,
                current_y - box_h + 4,
                width=box_w - 8,
                height=box_h - 24,
                preserveAspectRatio=True,
                mask="auto",
            )
        except Exception:
            p.setFont("Helvetica", 9)
            p.drawString(x + 8, current_y - 18, "Image preview unavailable")

        p.setFont("Helvetica", 9)
        p.drawString(x + 6, current_y - box_h - 10, f"{index}. {photo.caption or 'Photo'}")

        if current_x_index == 1:
            row_start_y -= 175
            current_x_index = 0
        else:
            current_x_index = 1

    return row_start_y - 10 if current_x_index == 0 else row_start_y - 175


def _build_pdf(ticket, report):
    buffer = BytesIO()
    p = canvas.Canvas(buffer, pagesize=A4)
    _, height = A4
    y = _draw_report_header(p, height - 55)

    p.setTitle(f"EEZY QC IMS Report {ticket.registration or ticket.id}")

    rows = [
        ("Report Ref", ticket.registration or f"Ticket {ticket.id}"),
        ("Status", ticket.status),
        ("Registration", ticket.registration or "-"),
        ("Customer", ticket.customer_name or "-"),
        ("Phone", ticket.phone_number or "-"),
        ("Email", ticket.customer_email or "-"),
        ("Location", ticket.location or "-"),
        ("Service Type", ticket.service_type or "-"),
        ("Complaint", ticket.customer_complaint or "-"),
        ("QC Comment", ticket.qc_comment or "-"),
        ("Assigned QC", (ticket.assigned_to.get_full_name() if ticket.assigned_to else "-") or "-"),
        ("Approved By", (ticket.approval_by.get_full_name() if ticket.approval_by else "-") or "-"),
        ("Diagnosis", getattr(report, "diagnosis", "-") or "-"),
        ("Findings", getattr(report, "findings", "-") or "-"),
        ("Actions Taken", getattr(report, "actions_taken", "-") or "-"),
        ("Recommendations", getattr(report, "recommendations", "-") or "-"),
        ("QC Admin Notes", getattr(report, "qc_admin_notes", "-") or "-"),
        ("Reviewer Comment", getattr(report, "review_comment", "-") or "-"),
        ("Generated", timezone.localtime().strftime("%Y-%m-%d %H:%M")),
    ]

    for label, value in rows:
        if y < 90:
            p.showPage()
            y = _draw_report_header(p, height - 55)

        p.setFont("Helvetica-Bold", 10)
        p.drawString(42, y, f"{label}:")
        p.setFont("Helvetica", 10)
        y = _pdf_line(p, value, 150, y)
        y -= 3

    y -= 6
    _render_photos(p, report.photos.all() if report else [], y)

    p.showPage()
    p.save()
    buffer.seek(0)
    return buffer


def _email_completed_report(request, ticket, report):
    recipient = ticket.customer_email or "dansonmbuthia1234@gmail.com"
    pdf_buffer = _build_pdf(ticket, report)
    pdf_bytes = pdf_buffer.getvalue()

    if not pdf_bytes:
        messages.error(request, f"PDF generation failed for ticket #{ticket.id}.")
        return

    filename = f"{slugify(ticket.registration or f'ticket-{ticket.id}')}_report.pdf"
    body = (
        f"Hello,\n\n"
        f"Please find attached the completed QC report for vehicle {ticket.registration or '-'}.\n"
        f"System URL: {request.build_absolute_uri(reverse('login'))}\n\n"
        f"Regards,\nEEZY QC IMS"
    )

    email = EmailMessage(
        subject=f"EEZY QC IMS Completed Report - {ticket.registration or ticket.id}",
        body=body,
        from_email=getattr(settings, "INVITE_FROM_EMAIL", None) or settings.DEFAULT_FROM_EMAIL,
        to=[recipient],
    )
    email.attach(filename, pdf_bytes, "application/pdf")
    email.send(fail_silently=False)

    messages.success(request, f"Report emailed successfully to {recipient}.")