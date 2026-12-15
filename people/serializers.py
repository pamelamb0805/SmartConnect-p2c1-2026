from rest_framework import serializers
from .models import Person

class PersonSerializer(serializers.ModelSerializer):
    class Meta:
        model = Person
        fields = "__all__"
        read_only_fields = ("user",)

    def validate_first_name(self, value):
        value = value.strip()

        if len(value) < 3:
            raise serializers.ValidationError(
                "El nombre debe tener al menos 3 caracteres."
            )

        return value

    def validate_last_name(self, value):
        value = value.strip()

        if len(value) < 3:
            raise serializers.ValidationError(
                "El apellido debe tener al menos 3 caracteres."
            )

        return value
