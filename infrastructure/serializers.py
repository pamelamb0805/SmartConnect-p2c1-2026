
from rest_framework import serializers

from .models import Terrain, Dwelling, AccessPoint


class TerrainSerializer(serializers.ModelSerializer):
    class Meta:
        model = Terrain
        fields = "__all__"

    def validate_name(self, value):
        value = value.strip()

        if len(value) < 3:
            raise serializers.ValidationError(
                "El nombre del terreno debe tener al menos 3 caracteres."
            )

        return value

    def validate_status(self, value):
        if value not in ("ACTIVO", "INACTIVO"):
            raise serializers.ValidationError(
                "El estado debe ser ACTIVO o INACTIVO."
            )
        return value


class DwellingSerializer(serializers.ModelSerializer):
    class Meta:
        model = Dwelling
        fields = "__all__"

    def validate_identifier_number(self, value):
        value = value.strip()

        if len(value) < 3:
            raise serializers.ValidationError(
                "El identificador debe tener al menos 3 caracteres."
            )

        return value

    def validate_status(self, value):
        if value not in ("ACTIVO", "INACTIVO"):
            raise serializers.ValidationError(
                "El estado debe ser ACTIVO o INACTIVO."
            )
        return value

    def validate_terrain(self, value):
        if not Terrain.objects.filter(pk=value.pk).exists():
            raise serializers.ValidationError(
                "El terreno indicado no existe."
            )
        return value


class AccessPointSerializer(serializers.ModelSerializer):
    class Meta:
        model = AccessPoint
        fields = "__all__"

    def validate_name(self, value):
        value = value.strip()

        if len(value) < 3:
            raise serializers.ValidationError(
                "El nombre del punto de acceso debe tener al menos 3 caracteres."
            )

        return value

    def validate_status(self, value):
        if value not in ("ACTIVO", "INACTIVO"):
            raise serializers.ValidationError(
                "El estado debe ser ACTIVO o INACTIVO."
            )
        return value

    def validate_terrain(self, value):
        if not Terrain.objects.filter(pk=value.pk).exists():
            raise serializers.ValidationError(
                "El terreno indicado no existe."
            )
        return value
