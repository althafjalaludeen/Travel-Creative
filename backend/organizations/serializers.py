from rest_framework import serializers
from .models import Organization


class OrganizationSerializer(serializers.ModelSerializer):
    owner_id = serializers.IntegerField(source='owner.id', read_only=True)
    owner_email = serializers.EmailField(source='owner.email', read_only=True)

    class Meta:
        model = Organization
        fields = (
            'id',
            'name',
            'email',
            'phone_number',
            'address',
            'city',
            'state',
            'country',
            'logo',
            'owner_id',
            'owner_email',
            'created_at',
            'updated_at',
        )
        read_only_fields = ('id', 'owner_id', 'owner_email', 'created_at', 'updated_at')
