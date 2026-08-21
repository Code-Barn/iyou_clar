from django.contrib import admin

from .models import (
    Creator,
    CreatorTagAttestation,
    CuratorVote,
    SocialLink,
    SocialPlatform,
    SubjectCategory,
    SubjectTag,
)


@admin.register(Creator)
class CreatorAdmin(admin.ModelAdmin):
    list_display = ("name", "is_verified", "claimed_by_did", "avatar_blossom_hash", "created_at")
    list_filter = ("is_verified",)
    search_fields = ("name", "claimed_by_did", "avatar_blossom_hash")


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


