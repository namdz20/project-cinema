import qrcode
import io
import base64
import json
from django.conf import settings
from datetime import datetime
import hashlib
import urllib.parse


class VietQRGenerator:
    """
    Tạo QR code thanh toán theo chuẩn VietQR
    Sử dụng format: https://img.vietqr.io/image/970418-4521098668-compact2.png?amount=xxx&addInfo=xxx
    """

    def __init__(self):
        # Lấy cấu hình từ settings
        self.bank_name = getattr(settings, 'VIETQR_BANK_NAME', 'BIDV')
        self.bank_code = getattr(settings, 'VIETQR_BANK_CODE', '970418')  # BIDV BIN
        self.account_number = getattr(settings, 'VIETQR_ACCOUNT_NUMBER', '4521098668')
        self.account_name = getattr(settings, 'VIETQR_ACCOUNT_NAME', 'NGUYEN VIET NAM')
        self.template = 'compact2'

    def generate_vietqr_url(self, amount, booking_id=None):
        """
        Tạo URL VietQR chuẩn theo format:
        https://img.vietqr.io/image/{bank_code}-{account_number}-{template}.png?amount={amount}&addInfo={description}
        """
        try:
            amount_int = int(float(amount))

            # Tạo description (nội dung chuyển khoản)
            description = f"MOVIE_{booking_id}" if booking_id else f"Movie Ticket"

            # URL encode các tham số
            add_info_encoded = urllib.parse.quote(description)
            account_name_encoded = urllib.parse.quote(self.account_name)

            # Tạo URL VietQR CHUẨN - Format 1 (có accountName)
            vietqr_url = (
                f"https://img.vietqr.io/image/"
                f"{self.bank_code}-{self.account_number}-{self.template}.png"
                f"?amount={amount_int}"
                f"&addInfo={add_info_encoded}"
                f"&accountName={account_name_encoded}"
            )

            # Debug
            print(f"=== GENERATED VIETQR URL ===")
            print(f"URL: {vietqr_url}")
            print(f"Bank: {self.bank_name} ({self.bank_code})")
            print(f"Account: {self.account_number}")
            print(f"Amount: {amount_int}")
            print(f"Description: {description}")

            return vietqr_url

        except Exception as e:
            print(f"Error generating VietQR URL: {e}")
            # Fallback URL đơn giản
            return "#"

    def generate_qr_code_image(self, amount, booking_id=None):
        """
        Tạo QR code image từ URL VietQR chuẩn
        """
        try:
            # Tạo URL VietQR chuẩn
            vietqr_url = self.generate_vietqr_url(amount, booking_id)

            print(f"=== GENERATING QR CODE ===")
            print(f"From URL: {vietqr_url}")

            # Tạo QR code từ URL
            qr = qrcode.QRCode(
                version=1,
                error_correction=qrcode.constants.ERROR_CORRECT_H,
                box_size=10,
                border=4,
            )
            qr.add_data(vietqr_url)
            qr.make(fit=True)

            # Tạo image
            img = qr.make_image(fill_color="black", back_color="white")

            # Chuyển thành base64
            buffered = io.BytesIO()
            img.save(buffered, format="PNG")
            img_str = base64.b64encode(buffered.getvalue()).decode()

            return f"data:image/png;base64,{img_str}"

        except Exception as e:
            print(f"Error generating QR code: {e}")
            # Fallback: Tạo QR từ text đơn giản
            fallback_string = f"Ngân hàng: {self.bank_name}\nSTK: {self.account_number}\nSố tiền: {amount}\nNội dung: MOVIE_{booking_id}"
            fallback_qr = qrcode.make(fallback_string)
            buffered = io.BytesIO()
            fallback_qr.save(buffered, format="PNG")
            img_str = base64.b64encode(buffered.getvalue()).decode()
            return f"data:image/png;base64,{img_str}"

    def generate_vietqr_string(self, amount, booking_id=None):
        """
        Tạo chuỗi thông tin chuyển khoản (cho hiển thị)
        """
        try:
            amount_int = int(float(amount))
            return f"Ngân hàng: {self.bank_name}\nSTK: {self.account_number}\nChủ TK: {self.account_name}\nSố tiền: {amount_int:,} VND\nNội dung: MOVIE_{booking_id}"
        except Exception as e:
            print(f"Error generating VietQR string: {e}")
            return f"MOVIE_{booking_id}_{amount}"

    def get_bank_info(self):
        """
        Lấy thông tin ngân hàng
        """
        return {
            'bank_name': self.bank_name,
            'bank_code': self.bank_code,
            'account_number': self.account_number,
            'account_name': self.account_name,
        }