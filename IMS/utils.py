from functools import wraps
from django.contrib import messages
from django.shortcuts import redirect
from .models import ProcessLog


def user_has_permission(user, code):
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    profile = getattr(user, "profile", None)
    if not profile or profile.is_suspended:
        return False
    return profile.has_permission(code)


def permission_required(code):
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not user_has_permission(request.user, code):
                messages.error(request, "You do not have permission to access that page.")
                return redirect("dashboard")
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator


def log_event(module, action, message, *, level="INFO", ticket=None, user=None, details=None):
    ProcessLog.objects.create(
        module=module,
        action=action,
        level=level,
        ticket=ticket,
        user=user,
        message=message,
        details=details,
    )
