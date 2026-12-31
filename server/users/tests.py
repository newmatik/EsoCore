from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from devices.models import Device, Site

from .models import Dashboard, UserDeviceRole, UserProfile

# ---------------------------------------------------------------------------
# Model tests
# ---------------------------------------------------------------------------


class UserProfileModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="testuser", password="pass1234")

    def test_create_profile(self):
        profile = UserProfile.objects.create(
            user=self.user, company="Newmatik", phone="+49123456789"
        )
        self.assertIn("testuser", str(profile))
        self.assertEqual(profile.timezone, "UTC")
        self.assertTrue(profile.is_active)


class UserDeviceRoleModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="testuser", password="pass1234")
        self.admin = User.objects.create_user(username="admin", password="pass1234")
        self.site = Site.objects.create(name="Site 1", customer=self.admin)

    def test_create_role(self):
        role = UserDeviceRole.objects.create(
            user=self.user,
            site=self.site,
            role="operator",
            granted_by=self.admin,
        )
        self.assertIn("operator", str(role))
        self.assertTrue(role.is_active)
        self.assertEqual(role.role, "operator")


class DashboardModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="testuser", password="pass1234")

    def test_create_dashboard(self):
        dashboard = Dashboard.objects.create(
            name="Main Dashboard",
            user=self.user,
            layout={"columns": 2},
            widgets=[{"type": "chart", "metric": "temperature"}],
        )
        self.assertIn("testuser", str(dashboard))
        self.assertFalse(dashboard.is_default)
        self.assertFalse(dashboard.is_public)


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

    def test_create_profile_belongs_to_the_caller(self):
        self.profile.delete()
        response = self.client.post(
            "/api/users/profiles/", {"company": "Newmatik"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(UserProfile.objects.get().user, self.user)

    def test_second_profile_is_rejected(self):
        response = self.client.post(
            "/api/users/profiles/", {"company": "Again"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(UserProfile.objects.get().company, "Newmatik")

    def test_signed_out_lists_are_empty(self):
        for path in ("profiles", "dashboards"):
            response = APIClient().get(f"/api/users/{path}/")
            self.assertEqual(response.status_code, status.HTTP_200_OK)
            self.assertEqual(response.data["results"], [])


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

    def test_granter_is_always_the_caller(self):
        response = self.client.post(
            "/api/users/roles/",
            {"user": self.user.pk, "site": self.site.pk, "granted_by": self.user.pk},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        role = UserDeviceRole.objects.get()
        self.assertEqual(role.granted_by, self.admin)
        response = self.client.patch(
            f"/api/users/roles/{role.pk}/",
            {"role": "technician", "granted_by": self.user.pk},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        role.refresh_from_db()
        self.assertEqual(role.role, "technician")
        self.assertEqual(role.granted_by, self.admin)

    def test_holder_can_read_but_not_change_the_role(self):
        role = UserDeviceRole.objects.create(
            user=self.user, site=self.site, role="viewer", granted_by=self.admin
        )
        url = f"/api/users/roles/{role.pk}/"
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.get(url).status_code, status.HTTP_200_OK)
        for response in (
            self.client.patch(url, {"role": "owner"}, format="json"),
            self.client.delete(url),
        ):
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        role.refresh_from_db()
        self.assertEqual(role.role, "viewer")

    def test_granter_without_the_site_can_no_longer_change_the_role(self):
        role = UserDeviceRole.objects.create(
            user=self.user, site=self.site, role="viewer", granted_by=self.admin
        )
        self.site.customer = self.user
        self.site.save()
        response = self.client.patch(
            f"/api/users/roles/{role.pk}/", {"role": "owner"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_device_role_is_managed_by_the_owner_of_its_site(self):
        device = Device.objects.create(
            serial_number="SN-001", model="Edge v1", api_key="key-001", site=self.site
        )
        role = UserDeviceRole.objects.create(
            user=self.user, device=device, role="viewer", granted_by=self.admin
        )
        for caller, expected in (
            (self.user, status.HTTP_403_FORBIDDEN),
            (self.admin, status.HTTP_200_OK),
        ):
            self.client.force_authenticate(caller)
            response = self.client.patch(
                f"/api/users/roles/{role.pk}/", {"role": "operator"}, format="json"
            )
            self.assertEqual(response.status_code, expected)

    def test_only_staff_manage_a_role_without_device_and_site(self):
        payload = {"user": self.admin.pk, "role": "owner"}
        response = self.client.post("/api/users/roles/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        own = UserDeviceRole.objects.create(
            user=self.user, site=self.site, granted_by=self.admin
        )
        response = self.client.patch(
            f"/api/users/roles/{own.pk}/", {"site": None}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        self.admin.is_staff = True
        self.admin.save()
        response = self.client.post("/api/users/roles/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        response = self.client.delete(f"/api/users/roles/{response.data['id']}/")
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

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

    def test_login_missing_password(self):
        response = self.client.post(
            "/api/auth/login/",
            {"username": "testuser"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_login_with_malformed_values_is_a_bad_request(self):
        for body in (
            {"username": None, "email": None, "password": "pass1234"},
            {"username": 5, "password": "pass1234"},
            {"username": "testuser", "password": None},
            ["testuser", "pass1234"],
        ):
            with self.subTest(body=body):
                response = self.client.post("/api/auth/login/", body, format="json")
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_login_with_null_username_falls_back_to_the_email(self):
        response = self.client.post(
            "/api/auth/login/",
            {"username": None, "email": "test@example.com", "password": "pass1234"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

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
