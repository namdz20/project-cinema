# payments/models.py (cập nhật)
from django.db import models
from django.conf import settings
from django.utils import timezone


class Payment(models.Model):
    PAYMENT_METHODS = [
        ('cash', 'Tiền mặt'),
        ('momo', 'Ví MoMo'),
        ('vnpay', 'VNPay'),
        ('vnpay_qr', 'VNPay QR'),
        ('payos', 'PayOS'),  # Thêm PayOS
        ('payos_qr', 'PayOS QR'),  # Thêm PayOS QR
        ('credit_card', 'Thẻ tín dụng'),
        ('debit_card', 'Thẻ ghi nợ'),
    ]

    STATUS_CHOICES = [
        ('pending', 'Chờ xử lý'),
        ('completed', 'Thành công'),
        ('failed', 'Thất bại'),
        ('cancelled', 'Đã hủy'),
        ('expired', 'Hết hạn'),
    ]

    # Liên kết với Booking
    booking = models.ForeignKey('ticketing.Booking', on_delete=models.CASCADE, related_name='payments')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHODS)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    transaction_id = models.CharField(max_length=100, blank=True, null=True)
    payment_date = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Trường mới cho PayOS
    payos_order_code = models.BigIntegerField(blank=True, null=True, unique=True)
    payos_payment_url = models.URLField(max_length=500, blank=True)
    payos_qr_code = models.TextField(blank=True)  # Lưu base64 QR code
    payos_checkout_url = models.URLField(max_length=500, blank=True)
    expired_at = models.DateTimeField(blank=True, null=True)

    # Các trường cho QR bank
    bank_name = models.CharField(max_length=100, blank=True)
    account_number = models.CharField(max_length=50, blank=True)
    account_name = models.CharField(max_length=200, blank=True)
    qr_code = models.ImageField(upload_to='qr_codes/', blank=True, null=True)

    def __str__(self):
        return f"Payment {self.id} - {self.amount} - {self.get_status_display()}"

    class Meta:
        ordering = ['-created_at']

    def is_payos_payment(self):
        """Kiểm tra có phải thanh toán PayOS không"""
        return self.payment_method in ['payos', 'payos_qr']

    def is_expired(self):
        """Kiểm tra thanh toán có hết hạn không"""
        if self.expired_at and timezone.now() > self.expired_at:
            return True
        return False

    def mark_as_expired(self):
        """Đánh dấu thanh toán đã hết hạn"""
        if self.status == 'pending' and self.is_expired():
            self.status = 'expired'
            self.save()
            return True
        return False


class PaymentTransaction(models.Model):
    payment = models.ForeignKey(Payment, on_delete=models.CASCADE, related_name='transactions')
    request_data = models.TextField(blank=True, null=True)
    response_data = models.TextField(blank=True, null=True)
    transaction_status = models.CharField(max_length=50, blank=True, null=True)
    webhook_data = models.TextField(blank=True, null=True)
    webhook_type = models.CharField(max_length=50, blank=True, null=True)
    is_verified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Transaction for Payment {self.payment.id}"