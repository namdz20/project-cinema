import json
import qrcode
from io import BytesIO

from django.contrib.auth.decorators import login_required
from django.core.files import File
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings
from django.utils import timezone
from .models import Payment
from ticketing.models import Booking  # Import model Booking từ app ticketing


def create_qr_code(data):
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=10,
        border=4,
    )
    qr.add_data(data)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")
    buffer = BytesIO()
    img.save(buffer, format='PNG')
    return File(buffer)


def qr_payment(request, booking_id):
    booking = get_object_or_404(Booking, id=booking_id)

    # Tạo thông tin thanh toán QR
    payment_info = {
        'bank': 'Vietcombank',  # Có thể thay đổi hoặc cho người dùng chọn
        'account_number': '1234567890',  # Số tài khoản thực của bạn
        'account_name': 'CÔNG TY BÁN VÉ PHIM',  # Tên tài khoản
        'amount': float(booking.total_amount),
        'content': f'THANHTOANVEPHIM {booking_id}'
    }

    # Tạo payment record
    payment = Payment.objects.create(
        user=request.user,
        booking=booking,  # Thay order bằng booking
        amount=booking.total_amount,
        payment_method='bank_qr',
        status='pending',
        bank_name=payment_info['bank'],
        account_number=payment_info['account_number'],
        account_name=payment_info['account_name']
    )

    # Tạo QR code data (theo chuẩn ngân hàng Việt Nam)
    qr_data = f"2|99|{payment_info['account_number']}|{payment_info['account_name']}|{payment_info['bank']}|{payment_info['amount']}|{payment_info['content']}"

    # Generate QR code
    qr_file = create_qr_code(qr_data)
    payment.qr_code.save(f'qr_code_{booking_id}.png', qr_file, save=True)

    context = {
        'booking': booking,  # Thay order bằng booking
        'payment': payment,
        'payment_info': payment_info,
    }

    return render(request, 'payments/qr_payment.html', context)


def cash_payment(request, booking_id):
    booking = get_object_or_404(Booking, id=booking_id)

    # Tạo payment record cho thanh toán tiền mặt
    payment = Payment.objects.create(
        user=request.user,
        booking=booking,  # Thay order bằng booking
        amount=booking.total_amount,
        payment_method='cash',
        status='pending'
    )

    context = {
        'booking': booking,  # Thay order bằng booking
        'payment': payment,
    }

    return render(request, 'payments/cash_payment.html', context)


@csrf_exempt
def payment_webhook(request):
    # Xử lý webhook từ ngân hàng hoặc cổng thanh toán
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            # Giả sử webhook gửi về transaction_id và status
            transaction_id = data.get('transaction_id')
            status = data.get('status')

            # Tìm payment và cập nhật trạng thái
            payment = Payment.objects.get(transaction_id=transaction_id)
            payment.status = status
            payment.save()

            # Cập nhật trạng thái booking
            if status == 'completed':
                booking = payment.booking
                booking.payment_status = 'completed'  # Cập nhật trạng thái thanh toán
                booking.status = 'confirmed'  # Cập nhật trạng thái booking
                booking.save()

            return JsonResponse({'status': 'success'})
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)})

    return JsonResponse({'status': 'error'})


def payment_success(request, payment_id):
    payment = get_object_or_404(Payment, id=payment_id)
    return render(request, 'payments/payment_success.html', {'payment': payment})


def payment_failed(request, payment_id):
    payment = get_object_or_404(Payment, id=payment_id)
    return render(request, 'payments/payment_failed.html', {'payment': payment})


