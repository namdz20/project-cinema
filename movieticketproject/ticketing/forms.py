from django import forms
import json
from django.contrib.auth.forms import UserCreationForm, UserChangeForm
from django.contrib.auth import get_user_model
from .models import *
from django import forms
from .models import Review
from datetime import datetime, timedelta
User = get_user_model()


class RegistrationForm(UserCreationForm):
    email = forms.EmailField(required=True)
    phone = forms.CharField(max_length=15, required=False)

    class Meta:
        model = User
        fields = ['username', 'email', 'phone', 'password1', 'password2']

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        user.phone = self.cleaned_data['phone']
        if commit:
            user.save()
        return user

from django import forms
from django.contrib.auth.models import User

class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['first_name', 'last_name']  # chỉ sửa được Họ và Tên



class LoginForm(forms.Form):
    username = forms.CharField()
    password = forms.CharField(widget=forms.PasswordInput)


class MovieForm(forms.ModelForm):
    genre = forms.ModelChoiceField(  # Field tạm thời
        queryset=Genre.objects.all(),
        widget=forms.Select(attrs={
            'class': 'form-select'
        }),
        required=False,
        label="Thể loại",
        empty_label="Chọn thể loại..."
    )

    class Meta:
        model = Movie
        fields = ['title', 'director', 'cast', 'description', 'duration',
                  'release_date', 'poster_url', 'trailer_url', 'status']
        widgets = {
            'release_date': forms.DateInput(attrs={'type': 'date'}),
            'description': forms.Textarea(attrs={'rows': 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and self.instance.genres.exists():
            self.fields['genre'].initial = self.instance.genres.first()

    def save(self, commit=True):
        movie = super().save(commit=False)
        if commit:
            movie.save()
            # Xóa tất cả thể loại cũ và thêm thể loại mới
            movie.genres.clear()
            genre = self.cleaned_data.get('genre')
            if genre:
                movie.genres.add(genre)
        return movie


from django import forms
from django.utils import timezone
from .models import Showtime, Movie, Theater


# ticketing/forms.py - Thêm vào forms hiện có
from django import forms
from django.utils import timezone
from .models import Showtime, Movie, Theater


class BookingForm(forms.Form):
    seats = forms.ModelMultipleChoiceField(
        queryset=Seat.objects.none(),
        widget=forms.CheckboxSelectMultiple,
        required=True
    )
    promotion_code = forms.CharField(required=False, max_length=50)

    def __init__(self, *args, **kwargs):
        self.showtime = kwargs.pop('showtime')
        super().__init__(*args, **kwargs)

        # Tìm các ghế đã được đặt cho suất chiếu này
        booked_seats = Ticket.objects.filter(
            booking__showtime=self.showtime
        ).values_list('seat_id', flat=True)

        # Chỉ hiển thị các ghế chưa được đặt
        self.fields['seats'].queryset = Seat.objects.filter(
            theater=self.showtime.theater
        ).exclude(id__in=booked_seats)  # Bỏ điều kiện is_active=True nếu không cần

    def clean_seats(self):
        seats = self.cleaned_data['seats']
        if len(seats) > self.showtime.available_seats:
            raise forms.ValidationError(
                f'Chỉ còn {self.showtime.available_seats} ghế trống'
            )
        return seats

class ReviewForm(forms.ModelForm):  # phải kế thừa từ forms.ModelForm
    class Meta:
        model = Review
        fields = ['rating', 'comment']
        widgets = {
            'rating': forms.NumberInput(attrs={
                'min': 1, 'max': 5, 'class': 'form-control'
            }),
            'comment': forms.Textarea(attrs={
                'class': 'form-control', 'rows': 3
            }),
        }
from django import forms
from django.contrib.auth.forms import UserCreationForm
from .models import User  # hoặc dùng User từ auth nếu bạn dùng custom user

class RegisterForm(UserCreationForm):
    email = forms.EmailField(label="Email", required=True, widget=forms.EmailInput())
    phone = forms.CharField(label="Số điện thoại", required=False, widget=forms.TextInput())

    class Meta:
        model = User
        fields = ["username", "email", "password1", "password2", "phone"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name, field in self.fields.items():
            # gán class chung và placeholder
            field.widget.attrs.update({
                "class": "form-control input-custom",
                "placeholder": field.label,
                "autocomplete": "off",
            })


class CinemaForm(forms.ModelForm):
    # Thay thế amenities_json bằng amenities là MultipleChoiceField
    amenities = forms.MultipleChoiceField(
        choices=[
            ('parking', 'Bãi đỗ xe'),
            ('food', 'Quầy đồ ăn'),
            ('3d', 'Phòng chiếu 3D'),
            ('vip', 'Ghế VIP'),
            ('wheelchair', 'Cho người khuyết tật'),
            ('atm', 'Máy ATM'),
        ],
        widget=forms.CheckboxSelectMultiple,
        required=False,
        label="Tiện ích"
    )

    class Meta:
        model = Cinema
        fields = ['name', 'address', 'city', 'phone', 'map_url', 'amenities']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'address': forms.TextInput(attrs={'class': 'form-control'}),
            'city': forms.TextInput(attrs={'class': 'form-control'}),
            'phone': forms.TextInput(attrs={'class': 'form-control'}),
            'map_url': forms.URLInput(attrs={'class': 'form-control'}),
            # XÓA dòng amenities từ đây
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['phone'].required = False
        self.fields['map_url'].required = False
        
        # Set initial values từ JSON nếu có
        if self.instance and self.instance.pk and self.instance.amenities:
            try:
                self.fields['amenities'].initial = self.instance.amenities
            except (TypeError, ValueError):
                self.fields['amenities'].initial = []

    def clean_amenities(self):
        amenities = self.cleaned_data.get('amenities', [])
        # Trả về trực tiếp list, Django JSONField sẽ tự động xử lý
        return amenities


from django import forms
from django.utils import timezone
from .models import Showtime, Movie, Theater, Cinema


class ShowtimeForm(forms.ModelForm):
    show_date = forms.DateField(
        label="Ngày chiếu",
        widget=forms.DateInput(attrs={
            'type': 'date',
            'class': 'form-control',
            'min': timezone.now().date().isoformat()
        })
    )

    start_time_only = forms.TimeField(
        label="Giờ bắt đầu",
        widget=forms.TimeInput(attrs={
            'type': 'time',
            'class': 'form-control',
            'step': '300'
        }),
        input_formats=['%H:%M', '%H:%M:%S', '%I:%M %p'],
        help_text="Định dạng: HH:MM (24h)"
    )

    # LOẠI BỎ field cinema khỏi form, chỉ dùng theater
    class Meta:
        model = Showtime
        fields = ['movie', 'theater', 'show_date', 'start_time_only', 'price']
        widgets = {
            'movie': forms.Select(attrs={'class': 'form-select'}),
            'theater': forms.Select(attrs={'class': 'form-select'}),
            'price': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': '0',
                'step': '1000',
                'placeholder': 'Nhập giá vé'
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Lọc phim
        self.fields['movie'].queryset = Movie.objects.filter(
            status__in=['showing', 'coming_soon']
        )

        # Theater sẽ được lọc bằng JavaScript
        self.fields['theater'].queryset = Theater.objects.all()
        self.fields['show_date'].initial = timezone.now().date()

        self.fields['movie'].empty_label = "Chọn phim..."
        self.fields['theater'].empty_label = "Chọn phòng chiếu..."

    def clean(self):
        cleaned_data = super().clean()
        theater = cleaned_data.get('theater')
        show_date = cleaned_data.get('show_date')
        start_time_only = cleaned_data.get('start_time_only')
        movie = cleaned_data.get('movie')

        # Validate theater được chọn
        if not theater:
            raise forms.ValidationError({
                'theater': "Vui lòng chọn phòng chiếu."
            })

        # Kiểm tra xung đột thời gian (giữ nguyên)
        if show_date and start_time_only and theater and movie:
            start_datetime = datetime.combine(show_date, start_time_only)

            if movie.duration:
                end_datetime = start_datetime + timedelta(minutes=movie.duration)
            else:
                end_datetime = start_datetime + timedelta(hours=2)

            conflicting_showtimes = Showtime.objects.filter(
                theater=theater,
                start_time__date=show_date
            ).exclude(pk=self.instance.pk if self.instance else None)

            for existing_showtime in conflicting_showtimes:
                existing_end = existing_showtime.start_time + timedelta(
                    minutes=existing_showtime.movie.duration
                )

                if (start_datetime < existing_end) and (end_datetime > existing_showtime.start_time):
                    raise forms.ValidationError(
                        f"Xung đột với suất chiếu: {existing_showtime.movie.title} "
                        f"({existing_showtime.start_time.strftime('%H:%M')} - {existing_end.strftime('%H:%M')})"
                    )

        return cleaned_data

    def save(self, commit=True):
        showtime = super().save(commit=False)

        # Kết hợp ngày và giờ
        show_date = self.cleaned_data.get('show_date')
        start_time_only = self.cleaned_data.get('start_time_only')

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

        if commit:
            showtime.save()

        return showtime
from django import forms
from .models import Theater


class TheaterForm(forms.ModelForm):
    class Meta:
        model = Theater
        fields = ['name', 'total_seats', 'seat_layout']
        widgets = {
            'name': forms.TextInput(attrs={
                 'class': 'form-control bg-dark text-light border-light shadow-sm',
                'placeholder': 'VD: Phòng 1, Phòng VIP...'
            }),
            'total_seats': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': '1',
                'max': '500'
            }),
            'seat_layout': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': '4',
                'placeholder': 'JSON format cho sơ đồ ghế (tùy chọn)'
            }),
        }

    def clean_total_seats(self):
        total_seats = self.cleaned_data.get('total_seats')
        if total_seats and total_seats < 1:
            raise forms.ValidationError("Số ghế phải lớn hơn 0")
        if total_seats and total_seats > 500:
            raise forms.ValidationError("Số ghế không được vượt quá 500")
        return total_seats