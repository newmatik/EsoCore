import os
import tomllib
from io import StringIO
from pathlib import Path
from unittest import mock

from django.apps import apps
from django.conf import settings
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from assets.models import Asset
from devices.models import Device, Site
from esocore_api.pagination import with_stable_ordering
from esocore_api.settings import DEFAULT_CORS_ALLOWED_ORIGINS, env_list
from events.models import SystemEvent


class CorsAllowedOriginsSettingTests(SimpleTestCase):
    def test_default_origins_when_env_unset(self):
        env = {k: v for k, v in os.environ.items() if k != "CORS_ALLOWED_ORIGINS"}
        with mock.patch.dict(os.environ, env, clear=True):
            origins = env_list("CORS_ALLOWED_ORIGINS", DEFAULT_CORS_ALLOWED_ORIGINS)
        self.assertEqual(origins, DEFAULT_CORS_ALLOWED_ORIGINS)
        self.assertIn("http://localhost:3080", origins)
        self.assertIn("http://127.0.0.1:3080", origins)

    def test_parses_comma_separated_env_value(self):
        value = " https://portal.example.com, ,https://admin.example.com ,"
        with mock.patch.dict(os.environ, {"CORS_ALLOWED_ORIGINS": value}):
            origins = env_list("CORS_ALLOWED_ORIGINS", DEFAULT_CORS_ALLOWED_ORIGINS)
        self.assertEqual(
            origins, ["https://portal.example.com", "https://admin.example.com"]
        )

    def test_loaded_setting_matches_environment(self):
        expected = env_list("CORS_ALLOWED_ORIGINS", DEFAULT_CORS_ALLOWED_ORIGINS)
        self.assertEqual(settings.CORS_ALLOWED_ORIGINS, expected)


class ApiRootTests(TestCase):
    """``GET /api/`` answers with the hand-written endpoint listing."""

    def test_api_root_lists_the_endpoints(self):
        response = APIClient().get("/api/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["docs"], "/api/docs/")
        self.assertEqual(response.json()["devices"], "/api/devices/")


class DashboardSummaryTests(TestCase):
    """``GET /api/dashboard/summary/`` feeds the portal's counters and charts."""

    url = "/api/dashboard/summary/"

    def _populate(self, user, prefix, device_statuses):
        """Create a site with an asset and one device per status; return the devices."""
        site = Site.objects.create(name=f"{prefix} site", customer=user)
        Asset.objects.create(
            asset_id=f"{prefix}-asset",
            site=site,
            asset_type="pump",
            make="Make",
            model="Model",
        )
        return [
            Device.objects.create(
                serial_number=f"{prefix}-{index}",
                model="Edge v1",
                api_key=f"{prefix}-key-{index}",
                site=site,
                status=status,
            )
            for index, status in enumerate(device_statuses)
        ]

    def _add_event(self, device, severity, status="active"):
        SystemEvent.objects.create(
            device=device,
            event_type="test",
            severity=severity,
            status=status,
            description="Event",
        )

    def test_counts_only_the_users_own_data_and_open_alerts(self):
        user = User.objects.create_user(username="owner", password="pass1234")
        other = User.objects.create_user(username="other", password="pass1234")
        device, *_ = self._populate(
            user, "own", ["active", "active", "offline", "maintenance", "inactive"]
        )
        self._add_event(device, "high")
        self._add_event(device, "high")
        self._add_event(device, "low")
        for closed in ("acknowledged", "resolved", "suppressed"):
            self._add_event(device, "critical", closed)
        foreign, *_ = self._populate(other, "other", ["active", "offline"])
        self._add_event(foreign, "critical")

        client = APIClient()
        client.force_authenticate(user)
        response = client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "total_devices": 5,
                "online_devices": 2,
                "offline_devices": 1,
                "maintenance_devices": 1,
                "active_alerts": 3,
                "total_assets": 1,
                "total_sites": 1,
                "device_status_breakdown": {
                    "active": 2,
                    "inactive": 1,
                    "maintenance": 1,
                    "offline": 1,
                },
                "alert_severity_breakdown": {
                    "low": 1,
                    "medium": 0,
                    "high": 2,
                    "critical": 0,
                },
            },
        )

    def test_requires_a_signed_in_user(self):
        # 403 rather than 401: SessionAuthentication, listed first, sends no challenge.
        self.assertIn(APIClient().get(self.url).status_code, (401, 403))


