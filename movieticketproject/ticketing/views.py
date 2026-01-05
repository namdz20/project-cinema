from django.shortcuts import render

# Create your views here.
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from django.db.models import Q, Count, Sum
from django.utils import timezone
from datetime import datetime, timedelta,date
from .models import *
from .forms import *
# views.py - Phần đầu file

# ... các import hiện có ...

# Thêm các import cần thiết cho VietQR
import qrcode
import io
import base64
import json
from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt


# Helper function to check if user is admin
def is_admin(user):
    return user.is_authenticated and user.is_staff


# Public views
def home(request):
    now_showing = Movie.objects.filter(status='showing')[:8]
    coming_soon = Movie.objects.filter(status='coming_soon')[:4]
    promotions = Promotion.objects.filter(
        is_active=True,
        start_date__lte=timezone.now(),
        end_date__gte=timezone.now()
    )[:3]
    news = Article.objects.filter(
        is_published=True,
        published_at__lte=timezone.now()
    ).order_by('-published_at')[:3]

    context = {
        'now_showing': now_showing,
        'coming_soon': coming_soon,
        'promotions': promotions,
        'news': news,
    }
    return render(request, 'home.html', context)


def movie_detail(request, movie_id):
    movie = get_object_or_404(Movie, id=movie_id)#Lấy bộ phim mà người dùng đang xem Đây là phim gốc để làm cơ sở gợi ý

    # Lấy tất cả reviews của phim
    reviews = Review.objects.filter(movie=movie).order_by('-review_date')

    # Tính toán rating_stats trên tất cả reviews (tổng quan, không thay đổi khi lọc)
    rating_stats = {}
    for i in range(1, 6):
        rating_stats[i] = reviews.filter(rating=i).count()

    # Thêm thống kê cho "Dưới 3 sao" (tổng của 1 sao và 2 sao)
    rating_stats['under3'] = rating_stats.get(1, 0) + rating_stats.get(2, 0)

    # Xử lý filter theo rating
    rating_filter = request.GET.get('rating', 'all')
    if rating_filter.isdigit() and rating_filter in ['1', '2', '3', '4', '5']:
        reviews = reviews.filter(rating=int(rating_filter))
    elif rating_filter == 'under3':
        reviews = reviews.filter(rating__lte=2)
    # Nếu là 'all' hoặc giá trị không hợp lệ, không lọc (hiển thị tất cả)

    # Xử lý sắp xếp reviews
    sort = request.GET.get('sort', 'newest')
    if sort == 'oldest':
        reviews = reviews.order_by('review_date')
    elif sort == 'highest':
        reviews = reviews.order_by('-rating', '-review_date')
    elif sort == 'lowest':
        reviews = reviews.order_by('rating', '-review_date')
    else:  # newest (mặc định)
        reviews = reviews.order_by('-review_date')

    # Phân trang - QUAN TRỌNG: chỉ hiển thị 5 reviews mỗi trang
    paginator = Paginator(reviews, 5)  # CHỈ 5 REVIEWS MỖI TRANG
    page_number = request.GET.get('page', 1)
    reviews_page = paginator.get_page(page_number)

    # Tính toán các biến cần thiết cho load more
    has_more_reviews = reviews_page.has_next()
    remaining_reviews_count = paginator.count - (reviews_page.number * paginator.per_page)
    if remaining_reviews_count < 0:
        remaining_reviews_count = 0

    # Lấy các ngày cho lịch chiếu
    today = timezone.now().date()
    tomorrow = today + timedelta(days=1)
    day_after_tomorrow = today + timedelta(days=2)

    # Lấy lịch chiếu theo ngày
    showtimes_by_date = {}
    for date in [today, tomorrow, day_after_tomorrow]:
        date_str = date.strftime('%Y-%m-%d')

        # Filter bằng start_time__date thay vì trường date
        showtimes = Showtime.objects.filter(
            movie=movie,
            start_time__date=date  # Sử dụng start_time__date để lấy theo ngày
        )

        # Nếu là ngày hôm nay, chỉ lấy suất chiếu chưa bắt đầu
        if date == today:
            current_time = timezone.now()
            showtimes = showtimes.filter(start_time__gte=current_time)

        showtimes_by_date[date_str] = showtimes.select_related('theater__cinema').order_by('theater__cinema__name',
                                                                                           'start_time')

    # Gợi ý phim thông minh từ recommender system
    if request.user.is_authenticated:
        # Nếu user đã đăng nhập, ưu tiên collaborative filtering
        recommended_movies = get_recommendations(request.user, movie, top_n=6)
    else:
        # Nếu user chưa đăng nhập, dùng content-based filtering
        recommended_movies = get_recommendations(None, movie, top_n=6)

    # Nếu không có kết quả nào (ví dụ phim mới), fallback về cùng thể loại
    if not recommended_movies:
        recommended_movies = Movie.objects.filter(
            genres__in=movie.genres.all()
        ).exclude(id=movie.id).distinct()[:6]

    # Xử lý form review
    if request.method == 'POST' and request.user.is_authenticated:
        form = ReviewForm(request.POST)
        if form.is_valid():
            review = form.save(commit=False)
            review.movie = movie
            review.user = request.user
            review.save()

            # Cập nhật rating trung bình của phim
            update_movie_rating(movie)

            messages.success(request, 'Đánh giá của bạn đã được gửi thành công!')
            return redirect('ticketing:movie_detail', movie_id=movie_id)
    else:
        form = ReviewForm()

    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        context = {

            'reviews': reviews_page,
            'rating_stats': rating_stats,
            'sort': sort,
            'rating_filter': rating_filter,
            'has_more_reviews': has_more_reviews,
            'remaining_reviews_count': remaining_reviews_count,
            'page_obj': reviews_page,
        }
        return render(request, 'movies/_reviews_partial.html', context)

    # Context cho normal request
    context = {
        'movie': movie,
        'showtimes_by_date': showtimes_by_date,
        'reviews': reviews_page,  # ĐÃ PAGINATED - CHỈ 5 REVIEWS
        'recommended_movies': recommended_movies,
        'form': form,
        'today': today,
        'tomorrow': tomorrow,
        'day_after_tomorrow': day_after_tomorrow,
        'today_str': today.strftime('%Y-%m-%d'),
        'tomorrow_str': tomorrow.strftime('%Y-%m-%d'),
        'day_after_tomorrow_str': day_after_tomorrow.strftime('%Y-%m-%d'),
        'rating_stats': rating_stats,
        'sort': sort,
        'rating_filter': rating_filter,
        'has_more_reviews': has_more_reviews,  # THÊM VÀO CONTEXT CHÍNH
        'remaining_reviews_count': remaining_reviews_count,  # THÊM VÀO CONTEXT CHÍNH
    }

    return render(request, 'movies/detail.html', context)

def cinema_list(request):
    cinemas = Cinema.objects.all()
    cities = Cinema.objects.values_list('city', flat=True).distinct()

    city_filter = request.GET.get('city', '')
    if city_filter:
        cinemas = cinemas.filter(city=city_filter)

    context = {
        'cinemas': cinemas,
        'cities': cities,
        'current_city': city_filter,
    }
    return render(request, 'cinemas/list.html', context)


def cinema_detail(request, cinema_id):
    cinema = get_object_or_404(Cinema, id=cinema_id)
    theaters = Theater.objects.filter(cinema=cinema)

    # Get showtimes for this cinema
    showtimes = Showtime.objects.filter(
        theater__in=theaters,
        start_time__gte=timezone.now()
    ).order_by('start_time')[:10]

    context = {
        'cinema': cinema,
        'theaters': theaters,
        'showtimes': showtimes,
    }
    return render(request, 'cinemas/detail.html', context)
from django.shortcuts import render
from .models import Movie, Showtime

from django.template.defaulttags import register

@register.filter
def add_days(value, days):
    return value + timedelta(days=days)

from django.shortcuts import render
from django.db.models import Q
from datetime import  date, timedelta  # Sửa import này
from django.utils import timezone
from .models import Movie, Showtime, Theater
from .forms import ShowtimeForm

def showtime_list(request):
    # lấy ngày từ query param, nếu không có thì mặc định hôm nay
    date_str = request.GET.get("date")
    if date_str:
        try:
            selected_date = date.fromisoformat(date_str)  # an toàn cho 'YYYY-MM-DD'
        except ValueError:
            selected_date = date.today()
    else:
        selected_date = date.today()

    # lấy từ khóa tìm kiếm
    search_query = request.GET.get("search", "").strip()

    # tạo danh sách 5 ngày liên tiếp tính từ hôm nay
    days = [(date.today() + timedelta(days=i)) for i in range(5)]

    # Query cơ bản - lấy những phim có suất chiếu trong ngày được chọn
    movies_with_showtimes = Movie.objects.filter(
        status='showing',
        showtime__start_time__date=selected_date
    ).distinct().prefetch_related('genres')

    # Áp dụng tìm kiếm nếu có từ khóa
    if search_query:
        movies_with_showtimes = movies_with_showtimes.filter(
            Q(title__icontains=search_query) |
            Q(genres__name__icontains=search_query)
        ).distinct()

    movies_data = []

    for movie in movies_with_showtimes:
        # lọc suất chiếu trong ngày chọn
        showtimes = Showtime.objects.filter(
            movie=movie,
            start_time__date=selected_date
        ).order_by('start_time')

        movies_data.append({
            "id": movie.id,
            "title": movie.title,
            "genre": ", ".join([g.name for g in movie.genres.all()]),
            "duration": movie.duration,

            "release_date": movie.release_date.strftime("%d/%m/%Y") if movie.release_date else "Đang cập nhật",
            "rating": f"{movie.rating}/10" if movie.rating else "Chưa có đánh giá",
            "rating_description": "Đánh giá người xem",
            "poster_url": movie.poster_url,
            "showtimes": [
                {"id": st.id, "time": st.start_time.strftime("%H:%M")}
                for st in showtimes
            ]
        })

    return render(request, "showtimes/list.html", {
        "movies": movies_data,
        "days": days,
        "selected_date": selected_date,
        "date": date.today(),
        "search_query": search_query,
    })


# ticketing/views.py
from django.shortcuts import render, get_object_or_404, redirect
from .models import Showtime, Seat, Booking, Ticket
from django.contrib.auth.decorators import login_required


@login_required
def booking(request, showtime_id):
    showtime = get_object_or_404(Showtime, id=showtime_id)
    seats = Seat.objects.filter(theater=showtime.theater).order_by('seat_row', 'seat_number')

    # Lấy danh sách ghế đã đặt CHO SHOWTIME HIỆN TẠI
    booked_seats = Ticket.objects.filter(
        booking__showtime=showtime,
        booking__status__in=['confirmed', 'pending']
    )
    booked_seat_ids = list(booked_seats.values_list('seat_id', flat=True))#Disable ghế trong giao diện Không cho click chọn

    context = {
        "showtime": showtime,
        "seats": seats,
        "booked_seat_ids": booked_seat_ids,
    }
    return render(request, "booking/booking.html", context)


