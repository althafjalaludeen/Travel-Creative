from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/auth/', include('accounts.auth_urls')),
    path('api/employees/', include('accounts.employee_urls')),
    path('api/organization/', include('organizations.urls')),
    path('api/bookings/', include('bookings.urls')),
    path('api/', include('bookings.directory_urls')),
    path('api/', include('reminders.urls')),
    path('api/sync/', include('sync.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
