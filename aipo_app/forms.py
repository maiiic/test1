from django import forms
from .models import Project

class SearchBar(forms.Form):
    keyword = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={
            'placeholder': 'Search projects here...',
            'class': 'form-input'
        })
    )

class CreateProject(forms.ModelForm):
    class Meta:
        model = Project
        exclude = ['status', 'date_created', 'date_updated']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-input'}),
            'leader': forms.TextInput(attrs={'class': 'form-input'}),
            'document_requirements': forms.FileInput(attrs={'class': 'form-input'}),
        }