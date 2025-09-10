# payments/views.py
import json
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from .serializers import TransactionSerializer, MerchantConfigSerializer
from .models import Transaction, MerchantConfig
from .phonepe_client import PhonePeClient
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from django.conf import settings
from django.db import IntegrityError

client = PhonePeClient()

@method_decorator(csrf_exempt, name="dispatch")
class MerchantListCreateAPIView(APIView):
    def get(self, request):
        qs = MerchantConfig.objects.all()
        serializer = MerchantConfigSerializer(qs, many=True)
        return Response(serializer.data)

    def post(self, request):
        serializer = MerchantConfigSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)

@method_decorator(csrf_exempt, name="dispatch")
class InitiatePaymentAPIView(APIView):
    """
    Initiate payment:
    Expects JSON:
    {
      "merchant_id": <DB pk of merchant> OR omit to use settings.PHONEPE merchant,
      "amount": 100.00,   # rupees (float) or paise (int). code will try to detect.
      "payment_method": "upipay" | "cardpay" | "scanpay" | "paypage",
      "payment_instrument": {...}  # optional phonepe instrument override
      "customer_phone": "9999999999"
    }
    """
    def post(self, request):
        data = request.data.copy()
        # resolve merchant config
        merchant_obj = None
        if data.get("merchant_id"):
            merchant_obj = get_object_or_404(MerchantConfig, pk=data.get("merchant_id"))
        else:
            # build from settings (single merchant mode)
            merchant_obj, _ = MerchantConfig.objects.get_or_create(
                merchant_id=settings.PHONEPE["MERCHANT_ID"],
                defaults={"name": "Default (from settings)", "salt": settings.PHONEPE["SALT_KEY"], "active": True},
            )

        # parse amount: accept rupees (float) or paise (int)
        amount_input = data.get("amount")
        if amount_input is None:
            return Response({"error": "amount required"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            # treat as float if contains dot or small number -> rupees
            if isinstance(amount_input, str) and "." in amount_input:
                rupees = float(amount_input)
                amount_paise = int(round(rupees * 100))
            else:
                amt = float(amount_input)
                if amt < 100000:  # heuristic: <100000 treat as rupees
                    amount_paise = int(round(amt * 100))
                else:
                    amount_paise = int(amt)
        except Exception:
            return Response({"error": "invalid amount"}, status=status.HTTP_400_BAD_REQUEST)

        payment_method = data.get("payment_method", "paypage")
        customer_phone = data.get("customer_phone")

        # create local transaction record (idempotent by merchant_txn_id if provided)
        merchant_txn_id = data.get("merchant_txn_id")
        if not merchant_txn_id:
            # unique id: prefix + DB id later; use random fallback
            from django.utils.crypto import get_random_string
            merchant_txn_id = get_random_string(20)

        try:
            txn = Transaction.objects.create(
                merchant=merchant_obj,
                merchant_txn_id=merchant_txn_id,
                amount=amount_paise,
                customer_phone=customer_phone,
                payment_method=payment_method,
                status="initiated",
            )
        except IntegrityError:
            # if merchant_txn_id already exists: return existing
            txn = Transaction.objects.get(merchant_txn_id=merchant_txn_id)

        # prepare instrument
        payment_instrument = data.get("payment_instrument")
        if not payment_instrument:
            # choose instrument defaults by method
            if payment_method == "upipay":
                payment_instrument = {"type": "UPI_INTENT", "targetApp": "com.phonepe.app"}
            elif payment_method == "cardpay":
                payment_instrument = {"type": "CARD"}
            elif payment_method == "scanpay":
                payment_instrument = {"type": "QR"}
            else:
                payment_instrument = {"type": "PAY_PAGE"}

        # call PhonePe
        phonepe_resp = client.initiate_payment(
            merchant_transaction_id=txn.merchant_txn_id,
            amount_paise=txn.amount,
            merchant_user_id=str(txn.id),
            payment_instrument=payment_instrument,
            redirect_url=data.get("redirect_url") or settings.PHONEPE.get("CALLBACK_URL"),
        )

        txn.phonepe_response = phonepe_resp
        txn.status = "pending"
        txn.save()

        return Response({"initiated": True, "transaction": TransactionSerializer(txn).data, "phonepe": phonepe_resp},
                        status=status.HTTP_201_CREATED)

class PaymentStatusAPIView(APIView):
    def get(self, request, merchant_txn_id):
        txn = get_object_or_404(Transaction, merchant_txn_id=merchant_txn_id)
        resp = client.get_payment_status(merchant_txn_id)
        # Best-effort update depending on PhonePe structure
        status_from_phonepe = None
        if isinstance(resp, dict):
            # Many PhonePe responses wrap data in 'data' key
            status_from_phonepe = resp.get("status") or (resp.get("data") or {}).get("status")
        if status_from_phonepe:
            if status_from_phonepe.upper() == "SUCCESS":
                txn.status = "success"
            elif status_from_phonepe.upper() == "FAILURE":
                txn.status = "failed"
            else:
                txn.status = "pending"
            txn.phonepe_response = resp
            txn.save()
        return Response({"transaction_id": merchant_txn_id, "status": txn.status, "phonepe": resp})

@method_decorator(csrf_exempt, name="dispatch")
class PhonePeWebhookAPIView(APIView):
    """
    PhonePe will call this webhook on payment completion. Validate X-VERIFY header.
    You must confirm the endpoint_path with PhonePe docs / your console expectation.
    """
    def post(self, request):
        x_verify = request.headers.get("X-VERIFY") or request.META.get("HTTP_X_VERIFY")
        # set the webhook endpoint_path exactly as PhonePe uses in their signing (check docs)
        endpoint_path = "/pg/v1/callback"  # adjust to match PhonePe docs if different
        body_bytes = request.body

        if not client.verify_callback(body_bytes, x_verify, endpoint_path):
            return Response({"error": "invalid signature"}, status=status.HTTP_400_BAD_REQUEST)

        payload = request.data
        merchant_txn_id = payload.get("merchantTransactionId") or (payload.get("transaction") or {}).get("merchantTransactionId")
        status_str = payload.get("status") or (payload.get("transaction") or {}).get("status")

        if not merchant_txn_id:
            return Response({"error": "merchantTransactionId missing"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            txn = Transaction.objects.get(merchant_txn_id=merchant_txn_id)
        except Transaction.DoesNotExist:
            return Response({"error": "txn not found"}, status=status.HTTP_404_NOT_FOUND)

        if status_str and status_str.upper() == "SUCCESS":
            txn.status = "success"
        elif status_str and status_str.upper() == "FAILURE":
            txn.status = "failed"
        else:
            txn.status = "pending"

        txn.phonepe_response = payload
        txn.save()
        return Response({"ok": True, "merchant_txn_id": merchant_txn_id})


import json
import base64
import hashlib
import requests
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

# Dummy test credentials (replace with your test keys from PhonePe dashboard)
MERCHANT_ID = "PGTESTPAYUAT"
SALT_KEY = "099eb0cd-02cf-4e2a-8aca-3e6c6aff0399"
SALT_INDEX = 1
BASE_URL = "https://api-preprod.phonepe.com/apis/pg-sandbox"

@csrf_exempt
def initiate_payment(request):
    if request.method == "POST":
        body = {
            "merchantId": MERCHANT_ID,
            "merchantTransactionId": "txn12345",
            "merchantUserId": "user123",
            "amount": 10000,  # amount in paise (10000 = 100 INR)
            "redirectUrl": "http://192.168.0.109:3000/registerdata",
            "redirectMode": "POST",
            "callbackUrl": "http://192.168.0.109:3000/registerdata",
            "mobileNumber": "9999999999",
            "paymentInstrument": {
                "type": "PAY_PAGE"
            }
        }

        # Step 1: Encode payload
        payload = base64.b64encode(json.dumps(body).encode()).decode()

        # Step 2: Compute checksum
        raw = payload + "/pg/v1/pay" + SALT_KEY
        checksum = hashlib.sha256(raw.encode()).hexdigest() + "###" + str(SALT_INDEX)

        headers = {
            "Content-Type": "application/json",
            "X-VERIFY": checksum,
            "X-MERCHANT-ID": MERCHANT_ID
        }

        url = f"{BASE_URL}/pg/v1/pay"
        data = {"request": payload}

        # Step 3: Make API call
        resp = requests.post(url, json=data, headers=headers)
        try:
            resp.raise_for_status()
        except requests.HTTPError as e:
            return JsonResponse({"error": str(e), "response": resp.text}, status=400)

        return JsonResponse(resp.json(), safe=False)

    return JsonResponse({"error": "Only POST allowed"}, status=405)

