from django.shortcuts import get_object_or_404, render, redirect
from django.contrib.auth import authenticate, login, logout
from django.views.decorators.http import require_GET
from django.contrib.auth.models import User, Group
from django.contrib.auth.decorators import login_required 
from .decorators import role_required
from datetime import date,  timedelta, datetime, time
from itertools import groupby
from django.utils import timezone
from django.db.models import Sum
from django.contrib import messages
from django.conf import settings
from django.contrib.sessions.models import Session
from decimal import Decimal
from operator import attrgetter
from . models import *
from . forms import *
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.db.models import Count, Exists, OuterRef
from django.db import transaction, IntegrityError, OperationalError
from django.db.models.functions import Lower



ROLE_ROUTES = [
    ('Admin', 'reports'),
    ('Reception', 'patient_register'),
    ('Nurse', 'nurseOnVisit'),
    ('Doctor', 'doctorVisits'),
    ('Lab', 'labrequestview'),
]

ROLE_STALE_TIMEOUT = timedelta(minutes=settings.ROLE_STALE_TIMEOUT_MINUTES)
IDLE_LOGOUT = timedelta(minutes=settings.IDLE_LOGOUT_MINUTES)


def first_role(user):
    names = set(user.groups.values_list('name', flat=True))
    for role, url_name in ROLE_ROUTES:
        if role in names:
            return role, url_name
    return None, None


def login_view(request):

    if request.user.is_authenticated:
        role, url_name = first_role(request.user)
        if url_name:
            return redirect(url_name)

    if request.method == 'POST':

        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')

        user = authenticate(request, username=username, password=password)

        if user is None:
            return render(request, 'login/login.html',
                          {'error': 'Invalid username or password'})

        role, redirect_url = first_role(user)

        if role is None:
            return render(request, 'login/login.html',
                          {'error': 'Your account has no role assigned.'})

        busy_error = {'error': f'The {role} section is currently being used.'}

        try:
            with transaction.atomic():
                existing = RoleSession.objects.filter(role=role).first()

                if existing:
                    abandoned = existing.last_active < timezone.now() - ROLE_STALE_TIMEOUT

                    if abandoned:
                        Session.objects.filter(session_key=existing.session_key).delete()
                        existing.delete()
                    else:
                        return render(request, 'login/login.html', busy_error)

                login(request, user)

                try:
                    with transaction.atomic():
                        RoleSession.objects.create(
                            role=role,
                            user=user,
                            session_key=request.session.session_key
                        )
                except IntegrityError:
                    logout(request)
                    return render(request, 'login/login.html', busy_error)
        except OperationalError:
            return render(
                request,
                'login/login.html',
                {'error': 'The system is busy. Please try again in a moment.'}
            )

        return redirect(redirect_url)

    return render(request, 'login/login.html')


def logout_view(request):

    RoleSession.objects.filter(session_key=request.session.session_key).delete()
    logout(request)

    return redirect('login')


@require_POST
def heartbeat(request):

    if not request.user.is_authenticated:
        return JsonResponse({'status': 'logged_out'}, status=401)

    try:
        role_session = RoleSession.objects.filter(
            user=request.user,
            session_key=request.session.session_key
        ).first()

        if not role_session:
            logout(request)
            return JsonResponse({'status': 'session_expired'}, status=401)

        if role_session.last_active < timezone.now() - IDLE_LOGOUT:
            role_session.delete()
            logout(request)
            return JsonResponse({'status': 'session_expired'}, status=401)

        role_session.last_active = timezone.now()
        role_session.save(update_fields=['last_active'])
    except OperationalError:
        return JsonResponse({'status': 'busy'}, status=503)

    return JsonResponse({'status': 'active'})



@role_required('Reception')
def register_patient(request):
    servicefee = ServiceFee.objects.first()
    if request.method == "POST":
        form = PatientForm(request.POST)
        if form.is_valid():

            patient = form.save(commit=False)
            patient.dob = (timezone.localdate().year - patient.age)    
            patient.save()
            Visit.objects.create(patient=patient,status = 'nurse')
            Payment.objects.create(patient=patient, payment_type ='card', amount = servicefee.amount, status = 'paid')
            messages.success(request, 'Patient registered successfully.')

            return redirect('patient_register')

    else:
        form = PatientForm()
        context = {'form' : form, 'card' : servicefee.amount}
    return render(request, 'reception/patient_register.html', context)


@role_required('Reception')
def lab_payment_list(request):
    lab_requests = LabRequest.objects.filter(status='not_paid').select_related('visit__patient','lab_test')
    visits = {}
    for lab_request in lab_requests:
        visit_id = lab_request.visit.id
        if visit_id not in visits:visits[visit_id] = {'visit': lab_request.visit,}

    context = {'visits': visits.values()}
    return render(request,'reception/labpayment.html',context)



@role_required('Reception')
def lab_payment_detail(request, visit_id):
    visit = Visit.objects.get(id=visit_id)
    lab_requests = LabRequest.objects.filter(visit=visit,status='not_paid').select_related('lab_test')

    total = sum(request.lab_test.price for request in lab_requests)

    context = {'visit': visit,'lab_requests': lab_requests,'total': total,}
    return render(request,'reception/lab_payment_detail.html',context)

def delete_lab_payment(request, visit_id):
    visit = Visit.objects.get(id=visit_id)
    lab_requests = LabRequest.objects.filter(visit=visit,status='not_paid')
    total = sum(lab_request.lab_test.price for lab_request in lab_requests)

    if request.method == 'POST':
        lab_requests.delete()

        return redirect('lab_payment_list')
    
    context = {'visit': visit,'lab_requests': lab_requests,'total': total,}
    return render(request,'reception/confirm_lab_payment.html',context)


