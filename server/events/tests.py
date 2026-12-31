from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from assets.models import Asset
from devices.models import Device, Site

from .models import AlertRule, NotificationQueue, SystemEvent

# ---------------------------------------------------------------------------
# API endpoint tests
# ---------------------------------------------------------------------------


class SystemEventViewSetTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username="testuser", password="pass1234")
        self.token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")
        self.site = Site.objects.create(name="Site 1", customer=self.user)
        self.device = Device.objects.create(
            serial_number="SN-001",
            model="Edge v1",
            api_key="key-001",
            site=self.site,
        )
        self.event = SystemEvent.objects.create(
            device=self.device,
            event_type="vibration_high",
            severity="high",
            description="Vibration exceeded threshold",
        )

    def test_list_events(self):
        response = self.client.get("/api/events/events/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)

    def _create_events(self, count):
        SystemEvent.objects.bulk_create(
            SystemEvent(
                device=self.device,
                event_type="vibration_high",
                severity="low",
                description=f"Event {index}",
            )
            for index in range(count)
        )

    def test_list_events_honours_page_size(self):
        """The portal asks for its "recent events" with page_size."""
        self._create_events(11)  # 12 with the one from setUp

        response = self.client.get("/api/events/events/", {"page_size": 8})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 12)
        self.assertEqual(len(response.data["results"]), 8)
        self.assertIn("page=2", response.data["next"])
        self.assertIn("page_size=8", response.data["next"])

        response = self.client.get("/api/events/events/", {"page_size": 8, "page": 2})

        self.assertEqual(len(response.data["results"]), 4)
        self.assertIsNone(response.data["next"])

    def test_list_events_default_and_maximum_page_size(self):
        self._create_events(510)  # 511 with the one from setUp

        response = self.client.get("/api/events/events/")
        self.assertEqual(len(response.data["results"]), 100)

        response = self.client.get("/api/events/events/", {"page_size": 100000})
        self.assertEqual(len(response.data["results"]), 500)

        # Zero and non-numeric values fall back to the default page size
        response = self.client.get("/api/events/events/", {"page_size": 0})
        self.assertEqual(len(response.data["results"]), 100)
        response = self.client.get("/api/events/events/", {"page_size": "all"})
        self.assertEqual(len(response.data["results"]), 100)

    def test_list_events_filters_by_user_sites(self):
        other_user = User.objects.create_user(username="other", password="pass1234")
        other_site = Site.objects.create(name="Other Site", customer=other_user)
        other_device = Device.objects.create(
            serial_number="SN-002",
            model="Edge v1",
            api_key="key-002",
            site=other_site,
        )
        SystemEvent.objects.create(
            device=other_device,
            event_type="test",
            description="Other event",
        )
        response = self.client.get("/api/events/events/")
        self.assertEqual(len(response.data["results"]), 1)

    def test_create_rejects_another_users_device(self):
        other = User.objects.create_user(username="other", password="pass1234")
        other_site = Site.objects.create(name="Other Site", customer=other)
        other_device = Device.objects.create(
            serial_number="SN-009",
            model="Edge v1",
            api_key="key-009",
            site=other_site,
        )
        before = SystemEvent.objects.count()
        response = self.client.post(
            "/api/events/events/",
            {
                "device": str(other_device.id),
                "event_type": "vibration_high",
                "description": "nope",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(SystemEvent.objects.count(), before)

    def test_created_event_starts_active_with_medium_severity(self):
        response = self.client.post(
            "/api/events/events/",
            {
                "device": str(self.device.id),
                "event_type": "vibration_high",
                "description": "Vibration exceeded threshold",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["status"], "active")
        self.assertEqual(response.data["severity"], "medium")

    def test_another_users_event_cannot_be_acknowledged_or_resolved(self):
        other = User.objects.create_user(username="other", password="pass1234")
        self.site.customer = other
        self.site.save()
        for action in ("acknowledge", "resolve"):
            response = self.client.post(f"/api/events/events/{self.event.id}/{action}/")
            self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.event.refresh_from_db()
        self.assertEqual(self.event.status, "active")
        self.assertIsNone(self.event.resolved_by)

    def test_acknowledge_action(self):
        response = self.client.post(f"/api/events/events/{self.event.id}/acknowledge/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.event.refresh_from_db()
        self.assertEqual(self.event.status, "acknowledged")

    def test_resolve_action(self):
        response = self.client.post(f"/api/events/events/{self.event.id}/resolve/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.event.refresh_from_db()
        self.assertEqual(self.event.status, "resolved")
        self.assertEqual(self.event.resolved_by, self.user)


class AlertRuleViewSetTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username="testuser", password="pass1234")
        self.token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")
        self.site = Site.objects.create(name="Site 1", customer=self.user)
        self.device = Device.objects.create(
            serial_number="SN-001",
            model="Edge v1",
            api_key="key-001",
            site=self.site,
        )

    def test_create_alert_rule(self):
        response = self.client.post(
            "/api/events/rules/",
            {
                "name": "Temp Alert",
                "device": str(self.device.id),
                "event_type": "temperature_high",
                "conditions": {"threshold": 80},
                "severity": "high",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(AlertRule.objects.count(), 1)

    def test_create_rejects_another_users_device(self):
        other = User.objects.create_user(username="other", password="pass1234")
        other_site = Site.objects.create(name="Other Site", customer=other)
        other_device = Device.objects.create(
            serial_number="SN-009",
            model="Edge v1",
            api_key="key-009",
            site=other_site,
        )
        response = self.client.post(
            "/api/events/rules/",
            {
                "name": "Temp Alert",
                "device": str(other_device.id),
                "event_type": "temperature_high",
                "conditions": {"threshold": 80},
                "severity": "high",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(AlertRule.objects.count(), 0)

    def test_list_alert_rules(self):
        AlertRule.objects.create(
            name="Rule 1",
            device=self.device,
            event_type="test",
            conditions={"threshold": 1},
        )
        response = self.client.get("/api/events/rules/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)

    def _shared_rule(self):
        return AlertRule.objects.create(
            name="Shared rule", event_type="test", conditions={"threshold": 1}
        )

    def _make_staff(self):
        self.user.is_staff = True
        self.user.save()

    def test_shared_rule_is_read_only_for_ordinary_users(self):
        rule = self._shared_rule()
        url = f"/api/events/rules/{rule.pk}/"
        self.assertEqual(self.client.get(url).status_code, status.HTTP_200_OK)
        for response in (
            self.client.patch(url, {"is_active": False}, format="json"),
            self.client.patch(url, {"device": str(self.device.id)}, format="json"),
            self.client.put(
                url,
                {"name": "X", "event_type": "test", "conditions": {"threshold": 2}},
                format="json",
            ),
            self.client.delete(url),
        ):
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        rule.refresh_from_db()
        self.assertTrue(rule.is_active)
        self.assertIsNone(rule.device)
        self.assertEqual(rule.name, "Shared rule")

    def test_ordinary_user_cannot_create_a_shared_rule(self):
        response = self.client.post(
            "/api/events/rules/",
            {"name": "Shared", "event_type": "test", "conditions": {"threshold": 1}},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(AlertRule.objects.count(), 0)

    def test_ordinary_user_changes_own_rule_but_cannot_share_it(self):
        rule = AlertRule.objects.create(
            name="Own rule",
            device=self.device,
            event_type="test",
            conditions={"threshold": 1},
        )
        url = f"/api/events/rules/{rule.pk}/"
        response = self.client.patch(url, {"is_active": False}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        response = self.client.patch(url, {"device": None}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        rule.refresh_from_db()
        self.assertEqual(rule.device, self.device)
        self.assertEqual(
            self.client.delete(url).status_code, status.HTTP_204_NO_CONTENT
        )

    def test_staff_manages_shared_rules(self):
        self._make_staff()
        response = self.client.post(
            "/api/events/rules/",
            {"name": "Shared", "event_type": "test", "conditions": {"threshold": 1}},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        url = f"/api/events/rules/{response.data['id']}/"
        response = self.client.patch(url, {"is_active": False}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            self.client.delete(url).status_code, status.HTTP_204_NO_CONTENT
        )

    def _asset(self, asset_id, site):
        return Asset.objects.create(
            asset_id=asset_id, site=site, asset_type="pump", make="Make", model="Model"
        )

    def test_list_holds_own_device_asset_and_shared_rules_only(self):
        other = User.objects.create_user(username="other", password="pass1234")
        other_site = Site.objects.create(name="Other Site", customer=other)
        targets = {
            "Own device": {"device": self.device},
            "Own asset": {"asset": self._asset("PUMP-001", self.site)},
            "Shared": {},
            "Other asset": {"asset": self._asset("PUMP-002", other_site)},
        }
        for name, target in targets.items():
            AlertRule.objects.create(
                name=name, event_type="test", conditions={"threshold": 1}, **target
            )
        response = self.client.get("/api/events/rules/")
        self.assertCountEqual(
            [row["name"] for row in response.data["results"]],
            ["Own device", "Own asset", "Shared"],
        )

    def test_create_rejects_another_users_asset(self):
        other = User.objects.create_user(username="other", password="pass1234")
        other_site = Site.objects.create(name="Other Site", customer=other)
        response = self.client.post(
            "/api/events/rules/",
            {
                "name": "Temp Alert",
                "asset": str(self._asset("PUMP-009", other_site).id),
                "event_type": "temperature_high",
                "conditions": {"threshold": 80},
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("asset", response.data)
        self.assertEqual(AlertRule.objects.count(), 0)

    def test_label_names_the_device_the_asset_or_global(self):
        """The admin lists rules by this label; a rule may have no target."""
        asset = self._asset("PUMP-001", self.site)
        for target, label in (
            ({"device": self.device}, "Rule - SN-001"),
            ({"asset": asset}, "Rule - PUMP-001"),
            ({}, "Rule - Global"),
        ):
            self.assertEqual(str(AlertRule(name="Rule", **target)), label)


class NotificationQueueViewSetTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username="testuser", password="pass1234")
        self.token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")
        self.site = Site.objects.create(name="Site 1", customer=self.user)
        self.device = Device.objects.create(
            serial_number="SN-001",
            model="Edge v1",
            api_key="key-001",
            site=self.site,
        )

    def test_read_only(self):
        """NotificationQueue should be read-only"""
        response = self.client.post(
            "/api/events/notifications/",
            {"channel": "email"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def _notify(self, device, name):
        rule = AlertRule.objects.create(
            name=name, device=device, event_type="test", conditions={"threshold": 1}
        )
        event = SystemEvent.objects.create(
            device=device, event_type="test", description=f"{name} event"
        )
        return NotificationQueue.objects.create(
            alert_rule=rule, event=event, recipients=[], channel="email"
        )

    def test_list_holds_only_notifications_of_the_users_rules(self):
        other = User.objects.create_user(username="other", password="pass1234")
        other_device = Device.objects.create(
            serial_number="SN-002",
            model="Edge v1",
            api_key="key-002",
            site=Site.objects.create(name="Other Site", customer=other),
        )
        self._notify(self.device, "Own")
        hidden = self._notify(other_device, "Other")

        response = self.client.get("/api/events/notifications/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [
                (row["alert_rule_name"], row["event_description"])
                for row in response.data["results"]
            ],
            [("Own", "Own event")],
        )
        response = self.client.get(f"/api/events/notifications/{hidden.pk}/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
