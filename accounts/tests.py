from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from eventslot.settings import _parse_database_url


class AccountsAndHealthTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user('organizer', 'org@example.com', 'StrongPass123!')

    def test_parse_database_url_handles_special_chars_in_password(self):
        cfg = _parse_database_url(
            'postgresql://pguser:p@ss#w:o/r?d@localhost:5432/eventslot?sslmode=require',
            conn_max_age=60,
            ssl_require=False,
        )
        self.assertEqual(cfg['ENGINE'], 'django.db.backends.postgresql')
        self.assertEqual(cfg['USER'], 'pguser')
        self.assertEqual(cfg['PASSWORD'], 'p@ss#w:o/r?d')
        self.assertEqual(cfg['HOST'], 'localhost')
        self.assertEqual(cfg['PORT'], 5432)
        self.assertEqual(cfg['NAME'], 'eventslot')

    def test_health_check(self):
        response = self.client.get(reverse('health_check'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'status': 'ok', 'database': 'ok'})

    @override_settings(SECURE_SSL_REDIRECT=True)
    def test_health_check_exempt_from_ssl_redirect(self):
        response = self.client.get(reverse('health_check'))
        self.assertEqual(response.status_code, 200)

    def test_login_honors_safe_next_and_blocks_open_redirect(self):
        events_url = reverse('event_list')
        response = self.client.post(
            f"{reverse('accounts_login')}?next={events_url}",
            {'username': 'organizer', 'password': 'StrongPass123!'},
        )
        self.assertRedirects(response, events_url)

        self.client.post(reverse('accounts_logout'))
        response = self.client.post(
            reverse('accounts_login'),
            {'username': 'organizer', 'password': 'StrongPass123!', 'next': 'https://evil.example/phish'},
        )
        self.assertRedirects(response, reverse('dashboard'))

    def test_organizer_can_sign_up_and_is_logged_in(self):
        response = self.client.get(reverse('accounts_signup'))
        self.assertEqual(response.status_code, 200)

        response = self.client.post(reverse('accounts_signup'), {
            'username': 'new-organizer',
            'first_name': 'New',
            'last_name': 'Organizer',
            'email': 'new-organizer@example.com',
            'password1': 'StrongPass789!',
            'password2': 'StrongPass789!',
        })
        self.assertRedirects(response, reverse('dashboard'))
        self.assertTrue(User.objects.filter(username='new-organizer').exists())
        self.assertEqual(response.wsgi_request.user.username, 'new-organizer')

    def test_login_rate_limiting(self):
        for _ in range(10):
            resp = self.client.post(reverse('accounts_login'), {'username': 'organizer', 'password': 'wrong'})
            self.assertEqual(resp.status_code, 200)
        blocked = self.client.post(reverse('accounts_login'), {'username': 'organizer', 'password': 'wrong'})
        self.assertEqual(blocked.status_code, 429)

    def test_logout_requires_post(self):
        self.client.force_login(self.user)
        get_resp = self.client.get(reverse('accounts_logout'))
        self.assertEqual(get_resp.status_code, 405)
        post_resp = self.client.post(reverse('accounts_logout'))
        self.assertRedirects(post_resp, reverse('accounts_login'))

    def test_account_settings_profile_and_password_update(self):
        self.client.force_login(self.user)
        resp = self.client.post(reverse('account_settings'), {
            'action': 'profile',
            'first_name': 'Reagan',
            'last_name': 'Organizer',
            'email': 'reagan@example.com',
        })
        self.assertRedirects(resp, reverse('account_settings'))
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, 'Reagan')
        self.assertEqual(self.user.email, 'reagan@example.com')

        pw_resp = self.client.post(reverse('account_settings'), {
            'action': 'password',
            'old_password': 'StrongPass123!',
            'new_password1': 'NewerStrongPass456!',
            'new_password2': 'NewerStrongPass456!',
        })
        self.assertRedirects(pw_resp, reverse('account_settings'))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('NewerStrongPass456!'))
