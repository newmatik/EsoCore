from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from devices.models import Device, Site

from .models import Dashboard, UserDeviceRole, UserProfile

# ---------------------------------------------------------------------------
# API endpoint tests
# ---------------------------------------------------------------------------


class UserProfileViewSetTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username="testuser", password="pass1234")
        self.token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")
        self.profile = UserProfile.objects.create(user=self.user, company="Newmatik")

    def test_list_own_profile(self):
        response = self.client.get("/api/users/profiles/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data["results"]
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["company"], "Newmatik")

    def test_cannot_see_other_profiles(self):
        other = User.objects.create_user(username="other", password="pass1234")
        UserProfile.objects.create(user=other, company="Other Corp")
        response = self.client.get("/api/users/profiles/")
        self.assertEqual(len(response.data["results"]), 1)

    def test_update_profile(self):
        response = self.client.patch(
            f"/api/users/profiles/{self.profile.pk}/",
            {"company": "Updated Corp", "phone": "+491111"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.company, "Updated Corp")


class UserDeviceRoleViewSetTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username="testuser", password="pass1234")
        self.admin = User.objects.create_user(username="admin", password="pass1234")
        self.token = Token.objects.create(user=self.admin)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")
        self.site = Site.objects.create(name="Site 1", customer=self.admin)

    def test_create_role(self):
        response = self.client.post(
            "/api/users/roles/",
            {
                "user": self.user.pk,
                "site": self.site.pk,
                "role": "operator",
                "granted_by": self.admin.pk,
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(UserDeviceRole.objects.count(), 1)

    def test_list_granted_roles(self):
        UserDeviceRole.objects.create(
            user=self.user,
            site=self.site,
            role="viewer",
            granted_by=self.admin,
        )
        response = self.client.get("/api/users/roles/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)

    def test_create_rejects_another_users_site_and_device(self):
        other_site = Site.objects.create(name="Other Site", customer=self.user)
        other_device = Device.objects.create(
            serial_number="SN-009", model="Edge v1", api_key="key-009", site=other_site
        )
        for target in ({"site": other_site.pk}, {"device": str(other_device.pk)}):
            response = self.client.post(
                "/api/users/roles/",
                {"user": self.user.pk, "role": "operator", **target},
                format="json",
            )
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertEqual(list(response.data), list(target))
        self.assertEqual(UserDeviceRole.objects.count(), 0)

    def test_role_is_visible_to_its_holder_but_not_to_others(self):
        UserDeviceRole.objects.create(
            user=self.user, site=self.site, role="viewer", granted_by=self.admin
        )
        stranger = User.objects.create_user(username="stranger", password="pass1234")
        for user, visible in ((self.user, 1), (stranger, 0)):
            self.client.force_authenticate(user)
            response = self.client.get("/api/users/roles/")
            self.assertEqual(len(response.data["results"]), visible)

    def test_label_names_the_device_the_site_or_global(self):
        """The admin lists roles by this label; a role may have no target."""
        device = Device(serial_number="SN-001", site=self.site)
        for target, label in (
            ({"device": device, "site": self.site}, "testuser - viewer on SN-001"),
            ({"site": self.site}, "testuser - viewer on Site 1"),
            ({}, "testuser - viewer on Global"),
        ):
            self.assertEqual(str(UserDeviceRole(user=self.user, **target)), label)


class DashboardViewSetTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username="testuser", password="pass1234")
        self.token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")

    def test_create_dashboard(self):
        response = self.client.post(
            "/api/users/dashboards/",
            {
                "name": "My Dashboard",
                "layout": {"columns": 2},
                "widgets": [{"type": "chart"}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        dashboard = Dashboard.objects.get()
        self.assertEqual(dashboard.user, self.user)

    def test_list_own_dashboards(self):
        Dashboard.objects.create(name="Dash 1", user=self.user, layout={}, widgets=[])
        other = User.objects.create_user(username="other", password="pass1234")
        Dashboard.objects.create(name="Other Dash", user=other, layout={}, widgets=[])
        response = self.client.get("/api/users/dashboards/")
        results = response.data["results"]
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["name"], "Dash 1")

    def test_update_dashboard(self):
        dash = Dashboard.objects.create(
            name="Dash", user=self.user, layout={}, widgets=[]
        )
        response = self.client.patch(
            f"/api/users/dashboards/{dash.pk}/",
            {"name": "Updated"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        dash.refresh_from_db()
        self.assertEqual(dash.name, "Updated")

    def test_delete_dashboard(self):
        dash = Dashboard.objects.create(
            name="Dash", user=self.user, layout={}, widgets=[]
        )
        response = self.client.delete(f"/api/users/dashboards/{dash.pk}/")
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(Dashboard.objects.count(), 0)

    def test_create_rejects_another_users_site(self):
        other = User.objects.create_user(username="other", password="pass1234")
        other_site = Site.objects.create(name="Other Site", customer=other)
        response = self.client.post(
            "/api/users/dashboards/",
            {"name": "Spy", "site": other_site.pk, "layout": {}, "widgets": []},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("site", response.data)
        self.assertEqual(Dashboard.objects.count(), 0)


# ---------------------------------------------------------------------------
# Auth endpoint tests
# ---------------------------------------------------------------------------


class AuthViewTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="testuser",
            email="test@example.com",
            password="pass1234",
            first_name="Test",
            last_name="User",
        )

    def test_login_with_username(self):
        response = self.client.post(
            "/api/auth/login/",
            {"username": "testuser", "password": "pass1234"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("token", response.data)
        self.assertEqual(response.data["user"]["username"], "testuser")

    def test_login_with_email(self):
        response = self.client.post(
            "/api/auth/login/",
            {"email": "test@example.com", "password": "pass1234"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("token", response.data)

    def test_login_invalid_credentials(self):
        response = self.client.post(
            "/api/auth/login/",
            {"username": "testuser", "password": "wrong"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_login_inactive_user_is_rejected(self):
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])
        for identifier in ({"username": "testuser"}, {"email": "test@example.com"}):
            response = self.client.post(
                "/api/auth/login/",
                {**identifier, "password": "pass1234"},
                format="json",
            )
            self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
            self.assertNotIn("token", response.data)
        self.assertFalse(Token.objects.filter(user=self.user).exists())

    def test_login_with_email_shared_by_two_users_is_rejected(self):
        # Email is not unique on the User model: an ambiguous email must not
        # log in either account (and must not raise a 500).
        User.objects.create_user(
            username="other", email="test@example.com", password="pass1234"
        )
        response = self.client.post(
            "/api/auth/login/",
            {"email": "test@example.com", "password": "pass1234"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_login_with_email_and_wrong_password(self):
        response = self.client.post(
            "/api/auth/login/",
            {"email": "test@example.com", "password": "wrong"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_login_missing_identifier(self):
        response = self.client.post(
            "/api/auth/login/",
            {"username": "  ", "password": "pass1234"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["detail"], "Username or email is required.")

    def test_second_login_returns_the_same_token(self):
        """A login on a second device must not sign the first one out."""
        credentials = {"username": "testuser", "password": "pass1234"}
        first, second = (
            self.client.post("/api/auth/login/", credentials, format="json")
            for _ in range(2)
        )
        self.assertEqual(first.data["token"], second.data["token"])

    def test_login_missing_password(self):
        response = self.client.post(
            "/api/auth/login/",
            {"username": "testuser"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_me_authenticated(self):
        token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        response = self.client.get("/api/auth/me/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["username"], "testuser")
        self.assertIn("is_staff", response.data)

    def test_me_unauthenticated(self):
        response = self.client.get("/api/auth/me/")
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )

    def test_logout(self):
        token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        response = self.client.post("/api/auth/logout/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # Token should be deleted
        self.assertFalse(Token.objects.filter(user=self.user).exists())
