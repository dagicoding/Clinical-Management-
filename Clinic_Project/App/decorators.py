from django.shortcuts import redirect
from functools import wraps
from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.utils import timezone
from django.contrib.auth import logout

from .models import RoleSession


def role_required(role):

    def decorator(view_func):

        @login_required
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):

            # Check user's role
            if not request.user.groups.filter(name=role).exists():
                raise PermissionDenied

            # Find this user's active role session
            role_session = RoleSession.objects.filter(
                role=role,
                user=request.user,
                session_key=request.session.session_key
            ).first()

            # No valid role session
            if not role_session:
                logout(request) 
                return redirect('login')

            # Check 30-minute timeout
            timeout = timezone.now() - timedelta(minutes=30)

            if role_session.last_active < timeout:

                role_session.delete()

                logout(request)

                return redirect('login')

            return view_func(request, *args, **kwargs)

        return wrapper

    return decorator



def roles_required(*roles):

    def decorator(view_func):

        @login_required
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):

            # Check which allowed roles the user belongs to
            user_roles = list(
                request.user.groups.filter(
                    name__in=roles
                ).values_list('name', flat=True)
            )

            if not user_roles:
                raise PermissionDenied

            # Find the user's active role session
            role_session = RoleSession.objects.filter(
                role__in=user_roles,
                user=request.user,
                session_key=request.session.session_key
            ).first()

            if not role_session:
                logout(request)
                return redirect('login')

            # Check 30-minute inactivity timeout
            timeout = timezone.now() - timedelta(minutes=30)

            if role_session.last_active < timeout:
                role_session.delete()
                logout(request)
                return redirect('login')

            return view_func(request, *args, **kwargs)

        return wrapper

    return decorator