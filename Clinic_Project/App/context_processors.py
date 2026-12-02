from .models import *


def reception_counts(request):
    if not request.user.is_authenticated:
        return {}

    medication_pays = Medication.objects.filter(
        status='not_paid'
    ).count()

    lab_requests = LabRequest.objects.filter(status='not_paid').values('visit').distinct().count()
    nurseNewvisitcount = Visit.objects.filter(status = 'nurse').count()
    medicationCount = Medication.objects.filter(status = 'paid', is_administered = False).count()
    doctorVisitCount = Visit.objects.filter(status = 'doctor').count()
    



    return {
        'medication_pays_count': medication_pays,
        'lab_requests_count': lab_requests,
        'nurseNewvisitcount' : nurseNewvisitcount,
        'medicationCount' : medicationCount,
        'doctorVisitCount' : doctorVisitCount,
    }