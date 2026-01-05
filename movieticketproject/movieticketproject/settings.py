import os
import logging

# Tắt log của absl
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2'  # hoặc '3' để tắt hoàn toàn

# Hoặc cấu hình logging
logging.getLogger('absl').setLevel(logging.ERROR)
from pathlib import Path
from dotenv import load_dotenv

# Load biến môi trường
load_dotenv()

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.getenv("SECRET_KEY")
DEBUG = os.getenv("DEBUG", "False") == "True"

# Ví dụ cho Gemini API
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
PAYOS_CLIENT_ID = os.getenv("PAYOS_CLIENT_ID")
PAYOS_API_KEY = os.getenv("PAYOS_API_KEY")
PAYOS_CHECKSUM_KEY = os.getenv("PAYOS_CHECKSUM_KEY")
ALLOWED_HOSTS = []

# Application definition
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'ticketing',

]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'movieticketproject.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [os.path.join(BASE_DIR, 'templates')],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'movieticketproject.wsgi.application'

# Database configuration for PostgreSQL
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': 'movieticketdb',
        'USER': 'postgres',
        'PASSWORD': 'nam2004',
        'HOST': 'localhost',
        'PORT': '5432',
    }
}


# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

# Internationalization
LANGUAGE_CODE = 'vi'
TIME_ZONE = 'Asia/Ho_Chi_Minh'
USE_I18N = True
USE_TZ = False

# Static files (CSS, JavaScript, Images)
STATIC_URL = '/static/'
STATICFILES_DIRS = [os.path.join(BASE_DIR, 'static')]
AUTH_USER_MODEL = 'ticketing.User'
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'
# Default primary key field type
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
LOGIN_URL = '/login/'  # URL đăng nhập của bạn
LOGIN_REDIRECT_URL = '/'  # URL chuyển hướng sau khi đăng nhập thành công
LOGOUT_REDIRECT_URL = '/'  # URL chuyển hướng sau khi đăng xuất
# VNPay Config (Sandbox)
# VNPay Sandbox config
VNPAY_TMN_CODE = "IHY938LA"   # Mã Website (Terminal ID)
VNPAY_HASH_SECRET = "1ULTNO16BW2LEXS4ZEPBBNBE91RHP87A"   # Chuỗi bí mật
VNPAY_URL = "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html"  # URL sandbox
VNPAY_RETURN_URL = "http://127.0.0.1:8000/payment/vnpay_return/"  # URL callback sau thanh toán
VNPAY_IPN_URL = "http://127.0.0.1:8000/payment/vnpay_ipn/"        # URL nhận IPN (server-to-server)
import google.generativeai as genai

GENAI_API_KEY = "AIzaSyDTRxddDs_WSaIeqA-nwMYiw7bJBWtxLfE"
genai.configure(api_key=GENAI_API_KEY)

# Email settings
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = "smtp.gmail.com"
EMAIL_PORT = 587
EMAIL_USE_TLS = True

# Tài khoản Gmail gửi mail
EMAIL_HOST_USER = "nguyenvietnam250904@gmail.com"
EMAIL_HOST_PASSWORD = "kzkccuybwfeluzeu"       #  dùng App Password để đăng nhập vào email(không phải mật khẩu Gmail thường)

# Mail mặc định khi gửi
DEFAULT_FROM_EMAIL = EMAIL_HOST_USER
# settings.py

# VietQR Configuration
VIETQR_BANK_CODE = 'BIDV'  # Mã ngân hàng 970418
VIETQR_ACCOUNT_NUMBER = '4521098668'  # Số tài khoản ngân hàng
VIETQR_ACCOUNT_NAME = 'NGUYEN VIET NAM'
VIETQR_API_KEY = ''  # Nếu có API key từ VietQR

# Payment timeout (phút)
VIETQR_PAYMENT_TIMEOUT = 15