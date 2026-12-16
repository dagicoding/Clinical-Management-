from django.db import models
from django.utils import timezone

class Patient(models.Model):
    name = models.CharField(max_length=100)
    age = models.PositiveBigIntegerField()
    dob = models.PositiveIntegerField()
    Sex_choice = [
        ('M', 'Male'),
        ('F', "Female")
    ]
    sex = models.CharField(choices=Sex_choice)
    allergy = models.CharField()
    zone = models.CharField(max_length=50)
    city = models.CharField(max_length=50)
    phone = models.CharField(max_length=20)
    emergency_contact = models.CharField(max_length=20)
    card_number = models.CharField(max_length=30,unique=True,blank=True)
    date_registered = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):

        if not self.pk:
            super().save(*args, **kwargs)
            today = timezone.localdate()
            self.card_number = (f"ELR-{today.strftime('%Y')}-{self.id:03d}")
            super().save(update_fields=['card_number'])
        else:
            super().save(*args, **kwargs)

    def __str__(self):
        return self.name

class Payment(models.Model):
    patient = models.ForeignKey(Patient ,on_delete=models.CASCADE, null=True, blank=True,)
    patient_name = models.CharField(max_length=100, blank=True)
    amount = models.DecimalField(max_digits=10 , decimal_places=0)  
    PAYMENT_TYPES = [
        ('card' , 'card'),
        ('lab' , 'Lab'),
        ('medication' , 'Medication'),
        ('other' , 'Other')
    ]
    status_choice = [('not_paid' , 'Not Paid'), ('paid' ,'Paid')]
    payment_type = models.CharField(choices=PAYMENT_TYPES)
    status = models.CharField(max_length=10, default='Not Paid')
    payment_date = models.DateTimeField(auto_now_add=True)


    def __str__(self):
        return f'{self.patient_name} {self.payment_type} {self.amount}'
 
class OtherPayment(models.Model):
    name = models.CharField(max_length=100)
    reason = models.CharField(max_length=100)
    type = models.CharField(choices=[('laboratory','Laboratory'),('medication','Medication')], default='')
    status = models.CharField(choices=[('done','Done'),('waiting','Waiting')] , default='waiting')
    amount = models.DecimalField(max_digits=10, decimal_places=0)
    payment_date = models.DateTimeField(auto_now_add = True)


    def __str__(self):
        return f'{self.name} other {self.type}'

class ServiceFee(models.Model):
    amount = models.DecimalField(max_digits=10, decimal_places=0, default=100)

    def __str__(self):
        return f"card fee- {self.amount}"



class Visit(models.Model):
    status_choice = [
        ('waiting' ,'Waiting'),
        ('nurse' , 'With Nurse'),
        ('doctor' , 'With Doctor'),
        ('lab' , 'Lab'),
        ('completed' , 'Completed'),
        ('incomplete' , 'InComplete')
    ]
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE)
    status = models.CharField(choices=status_choice, default='waiting')
    visit_date = models.DateTimeField(auto_now_add=True)


    def __str__(self):
        return f'{self.patient.name} {self.visit_date}'



class VitalSigns(models.Model):
    visit = models.OneToOneField(Visit, on_delete=models.CASCADE, related_name='vital_signs')
    weight = models.DecimalField(max_digits=5 , decimal_places=0)
    temprature = models.DecimalField(max_digits=4, decimal_places=1)
    blood_pressure = models.CharField(max_length=20)
    pulse = models.PositiveIntegerField()
    respiratory = models.PositiveIntegerField()
    recorded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Vital signs {self.visit.patient.name}"


# Doctor

class ClinicalNote(models.Model):
    visit = models.OneToOneField(Visit, on_delete=models.CASCADE , related_name='clinical_note')
    Chief_complaint = models.TextField()
    physical_examination = models.TextField(default='')
    assessment = models.TextField(default='')
    plan = models.TextField(default='checked')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"clinical note - {self.visit.patient.name}"

# admin Lab test
class LabCategory(models.Model):
    name = models.CharField(max_length=100,unique=True)

    def __str__(self):
        return self.name


class LabTest(models.Model):
    category = models.ForeignKey(LabCategory, on_delete=models.PROTECT, related_name='lab_tests')
    name = models.CharField(max_length=200)
    price = models.DecimalField(max_digits=10, decimal_places=0)
    reference_number = models.CharField(default='0')

    def __str__(self):
        return self.name
   

class LabRequest(models.Model):
    visit = models.ForeignKey(Visit , on_delete=models.CASCADE, related_name='lab_request')
    lab_test = models.ForeignKey(LabTest, on_delete=models.CASCADE, related_name='request')
    status_choice = [('not_paid', 'Not Paid'),('paid' , 'Paid')]
    status = models.CharField(choices=status_choice, default='not_paid')
    request_group = models.DateTimeField()
    requested_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.lab_test.name} - {self.visit.patient.name}"



class LabResult(models.Model):
    lab_request = models.OneToOneField(LabRequest,on_delete=models.CASCADE,related_name='result')
    result = models.CharField(blank=False)
    status_choice = [('not_arrived', 'Not Arrived'),('Arrived' , 'Arrived')]
    status = models.CharField(choices= status_choice)
    completed_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.lab_request.lab_test.name} - {self.lab_request.lab_test.reference_number}"


    

class PrescriptionTemplate(models.Model):
    name = models.CharField()   

    def __str__(self):
        return self.name



class Prescription(models.Model):
    visit = models.ForeignKey(Visit,on_delete=models.CASCADE,related_name='prescriptions')
    prescription_template = models.ForeignKey(PrescriptionTemplate,on_delete=models.CASCADE,related_name='prescriptions')
    prescription_group = models.DateTimeField()
    prescribed_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.visit.patient.name} - prescription'


class Medication(models.Model):
    visit = models.ForeignKey(Visit, on_delete=models.CASCADE)
    medication_name = models.CharField()
    price = models.DecimalField(max_digits=10, decimal_places=0)
    status_choice = [('not_paid' , 'Not Paid'), ('paid' ,'Paid')]
    status = models.CharField(max_length=10, default='not_paid')
    is_administered = models.BooleanField(default=False)
    requested_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.visit.patient.name} - {self.medication_name}'


class Certificate(models.Model):
    visit = models.OneToOneField(Visit, on_delete=models.CASCADE)
    diagnosis = models.TextField()
    doctors_recommendation = models.TextField()
    days_of_rest = models.TextField()
    created_date = models.DateTimeField(auto_now_add=True)


class Referral(models.Model):
    visit = models.OneToOneField(Visit, on_delete=models.CASCADE)
    Chief_complain = models.TextField()
    Physical_examination = models.TextField()
    dx = models.TextField()
    reason_for_rifer = models.TextField()
    refrred_date = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.visit.patient.name} Refer'


from django.contrib.auth.models import User

class RoleSession(models.Model):
    role = models.CharField(max_length=50, unique=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    session_key = models.CharField(max_length=100)
    last_active = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.role} - {self.user.username}"
