from rest_framework import viewsets
from rest_framework.permissions import SAFE_METHODS, IsAuthenticatedOrReadOnly

from .models import Dashboard, UserDeviceRole, UserProfile
from .serializers import (
    DashboardSerializer,
    UserDeviceRoleSerializer,
    UserProfileSerializer,
)


class UserProfileViewSet(viewsets.ModelViewSet):
    queryset = UserProfile.objects.all()
    serializer_class = UserProfileSerializer

    def get_queryset(self):
        # Users can only see their own profile
        if self.request.user.is_authenticated:
            return UserProfile.objects.filter(user=self.request.user)
        return UserProfile.objects.none()

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class RoleIsManagedBySiteOwner(IsAuthenticatedOrReadOnly):
    """
    Only the owner of a role's site and device, or staff, may change the role.

    Its holder can read it, but must not be able to raise it.
    """

    def has_object_permission(self, request, view, role):
        if request.method in SAFE_METHODS or request.user.is_staff:
            return True
        site_ids = {role.site_id, role.device.site_id if role.device else None}
        site_ids.discard(None)
        owned = request.user.sites.filter(pk__in=site_ids).count()
        return bool(site_ids) and owned == len(site_ids)


class UserDeviceRoleViewSet(viewsets.ModelViewSet):
    queryset = UserDeviceRole.objects.all()
    serializer_class = UserDeviceRoleSerializer
    permission_classes = [RoleIsManagedBySiteOwner]

    def get_queryset(self):
        queryset = UserDeviceRole.objects.select_related("user", "device", "site")
        if self.request.user.is_authenticated:
            # Users can see roles they granted or roles for themselves
            return queryset.filter(granted_by=self.request.user) | queryset.filter(
                user=self.request.user
            )
        return queryset.none()

    def perform_create(self, serializer):
        serializer.save(granted_by=self.request.user)


class DashboardViewSet(viewsets.ModelViewSet):
    queryset = Dashboard.objects.all()
    serializer_class = DashboardSerializer

    def get_queryset(self):
        # Users can only see their own dashboards
        if self.request.user.is_authenticated:
            return Dashboard.objects.filter(user=self.request.user)
        return Dashboard.objects.none()

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
