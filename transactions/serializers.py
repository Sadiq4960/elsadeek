from rest_framework import serializers
from django.contrib.auth.models import User
from .models import Transaction, Refund


class UserBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name']


class RefundSerializer(serializers.ModelSerializer):
    processed_by = UserBriefSerializer(read_only=True)

    class Meta:
        model = Refund
        fields = ['processed_by', 'reason', 'refunded_at']


class TransactionSerializer(serializers.ModelSerializer):
    user = UserBriefSerializer(read_only=True)
    refund = RefundSerializer(read_only=True)
    service_display = serializers.CharField(source='get_service_display', read_only=True)
    network_display = serializers.CharField(source='get_network_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = Transaction
        fields = [
            'id', 'reference', 'user', 'service', 'service_display',
            'network', 'network_display', 'amount', 'status', 'status_display',
            'description', 'phone_number', 'external_ref',
            'retry_count', 'created_at', 'updated_at', 'refund',
        ]


class TransactionListSerializer(serializers.ModelSerializer):
    """Lighter serializer for list views."""
    user_name = serializers.SerializerMethodField()
    user_email = serializers.SerializerMethodField()
    service_display = serializers.CharField(source='get_service_display', read_only=True)
    network_display = serializers.CharField(source='get_network_display', read_only=True)

    class Meta:
        model = Transaction
        fields = [
            'id', 'reference', 'user_name', 'user_email',
            'service', 'service_display', 'network', 'network_display',
            'amount', 'status', 'description', 'created_at',
        ]

    def get_user_name(self, obj):
        if obj.user:
            name = f"{obj.user.first_name} {obj.user.last_name}".strip()
            return name or obj.user.username
        return 'Deleted User'

    def get_user_email(self, obj):
        return obj.user.email if obj.user else ''
