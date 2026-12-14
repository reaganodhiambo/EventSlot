from django.urls import path
from . import views

urlpatterns = [
    path('contact/', views.contact_page, name='contact_page'),
    path('lookup/', views.lookup_registration, name='lookup_registration'),
    path('events/<str:token>/', views.public_event, name='public_event'),
    path('events/<str:token>/poster/', views.event_poster, name='event_poster'),
    path('events/<str:token>/availability/', views.availability, name='slot_availability'),
    path('events/<str:token>/register/', views.register, name='register_slot'),
    path('events/<str:token>/calendar.ics', views.event_ics, name='event_ics'),
    path('confirmation/<str:reference>/', views.confirmation, name='registration_confirmation'),
    path('participants/', views.participants, name='participants'),
    path('participants/export/', views.export_csv, name='participants_export'),
    path('registrations/<int:registration_id>/cancel/', views.cancel_registration, name='cancel_registration'),
]