class StableOrderingTests(TestCase):
    """Pages are cut with LIMIT/OFFSET, so every list needs a total order."""

    def test_unordered_queryset_is_ordered_by_primary_key(self):
        queryset = with_stable_ordering(Device.objects.all())
        self.assertEqual(queryset.query.order_by, ("pk",))

    def test_primary_key_breaks_ties_of_the_requested_ordering(self):
        queryset = with_stable_ordering(Device.objects.order_by("-last_seen", "status"))
        self.assertEqual(queryset.query.order_by, ("-last_seen", "status", "pk"))

    def test_ordering_that_ends_in_the_primary_key_is_kept(self):
        for field in ("pk", "-pk", "id", "-id"):
            queryset = with_stable_ordering(Device.objects.order_by("status", field))
            self.assertEqual(queryset.query.order_by, ("status", field))

    def test_sliced_queryset_and_lists_are_left_alone(self):
        sliced = Device.objects.all()[:5]
        self.assertIs(with_stable_ordering(sliced), sliced)
        rows = [1, 2, 3]
        self.assertIs(with_stable_ordering(rows), rows)

    def test_pages_of_a_list_cover_every_row_once(self):
        user = User.objects.create_user(username="pager", password="pass1234")
        token = Token.objects.create(user=user)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        site = Site.objects.create(name="Site 1", customer=user)
        Device.objects.bulk_create(
            Device(
                serial_number=f"SN-{index:03d}",
                model="Edge v1",
                api_key=f"key-{index:03d}",
                site=site,
            )
            for index in range(7)
        )

        seen = []
        for page in (1, 2, 3):
            response = client.get(
                "/api/devices/devices/", {"page": page, "page_size": 3}
            )
            self.assertEqual(response.status_code, 200)
            seen.extend(row["id"] for row in response.data["results"])

        self.assertEqual(len(seen), 7)
        self.assertEqual(len(set(seen)), 7)
        self.assertEqual(seen, sorted(seen))


class MigrationStateTests(TestCase):
    """Keep the project's migrations in step with its models."""

    def test_local_apps_are_the_project_apps(self):
        """List in LOCAL_APPS exactly the installed apps that live in this project."""
        listed = set()
        for entry in settings.LOCAL_APPS:
            # An entry may be the module or its AppConfig class path.
            config = apps.get_containing_app_config(entry)
            self.assertIsNotNone(config, f"LOCAL_APPS entry {entry} is not installed")
            listed.add(config.name)
        self.assertEqual({config.name for config in project_app_configs()}, listed)

    def test_isort_knows_the_project_apps(self):
        """List every project app as first party for isort in pyproject.toml."""
        with open(Path(settings.BASE_DIR) / "pyproject.toml", "rb") as file:
            first_party = set(tomllib.load(file)["tool"]["isort"]["known_first_party"])
        names = {config.name for config in project_app_configs()}
        self.assertLessEqual(names, first_party)

    def test_models_match_the_migrations(self):
        """Fail, naming the missing migrations, when a project model change has none."""
        labels = [config.label for config in project_app_configs()]
        # Without labels makemigrations would check every installed app.
        self.assertTrue(labels, "No project apps found under BASE_DIR")
        output, errors = StringIO(), StringIO()
        try:
            call_command(
                "makemigrations",
                *labels,
                check=True,
                dry_run=True,
                interactive=False,
                verbosity=1,
                stdout=output,
                stderr=errors,
            )
        except SystemExit as exc:
            # Exit 1 means model changes without a migration.
            self.fail(
                f"makemigrations --check exited {exc.code}:\n"
                f"{output.getvalue()}{errors.getvalue()}"
            )


def project_app_configs():
    """Return the installed app configs whose code lives in this project, not in a dependency."""
    base = Path(settings.BASE_DIR).resolve()
    dependency_dirs = {"site-packages", "dist-packages", "__pypackages__"}
    configs = []
    for config in apps.get_app_configs():
        path = Path(config.path).resolve()
        if path.is_relative_to(base) and not dependency_dirs & set(
            path.relative_to(base).parts
        ):
            configs.append(config)
    return configs