@role_required('Reception')
def confirm_lab_payment(request, visit_id):
    visit = Visit.objects.get(id=visit_id)

    lab_requests = LabRequest.objects.filter(visit=visit,status='not_paid')
    total = sum(lab_request.lab_test.price for lab_request in lab_requests)

    if request.method == 'POST':
        Payment.objects.create(
            patient=visit.patient,
            payment_type='lab',
            amount=total,
            status='paid')


        lab_requests.update(status='paid')
        messages.success(request, f'{total}.birr confirmed.')
        return redirect('lab_payment_list')
    
    context = {'visit': visit,'lab_requests': lab_requests,'total': total,}

    return render(request,'reception/confirm_lab_payment.html',context)

@role_required('Reception')
def medicationpayment(request):
    visits = (
        Visit.objects
        .filter(medication__status='not_paid')
        .annotate(
            med_count=Count('medication', filter=Q(medication__status='not_paid')),
            med_total=Sum('medication__price', filter=Q(medication__status='not_paid')),
        )
        .select_related('patient')
        .order_by('visit_date')
    )
    context = {'visits': visits, 'medcount': len(visits)}
    return render(request, 'reception/medicationpayment.html', context)


@role_required('Reception')
def medicationPaydetail(request, visit_id):
    visit = get_object_or_404(Visit, id=visit_id)
    medications = Medication.objects.filter(visit=visit, status='not_paid').order_by('requested_at')
    total = medications.aggregate(total=Sum('price'))['total'] or Decimal('0')

    context = {'visit': visit, 'medications': medications, 'total': total}
    return render(request, 'reception/medicationpaydetail.html', context)


def _after_medication_action(visit_id):
    if Medication.objects.filter(visit_id=visit_id, status='not_paid').exists():
        return redirect('medicationpaydetail', visit_id=visit_id)
    return redirect('medicationPayList')


@role_required('Reception')
@require_POST
def medicationconfirm(request, medication_id):
    with transaction.atomic():
        medication = get_object_or_404(
            Medication.objects.select_related('visit__patient'),
            id=medication_id, status='not_paid')

        Payment.objects.create(
            patient=medication.visit.patient,
            payment_type='medication',
            amount=medication.price,
            status='paid')

        medication.status = 'paid'
        medication.save(update_fields=['status'])

    messages.success(request, f'{medication.medication_name}: {medication.price} birr confirmed.')
    return _after_medication_action(medication.visit_id)


@role_required('Reception')
@require_POST
def medicationDelete(request, medication_id):
    medication = get_object_or_404(Medication, id=medication_id, status='not_paid')
    visit_id = medication.visit_id
    name = medication.medication_name
    medication.delete()

    messages.success(request, f'{name} deleted.')
    return _after_medication_action(visit_id)

@role_required('Reception')
def otherPayments(request):
    if request.method == "POST":
        form = OtherPaymentForm(request.POST)
        if form.is_valid():
            form.save()
            name = form.cleaned_data['name']
            amount = form.cleaned_data['amount']
            Payment.objects.create( patient_name = name , amount = amount ,status = 'paid', payment_type = 'other')
            messages.success(request, 'other payment Saved.')
            return redirect('otherpayments')
    else:
        form = OtherPaymentForm()

    context = {'form' : form}
    return render(request,'reception/otherpayments.html', context)

def patientvisitOrder(request):

    arrived_results = LabResult.objects.filter(
        lab_request__visit=OuterRef('pk'),
        status='arrived'
    )

    visits = (
        Visit.objects
        .filter(status='doctor')
        .annotate(
            has_lab_result=Exists(arrived_results)
        )
        .order_by('-has_lab_result', 'visit_date')
        .select_related('patient')
    )

    return render(request, 'doctor/order.html', {
        'visits': visits
    })

from django.db.models import Exists, OuterRef
@role_required('Nurse')
def nurseOnVisit(request):
    medications = Medication.objects.filter(status='paid', is_administered = False)
    pending_medications = Medication.objects.filter(
        visit=OuterRef('pk'),
        status='paid',
        is_administered=False
    ).order_by('requested_at')
    visits = Visit.objects.filter(status__in= ['doctor','completed']
    ).annotate(
        has_pending_medication=Exists(pending_medications)
    ).filter(
        has_pending_medication=True
    ).prefetch_related('medication_set').order_by('-visit_date')

    context = {'visits': visits, 'medications' : medications }
    return render(request, 'nurse/onvisit.html', context)

@role_required('Nurse')
def administer(request, medication_id):
    medication = Medication.objects.get(id = medication_id,status='paid', is_administered = False)

    if request.method == "POST":
        medication.is_administered = True
        medication.save(update_fields=['is_administered'])
    
    messages.success(request, f'{medication.visit.patient.name} medication administered.')
    return redirect('nurseOnVisit')


@role_required('Nurse')
def nurseNewPatient(request):
    visits = Visit.objects.filter(status = 'nurse',).select_related('patient').order_by('visit_date')
    return render(request, 'nurse/newpatient.html',{'visits' : visits})

@role_required('Nurse')
def vital_signs(request, visit_id):
    visit = Visit.objects.get(id = visit_id , status = 'nurse')

    if request.method == "POST":
        form = VitalSignForm(request.POST)
        if form.is_valid():
            vital_signs = form.save(commit=False)
            vital_signs.visit = visit
            vital_signs.save()

            visit.status = 'doctor'
            visit.save()
            messages.success(request, f"{visit.patient.name} vital signs has saved successfully.")

        return redirect('nurseNewPatient')
    
    else:
        form = VitalSignForm()
    context = {'form' : form, 'visit' : visit}
    return render(request, 'nurse/vitalsigns.html', context)

