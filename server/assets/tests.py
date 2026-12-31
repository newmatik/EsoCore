from django.contrib.auth.models import User
from django.db import IntegrityError
from django.test import TestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from devices.models import Site

from .models import Asset, AssetCycle

# ---------------------------------------------------------------------------
# Model tests
# ---------------------------------------------------------------------------


class AssetModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="testuser", password="pass1234")
        self.site = Site.objects.create(name="Site 1", customer=self.user)

    def test_unique_together(self):
        Asset.objects.create(
            asset_id="DOOR-001",
            site=self.site,
            asset_type="door",
            make="Kuka",
            model="KR 10",
        )
        with self.assertRaises(IntegrityError):
            Asset.objects.create(
                asset_id="DOOR-001",
                site=self.site,
                asset_type="motor",
                make="Siemens",
                model="1LE1",
            )


# ---------------------------------------------------------------------------
# API endpoint tests
# ---------------------------------------------------------------------------


class AssetViewSetTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username="testuser", password="pass1234")
        self.token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")
        self.site = Site.objects.create(name="Site 1", customer=self.user)
        self.asset = Asset.objects.create(
            asset_id="PUMP-001",
            site=self.site,
            asset_type="pump",
            make="Grundfos",
            model="CR 32",
        )

    def test_list_assets(self):
        response = self.client.get("/api/assets/assets/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data["results"]
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["asset_id"], "PUMP-001")
        self.assertEqual(results[0]["site_name"], "Site 1")

    def test_list_counts_the_cycles_of_each_asset(self):
        busy = Asset.objects.create(
            asset_id="PUMP-002",
            site=self.site,
            asset_type="pump",
            make="Grundfos",
            model="CR 16",
        )
        for _ in range(3):
            AssetCycle.objects.create(
                asset=busy, cycle_type="start/stop", start_time=timezone.now()
            )
        response = self.client.get("/api/assets/assets/")
        counts = {
            row["asset_id"]: row["cycle_count"] for row in response.data["results"]
        }
        self.assertEqual(counts, {"PUMP-001": 0, "PUMP-002": 3})

    def test_list_filters_by_user_sites(self):
        other_user = User.objects.create_user(username="other", password="pass1234")
        other_site = Site.objects.create(name="Other Site", customer=other_user)
        Asset.objects.create(
            asset_id="PUMP-002",
            site=other_site,
            asset_type="pump",
            make="Grundfos",
            model="CR 16",
        )
        response = self.client.get("/api/assets/assets/")
        self.assertEqual(len(response.data["results"]), 1)

    def test_create_asset(self):
        response = self.client.post(
            "/api/assets/assets/",
            {
                "asset_id": "MOTOR-001",
                "site": self.site.pk,
                "asset_type": "motor",
                "make": "Siemens",
                "model": "1LE1",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Asset.objects.count(), 2)

    def test_create_rejects_another_users_site(self):
        other = User.objects.create_user(username="other", password="pass1234")
        other_site = Site.objects.create(name="Other Site", customer=other)
        response = self.client.post(
            "/api/assets/assets/",
            {
                "asset_id": "MOTOR-009",
                "site": other_site.pk,
                "asset_type": "motor",
                "make": "Siemens",
                "model": "1LE1",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Asset.objects.filter(asset_id="MOTOR-009").exists())

    def test_retrieve_asset(self):
        response = self.client.get(f"/api/assets/assets/{self.asset.id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["asset_id"], "PUMP-001")


class AssetCycleViewSetTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username="testuser", password="pass1234")
        self.token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")
        self.site = Site.objects.create(name="Site 1", customer=self.user)
        self.asset = Asset.objects.create(
            asset_id="DOOR-001",
            site=self.site,
            asset_type="door",
            make="Kuka",
            model="KR 10",
        )

    def test_list_cycles(self):
        now = timezone.now()
        AssetCycle.objects.create(
            asset=self.asset, cycle_type="open/close", start_time=now
        )
        response = self.client.get("/api/assets/cycles/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)

    def test_cycles_of_another_users_asset_are_hidden(self):
        other = User.objects.create_user(username="other", password="pass1234")
        other_site = Site.objects.create(name="Other Site", customer=other)
        other_asset = Asset.objects.create(
            asset_id="DOOR-002",
            site=other_site,
            asset_type="door",
            make="Kuka",
            model="KR 10",
        )
        cycle = AssetCycle.objects.create(
            asset=other_asset, cycle_type="open/close", start_time=timezone.now()
        )
        response = self.client.get("/api/assets/cycles/")
        self.assertEqual(response.data["results"], [])
        response = self.client.delete(f"/api/assets/cycles/{cycle.pk}/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(AssetCycle.objects.filter(pk=cycle.pk).exists())

    def test_create_cycle(self):
        response = self.client.post(
            "/api/assets/cycles/",
            {
                "asset": str(self.asset.id),
                "cycle_type": "open/close",
                "start_time": "2026-02-12T10:00:00Z",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_create_rejects_another_users_asset(self):
        other = User.objects.create_user(username="other", password="pass1234")
        other_site = Site.objects.create(name="Other Site", customer=other)
        other_asset = Asset.objects.create(
            asset_id="DOOR-009",
            site=other_site,
            asset_type="door",
            make="Kuka",
            model="KR 10",
        )
        response = self.client.post(
            "/api/assets/cycles/",
            {
                "asset": str(other_asset.id),
                "cycle_type": "open/close",
                "start_time": "2026-02-12T10:00:00Z",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(AssetCycle.objects.count(), 0)
