from django.contrib import admin

from .models import (
    Creator,
    CreatorNameProposal,
    CreatorTagAttestation,
    CuratorVote,
    SocialLink,
    SocialPlatform,
    SubjectCategory,
    SubjectTag,
)


@admin.register(Creator)
class CreatorAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "is_verified",
        "is_disputed",
        "claimed_by_did",
        "avatar_blossom_hash",
        "created_by",
        "created_at",
    )
    list_filter = ("is_verified", "is_disputed", "lifecycle_status")
    search_fields = ("name", "claimed_by_did", "avatar_blossom_hash", "upstream_aliases")
    actions = ["resolve_dispute", "flag_dispute"]

    @admin.action(description="Clear dispute flag on selected creators")
    def resolve_dispute(self, request, queryset):
        queryset.update(is_disputed=False)

    @admin.action(description="Flag selected creators as disputed")
    def flag_dispute(self, request, queryset):
        queryset.update(is_disputed=True)


@admin.register(CreatorNameProposal)
class CreatorNameProposalAdmin(admin.ModelAdmin):
    list_display = ("creator", "proposed_name", "proposed_by", "status", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("creator__name", "proposed_name", "proposed_by__username")
    actions = ["apply_selected_proposals", "reject_selected_proposals"]

    @admin.action(description="Apply selected name proposals")
    def apply_selected_proposals(self, request, queryset):
        for proposal in queryset.filter(status="PENDING"):
            proposal.creator.rename_canonical(proposal.proposed_name)
            proposal.status = "APPLIED"
            proposal.save(update_fields=["status"])

    @admin.action(description="Reject selected name proposals")
    def reject_selected_proposals(self, request, queryset):
        queryset.filter(status="PENDING").update(status="REJECTED")


@admin.register(SocialPlatform)
class SocialPlatformAdmin(admin.ModelAdmin):
    list_display = ("label", "slug", "icon_slug", "order_rank")


@admin.register(SocialLink)
class SocialLinkAdmin(admin.ModelAdmin):
    list_display = ("creator", "platform", "url", "handle_display", "is_primary", "is_verified")
    list_filter = ("platform", "is_primary", "is_verified")
    search_fields = ("url", "handle_display")


@admin.register(CuratorVote)
class CuratorVoteAdmin(admin.ModelAdmin):
    list_display = (
        "user", "creator", "priority", "vote_country",
        "vote_state", "vote_locality", "created_at",
    )
    list_filter = ("created_at",)


@admin.register(SubjectCategory)
class SubjectCategoryAdmin(admin.ModelAdmin):
    list_display = ("label", "slug")


@admin.register(SubjectTag)
class SubjectTagAdmin(admin.ModelAdmin):
    list_display = ("label", "slug", "tier", "parent")
    list_filter = ("tier",)
    search_fields = ("label", "slug")


@admin.register(CreatorTagAttestation)
class CreatorTagAttestationAdmin(admin.ModelAdmin):
    list_display = ("creator", "tag", "user", "created_at")
    list_filter = ("created_at", "tag")
    search_fields = ("creator__name", "tag__label", "user__username")