@role_required('Doctor')
def doctorVisits(request):
    visits = Visit.objects.filter(status='doctor').select_related('patient').order_by('visit_date')
    labresult = LabResult.objects.filter(status='arrived')

    for visit in visits:
        visit.has_arrived_result = labresult.filter(lab_request__visit=visit).exists()

    context = {'visits': visits,}
    return render(request, 'doctor/onvisit.html', context)


@role_required('Doctor')
def treat_patient(request , visit_id):
    visit = Visit.objects.get(id = visit_id, status = 'doctor')
    vital_signs = visit.vital_signs

    context = {'visit' : visit, 'vital_signs' : vital_signs}
    return render(request, 'doctor/treatPatient.html', context)


@role_required('Doctor')
def complete_visit(request, visit_id):
    visit = Visit.objects.get(id = visit_id, status =  'doctor')
    if request.method == "POST":
            visit.status = 'completed'
            visit.save()
    messages.success(request, f'{visit.patient.name} visit completed.')
    return redirect('doctorVisits')

def markIncomplete(request, patient_id):

    if request.method != 'POST':
        return redirect('patientDetail', patient_id=patient_id)

    patient = get_object_or_404(Patient, id=patient_id)

    latest_visit = Visit.objects.filter(
        patient=patient
    ).order_by('-visit_date', '-id').first()

    if not latest_visit or latest_visit.status != 'completed':
        messages.warning(request, 'The latest visit is not completed.')
        return redirect('patientDetail', patient_id=patient.id)

    Visit.objects.create(
        patient=patient,
        status='nurse',
        visit_date=timezone.now()
    )

    messages.success(request, 'New visit created successfully.')
    return redirect('patientDetail', patient_id=patient.id)


@role_required('Doctor')
def clinicalNote(request, visit_id):
    visit = get_object_or_404(Visit,id=visit_id,status='doctor')

    if hasattr(visit, 'clinical_note'):
        clinical_note = visit.clinical_note
    else:
        clinical_note = None

    session_key = f'complaints_{visit_id}'
    selected_complaints = request.session.get(session_key,[])

    if not selected_complaints and clinical_note:
        if clinical_note.Chief_complaint:

            selected_complaints = [
                complaint.strip()
                for complaint in clinical_note.Chief_complaint.split(',')
            ]

            request.session[session_key] = selected_complaints

    initial_data = {}
    if selected_complaints:
        initial_data['Chief_complaint'] = ', '.join(selected_complaints)

    if request.method == "POST":
        if clinical_note:
            form = ClinicalNoteForm(request.POST,instance=clinical_note)
        else:
            form = ClinicalNoteForm(request.POST)

        if form.is_valid():
            clinical_note = form.save(commit=False)
            clinical_note.visit = visit
            clinical_note.Chief_complaint = form.cleaned_data.get('Chief_complaint', '').strip()

            clinical_note.save()
            request.session.pop(session_key, None)
            return JsonResponse({
                'success' : True,
                'message' : 'Clinical note saved.'
            })
        return JsonResponse({
            'success' : False,
            'message' : 'something went wrong!'
        })

    else:
        if clinical_note:
            form = ClinicalNoteForm(instance=clinical_note,initial=initial_data)
        else:
            form = ClinicalNoteForm(initial=initial_data)
    context = {
        'form': form,
        'visit': visit,
        'selected_complaints': selected_complaints,
    }

    return render(request,'doctor/clinicalNote.html',context)


@role_required('Doctor')
def add_complaint(request, visit_id):
    if request.method == 'POST':
        complaint = request.POST.get('complaint')
        if complaint:
            complaints = request.session.get(f'complaints_{visit_id}',[])

            complaints.append(complaint)
            request.session[f'complaints_{visit_id}'] = complaints
            return JsonResponse({
                'success' : True,
                'message' : 'compainet added successfully',
                'complaint' : complaint
            })

        return JsonResponse({
            'success' : False,
            'message': 'Please select a complaint.'
        })    

    return JsonResponse({
        'success' : False,
        'message' : 'something went wrong!'
    },status = 405)


@role_required('Doctor')
def labRequest(request, visit_id):

    visit = Visit.objects.get(id=visit_id, status='doctor')

    labtests = (LabTest.objects.annotate(request_count=Count('request')).order_by('-request_count', 'name'))
    lab_cart = request.session.get('lab_cart', {})
    cart = lab_cart.get(str(visit_id), [])
   
    selected_tests = LabTest.objects.filter(id__in=cart)

    total = sum(test.price for test in selected_tests)

    context = {
        'labtests': labtests,
        'visit': visit,
        'selected_tests': selected_tests,
        'total': total
    }

    return render(request, 'doctor/labrequest.html', context)


@role_required('Doctor')
@require_POST
def add_lab_test(request, visit_id, test_id):
    get_object_or_404(Visit, id=visit_id, status='doctor')
    get_object_or_404(LabTest, id=test_id)

    lab_cart = request.session.get('lab_cart', {})
    visit_cart = lab_cart.get(str(visit_id), [])
    if test_id not in visit_cart:
        visit_cart.append(test_id)

    lab_cart[str(visit_id)] = visit_cart
    request.session['lab_cart'] = lab_cart
    return JsonResponse(_lab_cart_payload(request, visit_id))



@role_required('Doctor')
@require_POST
def delete_lab_test(request, visit_id, test_id):
    get_object_or_404(Visit, id=visit_id, status='doctor')

    lab_cart = request.session.get('lab_cart', {})
    visit_cart = lab_cart.get(str(visit_id), [])
    if test_id in visit_cart:
        visit_cart.remove(test_id)

    lab_cart[str(visit_id)] = visit_cart
    request.session['lab_cart'] = lab_cart
    return JsonResponse(_lab_cart_payload(request, visit_id))


