
from rest_framework import serializers

from .models import Role, PersonRole, Credential, AccessRecord



class RoleSerializer(serializers.ModelSerializer):
    scope_display = serializers.CharField(
        source="get_scope_display",
        read_only=True,
    )
    status_display = serializers.CharField(
        source="get_status_display",
        read_only=True,
    )

    class Meta:
        model = Role
        fields = [
            "id_role",
            "name",
            "description",
            "scope",
            "scope_display",
            "status",
            "status_display",
            "can_manage_invitations",
            "can_manage_assignments",
        ]



class PersonRoleSerializer(serializers.ModelSerializer):
    person_name = serializers.SerializerMethodField()
    role_name = serializers.CharField(
        source="role.name",
        read_only=True,
    )
    terrain_name = serializers.CharField(
        source="terrain.name",
        read_only=True,
    )
    dwelling_name = serializers.SerializerMethodField()

    class Meta:
        model = PersonRole
        fields = [
            "id_person_role",
            "person",
            "person_name",
            "role",
            "role_name",
            "start_date",
            "end_date",
            "status",
            "terrain",
            "terrain_name",
            "dwelling",
            "dwelling_name",
        ]

    def get_person_name(self, obj):
        return str(obj.person) if obj.person_id else None

    def get_dwelling_name(self, obj):
        return str(obj.dwelling) if obj.dwelling_id else None


    def validate(self, attrs):
        instance = self.instance

        person = attrs.get(
            "person",
            instance.person if instance else None,
        )
        role = attrs.get(
            "role",
            instance.role if instance else None,
        )
        terrain = attrs.get(
            "terrain",
            instance.terrain if instance else None,
        )
        dwelling = attrs.get(
            "dwelling",
            instance.dwelling if instance else None,
        )
        start_date = attrs.get(
            "start_date",
            instance.start_date if instance else None,
        )
        end_date = attrs.get(
            "end_date",
            instance.end_date if instance else None,
        )

        if role:
            if role.scope == Role.Scope.TERRAIN:
                if not terrain or dwelling:
                    raise serializers.ValidationError({
                        "terrain": (
                            "El rol de terreno requiere un terreno "
                            "y no admite una vivienda."
                        )
                    })

            elif role.scope == Role.Scope.DWELLING:
                if not dwelling or terrain:
                    raise serializers.ValidationError({
                        "dwelling": (
                            "El rol de vivienda requiere una vivienda "
                            "y no admite un terreno."
                        )
                    })

        if start_date and end_date and end_date < start_date:
            raise serializers.ValidationError({
                "end_date": (
                    "La fecha de término no puede ser anterior "
                    "a la fecha de inicio."
                )
            })

        # Impedir asignaciones duplicadas.
        if person and role:
            duplicada = PersonRole.objects.filter(
                person=person,
                role=role,
                terrain=terrain,
                dwelling=dwelling,
            )

            if instance:
                duplicada = duplicada.exclude(
                    pk=instance.pk
                )

            if duplicada.exists():
                raise serializers.ValidationError({
                    "person": (
                        "Esta persona ya tiene registrada "
                        "esa asignación."
                    )
                })

        return attrs


    def create(self, validated_data):
        instance = PersonRole(**validated_data)
        instance.full_clean()
        instance.save()
        return instance

    def update(self, instance, validated_data):
        for field, value in validated_data.items():
            setattr(instance, field, value)

        instance.full_clean()
        instance.save()
        return instance

class CredentialSerializer(serializers.ModelSerializer):
    person_name = serializers.SerializerMethodField()
    status_display = serializers.CharField(
        source="get_status_display",
        read_only=True,
    )

    class Meta:
        model = Credential
        fields = [
            "id_credential",
            "uid_rfid",
            "status",
            "status_display",
            "person",
            "person_name",
        ]

    def get_person_name(self, obj):
        return str(obj.person) if obj.person_id else None



class AccessRecordSerializer(serializers.ModelSerializer):
    access_point_name = serializers.CharField(
        source="access_point.name",
        read_only=True,
    )
    credential_uid = serializers.CharField(
        source="credential.uid_rfid",
        read_only=True,
    )
    person = serializers.PrimaryKeyRelatedField(read_only=True)
    person_name = serializers.SerializerMethodField()
    medium_display = serializers.CharField(
        source="get_medium_display",
        read_only=True,
    )
    result_display = serializers.CharField(
        source="get_result_display",
        read_only=True,
    )

    class Meta:
        model = AccessRecord
        fields = [
            "id_access_record",
            "date_time",
            "medium",
            "medium_display",
            "result",
            "result_display",
            "description",
            "uid_received",
            "access_point",
            "access_point_name",
            "credential",
            "credential_uid",
            "person",
            "person_name",
        ]
        read_only_fields = ["date_time", "person"]

    def get_person_name(self, obj):
        if obj.person_id:
            return str(obj.person)

        if obj.credential_id:
            return str(obj.credential.person)

        return None

    def validate(self, attrs):
        credential = attrs.get(
            "credential",
            self.instance.credential if self.instance else None,
        )
        uid_received = attrs.get(
            "uid_received",
            self.instance.uid_received if self.instance else "",
        )

        if credential and uid_received:
            if credential.uid_rfid != uid_received:
                raise serializers.ValidationError({
                    "uid_received": (
                        "El UID recibido no coincide con "
                        "la credencial seleccionada."
                    )
                })

        return attrs



class AccessRequestSerializer(serializers.Serializer):
    uid_rfid = serializers.CharField(
        max_length=100,
        allow_blank=False,
        trim_whitespace=True,
    )

    access_point_id = serializers.IntegerField(
        min_value=1,
    )

    medium = serializers.ChoiceField(
        choices=[
            ("RFID", "RFID"),
            ("APP", "Aplicación"),
            ("OTRO", "Otro"),
        ],
    )

class MobileAccessRequestSerializer(serializers.Serializer):
    acceso = serializers.IntegerField(min_value=1)

class AccessRecordFilterSerializer(serializers.Serializer):
    person = serializers.IntegerField(
        required=False,
        min_value=1,
    )

    terrain = serializers.IntegerField(
        required=False,
        min_value=1,
    )

    access_point = serializers.IntegerField(
        required=False,
        min_value=1,
    )

    result = serializers.ChoiceField(
        required=False,
        choices=AccessRecord.Result.choices,
    )

    medium = serializers.ChoiceField(
        required=False,
        choices=AccessRecord.Medium.choices,
    )

    date_from = serializers.DateField(
        required=False,
        input_formats=["%Y-%m-%d"],
    )

    date_to = serializers.DateField(
        required=False,
        input_formats=["%Y-%m-%d"],
    )

    def validate(self, attrs):
        date_from = attrs.get("date_from")
        date_to = attrs.get("date_to")

        if date_from and date_to and date_from > date_to:
            raise serializers.ValidationError({
                "date_to": (
                    "La fecha final no puede ser anterior "
                    "a la fecha inicial."
                )
            })

        return attrs

#Acceso RFID serializer
class RFIDDeviceAccessRequestSerializer(serializers.Serializer):
    uid_rfid = serializers.CharField(
        max_length=100,
        allow_blank=False,
        trim_whitespace=True,
    )