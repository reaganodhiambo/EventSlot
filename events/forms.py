from django import forms
from .models import Event


class EventForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = [
            'title', 'description', 'event_date', 'venue', 'total_slots',
            'starting_number', 'ending_number', 'allocation_mode',
            'registration_opening', 'registration_deadline', 'status',
        ]
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-input'}),
            'description': forms.Textarea(attrs={'class': 'form-input', 'rows': 4}),
            'event_date': forms.DateTimeInput(attrs={'class': 'form-input', 'type': 'datetime-local'}),
            'venue': forms.TextInput(attrs={'class': 'form-input'}),
            'total_slots': forms.NumberInput(attrs={'class': 'form-input', 'min': 1}),
            'starting_number': forms.NumberInput(attrs={'class': 'form-input', 'min': 1}),
            'ending_number': forms.NumberInput(attrs={'class': 'form-input', 'min': 1}),
            'allocation_mode': forms.Select(attrs={'class': 'form-input'}),
            'registration_opening': forms.DateTimeInput(attrs={'class': 'form-input', 'type': 'datetime-local'}),
            'registration_deadline': forms.DateTimeInput(attrs={'class': 'form-input', 'type': 'datetime-local'}),
            'status': forms.Select(attrs={'class': 'form-input'}),
        }

    def clean(self):
        cleaned = super().clean()
        starting = cleaned.get('starting_number')
        ending = cleaned.get('ending_number')
        total = cleaned.get('total_slots')
        if starting is not None and ending is not None and total is not None:
            if ending < starting:
                self.add_error('ending_number', 'Ending number must be at least the starting number.')
            elif total != ending - starting + 1:
                self.add_error('total_slots', 'Total slots must match the configured number range.')
        return cleaned