@role_required('Doctor')
@require_POST
def send_lab_request(request, visit_id):
    visit = get_object_or_404(Visit, id=visit_id, status='doctor')
    lab_cart = request.session.get('lab_cart', {})
    cart = lab_cart.get(str(visit_id), [])

    if not cart:
        messages.warning(request, 'No lab tests selected.')
        return redirect('labRequest', visit_id=visit.id)

    request_group = timezone.now()
    with transaction.atomic():
        for lab_test in LabTest.objects.filter(id__in=cart):
            lab_request = LabRequest.objects.create(
                visit=visit, lab_test=lab_test,
                request_group=request_group, status='not_paid')
            LabResult.objects.create(lab_request=lab_request, status='not_arrived')

    lab_cart.pop(str(visit_id), None)
    request.session['lab_cart'] = lab_cart
    messages.success(request, 'Lab request has sent successfully.')
    return JsonResponse({
        'success' : True,
        'message' : 'Lab request has sent successfully.'
    })
    #return redirect('labRequest', visit_id=visit.id)



def _lab_cart_payload(request, visit_id):
    cart = request.session.get('lab_cart', {}).get(str(visit_id), [])
    tests = list(LabTest.objects.filter(id__in=cart))
    order = {tid: i for i, tid in enumerate(cart)}
    tests.sort(key=lambda t: order.get(t.id, 0))
    return {
        'success': True,
        'count': len(tests),
        'total': str(sum(t.price for t in tests)),
        'tests': [
            {
                'id': t.id,
                'name': t.name,
                'remove_url': reverse('delete_lab_test', args=[visit_id, t.id]),
            }
            for t in tests
        ],
    }



@role_required('Lab')
def labrequestview(request):
    visits = Visit.objects.filter(lab_request__status='paid', status = 'doctor',lab_request__result__status='not_arrived').distinct().select_related('patient')
    context = {'visits': visits}
    return render(request,'lab/labrequest.html',context)



from itertools import groupby
from django.shortcuts import get_object_or_404, redirect, render


@role_required('Lab')
def labrequestdetail(request, visit_id):
    visit = get_object_or_404(Visit, id=visit_id)

    labrequests = LabRequest.objects.filter(visit=visit,status='paid',result__status='not_arrived').select_related('lab_test').order_by('-request_group')
    if not labrequests.exists():
        context = {'visit': visit,'grouped_requests': [],}
        return render(request, 'lab/requestdetail.html', context)

    latest_group = labrequests.first().request_group

    labrequests = labrequests.filter(request_group=latest_group).order_by('request_group')

    if request.method == 'POST':

        for labrequest in labrequests:
            result_text = request.POST.get(f'result_{labrequest.id}')

            if result_text:
                labresult = labrequest.result

                labresult.result = result_text
                labresult.status = 'arrived'
                labresult.save()
        messages.success(request, f'{visit.patient.name} result has sent successfully.')
        return redirect('labrequestview')

    grouped_requests = []

    for group_time, requests in groupby(
        labrequests,
        key=lambda x: x.request_group
    ):
        grouped_requests.append({'request_group': group_time,'requests': list(requests)})

    context = {'visit': visit,'grouped_requests': grouped_requests,}
    return render(request,'lab/requestdetail.html',context)




@role_required('Lab')
def otherLab(request):
    others = OtherPayment.objects.filter(type = 'laboratory', status = 'waiting').order_by('-payment_date')
    context = {'others' : others}
    return render(request, 'lab/otherLab.html', context)

@role_required('Lab')
def otherLabCheck(request, other_id):
    other = OtherPayment.objects.get(id = other_id)
    if request.method == "POST":
        other.status = 'done'
        other.save()
        messages.success(request, f'{other.name} request has finished successfully')
        return redirect('otherLab')


@role_required('Nurse')
def otherNurse(request):
    others = OtherPayment.objects.filter(type = 'medication', status = 'waiting').order_by('-payment_date')
    context = {'others' : others}
    return render(request, 'nurse/otherNurse.html', context)

@role_required('Nurse')
def otherNurseCheck(request, other_id):
    other = OtherPayment.objects.get(id = other_id)
    if request.method == "POST":
        other.status = 'done'
        other.save()
        messages.success(request, f'{other.name} request has finished successfully')
        return redirect('otherNurse')
    

@role_required('Doctor')
def labResult(request, visit_id):
    visit = Visit.objects.get(id = visit_id, status = 'doctor')
    labresults = LabResult.objects.filter(lab_request__visit=visit,status='arrived').select_related('lab_request__lab_test').order_by('-lab_request__request_group')

    grouped_results = []
    for group_time, results in groupby(labresults,key=lambda x: x.lab_request.request_group):
        grouped_results.append({'request_group': group_time,'results': list(results)})

    context = {'visit' : visit, 'labresults' : labresults, 'grouped_results': grouped_results,}
    return render(request, 'doctor/labresult.html', context)


@role_required('Doctor')
@require_POST
def prescriptionlines(request):
    """Create a new prescription template line (AJAX) and put it in the visit's cart."""
    form = PrescriptionLineForm(request.POST)
    if not form.is_valid():
        return JsonResponse({
            'success': False,
            'message': 'Please enter a valid prescription.'
        }, status=400)

    line = form.save()

    visit_id = request.POST.get('visit_id', '')
    payload = {
        'success': True,
        'message': 'Prescription line added.',
        'id': line.id,
        'name': line.name,
    }

    if visit_id.isdigit():
        get_object_or_404(Visit, id=int(visit_id), status='doctor')
        cart = request.session.get('prescription_cart', {})
        visit_cart = cart.get(visit_id, [])
        if line.id not in visit_cart:
            visit_cart.append(line.id)
        cart[visit_id] = visit_cart
        request.session['prescription_cart'] = cart
        payload['remove_url'] = reverse('delete_prescription', args=[int(visit_id), line.id])

    return JsonResponse(payload)



