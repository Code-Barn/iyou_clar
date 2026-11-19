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
    path(
        "registry/set-tier/",
        views.SetVoteTierView.as_view(),
        name="set_vote_tier",
    ),
    path("ingest/", views.IngestCreatorView.as_view(), name="ingest_creator"),
    path("creator/<uuid:creator_id>/claim/", views.ClaimView.as_view(), name="claim"),
    path(
        "creator/<uuid:creator_id>/claim/nostr/",
        views.NostrClaimVerifyView.as_view(),
        name="claim_nostr",
    ),
    path("creator/<uuid:creator_id>/verify/", views.VerifyView.as_view(), name="verify"),
    path(
        "creator/<uuid:creator_id>/lineage/",
        views.CreatorLineageUpdateView.as_view(),
        name="creator_lineage_update",
    ),
    path(
        "creator/<uuid:creator_id>/verify-backlink/",
        views.VerifyBacklinkView.as_view(),
        name="verify_creator_backlink",
    ),
    path(
        "creator/<uuid:creator_id>/propose-name/",
        views.ProposeCreatorNameView.as_view(),
        name="propose_creator_name",
    ),
    path(
        "creator/<uuid:creator_id>/flag-dispute/",
        views.FlagCreatorDisputeView.as_view(),
        name="flag_creator_dispute",
    ),
    path("export/", views.ExportRegistryView.as_view(), name="export_registry"),
    path(
        "api/v1/registry/nostr-payload/",
        views.NostrCurationPayloadView.as_view(),
        name="api_nostr_curation_payload",
    ),
    path(
        "registry/import-nostr/",
        views.ImportNostrRegistryView.as_view(),
        name="import_nostr_registry",
    ),
    # Public Curators Directory
    path("curators/", views.CuratorsIndexView.as_view(), name="curators_index"),
    # Public Curator Pages & Roster Sharing
    path(
        "curator/@<str:username>/",
        views.PublicCuratorPageView.as_view(),
        name="public_curator_page",
    ),
    path("curator/@<str:username>", views.PublicCuratorPageView.as_view()),
    path(
        "curator/<str:username>/",
        views.PublicCuratorPageView.as_view(),
    ),
    path("curator/<str:username>", views.PublicCuratorPageView.as_view()),
    # Public Curator Rosters (Milestone 6B)
    path(
        "@<str:handle>/",
        views.CuratorPublicRosterView.as_view(),
        name="curator_roster_by_handle",
    ),
    path("@<str:handle>", views.CuratorPublicRosterView.as_view()),
    path(
        "u/<path:did>/",
        views.CuratorPublicRosterView.as_view(),
        name="curator_roster_by_did",
    ),
    path("u/<path:did>", views.CuratorPublicRosterView.as_view()),
    # Public Cross-Satellite Creator Search & Directory API (OMNI-CREATOR-SPEC-V1)
    path(
        "api/v1/creators/search/",
        views.CreatorSearchApiView.as_view(),
        name="api_creator_search",
    ),
    # Canonical Creator Manifest API (OMNI-CREATOR-SPEC-V1 §3.2)
    path(
        "api/v1/creators/<uuid:creator_id>/manifest.json",
        views.CreatorManifestView.as_view(),
        name="creator_manifest_by_id",
    ),
    path(
        "api/v1/creators/by-handle/@<str:handle>/manifest.json",
        views.CreatorManifestView.as_view(),
        name="creator_manifest_by_handle",
    ),
    path(
        "api/v1/creators/by-handle/<str:handle>/manifest.json",
        views.CreatorManifestView.as_view(),
    ),
    # Smart Creator Scout (Milestones 6C & 6D)
    path(
        "api/v1/scout/preview/",
        views.ScoutPreviewView.as_view(),
        name="scout_preview",
    ),
    path(
        "api/v1/scout/inspect-url/",
        views.ScoutInspectUrlView.as_view(),
        name="scout_inspect_url",
    ),
    path(
        "api/v1/scout/commit/",
        views.ScoutCommitView.as_view(),
        name="scout_commit",
    ),
    # NIP-05 Identity Resolution
    path(
        ".well-known/nostr.json",
        views.Nip05WellKnownView.as_view(),
        name="nip05_well_known",
    ),
    # PWA Endpoints
    path("manifest.json", views.pwa_manifest_view, name="pwa_manifest"),
    path("sw.js", views.pwa_service_worker_view, name="pwa_service_worker"),
]

