# payments/models.py
from django.db import models
from django.utils import timezone

class MerchantConfig(models.Model):
    name = models.CharField(max_length=150)
    merchant_id = models.CharField(max_length=64)
    salt = models.CharField(max_length=256)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f"{self.name} ({self.merchant_id})"

class Transaction(models.Model):
    PAYMENT_METHODS = [
        ("cardpay", "Card Payment"),
        ("numberpay", "Number Pay"),
        ("upipay", "UPI Intent"),
        ("scanpay", "Scan/QR"),
        ("paypage", "Pay Page"),
    ]

    STATUS_CHOICES = [
        ("initiated", "Initiated"),
        ("pending", "Pending"),
        ("success", "Success"),
        ("failed", "Failed"),
    ]

    merchant = models.ForeignKey(MerchantConfig, on_delete=models.CASCADE, related_name="transactions")
    merchant_txn_id = models.CharField(max_length=128, unique=True)
    amount = models.IntegerField(help_text="Amount in paise")
    currency = models.CharField(max_length=8, default="INR")
    customer_phone = models.CharField(max_length=20, blank=True, null=True)
    payment_method = models.CharField(max_length=32, choices=PAYMENT_METHODS)
    status = models.CharField(max_length=32, choices=STATUS_CHOICES, default="initiated")
    phonepe_response = models.JSONField(blank=True, null=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Txn {self.merchant_txn_id} - {self.amount} - {self.status}"
