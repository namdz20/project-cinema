from django.db import models

# Create your models here.
from django.db import models
from django.contrib.auth.models import AbstractUser
from django.core.validators import MinValueValidator, MaxValueValidator


# Custom User Model
class User(AbstractUser):
    phone = models.CharField(max_length=15, blank=True, null=True)

    class Meta:
        db_table = 'users'


# Cinema Model
class Cinema(models.Model):
    name = models.CharField(max_length=255)
    address = models.CharField(max_length=500)
    city = models.CharField(max_length=100)
    phone = models.CharField(max_length=15, blank=True, null=True)
    map_url = models.URLField(blank=True, null=True)
    amenities = models.JSONField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'cinemas'

    def __str__(self):
        return self.name


# Theater Model
class Theater(models.Model):
    cinema = models.ForeignKey(Cinema, on_delete=models.CASCADE)
    name = models.CharField(max_length=100)
    total_seats = models.IntegerField()
    seat_layout = models.JSONField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'theaters'

    def __str__(self):
        return f"{self.cinema.name} - {self.name}"


# Genre Model
class Genre(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True, null=True)

    class Meta:
        db_table = 'genres'

    def __str__(self):
        return self.name


# Movie Model
class Movie(models.Model):
    STATUS_CHOICES = [
        ('coming_soon', 'Sắp chiếu'),
        ('showing', 'Đang chiếu'),
        ('stopped', 'Ngừng chiếu'),
    ]

    title = models.CharField(max_length=255)
    director = models.CharField(max_length=255, blank=True, null=True)
    cast = models.TextField(blank=True, null=True)
    description = models.TextField(blank=True, null=True)
    duration = models.IntegerField(help_text="Thời lượng phút")
    release_date = models.DateField()
    poster_url = models.URLField(blank=True, null=True)
    trailer_url = models.URLField(blank=True, null=True)
    rating = models.DecimalField(max_digits=3, decimal_places=1, default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='coming_soon')
    genres = models.ManyToManyField(Genre, through='MovieGenre')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'movies'

    def __str__(self):
        return self.title


# MovieGenre through model
class MovieGenre(models.Model):
    movie = models.ForeignKey(Movie, on_delete=models.CASCADE)
    genre = models.ForeignKey(Genre, on_delete=models.CASCADE)

    class Meta:
        db_table = 'movie_genres'
        unique_together = ('movie', 'genre')


# Showtime Model
class Showtime(models.Model):
    movie = models.ForeignKey(Movie, on_delete=models.CASCADE)
    theater = models.ForeignKey(Theater, on_delete=models.CASCADE)
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    price = models.DecimalField(max_digits=10, decimal_places=2)
    available_seats = models.IntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'showtimes'

    def __str__(self):
        return f"{self.movie.title} - {self.theater} - {self.start_time}"


# Seat Model
class Seat(models.Model):
    SEAT_TYPE_CHOICES = [
        ('standard', 'Thường'),
        ('vip', 'VIP'),
        ('couple', 'Đôi'),
    ]

    theater = models.ForeignKey(Theater, on_delete=models.CASCADE)
    seat_row = models.CharField(max_length=1)
    seat_number = models.IntegerField()
    seat_type = models.CharField(max_length=10, choices=SEAT_TYPE_CHOICES, default='standard')
    #is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'seats'
        unique_together = ('theater', 'seat_row', 'seat_number')

    def __str__(self):
        return f"{self.seat_row}{self.seat_number} - {self.theater}"


# Booking Model
class Booking(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Chờ xác nhận'),
        ('confirmed', 'Đã xác nhận'),
        ('cancelled', 'Đã hủy'),
    ]

    PAYMENT_METHOD_CHOICES = [
        ('credit_card', 'Thẻ tín dụng'),
        ('debit_card', 'Thẻ ghi nợ'),
        ('paypal', 'PayPal'),
        ('momo', 'MoMo'),
        ('vnpay', 'VNPay'),
        ('cash', 'Tiền mặt'),
    ]

    PAYMENT_STATUS_CHOICES = [
        ('pending', 'Chờ thanh toán'),
        ('completed', 'Đã thanh toán'),
        ('failed', 'Thanh toán thất bại'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE)
    showtime = models.ForeignKey(Showtime, on_delete=models.CASCADE)
    seats = models.ManyToManyField("Seat", related_name="bookings")  # 👈 thêm dòng này
    promotion_code = models.CharField(max_length=50, blank=True, null=True)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    booking_time = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES, blank=True, null=True)
    payment_status = models.CharField(max_length=20, choices=PAYMENT_STATUS_CHOICES, default='pending')
    promotion_discount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    class Meta:
        db_table = 'bookings'

    def __str__(self):
        return f"Booking #{self.id} - {self.user.username}"



# Ticket Model
class Ticket(models.Model):
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE)
    seat = models.ForeignKey(Seat, on_delete=models.CASCADE)
    price = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        db_table = 'tickets'

    def __str__(self):
        return f"Ticket #{self.id} - {self.seat}"


# Promotion Model
class Promotion(models.Model):
    DISCOUNT_TYPE_CHOICES = [
        ('percentage', 'Phần trăm'),
        ('fixed', 'Cố định'),
    ]

    # Cho phép null và blank tạm thời
    title = models.CharField(max_length=200, verbose_name="Tiêu đề khuyến mãi", blank=True, null=True)

    code = models.CharField(max_length=50, unique=True)
    description = models.TextField(blank=True, null=True)

    # Sử dụng URLField cho đơn giản
    image_url = models.URLField(blank=True, null=True, verbose_name="URL hình ảnh")

    discount_type = models.CharField(max_length=20, choices=DISCOUNT_TYPE_CHOICES)
    discount_value = models.DecimalField(max_digits=10, decimal_places=2)
    min_order_value = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    max_discount_amount = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)
    start_date = models.DateField()
    end_date = models.DateField()
    usage_limit = models.IntegerField(blank=True, null=True)
    used_count = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'promotions'
        verbose_name = "Khuyến mãi"
        verbose_name_plural = "Các khuyến mãi"

    def __str__(self):
        return f"{self.title or 'Khuyến mãi'} ({self.code})"

# PromotionUsage Model
class PromotionUsage(models.Model):
    promotion = models.ForeignKey(Promotion, on_delete=models.CASCADE)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE)
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2)
    used_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'promotion_usage'

    def __str__(self):
        return f"{self.promotion.code} - {self.user.username}"


# Review Model
class Review(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    movie = models.ForeignKey(Movie, on_delete=models.CASCADE)
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField(blank=True, null=True)
    review_date = models.DateTimeField(auto_now_add=True)
    is_approved = models.BooleanField(default=False)

    class Meta:
        db_table = 'reviews'
        unique_together = ('user', 'movie')

    def __str__(self):
        return f"{self.movie.title} - {self.user.username} - {self.rating}★"


# Article Model
class Article(models.Model):
    CATEGORY_CHOICES = [
        ('news', 'Tin tức'),
        ('promotion', 'Khuyến mãi'),
        ('review', 'Đánh giá'),
    ]

    title = models.CharField(max_length=255)
    content = models.TextField()
    author = models.ForeignKey(User, on_delete=models.CASCADE)
    image_url = models.URLField(blank=True, null=True)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES)
    is_published = models.BooleanField(default=False)
    published_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'articles'

    def __str__(self):
        return self.title