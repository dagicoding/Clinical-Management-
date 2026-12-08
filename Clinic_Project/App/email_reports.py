from django.core.mail import send_mail
from django.conf import settings


def send_daily_report():

    subject = 'Daily Clinic Report'

    message = """
Dear Manager,

Here is the clinic's daily report:

DAILY VISIT SUMMARY
-------------------
Total visits: 45
Completed visits: 38
Pending visits: 7

FINANCIAL SUMMARY
-----------------
Card registration income: 2000 ETB
Lab income: 1500 ETB
Medication income: 800 ETB

TOTAL INCOME: 4300 ETB

Regards,
Clinic Administration
"""

    result = send_mail(
        subject=subject,
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=['dagiteach@gmail.com'],
        fail_silently=False
    )

    print("Email result:", result)

    return True