from django import forms
from . models import *


class PatientForm(forms.ModelForm):
    class Meta:
        model = Patient
        fields = [
            'name',
            'date_of_birth',
            'sex',
            'allergy',
            'zone',
            'city',
            'phone',
            'emergency_contact'
        ]
        widgets = {
            "date_of_birth": forms.DateInput(attrs={'type' : "Date"}),
        }


class VitalSignForm(forms.ModelForm):
    class Meta:
        model = VitalSigns
        fields =['weight','temprature','blood_pressure','pulse','respiratory']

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
            'Chief_complaint': forms.Textarea(attrs={'rows': 4, 'cols': 50}),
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

class CertificateForm(forms.ModelForm):
    class Meta:
        model = Certificate
        fields = ['diagnosis','doctors_recommendation','days_of_rest']

class LabtestForm(forms.ModelForm):
    class Meta:
        model = LabTest
        fields = ['category', 'name', 'price', 'reference_number']

class LabCategoryForm(forms.ModelForm):
    class Meta: 
        model = LabCategory
        fields = ['name']