from django import forms
from .models import Event, MAX_EVENT_SLOTS


DATETIME_LOCAL_FORMAT = '%Y-%m-%dT%H:%M'
DATETIME_INPUT_FORMATS = [
    '%Y-%m-%dT%H:%M',
    '%Y-%m-%dT%H:%M:%S',
    '%Y-%m-%d %H:%M:%S',
    '%Y-%m-%d %H:%M',
]


class EventForm(forms.ModelForm):
    event_date = forms.DateTimeField(
        input_formats=DATETIME_INPUT_FORMATS,
        widget=forms.DateTimeInput(
            format=DATETIME_LOCAL_FORMAT,
            attrs={'class': 'form-input', 'type': 'datetime-local'},
        ),
    )
    registration_opening = forms.DateTimeField(
        input_formats=DATETIME_INPUT_FORMATS,
        widget=forms.DateTimeInput(
            format=DATETIME_LOCAL_FORMAT,
            attrs={'class': 'form-input', 'type': 'datetime-local'},
        ),
    )
    registration_deadline = forms.DateTimeField(
        input_formats=DATETIME_INPUT_FORMATS,
        widget=forms.DateTimeInput(
            format=DATETIME_LOCAL_FORMAT,
            attrs={'class': 'form-input', 'type': 'datetime-local'},
        ),
    )

    class Meta:
        model = Event
        fields = [
            'title', 'description', 'poster', 'event_date', 'venue', 'total_slots',
            'starting_number', 'ending_number', 'allocation_mode',
            'registration_opening', 'registration_deadline', 'status',
            'allow_multiple_per_email',
        ]
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g. Annual Tech Summit 2026'}),
            'description': forms.Textarea(attrs={'class': 'form-input', 'rows': 4, 'placeholder': 'Share event details, check-in instructions, or slot rules...'}),
            'poster': forms.FileInput(attrs={'class': 'form-input', 'accept': 'image/*'}),
            'venue': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g. Main Auditorium or Online'}),
            'total_slots': forms.NumberInput(attrs={'class': 'form-input', 'min': 1, 'max': MAX_EVENT_SLOTS}),
            'starting_number': forms.NumberInput(attrs={'class': 'form-input', 'min': 1}),
            'ending_number': forms.NumberInput(attrs={'class': 'form-input', 'min': 1}),
            'allocation_mode': forms.Select(attrs={'class': 'form-input'}),
            'status': forms.Select(attrs={'class': 'form-input'}),
            'allow_multiple_per_email': forms.CheckboxInput(attrs={'class': 'h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500'}),
        }
        help_texts = {
            'poster': 'Optional. Upload an image to display on the public event page.',
        }

    def clean(self):
        cleaned = super().clean()
        starting = cleaned.get('starting_number')
        ending = cleaned.get('ending_number')
        total = cleaned.get('total_slots')
        opening = cleaned.get('registration_opening')
        deadline = cleaned.get('registration_deadline')

        if starting is not None and ending is not None and total is not None:
            if ending < starting:
                self.add_error('ending_number', 'Ending number must be at least the starting number.')
            elif total != ending - starting + 1:
                self.add_error('total_slots', 'Total slots must match the configured number range.')
            elif total > MAX_EVENT_SLOTS:
                self.add_error('total_slots', f'Total slots cannot exceed {MAX_EVENT_SLOTS:,} per event.')

        if opening is not None and deadline is not None and deadline <= opening:
            self.add_error('registration_deadline', 'Deadline must be after the registration opening date.')

        return cleaned
