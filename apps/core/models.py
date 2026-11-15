import uuid

from django.conf import settings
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


class SubjectTag(models.Model):
    TIER_CHOICES = [
        ("PILLAR", "Pillar / Main Category"),
        ("SUBGENRE", "Sub-Genre / Focus Area"),
        ("NICHE", "Niche / Micro-Topic"),
    ]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    label = models.CharField(max_length=100)
    slug = models.SlugField(max_length=100, unique=True)
    tier = models.CharField(max_length=20, choices=TIER_CHOICES, default="PILLAR")
    parent = models.ForeignKey(
        "self", on_delete=models.CASCADE, null=True, blank=True, related_name="children"
    )

    class Meta:
        ordering = ["tier", "label"]

    def __str__(self):
        return f"{self.label} ({self.get_tier_display()})"


class Creator(models.Model):
    ENTITY_KIND_CHOICES = [
        ("INDIVIDUAL", "Individual / Soloist"),
        ("SHOW_BRAND", "Show / Media Brand"),
        ("GROUP_ENSEMBLE", "Group / Ensemble"),
    ]
    LIFECYCLE_STATUS_CHOICES = [
        ("ACTIVE", "Active"),
        ("IN_MEMORIAM", "In Memoriam"),
        ("DEFUNCT_ARCHIVAL", "Defunct / Archival"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255)
    entity_kind = models.CharField(
        max_length=30, choices=ENTITY_KIND_CHOICES, default="INDIVIDUAL"
    )
    lifecycle_status = models.CharField(
        max_length=30, choices=LIFECYCLE_STATUS_CHOICES, default="ACTIVE"
    )
    successor_to = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="successors",
    )
    members = models.ManyToManyField(
        "self",
        symmetrical=False,
        blank=True,
        related_name="ensembles",
    )
    bio = models.TextField(blank=True, default="")
    is_verified = models.BooleanField(default=False)
    verification_token = models.CharField(
        max_length=128, default=uuid.uuid4, editable=False
    )
    claimed_by_did = models.CharField(
        max_length=255, blank=True, null=True, default=None
    )
    avatar_url = models.URLField(max_length=1024, blank=True, default="")
    avatar_blossom_hash = models.CharField(
        max_length=64,
        blank=True,
        default="",
        help_text="SHA-256 hash of media on Blossom (BUD-01) servers",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="indexed_creators",
    )
    upstream_aliases = models.JSONField(default=list, blank=True)
    previous_slugs = models.JSONField(default=list, blank=True)
    is_disputed = models.BooleanField(default=False)
    categories = models.ManyToManyField(
        SubjectCategory, blank=True, related_name="creators"
    )
    tags = models.ManyToManyField(
        SubjectTag, blank=True, related_name="creators"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Creator"
        verbose_name_plural = "Creators"

    def __str__(self):
        return self.name

    def get_consensus_tags(self, threshold=3):
        """Returns SubjectTags that are either directly linked to the creator
        (self-attested or verified) or have >= threshold distinct community attestations.
        """
        from django.db.models import Count, Q

        attested_tag_ids = (
            self.tag_attestations.values("tag_id")
            .annotate(tally=Count("user_id", distinct=True))
            .filter(tally__gte=threshold)
            .values_list("tag_id", flat=True)
        )
        return SubjectTag.objects.filter(
            Q(creators=self) | Q(id__in=attested_tag_ids)
        ).distinct()

    @property
    def canonical_name(self):
        """Returns creator's canonical name."""
        return self.name

    def rename_canonical(self, new_name: str):
        """Renames creator's canonical name, archiving previous slug(s) and clearing dispute."""
        clean_name = (new_name or "").strip()
        if not clean_name or clean_name == self.name:
            return
        from django.utils.text import slugify

        old_slug = self.slug_or_handle
        old_name_slug = slugify(self.name)

        if not isinstance(self.previous_slugs, list):
            self.previous_slugs = []
        for s in [old_slug, old_name_slug]:
            if s and s not in self.previous_slugs:
                self.previous_slugs.append(s)

        self.name = clean_name
        self.is_disputed = False
        self.save(update_fields=["name", "previous_slugs", "is_disputed"])

    @property
    def slug_or_handle(self):
        """Returns clean handle without leading @, or slugified name."""
        from django.utils.text import slugify

        primary_link = (
            self.social_links.filter(is_primary=True).first()
            or self.social_links.first()
        )
        if primary_link and primary_link.handle_display:
            clean = primary_link.handle_display.lstrip("@").strip()
            if clean:
                return clean
        clean_name = slugify(self.name)
        return clean_name or str(self.id)

    @property
    def has_video_links(self):
        """Returns True if creator has video platform links or video mirrors."""
        video_slugs = {"youtube", "odysee", "rumble", "blossom_mirror", "blossom"}
        return self.social_links.filter(platform__slug__in=video_slugs).exists()

    @property
    def has_audio_links(self):
        """Returns True if creator has audio/streaming links or belongs to music/podcasts."""
        audio_slugs = {
            "bandcamp",
            "spotify",
            "soundcloud",
            "apple_music",
            "rss_feed",
            "blossom_mirror",
            "blossom",
        }
        if self.social_links.filter(platform__slug__in=audio_slugs).exists():
            return True
        audio_keywords = ("music", "podcast")
        from django.db.models import Q

        q = Q()
        for kw in audio_keywords:
            q |= Q(slug__icontains=kw) | Q(label__icontains=kw)
        return self.tags.filter(q).exists() or self.categories.filter(q).exists()

    @property
    def has_art_media(self):
        """Returns True if creator has visual/art/photography/dance tags or Blossom media."""
        if self.avatar_blossom_hash:
            return True
        art_keywords = ("visual", "art", "photography", "dance")
        from django.db.models import Q

        q = Q()
        for kw in art_keywords:
            q |= Q(slug__icontains=kw) | Q(label__icontains=kw)
        return self.tags.filter(q).exists() or self.categories.filter(q).exists()


class SocialPlatform(models.Model):
    label = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=100, unique=True)
    icon_slug = models.CharField(max_length=50, default="web", help_text="SVG icon identifier")
    base_url_pattern = models.CharField(max_length=255, blank=True, default="")
    order_rank = models.PositiveIntegerField(default=100)

    class Meta:
        ordering = ["order_rank", "label"]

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
    handle_display = models.CharField(max_length=255, blank=True, default="")
    is_primary = models.BooleanField(default=False)
    is_verified = models.BooleanField(default=False)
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


class CreatorTagAttestation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    creator = models.ForeignKey(
        Creator, on_delete=models.CASCADE, related_name="tag_attestations"
    )
    tag = models.ForeignKey(
        SubjectTag, on_delete=models.CASCADE, related_name="creator_attestations"
    )
    user = models.ForeignKey(
        UserModel, on_delete=models.CASCADE, related_name="clar_tag_attestations"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["creator", "tag", "user"],
                name="uq_creator_tag_attestation_per_user",
            )
        ]
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user} attested {self.tag.label} on {self.creator.name}"


class CreatorNameProposal(models.Model):
    STATUS_CHOICES = [
        ("PENDING", "Pending"),
        ("APPLIED", "Applied"),
        ("REJECTED", "Rejected"),
    ]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    creator = models.ForeignKey(
        Creator, on_delete=models.CASCADE, related_name="name_proposals"
    )
    proposed_name = models.CharField(max_length=255)
    proposed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="proposed_creator_names",
    )
    supporters = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="supported_name_proposals",
        blank=True,
    )
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default="PENDING"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Creator Name Proposal"
        verbose_name_plural = "Creator Name Proposals"

    def __str__(self):
        return f"Rename '{self.creator.name}' -> '{self.proposed_name}' ({self.status})"


