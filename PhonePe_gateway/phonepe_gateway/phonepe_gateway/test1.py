# payments/test_views.py
import json, base64, hashlib, requests
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

MERCHANT_ID = "PGTESTPAYUAT"
SALT_KEY = "099eb0cd-02cf-4e2a-8aca-3e6c6aff0399"
SALT_INDEX = 1
BASE_URL = "http://api-preprod.phonepe.com/apis/pg-sandbox"

@csrf_exempt
def initiate_payment_test(request):
    if request.method != "POST":
        return JsonResponse({"error": "Only POST allowed"}, status=405)

    body = {
        "merchantId": MERCHANT_ID,
        "merchantTransactionId": "txn12345",
        "merchantUserId": "user123",
        "amount": 10000,
        "redirectUrl": "http://localhost:3000/registerdata",
        "redirectMode": "POST",
        "callbackUrl": "http://localhost:3000/registerdata",
        "mobileNumber": "9999999999",
        "paymentInstrument": {"type": "PAY_PAGE"},
    }

    payload = base64.b64encode(json.dumps(body).encode()).decode()
    raw = payload + "/pg/v1/pay" + SALT_KEY
    checksum = hashlib.sha256(raw.encode()).hexdigest() + "###" + str(SALT_INDEX)

    headers = {
        "Content-Type": "application/json",
        "X-VERIFY": checksum,
        "X-MERCHANT-ID": MERCHANT_ID,
    }

    resp = requests.post(f"{BASE_URL}/pg/v1/pay", json={"request": payload}, headers=headers)

    try:
        resp.raise_for_status()
    except requests.HTTPError as e:
        return JsonResponse({"error": str(e), "response": resp.text}, status=400)

    return JsonResponse(resp.json(), safe=False)
