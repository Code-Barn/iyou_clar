from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.LeaderboardView.as_view(), name="leaderboard"),
    path("toggle/<uuid:creator_id>/", views.ToggleVoteView.as_view(), name="toggle_vote"),
    path(
        "creator/<uuid:creator_id>/tag/<slug:tag_slug>/attest/",
        views.ToggleTagAttestationView.as_view(),
        name="toggle_tag_attestation",
    ),
    path(
        "registry/reorder/",
        views.BatchReorderRegistryView.as_view(),
        name="batch_reorder_registry",
    ),
    path("ingest/", views.IngestCreatorView.as_view(), name="ingest_creator"),
    path("creator/<uuid:creator_id>/claim/", views.ClaimView.as_view(), name="claim"),
    path(
        "creator/<uuid:creator_id>/claim/nostr/",
        views.NostrClaimVerifyView.as_view(),
        name="claim_nostr",
    ),
    path("creator/<uuid:creator_id>/verify/", views.VerifyView.as_view(), name="verify"),
    path("export/", views.ExportRegistryView.as_view(), name="export_registry"),
]

