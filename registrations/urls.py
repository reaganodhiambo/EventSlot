from django.urls import path
from . import views

urlpatterns = [
    path('events/<str:token>/', views.public_event, name='public_event'),
    path('events/<str:token>/availability/', views.availability, name='slot_availability'),
    path('events/<str:token>/register/', views.register, name='register_slot'),
    path('confirmation/<str:reference>/', views.confirmation, name='registration_confirmation'),
    path('participants/', views.participants, name='participants'),
    path('participants/export/', views.export_csv, name='participants_export'),
    path('registrations/<int:registration_id>/cancel/', views.cancel_registration, name='cancel_registration'),
]
