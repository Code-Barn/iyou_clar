from django.contrib import admin

from .models import Creator, CuratorVote, SocialLink, SocialPlatform, SubjectCategory


@admin.register(Creator)
class CreatorAdmin(admin.ModelAdmin):
    list_display = ("name", "is_verified", "claimed_by_did", "created_at")
    list_filter = ("is_verified",)
    search_fields = ("name", "claimed_by_did")


@admin.register(SocialPlatform)
class SocialPlatformAdmin(admin.ModelAdmin):
    list_display = ("label", "slug")


@admin.register(SocialLink)
class SocialLinkAdmin(admin.ModelAdmin):
    list_display = ("creator", "platform", "url")
    list_filter = ("platform",)
    search_fields = ("url",)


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
