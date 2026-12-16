from django.contrib.auth.models import User
from django import forms
from . models import *


class PatientForm(forms.ModelForm):
    age = forms.IntegerField(min_value=0,max_value=120,widget=forms.NumberInput(attrs={'class': 'form-control'}))

    class Meta:
        model = Patient
        fields = [
            'name',
            'age',
            'sex',
            'zone',
            'city',
            'phone',
            'emergency_contact'
        ]
        widgets = {
            'name' : forms.TextInput(attrs={'class' : 'form-control'}),
            'age' : forms.NumberInput(attrs={'class' : 'form-control'}),
            'sex' : forms.Select(attrs={'class' : 'form-control'}),
            'zone' : forms.TextInput(attrs={'class' : 'form-control'}),
            'city' : forms.TextInput(attrs={'class' : 'form-control'}),
            'phone' : forms.TextInput(attrs={'class' : 'form-control'}),
            'emergency_contact' : forms.TextInput(attrs={'class' : 'form-control'}),


        }

class ServiceFeeForm(forms.ModelForm):
    class Meta:
        model = ServiceFee
        fields = ['amount']
        widgets = {
            'amount' : forms.NumberInput(attrs={'class' : 'form-control' ,'placeholder' : 'Update Card payment price'})
        }
class OtherPaymentForm(forms.ModelForm):
    class Meta:
        model =  OtherPayment
        fields = ['name','type','reason','amount']
        labels = {'name' : 'Patient Name'}
        widgets = {
            'name' : forms.TextInput(attrs={'class' : 'form-control'}),
            'reason' : forms.TextInput(attrs={'class' : 'form-control'}),
            'amount' : forms.NumberInput(attrs={'class' : 'form-control'}),
            'type' : forms.Select(attrs={'class' : 'form-control'}),
        }

    

class VitalSignForm(forms.ModelForm):
    class Meta:
        model = VitalSigns
        fields =['weight','temprature','blood_pressure','pulse','respiratory']
        widgets = {
            'weight' : forms.NumberInput(attrs={'class' : 'form-control'}),
            'temprature' : forms.NumberInput(attrs={'class' : 'form-control'}),
            'blood_pressure' : forms.TextInput(attrs={'class' : 'form-control'}),
            'pulse' : forms.NumberInput(attrs={'class' : 'form-control'}),
            'respiratory' : forms.NumberInput(attrs={'class' : 'form-control'}),
        }

class ClinicalNoteForm(forms.ModelForm):

    complaints = [
        ('fever', 'Fever'),
        ('headache', 'Headache'),
        ('sweating', 'Sweating'),
        ('joint pain', 'Joint Pain'),
        ('back pain', 'Back Pain'),
        ('vomiting', 'Vomiting'),
        ('nausea', 'Nausea'),
        ('shivering', 'Shivering'),
        ('chills', 'Chills'),
    ]

    selected_complaints = forms.ChoiceField(
        choices=complaints,
        required=False
    )

    class Meta:
        model = ClinicalNote

        fields = [
            'Chief_complaint',
            'physical_examination',
            'assessment',
            'plan'
        ]
        widgets = {
            'Chief_complaint': forms.Textarea(attrs={'rows': 4, 'cols': 50 , 'id' : 'complaintTextArea', 'class' : 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields['Chief_complaint'].required = False

class LabResultForm(forms.ModelForm):
    class Meta:
        model = LabResult
        fields = ['lab_request','result']

class PrescriptionForm(forms.ModelForm):
    class Meta:
        model = Prescription
        fields = ['prescription_template']


class PrescriptionLineForm(forms.ModelForm):
    class Meta:
        model = PrescriptionTemplate
        fields = ['name']


class MedicationForm(forms.ModelForm):
    class Meta:
        model = Medication
        fields = ['medication_name','price']
        widgets = {
            'medication_name' : forms.TextInput(attrs={'class' : 'form-control'}),
            'price' : forms.TextInput(attrs={'class' : 'form-control'}),
        }

class CertificateForm(forms.ModelForm):
    class Meta:
        model = Certificate
        fields = ['diagnosis','doctors_recommendation','days_of_rest']
        widgets = {
            'diagnosis' : forms.Textarea(attrs={'class' : 'form-control'}),
            'doctors_recommendation' : forms.Textarea(attrs={'class' : 'form-control'}),
            'days_of_rest' : forms.Textarea(attrs={'class' : 'form-control'}),
        }


class ReferralForm(forms.ModelForm):
    class Meta:
        model = Referral
        fields = ['Chief_complain','Physical_examination','dx','reason_for_rifer']
        widgets = {
            'Chief_complain': forms.Textarea(attrs={'class' : 'form-control'}),
            'Physical_examination': forms.Textarea(attrs={'class' : 'form-control'}),
            'dx': forms.Textarea(attrs={'class' : 'form-control'}),
            'reason_for_rifer': forms.Textarea(attrs={'class' : 'form-control'}),
        }

class LabtestForm(forms.ModelForm):
    class Meta:
        model = LabTest
        fields = ['category', 'name', 'price', 'reference_number']
        widgets = {
            'category' : forms.Select(attrs={'class' : 'form-control' }),
            'name' : forms.TextInput(attrs={'class' : 'form-control'}),
            'price' : forms.NumberInput(attrs={'class' : 'form-control'}),
            'reference_number' : forms.TextInput(attrs={'class' : 'form-control' , 'required' : False}),
        }

class LabCategoryForm(forms.ModelForm):
    class Meta: 
        model = LabCategory
        fields = ['name']




class StaffUserForm(forms.ModelForm):
    username = forms.CharField( help_text='', widget=forms.TextInput(attrs={'class' : 'form-control'}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={'class' : 'form-control'}) )
    confirm_password = forms.CharField(widget=forms.PasswordInput(attrs={'class' : 'form-control'}))
    ROLE_CHOICES = [
        ('Reception', 'Reception'),
        ('Nurse', 'Nurse'),
        ('Doctor', 'Doctor'),
        ('Lab', 'Lab'),
    ]
    role = forms.ChoiceField(choices=ROLE_CHOICES,widget=forms.Select(attrs={'class': 'form-select'}))

    class Meta:
        model = User
        fields = ['username', 'password', 'confirm_password', 'role']
       

    def clean(self):
        cleaned_data = super().clean()

        password = cleaned_data.get('password')
        confirm_password = cleaned_data.get('confirm_password')

        if password and confirm_password:
            if password != confirm_password:
                raise forms.ValidationError(
                    'Passwords do not match.'
                )

        return cleaned_data