@login_required
def create_booking_from_seats(request, showtime_id):
    if request.method == 'POST':
        showtime = get_object_or_404(Showtime, id=showtime_id)

        # Lấy danh sách ghế user chọn
        selected_seat_ids = request.POST.getlist('selected_seats')

        # Nếu chỉ nhận được 1 chuỗi duy nhất kiểu "215,216,217"
        if len(selected_seat_ids) == 1 and ',' in selected_seat_ids[0]:
            selected_seat_ids = selected_seat_ids[0].split(',')

        # Chuyển sang int để query tránh dữ liệu rác
        selected_seat_ids = [int(s) for s in selected_seat_ids if s.strip().isdigit()]

        if not selected_seat_ids:
            messages.error(request, 'Vui lòng chọn ít nhất một ghế')
            return redirect('ticketing:booking', showtime_id=showtime_id)

        # Kiểm tra ghế đã đặt chưa
        booked_seats = Ticket.objects.filter(
            booking__showtime=showtime,
            booking__status__in=['confirmed', 'pending']
        ).values_list('seat_id', flat=True)

        selected_seats = Seat.objects.filter(id__in=selected_seat_ids)
        for seat in selected_seats:
            if seat.id in booked_seats:
                messages.error(request, f'Ghế {seat.seat_row}{seat.seat_number} đã được đặt')
                return redirect('ticketing:booking', showtime_id=showtime_id)

        # Tính tổng tiền
        total_amount = showtime.price * len(selected_seat_ids)

        # Tạo booking
        booking = Booking.objects.create(
            user=request.user,
            showtime=showtime,
            status='pending',
            payment_status='pending',
            total_amount=total_amount  # Tổng tiền chưa giảm giá
        )

        # Tạo ticket cho từng ghế
        for seat in selected_seats:
            Ticket.objects.create(
                booking=booking,
                seat=seat,
                price=showtime.price
            )

            # Đánh dấu ghế tạm thời là đã khóa
            seat.is_active = False
            seat.save()

        return redirect('ticketing:booking_confirm', booking_id=booking.id)

    return redirect('ticketing:booking', showtime_id=showtime_id)

from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.conf import settings

def send_booking_confirmation(user, booking):#Hàm gửi email xác nhận đặt vé
    subject = "🎟️ Xác nhận đặt vé phim thành công"#tiêu đề
    from_email = settings.DEFAULT_FROM_EMAIL#Lấy từ cấu hình trong settings
    recipient_list = [user.email]#Gửi tới email người dùng

    # Render template HTML
    html_content = render_to_string("emails/booking_confirmation.html", {
        "user": user,
        "movie": booking.showtime.movie,
        "showtime": booking.showtime,
        "seats": booking.seats.all(),   # nếu Booking có quan hệ với Seat
    })

    msg = EmailMultiAlternatives(subject, "", from_email, recipient_list)#Cho phép gửi email HTML thay vì email text.
    msg.attach_alternative(html_content, "text/html")#Đính kèm HTML để Gmail hiển thị đẹp
    msg.send()#Gửi email qua SMTP
@login_required
def booking_failed(request, booking_id):
    booking = get_object_or_404(Booking, id=booking_id, user=request.user)
    context = {
        'booking': booking,
    }
    return render(request, 'booking/failed.html', context)

@login_required
def booking_success(request, booking_id):
    """
    Hiển thị trang thành công sau khi đặt vé + gửi email xác nhận
    Khi người dùng thanh toán xong QR hoặc chuyển khoản → chuyển tới trang success
    """
    booking = get_object_or_404(Booking, id=booking_id, user=request.user)# Lấy thông tin booking người dùng vừa thanh toán.

    # Gửi email xác nhận đặt vé
    try:
        send_booking_confirmation(request.user, booking)#gửi email chứa thông tin vé.
    except Exception as e:
        print(f"❌ Lỗi khi gửi email: {e}")

    context = {
        'booking': booking,
    }
    return render(request, 'booking/success.html', context)

def promotion_list(request):
    from django.utils import timezone
    today = timezone.now().date()

    print(f"=== PROMOTION VIEW CALLED ===")
    print(f"Today: {today}")

    promotions = Promotion.objects.filter(
        is_active=True,
        start_date__lte=today,
        end_date__gte=today
    ).order_by('-created_at')

    print(f"Found {promotions.count()} promotions")
    for p in promotions:
        print(f"- {p.title}: {p.image_url}")

    context = {
        'promotions': promotions,
    }
    return render(request, 'promotions/list.html', context)


from django.utils import timezone
from .models import Article

from django.shortcuts import render, get_object_or_404
from django.shortcuts import render, get_object_or_404
from django.utils import timezone
from .models import Article, Movie, Promotion


def home_view(request):
    """View cho trang chủ - hiển thị đầy đủ các section"""
    # Lấy phim đang chiếu
    now_showing = Movie.objects.filter(
        status='showing',
        release_date__lte=timezone.now().date()
    ).order_by('-release_date')[:4]  # Lấy 4 phim

    # Lấy phim sắp chiếu
    coming_soon = Movie.objects.filter(
        status='coming_soon',
        release_date__gt=timezone.now().date()
    ).order_by('release_date')[:4]  # Lấy 4 phim

    # Lấy khuyến mãi đang hoạt động
    promotions = Promotion.objects.filter(
        is_active=True,
        start_date__lte=timezone.now().date(),
        end_date__gte=timezone.now().date()
    ).order_by('-created_at')[:3]  # Lấy 3 khuyến mãi

    # Lấy tin tức mới nhất
    news = Article.objects.filter(
        is_published=True,
        published_at__lte=timezone.now(),
        category='news'  # Chỉ lấy tin tức
    ).order_by('-published_at')[:4]  # Lấy 3 tin tức

    context = {
        'now_showing': now_showing,
        'coming_soon': coming_soon,
        'promotions': promotions,
        'news': news,
    }
    return render(request, 'home.html', context)


def news_list(request):
    """View cho trang danh sách tin tức đầy đủ"""
    articles = Article.objects.filter(
        is_published=True,
        published_at__lte=timezone.now()
    ).order_by('-published_at')
    context = {
        'articles': articles,
    }
    return render(request, 'news/list.html', context)


def news_detail(request, article_id):
    """View cho trang chi tiết tin tức"""
    article = get_object_or_404(Article, id=article_id, is_published=True)
    context = {
        'article': article,
    }
    return render(request, 'news/detail.html', context)
from django.shortcuts import redirect, render
from django.contrib.auth import authenticate, login
from django.contrib import messages
from django.urls import reverse # Nhớ import reverse
from .forms import LoginForm
# User management views
def user_login(request):
    if request.method == 'POST':
        form = LoginForm(request.POST)
        if form.is_valid():
            username = form.cleaned_data['username']
            password = form.cleaned_data['password']
            user = authenticate(request, username=username, password=password)
            if user is not None:
                login(request, user)
                # Sửa lại dòng này: sử dụng reverse để lấy URL từ tên pattern
                next_url = request.GET.get('next', reverse('ticketing:dashboard'))
                return redirect(next_url)
            else:
                messages.error(request, 'Tên đăng nhập hoặc mật khẩu không đúng')
    else:
        form = LoginForm()

    context = {
        'form': form,
    }
    return render(request, 'auth/login.html', context)


def user_logout(request):
    logout(request)
    return redirect('ticketing:home')


def user_register(request):
    if request.method == 'POST':
        form = RegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()

            # ĐĂNG NHẬP NGAY SAU KHI ĐĂNG KÝ THÀNH CÔNG
            login(request, user)  # 👈 THÊM DÒNG NÀY

            messages.success(request, 'Đăng ký tài khoản thành công!')
            return redirect('ticketing:home')
        else:
            # Hiển thị lỗi nếu form không hợp lệ
            messages.error(request, 'Có lỗi xảy ra khi đăng ký. Vui lòng kiểm tra lại thông tin.')
    else:
        form = RegistrationForm()

    context = {
        'form': form,
    }
    return render(request, 'auth/register.html', context)

from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.shortcuts import render, redirect
from .forms import ProfileForm

@login_required
def user_profile(request):
    if request.method == 'POST':
        form = ProfileForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Cập nhật thông tin thành công!')
            return redirect('ticketing:profile')
    else:
        form = ProfileForm(instance=request.user)

    return render(request, 'auth/profile.html', {'form': form})

@login_required
def user_bookings(request):
    bookings = Booking.objects.filter(user=request.user).order_by('-booking_time')
    context = {
        'bookings': bookings,
    }
    return render(request, 'auth/bookings.html', context)
from django.utils import timezone

def dashboard(request):
    # Tổng số phim
    total_movies = Movie.objects.count()

    # Tổng số đơn đặt
    total_bookings = Booking.objects.count()

    # Tổng số rạp
    total_cinemas = Cinema.objects.count()

    # Tổng số suất chiếu
    total_showtimes = Showtime.objects.count()

    # Doanh thu = đơn đã xác nhận + đã thanh toán
    total_revenue = Booking.objects.filter(
        status='confirmed',
        payment_status='completed'
    ).aggregate(total=Sum('total_amount'))['total'] or 0

    # 5 đơn đặt gần nhất
    recent_bookings = Booking.objects.order_by('-booking_time')[:5]

    # ✅ 5 suất chiếu sắp tới
    upcoming_showtimes = Showtime.objects.filter(
        start_time__gte=timezone.now()
    ).order_by('start_time')[:5]

    context = {
        'total_movies': total_movies,
        'total_bookings': total_bookings,
        'total_cinemas': total_cinemas,
        'total_showtimes': total_showtimes,
        'total_revenue': total_revenue,
        'recent_bookings': recent_bookings,
        'upcoming_showtimes': upcoming_showtimes,  # 👈 thêm dòng này
    }
    return render(request, 'dashboard/index.html', context)

@login_required
@user_passes_test(is_admin)
def dashboard_movies(request):
    movies = Movie.objects.all().order_by('-release_date')

    # Lấy dữ liệu filter từ query string
    search = request.GET.get("search", "")  # ĐỔI 'title' THÀNH 'search'
    status = request.GET.get("status", "")

    # Lọc theo tên
    if search:  # ĐỔI 'title' THÀNH 'search'
        movies = movies.filter(title__icontains=search)  # ĐỔI 'title' THÀNH 'search'

    # Lọc theo trạng thái
    if status:
        movies = movies.filter(status=status)

    context = {
        "movies": movies,
        "current_search": search,  # ĐỔI 'current_title' THÀNH 'current_search'
        "current_status": status,
    }
    return render(request, "dashboard/movies/list.html", context)

@login_required
@user_passes_test(is_admin)
def dashboard_movie_add(request):
    if request.method == 'POST':
        form = MovieForm(request.POST, request.FILES)
        if form.is_valid():
            movie = form.save()
            messages.success(request, f'Đã thêm phim "{movie.title}" thành công!')
            return redirect('ticketing:dashboard_movies')
    else:
        form = MovieForm()

    context = {
        'form': form,
    }
    return render(request, 'dashboard/movies/form.html', context)