@role_required('Doctor')
def prescription(request, visit_id):
    visit = get_object_or_404(Visit,id=visit_id,status='doctor')
    form = PrescriptionLineForm()

    prescriptions = PrescriptionTemplate.objects.all().order_by(Lower('name'))
    prescription_cart = request.session.get('prescription_cart',{})

    cart = prescription_cart.get(str(visit_id),[])
    selected_prescriptions = PrescriptionTemplate.objects.filter(id__in=cart)
    viewprescriptions = Prescription.objects.filter(visit=visit).select_related('prescription_template').order_by('-prescription_group')
    grouped_prescriptions = []

    for group_time, prescriptions_group in groupby(
        viewprescriptions,
        key=lambda x: x.prescription_group
    ):
        grouped_prescriptions.append({
            'prescription_group': group_time,
            'prescriptions': list(prescriptions_group)
        })

    context = {
        'visit': visit,
        'prescriptions': prescriptions,
        'selected_prescriptions': selected_prescriptions,
        'grouped_prescriptions': grouped_prescriptions,
        'viewprescriptions' : viewprescriptions,
        'form' : form,
    }
    return render(request,'doctor/prescription.html',context)


@role_required('Doctor')
def add_prescription(request, visit_id):

    if request.method != "POST":
        return JsonResponse({'message': 'Invalid request.'}, status=405)

    visit = get_object_or_404(Visit, id=visit_id, status='doctor')

    prescription_id = request.POST.get('prescription_id')

    if not prescription_id or not prescription_id.isdigit():
        return JsonResponse({
            'message': 'Please select a prescription.'
        }, status=400)

    prescription = get_object_or_404(
        PrescriptionTemplate,
        id=prescription_id
    )

    cart = request.session.get('prescription_cart', {})
    visit_cart = cart.get(str(visit_id), [])

    if prescription.id not in visit_cart:
        visit_cart.append(prescription.id)

    cart[str(visit_id)] = visit_cart
    request.session['prescription_cart'] = cart

    return JsonResponse({
        'success': True,
        'message': 'Prescription added.',
        'id': prescription.id,
        'name': prescription.name,
        'remove_url': reverse(
            'delete_prescription',
            args=[visit_id, prescription.id]
        )
    })



@role_required('Doctor')
def delete_prescription(request, visit_id, prescription_id):

    if request.method != "POST":
        return JsonResponse({'message': 'Invalid request.'}, status=405)

    get_object_or_404(Visit, id=visit_id, status='doctor')

    cart = request.session.get('prescription_cart', {})
    visit_cart = cart.get(str(visit_id), [])

    if prescription_id not in visit_cart:
        return JsonResponse({
            'message': 'Prescription not found in cart.'
        }, status=404)

    visit_cart.remove(prescription_id)

    cart[str(visit_id)] = visit_cart
    request.session['prescription_cart'] = cart

    return JsonResponse({
        'success': True,
        'message': 'Prescription removed.'
    })

from django.utils import timezone
from django.db import transaction
from django.urls import reverse

@role_required('Doctor')
def save_prescription(request, visit_id):

    if request.method != "POST":
        return JsonResponse({'message': 'Invalid request.'}, status=405)

    visit = get_object_or_404(Visit, id=visit_id, status='doctor')

    cart = request.session.get('prescription_cart', {})
    visit_cart = cart.get(str(visit_id), [])

    if not visit_cart:
        return JsonResponse({
            'message': 'No prescriptions selected.'
        }, status=400)

    prescription_group = timezone.now()

    with transaction.atomic():

        for prescription_id in visit_cart:

            prescription_template = get_object_or_404(
                PrescriptionTemplate,
                id=prescription_id
            )

            Prescription.objects.create(
                visit=visit,
                prescription_template=prescription_template,
                prescription_group=prescription_group
            )

    cart.pop(str(visit_id), None)
    request.session['prescription_cart'] = cart

    messages.success(request, 'Prescription saved successfully.')
    return redirect('prescription', visit_id=visit.id)

@role_required('Doctor')
def print_prescription(request, visit_id, prescription_id):
    prescription = get_object_or_404(Prescription,id=prescription_id)
    prescriptions = Prescription.objects.filter(visit=visit_id,prescription_group=prescription.prescription_group).select_related('prescription_template')

    visit = get_object_or_404(Visit, id=visit_id)
    context = {'visit': visit,'prescriptions': prescriptions,  'prescription' : prescription}

    return render(request, 'doctor/print.html', context)



@role_required('Doctor')
def medicationView(request, visit_id):
    visit = Visit.objects.get(id = visit_id)
    if request.method == 'POST':
        form = MedicationForm(request.POST)
        if form.is_valid():
            med = form.save(commit=False)
            med.visit = visit
            med.save()

            messages.success(request, 'Medication has sent successfully')
            return JsonResponse({
                'success' : True,
                'message' : 'Medication has sent successfully',
            })
        return JsonResponse({
            'success' : False,
            'message' : 'something went wrong!'
        })

    else:
        form = MedicationForm()

    context = {'form' : form, 'visit' : visit}
    return render(request, 'doctor/medication.html',context)


@role_required('Doctor')
def certificateView(request, visit_id):
    visit = Visit.objects.get(id=visit_id,status='doctor')
    
    
    if request.method == "POST":
            
            if hasattr(visit, 'certificate'):
                form = CertificateForm(request.POST,instance=visit.certificate)
            else:
                form = CertificateForm(request.POST)
    
            if form.is_valid():
                certificate = form.save(commit=False)
                certificate.visit = visit
                certificate.save()

                return JsonResponse({
                    'success': True,
                    'message': 'Certificate saved successfully.'
                })
            return JsonResponse({
            'success': False,
            'errors': form.errors.get_json_data()}, status=400)
    else:
    
            if hasattr(visit, 'certificate'):
                form = CertificateForm(instance=visit.certificate)
            else:
                form = CertificateForm()
    
    context = {'form': form,'visit': visit}
    return render(request,'doctor/certificate.html',context)


