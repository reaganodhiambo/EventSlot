from django.urls import path
from . import views

urlpatterns = [
    path('', views.public_event_list, name='public_event_list'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('events/', views.event_list, name='event_list'),
    path('events/create/', views.event_create, name='event_create'),
    path('events/<int:event_id>/', views.event_detail, name='event_detail'),
    path('events/<int:event_id>/edit/', views.event_edit, name='event_edit'),
    path('events/<int:event_id>/status/', views.event_status_update, name='event_status_update'),
    path('events/<int:event_id>/delete/', views.event_delete, name='event_delete'),
    path('events/<int:event_id>/register-participant/', views.event_register_participant, name='event_register_participant'),
    path('events/<int:event_id>/qr.svg', views.event_qr, name='event_qr'),
]
