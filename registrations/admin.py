from django.contrib import admin
from .models import CancellationAudit, Registration


@admin.register(Registration)
class RegistrationAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'email', 'event', 'slot', 'registration_status', 'registration_reference', 'registered_at')
    list_filter = ('registration_status', 'event', 'registered_at')
    search_fields = ('full_name', 'email', 'phone_number', 'registration_reference', 'event__title')
    readonly_fields = ('registration_reference', 'registered_at', 'cancelled_at')
    raw_id_fields = ('event', 'slot')
    date_hierarchy = 'registered_at'


@admin.register(CancellationAudit)
class CancellationAuditAdmin(admin.ModelAdmin):
    list_display = ('registration', 'cancelled_by', 'reason', 'cancelled_at')
    list_filter = ('cancelled_at',)
    search_fields = ('registration__registration_reference', 'registration__email', 'reason')
    readonly_fields = ('cancelled_at',)
    raw_id_fields = ('registration', 'cancelled_by')