@role_required('Doctor')
def certificatePrint(request, visit_id):
    visit = Visit.objects.get(id = visit_id)
    certificate = Certificate.objects.get(visit = visit)

    context = {'visit' : visit, 'certificate' : certificate}
    return render(request, 'doctor/certificateprint.html', context)


@role_required('Doctor')
def referralView(request, visit_id):
    visit = Visit.objects.get(id=visit_id,status='doctor') 

    if request.method == "POST":   
            if hasattr(visit, 'referral'):
                form = ReferralForm(request.POST,instance=visit.referral)
            else:
                form = ReferralForm(request.POST)
        
            if form.is_valid():
                referral = form.save(commit=False)
                referral.visit = visit
                referral.save()
    
                return JsonResponse({
                    'success' : True,
                    'message' : 'Referral Saved.'
                })
            return JsonResponse({
                'success' : False,
                'message' : 'Something went wrong!',
                'error' : form.KeyError
            })
                
    else:
        
            if hasattr(visit, 'referral'):
                form = ReferralForm(instance=visit.referral)
            else:
                form = ReferralForm()
        
    context = {'form': form,'visit': visit}
    return render(request,'doctor/referral.html',context)
    


@role_required('Doctor')
def referralPrint(request, visit_id):
    visit = Visit.objects.get(id = visit_id)
    vitalSigns = VitalSigns.objects.filter(visit = visit)
    referral = Referral.objects.get(visit = visit)

    context = {'visit' : visit, 'referral' : referral , 'vitalSigns' : vitalSigns}
    return render(request, 'doctor/referralprint.html', context) 




def serialize_records(queryset):
    records = []

    for obj in queryset:
        record = {}

        for field in obj._meta.concrete_fields:
            value = getattr(obj, field.name)

            if field.is_relation:
                value = str(value) if value is not None else ''

            elif isinstance(value, (date, datetime, time)):
                value = value.isoformat()

            elif isinstance(value, Decimal):
                value = str(value)

            record[field.verbose_name] = value

        records.append(record)

    return records

@role_required('Doctor')
@require_GET
def patientHistorySummary(request, patient_id, visit_id):

    patient = get_object_or_404(Patient, id=patient_id)

    current_visit = get_object_or_404(
        Visit,
        id=visit_id,
        patient=patient
    )

    # Previous visits only
    previous_visits = Visit.objects.filter(
        patient=patient
    ).filter(
        Q(visit_date__lt=current_visit.visit_date) |
        Q(visit_date=current_visit.visit_date, id__lt=current_visit.id)
    ).order_by('-visit_date', '-id')

    history = []

    for visit in previous_visits:

        # Vital signs
        vital = VitalSigns.objects.filter(visit=visit).first()

        vital_data = None

        if vital:
            vital_data = {
                'weight': vital.weight,
                'temperature': vital.temprature,
                'blood_pressure': vital.blood_pressure,
                'pulse': vital.pulse,
                'respiratory': vital.respiratory,
                'recorded_at': vital.recorded_at.strftime('%d %b %Y %H:%M'),
            }

        # Clinical note
        note = ClinicalNote.objects.filter(visit=visit).first()

        note_data = None

        if note:
            note_data = {
                'complaint': note.Chief_complaint,
                'examination': note.physical_examination,
                'assessment': note.assessment,
                'plan': note.plan,
                'created_at': note.created_at.strftime('%d %b %Y %H:%M'),
            }

        # Laboratory requests and results
        lab_requests = LabRequest.objects.filter(
            visit=visit
        ).select_related('lab_test', 'lab_test__category')

        lab_data = []

        for request_item in lab_requests:

            result = LabResult.objects.filter(
                lab_request=request_item
            ).first()

            lab_data.append({
                'name': request_item.lab_test.name,
                'category': request_item.lab_test.category.name,
                'request_status': request_item.status,
                'result': result.result if result else None,
                'result_status': result.status if result else None,
                'completed_at': (
                    result.completed_at.strftime('%d %b %Y %H:%M')
                    if result else None
                ),
            })

        # Prescriptions
        prescriptions = Prescription.objects.filter(
            visit=visit
        ).select_related('prescription_template').order_by(
            'prescription_group'
        )

        prescription_data = [
            {
                'name': item.prescription_template.name,
                'group': item.prescription_group.strftime('%d %b %Y %H:%M'),
                'prescribed_at': item.prescribed_at.strftime('%d %b %Y %H:%M'),
            }
            for item in prescriptions
        ]

        # Paid medications
        medications = Medication.objects.filter(
            visit=visit,
            status='paid'
        )

        medication_data = [
            {
                'name': item.medication_name,
                'price': str(item.price),
                'administered': item.is_administered,
                'requested_at': item.requested_at.strftime('%d %b %Y %H:%M'),
            }
            for item in medications
        ]

        # Certificate
        certificate = Certificate.objects.filter(visit=visit).first()

        certificate_data = None

        if certificate:
            certificate_data = {
                'diagnosis': certificate.diagnosis,
                'recommendation': certificate.doctors_recommendation,
                'days_of_rest': certificate.days_of_rest,
            }

        # Referral
        referral = Referral.objects.filter(visit=visit).first()

        referral_data = None

        if referral:
            referral_data = {
                'complaint': referral.Chief_complain,
                'examination': referral.Physical_examination,
                'diagnosis': referral.dx,
                'reason': referral.reason_for_rifer,
            }

        history.append({
            'visit_id': visit.id,
            'visit_date': visit.visit_date.strftime('%d %b %Y %H:%M'),
            'status': visit.status,

            'vitals': vital_data,
            'clinical_note': note_data,
            'laboratory': lab_data,
            'prescriptions': prescription_data,
            'medications': medication_data,
            'certificate': certificate_data,
            'referral': referral_data,
        })

    return JsonResponse({
        'success': True,
        'patient': {
            'name': patient.name,
            'card_number': patient.card_number,
            'age': patient.age,
            'sex': patient.get_sex_display(),
            'allergy': patient.allergy,
        },
        'total_visits': len(history),
        'history': history,
    })


















