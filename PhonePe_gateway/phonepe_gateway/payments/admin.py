# payments/admin.py
from django.contrib import admin
from .models import MerchantConfig, Transaction

@admin.register(MerchantConfig)
class MerchantConfigAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "merchant_id", "active", "created_at")
    search_fields = ("merchant_id", "name")

@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ("merchant_txn_id", "merchant", "amount", "payment_method", "status", "created_at")
    list_filter = ("status", "payment_method", "created_at")
    search_fields = ("merchant_txn_id", "customer_phone")
    readonly_fields = ("created_at", "updated_at", "phonepe_response")