@login_required
@user_passes_test(is_admin)
def dashboard_movie_edit(request, movie_id):
    movie = get_object_or_404(Movie, id=movie_id)

    if request.method == 'POST':
        form = MovieForm(request.POST, request.FILES, instance=movie)
        if form.is_valid():
            movie = form.save()
            messages.success(request, f'Đã cập nhật phim "{movie.title}" thành công!')
            return redirect('ticketing:dashboard_movies')
    else:
        form = MovieForm(instance=movie)

    context = {
        'form': form,
        'movie': movie,
    }
    return render(request, 'dashboard/movies/form.html', context)


@login_required
@user_passes_test(is_admin)
def dashboard_showtimes(request):
    showtimes = Showtime.objects.select_related('movie', 'theater').all().order_by('-start_time')
    context = {
        'showtimes': showtimes,
    }
    return render(request, 'dashboard/showtimes/list.html', context)


from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.http import require_GET
from .models import Showtime, Cinema, Theater, Movie
from .forms import ShowtimeForm


@login_required
@user_passes_test(is_admin)
def dashboard_bookings(request):
    bookings = Booking.objects.select_related('user', 'showtime').all().order_by('-booking_time')

    # Lấy các tham số lọc
    status_filter = request.GET.get('status')
    payment_status_filter = request.GET.get('payment_status')
    username_filter = request.GET.get('user')

    # Áp dụng các bộ lọc
    if status_filter:
        bookings = bookings.filter(status=status_filter)

    if payment_status_filter:
        bookings = bookings.filter(payment_status=payment_status_filter)

    if username_filter:
        bookings = bookings.filter(user__username__icontains=username_filter)

    # Phân trang
    paginator = Paginator(bookings, 10)  # 10 items per page
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'bookings': page_obj,
        'page_obj': page_obj,
        'is_paginated': page_obj.has_other_pages(),
        'current_status': status_filter,
        'current_payment_status': payment_status_filter,
        'current_username': username_filter,
    }
    return render(request, 'dashboard/bookings/list.html', context)
from django.core.paginator import Paginator

@login_required
@user_passes_test(is_admin)
def dashboard_cinemas(request):
    cinemas = Cinema.objects.all()

    # Lấy từ khóa tìm kiếm
    search_query = request.GET.get("search", "").strip()
    if search_query:
        cinemas = cinemas.filter(
            Q(name__icontains=search_query) |
            Q(address__icontains=search_query) |
            Q(city__icontains=search_query)
        )

    # Phân trang
    paginator = Paginator(cinemas, 10)  # 10 items per page
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    context = {
        "cinemas": page_obj,
        "page_obj": page_obj,
        "is_paginated": page_obj.has_other_pages(),
        "search_query": search_query,  # để hiển thị lại trong form
    }
    return render(request, "dashboard/cinemas/list.html", context)

@login_required
def booking_confirm(request, booking_id):
    """
    Trang xác nhận đặt vé
    """
    booking = get_object_or_404(Booking, id=booking_id, user=request.user)
    showtime = booking.showtime

    # Lấy danh sách ghế từ Ticket
    seats = Seat.objects.filter(ticket__booking=booking)

    # Tổng tiền ban đầu
    base_amount = showtime.price * seats.count()
    discount_amount = booking.promotion_discount or 0
    final_amount = base_amount - discount_amount
    if final_amount < 0:
        final_amount = 0

    promotion = None

    # ================== Xử lý nhập mã khuyến mãi ==================
    if request.method == "POST" and "apply_promotion" in request.POST:
        promotion_code = request.POST.get("promotion_code", "").strip()

        if promotion_code:
            try:
                promotion = Promotion.objects.get(
                    code__iexact=promotion_code,
                    is_active=True,
                    start_date__lte=timezone.now(),
                    end_date__gte=timezone.now(),
                )

                # Kiểm tra điều kiện áp dụng
                if base_amount >= promotion.min_order_value:
                    if promotion.discount_type == "percentage":
                        discount_amount = base_amount * (promotion.discount_value / 100)
                        if promotion.max_discount_amount and discount_amount > promotion.max_discount_amount:
                            discount_amount = promotion.max_discount_amount
                    else:  # fixed amount
                        discount_amount = promotion.discount_value

                    final_amount = base_amount - discount_amount
                    if final_amount < 0:
                        final_amount = 0

                    # Lưu thông tin vào booking
                    booking.promotion_code = promotion_code
                    booking.promotion_discount = discount_amount
                    booking.total_amount = final_amount
                    booking.save()

                    messages.success(
                        request,
                        f'Áp dụng mã khuyến mãi "{promotion_code}" thành công! Giảm {discount_amount:,.0f}₫',
                    )
                else:
                    messages.error(
                        request,
                        f'Đơn hàng cần có giá trị tối thiểu {promotion.min_order_value:,.0f}₫ '
                        f'để áp dụng mã này. Đơn hàng của bạn hiện tại là {base_amount:,.0f}₫.',
                    )
                    promotion = None
                    discount_amount = 0
                    final_amount = base_amount

            except Promotion.DoesNotExist:
                messages.error(request, "Mã khuyến mãi không hợp lệ hoặc đã hết hạn")
                promotion = None
                discount_amount = 0
                final_amount = base_amount
        else:
            messages.error(request, "Vui lòng nhập mã khuyến mãi")

    # ================== Xử lý xác nhận booking ==================
    if request.method == "POST" and "confirm_booking" in request.POST:
        booking.status = "confirmed"
        booking.total_amount = final_amount
        booking.save()
        return redirect("ticketing:process_payment", booking_id=booking.id)

    # ================== Nếu đã có promotion_code từ trước ==================
    if booking.promotion_code and not promotion:
        try:
            promotion = Promotion.objects.get(
                code__iexact=booking.promotion_code,
                is_active=True,
                start_date__lte=timezone.now(),
                end_date__gte=timezone.now(),
            )

            if base_amount >= promotion.min_order_value:
                if promotion.discount_type == "percentage":
                    discount_amount = base_amount * (promotion.discount_value / 100)
                    if promotion.max_discount_amount and discount_amount > promotion.max_discount_amount:
                        discount_amount = promotion.max_discount_amount
                else:
                    discount_amount = promotion.discount_value

                final_amount = base_amount - discount_amount
                if final_amount < 0:
                    final_amount = 0
            else:
                messages.warning(
                    request,
                    f'Mã khuyến mãi "{booking.promotion_code}" không đủ điều kiện áp dụng',
                )
                booking.promotion_code = None
                booking.promotion_discount = 0
                booking.total_amount = base_amount
                booking.save()
                promotion = None
                discount_amount = 0
                final_amount = base_amount

        except Promotion.DoesNotExist:
            messages.warning(
                request, f'Mã khuyến mãi "{booking.promotion_code}" không còn hợp lệ'
            )
            booking.promotion_code = None
            booking.promotion_discount = 0
            booking.total_amount = base_amount
            booking.save()

    # ================== Render ==================
    context = {
        "booking": booking,
        "showtime": showtime,
        "seats": seats,
        "base_amount": base_amount,
        "discount_amount": discount_amount,
        "final_amount": final_amount,
        "promotion": promotion,
    }
    return render(request, "booking/confirm.html", context)

@login_required
@user_passes_test(is_admin)
def dashboard_booking_detail(request, booking_id):
    booking = get_object_or_404(Booking, id=booking_id)
    tickets = Ticket.objects.filter(booking=booking)
    context = {
        'booking': booking,
        'tickets': tickets,
    }
    return render(request, 'dashboard/bookings/detail.html', context)

@login_required
@user_passes_test(is_admin)
def dashboard_booking_confirm(request, booking_id):
    booking = get_object_or_404(Booking, id=booking_id)
    booking.status = 'confirmed'
    booking.save()
    messages.success(request, f'Đã xác nhận đơn hàng #{booking.id}')
    return redirect('ticketing:dashboard_bookings')

@login_required
@user_passes_test(is_admin)
def dashboard_booking_cancel(request, booking_id):
    booking = get_object_or_404(Booking, id=booking_id)

    # KHÔI PHỤC TRẠNG THÁI GHẾ TRƯỚC KHI HỦY ĐƠN
    seats = booking.seats.all()
    for seat in seats:
        seat.is_active = True  # Đặt lại trạng thái ghế về có thể đặt
        seat.save()

    # Cập nhật trạng thái đơn hàng
    booking.status = 'cancelled'
    booking.save()

    messages.success(request, f'Đã hủy đơn hàng #{booking.id} và khôi phục ghế')
    return redirect('ticketing:dashboard_bookings')

@login_required
@user_passes_test(is_admin)
def dashboard_movies(request):
    movies = Movie.objects.all().order_by('-release_date')

    # Lấy dữ liệu filter từ query string
    search = request.GET.get("search", "")
    status = request.GET.get("status", "")

    # Lọc theo tên
    if search:
        movies = movies.filter(title__icontains=search)

    # Lọc theo trạng thái
    if status:
        movies = movies.filter(status=status)

    # Phân trang
    paginator = Paginator(movies, 10)  # 10 items per page
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        "movies": page_obj,
        "page_obj": page_obj,
        "is_paginated": page_obj.has_other_pages(),
        "current_search": search,
        "current_status": status,
    }
    return render(request, "dashboard/movies/list.html", context)
@login_required
@user_passes_test(is_admin)
def dashboard_movie_delete(request, movie_id):
    movie = get_object_or_404(Movie, id=movie_id)
    movie_title = movie.title

    # Kiểm tra xem phim có liên quan đến các showtime không
    has_showtimes = Showtime.objects.filter(movie=movie).exists()
    has_bookings = Booking.objects.filter(showtime__movie=movie).exists()

    if has_showtimes or has_bookings:
        messages.error(request, f'Không thể xóa phim "{movie_title}" vì phim đã có suất chiếu hoặc đơn đặt.')
        return redirect('ticketing:dashboard_movies')

    # Xóa các liên kết genre trước
    movie.genres.clear()

    # Xóa phim
    movie.delete()

    messages.success(request, f'Đã xóa phim "{movie_title}" thành công!')
    return redirect('ticketing:dashboard_movies')


from django.shortcuts import redirect, get_object_or_404
@login_required
def process_payment(request, booking_id):
    """
    Xử lý chuyển hướng đến phương thức thanh toán được chọn
    """
    booking = get_object_or_404(Booking, id=booking_id, user=request.user)

    if request.method == 'POST':
        payment_method = request.POST.get('payment_method')

        if payment_method == 'vietqr':
            return redirect('ticketing:vietqr_payment', booking_id=booking_id)
        elif payment_method == 'vnpay_qr':
            return redirect('ticketing:vnpay_qr_payment', booking_id=booking_id)
        elif payment_method == 'vnpay':
            return redirect('ticketing:vnpay_payment', booking_id=booking_id)
        elif payment_method == 'momo':
            return redirect('ticketing:momo_payment', booking_id=booking_id)
        elif payment_method == 'credit_card':
            return redirect('ticketing:credit_card_payment', booking_id=booking_id)
        elif payment_method == 'debit_card':
            return redirect('ticketing:debit_card_payment', booking_id=booking_id)
        elif payment_method == 'cash':
            # Xử lý thanh toán tiền mặt
            booking.payment_status = 'pending'  # Chờ thanh toán tại quầy
            booking.status = 'confirmed'
            booking.save()
            return redirect('ticketing:booking_success', booking_id=booking_id)
        else:
            # Nếu không có phương thức nào được chọn
            messages.error(request, 'Vui lòng chọn phương thức thanh toán')
            return redirect('ticketing:booking_confirm', booking_id=booking_id)

    # Nếu không phải POST request, quay lại trang xác nhận
    return redirect('ticketing:booking_confirm', booking_id=booking_id)
