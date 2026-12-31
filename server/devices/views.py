from django.db.models import Count
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import Device, FirmwareBundle, Site
from .permissions import IsStaffOrReadOnly
from .serializers import (
    DeviceConfigurationSerializer,
    DeviceSerializer,
    FirmwareBundleSerializer,
    SiteSerializer,
)
from .versions import version_key


class SiteViewSet(viewsets.ModelViewSet):
    queryset = Site.objects.all()
    serializer_class = SiteSerializer

    def get_queryset(self):
        queryset = Site.objects.annotate(device_count=Count("devices"))
        if self.request.user.is_authenticated:
            # Filter sites by user's access
            return queryset.filter(customer=self.request.user)
        return queryset.none()


class DeviceViewSet(viewsets.ModelViewSet):
    queryset = Device.objects.all()
    serializer_class = DeviceSerializer

    def get_queryset(self):
        queryset = Device.objects.select_related("site", "configuration")
        if self.request.user.is_authenticated:
            # Filter devices by user's site access
            user_sites = self.request.user.sites.all()
            return queryset.filter(site__in=user_sites)
        return queryset.none()

    @action(detail=True, methods=["get"])
    def configuration(self, request, pk=None):
        """Get device configuration"""
        device = self.get_object()
        if hasattr(device, "configuration"):
            serializer = DeviceConfigurationSerializer(device.configuration)
            return Response(serializer.data)
        return Response(
            {"error": "Configuration not found"},
            status=status.HTTP_404_NOT_FOUND,
        )

    @action(detail=True, methods=["post"])
    def update_status(self, request, pk=None):
        """Update device status"""
        device = self.get_object()
        new_status = request.data.get("status")
        if new_status in dict(Device.STATUS_CHOICES):
            device.status = new_status
            device.save()
            serializer = self.get_serializer(device)
            return Response(serializer.data)
        return Response(
            {"error": "Invalid status"},
            status=status.HTTP_400_BAD_REQUEST,
        )


class FirmwareBundleViewSet(viewsets.ModelViewSet):
    queryset = FirmwareBundle.objects.all()
    serializer_class = FirmwareBundleSerializer
    # Devices install what is listed here, so writing it is not a customer action.
    permission_classes = [IsStaffOrReadOnly]

    @action(detail=True, methods=["get"])
    def devices(self, request, pk=None):
        """List compatible devices on sites the caller can access."""
        firmware = self.get_object()
        devices = []
        if request.user.is_authenticated:
            candidates = Device.objects.select_related("site", "configuration").filter(
                model__in=firmware.supported_models,
                site__in=request.user.sites.all(),
            )
            # Compared here: the database would sort 1.10.0 before 1.9.0.
            newest = version_key(firmware.version)
            devices = [
                device
                for device in candidates
                if version_key(device.firmware_version) < newest
            ]
        serializer = DeviceSerializer(devices, many=True)
        return Response(serializer.data)
