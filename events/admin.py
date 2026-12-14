from django.contrib import admin
from .models import Event, Slot


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ('title', 'organizer', 'status', 'allocation_mode', 'total_slots', 'event_date', 'created_at')
    list_filter = ('status', 'allocation_mode', 'allow_multiple_per_email', 'event_date')
    search_fields = ('title', 'venue', 'public_token', 'organizer__username', 'organizer__email')
    readonly_fields = ('public_token', 'created_at', 'updated_at')
    raw_id_fields = ('organizer',)
    date_hierarchy = 'event_date'


@admin.register(Slot)
class SlotAdmin(admin.ModelAdmin):
    list_display = ('event', 'number', 'status', 'created_at')
    list_filter = ('status', 'event')
    search_fields = ('event__title', 'number')
    raw_id_fields = ('event',)
