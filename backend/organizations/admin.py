from django.contrib import admin
from .models import Organization


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ('name', 'email', 'city', 'country', 'owner', 'created_at')
    search_fields = ('name', 'email', 'city', 'country')
    readonly_fields = ('created_at', 'updated_at')
