from django import forms


class RegistrationForm(forms.Form):
    full_name = forms.CharField(
        max_length=200,
        strip=True,
        widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Full name'}),
    )
    phone_number = forms.CharField(
        max_length=50,
        strip=True,
        widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Phone number'}),
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={'class': 'form-input', 'placeholder': 'Email address'}),
    )
    slot_number = forms.IntegerField(min_value=1, required=False, widget=forms.HiddenInput())

    def clean_email(self):
        return self.cleaned_data['email'].strip().lower()


class LookupRegistrationForm(forms.Form):
    registration_reference = forms.CharField(
        max_length=32,
        strip=True,
        widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g. aB3dE...'}),
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={'class': 'form-input', 'placeholder': 'Email used during registration'}),
    )

    def clean_email(self):
        return self.cleaned_data['email'].strip().lower()
