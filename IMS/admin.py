from django.contrib import admin
from .models import Permission, Role, UserProfile, RegistrationInvite, Ticket, QCReport, QCReportPhoto, PasswordResetAudit


@admin.register(Permission)
class PermissionAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "category", "is_system")
    list_filter = ("category", "is_system")
    search_fields = ("name", "code")


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("name", "is_system", "is_active", "created_at")
    list_filter = ("is_system", "is_active")
    search_fields = ("name",)
    filter_horizontal = ("permissions",)


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "must_change_password", "is_suspended")
    list_filter = ("must_change_password", "is_suspended", "role")
    search_fields = ("user__username", "user__email")


admin.site.register(RegistrationInvite)
admin.site.register(Ticket)
admin.site.register(QCReport)
admin.site.register(QCReportPhoto)
admin.site.register(PasswordResetAudit)
