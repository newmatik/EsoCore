from rest_framework import serializers

from esocore_api.access import require_caller_asset, require_caller_device

from .models import AlertRule, NotificationQueue, SystemEvent


class SystemEventSerializer(serializers.ModelSerializer):
    device_serial = serializers.CharField(source="device.serial_number", read_only=True)
    resolved_by_name = serializers.CharField(
        source="resolved_by.username", read_only=True
    )

    class Meta:
        model = SystemEvent
        fields = [
            "id",
            "device",
            "device_serial",
            "event_type",
            "severity",
            "description",
            "status",
            "duration",
            "resolved_at",
            "resolved_by",
            "resolved_by_name",
            "metadata",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_device(self, device):
        return require_caller_device(self, device)


class AlertRuleSerializer(serializers.ModelSerializer):
    device_serial = serializers.CharField(
        source="device.serial_number", read_only=True, allow_null=True
    )
    asset_name = serializers.CharField(
        source="asset.asset_id", read_only=True, allow_null=True
    )

    class Meta:
        model = AlertRule
        fields = [
            "id",
            "name",
            "description",
            "device",
            "device_serial",
            "asset",
            "asset_name",
            "event_type",
            "conditions",
            "severity",
            "is_active",
            "notification_channels",
            "escalation_rules",
            "cooldown_minutes",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_device(self, device):
        return require_caller_device(self, device)

    def validate_asset(self, asset):
        return require_caller_asset(self, asset)

    def validate(self, attrs):
        """Only staff may create a shared rule or turn a rule into one."""
        device = attrs.get("device", getattr(self.instance, "device", None))
        asset = attrs.get("asset", getattr(self.instance, "asset", None))
        if device is None and asset is None:
            request = self.context.get("request")
            if request is None or not request.user.is_staff:
                raise serializers.ValidationError("Choose a device or an asset.")
        return attrs


class NotificationQueueSerializer(serializers.ModelSerializer):
    alert_rule_name = serializers.CharField(source="alert_rule.name", read_only=True)
    event_description = serializers.CharField(
        source="event.description", read_only=True
    )

    class Meta:
        model = NotificationQueue
        fields = [
            "id",
            "alert_rule",
            "alert_rule_name",
            "event",
            "event_description",
            "recipients",
            "channel",
            "status",
            "retry_count",
            "max_retries",
            "next_retry_at",
            "sent_at",
            "error_message",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]
