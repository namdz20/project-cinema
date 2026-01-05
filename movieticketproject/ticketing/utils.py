# ticketing/utils.py
import hashlib
import hmac
import urllib.parse
from django.conf import settings
from datetime import datetime

def build_vnpay_url(order_id, amount, ipaddr):
    """
    Build URL cho VNPay (v2.1.0) — lưu ý: hash_data phải dùng urlencode(key)=urlencode(value)
    """
    vnp_version = "2.1.0"
    vnp_command = "pay"
    vnp_tmn_code = settings.VNPAY_TMN_CODE.strip()
    vnp_amount = int(amount * 100)  # VNPay yêu cầu nhân 100
    vnp_curr_code = "VND"
    vnp_txn_ref = str(order_id)
    # VNPAY khuyến nghị: OrderInfo tiếng Việt không dấu; nhưng urlencode sẽ mã hóa khoảng trắng
    vnp_order_info = f"Thanh toan booking {order_id}"
    vnp_order_type = "billpayment"
    vnp_locale = "vn"
    vnp_return_url = settings.VNPAY_RETURN_URL
    vnp_create_date = datetime.now().strftime("%Y%m%d%H%M%S")

    input_data = {
        "vnp_Version": vnp_version,
        "vnp_Command": vnp_command,
        "vnp_TmnCode": vnp_tmn_code,
        "vnp_Amount": str(vnp_amount),
        "vnp_CurrCode": vnp_curr_code,
        "vnp_TxnRef": vnp_txn_ref,
        "vnp_OrderInfo": vnp_order_info,
        "vnp_OrderType": vnp_order_type,
        "vnp_Locale": vnp_locale,
        "vnp_ReturnUrl": vnp_return_url,
        "vnp_IpAddr": ipaddr,
        "vnp_CreateDate": vnp_create_date,
    }

    # Sắp xếp tham số theo tên key (tăng dần)
    sorted_data = sorted(input_data.items())

    # IMPORTANT: build hash_data USING urlencode on both key and value (quote_plus -> like PHP urlencode)
    hash_parts = []
    for k, v in sorted_data:
        k_enc = urllib.parse.quote_plus(str(k))
        v_enc = urllib.parse.quote_plus(str(v))
        hash_parts.append(f"{k_enc}={v_enc}")
    hash_data = "&".join(hash_parts)

    # Tạo secure hash bằng HMAC-SHA512 (secret không có whitespace)
    secret = settings.VNPAY_HASH_SECRET.strip()
    hmac_obj = hmac.new(secret.encode("utf-8"), hash_data.encode("utf-8"), hashlib.sha512)
    secure_hash = hmac_obj.hexdigest()

    # Build query string (urlencode -> uses quote_plus)
    query_string = urllib.parse.urlencode(sorted_data)
    # DO NOT add vnp_SecureHashType for v2.1.0 (VNPay docs). Chỉ thêm vnp_SecureHash.
    query_string += f"&vnp_SecureHash={secure_hash}"

    # Debug prints (tạm thời, xóa khi chạy ổn)
    print(">>> VNPay hash_data (urlencoded):", hash_data)
    print(">>> VNPay secure_hash:", secure_hash)
    print(">>> VNPay request URL:", f"{settings.VNPAY_URL}?{query_string}")

    return f"{settings.VNPAY_URL}?{query_string}"


def get_client_ip(request):
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        ip = x_forwarded_for.split(",")[0].strip()
    else:
        ip = request.META.get("REMOTE_ADDR")
    return ip


def verify_vnpay_response(params: dict, secret_key: str):
    """
    Verify VNPay callback (RETURN/IPN).
    params: dict of GET params from VNPay (include vnp_SecureHash)
    secret_key: settings.VNPAY_HASH_SECRET
    Returns True if checksum matches.
    """
    data = params.copy()
    secure_hash = data.pop("vnp_SecureHash", None)
    # v2.1.0: vnp_SecureHashType is not required, but remove if present
    data.pop("vnp_SecureHashType", None)

    # Sort keys and build hash_data using urlencode on keys and values (same as request)
    sorted_items = sorted(data.items())
    hash_parts = []
    for k, v in sorted_items:
        k_enc = urllib.parse.quote_plus(str(k))
        v_enc = urllib.parse.quote_plus(str(v))
        hash_parts.append(f"{k_enc}={v_enc}")
    hash_data = "&".join(hash_parts)

    # Compute HMAC-SHA512 with secret (strip whitespace)
    secret = secret_key.strip()
    hmac_obj = hmac.new(secret.encode("utf-8"), hash_data.encode("utf-8"), hashlib.sha512)
    computed = hmac_obj.hexdigest()

    # Debug (optional)
    print(">>> VERIFY hash_data:", hash_data)
    print(">>> VERIFY computed:", computed)
    print(">>> VERIFY received:", secure_hash)

    return computed == (secure_hash or "")
