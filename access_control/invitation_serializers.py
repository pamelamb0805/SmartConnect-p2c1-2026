
from rest_framework import serializers

from infrastructure.models import AccessPoint, Terrain
from .models import Invitation, InvitationSettings


class InvitationCreateSerializer(serializers.Serializer):
    guest_name = serializers.CharField(
        max_length=120,
        min_length=3,
        trim_whitespace=True,
    )

    access_point_id = serializers.IntegerField(min_value=1)

    def validate_access_point_id(self, value):
        try:
            access_point = AccessPoint.objects.select_related(
                "terrain"
            ).get(pk=value)
        except AccessPoint.DoesNotExist:
            raise serializers.ValidationError(
                "El punto de acceso no existe."
            )

        self.context["access_point"] = access_point
        return value


class InvitationDurationSerializer(serializers.Serializer):
    duration_minutes = serializers.IntegerField(
        min_value=1,
        max_value=1440,
    )


class DefaultInvitationDurationSerializer(serializers.Serializer):
    terrain_id = serializers.IntegerField(min_value=1)

    duration_minutes = serializers.IntegerField(
        min_value=1,
        max_value=1440,
    )

    def validate_terrain_id(self, value):
        if not Terrain.objects.filter(pk=value).exists():
            raise serializers.ValidationError(
                "El terreno no existe."
            )
        return value


class InvitationSerializer(serializers.ModelSerializer):
    access_point_name = serializers.CharField(
        source="access_point.name",
        read_only=True,
    )

    terrain_name = serializers.CharField(
        source="access_point.terrain.name",
        read_only=True,
    )

    requested_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Invitation
        fields = [
            "id_invitation",
            "guest_name",
            "code",
            "requested_by",
            "requested_by_name",
            "access_point",
            "access_point_name",
            "terrain_name",
            "duration_minutes",
            "issued_at",
            "expires_at",
            "status",
            "used_at",
            "revoked_at",
        ]
        read_only_fields = fields

    def get_requested_by_name(self, obj):
        return str(obj.requested_by)
