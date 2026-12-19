from functools import wraps
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import OperationalError
from django.shortcuts import redirect
from django.utils import timezone

from .models import RoleSession

# The owner of a role session is only logged out after this much inactivity.
# (Another user may take the role over sooner - see ROLE_STALE_TIMEOUT_MINUTES
# in settings and login_view.)
SESSION_TIMEOUT = timedelta(minutes=settings.IDLE_LOGOUT_MINUTES)
TOUCH_INTERVAL = timedelta(seconds=settings.ROLE_TOUCH_INTERVAL_SECONDS)


def _check(request, allowed_roles):
    """Return None if access is fine, otherwise a redirect response.

    Uses ONE query for the user's group names and ONE for the role session.
    """
    user_roles = set(
        request.user.groups.filter(name__in=allowed_roles)
        .values_list('name', flat=True)
    )

    if not user_roles:
        raise PermissionDenied

    role_session = RoleSession.objects.filter(
        role__in=user_roles,
        user=request.user,
        session_key=request.session.session_key,
    ).first()

    if not role_session:
        logout(request)
        return redirect('login')

    now = timezone.now()

    if role_session.last_active < now - SESSION_TIMEOUT:
        role_session.delete()
        logout(request)
        return redirect('login')

    # Normal activity also keeps the role "alive", not only the heartbeat.
    # Throttled so we do not write to the database on every request.
    if role_session.last_active < now - TOUCH_INTERVAL:
        try:
            RoleSession.objects.filter(pk=role_session.pk).update(last_active=now)
        except OperationalError:
            pass  # database busy; the next heartbeat/request will refresh it

    return None


def roles_required(*roles):
    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            denied = _check(request, roles)
            if denied is not None:
                return denied
            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator


def role_required(role):
    return roles_required(role)
