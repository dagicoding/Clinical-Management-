
from decimal import Decimal

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db.models import Sum
from django.template.loader import render_to_string
from django.utils import timezone

from App.models import Payment, OtherPayment, Visit


def build_daily_report(for_date=None):

    report_date = for_date or timezone.localdate()

    visits = Visit.objects.filter(visit_date__date=report_date)

    total_visits = visits.count()
    completed_visits = visits.filter(status='completed').count()
    pending_visits = total_visits - completed_visits

    day_payments = Payment.objects.filter(
        payment_date__date=report_date,
        status='paid',
    )

    def total_for(payment_type):
        return (
            day_payments.filter(payment_type=payment_type)
            .aggregate(total=Sum('amount'))['total']
            or Decimal('0')
        )

    card_income = total_for('card')
    lab_income = total_for('lab')
    medication_income = total_for('medication')


    other_payments_income = (
        OtherPayment.objects.filter(
            payment_date__date=report_date
        ).aggregate(total=Sum('amount'))['total']
        or Decimal('0')
    )

    other_income = other_payments_income 

    total_income = day_payments.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')


    subject = (
        f"Daily Clinic Report - {report_date.strftime('%d %b %Y')}"
    )

    context = {
        'report_date': report_date.strftime('%d %B %Y'),
        'total_visits': total_visits,
        'completed_visits': completed_visits,
        'pending_visits': pending_visits,
        'card_income': card_income,
        'lab_income': lab_income,
        'medication_income': medication_income,
        'other_income': other_income,
        'total_income': total_income,
    }

    return subject, context


def send_daily_report(for_date=None, recipient_list=None):

    subject, context = build_daily_report(for_date)

    recipients = recipient_list or settings.DAILY_REPORT_RECIPIENTS

    if not recipients:
        raise ValueError("No report recipients configured.")

    html_message = render_to_string(
        'emails/daily_report.html',
        context
    )

    plain_message = f"""
Daily Clinic Report - {context['report_date']}

Total visits: {context['total_visits']}
Completed visits: {context['completed_visits']}
Pending visits: {context['pending_visits']}

FINANCIAL SUMMARY

Card registration: {context['card_income']} ETB
Laboratory: {context['lab_income']} ETB
Medication: {context['medication_income']} ETB
Other payments: {context['other_income']} ETB

TOTAL INCOME: {context['total_income']} ETB

Clinic Administration
"""
    email = EmailMultiAlternatives(
        subject=subject,
        body=plain_message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=recipients,
    )

    email.attach_alternative(html_message, "text/html")

    return email.send(fail_silently=False)
