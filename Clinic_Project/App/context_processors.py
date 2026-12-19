from django.conf import settings
from django.core.cache import cache

from .models import *

CACHE_SECONDS = 5

COUNTERS = {
    'Reception': ('medication_pays_count', 'lab_requests_count'),
    'Nurse': ('nurseNewvisitcount', 'medicationCount','otherNurseCount'),
    'Doctor': ('doctorVisitCount',),
    'Lab' : ('otherLabCount',),
}

_QUERIES = {
    'medication_pays_count': lambda: Medication.objects.filter(status='not_paid').count(),
    'lab_requests_count': lambda: LabRequest.objects.filter(status='not_paid').values('visit').distinct().count(),
    'nurseNewvisitcount': lambda: Visit.objects.filter(status='nurse').count(),
    'medicationCount': lambda: Medication.objects.filter(status='paid', is_administered=False).count(),
    'doctorVisitCount': lambda: Visit.objects.filter(status='doctor').count(),
    'otherLabCount' : lambda: OtherPayment.objects.filter(type = 'laboratory', status = 'waiting').count(),
    'otherNurseCount' : lambda: OtherPayment.objects.filter(type = 'medication', status = 'waiting').count()
}


def _count(key):
    cache_key = f'badge:{key}'
    value = cache.get(cache_key)
    if value is None:
        value = _QUERIES[key]()
        cache.set(cache_key, value, CACHE_SECONDS)
    return value


def reception_counts(request):
    user = getattr(request, 'user', None)
    if user is None or not user.is_authenticated:
        return {}

    role_key = f'roles:{user.pk}'
    roles = cache.get(role_key)
    if roles is None:
        roles = list(user.groups.filter(name__in=COUNTERS).values_list('name', flat=True))
        cache.set(role_key, roles, 60)

    keys = {k for r in roles for k in COUNTERS[r]}
    return {k: _count(k) for k in keys}


def session_timing(request):
    """Expose the timing settings (in milliseconds) to the layout templates."""
    return {
        'idle_logout_ms': settings.IDLE_LOGOUT_MINUTES * 60 * 1000,
        'heartbeat_interval_ms': settings.HEARTBEAT_INTERVAL_SECONDS * 1000,
    }
