from functools import wraps

from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden


def analyst_required(view_func):
    @login_required
    @wraps(view_func)
    def wrapped(request, *args, **kwargs):
        if not (request.user.is_superuser or request.user.role in {"analyst", "admin"}):
            return HttpResponseForbidden("Analyst access required.")
        return view_func(request, *args, **kwargs)

    return wrapped


def admin_required(view_func):
    @login_required
    @wraps(view_func)
    def wrapped(request, *args, **kwargs):
        if request.user.is_superuser:
            return view_func(request, *args, **kwargs)
        if request.user.role != "admin":
            return HttpResponseForbidden("Admin access required.")
        return view_func(request, *args, **kwargs)

    return wrapped
