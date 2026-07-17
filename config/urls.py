from django.contrib import admin
from django.urls import include, path
from mozilla_django_oidc.views import OIDCLogoutView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("oidc/logout/", OIDCLogoutView.as_view(), name="oidc_logout"),
    path("oidc/", include("mozilla_django_oidc.urls")),
    path("", include("apps.core.urls")),
]