from django.http import HttpResponse
from django.conf import settings
from .utils import build_vnpay_url, get_client_ip

from django.shortcuts import get_object_or_404, redirect
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required

from .models import Booking
from .utils import build_vnpay_url, get_client_ip, verify_vnpay_response


@login_required

def vnpay_qr_payment(request, booking_id):
    """
    Tạo URL thanh toán VNPay QR và redirect sang cổng VNPay
    """
    booking = get_object_or_404(Booking, id=booking_id, user=request.user)
    ipaddr = get_client_ip(request)

    # Tạo link sang sandbox VNPay
    vnpay_url = build_vnpay_url(booking.id, booking.total_amount, ipaddr)

    # Debug: in URL ra terminal
    print(">>> VNPay URL:", vnpay_url)

    return redirect(vnpay_url)

def vnpay_return(request):
    """
    Trang callback khi người dùng hoàn tất/thất bại thanh toán
    """
    input_data = request.GET.dict()
    if verify_vnpay_response(input_data, settings.VNPAY_HASH_SECRET):
        booking_id = input_data.get("vnp_TxnRef")
        response_code = input_data.get("vnp_ResponseCode")

        booking = get_object_or_404(Booking, id=booking_id)
        if response_code == "00":  # Thanh toán thành công
            booking.payment_status = "paid"
            booking.status = "confirmed"
            booking.save()
            return redirect("ticketing:booking_success", booking_id=booking.id)
        else:  # Thanh toán thất bại
            booking.payment_status = "failed"
            booking.save()
            return redirect("ticketing:booking_failed", booking_id=booking.id)
    else:
        return JsonResponse({"RspCode": "97", "Message": "Invalid checksum"})


