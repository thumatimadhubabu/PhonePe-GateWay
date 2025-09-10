# payments/phonepe_client.py
import json
import base64
import hashlib
import requests
from django.conf import settings
from typing import Tuple

class PhonePeClient:
    def __init__(self):
        cfg = settings.PHONEPE
        self.merchant_id = cfg["MERCHANT_ID"]
        self.salt_key = cfg["SALT_KEY"]
        self.salt_index = str(cfg.get("SALT_INDEX", "1"))
        self.base_url = cfg["BASE_URL"].rstrip("/")
        self.callback_url = cfg.get("CALLBACK_URL")

    def _b64_payload(self, payload: dict) -> str:
        payload_json = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
        return base64.b64encode(payload_json.encode("utf-8")).decode("utf-8")

    def _x_verify(self, payload_b64: str, endpoint_path: str) -> str:
        verify_string = payload_b64 + endpoint_path + self.salt_key
        sha = hashlib.sha256(verify_string.encode("utf-8")).hexdigest()
        return f"{sha}###{self.salt_index}"

    def initiate_payment(self,
                         merchant_transaction_id: str,
                         amount_paise: int,
                         merchant_user_id: str = None,
                         payment_instrument: dict = None,
                         redirect_url: str = None,
                         timeout: int = 15) -> dict:
        endpoint_path = "/pg/v1/pay"
        url = f"{self.base_url}{endpoint_path}"

        payload = {
            "merchantId": self.merchant_id,
            "merchantTransactionId": merchant_transaction_id,
            "amount": str(amount_paise),
            "merchantUserId": merchant_user_id or f"U_{merchant_transaction_id}",
            "redirectUrl": redirect_url or self.callback_url,
            "redirectMode": "POST",
            "paymentInstrument": payment_instrument or {"type": "PAY_PAGE"},
        }

        payload_b64 = self._b64_payload(payload)
        x_verify = self._x_verify(payload_b64, endpoint_path)

        headers = {
            "Content-Type": "application/json",
            "X-VERIFY": x_verify,
            "X-MERCHANT-ID": self.merchant_id,
        }
        body = {"request": payload_b64}

        resp = requests.post(url, json=body, headers=headers, timeout=timeout)
        resp.raise_for_status()
        return resp.json()

    def get_payment_status(self, merchant_transaction_id: str, timeout: int = 15) -> dict:
        endpoint_path = f"/pg/v1/status/{self.merchant_id}/{merchant_transaction_id}"
        url = f"{self.base_url}{endpoint_path}"

        verify_string = endpoint_path + self.salt_key
        sha = hashlib.sha256(verify_string.encode("utf-8")).hexdigest()
        x_verify = f"{sha}###{self.salt_index}"

        headers = {
            "Content-Type": "application/json",
            "X-VERIFY": x_verify,
            "X-MERCHANT-ID": self.merchant_id,
        }

        resp = requests.get(url, headers=headers, timeout=timeout)
        resp.raise_for_status()
        return resp.json()

    def verify_callback(self, request_body_bytes: bytes, x_verify_header: str, endpoint_path: str) -> bool:
        payload_b64 = base64.b64encode(request_body_bytes).decode("utf-8")
        expected = self._x_verify(payload_b64, endpoint_path)
        return expected == x_verify_header
