from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ('email', 'username', 'first_name', 'last_name', 'role', 'organization', 'is_active')
    list_filter = ('role', 'is_active', 'organization')
    search_fields = ('email', 'username', 'first_name', 'last_name')
    ordering = ('-date_joined',)

    fieldsets = BaseUserAdmin.fieldsets + (
        ('TravelCreative Profile', {'fields': ('phone_number', 'role', 'organization')}),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ('TravelCreative Profile', {'fields': ('email', 'first_name', 'last_name', 'phone_number', 'role', 'organization')}),
    )