def vnpay_ipn(request):
    """
    IPN: VNPay gọi server-to-server để xác nhận thanh toán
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

# Thêm vào ticketing/views.py
@login_required
def debit_card_payment(request, booking_id):
    """Demo thanh toán thẻ ghi nợ"""
    booking = get_object_or_404(Booking, id=booking_id, user=request.user)
    booking.payment_status = 'completed'
    booking.status = 'confirmed'
    booking.save()
    return redirect('ticketing:booking_success', booking_id=booking_id)

@login_required
def credit_card_payment(request, booking_id):
    """Demo thanh toán thẻ tín dụng"""
    booking = get_object_or_404(Booking, id=booking_id, user=request.user)
    booking.payment_status = 'completed'
    booking.status = 'confirmed'
    booking.save()
    return redirect('ticketing:booking_success', booking_id=booking_id)

@login_required
def momo_payment(request, booking_id):
    """Demo thanh toán MoMo"""
    booking = get_object_or_404(Booking, id=booking_id, user=request.user)
    booking.payment_status = 'completed'
    booking.status = 'confirmed'
    booking.save()
    return redirect('ticketing:booking_success', booking_id=booking_id)

@login_required
def vnpay_payment(request, booking_id):
    """Demo thanh toán VNPay thông thường"""
    booking = get_object_or_404(Booking, id=booking_id, user=request.user)
    booking.payment_status = 'completed'
    booking.status = 'confirmed'
    booking.save()
    return redirect('ticketing:booking_success', booking_id=booking_id)


def promotion_detail(request, promotion_id):
    promotion = get_object_or_404(Promotion, id=promotion_id, is_active=True)

    # Lấy các khuyến mãi liên quan (cùng loại discount)
    related_promotions = Promotion.objects.filter(
        discount_type=promotion.discount_type,
        is_active=True,
        start_date__lte=timezone.now().date(),
        end_date__gte=timezone.now().date()
    ).exclude(id=promotion.id).order_by('-created_at')[:3]

    context = {
        'promotion': promotion,
        'related_promotions': related_promotions,
    }
    return render(request, 'promotions/detail.html', context)
from django.http import JsonResponse
from .services.chatbot import chatbot_reply
import json
import unicodedata
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
import google.generativeai as genai
from django.conf import settings
from .models import Movie, Showtime, Cinema
from django.db.models import Q, Max

# Cấu hình Gemini
genai.configure(api_key=settings.GEMINI_API_KEY)#Cho phép backend gọi model AI của Google
# Hàm bỏ dấu tiếng Việt để so khớp dễ hơn
def normalize_text(text):
    text = text.lower()
    text = unicodedata.normalize('NFD', text)
    text = ''.join([c for c in text if unicodedata.category(c) != 'Mn'])
    return text

def detect_movie_in_message(user_message):
    """Tìm phim trong DB có trong câu hỏi của user"""
    normalized_message = normalize_text(user_message)
    for title in Movie.objects.values_list("title", flat=True):#Duyệt toàn bộ tiêu đề phim trong DB
        if normalize_text(title) in normalized_message:
            return Movie.objects.filter(title=title).first()#Nếu tên phim xuất hiện trong câu hỏi → trả về phim đó
    return None

def detect_cinema_in_message(user_message):
    """Tìm rạp chiếu có trong câu hỏi"""
    normalized_message = normalize_text(user_message)
    for cinema in Cinema.objects.all():
        if normalize_text(cinema.name) in normalized_message or normalize_text(cinema.city) in normalized_message:
            return cinema
    return None
def get_movies_by_status(status_type):
    """
    Trả về danh sách các phim dựa trên trạng thái (showing, coming_soon).
    """
    if status_type == 'showing':
        movies = Movie.objects.filter(
            status='showing',#Lấy phim theo trạng thái
            release_date__lte=timezone.now().date()#Sắp xếp theo ngày phát hành
        ).order_by('-release_date')[:5] # Lấy top 5 phim đang chiếu
        return movies, "đang chiếu"
    elif status_type == 'coming_soon':
        movies = Movie.objects.filter(
            status='coming_soon',
            release_date__gt=timezone.now().date()
        ).order_by('release_date')[:5] # Lấy top 5 phim sắp chiếu
        return movies, "sắp chiếu"
    return [], ""

def get_showtimes_for_movie(movie):
    """
    Trả về các suất chiếu sắp tới cho một phim cụ thể.
    """
    showtimes = Showtime.objects.filter(
        movie=movie,
        start_time__gte=timezone.now()
    ).order_by('start_time')[:5] # Lấy 5 suất chiếu gần nhất
    return showtimes

def get_showtimes_for_cinema(cinema):
    """
    Trả về các suất chiếu sắp tới cho một rạp cụ thể.
    """
    showtimes = Showtime.objects.filter(
        theater__cinema=cinema,
        start_time__gte=timezone.now()
    ).order_by('start_time')[:5] # Lấy 5 suất chiếu gần nhất
    return showtimes

def get_active_promotions():
    """
    Trả về danh sách các khuyến mãi đang hoạt động.
    """
    promotions = Promotion.objects.filter(
        is_active=True,
        start_date__lte=timezone.now().date(),
        end_date__gte=timezone.now().date()
    ).order_by('-created_at')[:3] # Lấy 3 khuyến mãi mới nhất
    return promotions

def get_latest_news():
    """
    Trả về danh sách tin tức mới nhất.
    """
    news = Article.objects.filter(
        is_published=True,
        published_at__lte=timezone.now()
    ).order_by('-published_at')[:3] # Lấy 3 tin tức mới nhất
    return news

@csrf_exempt
def chatbot_api(request, link_to_article_detail=None):
    if request.method != "POST":
        return JsonResponse({"reply": "Phương thức không hợp lệ. Vui lòng dùng POST."})

    try:
        data = json.loads(request.body)
        user_message = data.get("message", "").strip()#Tin nhắn được gửi từ giao diện chat Nếu rỗng → yêu cầu nhập lại
        normalized_message = normalize_text(user_message)#chuẩn hóa nội dung

        if not user_message:
            return JsonResponse({"reply": "Dạ, anh/chị vui lòng nhập nội dung để tôi có thể hỗ trợ."})

        # --- Hỏi về top phim đánh giá cao ---
        if any(keyword in normalized_message for keyword in
               ["top phim hay", "danh sách phim hay", "phim đánh giá cao", "top rating",
                "top 3 phim hay", "3 phim hay nhất", "danh sach phim hay", "top phim"]):

            # Lấy top 3 phim có rating cao nhất (bao gồm cả phim sắp chiếu)
            top_movies = Movie.objects.filter(
                Q(status='showing') | Q(status='coming_soon'),
                rating__gt=0
            ).order_by('-rating')[:3]

            # Nếu không có phim có rating > 0, lấy 3 phim đang chiếu đầu tiên
            if not top_movies:
                top_movies = Movie.objects.filter(status='showing')[:3]

            if top_movies:
                reply = "Dạ, đây là top 3 phim có đánh giá cao nhất hiện tại: 🎬\n\n"

                for i, movie in enumerate(top_movies, 1):
                    status_display = "đang chiếu" if movie.status == 'showing' else "sắp chiếu"
                    reply += (
                        f"{i}. **{movie.title}** - {movie.rating}/10 ⭐ ({status_display})\n"
                        f"   🎬 Đạo diễn: {movie.director or 'Chưa cập nhật'}\n"
                        f"   ⏳ Thời lượng: {movie.duration} phút\n\n"
                    )

                reply += "Anh/chị quan tâm đến phim nào để em hỗ trợ thêm thông tin ạ? 😊"
            else:
                reply = "Dạ, hiện tại chưa có thông tin về các phim trong hệ thống. Anh/chị vui lòng quay lại sau nhé! 🙏"

            return JsonResponse({"reply": reply})

        # --- Detect phim trong DB ---
        movie = detect_movie_in_message(user_message)
        if movie:
            # Nếu hỏi giá vé
            if any(keyword in normalized_message for keyword in
                   ["gia", "bao nhieu", "vé", "ve", "giá", "bao nhiêu", "tien", "tiền"]):
                showtime = Showtime.objects.filter(movie=movie).first()
                if showtime:
                    return JsonResponse({
                        "reply": f"Dạ, giá vé cho phim **{movie.title}** hiện tại là **{showtime.price:,.0f}₫/vé**. "
                                 "Anh/chị có muốn tôi hỗ trợ đặt vé không ạ? 😊"
                    })
                else:
                    return JsonResponse({
                        "reply": f"Dạ, rất tiếc phim **{movie.title}** hiện chưa có lịch chiếu để cung cấp giá vé ạ. 🙏"
                    })

            # Nếu hỏi thông tin chung
            status_display = "đang chiếu" if movie.status == 'showing' else "sắp chiếu"
            reply = (
                f"Dạ, em xin gửi đến anh/chị thông tin về phim **{movie.title}** ({status_display}):\n\n"
                f"🎬 Đạo diễn: {movie.director or 'Chưa cập nhật'}\n"
                f"👥 Diễn viên: {movie.cast or 'Chưa cập nhật'}\n"
                f"⏳ Thời lượng: {movie.duration} phút\n"
                f"📅 Ngày khởi chiếu: {movie.release_date}\n"
                f"⭐ Đánh giá: {movie.rating}/10\n\n"
                f"📖 Tóm tắt: {movie.description or 'Chưa có mô tả'}\n\n"
            )

            # Thêm thông tin về showtime nếu có
            showtime = Showtime.objects.filter(movie=movie).first()
            if showtime:
                reply += f"💵 Giá vé: **{showtime.price:,.0f}₫/vé**\n\n"

            reply += "Anh/chị có muốn tôi cung cấp thêm thông tin về lịch chiếu hoặc đặt vé không ạ? 😊"

            return JsonResponse({"reply": reply})
        if any(keyword in normalized_message for keyword in
               ["phim dang chieu", "cac phim dang chieu", "lich chieu hom nay"]):
            movies, status_display = get_movies_by_status('showing')
            if movies:
                reply = f"Dạ, đây là một số phim **{status_display}** hiện tại:\n\n"
                for i, movie in enumerate(movies, 1):
                    reply += f"{i}. **{movie.title}** ({movie.rating}/10 ⭐) - {movie.duration} phút\n"
                reply += "\nAnh/chị muốn biết thêm về phim nào ạ? Hoặc truy cập [Trang phim]({link_to_movie_list_showing}) để xem đầy đủ."  # Placeholder for actual URL
            else:
                reply = "Dạ, hiện tại chưa có phim nào đang chiếu. Vui lòng quay lại sau nhé! 🙏"
            return JsonResponse({"reply": reply})

            # --- Hỏi về phim sắp chiếu ---
        if any(keyword in normalized_message for keyword in ["phim sap chieu", "sap co phim gi"]):
            movies, status_display = get_movies_by_status('coming_soon')
            if movies:
                reply = f"Dạ, đây là một số phim **{status_display}**:\n\n"
                for i, movie in enumerate(movies, 1):
                    reply += f"{i}. **{movie.title}** (Khởi chiếu: {movie.release_date.strftime('%d/%m')}) - {movie.duration} phút\n"
                reply += "\nAnh/chị muốn biết thêm về phim nào ạ? Hoặc truy cập [Trang phim]({link_to_movie_list_coming_soon}) để xem đầy đủ."  # Placeholder for actual URL
            else:
                reply = "Dạ, hiện tại chưa có thông tin phim sắp chiếu. Vui lòng quay lại sau nhé! 🙏"
            return JsonResponse({"reply": reply})
        if any(keyword in normalized_message for keyword in ["khuyen mai", "uu dai", "co khuyen mai gi"]):
            promotions = get_active_promotions()
            if promotions:
                reply = "Dạ, em có một số chương trình khuyến mãi đang áp dụng:\n\n"
                for i, promo in enumerate(promotions, 1):
                    reply += f"{i}. **{promo.title}**\n"
                    reply += f"   🗓️ Áp dụng từ {promo.start_date.strftime('%d/%m')} đến {promo.end_date.strftime('%d/%m')}\n"
                    if promo.code:
                        reply += f"   🏷️ Mã: `{promo.code}`\n"
                    reply += "\n"
                reply += "Anh/chị truy cập [Trang khuyến mãi]({link_to_promotions}) để xem chi tiết và các chương trình khác nhé! 😊"  # Placeholder for actual URL
            else:
                reply = "Dạ, hiện tại chưa có chương trình khuyến mãi nào đang hoạt động. Anh/chị vui lòng theo dõi thêm nhé! 🙏"
            return JsonResponse({"reply": reply})

        # --- Detect rạp chiếu trong DB ---
        cinema = detect_cinema_in_message(user_message)
        if cinema:
            amenities = ", ".join(cinema.amenities) if cinema.amenities else "Chưa cập nhật"
            reply = (
                f"Dạ, em xin gửi thông tin về rạp **{cinema.name}**:\n\n"
                f"📍 Địa chỉ: {cinema.address}, {cinema.city}\n"
                f"📞 Điện thoại: {cinema.phone or 'Chưa cập nhật'}\n"
                f"🗺️ Bản đồ: {cinema.map_url or 'Chưa có link bản đồ'}\n"
                f"✨ Tiện ích: {amenities}\n\n"
                "Anh/chị có muốn em kiểm tra lịch chiếu tại rạp này không ạ? 🎥"
            )
            return JsonResponse({"reply": reply})
        
        # --- Nếu không tìm thấy phim hoặc rạp, fallback Gemini ---
        model = genai.GenerativeModel("gemini-1.5-flash")
        response = model.generate_content(user_message)
        reply = response.text if response and response.text else "Xin lỗi, tôi chưa hiểu ý anh/chị."
        return JsonResponse({"reply": reply})

    except Exception as e:
        return JsonResponse({"reply": f"Lỗi chatbot: {str(e)}"})

# test chức năng gợi ý phim
from django.http import JsonResponse
from .services.recommender import (
    get_similar_movies_content,
    get_similar_movies_collaborative,
    get_recommendations
)

def recommendation_test(request, movie_id):
    movie = get_object_or_404(Movie, id=movie_id)

    # Nếu user login thì test cả collaborative
    user = request.user if request.user.is_authenticated else None

    results = {}

    # Content-Based
    content_movies = get_similar_movies_content(movie.id, top_n=5)
    results["content_based"] = [m.title for m in content_movies]

    # Collaborative
    if user:
        collab_movies = get_similar_movies_collaborative(user, top_n=5)
        results["collaborative"] = [m.title for m in collab_movies]
    else:
        results["collaborative"] = []

    # Hybrid
    hybrid_movies = get_recommendations(user=user, movie=movie, top_n=5)
    results["hybrid"] = [m.title for m in hybrid_movies]

    return JsonResponse(results)
from django.core.mail import send_mail
from django.conf import settings
from django.http import HttpResponse

def send_test_email(request):
    subject = "Test Email từ Django"
    message = "Xin chào! Đây là email test gửi từ hệ thống Django của bạn."
    from_email = settings.DEFAULT_FROM_EMAIL
    recipient_list = ["nguyenvietnam250904@gmail.com"]  # 📩 địa chỉ nhận (có thể đặt chính Gmail của bạn)

    try:
        send_mail(subject, message, from_email, recipient_list, fail_silently=False)
        return HttpResponse("✅ Email test đã được gửi thành công!")
    except Exception as e:
        return HttpResponse(f"❌ Lỗi khi gửi email: {e}")

from django.shortcuts import render

def music_player(request):
    """View cho iframe chứa nhạc nền"""
    return render(request, 'music_player.html')

# Thêm import
from django.core.paginator import Paginator
from django.db.models import Q
@login_required
@user_passes_test(is_admin)
def dashboard_showtimes(request):
    # Lấy tất cả phim và rạp cho dropdown
    movies = Movie.objects.all()
    cinemas = Cinema.objects.all()

    # Lấy tham số lọc từ URL
    movie_id = request.GET.get('movie')
    cinema_id = request.GET.get('cinema')
    date_str = request.GET.get('date')

    # Lọc showtimes
    showtimes = Showtime.objects.select_related('movie', 'theater__cinema').all()

    # Áp dụng bộ lọc
    if movie_id:
        showtimes = showtimes.filter(movie_id=movie_id)

    if cinema_id:
        showtimes = showtimes.filter(theater__cinema_id=cinema_id)

    if date_str:
        try:
            date_obj = datetime.strptime(date_str, '%Y-%m-%d').date()
            showtimes = showtimes.filter(start_time__date=date_obj)
        except ValueError:
            pass

    # Sắp xếp theo thời gian
    showtimes = showtimes.order_by('-start_time')

    # Phân trang
    paginator = Paginator(showtimes, 10)  # 10 items per page
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    # Lấy thông tin cho hiển thị kết quả lọc
    selected_movie = None
    selected_cinema = None

    if movie_id:
        try:
            selected_movie = Movie.objects.get(id=movie_id)
        except Movie.DoesNotExist:
            pass

    if cinema_id:
        try:
            selected_cinema = Cinema.objects.get(id=cinema_id)
        except Cinema.DoesNotExist:
            pass

    context = {
        'showtimes': page_obj,
        'movies': movies,
        'cinemas': cinemas,
        'selected_movie': selected_movie,
        'selected_cinema': selected_cinema,
        'page_obj': page_obj,
        'is_paginated': page_obj.has_other_pages(),
    }

    return render(request, 'dashboard/showtimes/list.html', context)
from django.contrib.auth.decorators import login_required, user_passes_test
from django.shortcuts import render
from .models import Booking

@login_required
@user_passes_test(is_admin)
def dashboard_bookings(request):
    bookings = Booking.objects.select_related('user', 'showtime', 'showtime__movie', 'showtime__theater', 'showtime__theater__cinema').all().order_by('-booking_time')

    # Lấy dữ liệu filter từ GET
    booking_id = request.GET.get("booking_id", "")
    status = request.GET.get("status", "")
    payment_status = request.GET.get("payment_status", "")
    user_name = request.GET.get("user", "")
    date = request.GET.get("date", "")

    # Lọc theo Mã đơn
    if booking_id:
        if booking_id.isdigit():
            bookings = bookings.filter(id=int(booking_id))
        else:
            bookings = bookings.none()

    # Lọc theo trạng thái đơn
    if status:
        bookings = bookings.filter(status=status)

    # Lọc theo trạng thái thanh toán
    if payment_status:
        bookings = bookings.filter(payment_status=payment_status)

    # Lọc theo người đặt
    if user_name:
        bookings = bookings.filter(user__username__icontains=user_name)

    # Lọc theo ngày chiếu
    if date:
        bookings = bookings.filter(showtime__start_time__date=date)

    # Pagination (nếu muốn)
    from django.core.paginator import Paginator
    paginator = Paginator(bookings, 10)  # 10 đơn / trang
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        "bookings": page_obj,
        "page_obj": page_obj,
        "is_paginated": page_obj.has_other_pages(),
        "current_booking_id": booking_id,
        "current_status": status,
        "current_payment_status": payment_status,
        "current_user": user_name,
        "current_date": date,
    }

    return render(request, "dashboard/bookings/list.html", context)



from django.db.models import Q
from django.utils import timezone
from .models import Showtime, Movie, Theater, Cinema
from .forms import ShowtimeForm
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect
from .forms import ShowtimeForm
from .models import Movie, Cinema, Theater


@login_required
@user_passes_test(is_admin)
def dashboard_showtime_add(request):
    # Lấy tham số từ URL
    cinema_id = request.GET.get('cinema')
    theater_id = request.GET.get('theater')

    initial_data = {}

    if cinema_id:
        initial_data['cinema'] = cinema_id
    if theater_id:
        initial_data['theater'] = theater_id

    if request.method == "POST":
        print(f"POST data: {request.POST}")  # Debug
        form = ShowtimeForm(request.POST)
        print(f"Form is valid: {form.is_valid()}")  # Debug

        if form.is_valid():
            print("Form is valid, saving...")  # Debug
            try:
                # LƯU Ý: Không dùng form.save() trực tiếp vì form có field cinema không thuộc model
                showtime = form.save(commit=False)

                # Xử lý thời gian (đã có trong form)
                show_date = form.cleaned_data.get('show_date')
                start_time_only = form.cleaned_data.get('start_time_only')

                if show_date and start_time_only:
                    showtime.start_time = datetime.combine(show_date, start_time_only)

                    if showtime.movie and showtime.movie.duration:
                        showtime.end_time = showtime.start_time + timedelta(
                            minutes=showtime.movie.duration
                        )
                    else:
                        showtime.end_time = showtime.start_time + timedelta(hours=2)

                # Set available_seats
                if showtime.theater:
                    showtime.available_seats = showtime.theater.total_seats

                showtime.save()
                print(f"Showtime saved with ID: {showtime.id}")  # Debug

                messages.success(request, f'Đã thêm suất chiếu cho "{showtime.movie.title}" thành công!')

                # Xử lý các nút submit khác nhau
                if '_addanother' in request.POST:
                    # Giữ lại cinema và theater nếu có từ URL
                    redirect_url = reverse('ticketing:dashboard_showtime_add')
                    if cinema_id and theater_id:
                        redirect_url += f'?cinema={cinema_id}&theater={theater_id}'
                    return redirect(redirect_url)
                elif '_continue' in request.POST:
                    return redirect('ticketing:dashboard_showtime_edit', pk=showtime.pk)
                else:
                    return redirect("ticketing:dashboard_showtimes")

            except Exception as e:
                print(f"Error saving showtime: {e}")  # Debug
                messages.error(request, f'Có lỗi xảy ra khi thêm suất chiếu: {str(e)}')
        else:
            print(f"Form errors: {form.errors}")  # Debug
            # Hiển thị lỗi chi tiết
            for field, errors in form.errors.items():
                for error in errors:
                    messages.error(request, f'{field}: {error}')
    else:
        form = ShowtimeForm(initial=initial_data)

    # Lấy thông tin để hiển thị
    selected_cinema = None
    selected_theater = None

    if cinema_id:
        try:
            selected_cinema = Cinema.objects.get(id=cinema_id)
        except Cinema.DoesNotExist:
            pass

    if theater_id:
        try:
            selected_theater = Theater.objects.get(id=theater_id)
        except Theater.DoesNotExist:
            pass

    context = {
        "form": form,
        "movies": Movie.objects.filter(status__in=["showing", "coming_soon"]),
        "cinemas": Cinema.objects.all(),
        "selected_cinema": selected_cinema,
        "selected_theater": selected_theater,
    }
    return render(request, "dashboard/showtimes/add.html", context)
@login_required

def dashboard_showtime_edit(request, pk):
    showtime = get_object_or_404(Showtime, pk=pk)

    if request.method == 'POST':
        form = ShowtimeForm(request.POST, instance=showtime)
        if form.is_valid():
            form.save()
            messages.success(request, f'Đã cập nhật suất chiếu thành công!')
            return redirect('ticketing:dashboard_showtime_list')
    else:
        # Khởi tạo form với dữ liệu hiện tại
        initial_data = {
            'show_date': showtime.start_time.date(),
            'start_time_only': showtime.start_time.time().strftime('%H:%M'),  # ĐỊNH DẠNG CHUẨN
        }
        form = ShowtimeForm(instance=showtime, initial=initial_data)

    context = {
        'form': form,
        'showtime': showtime,
    }
    return render(request, 'dashboard/showtimes/edit.html', context)

@login_required
def dashboard_showtime_delete(request, pk):
    showtime = get_object_or_404(Showtime, pk=pk)

    if request.method == 'POST':
        movie_title = showtime.movie.title
        showtime.delete()
        messages.success(request, f'Đã xóa suất chiếu cho "{movie_title}" thành công!')
        return redirect('ticketing:dashboard_showtime_list')

    context = {
        'showtime': showtime,
    }
    return render(request, 'dashboard/showtimes/delete.html', context)


# API để lấy thông tin phòng chiếu theo rạp
@login_required
def get_theaters_by_cinema(request, cinema_id):
    try:
        theaters = Theater.objects.filter(cinema_id=cinema_id).values('id', 'name', 'total_seats')
        return JsonResponse({'theaters': list(theaters)})
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=400)


# API kiểm tra xung đột
@login_required
def check_showtime_conflict(request):
    try:
        theater_id = request.GET.get('theater')
        date_str = request.GET.get('date')
        time_str = request.GET.get('time')
        movie_id = request.GET.get('movie')

        if not all([theater_id, date_str, time_str, movie_id]):
            return JsonResponse({'has_conflict': False})

        # Chuyển đổi thành datetime
        start_datetime = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M")
        movie = Movie.objects.get(id=movie_id)
        end_datetime = start_datetime + timedelta(minutes=movie.duration)

        # Kiểm tra xung đột
        conflicts = Showtime.objects.filter(
            theater_id=theater_id,
            start_time__date=date_str
        ).exclude(movie_id=movie_id)

        has_conflict = False
        conflict_info = []

        for showtime in conflicts:
            if (start_datetime < showtime.end_time and
                    end_datetime > showtime.start_time):
                has_conflict = True
                conflict_info.append({
                    'movie': showtime.movie.title,
                    'start': showtime.start_time.strftime('%H:%M'),
                    'end': showtime.end_time.strftime('%H:%M')
                })

        return JsonResponse({
            'has_conflict': has_conflict,
            'conflicts': conflict_info
        })

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=400)

from django.shortcuts import render, get_object_or_404, redirect
from django.contrib import messages
from .models import Showtime

from django.shortcuts import render, get_object_or_404, redirect
from .models import Cinema
from .forms import CinemaForm

def dashboard_cinema_list(request):
    cinemas = Cinema.objects.all()

    # Lấy danh sách city duy nhất cho bộ lọc
    cities = Cinema.objects.values_list("city", flat=True).distinct()

    city_filter = request.GET.get("city")
    if city_filter:
        cinemas = cinemas.filter(city=city_filter)

    return render(request, "dashboard/cinemas/list.html", {
        "cinemas": cinemas,
        "cities": cities,
    })


def dashboard_cinema_add(request):
    if request.method == "POST":
        form = CinemaForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect("ticketing:dashboard_cinema_list")
    else:
        form = CinemaForm()
    return render(request, "dashboard/cinemas/add.html", {"form": form})


def dashboard_cinema_edit(request, pk):
    cinema = get_object_or_404(Cinema, pk=pk)
    if request.method == "POST":
        form = CinemaForm(request.POST, instance=cinema)
        if form.is_valid():
            form.save()
            return redirect("ticketing:dashboard_cinema_list")
    else:
        form = CinemaForm(instance=cinema)
    return render(request, "dashboard/cinemas/edit.html", {"form": form, "cinema": cinema})


def dashboard_cinema_delete(request, pk):
    cinema = get_object_or_404(Cinema, pk=pk)
    cinema.delete()
    return redirect("ticketing:dashboard_cinema_list")


# views.py
def dashboard_cinema_detail(request, pk):
    cinema = get_object_or_404(Cinema, pk=pk)
    theaters = Theater.objects.filter(cinema=cinema)

    # Thống kê
    theater_count = theaters.count()
    total_seats = theaters.aggregate(total=Sum('total_seats'))['total'] or 0

    # Số suất chiếu hôm nay
    today = timezone.now().date()
    showtime_count = Showtime.objects.filter(
        theater__cinema=cinema,
        start_time__date=today
    ).count()

    # Số vé đã đặt hôm nay
    booking_count = Booking.objects.filter(
        showtime__theater__cinema=cinema,
        booking_time__date=today,
        status__in=['confirmed', 'pending']
    ).count()

    # Thêm số suất chiếu hôm nay cho từng phòng
    for theater in theaters:
        theater.today_showtimes = Showtime.objects.filter(
            theater=theater,
            start_time__date=today
        ).count()

    context = {
        'cinema': cinema,
        'theaters': theaters,
        'theater_count': theater_count,
        'total_seats': total_seats,
        'showtime_count': showtime_count,
        'booking_count': booking_count,
    }
    return render(request, 'dashboard/cinemas/detail.html', context)
@login_required
@user_passes_test(is_admin)
def dashboard_showtime_edit(request, pk):
    showtime = get_object_or_404(Showtime, pk=pk)

    if request.method == "POST":
        form = ShowtimeForm(request.POST, instance=showtime)
        if form.is_valid():
            form.save()
            messages.success(request, "Cập nhật suất chiếu thành công!")
            return redirect("ticketing:dashboard_showtime_list")
    else:
        form = ShowtimeForm(instance=showtime)

    return render(request, "dashboard/showtimes/edit.html", {
        "form": form,
        "showtime": showtime
    })


from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.db.models import Sum, Count
from django.utils import timezone
from .models import Cinema, Theater, Showtime, Booking
from .forms import TheaterForm

from django.db import transaction
import json

@login_required
def dashboard_theater_add(request, cinema_id):
    cinema = get_object_or_404(Cinema, id=cinema_id)

    if request.method == "POST":
        form = TheaterForm(request.POST)
        if form.is_valid():
            try:
                with transaction.atomic():
                    theater = form.save(commit=False)
                    theater.cinema = cinema
                    theater.save()

                    # Tạo ghế từ JSON layout nếu có
                    seat_layout = form.cleaned_data.get('seat_layout')
                    seats_created = 0

                    if seat_layout:
                        try:
                            if isinstance(seat_layout, str) and seat_layout.strip() == "":
                                layout_data = None
                            else:
                                if isinstance(seat_layout, str):
                                    layout_data = json.loads(seat_layout)
                                else:
                                    layout_data = seat_layout

                            if layout_data:
                                seats_created = create_seats_from_layout(theater, layout_data)

                                if seats_created > 0:
                                    messages.info(request, f'Đã tự động tạo {seats_created} ghế từ layout.')
                                else:
                                    messages.info(request, 'Phòng chiếu đã được tạo nhưng layout không chứa ghế nào.')

                        except json.JSONDecodeError:
                            messages.warning(request, 'Layout ghế không hợp lệ. Phòng chiếu đã được tạo nhưng cần thiết lập ghế thủ công.')
                        except Exception as e:
                            messages.warning(request, f'Lỗi khi tạo ghế tự động: {str(e)}. Phòng chiếu đã được tạo nhưng cần thiết lập ghế thủ công.')
                    else:
                        messages.info(request, 'Phòng chiếu đã được tạo. Vui lòng thêm ghế thủ công.')

                    messages.success(request, f'Đã thêm phòng chiếu "{theater.name}" thành công!')

                    # SỬA DÒNG NÀY: sử dụng 'pk' thay vì 'cinema_id'
                    return redirect('ticketing:dashboard_cinema_detail', pk=cinema.id)

            except Exception as e:
                messages.error(request, f'Có lỗi xảy ra: {str(e)}')
    else:
        form = TheaterForm()

    context = {
        'form': form,
        'cinema': cinema,
    }
    return render(request, 'dashboard/theaters/add.html', context)


def create_seats_from_layout(theater, layout_data):
    """Tạo các bản ghi ghế từ JSON layout, trả về số ghế đã tạo"""
    from .models import Seat

    seats_to_create = []

    # Kiểm tra và parse layout_data nếu cần
    if isinstance(layout_data, str):
        try:
            layout_data = json.loads(layout_data)
        except json.JSONDecodeError:
            return 0

    # Tiếp tục xử lý với layout_data (đã là dictionary)
    for row_data in layout_data.get('rows', []):
        row_label = row_data.get('row_label', '')

        for seat_data in row_data.get('seats', []):
            seat_number = seat_data.get('number')
            seat_type = seat_data.get('type', 'standard')

            # Tạo đối tượng Seat - CHỈ với các trường có trong model
            seat = Seat(
                theater=theater,
                seat_row=row_label,
                seat_number=seat_number,
                seat_type=seat_type,
            )
            seats_to_create.append(seat)

    # Tạo hàng loạt để tối ưu performance
    if seats_to_create:
        Seat.objects.bulk_create(seats_to_create)
        return len(seats_to_create)

    return 0


import json
from django.shortcuts import get_object_or_404, redirect, render

def dashboard_cinema_edit(request, pk):
    cinema = get_object_or_404(Cinema, pk=pk)

    if request.method == 'POST':
        post = request.POST.copy()                        # mutable copy
        amenities_list = request.POST.getlist('amenities')  # lấy tất cả checkbox checked
        # chuyển thành JSON string (hoặc bạn cũng có thể chuyển thành python list tùy ModelForm)
        post['amenities'] = json.dumps(amenities_list)

        form = CinemaForm(post, instance=cinema)
        if form.is_valid():
            form.save()
            return redirect('ticketing:dashboard_cinema_detail', pk=cinema.id)
    else:
        form = CinemaForm(instance=cinema)

    return render(request, 'dashboard/cinemas/edit.html', {'form': form, 'cinema': cinema})


@login_required
def dashboard_theater_delete(request, pk):
    """
    Xóa phòng chiếu - tương ứng với template delete.html
    """
    theater = get_object_or_404(Theater, pk=pk)
    cinema_id = theater.cinema.id

    if request.method == 'POST':
        try:
            # Kiểm tra xem có suất chiếu nào đang sử dụng phòng này không
            showtimes_count = Showtime.objects.filter(theater=theater).count()

            if showtimes_count > 0:
                messages.error(
                    request,
                    f'Không thể xóa phòng "{theater.name}"! '
                    f'Đang có {showtimes_count} suất chiếu sử dụng phòng này. '
                    f'Vui lòng xóa các suất chiếu trước.'
                )
            else:
                # Lưu thông tin trước khi xóa để hiển thị thông báo
                theater_name = theater.name
                cinema_name = theater.cinema.name

                # Xóa tất cả ghế trong phòng - SỬA CÁCH TRUY VẤN
                seats_count = Seat.objects.filter(theater=theater).count()
                if seats_count > 0:
                    Seat.objects.filter(theater=theater).delete()

                # Xóa phòng
                theater.delete()

                messages.success(
                    request,
                    f'Đã xóa phòng "{theater_name}" thành công! '
                    f'({seats_count} ghế đã được xóa)'
                )

        except Exception as e:
            messages.error(
                request,
                f'Có lỗi xảy ra khi xóa phòng "{theater.name}": {str(e)}'
            )

        return redirect('ticketing:dashboard_cinema_detail', pk=cinema_id)

    # Thông tin chi tiết để hiển thị trong template - SỬA CÁCH TRUY VẤN
    showtimes_count = Showtime.objects.filter(theater=theater).count()
    seats_count = Seat.objects.filter(theater=theater).count()

    context = {
        'theater': theater,
        'showtimes_count': showtimes_count,
        'seats_count': seats_count,
    }
    return render(request, 'dashboard/theaters/delete.html', context)

@login_required
def dashboard_cinema_detail(request, pk):
    cinema = get_object_or_404(Cinema, pk=pk)
    theaters = Theater.objects.filter(cinema=cinema)

    # Thống kê
    theater_count = theaters.count()
    total_seats = theaters.aggregate(total=Sum('total_seats'))['total'] or 0

    # Số suất chiếu hôm nay
    today = timezone.now().date()
    showtime_count = Showtime.objects.filter(
        theater__cinema=cinema,
        start_time__date=today
    ).count()

    # Số vé đã đặt hôm nay
    booking_count = Booking.objects.filter(
        showtime__theater__cinema=cinema,
        booking_time__date=today,
        status__in=['confirmed', 'pending']
    ).count()

    # Thêm số suất chiếu hôm nay cho từng phòng
    for theater in theaters:
        theater.today_showtimes = Showtime.objects.filter(
            theater=theater,
            start_time__date=today
        ).count()

    context = {
        'cinema': cinema,
        'theaters': theaters,
        'theater_count': theater_count,
        'total_seats': total_seats,
        'showtime_count': showtime_count,
        'booking_count': booking_count,
    }
    return render(request, 'dashboard/cinemas/detail.html', context)
@login_required
def dashboard_theater_edit(request, pk):
    theater = get_object_or_404(Theater, pk=pk)
    cinema_id = theater.cinema.id

    if request.method == 'POST':
        form = TheaterForm(request.POST, instance=theater)
        if form.is_valid():
            form.save()
            return redirect('ticketing:dashboard_cinema_detail', pk=cinema_id)
    else:
        form = TheaterForm(instance=theater)

    context = {
        'form': form,
        'theater': theater,
        'cinema': theater.cinema,
    }
    return render(request, 'dashboard/theaters/edit.html', context)

from django.http import JsonResponse
from django.core import serializers
from .models import Theater
@login_required
def get_theaters_by_cinema(request):
    cinema_id = request.GET.get('cinema_id')
    if cinema_id:
        theaters = Theater.objects.filter(cinema_id=cinema_id).values('id', 'name', 'total_seats')
        return JsonResponse({'theaters': list(theaters)})
    return JsonResponse({'theaters': []})
from django.http import JsonResponse


@login_required
def get_theaters_by_cinema(request):
    cinema_id = request.GET.get('cinema_id')
    print(f"Getting theaters for cinema: {cinema_id}")  # Debug

    if cinema_id:
        try:
            theaters = Theater.objects.filter(cinema_id=cinema_id).values('id', 'name', 'total_seats')
            print(f"Found {theaters.count()} theaters")  # Debug
            return JsonResponse({'theaters': list(theaters)})
        except Exception as e:
            print(f"Error: {e}")  # Debug
            return JsonResponse({'theaters': [], 'error': str(e)})
    return JsonResponse({'theaters': []})

from django.core.paginator import Paginator

from django.shortcuts import render, get_object_or_404, redirect
from django.core.paginator import Paginator
from django.contrib import messages
from django.utils import timezone
from datetime import timedelta
from .models import Movie, Showtime, Review, Genre
from .forms import ReviewForm
def movie_list(request):
    """Hiển thị danh sách tất cả phim"""
    movies = Movie.objects.all().order_by('-release_date')

    # Lọc theo tìm kiếm nếu có
    search_query = request.GET.get('search')
    if search_query:
        movies = movies.filter(title__icontains=search_query)

    # Lọc theo trạng thái nếu có
    status = request.GET.get('status')
    if status in ['showing', 'coming_soon', 'stopped']:
        movies = movies.filter(status=status)

    # Lọc theo thể loại nếu có
    genre_id = request.GET.get('genre')
    if genre_id:
        movies = movies.filter(genres__id=genre_id)

    # Phân trang
    paginator = Paginator(movies, 12)
    page_number = request.GET.get('page')
    movies_page = paginator.get_page(page_number)

    # Lấy tất cả thể loại cho filter
    genres = Genre.objects.all()

    context = {
        'movies': movies_page,
        'search_query': search_query,
        'current_status': status,
        'current_genre': genre_id,
        'genres': genres,
    }
    return render(request, 'movies/list.html', context)


def update_movie_rating(movie):
    """Cập nhật rating trung bình cho phim"""
    from django.db.models import Avg
    reviews = Review.objects.filter(movie=movie)
    if reviews.exists():
        avg_rating = reviews.aggregate(Avg('rating'))['rating__avg']
        movie.rating = round(avg_rating, 1)
        movie.save()


from django.db.models import Count, Sum, F, FloatField, ExpressionWrapper
from django.db.models.functions import TruncDate, TruncMonth, TruncYear
from django.utils import timezone

import json
from collections import defaultdict


@login_required
@user_passes_test(is_admin)
def dashboard_statistics(request):
    """View thống kê với biểu đồ"""

    # Xử lý ngày filter
    today = timezone.now().date()
    period = request.GET.get('period', '30days')

    if period == '7days':
        start_date = today - timedelta(days=7)
        end_date = today
    elif period == '90days':
        start_date = today - timedelta(days=90)
        end_date = today
    elif period == 'this_month':
        start_date = today.replace(day=1)
        end_date = today
    elif period == 'last_month':
        first_day_current = today.replace(day=1)
        end_date = first_day_current - timedelta(days=1)
        start_date = end_date.replace(day=1)
    elif period == 'this_year':
        start_date = today.replace(month=1, day=1)
        end_date = today
    elif period == 'custom':
        start_date_str = request.GET.get('start_date')
        end_date_str = request.GET.get('end_date')
        if start_date_str:
            start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
        else:
            start_date = today - timedelta(days=30)
        if end_date_str:
            end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
        else:
            end_date = today
    else:  # 30days là mặc định
        start_date = today - timedelta(days=30)
        end_date = today

    # Tính toán kỳ trước để so sánh
    previous_start_date = start_date - (end_date - start_date) - timedelta(days=1)
    previous_end_date = start_date - timedelta(days=1)

    # 1. Tổng doanh thu (chỉ tính đơn đã thanh toán)
    total_revenue = Booking.objects.filter(
        payment_status='completed',
        booking_time__date__range=[start_date, end_date]
    ).aggregate(total=Sum('total_amount'))['total'] or 0

    previous_revenue = Booking.objects.filter(
        payment_status='completed',
        booking_time__date__range=[previous_start_date, previous_end_date]
    ).aggregate(total=Sum('total_amount'))['total'] or 0

    revenue_change = 0
    if previous_revenue > 0:
        revenue_change = ((total_revenue - previous_revenue) / previous_revenue) * 100

    # 2. Tổng số đơn đặt
    total_bookings = Booking.objects.filter(
        booking_time__date__range=[start_date, end_date]
    ).count()

    previous_bookings = Booking.objects.filter(
        booking_time__date__range=[previous_start_date, previous_end_date]
    ).count()

    bookings_change = 0
    if previous_bookings > 0:
        bookings_change = ((total_bookings - previous_bookings) / previous_bookings) * 100

    # 3. Tổng số vé bán được
    total_tickets_sold = Ticket.objects.filter(
        booking__booking_time__date__range=[start_date, end_date],
        booking__payment_status='completed'
    ).count()

    previous_tickets = Ticket.objects.filter(
        booking__booking_time__date__range=[previous_start_date, previous_end_date],
        booking__payment_status='completed'
    ).count()

    tickets_change = 0
    if previous_tickets > 0:
        tickets_change = ((total_tickets_sold - previous_tickets) / previous_tickets) * 100

    # 4. Người dùng mới
    new_users = User.objects.filter(
        date_joined__date__range=[start_date, end_date]
    ).count()

    previous_users = User.objects.filter(
        date_joined__date__range=[previous_start_date, previous_end_date]
    ).count()

    users_change = 0
    if previous_users > 0:
        users_change = ((new_users - previous_users) / previous_users) * 100

    # 5. Doanh thu theo ngày (cho biểu đồ)
    daily_revenue = Booking.objects.filter(
        payment_status='completed',
        booking_time__date__range=[start_date, end_date]
    ).annotate(date=TruncDate('booking_time')).values('date').annotate(
        revenue=Sum('total_amount')
    ).order_by('date')

    revenue_labels = []
    revenue_data = []

    # Tạo đầy đủ tất cả các ngày trong khoảng
    current_date = start_date
    while current_date <= end_date:
        revenue_labels.append(current_date.strftime('%d/%m'))
        day_revenue = next((item['revenue'] for item in daily_revenue
                            if item['date'] == current_date), 0)
        revenue_data.append(float(day_revenue or 0))
        current_date += timedelta(days=1)

    # 6. Top 5 phim bán chạy
    top_movies = Movie.objects.filter(
        showtime__booking__payment_status='completed',
        showtime__booking__booking_time__date__range=[start_date, end_date]
    ).annotate(
        tickets_sold=Count('showtime__booking__ticket'),
        revenue=Sum('showtime__booking__total_amount')
    ).filter(tickets_sold__gt=0).order_by('-revenue')[:5]

    # 7. Phân bố theo thể loại
    genre_stats = Genre.objects.filter(
        movie__showtime__booking__payment_status='completed',
        movie__showtime__booking__booking_time__date__range=[start_date, end_date]
    ).annotate(
        ticket_count=Count('movie__showtime__booking__ticket')
    ).filter(ticket_count__gt=0).order_by('-ticket_count')[:8]

    genre_labels = [g.name for g in genre_stats]
    genre_data = [g.ticket_count for g in genre_stats]

    # 8. Phương thức thanh toán
    payment_stats = Booking.objects.filter(
        payment_status='completed',
        booking_time__date__range=[start_date, end_date],
        payment_method__isnull=False
    ).values('payment_method').annotate(
        count=Count('id')
    ).order_by('-count')

    payment_labels = []
    payment_data = []

    for stat in payment_stats:
        payment_labels.append(dict(Booking.PAYMENT_METHOD_CHOICES).get(stat['payment_method'], stat['payment_method']))
        payment_data.append(stat['count'])

    # 9. Top 5 rạp chiếu
    top_cinemas = Cinema.objects.filter(
        theater__showtime__booking__payment_status='completed',
        theater__showtime__booking__booking_time__date__range=[start_date, end_date]
    ).annotate(
        revenue=Sum('theater__showtime__booking__total_amount')
    ).filter(revenue__gt=0).order_by('-revenue')[:5]

    # 10. Top 5 người dùng
    top_users = User.objects.filter(
        booking__payment_status='completed',
        booking__booking_time__date__range=[start_date, end_date]
    ).annotate(
        booking_count=Count('booking'),
        total_spent=Sum('booking__total_amount')
    ).filter(total_spent__gt=0).order_by('-total_spent')[:5]

    context = {
        'total_revenue': total_revenue,
        'revenue_change': revenue_change,
        'total_bookings': total_bookings,
        'bookings_change': bookings_change,
        'total_tickets_sold': total_tickets_sold,
        'tickets_change': tickets_change,
        'new_users': new_users,
        'users_change': users_change,

        'revenue_labels': json.dumps(revenue_labels),
        'revenue_data': json.dumps(revenue_data),

        'genre_labels': json.dumps(genre_labels),
        'genre_data': json.dumps(genre_data),

        'payment_labels': json.dumps(payment_labels),
        'payment_data': json.dumps(payment_data),

        'top_movies': top_movies,
        'top_cinemas': top_cinemas,
        'top_users': top_users,

        'start_date': start_date,
        'end_date': end_date,
        'period': period,
    }

    return render(request, 'dashboard/statistics.html', context)


# Thêm các imports cần thiết
import qrcode
import io
import base64
import json
import urllib.parse
from django.conf import settings
import urllib.parse
from django.conf import settings


class VietQRGenerator:


    def __init__(self):#lấy thông tin tài khoản nhận tiền từ setiing

        self.bank_code = getattr(settings,'VIETQR_BANK_CODE','970418')
        self.account_number = getattr(settings,'VIETQR_ACCOUNT_NUMBER','4521098668')
        self.account_name = getattr(settings,'VIETQR_ACCOUNT_NAME','NGUYEN VIET NAM')
        self.template = "compact2"


    def generate_vietqr_url(self, amount, booking_id=None):
        """
        Hàm Tạo URL QR CHÍNH THỨC từ vietqr.io

        https://img.vietqr.io/image/970418-4521098668-compact2.png?amount=50000&addInfo=MOVIE_23

        """

        try:
            amount_int = int(float(amount))#chỉ nhận số nguyên vnd không nhận float
        except:
            amount_int = 0

        description = f"MOVIE_{booking_id}" if booking_id else "MOVIE"#nội dung chuyển khoản

        add_info_encoded = urllib.parse.quote(description)#tránh lỗi dấu tiếng việt
        account_name_encoded = urllib.parse.quote(self.account_name)#tránh lỗi khoảng trắng và kí tự đặc biệt

        # URL chuẩn VietQR
        """Website img.vietqr.io là công cụ do NAPAS / VietQR cung cấp để tạo QR chuẩn."""
        url = (
            f"https://img.vietqr.io/image/"#Nhận thông tin thanh toán qua URL
            f"{self.bank_code}-{self.account_number}-{self.template}.png"
            f"?amount={amount_int}"
            f"&addInfo={add_info_encoded}"
            f"&accountName={account_name_encoded}"
        )

        return url
        """Hàm trả về một URL ảnh PNG, khi nhúng vào HTML là QR VietQR thật.
        Khi truy cập URL này, server VietQR trả về ảnh PNG QR code chuẩn quốc gia"""

    def get_bank_info(self):
        return {
            'bank_code':self.bank_code,
            'bank_number':self.account_number,
            'bank_name':self.account_name,
        }
    """Dùng để hiển thị thông tin ngân hàng bên cạnh QR."""

@login_required
def vietqr_payment(request, booking_id):
    booking = get_object_or_404(Booking, id=booking_id, user=request.user)#đảm bảo booking tồn tại và thuộc về user hiện tại

    if booking.payment_status == 'completed':
        messages.info(request, 'Đơn hàng này đã được thanh toán.')
        return redirect('ticketing:booking_success', booking_id=booking.id)

    qr_generator = VietQRGenerator()

    vietqr_url = qr_generator.generate_vietqr_url(booking.total_amount, booking.id)#tạo URL vietqr
    #lấy thông tin ghế đã đặt
    tickets = Ticket.objects.filter(booking=booking)
    seats_info = [f"{t.seat.seat_row}{t.seat.seat_number}" for t in tickets]#

    context = {
        "booking": booking,
        "vietqr_url": vietqr_url,           # ẢNH QR CHUẨN
        "bank_info": qr_generator.get_bank_info(),
        "amount_formatted": f"{int(booking.total_amount):,}",
        "seats_info": seats_info,
        "seats_count": len(seats_info),
        "timeout_minutes": 15,
    }

    return render(request, "payment/vietqr_payment.html", context)

@login_required
def check_vietqr_payment_status(request, booking_id):


    from django.utils import timezone

    booking = get_object_or_404(Booking, id=booking_id, user=request.user)

    # Trong demo: tự động xác nhận sau 10 giây
    elapsed_time = timezone.now() - booking.booking_time
    elapsed_seconds = elapsed_time.total_seconds()

    if elapsed_seconds > 10:  # Sau 10 giây coi như đã thanh toán (demo)
        booking.payment_status = 'completed'
        booking.status = 'confirmed'
        booking.payment_method = 'vietqr'
        booking.save()

        # Gửi email xác nhận
        try:
            send_booking_confirmation(request.user, booking)
        except Exception as e:
            print(f"Error sending email: {e}")

        return JsonResponse({
            'status': 'success',
            'message': 'Thanh toán thành công!',
            'redirect_url': reverse('ticketing:booking_success', args=[booking.id])
        })

    return JsonResponse({
        'status': 'pending',
        'message': 'Đang chờ thanh toán...',
        'elapsed_seconds': int(elapsed_seconds)
    })


@login_required
def process_vietqr_payment(request, booking_id):

    booking = get_object_or_404(Booking, id=booking_id, user=request.user)

    # Đánh dấu đã thanh toán
    booking.payment_status = 'completed'
    booking.status = 'confirmed'
    booking.payment_method = 'vietqr'
    booking.save()

    messages.success(request, 'Thanh toán bằng VietQR thành công!')
    return redirect('ticketing:booking_success', booking_id=booking.id)


@csrf_exempt
def vietqr_webhook(request):

    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)

    try:
        data = json.loads(request.body)

        transaction_id = data.get('transactionId')
        booking_id = data.get('bookingId') or data.get('orderId')
        amount = data.get('amount')
        status = data.get('status')

        if booking_id and status == 'success':
            # Tìm booking (có thể booking_id ở dạng "MOVIE_123")
            if isinstance(booking_id, str) and booking_id.startswith('MOVIE_'):
                booking_id = booking_id.replace('MOVIE_', '')

            try:
                booking = Booking.objects.get(id=int(booking_id))
                booking.payment_status = 'completed'
                booking.status = 'confirmed'
                booking.payment_method = 'vietqr'
                booking.save()

                # Gửi email xác nhận
                send_booking_confirmation(booking.user, booking)

                return JsonResponse({'status': 'success'})
            except Booking.DoesNotExist:
                return JsonResponse({'error': 'Booking not found'}, status=404)
        else:
            return JsonResponse({'status': 'failed'}, status=400)

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


@login_required
def refresh_vietqr(request, booking_id):
    """
    Làm mới mã QR
    Cho phép tạo QR mới khi user reload

Dùng trong trường hợp QR hết hạn.
    """
    booking = get_object_or_404(Booking, id=booking_id, user=request.user)

    qr_generator = VietQRGenerator()
    qr_image = qr_generator.generate_qr_code_image(
        amount=booking.total_amount,
        booking_id=booking.id
    )

    return JsonResponse({
        'qr_image': qr_image,
        'message': 'Mã QR đã được làm mới!'
    })