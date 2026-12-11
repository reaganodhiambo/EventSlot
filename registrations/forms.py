from django import forms


class RegistrationForm(forms.Form):
    full_name = forms.CharField(max_length=200, strip=True, widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Full name'}))
    phone_number = forms.CharField(max_length=50, strip=True, widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Phone number'}))
    email = forms.EmailField(widget=forms.EmailInput(attrs={'class': 'form-input', 'placeholder': 'Email address'}))
    slot_number = forms.IntegerField(required=False, widget=forms.HiddenInput())
