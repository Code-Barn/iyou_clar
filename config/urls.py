from apps.core.auth_pkce import PKCEOIDCLogoutView
from django.contrib import admin
from django.urls import include, path

from apps.core.views import Nip05WellKnownView, pwa_manifest_view, pwa_service_worker_view

urlpatterns = [
    path("admin/", admin.site.urls),
    path(".well-known/nostr.json", Nip05WellKnownView.as_view(), name="nip05_well_known"),
    path("oidc/logout/", PKCEOIDCLogoutView.as_view(), name="oidc_logout"),
    path("oidc/", include("mozilla_django_oidc.urls")),
    path("manifest.json", pwa_manifest_view, name="root_manifest"),
    path("sw.js", pwa_service_worker_view, name="root_service_worker"),
    path("", include("apps.core.urls")),
]