#Admin views 
@role_required('Admin')
def reports(request):
    today = timezone.localdate()
    selected_date = request.GET.get('date')

    if selected_date:
        try:
            selected_date = timezone.datetime.strptime(selected_date,'%Y-%m-%d').date()
        except ValueError:
            selected_date = today
    else:
        selected_date = today

    today = timezone.localdate()
    daily_visits = Visit.objects.filter(visit_date__date = selected_date).count()
    monthly_visits = Visit.objects.filter(visit_date__year = selected_date.year, visit_date__month = selected_date.month).count()
    total_visits = Visit.objects.count()
    daily_income = Payment.objects.filter(payment_date__date = selected_date, status = 'paid').aggregate(total = Sum('amount'))['total'] or Decimal('0.00')
    monthly_income = Payment.objects.filter(payment_date__year = selected_date.year, payment_date__month = selected_date.month, status = 'paid').aggregate(total = Sum('amount'))['total'] or Decimal('0.00')

    context = {'today' : today, 
               'selected_date' : selected_date,
               'daily_visits' : daily_visits,
               'monthly_visits' : monthly_visits,
               'total_visits' : total_visits,
               'daily_income' : daily_income,
               'monthly_income' : monthly_income,
               }
    return render(request, 'admin/reports.html', context)



@role_required('Admin')
def serviceFeeUpdate(request):
    fee = ServiceFee.objects.all()
    servicefee = ServiceFee.objects.first()
    if request.method == "POST":
        serviceform = ServiceFeeForm(request.POST, instance=servicefee)
        if serviceform.is_valid():
            serviceform.save()
            messages.success(request, 'Card Payment updated.')
            return redirect('labrtestSetting')
    else:
        serviceform = ServiceFeeForm(instance=servicefee)
    context = {'serviceform' : serviceform, 'servicefee' : servicefee , 'fee' : fee}
    return render(request, 'admin/labrtestSetting.html', context)




@role_required('Admin')
def labrtestSetting(request):
    serviceFee = ServiceFee.objects.all()
    labtests = LabTest.objects.all()

    if request.method == "POST":
        form_type = request.POST.get('form_type')

        if form_type == 'labtest':
            form = LabtestForm(request.POST)
            category = LabCategoryForm()

            if form.is_valid():
                form.save()
                messages.success(request, 'Lab test registered successfully.')
                return redirect('labrtestSetting')

        elif form_type == 'category':
            category = LabCategoryForm(request.POST)
            form = LabtestForm()

            if category.is_valid():
                category.save()
                messages.success(request, 'Category registered successfully.')
                return redirect('labrtestSetting')

        else:
            form = LabtestForm()
            category = LabCategoryForm()

    else:
        form = LabtestForm()
        category = LabCategoryForm()

    context = {
        'form': form,
        'labtests': labtests,
        'category': category,
        'serviceFee': serviceFee
    }

    return render(request, 'admin/labrtestSetting.html', context)


@role_required('Admin')
def labtestUpdate(request , labtest_id):
    labtest = LabTest.objects.get(id = labtest_id)
    if request.method == "POST":
        labtest.name = request.POST.get('name')
        labtest.price = request.POST.get('price')
        labtest.reference_number = request.POST.get('reference_number')
        labtest.save()
    messages.success(request, f'Lab Test Updated.')
    return redirect('labrtestSetting')

from django.db.models import Sum
from decimal import Decimal
from datetime import datetime

@role_required('Admin')
def payments(request):
    selected_date = request.GET.get('date', '')
    selected_time = request.GET.get('time', '')

    if not selected_date:
        selected_date = timezone.localdate()
    else:
        try:
            selected_date = datetime.strptime(
                selected_date, '%Y-%m-%d'
            ).date()
        except ValueError:
            selected_date = timezone.localdate()

    payments = (Payment.objects.filter(status='paid',payment_date__date=selected_date).select_related('patient').order_by('-payment_date'))
    if selected_time == '12:30':
        payments = payments.filter(
            payment_date__time__lte=time(12, 30)
        )

    elif selected_time == '18:00':
        payments = payments.filter(
            payment_date__time__gt=time(12, 30),
            payment_date__time__lte=time(18, 0)
        )

    elif selected_time == '21:00':
        payments = payments.filter(
            payment_date__time__gt=time(18, 0),
            payment_date__time__lte=time(21, 0)
        )

    total = payments.aggregate(
        total=Sum('amount')
    )['total'] or Decimal('0.00')

    context = {
        'payments': payments,
        'total': total,
        'selected_date': selected_date,
        'selected_time': selected_time,
    }

    return render(request, 'admin/payments.html', context)

@role_required('Admin')
def othersList(request):
    others = OtherPayment.objects.filter(status = 'done').order_by('-payment_date')
    context = {'others' : others}
    return render(request, 'admin/othersList.html', context)

@role_required('Admin')
def prescriptionsedit(request):
    lines = PrescriptionTemplate.objects.all().order_by(Lower('name'))
    context = {'lines' : lines}
    return render(request, 'admin/prescriptions.html', context)

