import uuid

from django.contrib.auth import get_user_model
from django.db import models


class SubjectCategory(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    label = models.CharField(max_length=100)
    slug = models.SlugField(max_length=100, unique=True, db_index=True)

    class Meta:
        ordering = ["label"]
        verbose_name = "Subject Category"
        verbose_name_plural = "Subject Categories"

    def __str__(self):
        return self.label


class Creator(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255)
    bio = models.TextField(blank=True, default="")
    is_verified = models.BooleanField(default=False)
    verification_token = models.CharField(
        max_length=128, default=uuid.uuid4, editable=False
    )
    claimed_by_did = models.CharField(
        max_length=255, blank=True, null=True, default=None
    )
    categories = models.ManyToManyField(
        SubjectCategory, blank=True, related_name="creators"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Creator"
        verbose_name_plural = "Creators"

    def __str__(self):
        return self.name


class SocialPlatform(models.Model):
    label = models.CharField(max_length=64, unique=True)
    slug = models.SlugField(max_length=64, unique=True)

    class Meta:
        ordering = ["label"]

    def __str__(self):
        return self.label


class SocialLink(models.Model):
    creator = models.ForeignKey(
        Creator, on_delete=models.CASCADE, related_name="social_links"
    )
    platform = models.ForeignKey(
        SocialPlatform, on_delete=models.PROTECT, related_name="links"
    )
    url = models.URLField(max_length=2048, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["creator", "platform", "url"],
                name="uq_social_link_per_creator",
            )
        ]

    def __str__(self):
        return f"{self.creator.name} / {self.platform.label}: {self.url}"


UserModel = get_user_model()


class CuratorVote(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(UserModel, on_delete=models.CASCADE, related_name="votes")
    creator = models.ForeignKey(
        Creator, on_delete=models.CASCADE, related_name="votes"
    )
    vote_country = models.CharField(
        max_length=10, null=True, blank=True, db_index=True
    )
    vote_state = models.CharField(
        max_length=10, null=True, blank=True, db_index=True
    )
    vote_locality = models.CharField(
        max_length=20, null=True, blank=True, db_index=True
    )
    priority = models.IntegerField(null=True, blank=True)
    signature = models.CharField(max_length=128, null=True, blank=True)
    pubkey = models.CharField(max_length=64, null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "creator"], name="uq_curator_vote_per_user_creator"
            )
        ]

    def __str__(self):
        return f"{self.user} → {self.creator}"
