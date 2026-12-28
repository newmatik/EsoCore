from rest_framework.permissions import SAFE_METHODS, IsAdminUser


class IsStaffOrReadOnly(IsAdminUser):
    """Anyone may read; only staff users may create, change or delete."""

    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or super().has_permission(request, view)
