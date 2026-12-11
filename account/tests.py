from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
import jwt
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken

from .authentication import ACCESS_COOKIE_NAME, REFRESH_COOKIE_NAME
from .models import UserProfile

User = get_user_model()


class AccountViewsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="stockroom-user",
            email="stockroom@example.com",
            password="Test-Only-Unique-9182!",
            first_name="Stock",
            last_name="Keeper",
        )
        UserProfile.objects.create(user=self.user)

    def test_login_issues_httponly_jwt_cookies(self):
        response = self.client.post(
            reverse("account:login"),
            {"username": self.user.username, "password": "Test-Only-Unique-9182!"},
        )

        self.assertRedirects(response, reverse("dashboard"))
        access_cookie = response.cookies[ACCESS_COOKIE_NAME]
        refresh_cookie = response.cookies[REFRESH_COOKIE_NAME]
        self.assertTrue(access_cookie["httponly"])
        self.assertTrue(refresh_cookie["httponly"])
        access_payload = jwt.decode(
            access_cookie.value,
            settings.SECRET_KEY,
            algorithms=["HS256"],
        )
        refresh_payload = jwt.decode(
            refresh_cookie.value,
            settings.SECRET_KEY,
            algorithms=["HS256"],
        )
        self.assertEqual(access_payload["user_id"], str(self.user.pk))
        self.assertEqual(refresh_payload["user_id"], str(self.user.pk))

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_password_reset_email_link_resets_password(self):
        login_page = self.client.get(reverse("account:login"))
        self.assertContains(login_page, reverse("account:password_reset"))

        response = self.client.post(
            reverse("account:password_reset"),
            {"email": self.user.email},
        )

        self.assertRedirects(response, reverse("account:password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        reset_email = mail.outbox[0]
        self.assertEqual(reset_email.to, [self.user.email])

        uidb64 = urlsafe_base64_encode(force_bytes(self.user.pk))
        token = default_token_generator.make_token(self.user)
        confirm_path = reverse(
            "account:password_reset_confirm",
            kwargs={"uidb64": uidb64, "token": token},
        )
        self.assertIn(confirm_path, reset_email.body)

        response = self.client.get(confirm_path)
        self.assertEqual(response.status_code, 302)
        confirm_path = confirm_path.replace(token, "set-password")
        self.assertEqual(response.headers["Location"], confirm_path)
        response = self.client.get(confirm_path)
        self.assertEqual(response.status_code, 200)

        response = self.client.post(
            confirm_path,
            {
                "new_password1": "A-New-Unique-Password-8392!",
                "new_password2": "A-New-Unique-Password-8392!",
            },
        )

        self.assertRedirects(
            response,
            reverse("account:password_reset_complete"),
        )
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("A-New-Unique-Password-8392!"))

        response = self.client.post(
            reverse("account:login"),
            {
                "username": self.user.username,
                "password": "A-New-Unique-Password-8392!",
            },
        )
        self.assertRedirects(response, reverse("dashboard"))

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_password_reset_does_not_disclose_unknown_email(self):
        response = self.client.post(
            reverse("account:password_reset"),
            {"email": "not-registered@example.com"},
        )

        self.assertRedirects(response, reverse("account:password_reset_done"))
        self.assertEqual(len(mail.outbox), 0)

    def test_cookie_jwt_authenticates_current_account_api(self):
        self.client.post(
            reverse("account:login"),
            {"username": self.user.username, "password": "Test-Only-Unique-9182!"},
        )
        self.client.cookies.pop(settings.SESSION_COOKIE_NAME, None)

        response = self.client.get(reverse("account:current_account"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["username"], self.user.username)
        self.assertEqual(response.json()["role"], UserProfile.Role.STAFF)

    def test_refresh_rotates_and_blacklists_previous_refresh_token(self):
        client = Client(enforce_csrf_checks=True)
        client.get(reverse("account:login"))
        csrf_token = client.cookies["csrftoken"].value
        client.post(
            reverse("account:login"),
            {"username": self.user.username, "password": "Test-Only-Unique-9182!"},
            HTTP_X_CSRFTOKEN=csrf_token,
        )
        csrf_token = client.cookies["csrftoken"].value
        old_refresh = client.cookies[REFRESH_COOKIE_NAME].value
        old_payload = jwt.decode(
            old_refresh,
            settings.SECRET_KEY,
            algorithms=["HS256"],
        )

        csrf_response = client.post(reverse("account:token_refresh"))
        self.assertEqual(csrf_response.status_code, 403)

        response = client.post(
            reverse("account:token_refresh"),
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        self.assertEqual(response.status_code, 204)
        self.assertNotEqual(
            response.cookies[REFRESH_COOKIE_NAME].value,
            old_refresh,
        )
        self.assertTrue(
            BlacklistedToken.objects.filter(token__jti=old_payload["jti"]).exists()
        )

    def test_logout_revokes_refresh_token_and_clears_cookies(self):
        self.client.post(
            reverse("account:login"),
            {"username": self.user.username, "password": "Test-Only-Unique-9182!"},
        )
        refresh_payload = jwt.decode(
            self.client.cookies[REFRESH_COOKIE_NAME].value,
            settings.SECRET_KEY,
            algorithms=["HS256"],
        )

        response = self.client.post(reverse("account:logout"))

        self.assertRedirects(response, reverse("account:login"))
        self.assertTrue(
            BlacklistedToken.objects.filter(token__jti=refresh_payload["jti"]).exists()
        )
        self.assertEqual(response.cookies[ACCESS_COOKIE_NAME]["max-age"], 0)
        self.assertEqual(response.cookies[REFRESH_COOKIE_NAME]["max-age"], 0)

    def test_registration_creates_user_and_staff_profile(self):
        response = self.client.post(
            reverse("account:register"),
            {
                "username": "new-keeper",
                "first_name": "New",
                "last_name": "Keeper",
                "email": "new-keeper@example.com",
                "password1": "Another-Unique-Password-9482!",
                "password2": "Another-Unique-Password-9482!",
            },
        )

        self.assertRedirects(response, reverse("account:login"))
        user = User.objects.get(username="new-keeper")
        self.assertTrue(user.check_password("Another-Unique-Password-9482!"))
        self.assertEqual(
            UserProfile.objects.get(user=user).role,
            UserProfile.Role.STAFF,
        )

    @override_settings(SECURE_SSL_REDIRECT=False)
    def test_registration_accepts_six_character_numeric_password(self):
        response = self.client.post(
            reverse("account:register"),
            {
                "username": "numeric-password",
                "first_name": "Numeric",
                "last_name": "Password",
                "email": "numeric-password@example.com",
                "password1": "123456",
                "password2": "123456",
            },
        )

        self.assertRedirects(response, reverse("account:login"))
        user = User.objects.get(username="numeric-password")
        self.assertTrue(user.check_password("123456"))

    @override_settings(SECURE_SSL_REDIRECT=False)
    def test_registration_rejects_password_shorter_than_six_characters(self):
        response = self.client.post(
            reverse("account:register"),
            {
                "username": "short-password",
                "first_name": "Short",
                "last_name": "Password",
                "email": "short-password@example.com",
                "password1": "12345",
                "password2": "12345",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "at least 6 characters")
        self.assertFalse(User.objects.filter(username="short-password").exists())

    def test_profile_can_be_updated(self):
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("account:profile"),
            {
                "first_name": "Updated",
                "last_name": "Name",
                "email": "updated@example.com",
            },
        )

        self.assertRedirects(response, reverse("account:profile"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "Updated")
        self.assertEqual(self.user.email, "updated@example.com")

    def test_inventory_requires_login(self):
        response = self.client.get(reverse("dashboard"))

        self.assertRedirects(
            response,
            f"{reverse('account:login')}?next={reverse('dashboard')}",
        )

    def test_login_sets_jwt_cookies_securely_when_csrf_is_enforced(self):
        client = Client(enforce_csrf_checks=True)
        client.get(reverse("account:login"))
        csrf_token = client.cookies["csrftoken"].value

        response = client.post(
            reverse("account:login"),
            {"username": self.user.username, "password": "Test-Only-Unique-9182!"},
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.cookies[ACCESS_COOKIE_NAME]["httponly"])
