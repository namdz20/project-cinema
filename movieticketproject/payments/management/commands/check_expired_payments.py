# payments/management/commands/check_expired_payments.py
from django.core.management.base import BaseCommand
from django.utils import timezone
from payments.models import Payment


class Command(BaseCommand):
    help = 'Kiểm tra và đánh dấu các thanh toán đã hết hạn'

    def handle(self, *args, **kwargs):
        expired_payments = Payment.objects.filter(
            status='pending',
            expired_at__lt=timezone.now()
        )

        count = 0
        for payment in expired_payments:
            if payment.mark_as_expired():
                count += 1
                self.stdout.write(f'Đánh dấu payment #{payment.id} đã hết hạn')

        self.stdout.write(self.style.SUCCESS(f'Đã xử lý {count} thanh toán hết hạn'))