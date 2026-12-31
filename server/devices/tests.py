import uuid
from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.db import IntegrityError, connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient, APIRequestFactory

from events.models import SystemEvent

from .auth import APIKeyAuthentication, DevicePrincipal
from .models import Device, DeviceConfiguration, FirmwareBundle, Site
from .serializers import DeviceSerializer

# ---------------------------------------------------------------------------
# Model tests
# ---------------------------------------------------------------------------


class SiteModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="testuser", password="pass1234")

    def test_unique_together(self):
        Site.objects.create(name="Factory A", customer=self.user)
        with self.assertRaises(IntegrityError):
            Site.objects.create(name="Factory A", customer=self.user)


class DeviceModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="testuser", password="pass1234")
        self.site = Site.objects.create(name="Site 1", customer=self.user)

    def test_unique_serial_number(self):
        Device.objects.create(
            serial_number="SN-001",
            model="Edge v1",
            api_key="key-001",
            site=self.site,
        )
        with self.assertRaises(IntegrityError):
            Device.objects.create(
                serial_number="SN-001",
                model="Edge v2",
                api_key="key-002",
                site=self.site,
            )


# ---------------------------------------------------------------------------
# API endpoint tests
# ---------------------------------------------------------------------------


class SiteViewSetTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username="testuser", password="pass1234")
        self.token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")
        self.site = Site.objects.create(name="My Site", customer=self.user)

    def test_list_sites(self):
        response = self.client.get("/api/devices/sites/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data["results"]
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["name"], "My Site")
        self.assertEqual(results[0]["device_count"], 0)

    def test_list_counts_the_devices_of_each_site(self):
        busy = Site.objects.create(name="Busy Site", customer=self.user)
        for index in range(2):
            Device.objects.create(
                serial_number=f"SN-{index}",
                model="Edge v1",
                api_key=f"key-{index}",
                site=busy,
            )
        response = self.client.get("/api/devices/sites/")
        counts = {row["name"]: row["device_count"] for row in response.data["results"]}
        self.assertEqual(counts, {"My Site": 0, "Busy Site": 2})

    def test_list_sites_filters_by_user(self):
        other_user = User.objects.create_user(username="other", password="pass1234")
        Site.objects.create(name="Other Site", customer=other_user)
        response = self.client.get("/api/devices/sites/")
        self.assertEqual(len(response.data["results"]), 1)

    def test_retrieve_site(self):
        response = self.client.get(f"/api/devices/sites/{self.site.pk}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["name"], "My Site")

    def test_unauthenticated_returns_empty(self):
        self.client.credentials()
        response = self.client.get("/api/devices/sites/")
        # DRF defaults to allowing unauthenticated access but queryset returns none()
        self.assertEqual(len(response.data["results"]), 0)


class DeviceViewSetTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username="testuser", password="pass1234")
        self.token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")
        self.site = Site.objects.create(name="My Site", customer=self.user)
        self.device = Device.objects.create(
            serial_number="SN-001",
            model="Edge v1",
            api_key="key-001",
            site=self.site,
        )

    def test_list_devices(self):
        response = self.client.get("/api/devices/devices/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)

    def test_retrieve_device(self):
        response = self.client.get(f"/api/devices/devices/{self.device.id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["serial_number"], "SN-001")
        self.assertEqual(response.data["site_name"], "My Site")
        # The key is the device's password; no client of this API needs it.
        self.assertNotIn("api_key", response.data)

    def test_another_users_device_is_hidden_and_cannot_be_changed(self):
        other = User.objects.create_user(username="other", password="pass1234")
        device = Device.objects.create(
            serial_number="SN-002",
            model="Edge v1",
            api_key="key-002",
            site=Site.objects.create(name="Other Site", customer=other),
        )
        response = self.client.get("/api/devices/devices/")
        self.assertEqual(
            [row["serial_number"] for row in response.data["results"]], ["SN-001"]
        )
        url = f"/api/devices/devices/{device.id}/"
        for response in (
            self.client.get(url),
            self.client.get(f"{url}configuration/"),
            self.client.post(
                f"{url}update_status/", {"status": "maintenance"}, format="json"
            ),
            self.client.delete(url),
        ):
            self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        device.refresh_from_db()
        self.assertEqual(device.status, "active")

    def test_update_status_action(self):
        response = self.client.post(
            f"/api/devices/devices/{self.device.id}/update_status/",
            {"status": "maintenance"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.device.refresh_from_db()
        self.assertEqual(self.device.status, "maintenance")

    def test_update_status_invalid(self):
        response = self.client.post(
            f"/api/devices/devices/{self.device.id}/update_status/",
            {"status": "invalid"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_patch_rejects_another_users_site(self):
        other = User.objects.create_user(username="other", password="pass1234")
        other_site = Site.objects.create(name="Other Site", customer=other)
        response = self.client.patch(
            f"/api/devices/devices/{self.device.id}/",
            {"site": other_site.pk},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.device.refresh_from_db()
        self.assertEqual(self.device.site_id, self.site.pk)

    def test_configuration_action(self):
        DeviceConfiguration.objects.create(
            device=self.device, sampling_rates={"vibration": 1000}
        )
        response = self.client.get(
            f"/api/devices/devices/{self.device.id}/configuration/"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["sampling_rates"]["vibration"], 1000)

    def test_configuration_not_found(self):
        response = self.client.get(
            f"/api/devices/devices/{self.device.id}/configuration/"
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class FirmwareBundleViewSetTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username="testuser", password="pass1234")
        self.token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")
        self.site = Site.objects.create(name="Site 1", customer=self.user)
        self.fw = FirmwareBundle.objects.create(
            version="1.5.0",
            hash="abc123",
            channel="stable",
            supported_models=["Edge v1"],
        )

    def test_list_firmware(self):
        response = self.client.get("/api/devices/firmware/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)

    def test_devices_action(self):
        Device.objects.create(
            serial_number="SN-001",
            model="Edge v1",
            firmware_version="1.4.0",
            api_key="key-001",
            site=self.site,
        )
        response = self.client.get(f"/api/devices/firmware/{self.fw.pk}/devices/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

    def _write_requests(self):
        detail = f"/api/devices/firmware/{self.fw.pk}/"
        payload = {
            "version": "9.9.9",
            "hash": "def456",
            "channel": "stable",
            "supported_models": ["Edge v1"],
        }
        return [
            ("post", "/api/devices/firmware/", payload),
            ("put", detail, {**payload, "version": self.fw.pk}),
            ("patch", detail, {"hash": "def456"}),
            ("delete", detail, None),
        ]

    def _assert_writes_refused(self, expected_status):
        for method, url, payload in self._write_requests():
            with self.subTest(method=method):
                response = getattr(self.client, method)(url, payload, format="json")
                self.assertEqual(response.status_code, expected_status)
        self.assertEqual(FirmwareBundle.objects.count(), 1)
        self.fw.refresh_from_db()
        self.assertEqual(self.fw.hash, "abc123")

    def test_non_staff_user_cannot_write_firmware(self):
        self._assert_writes_refused(status.HTTP_403_FORBIDDEN)

    def test_anonymous_cannot_write_firmware(self):
        self.client.credentials()
        response = self.client.post("/api/devices/firmware/", {}, format="json")
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )

    def test_device_api_key_cannot_write_firmware(self):
        device = Device.objects.create(
            serial_number="SN-001",
            model="Edge v1",
            firmware_version="1.4.0",
            api_key="key-001",
            site=self.site,
        )
        self.client.credentials(
            HTTP_X_DEVICE_ID=str(device.id), HTTP_X_API_KEY="key-001"
        )
        self._assert_writes_refused(status.HTTP_403_FORBIDDEN)

    def test_staff_user_can_write_firmware(self):
        self.user.is_staff = True
        self.user.save()
        expected = {"post": 201, "put": 200, "patch": 200, "delete": 204}
        for method, url, payload in self._write_requests():
            with self.subTest(method=method):
                response = getattr(self.client, method)(url, payload, format="json")
                self.assertEqual(response.status_code, expected[method])

    def test_non_staff_user_can_read_firmware(self):
        response = self.client.get(f"/api/devices/firmware/{self.fw.pk}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_devices_action_is_limited_to_caller_sites(self):
        Device.objects.create(
            serial_number="SN-001",
            model="Edge v1",
            firmware_version="1.4.0",
            api_key="key-001",
            site=self.site,
        )
        other = User.objects.create_user(username="other", password="pass1234")
        other_site = Site.objects.create(name="Other Site", customer=other)
        Device.objects.create(
            serial_number="SN-002",
            model="Edge v1",
            firmware_version="1.0.0",
            api_key="key-002",
            site=other_site,
        )
        response = self.client.get(f"/api/devices/firmware/{self.fw.pk}/devices/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["serial_number"], "SN-001")

    def test_devices_action_query_count_does_not_grow_with_devices(self):
        self.client.force_authenticate(self.user)
        expected = {}
        for index in range(25):
            device = Device.objects.create(
                serial_number=f"PERF-{index}",
                model="Edge v1",
                firmware_version="1.0.0",
                api_key=f"perf-key-{index}",
                site=self.site,
            )
            if index % 2 == 0:
                DeviceConfiguration.objects.create(
                    device=device, sampling_rates={"vibration": index + 1}
                )
            expected[str(device.pk)] = DeviceSerializer(device).data
            if index in (0, 24):
                with self.assertNumQueries(2):
                    response = self.client.get(
                        f"/api/devices/firmware/{self.fw.pk}/devices/"
                    )
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual(
                    {str(row["id"]): row for row in response.data}, expected
                )

    def test_devices_action_anonymous_is_empty(self):
        Device.objects.create(
            serial_number="SN-001",
            model="Edge v1",
            firmware_version="1.4.0",
            api_key="key-001",
            site=self.site,
        )
        self.client.credentials()
        response = self.client.get(f"/api/devices/firmware/{self.fw.pk}/devices/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, [])


# ---------------------------------------------------------------------------
# Device API key authentication (devices.auth)
# ---------------------------------------------------------------------------


class DeviceAPIKeyAuthenticationTests(TestCase):
    """Regression: a valid key used to raise AttributeError (500) because the
    authenticator read `is_active` from rest_framework_api_key's APIKey model
    and returned that key object as request.user."""

    def setUp(self):
        self.client = APIClient()
        self.owner = User.objects.create_user(username="owner", password="pass1234")
        self.site = Site.objects.create(name="Site 1", customer=self.owner)
        self.device = Device.objects.create(
            serial_number="SN-001",
            model="Edge v1",
            api_key="device-key-001",
            site=self.site,
        )
        self.factory = APIRequestFactory()

    def _authenticate(self, **headers):
        return APIKeyAuthentication().authenticate(
            self.factory.get("/api/devices/devices/", **headers)
        )

    def test_device_credentials_authenticate_as_the_device(self):
        for key_header in (
            {"HTTP_X_AUTH_KEY": "device-key-001"},
            {"HTTP_X_API_KEY": "device-key-001"},
            {"HTTP_AUTHORIZATION": "Api-Key device-key-001"},
        ):
            user, auth = self._authenticate(
                HTTP_X_DEVICE_ID=str(self.device.id), **key_header
            )
            self.assertIsInstance(user, DevicePrincipal)
            self.assertEqual(user.device, self.device)
            self.assertEqual(auth, self.device)

    def test_device_principal_has_no_user_rights(self):
        user, _ = self._authenticate(
            HTTP_X_DEVICE_ID=str(self.device.id), HTTP_X_API_KEY="device-key-001"
        )
        self.assertFalse(user.is_authenticated)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.has_perm("devices.change_device"))

    def test_valid_device_key_on_user_api_is_not_a_server_error(self):
        headers = {
            "HTTP_X_DEVICE_ID": str(self.device.id),
            "HTTP_X_API_KEY": "device-key-001",
        }
        response = self.client.get("/api/devices/devices/", **headers)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # A device sees none of its owner's data and cannot write.
        self.assertEqual(response.data["count"], 0)
        response = self.client.post(
            "/api/devices/sites/", {"name": "Injected"}, format="json", **headers
        )
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )
        self.assertFalse(Site.objects.filter(name="Injected").exists())

    def test_wrong_key_or_malformed_device_id_is_rejected(self):
        for headers in (
            {"HTTP_X_DEVICE_ID": str(self.device.id), "HTTP_X_API_KEY": "wrong"},
            {"HTTP_X_DEVICE_ID": str(uuid.uuid4()), "HTTP_X_API_KEY": "device-key-001"},
            {"HTTP_X_DEVICE_ID": "not-a-uuid", "HTTP_X_API_KEY": "device-key-001"},
        ):
            response = self.client.get("/api/devices/devices/", **headers)
            # DRF answers 403 rather than 401 because SessionAuthentication,
            # listed first, sends no WWW-Authenticate challenge.
            self.assertIn(
                response.status_code,
                (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
            )
            self.assertEqual(
                response.data["detail"], "Device not found or invalid API key"
            )

    def test_key_without_device_id_falls_back_to_other_authentication(self):
        self.assertIsNone(self._authenticate(HTTP_X_API_KEY="device-key-001"))
        token = Token.objects.create(user=self.owner)
        response = self.client.get(
            "/api/devices/devices/",
            HTTP_AUTHORIZATION=f"Token {token.key}",
            HTTP_X_API_KEY="stray-key",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)


class RemoveApiSecretMigrationTests(TransactionTestCase):
    """Migrating back over 0002 re-adds api_secret on a table with rows."""

    before = [("devices", "0001_initial")]
    after = [("devices", "0002_remove_device_api_secret")]

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def test_reverse_keeps_existing_devices(self):
        executor = MigrationExecutor(connection)
        executor.migrate(self.after)
        old_apps = executor.loader.project_state(self.after).apps
        customer = old_apps.get_model("auth", "User").objects.create(username="rev")
        site = old_apps.get_model("devices", "Site").objects.create(
            name="Rev", customer=customer
        )
        old_apps.get_model("devices", "Device").objects.create(
            serial_number="SN-REV", model="M1", api_key="k-rev", site=site
        )

        executor = MigrationExecutor(connection)
        executor.migrate(self.before)

        apps = executor.loader.project_state(self.before).apps
        device = apps.get_model("devices", "Device").objects.get(serial_number="SN-REV")
        self.assertEqual(device.api_secret, "")


# ---------------------------------------------------------------------------
# seed_data command (demo data; the portal's browser test runs on it)
# ---------------------------------------------------------------------------


class SeedDataCommandTests(TestCase):
    def _seed(self, **options):
        call_command("seed_data", stdout=StringIO(), **options)

    def test_seeded_admin_can_sign_in_and_sees_the_demo_data(self):
        self._seed()
        client = APIClient()
        response = client.post(
            "/api/auth/login/",
            {"email": "admin@esocore.local", "password": "admin"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        client.credentials(HTTP_AUTHORIZATION=f"Token {response.data['token']}")
        summary = client.get("/api/dashboard/summary/").data
        self.assertEqual(summary["total_sites"], 2)
        self.assertEqual(summary["total_devices"], 8)
        self.assertEqual(summary["total_assets"], 6)
        self.assertEqual(summary["active_alerts"], 4)
        for path in (
            "telemetry/packets",
            "telemetry/points",
            "telemetry/windows",
            "assets/cycles",
            "users/dashboards",
            "users/profiles",
        ):
            with self.subTest(path=path):
                self.assertGreater(client.get(f"/api/{path}/").data["count"], 0)

    def test_second_run_keeps_devices_and_a_changed_admin_password(self):
        self._seed()
        keys = dict(Device.objects.values_list("serial_number", "api_key"))
        admin = User.objects.get(username="admin")
        admin.set_password("changed")
        admin.save()

        self._seed()

        self.assertEqual(
            dict(Device.objects.values_list("serial_number", "api_key")), keys
        )
        admin.refresh_from_db()
        self.assertTrue(admin.check_password("changed"))

    def test_clear_replaces_the_data_and_keeps_other_accounts(self):
        self._seed()
        events = SystemEvent.objects.count()
        User.objects.create_user(username="colleague", password="pass1234")

        self._seed(clear=True)

        # Events are always added, so without --clear there would be twice as many.
        self.assertEqual(SystemEvent.objects.count(), events)
        self.assertEqual(Device.objects.count(), 8)
        self.assertTrue(User.objects.filter(username="colleague").exists())
