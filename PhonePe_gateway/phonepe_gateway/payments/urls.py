# payments/urls.py
from django.urls import path
 # import your test view

from .views import InitiatePaymentAPIView, PaymentStatusAPIView, PhonePeWebhookAPIView, MerchantListCreateAPIView

urlpatterns = [
    path("merchants/", MerchantListCreateAPIView.as_view(), name="merchant-list-create"),
    path("initiate/", InitiatePaymentAPIView.as_view(), name="initiate-payment"),
    path("status/<str:merchant_txn_id>/", PaymentStatusAPIView.as_view(), name="payment-status"),
    path("webhook/", PhonePeWebhookAPIView.as_view(), name="phonepe-webhook"),
    # path("phonepe/test/initiate/", payment.initiate_payment_test, name="phonepe-test-initiate"),

]