def vnpay_qr_payment(request, booking_id):
    booking = get_object_or_404(Booking, id=booking_id)

    # Thông tin thanh toán VNPay QR
    payment_info = {
        'bank': 'VNPay',
        'account_number': '0987654321',  # Số tài khoản VNPay của bạn
        'account_name': 'CONG TY BAN VE PHIM',
        'amount': float(booking.total_amount),
        'content': f'THANHTOANVEPHIM {booking_id}',
        'merchant_code': 'YOUR_MERCHANT_CODE',  # Merchant code từ VNPay
        'terminal_id': 'YOUR_TERMINAL_ID'  # Terminal ID từ VNPay
    }

    # Tạo payment record
    payment = Payment.objects.create(
        user=request.user,
        booking=booking,
        amount=booking.total_amount,
        payment_method='vnpay_qr',  # Sử dụng phương thức vnpay_qr
        status='pending',
        bank_name=payment_info['bank'],
        account_number=payment_info['account_number'],
        account_name=payment_info['account_name']
    )

    # Tạo QR code data cho VNPay (theo chuẩn VNPay)
    qr_data = generate_vnpay_qr_data(payment_info, booking_id)

    # Generate QR code
    qr_file = create_qr_code(qr_data)
    payment.qr_code.save(f'vnpay_qr_{booking_id}.png', qr_file, save=True)

    context = {
        'booking': booking,
        'payment': payment,
        'payment_info': payment_info,
        'is_vnpay': True,  # Flag để template biết là VNPay
    }

    return render(request, 'payments/qr_payment.html', context)


def generate_vnpay_qr_data(payment_info, booking_id):
    """Tạo dữ liệu QR code theo chuẩn VNPay"""
    # Format theo chuẩn VNPay QR
    qr_data = (
        f"00020101021138580010A000000727012700069704360113{payment_info['merchant_code']}"
        f"0208QRIBFTTA53037045802VN62150815Thanh toan ve{booking_id}6304"
    )
    # Thêm checksum (cần tính toán thực tế)
    # Trong thực tế, bạn cần sử dụng API của VNPay để generate QR code chính xác
    return qr_data
from django.http import JsonResponse
from django.conf import settings
from django.shortcuts import get_object_or_404, redirect
from .models import Booking
from .utils import build_vnpay_url, verify_vnpay_response, get_client_ip


@login_required
def vnpay_qr_payment(request, booking_id):
    booking = get_object_or_404(Booking, id=booking_id, user=request.user)
    ipaddr = get_client_ip(request)
    vnpay_url = build_vnpay_url(booking.id, booking.total_amount, ipaddr)
    return redirect(vnpay_url)


def vnpay_return(request):
    """
    Người dùng thanh toán xong sẽ bị redirect về đây
    """
    input_data = request.GET.dict()
    if verify_vnpay_response(input_data, settings.VNPAY_HASH_SECRET):
        booking_id = input_data.get("vnp_TxnRef")
        response_code = input_data.get("vnp_ResponseCode")

        booking = get_object_or_404(Booking, id=booking_id)
        if response_code == "00":
            booking.payment_status = "paid"
            booking.status = "confirmed"
            booking.save()
            return redirect("ticketing:booking_success", booking_id=booking.id)
        else:
            booking.payment_status = "failed"
            booking.save()
            return redirect("ticketing:booking_failed", booking_id=booking.id)
    else:
        return JsonResponse({"RspCode": "97", "Message": "Invalid checksum"})


def vnpay_ipn(request):
    """
    IPN: VNPay gọi về server của bạn để confirm trạng thái giao dịch
    """
    input_data = request.GET.dict()
    if verify_vnpay_response(input_data, settings.VNPAY_HASH_SECRET):
        booking_id = input_data.get("vnp_TxnRef")
        response_code = input_data.get("vnp_ResponseCode")

        booking = get_object_or_404(Booking, id=booking_id)
        if response_code == "00":
            booking.payment_status = "paid"
            booking.status = "confirmed"
            booking.save()
            return JsonResponse({"RspCode": "00", "Message": "Confirm Success"})
        else:
            booking.payment_status = "failed"
            booking.save()
            return JsonResponse({"RspCode": "01", "Message": "Payment Failed"})
    else:
        return JsonResponse({"RspCode": "97", "Message": "Invalid Checksum"})
