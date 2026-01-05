# payments/services.py (tạo mới nếu chưa có)
import json
import hmac
import hashlib
import requests
import base64
import qrcode
from datetime import datetime, timedelta
from io import BytesIO
from django.conf import settings
from django.utils import timezone


class PayOSService:
    def __init__(self):
        self.client_id = settings.PAYOS_CONFIG['CLIENT_ID']
        self.api_key = settings.PAYOS_CONFIG['API_KEY']
        self.checksum_key = settings.PAYOS_CONFIG['CHECKSUM_KEY']
        self.base_url = "https://api-merchant.payos.vn"

        self.headers = {
            'x-client-id': self.client_id,
            'x-api-key': self.api_key,
            'Content-Type': 'application/json'
        }

    def generate_qr_code(self, payment_url):
        """Tạo QR code từ payment URL"""
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(payment_url)
        qr.make(fit=True)

        img = qr.make_image(fill_color="black", back_color="white")
        buffer = BytesIO()
        img.save(buffer, format='PNG')

        buffer.seek(0)
        return base64.b64encode(buffer.getvalue()).decode('utf-8')

    def create_payment_link(self, order_code, amount, description, return_url=None, cancel_url=None, items=None):
        """Tạo link thanh toán QR từ PayOS"""
        try:
            # Tạo expiration time (15 phút từ bây giờ)
            expiration_time = int((timezone.now() + timedelta(minutes=15)).timestamp())

            # Tạo payload
            payload = {
                "orderCode": order_code,
                "amount": amount,
                "description": description,
                "buyerName": "",
                "buyerEmail": "",
                "buyerPhone": "",
                "buyerAddress": "",
                "expiredAt": expiration_time,
                "cancelUrl": cancel_url or settings.PAYOS_CONFIG['CANCEL_URL'],
                "returnUrl": return_url or settings.PAYOS_CONFIG['RETURN_URL'],
                "signature": "",
                "items": items or [
                    {
                        "name": f"Vé xem phim - {description}",
                        "quantity": 1,
                        "price": amount
                    }
                ]
            }

            # Tạo chữ ký (signature)
            data = f"{order_code}|{amount}|{self.checksum_key}"
            signature = hmac.new(
                self.checksum_key.encode(),
                data.encode(),
                hashlib.sha256
            ).hexdigest()

            payload["signature"] = signature

            # Gọi API PayOS
            response = requests.post(
                f"{self.base_url}/v2/payment-requests",
                headers=self.headers,
                data=json.dumps(payload),
                timeout=30
            )

            response_data = response.json()

            if response.status_code == 200 and response_data.get("code") == "00":
                payment_data = response_data["data"]
                qr_code_base64 = self.generate_qr_code(payment_data["paymentLink"])

                return {
                    "success": True,
                    "payment_url": payment_data["paymentLink"],
                    "qr_code": qr_code_base64,
                    "order_code": order_code,
                    "checkout_url": payment_data.get("checkoutUrl", payment_data["paymentLink"]),
                    "expired_at": expiration_time,
                    "payos_data": payment_data
                }
            else:
                return {
                    "success": False,
                    "error": response_data.get("desc", "Lỗi không xác định từ PayOS"),
                    "response_code": response_data.get("code")
                }

        except requests.Timeout:
            return {
                "success": False,
                "error": "Timeout khi kết nối với PayOS"
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }

    def verify_webhook_signature(self, data, signature):
        """Xác thực webhook từ PayOS"""
        try:
            data_str = f"{data['orderCode']}|{data['amount']}|{data['description']}|{self.checksum_key}"
            expected_signature = hmac.new(
                self.checksum_key.encode(),
                data_str.encode(),
                hashlib.sha256
            ).hexdigest()

            return signature == expected_signature

        except Exception:
            return False

    def get_payment_status(self, order_code):
        """Lấy trạng thái thanh toán từ PayOS"""
        try:
            response = requests.get(
                f"{self.base_url}/v2/payment-requests/{order_code}",
                headers=self.headers,
                timeout=30
            )

            response_data = response.json()

            if response.status_code == 200:
                return {
                    "success": True,
                    "status": response_data["data"]["status"],
                    "amount": response_data["data"]["amount"],
                    "description": response_data["data"]["description"],
                    "transaction_date": response_data["data"].get("transactionDateTime"),
                    "reference": response_data["data"].get("reference"),
                    "payos_data": response_data["data"]
                }
            else:
                return {
                    "success": False,
                    "error": response_data.get("desc", "Không thể lấy trạng thái")
                }

        except requests.Timeout:
            return {
                "success": False,
                "error": "Timeout khi kết nối với PayOS"
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }