from django.contrib import admin
from django.urls import include, path
from mozilla_django_oidc.views import OIDCLogoutView

from apps.core.views import pwa_manifest_view, pwa_service_worker_view

urlpatterns = [
    path("admin/", admin.site.urls),
    path("oidc/logout/", OIDCLogoutView.as_view(), name="oidc_logout"),
    path("oidc/", include("mozilla_django_oidc.urls")),
    path("manifest.json", pwa_manifest_view, name="root_manifest"),
    path("sw.js", pwa_service_worker_view, name="root_service_worker"),
    path("", include("apps.core.urls")),
]
