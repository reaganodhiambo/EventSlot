import logging

from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from eventslot.security import get_client_ip, get_safe_redirect_url, is_rate_limited
from .forms import (
    AccountProfileForm,
    OrganizerSignUpForm,
    StyledAuthenticationForm,
    StyledPasswordChangeForm,
)

logger = logging.getLogger(__name__)


def signup_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    form = OrganizerSignUpForm(request.POST or None)
    if request.method == 'POST':
        client_ip = get_client_ip(request)
        if is_rate_limited(f'signup:{client_ip}', limit=10, window_seconds=300):
            logger.warning('Rate-limited organizer sign-up attempt from ip=%s', client_ip)
            form.add_error(None, 'Too many sign-up attempts. Please wait 5 minutes and try again.')
            return render(request, 'accounts/signup.html', {'form': form}, status=429)

        if form.is_valid():
            user = form.save()
            login(request, user)
            logger.info('Organizer account created: user=%s', user.username)
            return redirect('dashboard')

    return render(request, 'accounts/signup.html', {'form': form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    next_url = request.POST.get('next') or request.GET.get('next') or ''
    form = StyledAuthenticationForm(request, data=request.POST or None)

    if request.method == 'POST':
        client_ip = get_client_ip(request)
        username = request.POST.get('username', '').strip().lower()
        rate_key = f'login:{client_ip}:{username}'
        if is_rate_limited(rate_key, limit=10, window_seconds=300):
            logger.warning('Rate-limited login attempt for username=%s ip=%s', username, client_ip)
            form.add_error(None, 'Too many sign-in attempts. Please wait 5 minutes and try again.')
            return render(request, 'accounts/login.html', {'form': form, 'next': next_url}, status=429)

        if form.is_valid():
            user = form.get_user()
            login(request, user)
            logger.info('Organizer signed in: user=%s ip=%s', user.username, client_ip)
            target = get_safe_redirect_url(request, next_url, reverse('dashboard'))
            return redirect(target)

    return render(request, 'accounts/login.html', {'form': form, 'next': next_url})


@login_required
@require_POST
def logout_view(request):
    logger.info('Organizer signed out: user=%s', request.user.username)
    logout(request)
    messages.info(request, 'You have been signed out.')
    return redirect('accounts_login')


@login_required
def account_settings(request):
    profile_form = AccountProfileForm(instance=request.user)
    password_form = StyledPasswordChangeForm(user=request.user)

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'profile':
            profile_form = AccountProfileForm(request.POST, instance=request.user)
            if profile_form.is_valid():
                profile_form.save()
                messages.success(request, 'Account profile updated.')
                return redirect('account_settings')
        elif action == 'password':
            password_form = StyledPasswordChangeForm(user=request.user, data=request.POST)
            if password_form.is_valid():
                user = password_form.save()
                update_session_auth_hash(request, user)
                messages.success(request, 'Password changed successfully.')
                return redirect('account_settings')

    return render(request, 'accounts/settings.html', {
        'profile_form': profile_form,
        'password_form': password_form,
    })
