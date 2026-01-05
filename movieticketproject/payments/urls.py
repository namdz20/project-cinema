from django.urls import path
from . import views

app_name = 'payments'

urlpatterns = [
    path('qr-payment/<int:booking_id>/', views.qr_payment, name='qr_payment'),
    path('cash-payment/<int:booking_id>/', views.cash_payment, name='cash_payment'),
    path('success/<int:payment_id>/', views.payment_success, name='payment_success'),
    path('failed/<int:payment_id>/', views.payment_failed, name='payment_failed'),
    path('vnpay-qr-payment/<int:booking_id>/', views.vnpay_qr_payment, name='vnpay_qr_payment'),
    path('webhook/', views.payment_webhook, name='payment_webhook'),
path('payment/vnpay_return/', views.vnpay_return, name='vnpay_return'),
path('payment/vnpay_ipn/', views.vnpay_ipn, name='vnpay_ipn'),
path('payment/vnpay-qr/<int:booking_id>/', views.vnpay_qr_payment, name='vnpay_qr_payment'),
path('payment/vnpay_return/', views.vnpay_return, name='vnpay_return'),
path('payment/vnpay_ipn/', views.vnpay_ipn, name='vnpay_ipn'),

]