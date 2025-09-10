# payments/serializers.py
from rest_framework import serializers
from .models import MerchantConfig, Transaction
from django.utils.crypto import get_random_string

class MerchantConfigSerializer(serializers.ModelSerializer):
    class Meta:
        model = MerchantConfig
        fields = ["id", "name", "merchant_id", "salt", "active", "created_at"]
        read_only_fields = ["id", "created_at"],
class TransactionSerializer(serializers.ModelSerializer):
    merchant = MerchantConfigSerializer(read_only=True)
    merchant_id = serializers.PrimaryKeyRelatedField(
        queryset=MerchantConfig.objects.filter(active=True), write_only=True, source="merchant"
    )
    amount_in_rupees = serializers.SerializerMethodField()
    payment_instructions = serializers.SerializerMethodField()

    class Meta:
        model = Transaction
        fields = [
            "id",
            "merchant",
            "merchant_id",
            "merchant_txn_id",
            "amount",
            "amount_in_rupees",
            "currency",
            "customer_phone",
            "payment_method",
            "status",
            "payment_instructions",
            "created_at",
        ]
        read_only_fields = ["id", "merchant", "status", "created_at", "payment_instructions"]

    def get_amount_in_rupees(self, obj):
        return obj.amount / 100.0

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Amount must be positive and in paise")
        return value

    def get_payment_instructions(self, obj):
        mapping = {
            "cardpay": "Collect card details or redirect to card form (PAY_PAGE / CARD instrument)",
            "numberpay": "Number pay flow (simulated)",
            "upipay": "UPI intent / deep link: open UPI app",
            "scanpay": "Show QR code and accept scan",
            "paypage": "Redirect to PhonePe pay page",
        }
        return mapping.get(obj.payment_method, "Unknown method")

    def create(self, validated_data):
        if not validated_data.get("merchant_txn_id"):
            validated_data["merchant_txn_id"] = get_random_string(16)
        return super().create(validated_data)
