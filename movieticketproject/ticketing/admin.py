from django.contrib import admin

# Register your models here.
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import *

# Custom User Admin
class CustomUserAdmin(UserAdmin):
    list_display = ('username', 'email', 'first_name', 'last_name', 'phone', 'is_staff')
    fieldsets = UserAdmin.fieldsets + (
        (('Thông tin bổ sung'), {'fields': ('phone',)}),
    )

# Register models
admin.site.register(User, CustomUserAdmin)
admin.site.register(Cinema)
admin.site.register(Theater)
admin.site.register(Genre)
admin.site.register(Movie)
admin.site.register(MovieGenre)
admin.site.register(Showtime)
admin.site.register(Seat)
admin.site.register(Booking)
admin.site.register(Ticket)
admin.site.register(Promotion)
admin.site.register(PromotionUsage)
admin.site.register(Review)
admin.site.register(Article)