@role_required('Admin')
def prescriptiondelete(request, pre_id):
    line = PrescriptionTemplate.objects.get(id = pre_id)
    if request.method == "POST":
        line.delete()
        return JsonResponse({
            'success' : True,
            'message' : 'Line deleted'
        })
    return JsonResponse({
       'success' : False,
       'message' :'something went wrong! try again!'

    },status = 400)


def get_user_role(user):
    roles = ['Admin', 'Reception', 'Nurse', 'Doctor', 'Lab']

    return user.groups.filter(name__in=roles).values_list('name', flat=True).first()

from .decorators  import roles_required
from datetime import datetime
from django.db.models import Q
from django.db.models import Q, Count, Max, Exists, OuterRef

@roles_required('Admin', 'Reception', 'Nurse', 'Doctor')
def patientHistory(request):

    patients = Patient.objects.all()

    selected_date = request.GET.get('date', '')
    search = request.GET.get('search', '').strip()

    if selected_date:
        try:
            date_value = datetime.strptime(
                selected_date, '%Y-%m-%d'
            ).date()

            matching_visits = Visit.objects.filter(
                patient=OuterRef('pk'),
                visit_date__date=date_value
            )

            patients = patients.annotate(
                has_visit=Exists(matching_visits)
            ).filter(has_visit=True)

        except ValueError:
            selected_date = ''

    if search:
        patients = patients.filter(
            Q(name__icontains=search) |
            Q(phone__icontains=search) |
            Q(card_number__icontains=search)
        )
    
    patients = patients.annotate(
        total_visits=Count('visit', distinct=True),
        last_visit=Max('visit__visit_date')
    ).order_by('-last_visit')

    context = {
        'patients': patients,
        'selected_date': selected_date,
        'search': search,
        'role': get_user_role(request.user),
        'role_layout': get_user_role(request.user).lower(),
    }

    return render(request, 'history/patienthistory.html', context)

@roles_required('Admin', 'Reception', 'Nurse', 'Doctor', 'Lab')
def patientDetail(request, patient_id):
    patient = get_object_or_404(Patient, id=patient_id)

    visits = Visit.objects.filter(patient=patient).order_by('-visit_date', '-id')

    latest_visit = visits.first()
    can_create_new_visit = (latest_visit is not None and latest_visit.status == 'completed')

    selected_visit_id = request.GET.get('visit')

    if selected_visit_id:
        visit = get_object_or_404(
        visits,
        id=selected_visit_id
    )
    else:
        visit = visits.first()

    if not visit:
        messages.info(request, 'This patient has no visits yet.')
        return redirect('patienthistory')

    vitalsigns = VitalSigns.objects.filter(visit=visit)
    clinicalnotes = ClinicalNote.objects.filter(visit=visit)
    labrequests = LabRequest.objects.filter(visit=visit)

    labresults = LabResult.objects.filter(lab_request__visit=visit).select_related('lab_request', 'lab_request__lab_test').order_by('lab_request__request_group')
    prescriptions = Prescription.objects.filter(visit=visit).select_related('prescription_template').order_by('prescription_group')

    medications = Medication.objects.filter(visit=visit, status='paid')

    certificates = Certificate.objects.filter(visit=visit)

    lab_result_groups = []

    for group, results in groupby(
        labresults,
        key=attrgetter('lab_request.request_group')):
        lab_result_groups.append({
            'group': group,
            'results': list(results)
        })

    prescription_groups = []

    for group, prescriptions_group in groupby(
        prescriptions,
        key=attrgetter('prescription_group')
    ):
        prescription_groups.append({
            'group': group,
            'prescriptions': list(prescriptions_group)
        })

    context = {
        'patient': patient,
        'visits': visits,
        'visit': visit,
        'vitalsigns': vitalsigns,
        'clinicalnotes': clinicalnotes,
        'labrequests': labrequests,
        'lab_result_groups': lab_result_groups,
        'prescription_groups': prescription_groups,
        'medications': medications,
        'certificates': certificates,
        'latest_visit': latest_visit,
        'can_create_new_visit': can_create_new_visit,
        'role': get_user_role(request.user),
        'role_layout': get_user_role(request.user).lower(),
    }

    return render(request, 'history/patientDetail.html', context)


@role_required('Admin')
def create_staff(request):
    if request.method == 'POST':
        form = StaffUserForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            password = form.cleaned_data['password']
            user.set_password(password)
            user.save()
            role = form.cleaned_data['role']
            group = Group.objects.get(name=role)
            user.groups.add(group)
            return redirect('staff_list')
    else:
        form = StaffUserForm()
    return render(request,'admin/create_staff.html',{'form': form})


@role_required('Admin')
def change_staff_password(request, user_id):

    staff = get_object_or_404(User, id=user_id)
    if request.method == 'POST':

        password = request.POST.get('password')
        confirm_password = request.POST.get('confirm_password')

        if password != confirm_password:

            return render(
                request,
                'admin/change_password.html',
                {
                    'staff': staff,
                    'error': 'Passwords do not match.'
                }
            )

        if not password:

            return render(
                request,
                'admin/change_password.html',
                {
                    'staff': staff,
                    'error': 'Password cannot be empty.'
                })

        staff.set_password(password)
        staff.save()

        messages.success(request, 'password changed Successfully.')
        return redirect('staff_list')

    return render(request,'admin/change_password.html',{'staff': staff})

@role_required('Admin')
def staff_list(request):

    staff_users = User.objects.filter(
        groups__name__in=[
            'Reception',
            'Nurse',
            'Doctor',
            'Lab'
        ]).distinct()

    context = {'staff_users': staff_users}

    return render(request,'admin/staff_list.html',context)


