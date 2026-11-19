import concurrent.futures
import json
import logging
import uuid
from urllib.parse import parse_qs, urlparse

import requests
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import (
    Avg,
    Count,
    ExpressionWrapper,
    F,
    FloatField,
    Func,
    IntegerField,
    Max,
    OuterRef,
    Q,
    Subquery,
    Value,
)
from django.db.models.functions import Coalesce
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.utils.text import slugify
from django.views import View
from django.views.generic import FormView, TemplateView

from .crypto import verify_attestation_signature
from .forms import CreatorSuggestionForm, extract_handle_display
from .harvester import (
    UnsafeTargetError,
    extract_links_from_webpage,
    safe_fetch_url,
    validate_public_url,
)
from .media_embeds import get_creator_preview, get_embed_preview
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
from .nostr import encode_npub
from .nostr_curation import (
    build_unsigned_curation_event,
    decode_npub,
    fetch_curator_nostr_list,
)
from .scout import scout_creator_candidate
from .scraper import verify_token_in_profile

logger = logging.getLogger(__name__)

UserModel = get_user_model()


def _mock_scrape_bio(url):
    parsed = urlparse(url)
    return parse_qs(parsed.query).get("bio", [""])[0]


PAGE_SIZE = 100


def _clean_uuid_list(values):
    """De-duplicate a payload list down to valid, stringified UUIDs."""
    seen = set()
    cleaned = []
    for value in values or []:
        try:
            uuid.UUID(str(value))
        except (TypeError, ValueError, AttributeError):
            continue
        creator_id = str(value)
        if creator_id not in seen:
            seen.add(creator_id)
            cleaned.append(creator_id)
    return cleaned


def _tier_label(priority):
    if priority == 1:
        return "★ #1 Pick"
    if priority == 2:
        return "Top Tier"
    if priority == 5:
        return "Mid Tier"
    if priority is None:
        return "Unranked"
    return f"#{priority}"


def _geo_filter_kwargs_from_locality(locality):
    country = locality.get("country")
    state = locality.get("state")
    loc_local = locality.get("locality")
    geo = {}
    if loc_local is not None:
        geo.update(
            vote_country=country, vote_state=state, vote_locality=loc_local
        )
    elif state is not None:
        geo.update(vote_country=country, vote_state=state)
    elif country is not None:
        geo.update(vote_country=country)
    return geo


def _build_annotated_queryset(
    locality,
    subject_slug=None,
    sort="total",
    tag_slug=None,
    pillar_slug=None,
    lifecycle=None,
):
    raw_geo = _geo_filter_kwargs_from_locality(locality)
    geo_kwargs = {f"votes__{k}": v for k, v in raw_geo.items()}
    total_filter = Q(**geo_kwargs) if geo_kwargs else Q()
    one_filter = Q(votes__priority=1, **geo_kwargs) if geo_kwargs else Q(votes__priority=1)

    qs = Creator.objects.annotate(
        total_regional_votes=Count("votes", filter=total_filter, distinct=True),
        num_one_placements=Count("votes", filter=one_filter, distinct=True),
        vote_count=Count("votes", distinct=True),
        # Personal registry rank: mean priority of the votes counted in this
        # footprint (NULL priorities are ignored by AVG). NULL when no counted
        # vote carries an explicit priority.
        avg_ranked_priority=Avg("votes__priority", filter=total_filter),
        # Ascending sort key: lower = preferred earlier; unranked (NULL) votes
        # coalesce to 999.0 so they sort after every explicitly ranked creator.
        sort_priority=Coalesce(
            Avg("votes__priority", filter=total_filter),
            Value(999.0, output_field=FloatField()),
            output_field=FloatField(),
        ),
    ).annotate(
        dominance_ratio=ExpressionWrapper(
            F("num_one_placements") * Value(1.0)
            / Func(F("total_regional_votes"), Value(0), function="NULLIF"),
            output_field=FloatField(),
        ),
        conviction_score=ExpressionWrapper(
            F("total_regional_votes") + F("num_one_placements"),
            output_field=IntegerField(),
        ),
    )

    if tag_slug:
        qs = qs.filter(tags__slug=tag_slug)
    elif pillar_slug:
        qs = qs.filter(tags__slug=pillar_slug, tags__tier="PILLAR")
    elif subject_slug:
        qs = qs.filter(Q(categories__slug=subject_slug) | Q(tags__slug=subject_slug))

    if lifecycle == "active":
        qs = qs.filter(lifecycle_status="ACTIVE")
    elif lifecycle == "archival":
        qs = qs.filter(lifecycle_status__in=["IN_MEMORIAM", "DEFUNCT_ARCHIVAL"])

    if sort == "conviction":
        qs = qs.order_by("-conviction_score", "-total_regional_votes", "name")
    elif sort == "dominance":
        qs = qs.order_by(
            F("dominance_ratio").desc(nulls_last=True),
            "sort_priority",
            "-total_regional_votes",
            "name",
        )
    elif sort == "velocity":
        qs = qs.order_by("-vote_count", "-total_regional_votes", "name")
    elif sort == "top_slots":
        qs = qs.order_by(
            "-num_one_placements",
            "sort_priority",
            "-total_regional_votes",
            "name",
        )
    else:  # default "total"
        qs = qs.order_by(
            "-total_regional_votes",
            "-num_one_placements",
            "sort_priority",
            "name",
        )

    return qs.distinct()


class LeaderboardView(TemplateView):
    template_name = "core/leaderboard.html"

    def get(self, request, *args, **kwargs):
        # Curation is authenticated-only; the public ledger stays read-only.
        if request.GET.get("view") == "registry" and not request.user.is_authenticated:
            return redirect(settings.LOGIN_URL)
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)

        locality = getattr(self.request, "locality", {})
        subject_slug = self.request.GET.get("subject")
        tag_slug = self.request.GET.get("tag")
        pillar_slug = self.request.GET.get("pillar")
        sort = self.request.GET.get("sort", "total")
        view_mode = self.request.GET.get("view", "global")
        lifecycle = self.request.GET.get("lifecycle", "")

        queryset = _build_annotated_queryset(
            locality,
            subject_slug=subject_slug,
            sort=sort,
            tag_slug=tag_slug,
            pillar_slug=pillar_slug,
            lifecycle=lifecycle,
        )

        queryset = queryset.select_related("successor_to").prefetch_related(
            "successors", "members", "ensembles"
        )

        if view_mode == "registry" and self.request.user.is_authenticated:
            queryset = queryset.filter(
                votes__user=self.request.user
            ).distinct()
            # Podium / tiered rows first, then the unranked pool (newest first).
            user_vote_qs = CuratorVote.objects.filter(
                user=self.request.user, creator=OuterRef("pk")
            )
            queryset = queryset.annotate(
                priority=Subquery(user_vote_qs.values("priority")[:1]),
                user_vote_created=Subquery(
                    user_vote_qs.values("created_at")[:1]
                ),
            ).order_by(
                F("priority").asc(nulls_last=True),
                "-user_vote_created",
                "name",
            )

        if self.request.user.is_authenticated:
            user_votes = set(
                CuratorVote.objects.filter(user=self.request.user).values_list(
                    "creator_id", flat=True
                )
            )
            user_vote_details = list(
                CuratorVote.objects.filter(user=self.request.user).values(
                    "creator_id", "priority", "vote_country",
                    "vote_state", "vote_locality"
                )
            )
            user_vote_map = {
                v["creator_id"]: v for v in user_vote_details
            }
        else:
            user_votes = set()
            user_vote_map = {}

        paginator = Paginator(queryset, PAGE_SIZE)
        page_number = self.request.GET.get("page", 1)
        page_obj = paginator.get_page(page_number)

        active_footprint_parts = [
            locality.get("locality"),
            locality.get("state"),
            locality.get("country"),
        ]
        active_footprint = ".".join(
            p for p in active_footprint_parts if p is not None
        ) or "GLOBAL"

        # Tally attestations on page creators
        attestation_counts = {
            (row["creator_id"], row["tag_id"]): row["count"]
            for row in CreatorTagAttestation.objects.filter(
                creator__in=page_obj.object_list
            )
            .values("creator_id", "tag_id")
            .annotate(count=Count("id"))
        }

        user_attested_set = (
            set(
                CreatorTagAttestation.objects.filter(
                    user=self.request.user, creator__in=page_obj.object_list
                ).values_list("creator_id", "tag_id")
            )
            if self.request.user.is_authenticated
            else set()
        )

        page_creator_ids = [c.pk for c in page_obj.object_list]
        proposals_by_creator = {}
        if page_creator_ids:
            pending_props = CreatorNameProposal.objects.filter(
                creator_id__in=page_creator_ids, status="PENDING"
            ).prefetch_related("supporters", "proposed_by")
            user_id = self.request.user.pk if self.request.user.is_authenticated else None
            for p in pending_props:
                supporter_ids = {s.pk for s in p.supporters.all()}
                proposals_by_creator.setdefault(p.creator_id, []).append({
                    "id": str(p.id),
                    "proposed_name": p.proposed_name,
                    "proposed_by": p.proposed_by.username,
                    "supporters_count": len(supporter_ids),
                    "user_supported": (user_id in supporter_ids) if user_id else False,
                })

        registry_unranked_count = 0
        if view_mode == "registry" and self.request.user.is_authenticated:
            registry_unranked_count = CuratorVote.objects.filter(
                user=self.request.user, priority__isnull=True
            ).count()

        creators_context = []
        seen_unranked = False
        for c in page_obj.object_list:
            user_priority = (
                user_vote_map.get(c.pk, {}).get("priority")
                if self.request.user.is_authenticated
                else None
            )
            show_unranked_divider = False
            if view_mode == "registry" and self.request.user.is_authenticated:
                if user_priority is None and not seen_unranked:
                    show_unranked_divider = True
                    seen_unranked = True

            c_tags_map = {tag.pk: tag for tag in c.tags.all()}
            attested_tags_for_c = list(
                SubjectTag.objects.filter(creator_attestations__creator=c).distinct()
            )
            for at in attested_tags_for_c:
                if at.pk not in c_tags_map:
                    c_tags_map[at.pk] = at

            c_tag_pks = {t.pk for t in c.tags.all()}
            c_tags_serialized = [
                {
                    "id": str(tag.pk),
                    "label": tag.label,
                    "slug": tag.slug,
                    "tier": tag.tier,
                    "tier_display": tag.get_tier_display(),
                    "attestation_count": attestation_counts.get((c.pk, tag.pk), 0),
                    "user_attested": (c.pk, tag.pk) in user_attested_set,
                    "is_self_attested": bool(c.claimed_by_did and tag.pk in c_tag_pks),
                    "is_verified": tag.pk in c_tag_pks,
                }
                for tag in c_tags_map.values()
            ]

            social_links_data = [
                {
                    "id": link.id,
                    "platform__label": link.platform.label,
                    "platform__slug": link.platform.slug,
                    "platform__icon_slug": link.platform.icon_slug,
                    "url": link.url,
                    "handle_display": link.handle_display,
                    "is_primary": link.is_primary,
                    "is_verified": link.is_verified,
                }
                for link in c.social_links.select_related("platform").all()
            ]
            video_slugs = {"youtube", "odysee", "rumble", "blossom_mirror", "blossom"}
            has_video = any(sl["platform__slug"] in video_slugs for sl in social_links_data)
            audio_slugs = {
                "bandcamp",
                "spotify",
                "soundcloud",
                "apple_music",
                "rss_feed",
                "blossom_mirror",
                "blossom",
            }
            audio_keywords = ("music", "podcast")
            has_audio = any(sl["platform__slug"] in audio_slugs for sl in social_links_data) or any(
                any(kw in (t["slug"].lower() + " " + t["label"].lower()) for kw in audio_keywords)
                for t in c_tags_serialized
            ) or any(
                any(
                    kw in (cat["slug"].lower() + " " + cat["label"].lower())
                    for kw in audio_keywords
                )
                for cat in c.categories.values("label", "slug")
            )
            art_keywords = ("visual", "art", "photography", "dance")
            has_art = bool(c.avatar_blossom_hash) or any(
                any(kw in (t["slug"].lower() + " " + t["label"].lower()) for kw in art_keywords)
                for t in c_tags_serialized
            ) or any(
                any(kw in (cat["slug"].lower() + " " + cat["label"].lower()) for kw in art_keywords)
                for cat in c.categories.values("label", "slug")
            )

            is_claimed_owner = False
            req_user = getattr(self.request, "user", None)
            if req_user and req_user.is_authenticated and c.claimed_by_did:
                user_ids = {
                    req_user.username,
                    getattr(req_user, "did", None),
                    f"nostr:{req_user.username}",
                }
                if c.claimed_by_did in user_ids or any(
                    c.claimed_by_did.endswith(u) for u in user_ids if u
                ):
                    is_claimed_owner = True

            pillar_tag = next((t for t in c.tags.all() if t.tier == "PILLAR"), None)
            pillar_name = (
                (pillar_tag.label or pillar_tag.slug).upper()
                if pillar_tag
                else (c.categories.first().label.upper() if c.categories.exists() else None)
            )
            words = [w for w in c.name.split() if w]
            initials = (
                "".join(w[0] for w in words[:2]).upper()
                if words
                else (c.name[:2].upper() if c.name else "CL")
            )

            creators_context.append({
                "id": c.pk,
                "name": c.name,
                "initials": initials,
                "pillar": pillar_name,
                "bio_summary": c.bio.strip() if c.bio else "",
                "is_claimed_owner": is_claimed_owner,
                "slug_or_handle": c.slug_or_handle,
                "has_video_links": has_video,
                "has_audio_links": has_audio,
                "has_art_media": has_art,
                "member_ids_list": [str(m.pk) for m in c.members.all()],
                "entity_kind": c.entity_kind,
                "entity_kind_display": c.get_entity_kind_display(),
                "lifecycle_status": c.lifecycle_status,
                "lifecycle_status_display": c.get_lifecycle_status_display(),
                "successor_to": (
                    {
                        "id": str(c.successor_to.pk),
                        "name": c.successor_to.name,
                        "entity_kind": c.successor_to.entity_kind,
                        "lifecycle_status": c.successor_to.lifecycle_status,
                    }
                    if c.successor_to
                    else None
                ),
                "successors": [
                    {
                        "id": str(s.pk),
                        "name": s.name,
                        "entity_kind": s.entity_kind,
                        "lifecycle_status": s.lifecycle_status,
                    }
                    for s in c.successors.all()
                ],
                "members": [
                    {
                        "id": str(m.pk),
                        "name": m.name,
                        "entity_kind": m.entity_kind,
                        "lifecycle_status": m.lifecycle_status,
                    }
                    for m in c.members.all()
                ],
                "ensembles": [
                    {
                        "id": str(e.pk),
                        "name": e.name,
                        "entity_kind": e.entity_kind,
                        "lifecycle_status": e.lifecycle_status,
                    }
                    for e in c.ensembles.all()
                ],
                "bio": c.bio,
                "avatar_url": c.avatar_url,
                "avatar_blossom_hash": c.avatar_blossom_hash,
                "is_verified": c.is_verified,
                "claimed_by_did": c.claimed_by_did,
                "vote_count": c.vote_count,
                "total_regional_votes": getattr(c, "total_regional_votes", 0),
                "num_one_placements": getattr(c, "num_one_placements", 0),
                "dominance_ratio": getattr(c, "dominance_ratio", None),
                "conviction_score": getattr(c, "conviction_score", 0),
                "avg_priority": (
                    round(c.avg_ranked_priority, 1)
                    if getattr(c, "avg_ranked_priority", None) is not None
                    else None
                ),
                "checked": c.pk in user_votes,
                "priority": user_priority,
                "tier_label": _tier_label(user_priority),
                "show_unranked_divider": show_unranked_divider,
                "preview": get_creator_preview(
                    c.social_links.select_related("platform").all()
                ),
                "created_by": c.created_by,
                "upstream_aliases": c.upstream_aliases or [],
                "is_disputed": c.is_disputed,
                "previous_slugs": c.previous_slugs or [],
                "name_proposals": proposals_by_creator.get(c.pk, []),
                "social_links": social_links_data,
                "ordered_links": social_links_data,
                "tags": c_tags_serialized,
                "categories": list(
                    c.categories.values("label", "slug")
                ),
            })

        ctx["page_obj"] = page_obj
        ctx["creators"] = creators_context
        ctx["is_authenticated"] = self.request.user.is_authenticated
        ctx["ingest_form"] = CreatorSuggestionForm()
        ctx["subject_categories"] = SubjectCategory.objects.all()
        ctx["subject_tags"] = SubjectTag.objects.all()
        ctx["pillar_tags"] = SubjectTag.objects.filter(tier="PILLAR")
        ctx["active_subject"] = pillar_slug or tag_slug or subject_slug or ""
        ctx["active_subject_slug"] = subject_slug or ""
        ctx["active_tag_slug"] = tag_slug or ""
        ctx["active_pillar_slug"] = pillar_slug or ""
        ctx["active_sort"] = sort
        ctx["active_view"] = view_mode
        ctx["registry_unranked_count"] = registry_unranked_count
        ctx["active_footprint"] = active_footprint
        ctx["active_lifecycle"] = lifecycle
        ctx["show_base_url"] = getattr(
            settings, "SHOW_BASE_URL", "https://show.iyou.me"
        ).rstrip("/")
        ctx["muse_base_url"] = getattr(
            settings, "MUSE_BASE_URL", "https://muse.iyou.me"
        ).rstrip("/")
        ctx["life_base_url"] = getattr(
            settings, "LIFE_BASE_URL", "https://life.iyou.me"
        ).rstrip("/")
        if self.request.user.is_staff:
            ctx["all_creators_options"] = list(
                Creator.objects.values("id", "name").order_by("name")
            )
        else:
            ctx["all_creators_options"] = []
        return ctx


class ToggleTagAttestationView(LoginRequiredMixin, View):
    def post(self, request, creator_id, tag_slug):
        creator = get_object_or_404(Creator, pk=creator_id)
        tag = get_object_or_404(SubjectTag, slug=tag_slug)

        with transaction.atomic():
            attestation = CreatorTagAttestation.objects.filter(
                creator=creator, tag=tag, user=request.user
            ).first()

            if attestation:
                attestation.delete()
                status_str = "removed"
            else:
                CreatorTagAttestation.objects.create(
                    creator=creator, tag=tag, user=request.user
                )
                status_str = "added"

            count = CreatorTagAttestation.objects.filter(
                creator=creator, tag=tag
            ).count()

            # If consensus threshold (>=3) reached, promote to creator.tags
            if count >= 3:
                creator.tags.add(tag)

            is_verified = creator.tags.filter(pk=tag.pk).exists()

        return JsonResponse(
            {
                "valid": True,
                "status": status_str,
                "attestation_count": count,
                "is_verified": is_verified,
                "tag_slug": tag.slug,
                "tag_label": tag.label,
            }
        )


class BatchReorderRegistryView(LoginRequiredMixin, View):
    def post(self, request):
        body = {}
        if request.content_type == "application/json":
            try:
                body = json.loads(request.body)
            except (ValueError, AttributeError):
                body = {}
        body.update({k: v for k, v in request.POST.items()})

        ranked_ids = body.get("ranked_ids")
        if isinstance(ranked_ids, list):
            # Tier/podium mode: only the explicitly ranked creators receive a
            # sequential 1..K weight. Every other vote — in particular the
            # unranked pool — is left untouched at priority = None.
            ranked = _clean_uuid_list(ranked_ids)
            with transaction.atomic():
                updated_count = 0
                for index, creator_id in enumerate(ranked, start=1):
                    updated_count += CuratorVote.objects.filter(
                        user=request.user, creator_id=creator_id
                    ).update(priority=index)
            return JsonResponse({
                "valid": True,
                "count": len(ranked),
                "updated_count": updated_count,
                "ranked_ids": ranked,
            })

        order = body.get("order")
        if not isinstance(order, list):
            return JsonResponse(
                {"valid": False, "error": "Expected 'ranked_ids' or 'order' array."},
                status=400,
            )

        # Legacy "order" mode: normalize every one of the curator's votes to a
        # unique 1..N priority, appending any omitted votes at the tail.
        normalized = _clean_uuid_list(order)
        for creator_id in (
            CuratorVote.objects.filter(user=request.user)
            .exclude(creator_id__in=normalized)
            .order_by("priority", "created_at")
            .values_list("creator_id", flat=True)
        ):
            normalized.append(str(creator_id))

        with transaction.atomic():
            updated_count = 0
            for index, creator_id in enumerate(normalized, start=1):
                updated = CuratorVote.objects.filter(
                    user=request.user, creator_id=creator_id
                ).update(priority=index)
                updated_count += updated

        return JsonResponse(
            {
                "valid": True,
                "count": len(normalized),
                "updated_count": updated_count,
            }
        )


@method_decorator(login_required, name="dispatch")
class SetVoteTierView(View):
    """Assign a podium weight or tier bucket to one of the curator's votes."""

    def post(self, request):
        body = {}
        if request.content_type == "application/json":
            try:
                body = json.loads(request.body)
            except (ValueError, AttributeError):
                body = {}
        body.update({k: v for k, v in request.POST.items()})

        creator_id = body.get("creator_id")
        tier = body.get("tier")

        if not creator_id:
            return JsonResponse(
                {"valid": False, "error": "creator_id is required."}, status=400
            )
        try:
            uuid.UUID(str(creator_id))
        except (TypeError, ValueError, AttributeError):
            return JsonResponse(
                {"valid": False, "error": "Invalid creator_id."}, status=400
            )

        if tier == "crown":
            priority = 1
        elif tier == "top":
            priority = 2
        elif tier == "mid":
            priority = 5
        elif tier == "unranked":
            priority = None
        else:
            try:
                priority = int(tier)
            except (TypeError, ValueError):
                return JsonResponse(
                    {"valid": False, "error": "Invalid tier."}, status=400
                )
            if priority < 1:
                return JsonResponse(
                    {"valid": False, "error": "Explicit priority must be >= 1."},
                    status=400,
                )

        try:
            vote = CuratorVote.objects.get(
                user=request.user, creator_id=creator_id
            )
        except CuratorVote.DoesNotExist:
            return JsonResponse(
                {"valid": False, "error": "Vote not found."}, status=404
            )

        with transaction.atomic():
            if priority == 1:
                # A single crown slot per curator: the previous #1 becomes Top.
                CuratorVote.objects.filter(
                    user=request.user, priority=1
                ).exclude(pk=vote.pk).update(priority=2)
            vote.priority = priority
            vote.save(update_fields=["priority"])

        return JsonResponse({
            "valid": True,
            "creator_id": str(vote.creator_id),
            "priority": vote.priority,
            "tier_label": _tier_label(vote.priority),
        })


class ExportRegistryView(LoginRequiredMixin, View):
    def get(self, request):
        votes = CuratorVote.objects.filter(user=request.user).select_related(
            "creator"
        ).prefetch_related(
            "creator__categories",
            "creator__tags",
            "creator__social_links__platform",
        )

        fmt = request.GET.get("format", "json")
        if fmt == "nostr_30024":
            from .nostr import serialize_curator_registry_event

            event = serialize_curator_registry_event(request.user, votes)
            return JsonResponse(event)

        registry = []
        for vote in votes:
            creator = vote.creator
            registry.append({
                "creator_id": str(creator.pk),
                "name": creator.name,
                "bio": creator.bio,
                "avatar_url": creator.avatar_url,
                "avatar_blossom_hash": creator.avatar_blossom_hash,
                "is_verified": creator.is_verified,
                "claimed_by_did": creator.claimed_by_did,
                "priority": vote.priority,
                "vote_country": vote.vote_country,
                "vote_state": vote.vote_state,
                "vote_locality": vote.vote_locality,
                "categories": [
                    {"label": cat.label, "slug": cat.slug}
                    for cat in creator.categories.all()
                ],
                "tags": [
                    {"label": tag.label, "slug": tag.slug, "tier": tag.tier}
                    for tag in creator.tags.all()
                ],
            })
        return JsonResponse({
            "registry": registry,
            "exported_at": __import__("datetime").datetime.now().isoformat(),
            "app": "iyou_clar",
        })


class NostrCurationPayloadView(LoginRequiredMixin, View):
    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({"valid": False, "error": "Authentication required"}, status=401)
        return super().dispatch(request, *args, **kwargs)

    def get(self, request):
        votes = CuratorVote.objects.filter(user=request.user).select_related(
            "creator"
        ).prefetch_related(
            "creator__tags",
            "creator__categories",
            "creator__social_links__platform",
        )
        relays = getattr(
            settings,
            "NOSTR_RELAYS",
            ["wss://relay.iyou.me", "ws://127.0.0.1:9003"],
        )
        event = build_unsigned_curation_event(request.user, votes)
        return JsonResponse({
            "valid": True,
            "event": event,
            "relays": relays,
        })


class ImportNostrRegistryView(LoginRequiredMixin, View):
    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({"valid": False, "error": "Authentication required"}, status=401)
        return super().dispatch(request, *args, **kwargs)

    def post(self, request):
        if request.content_type == "application/json" and request.body:
            try:
                body = json.loads(request.body)
            except Exception:
                return JsonResponse({"valid": False, "error": "Invalid JSON"}, status=400)
        else:
            body = request.POST

        npub_or_hex = (body.get("npub_or_hex") or "").strip()
        mode = (body.get("mode") or "preview").strip().lower()

        if not npub_or_hex:
            return JsonResponse({"valid": False, "error": "npub_or_hex is required"}, status=400)

        try:
            pubkey_hex = decode_npub(npub_or_hex).lower()
        except Exception as e:
            return JsonResponse({"valid": False, "error": f"Invalid pubkey/npub: {e}"}, status=400)

        if len(pubkey_hex) != 64 or not all(c in "0123456789abcdef" for c in pubkey_hex):
            return JsonResponse({"valid": False, "error": "Invalid 64-char hex pubkey"}, status=400)

        result = fetch_curator_nostr_list(pubkey_hex)
        if not result:
            return JsonResponse(
                {"valid": False, "error": "No Kind 30024 curation event found for this pubkey"},
                status=404,
            )

        matched_creators = result.get("matched_creators", [])
        unmatched_entries = result.get("unmatched_entries", [])

        if mode == "preview":
            matched_serializable = []
            for m in matched_creators:
                matched_serializable.append({
                    "id": m["id"],
                    "handle": m["handle"],
                    "canonical_name": m["canonical_name"],
                    "avatar_url": m["avatar_url"],
                    "avatar_blossom_hash": m["avatar_blossom_hash"],
                    "pillar": m["pillar"],
                    "lifecycle_status": m["lifecycle_status"],
                    "is_verified": m["is_verified"],
                })

            return JsonResponse({
                "valid": True,
                "curator_pubkey": pubkey_hex,
                "event_created_at": result.get("event_created_at"),
                "matched": matched_serializable,
                "unmatched": unmatched_entries,
            })

        elif mode == "commit":
            creator_ids_filter = body.get("creator_ids")
            if creator_ids_filter and isinstance(creator_ids_filter, list):
                allowed_ids = set(str(cid) for cid in creator_ids_filter)
                target_creators = [
                    m["creator"] for m in matched_creators if str(m["id"]) in allowed_ids
                ]
            else:
                target_creators = [m["creator"] for m in matched_creators]

            user_existing_votes = set(
                CuratorVote.objects.filter(user=request.user).values_list("creator_id", flat=True)
            )
            max_priority = (
                CuratorVote.objects.filter(user=request.user).aggregate(m=Max("priority"))["m"]
                or 0
            )

            added_count = 0
            already_in_registry = 0
            next_priority = max_priority + 1

            locality = getattr(request, "locality", {})
            country = locality.get("country") if isinstance(locality, dict) else None
            state = locality.get("state") if isinstance(locality, dict) else None
            loc = locality.get("locality") if isinstance(locality, dict) else None

            with transaction.atomic():
                for creator in target_creators:
                    if creator.id in user_existing_votes:
                        already_in_registry += 1
                        continue
                    _, created = CuratorVote.objects.get_or_create(
                        user=request.user,
                        creator=creator,
                        defaults={
                            "priority": next_priority,
                            "vote_country": country,
                            "vote_state": state,
                            "vote_locality": loc,
                        },
                    )
                    if created:
                        user_existing_votes.add(creator.id)
                        next_priority += 1
                        added_count += 1
                    else:
                        already_in_registry += 1

            return JsonResponse({
                "valid": True,
                "added_count": added_count,
                "already_in_registry": already_in_registry,
            })

        return JsonResponse({"valid": False, "error": f"Invalid mode '{mode}'"}, status=400)


class ToggleVoteView(LoginRequiredMixin, View):
    def post(self, request, creator_id):
        try:
            creator = Creator.objects.get(pk=creator_id)
        except Creator.DoesNotExist:
            return JsonResponse(
                {"valid": False, "error": "Creator not found"}, status=404
            )

        body = {}
        if request.content_type == "application/json":
            try:
                body = json.loads(request.body)
            except (ValueError, AttributeError):
                body = {}
        body.update({k: v for k, v in request.POST.items()})

        priority_raw = body.get("priority")
        priority = int(priority_raw) if priority_raw is not None else None

        signature = body.get("signature") or ""
        pubkey = body.get("pubkey") or ""

        if not settings.DEBUG:
            payload_for_sig = {
                "creator_id": str(creator_id),
                "priority": priority if priority is not None else "",
            }
            if not verify_attestation_signature(pubkey, signature, payload_for_sig):
                return JsonResponse(
                    {
                        "valid": False,
                        "error": "Cryptographic attestation signature verification failed.",
                    },
                    status=400,
                )

        locality = getattr(request, "locality", {})
        vote_country = locality.get("country")
        vote_state = locality.get("state")
        vote_locality = locality.get("locality")

        with transaction.atomic():
            vote = CuratorVote.objects.filter(
                user=request.user, creator=creator
            ).first()
            if vote is not None:
                if priority is not None:
                    vote.vote_country = vote_country
                    vote.vote_state = vote_state
                    vote.vote_locality = vote_locality
                    vote.priority = priority
                    vote.signature = signature
                    vote.pubkey = pubkey
                    vote.save(update_fields=[
                        "vote_country", "vote_state", "vote_locality",
                        "priority", "signature", "pubkey",
                    ])
                    checked = True
                else:
                    vote.delete()
                    checked = False
            else:
                CuratorVote.objects.create(
                    user=request.user,
                    creator=creator,
                    vote_country=vote_country,
                    vote_state=vote_state,
                    vote_locality=vote_locality,
                    priority=priority,
                    signature=signature,
                    pubkey=pubkey,
                )
                checked = True

        new_total = CuratorVote.objects.filter(creator=creator).count()
        return JsonResponse(
            {"valid": True, "checked": checked, "new_total": new_total}
        )


class IngestCreatorView(FormView):
    template_name = "core/leaderboard.html"
    form_class = CreatorSuggestionForm

    def form_valid(self, form):
        creator = form.save()

        add_to_reg_raw = self.request.POST.get("add_to_registry")
        if add_to_reg_raw is not None:
            add_to_registry = str(add_to_reg_raw).lower() not in (
                "false", "0", "off", "no"
            )
        else:
            add_to_registry = True

        voted = False
        if self.request.user.is_authenticated and add_to_registry:
            locality = getattr(self.request, "locality", {})
            country = locality.get("country")
            state = locality.get("state")
            loc = locality.get("locality")

            priority_raw = self.request.POST.get("priority")
            priority = None
            if priority_raw is not None and str(priority_raw).strip():
                try:
                    priority = int(priority_raw)
                except ValueError:
                    priority = None

            if priority is None:
                max_priority = (
                    CuratorVote.objects.filter(user=self.request.user).aggregate(
                        m=Max("priority")
                    )["m"]
                    or 0
                )
                priority = max_priority + 1

            CuratorVote.objects.get_or_create(
                user=self.request.user,
                creator=creator,
                defaults={
                    "priority": priority,
                    "vote_country": country,
                    "vote_state": state,
                    "vote_locality": loc,
                },
            )
            voted = True

        return JsonResponse(
            {
                "valid": True,
                "creator_id": str(creator.pk),
                "name": creator.name,
                "voted": voted,
            }
        )

    def form_invalid(self, form):
        errors = {field: errs for field, errs in form.errors.items()}
        return JsonResponse({"valid": False, "errors": errors}, status=400)


class ClaimView(LoginRequiredMixin, View):
    def post(self, request, creator_id):
        creator = get_object_or_404(Creator, pk=creator_id)
        if creator.lifecycle_status in ("IN_MEMORIAM", "DEFUNCT_ARCHIVAL"):
            status_desc = creator.get_lifecycle_status_display().lower()
            return JsonResponse(
                {
                    "valid": False,
                    "error": f"Ownership claims are locked for {status_desc} profiles.",
                },
                status=403,
            )
        if creator.claimed_by_did is not None:
            return JsonResponse(
                {
                    "valid": False,
                    "error": "This listing is already claimed.",
                },
                status=409,
            )
        return JsonResponse(
            {
                "valid": True,
                "verification_token": creator.verification_token,
                "instructions": (
                    f"Append the following token to your public bio on one of "
                    f"your linked platforms, then call the verify endpoint: "
                    f"{creator.verification_token}"
                ),
            }
        )


class NostrClaimVerifyView(LoginRequiredMixin, View):
    def post(self, request, creator_id):
        creator = get_object_or_404(Creator, pk=creator_id)
        if creator.lifecycle_status in ("IN_MEMORIAM", "DEFUNCT_ARCHIVAL"):
            status_desc = creator.get_lifecycle_status_display().lower()
            return JsonResponse(
                {
                    "valid": False,
                    "error": f"Ownership claims are locked for {status_desc} profiles.",
                },
                status=403,
            )
        if creator.claimed_by_did is not None:
            return JsonResponse(
                {"valid": False, "error": "This listing is already claimed."},
                status=409,
            )

        body = {}
        if request.content_type == "application/json":
            try:
                body = json.loads(request.body)
            except (ValueError, AttributeError):
                body = {}
        body.update({k: v for k, v in request.POST.items()})

        pubkey = body.get("pubkey") or ""
        signature = body.get("signature") or ""
        challenge = body.get("challenge") or creator.verification_token
        signed_event = body.get("signed_event")

        if signed_event and isinstance(signed_event, dict):
            event_pubkey = signed_event.get("pubkey", "")
            event_sig = signed_event.get("sig", "")
            event_id = signed_event.get("id", "")
            event_tags = signed_event.get("tags", [])
            event_content = signed_event.get("content", "")

            has_challenge = (
                event_content == str(creator.verification_token)
                or any(
                    len(t) >= 2 and t[0] == "challenge" and t[1] == str(creator.verification_token)
                    for t in event_tags
                )
            )
            if not has_challenge:
                return JsonResponse(
                    {
                        "valid": False,
                        "error": "Signed event does not contain the required challenge token.",
                    },
                    status=400,
                )

            from .nostr import verify_schnorr

            try:
                if not verify_schnorr(event_pubkey, event_sig, bytes.fromhex(event_id)):
                    return JsonResponse(
                        {
                            "valid": False,
                            "error": "Cryptographic Schnorr signature on event failed.",
                        },
                        status=400,
                    )
            except Exception as exc:
                return JsonResponse(
                    {"valid": False, "error": f"Invalid signature: {exc}"}, status=400
                )

            pubkey = event_pubkey
            signature = event_sig
        else:
            if not pubkey or not signature or not challenge:
                return JsonResponse(
                    {"valid": False, "error": "Missing pubkey, signature, or challenge token."},
                    status=400,
                )

            if str(challenge) != str(creator.verification_token):
                return JsonResponse(
                    {"valid": False, "error": "Invalid verification challenge token."},
                    status=400,
                )

            from .nostr import verify_nostr_claim_signature

            if not verify_nostr_claim_signature(pubkey, challenge, signature):
                return JsonResponse(
                    {
                        "valid": False,
                        "error": "Cryptographic Schnorr signature verification failed.",
                    },
                    status=400,
                )

        pubkey_hex = decode_npub(pubkey)
        did_identifier = f"nostr:{pubkey_hex}"

        with transaction.atomic():
            creator.is_verified = True
            creator.claimed_by_did = did_identifier
            creator.verification_token = ""
            creator.save(update_fields=["is_verified", "claimed_by_did", "verification_token"])

        return JsonResponse(
            {
                "valid": True,
                "verified": True,
                "claimed_by": creator.claimed_by_did,
                "creator_id": str(creator.pk),
            }
        )



class VerifyView(LoginRequiredMixin, View):
    def post(self, request, creator_id):
        creator = get_object_or_404(Creator, pk=creator_id)

        if creator.lifecycle_status in ("IN_MEMORIAM", "DEFUNCT_ARCHIVAL"):
            status_desc = creator.get_lifecycle_status_display().lower()
            return JsonResponse(
                {
                    "valid": False,
                    "error": f"Ownership claims are locked for {status_desc} profiles.",
                },
                status=403,
            )

        if creator.claimed_by_did is not None:
            return JsonResponse(
                {"valid": False, "error": "Listing is already claimed."},
                status=409,
            )

        social_link = creator.social_links.first()
        if social_link is None:
            return JsonResponse(
                {
                    "valid": False,
                    "error": "Creator has no social links to verify against.",
                },
                status=400,
            )

        url = social_link.url
        token = creator.verification_token

        if settings.DEBUG:
            page_text = _mock_scrape_bio(url)
            token_found = token in page_text
        else:
            try:
                token_found = verify_token_in_profile(url, token)
            except Exception:
                return JsonResponse(
                    {
                        "valid": False,
                        "error": (
                            "Target platform profile could not be reached. "
                            "Verify link accessibility."
                        ),
                    },
                    status=503,
                )

        if token_found:
            with transaction.atomic():
                creator.is_verified = True
                creator.claimed_by_did = request.user.username
                creator.verification_token = ""
                creator.save(
                    update_fields=["is_verified", "claimed_by_did", "verification_token"]
                )
            return JsonResponse(
                {
                    "valid": True,
                    "verified": True,
                    "claimed_by": creator.claimed_by_did,
                }
            )

        return JsonResponse(
            {
                "valid": False,
                "error": "Verification token not found in the scraped profile.",
            },
            status=400,
        )


class CreatorLineageUpdateView(LoginRequiredMixin, View):
    def post(self, request, creator_id):
        creator = get_object_or_404(Creator, pk=creator_id)

        # Authorization: is_staff or verified claim owner when ACTIVE
        is_staff = request.user.is_staff
        is_owner = False
        if creator.lifecycle_status == "ACTIVE" and (
            creator.is_verified or creator.claimed_by_did
        ):
            user_identities = {
                request.user.username,
                getattr(request.user, "did", None),
                f"nostr:{request.user.username}",
            }
            if creator.claimed_by_did in user_identities or any(
                creator.claimed_by_did and creator.claimed_by_did.endswith(u)
                for u in user_identities
                if u
            ):
                is_owner = True

        if not (is_staff or is_owner):
            return JsonResponse(
                {
                    "valid": False,
                    "error": "Unauthorized. Staff or active verified owner permissions required.",
                },
                status=403,
            )

        # Parse request data (JSON or Form)
        if request.content_type == "application/json" or (
            request.body and request.body.strip().startswith(b"{")
        ):
            try:
                data = json.loads(request.body.decode("utf-8"))
            except Exception:
                return JsonResponse(
                    {"valid": False, "error": "Invalid JSON payload."},
                    status=400,
                )
        else:
            data = request.POST

        update_fields = []

        # 1. entity_kind
        if "entity_kind" in data:
            entity_kind = data.get("entity_kind")
            valid_kinds = dict(Creator.ENTITY_KIND_CHOICES)
            if entity_kind not in valid_kinds:
                return JsonResponse(
                    {
                        "valid": False,
                        "error": f"Invalid entity_kind. Choices: {list(valid_kinds.keys())}",
                    },
                    status=400,
                )
            creator.entity_kind = entity_kind
            update_fields.append("entity_kind")

        # 2. lifecycle_status
        if "lifecycle_status" in data:
            lifecycle_status = data.get("lifecycle_status")
            valid_statuses = dict(Creator.LIFECYCLE_STATUS_CHOICES)
            if lifecycle_status not in valid_statuses:
                choices_str = ", ".join(valid_statuses.keys())
                return JsonResponse(
                    {
                        "valid": False,
                        "error": f"Invalid lifecycle_status. Choices: {choices_str}",
                    },
                    status=400,
                )
            creator.lifecycle_status = lifecycle_status
            update_fields.append("lifecycle_status")

        # 3. successor_to_id
        if "successor_to_id" in data:
            succ_id = data.get("successor_to_id")
            if not succ_id or str(succ_id).strip().lower() in ("", "none", "null"):
                creator.successor_to = None
                update_fields.append("successor_to")
            else:
                try:
                    succ_uuid = uuid.UUID(str(succ_id).strip())
                except (ValueError, TypeError):
                    return JsonResponse(
                        {"valid": False, "error": "Invalid successor_to_id UUID."},
                        status=400,
                    )

                if succ_uuid == creator.pk:
                    return JsonResponse(
                        {
                            "valid": False,
                            "error": "Creator cannot be a successor to itself.",
                        },
                        status=400,
                    )

                successor_creator = Creator.objects.filter(pk=succ_uuid).first()
                if not successor_creator:
                    return JsonResponse(
                        {"valid": False, "error": "Successor creator not found."},
                        status=404,
                    )

                creator.successor_to = successor_creator
                update_fields.append("successor_to")

        if update_fields:
            creator.save(update_fields=update_fields)

        # 4. member_ids (ManyToManyField)
        if "member_ids" in data:
            if hasattr(data, "getlist") and not isinstance(data, dict):
                raw_members = data.getlist("member_ids")
            else:
                raw_members = data.get("member_ids")

            if isinstance(raw_members, str):
                raw_members = [m.strip() for m in raw_members.split(",") if m.strip()]
            elif not isinstance(raw_members, list):
                raw_members = []

            member_uuids = []
            for m in raw_members:
                if not m:
                    continue
                try:
                    m_uuid = uuid.UUID(str(m).strip())
                    if m_uuid != creator.pk:
                        member_uuids.append(m_uuid)
                except (ValueError, TypeError):
                    pass

            members_qs = Creator.objects.filter(pk__in=member_uuids)
            creator.members.set(members_qs)

        return JsonResponse(
            {
                "valid": True,
                "creator_id": str(creator.id),
                "name": creator.name,
                "entity_kind": creator.entity_kind,
                "lifecycle_status": creator.lifecycle_status,
                "successor_to": (
                    {
                        "id": str(creator.successor_to.id),
                        "name": creator.successor_to.name,
                    }
                    if creator.successor_to
                    else None
                ),
                "members": [
                    {"id": str(m.id), "name": m.name}
                    for m in creator.members.all()
                ],
            }
        )


class CuratorPublicRosterView(TemplateView):
    template_name = "core/curator_roster.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        handle = kwargs.get("handle")
        did = kwargs.get("did")

        curator_user = None
        display_handle = ""

        if handle:
            clean_handle = handle.lstrip("@").strip()
            curator_user = (
                UserModel.objects.filter(
                    Q(username__iexact=handle.strip())
                    | Q(username__iexact=clean_handle)
                    | Q(username__iexact=f"@{clean_handle}")
                    | Q(username__iexact=f"did:key:{clean_handle}")
                    | Q(username__iexact=f"nostr:{clean_handle}")
                ).first()
            )
            display_handle = clean_handle
        elif did:
            clean_did = did.strip()
            curator_user = (
                UserModel.objects.filter(
                    Q(username__iexact=clean_did)
                    | Q(username__iexact=clean_did.removeprefix("nostr:"))
                    | Q(username__iexact=clean_did.removeprefix("did:key:"))
                ).first()
            )
            display_handle = clean_did

        if not curator_user:
            raise Http404("Curator not found.")

        pillar_slug = self.request.GET.get("pillar")
        tag_slug = self.request.GET.get("tag")

        votes_qs = (
            CuratorVote.objects.filter(user=curator_user)
            .select_related("creator__successor_to")
            .prefetch_related(
                "creator__tags",
                "creator__categories",
                "creator__social_links__platform",
                "creator__successors",
                "creator__members",
                "creator__ensembles",
            )
        )

        if pillar_slug:
            votes_qs = votes_qs.filter(
                creator__tags__slug=pillar_slug, creator__tags__tier="PILLAR"
            )
        elif tag_slug:
            votes_qs = votes_qs.filter(creator__tags__slug=tag_slug)

        votes = list(
            votes_qs.order_by(
                F("priority").asc(nulls_last=True),
                "created_at",
            )
        )

        creator_ids = [v.creator_id for v in votes]
        creator_stats = {
            c.id: c
            for c in Creator.objects.filter(id__in=creator_ids).annotate(
                total_votes=Count("votes", distinct=True),
                one_votes=Count("votes", filter=Q(votes__priority=1), distinct=True),
            )
        }

        proposals_by_creator = {}
        if creator_ids:
            pending_props = CreatorNameProposal.objects.filter(
                creator_id__in=creator_ids, status="PENDING"
            ).prefetch_related("supporters", "proposed_by")
            user_id = self.request.user.pk if self.request.user.is_authenticated else None
            for p in pending_props:
                supporter_ids = {s.pk for s in p.supporters.all()}
                proposals_by_creator.setdefault(p.creator_id, []).append({
                    "id": str(p.id),
                    "proposed_name": p.proposed_name,
                    "proposed_by": p.proposed_by.username,
                    "supporters_count": len(supporter_ids),
                    "user_supported": (user_id in supporter_ids) if user_id else False,
                })

        creators_list = []
        for v in votes:
            c = v.creator
            stats = creator_stats.get(c.id)
            total_v = stats.total_votes if stats else 1
            one_v = stats.one_votes if stats else (1 if v.priority == 1 else 0)
            dom_ratio = round((one_v * 100.0) / total_v, 2) if total_v > 0 else 0.0

            social_links_data = [
                {
                    "id": link.id,
                    "platform__label": link.platform.label,
                    "platform__slug": link.platform.slug,
                    "platform__icon_slug": link.platform.icon_slug,
                    "url": link.url,
                    "handle_display": link.handle_display,
                    "is_primary": link.is_primary,
                    "is_verified": link.is_verified,
                }
                for link in c.social_links.select_related("platform").all()
            ]
            video_slugs = {"youtube", "odysee", "rumble", "blossom_mirror", "blossom"}
            has_video = any(sl["platform__slug"] in video_slugs for sl in social_links_data)
            audio_slugs = {
                "bandcamp",
                "spotify",
                "soundcloud",
                "apple_music",
                "rss_feed",
                "blossom_mirror",
                "blossom",
            }
            audio_keywords = ("music", "podcast")
            tag_slugs_and_labels = [f"{t.slug} {t.label}".lower() for t in c.tags.all()] + [
                f"{cat.slug} {cat.label}".lower() for cat in c.categories.all()
            ]
            has_audio = any(sl["platform__slug"] in audio_slugs for sl in social_links_data) or any(
                any(kw in s for kw in audio_keywords) for s in tag_slugs_and_labels
            )
            art_keywords = ("visual", "art", "photography", "dance")
            has_art = bool(c.avatar_blossom_hash) or any(
                any(kw in s for kw in art_keywords) for s in tag_slugs_and_labels
            )

            is_claimed_owner = False
            req_user = getattr(self.request, "user", None)
            if req_user and req_user.is_authenticated and c.claimed_by_did:
                user_ids = {
                    req_user.username,
                    getattr(req_user, "did", None),
                    f"nostr:{req_user.username}",
                }
                if c.claimed_by_did in user_ids or any(
                    c.claimed_by_did.endswith(u) for u in user_ids if u
                ):
                    is_claimed_owner = True

            pillar_tag = next((t for t in c.tags.all() if t.tier == "PILLAR"), None)
            pillar_name = (
                (pillar_tag.label or pillar_tag.slug).upper()
                if pillar_tag
                else (c.categories.first().label.upper() if c.categories.exists() else None)
            )
            words = [w for w in c.name.split() if w]
            initials = (
                "".join(w[0] for w in words[:2]).upper()
                if words
                else (c.name[:2].upper() if c.name else "CL")
            )

            creators_list.append({
                "id": c.id,
                "name": c.name,
                "initials": initials,
                "pillar": pillar_name,
                "bio_summary": c.bio.strip() if c.bio else "",
                "is_claimed_owner": is_claimed_owner,
                "entity_kind": c.entity_kind,
                "entity_kind_display": c.get_entity_kind_display(),
                "lifecycle_status": c.lifecycle_status,
                "lifecycle_status_display": c.get_lifecycle_status_display(),
                "successor_to": (
                    {
                        "id": str(c.successor_to.pk),
                        "name": c.successor_to.name,
                        "entity_kind": c.successor_to.entity_kind,
                        "lifecycle_status": c.successor_to.lifecycle_status,
                    }
                    if c.successor_to
                    else None
                ),
                "successors": [
                    {
                        "id": str(s.pk),
                        "name": s.name,
                        "entity_kind": s.entity_kind,
                        "lifecycle_status": s.lifecycle_status,
                    }
                    for s in c.successors.all()
                ],
                "members": [
                    {
                        "id": str(m.pk),
                        "name": m.name,
                        "entity_kind": m.entity_kind,
                        "lifecycle_status": m.lifecycle_status,
                    }
                    for m in c.members.all()
                ],
                "ensembles": [
                    {
                        "id": str(e.pk),
                        "name": e.name,
                        "entity_kind": e.entity_kind,
                        "lifecycle_status": e.lifecycle_status,
                    }
                    for e in c.ensembles.all()
                ],
                "member_ids_list": [str(m.pk) for m in c.members.all()],
                "slug_or_handle": c.slug_or_handle,
                "has_video_links": has_video,
                "has_audio_links": has_audio,
                "has_art_media": has_art,
                "bio": c.bio,
                "avatar_url": c.avatar_url,
                "avatar_blossom_hash": c.avatar_blossom_hash,
                "is_verified": c.is_verified,
                "claimed_by_did": c.claimed_by_did,
                "priority": v.priority,
                "num_one_placements": one_v,
                "total_votes": total_v,
                "dominance_ratio": dom_ratio,
                "preview": get_creator_preview(
                    c.social_links.select_related("platform").all()
                ),
                "created_by": c.created_by,
                "upstream_aliases": c.upstream_aliases or [],
                "is_disputed": c.is_disputed,
                "previous_slugs": c.previous_slugs or [],
                "name_proposals": proposals_by_creator.get(c.id, []),
                "tags": list(c.tags.all()),
                "categories": list(c.categories.all()),
                "social_links": social_links_data,
                "ordered_links": social_links_data,
            })

        top_picks = [c["name"] for c in creators_list[:3]]
        if top_picks:
            top_str = " · ".join([f"#{i+1} {n}" for i, n in enumerate(top_picks)])
            og_desc = (
                f"Curated by @{display_handle}: {top_str} — "
                "Curated on CLAR Sovereign Directory."
            )
        else:
            og_desc = f"Curated roster by @{display_handle} on CLAR Sovereign Directory."

        if pillar_slug:
            og_title = f"Top {pillar_slug.title()} Creators Rated by @{display_handle} on CLAR"
        elif tag_slug:
            og_title = f"Top #{tag_slug} Creators Rated by @{display_handle} on CLAR"
        else:
            og_title = f"Top Creators Rated by @{display_handle} on CLAR"

        ctx["curator_user"] = curator_user
        ctx["curator_handle"] = display_handle
        ctx["creators"] = creators_list
        ctx["total_rated"] = len(creators_list)
        ctx["active_pillar_slug"] = pillar_slug or ""
        ctx["active_tag_slug"] = tag_slug or ""
        ctx["pillar_tags"] = SubjectTag.objects.filter(tier="PILLAR")
        ctx["og_title"] = og_title
        ctx["og_description"] = og_desc
        ctx["og_type"] = "profile"
        ctx["og_url"] = self.request.build_absolute_uri()
        ctx["og_image"] = getattr(curator_user, "avatar_url", "")
        ctx["show_base_url"] = getattr(
            settings, "SHOW_BASE_URL", "https://show.iyou.me"
        ).rstrip("/")
        ctx["muse_base_url"] = getattr(
            settings, "MUSE_BASE_URL", "https://muse.iyou.me"
        ).rstrip("/")
        ctx["life_base_url"] = getattr(
            settings, "LIFE_BASE_URL", "https://life.iyou.me"
        ).rstrip("/")
        if self.request.user.is_staff:
            ctx["all_creators_options"] = list(
                Creator.objects.values("id", "name").order_by("name")
            )
        else:
            ctx["all_creators_options"] = []
        return ctx


class PublicCuratorPageView(View):
    """Public shareable curator roster page with #1 Pick spotlight and one-click import."""

    def get(self, request, username, *args, **kwargs):
        clean_username = username.lstrip("@").strip()
        curator_user = (
            UserModel.objects.filter(
                Q(username__iexact=clean_username)
                | Q(username__iexact=f"@{clean_username}")
                | Q(username__iexact=f"did:key:{clean_username}")
                | Q(username__iexact=f"nostr:{clean_username}")
            ).first()
        )
        if not curator_user:
            raise Http404(f"Curator @{clean_username} not found.")

        pillar_slug = request.GET.get("pillar")
        tag_slug = request.GET.get("tag")

        votes_qs = (
            CuratorVote.objects.filter(user=curator_user)
            .select_related("creator__successor_to")
            .prefetch_related(
                "creator__tags",
                "creator__categories",
                "creator__social_links__platform",
                "creator__successors",
                "creator__members",
                "creator__ensembles",
            )
        )

        if pillar_slug:
            votes_qs = votes_qs.filter(
                creator__tags__slug=pillar_slug, creator__tags__tier="PILLAR"
            )
        elif tag_slug:
            votes_qs = votes_qs.filter(creator__tags__slug=tag_slug)

        votes = list(
            votes_qs.order_by(
                F("priority").asc(nulls_last=True),
                "created_at",
            )
        )

        total_rated = len(votes)

        # Determine curator npub if available
        curator_npub = None
        u_name = curator_user.username
        if u_name.startswith("npub1"):
            curator_npub = u_name
        elif u_name.startswith("nostr:"):
            curator_npub = encode_npub(u_name.removeprefix("nostr:"))
        elif len(u_name) == 64 and all(c in "0123456789abcdefABCDEF" for c in u_name):
            curator_npub = encode_npub(u_name)
        else:
            for v in votes:
                if v.pubkey:
                    curator_npub = encode_npub(v.pubkey)
                    break

        video_slugs = {"youtube", "odysee", "rumble", "blossom_mirror", "blossom"}
        audio_slugs = {
            "bandcamp",
            "spotify",
            "soundcloud",
            "apple_music",
            "rss_feed",
            "blossom_mirror",
            "blossom",
        }
        audio_keywords = ("music", "podcast")
        art_keywords = ("visual", "art", "photography", "dance")

        creators_list = []
        for idx, v in enumerate(votes):
            c = v.creator
            pillar_tag = next((t for t in c.tags.all() if t.tier == "PILLAR"), None)
            pillar_name = (
                (pillar_tag.label or pillar_tag.slug).upper()
                if pillar_tag
                else (c.categories.first().label.upper() if c.categories.exists() else None)
            )
            words = [w for w in c.name.split() if w]
            initials = (
                "".join(w[0] for w in words[:2]).upper()
                if words
                else (c.name[:2].upper() if c.name else "CL")
            )

            social_links_data = [
                {
                    "id": link.id,
                    "platform__label": link.platform.label,
                    "platform__slug": link.platform.slug,
                    "platform__icon_slug": link.platform.icon_slug,
                    "url": link.url,
                    "handle_display": link.handle_display,
                    "is_primary": link.is_primary,
                    "is_verified": link.is_verified,
                }
                for link in c.social_links.select_related("platform").all()
            ]

            has_video = any(sl["platform__slug"] in video_slugs for sl in social_links_data)
            tag_slugs_and_labels = [f"{t.slug} {t.label}".lower() for t in c.tags.all()] + [
                f"{cat.slug} {cat.label}".lower() for cat in c.categories.all()
            ]
            has_audio = any(sl["platform__slug"] in audio_slugs for sl in social_links_data) or any(
                any(kw in s for kw in audio_keywords) for s in tag_slugs_and_labels
            )
            has_art = bool(c.avatar_blossom_hash) or any(
                any(kw in s for kw in art_keywords) for s in tag_slugs_and_labels
            )

            creators_list.append({
                "id": c.id,
                "name": c.name,
                "initials": initials,
                "slug_or_handle": c.slug_or_handle,
                "avatar_url": c.avatar_url,
                "avatar_blossom_hash": c.avatar_blossom_hash,
                "bio": c.bio.strip() if c.bio else "",
                "pillar": pillar_name,
                "is_verified": c.is_verified,
                "priority": v.priority,
                "rank": idx + 1,
                "platforms": [sl["platform__slug"] for sl in social_links_data[:4]],
                "social_links": social_links_data,
                "has_video_links": has_video,
                "has_audio_links": has_audio,
                "has_art_media": has_art,
                "entity_kind": c.entity_kind,
                "entity_kind_display": c.get_entity_kind_display(),
                "lifecycle_status": c.lifecycle_status,
                "lifecycle_status_display": c.get_lifecycle_status_display(),
            })

        spotlight_creator = None
        for c_entry in creators_list:
            if c_entry["priority"] == 1:
                spotlight_creator = c_entry
                break
        if not spotlight_creator and creators_list:
            spotlight_creator = creators_list[0]

        is_own_roster = request.user.is_authenticated and request.user == curator_user
        can_import = request.user.is_authenticated and not is_own_roster and total_rated > 0
        share_url = f"https://clar.iyou.me/curator/@{clean_username}/"

        ctx = {
            "curator_user": curator_user,
            "curator_handle": clean_username,
            "curator_npub": curator_npub,
            "total_rated": total_rated,
            "creators": creators_list,
            "spotlight_creator": spotlight_creator,
            "is_own_roster": is_own_roster,
            "can_import": can_import,
            "share_url": share_url,
            "og_title": f"Curated Registry by @{clean_username} · CLAR",
            "og_description": (
                f"Browse @{clean_username}'s ranked creators and cultural authorities "
                f"on the CLAR Sovereign Directory."
            ),
            "show_base_url": getattr(settings, "SHOW_BASE_URL", "https://show.iyou.me").rstrip("/"),
            "hear_base_url": getattr(
                settings,
                "HEAR_BASE_URL",
                "http://127.0.0.1:8031" if getattr(settings, "DEBUG", False) else "https://hear.iyou.me",
            ).rstrip("/"),
            "muse_base_url": getattr(settings, "MUSE_BASE_URL", "https://muse.iyou.me").rstrip("/"),
            "life_base_url": getattr(settings, "LIFE_BASE_URL", "https://life.iyou.me").rstrip("/"),
        }

        return render(request, "core/public_curator.html", ctx)

    def post(self, request, username, *args, **kwargs):
        if not request.user.is_authenticated:
            if (
                request.headers.get("x-requested-with") == "XMLHttpRequest"
                or "application/json" in request.headers.get("accept", "")
            ):
                return JsonResponse(
                    {"valid": False, "error": "Authentication required"}, status=401
                )
            messages.error(request, "Please log in to import creators into your registry.")
            return redirect("core:public_curator_page", username=username)

        clean_username = username.lstrip("@").strip()
        curator_user = (
            UserModel.objects.filter(
                Q(username__iexact=clean_username)
                | Q(username__iexact=f"@{clean_username}")
                | Q(username__iexact=f"did:key:{clean_username}")
                | Q(username__iexact=f"nostr:{clean_username}")
            ).first()
        )
        if not curator_user:
            raise Http404(f"Curator @{clean_username} not found.")

        if request.user == curator_user:
            msg = "You cannot import your own roster into your registry."
            if (
                request.headers.get("x-requested-with") == "XMLHttpRequest"
                or "application/json" in request.headers.get("accept", "")
            ):
                return JsonResponse({"valid": False, "error": msg}, status=400)
            messages.warning(request, msg)
            return redirect("core:public_curator_page", username=username)

        curator_votes = list(
            CuratorVote.objects.filter(user=curator_user)
            .select_related("creator")
            .order_by(F("priority").asc(nulls_last=True), "created_at")
        )

        user_existing_votes = set(
            CuratorVote.objects.filter(user=request.user).values_list("creator_id", flat=True)
        )
        has_existing_votes = len(user_existing_votes) > 0

        max_priority = (
            CuratorVote.objects.filter(user=request.user).aggregate(m=Max("priority"))["m"]
            or 0
        )
        if has_existing_votes:
            next_priority = max(max_priority, 1) + 1
        else:
            next_priority = 1

        locality = getattr(request, "locality", {})
        country = locality.get("country") if isinstance(locality, dict) else None
        state = locality.get("state") if isinstance(locality, dict) else None
        loc = locality.get("locality") if isinstance(locality, dict) else None

        added_count = 0
        already_count = 0

        with transaction.atomic():
            for cv in curator_votes:
                creator = cv.creator
                if creator.id in user_existing_votes:
                    already_count += 1
                    continue

                _, created = CuratorVote.objects.get_or_create(
                    user=request.user,
                    creator=creator,
                    defaults={
                        "priority": next_priority,
                        "vote_country": country,
                        "vote_state": state,
                        "vote_locality": loc,
                    },
                )
                if created:
                    user_existing_votes.add(creator.id)
                    next_priority += 1
                    added_count += 1
                else:
                    already_count += 1

        success_msg = (
            f"Successfully imported {added_count} creator{'' if added_count == 1 else 's'} "
            f"from @{clean_username} into your registry."
        )
        if already_count > 0:
            success_msg += f" ({already_count} already in your registry)."

        if (
            request.headers.get("x-requested-with") == "XMLHttpRequest"
            or "application/json" in request.headers.get("accept", "")
        ):
            return JsonResponse({
                "valid": True,
                "added_count": added_count,
                "already_count": already_count,
                "message": success_msg,
            })

        messages.success(request, success_msg)
        return redirect("core:public_curator_page", username=username)


class CuratorsIndexView(TemplateView):
    """Browsable directory of curators and their #1 picks."""

    template_name = "core/curators_index.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)

        # Query all users who have at least one CuratorVote
        curators_qs = list(
            UserModel.objects.annotate(vote_count=Count("votes", distinct=True))
            .filter(vote_count__gt=0)
            .order_by("-vote_count", "username")
        )

        curator_ids = [u.id for u in curators_qs]
        all_votes = (
            CuratorVote.objects.filter(user_id__in=curator_ids)
            .select_related("creator")
            .prefetch_related(
                "creator__tags",
                "creator__categories",
                "creator__social_links__platform",
            )
            .order_by(F("priority").asc(nulls_last=True), "created_at")
        )

        from collections import defaultdict

        votes_by_user = defaultdict(list)
        for v in all_votes:
            votes_by_user[v.user_id].append(v)

        curators_list = []
        for user in curators_qs:
            user_votes = votes_by_user.get(user.id, [])

            # Identify #1 pick (priority=1, or top-ranked vote)
            top_vote = next((v for v in user_votes if v.priority == 1), None)
            if not top_vote and user_votes:
                top_vote = user_votes[0]

            top_creator_data = None
            if top_vote:
                tc = top_vote.creator
                pillar_tag = next((t for t in tc.tags.all() if t.tier == "PILLAR"), None)
                pillar_name = (
                    (pillar_tag.label or pillar_tag.slug).upper()
                    if pillar_tag
                    else (tc.categories.first().label.upper() if tc.categories.exists() else None)
                )
                words = [w for w in tc.name.split() if w]
                initials = (
                    "".join(w[0] for w in words[:2]).upper()
                    if words
                    else (tc.name[:2].upper() if tc.name else "CL")
                )

                top_creator_data = {
                    "id": tc.id,
                    "name": tc.name,
                    "slug_or_handle": tc.slug_or_handle,
                    "avatar_url": tc.avatar_url,
                    "avatar_blossom_hash": tc.avatar_blossom_hash,
                    "initials": initials,
                    "bio": tc.bio.strip() if tc.bio else "",
                    "pillar": pillar_name,
                    "is_verified": tc.is_verified,
                    "priority": top_vote.priority,
                }

            # Derive curator npub if available
            curator_npub = None
            u_name = user.username
            if u_name.startswith("npub1"):
                curator_npub = u_name
            elif u_name.startswith("nostr:"):
                curator_npub = encode_npub(u_name.removeprefix("nostr:"))
            elif len(u_name) == 64 and all(c in "0123456789abcdefABCDEF" for c in u_name):
                curator_npub = encode_npub(u_name)
            else:
                for v in user_votes:
                    if v.pubkey:
                        curator_npub = encode_npub(v.pubkey)
                        break

            clean_handle = user.username.lstrip("@").strip()
            curators_list.append({
                "user": user,
                "username": clean_handle,
                "vote_count": user.vote_count,
                "curator_npub": curator_npub,
                "top_creator": top_creator_data,
                "roster_url": f"/curator/@{clean_handle}/",
            })

        ctx["curators"] = curators_list
        ctx["total_curators"] = len(curators_list)
        ctx["active_view"] = "curators"
        ctx["og_title"] = "CLAR Curators Directory — Sovereign Cultural Registrars"
        ctx["og_description"] = (
            "Discover sovereign curators, their ranked authorities, and their "
            "#1 picks on the CLAR mesh."
        )
        return ctx


def build_creator_manifest_payload(creator, request=None):
    """Builds unified OMNI-CREATOR-SPEC manifest payload for a creator."""
    primary_link = (
        creator.social_links.filter(is_primary=True).first()
        or creator.social_links.first()
    )
    derived_handle = (
        primary_link.handle_display
        if (primary_link and primary_link.handle_display)
        else f"@{creator.name.lower().replace(' ', '')}"
    )
    if not derived_handle.startswith("@"):
        derived_handle = f"@{derived_handle}"

    from .verifier import get_creator_nostr_pubkey

    nostr_pubkey = get_creator_nostr_pubkey(creator)
    clean_handle = creator.slug_or_handle.lstrip("@").strip().lower()
    nip05 = f"{clean_handle}@clar.iyou.me" if (nostr_pubkey and creator.is_verified) else None

    pillar_tag = creator.tags.filter(tier="PILLAR").first()
    subgenre_tag = creator.tags.filter(tier="SUBGENRE").first()
    consensus_tags = list(
        creator.get_consensus_tags().values_list("slug", flat=True)
    )

    total_curators = creator.votes.count()
    one_votes = creator.votes.filter(priority=1).count()
    dominance_ratio = (
        round(one_votes / total_curators, 4) if total_curators > 0 else 0.0
    )

    lineage_data = {
        "successor_to": (
            {
                "id": str(creator.successor_to.id),
                "name": creator.successor_to.name,
                "entity_kind": creator.successor_to.entity_kind,
                "lifecycle_status": creator.successor_to.lifecycle_status,
            }
            if creator.successor_to
            else None
        ),
        "successors": [
            {
                "id": str(s.id),
                "name": s.name,
                "entity_kind": s.entity_kind,
                "lifecycle_status": s.lifecycle_status,
            }
            for s in creator.successors.all()
        ],
        "members": [
            {
                "id": str(m.id),
                "name": m.name,
                "entity_kind": m.entity_kind,
                "lifecycle_status": m.lifecycle_status,
            }
            for m in creator.members.all()
        ],
        "ensembles": [
            {
                "id": str(e.id),
                "name": e.name,
                "entity_kind": e.entity_kind,
                "lifecycle_status": e.lifecycle_status,
            }
            for e in creator.ensembles.all()
        ],
    }

    manifest = {
        "version": "1.0.0",
        "entity_kind": creator.entity_kind,
        "lifecycle_status": creator.lifecycle_status,
        "nip05": nip05,
        "lineage": lineage_data,
        "upstream_aliases": creator.upstream_aliases or [],
        "previous_slugs": creator.previous_slugs or [],
        "is_disputed": creator.is_disputed,
        "creator": {
            "id": str(creator.id),
            "handle": derived_handle,
            "canonical_name": creator.name,
            "entity_kind": creator.entity_kind,
            "lifecycle_status": creator.lifecycle_status,
            "lineage": lineage_data,
            "upstream_aliases": creator.upstream_aliases or [],
            "previous_slugs": creator.previous_slugs or [],
            "is_disputed": creator.is_disputed,
            "did": creator.claimed_by_did,
            "nostr_pubkey": nostr_pubkey,
            "nip05": nip05,
            "is_verified": creator.is_verified,
            "avatar": {
                "blossom_sha256": creator.avatar_blossom_hash or "",
                "fallback_url": creator.avatar_url or "",
            },
            "taxonomy": {
                "pillar": pillar_tag.slug if pillar_tag else None,
                "subgenre": subgenre_tag.slug if subgenre_tag else None,
                "consensus_tags": consensus_tags,
            },
        },
        "platforms": [
            {
                "platform_slug": sl.platform.slug,
                "is_primary": sl.is_primary,
                "is_verified": sl.is_verified,
                "url": sl.url,
                "handle_display": sl.handle_display,
            }
            for sl in creator.social_links.select_related("platform").all()
        ],
        "curation": {
            "total_attested_curators": total_curators,
            "dominance_ratio": dominance_ratio,
        },
    }
    return manifest


class CreatorManifestView(View):
    def get(self, request, creator_id=None, handle=None):
        creator = None
        if creator_id:
            creator = (
                Creator.objects.filter(pk=creator_id)
                .select_related("successor_to")
                .prefetch_related(
                    "social_links__platform",
                    "tags",
                    "categories",
                    "votes",
                    "successors",
                    "members",
                    "ensembles",
                )
                .first()
            )
        elif handle:
            clean_h = handle.lstrip("@").strip()
            link = (
                SocialLink.objects.filter(
                    Q(handle_display__iexact=handle.strip())
                    | Q(handle_display__iexact=f"@{clean_h}")
                    | Q(handle_display__iexact=clean_h)
                )
                .select_related("creator")
                .first()
            )
            if link:
                creator = link.creator
            else:
                creator = Creator.objects.filter(
                    Q(name__iexact=handle.strip()) | Q(name__iexact=clean_h)
                ).first()

            if not creator:
                # Fallback to historical slugs
                candidate = Creator.objects.filter(
                    Q(previous_slugs__icontains=f'"{clean_h}"')
                    | Q(previous_slugs__icontains=clean_h)
                ).first()
                if not candidate:
                    for c_check in Creator.objects.all():
                        if c_check.slug_or_handle.lower() == clean_h.lower():
                            candidate = c_check
                            break
                        if clean_h.lower() in [s.lower() for s in (c_check.previous_slugs or [])]:
                            candidate = c_check
                            break
                if candidate:
                    creator = candidate

            if creator:
                creator = (
                    Creator.objects.filter(pk=creator.pk)
                    .select_related("successor_to")
                    .prefetch_related(
                        "social_links__platform",
                        "tags",
                        "categories",
                        "votes",
                        "successors",
                        "members",
                        "ensembles",
                    )
                    .first()
                )

        if not creator:
            response = JsonResponse({"error": "Creator not found"}, status=404)
            response["Access-Control-Allow-Origin"] = "*"
            return response

        manifest = build_creator_manifest_payload(creator, request=request)
        response = JsonResponse(manifest)
        response["Access-Control-Allow-Origin"] = "*"
        return response

    def options(self, request, *args, **kwargs):
        response = HttpResponse(status=204)
        response["Access-Control-Allow-Origin"] = "*"
        response["Access-Control-Allow-Methods"] = "GET, OPTIONS"
        response["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
        return response


class CreatorSearchApiView(View):
    """Public read-only cross-satellite creator search & directory API (OMNI-CREATOR-SPEC-V1)."""

    def options(self, request, *args, **kwargs):
        response = HttpResponse(status=204)
        response["Access-Control-Allow-Origin"] = "*"
        response["Access-Control-Allow-Methods"] = "GET, OPTIONS"
        response["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
        return response

    def get(self, request, *args, **kwargs):
        qs = (
            Creator.objects.all()
            .select_related("successor_to")
            .prefetch_related(
                "social_links__platform",
                "tags",
                "categories",
                "votes",
            )
            .annotate(
                total_attested_curators=Count("votes", distinct=True),
                number_one_picks=Count("votes", filter=Q(votes__priority=1), distinct=True),
            )
        )

        # 1. q: case-insensitive substring match
        q = request.GET.get("q", "").strip()
        if q:
            clean_q = q.lstrip("@").strip()
            q_filter = (
                Q(name__icontains=q)
                | Q(bio__icontains=q)
                | Q(social_links__handle_display__icontains=clean_q)
                | Q(social_links__url__icontains=q)
                | Q(upstream_aliases__icontains=clean_q)
            )
            if clean_q and clean_q != q:
                q_filter |= Q(name__icontains=clean_q) | Q(upstream_aliases__icontains=clean_q)
            if "-" in clean_q or "_" in clean_q:
                spaced = clean_q.replace("-", " ").replace("_", " ")
                q_filter |= Q(name__icontains=spaced) | Q(upstream_aliases__icontains=spaced)
            qs = qs.filter(q_filter)

        # 2. pillar: filter by pillar slug/label
        pillar = request.GET.get("pillar", "").strip()
        if pillar:
            pillar_clean = pillar.lower()
            pillar_filter = (
                Q(tags__tier="PILLAR", tags__slug__iexact=pillar_clean)
                | Q(tags__tier="PILLAR", tags__slug__icontains=pillar_clean)
                | Q(tags__tier="PILLAR", tags__label__icontains=pillar_clean)
                | Q(tags__slug__iexact=pillar_clean)
                | Q(categories__slug__iexact=pillar_clean)
                | Q(categories__slug__icontains=pillar_clean)
            )
            qs = qs.filter(pillar_filter)

        # 3. lifecycle: filter by lifecycle_status
        lifecycle = request.GET.get("lifecycle", "").strip()
        if lifecycle:
            qs = qs.filter(lifecycle_status__iexact=lifecycle.upper())

        # 4. media: optional filter (video, audio, visual)
        media = request.GET.get("media", "").strip().lower()
        if media == "video":
            video_slugs = {"youtube", "odysee", "rumble", "blossom_mirror", "blossom"}
            qs = qs.filter(
                Q(social_links__platform__slug__in=video_slugs)
                | Q(tags__slug__icontains="video")
                | Q(categories__slug__icontains="video")
            )
        elif media == "audio":
            audio_slugs = {
                "bandcamp",
                "spotify",
                "soundcloud",
                "apple_music",
                "rss_feed",
                "blossom_mirror",
                "blossom",
            }
            qs = qs.filter(
                Q(social_links__platform__slug__in=audio_slugs)
                | Q(tags__slug__icontains="music")
                | Q(tags__slug__icontains="podcast")
                | Q(categories__slug__icontains="music")
                | Q(categories__slug__icontains="podcast")
            )
        elif media in ("visual", "art"):
            art_keywords = ("visual", "art", "photography", "dance")
            art_filter = Q(avatar_blossom_hash__isnull=False) & ~Q(avatar_blossom_hash="")
            for kw in art_keywords:
                art_filter |= Q(tags__slug__icontains=kw) | Q(categories__slug__icontains=kw)
            qs = qs.filter(art_filter)

        # 5. limit: integer capped at 50 (default 20)
        try:
            limit = int(request.GET.get("limit", 20))
        except (TypeError, ValueError):
            limit = 20
        if limit < 1:
            limit = 20
        limit = min(limit, 50)

        creators = qs.distinct().order_by("-total_attested_curators", "name")[:limit]

        results = []
        for c in creators:
            handle = c.slug_or_handle
            try:
                manifest_path = reverse(
                    "core:creator_manifest_by_handle", kwargs={"handle": handle}
                )
                manifest_url = request.build_absolute_uri(manifest_path)
            except Exception:
                manifest_url = (
                    f"https://clar.iyou.me/api/v1/creators/by-handle/@{handle}/manifest.json"
                )

            # Derive pillar
            pillar_name = None
            pillar_tag = next((t for t in c.tags.all() if t.tier == "PILLAR"), None)
            if pillar_tag:
                pillar_name = (pillar_tag.label or pillar_tag.slug).upper()
            elif c.categories.exists():
                cat = c.categories.first()
                pillar_name = (cat.label or cat.slug).upper()
            elif c.tags.exists():
                t = c.tags.first()
                pillar_name = (t.label or t.slug).upper()

            # Platforms list
            platforms = []
            for link in c.social_links.all():
                if link.platform and link.platform.slug:
                    slug = link.platform.slug
                    if slug not in platforms:
                        platforms.append(slug)

            results.append({
                "id": str(c.id),
                "handle": handle,
                "canonical_name": c.name,
                "pillar": pillar_name,
                "entity_kind": c.entity_kind,
                "lifecycle_status": c.lifecycle_status,
                "is_verified": bool(c.is_verified),
                "avatar_url": c.avatar_url or "",
                "manifest_url": manifest_url,
                "platforms": platforms,
                "curation": {
                    "total_attested_curators": getattr(
                        c, "total_attested_curators", c.votes.count()
                    ),
                    "number_one_picks": getattr(
                        c, "number_one_picks", c.votes.filter(priority=1).count()
                    ),
                },
            })

        response = JsonResponse({
            "spec": "OMNI-CREATOR-SPEC-V1",
            "count": len(results),
            "results": results,
        })
        response["Access-Control-Allow-Origin"] = "*"
        return response


class Nip05WellKnownView(View):
    """Global NIP-05 resolution endpoint (GET /.well-known/nostr.json)."""

    def options(self, request, *args, **kwargs):
        response = HttpResponse(status=204)
        response["Access-Control-Allow-Origin"] = "*"
        response["Access-Control-Allow-Methods"] = "GET, OPTIONS"
        response["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
        return response

    def get(self, request, *args, **kwargs):
        from .verifier import get_creator_nostr_pubkey

        name_param = request.GET.get("name", "").strip().lstrip("@").lower()

        qs = Creator.objects.filter(is_verified=True).prefetch_related(
            "social_links__platform"
        )

        names = {}
        relays = {}
        default_relays = ["wss://relay.iyou.me"]

        for creator in qs:
            pubkey = get_creator_nostr_pubkey(creator)
            if not pubkey:
                continue

            slug_handle = creator.slug_or_handle.lstrip("@").strip().lower()
            name_slug = slugify(creator.name).lower()
            if (
                slug_handle.startswith(("nostr:", "npub1", "did:"))
                or (len(slug_handle) == 64 and all(c in "0123456789abcdef" for c in slug_handle))
            ):
                chosen_handle = name_slug
            else:
                chosen_handle = slug_handle or name_slug

            valid_aliases = {
                chosen_handle,
                chosen_handle.replace("-", ""),
                name_slug,
                name_slug.replace("-", ""),
            }
            valid_aliases.discard("")

            if name_param:
                if name_param in valid_aliases:
                    names[name_param] = pubkey
                    relays[pubkey] = default_relays
                    break
            else:
                for alias in (chosen_handle, chosen_handle.replace("-", "")):
                    if alias and alias not in names:
                        names[alias] = pubkey
                relays[pubkey] = default_relays

        response = JsonResponse({
            "names": names,
            "relays": relays,
        })
        response["Access-Control-Allow-Origin"] = "*"
        return response


class VerifyBacklinkView(View):
    """Verifies a creator's website social link via rel='me' backlink or domain nostr.json proof."""

    def post(self, request, creator_id):
        creator = get_object_or_404(Creator, pk=creator_id)

        if not request.user.is_authenticated:
            return JsonResponse({"valid": False, "error": "Authentication required."}, status=401)

        is_staff = request.user.is_staff
        is_owner = False
        if creator.claimed_by_did:
            user_identities = {
                request.user.username,
                getattr(request.user, "did", None),
                f"nostr:{request.user.username}",
            }
            if creator.claimed_by_did in user_identities or any(
                creator.claimed_by_did and creator.claimed_by_did.endswith(u)
                for u in user_identities
                if u
            ):
                is_owner = True

        if not (is_staff or is_owner):
            return JsonResponse(
                {"valid": False, "error": "Unauthorized: Staff or verified owner required."},
                status=403,
            )

        link_id = None
        if request.content_type == "application/json":
            try:
                body = json.loads(request.body)
                link_id = body.get("link_id")
            except Exception:
                pass
        if not link_id:
            link_id = request.POST.get("link_id")

        if not link_id:
            return JsonResponse(
                {"valid": False, "error": "Missing link_id parameter."},
                status=400,
            )

        social_link = creator.social_links.filter(pk=link_id).first()
        if not social_link:
            return JsonResponse(
                {"valid": False, "error": "SocialLink not found for this creator."},
                status=404,
            )

        from .verifier import verify_creator_website_backlink

        result = verify_creator_website_backlink(creator, social_link)
        if result.get("verified"):
            return JsonResponse(result, status=200)
        else:
            return JsonResponse(result, status=422)


class ScoutPreviewView(View):
    def post(self, request):
        if not request.user.is_authenticated:
            return JsonResponse({"error": "Authentication required."}, status=401)

        try:
            body = json.loads(request.body)
        except Exception:
            return JsonResponse({"error": "Invalid JSON payload."}, status=400)

        queries = body.get("queries")
        if not queries or not isinstance(queries, list):
            return JsonResponse(
                {"error": "Queries list must contain between 1 and 50 items."},
                status=400,
            )

        clean_queries = [str(q).strip() for q in queries if str(q).strip()]
        if not clean_queries or len(clean_queries) > 50:
            return JsonResponse(
                {"error": "Queries list must contain between 1 and 50 items."},
                status=400,
            )

        max_workers = min(5, len(clean_queries))
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            results = list(executor.map(scout_creator_candidate, clean_queries))

        return JsonResponse({
            "valid": True,
            "results": results,
            "candidates": results,
        })


class ScoutInspectUrlView(View):
    def post(self, request):
        if not request.user.is_authenticated:
            return JsonResponse({"error": "Authentication required."}, status=401)

        try:
            body = json.loads(request.body)
        except Exception:
            return JsonResponse({"error": "Invalid JSON payload."}, status=400)

        raw_url = (body.get("url") or "").strip()
        if not raw_url:
            return JsonResponse({"error": "URL parameter is required."}, status=400)

        # 1. SSRF validation
        try:
            validated_url = validate_public_url(raw_url)
        except UnsafeTargetError as exc:
            return JsonResponse({"valid": False, "error": str(exc)}, status=400)

        # 2. Instant embed derivation (YouTube, Spotify, SoundCloud)
        embed_url = get_embed_preview(validated_url) or ""

        # 3. Lightweight 3-second SSRF-safe metadata fetch
        status_code = 200
        title = ""
        description = ""
        image = ""

        try:
            final_url, html_text, _ = safe_fetch_url(validated_url, timeout=3.0)
            meta = extract_links_from_webpage(final_url, html_text=html_text)
            title = meta.get("title", "")
            description = meta.get("description", "")
            image = meta.get("avatar_url", "")
        except requests.HTTPError as http_err:
            if http_err.response is not None:
                status_code = http_err.response.status_code
            else:
                status_code = 500
        except Exception as exc:
            logger.debug("Inspect URL fetch failed for %s: %s", validated_url, exc)
            status_code = 0

        return JsonResponse({
            "valid": True,
            "url": raw_url,
            "status_code": status_code,
            "title": title,
            "description": description,
            "image": image,
            "embed_url": embed_url,
        })


class ScoutCommitView(View):
    def post(self, request):
        if not request.user.is_authenticated:
            return JsonResponse({"error": "Authentication required."}, status=401)

        try:
            body = json.loads(request.body)
        except Exception:
            return JsonResponse({"error": "Invalid JSON payload."}, status=400)

        items = body.get("items")
        if items is None:
            items = body.get("candidates")
        if not isinstance(items, list) or not items:
            return JsonResponse({"error": "Items list is required."}, status=400)

        locality = getattr(request, "locality", {})
        country = locality.get("country")
        state = locality.get("state")
        loc = locality.get("locality")

        created_count = 0
        enriched_count = 0
        voted_count = 0
        links_created = 0

        with transaction.atomic():
            for item in items:
                name = (item.get("name") or "").strip()
                if not name:
                    continue

                existing_creator_id = (
                    item.get("existing_creator_id") or item.get("matched_creator_id")
                )
                creator = None
                if existing_creator_id:
                    creator = Creator.objects.filter(pk=existing_creator_id).first()
                if not creator:
                    creator = Creator.objects.filter(name__iexact=name).first()

                # Gather upstream alias candidates
                upstream_candidates = []
                orig_query = (body.get("query") or item.get("query") or "").strip()
                if (
                    orig_query
                    and orig_query.lower() != name.lower()
                    and orig_query not in upstream_candidates
                ):
                    upstream_candidates.append(orig_query)
                raw_title = (item.get("candidate_title") or item.get("raw_title") or "").strip()
                if (
                    raw_title
                    and raw_title.lower() != name.lower()
                    and raw_title not in upstream_candidates
                ):
                    upstream_candidates.append(raw_title)
                for alias in item.get("aliases", []):
                    clean_alias = alias.strip() if isinstance(alias, str) else ""
                    if clean_alias and clean_alias not in upstream_candidates:
                        upstream_candidates.append(clean_alias)

                if creator:
                    enriched_count += 1
                    update_fields = []
                    # Existing-Listing Rename Guard:
                    # Non-staff curators committing a merge append new SocialLink rows without
                    # overwriting canonical_name or slug_or_handle.
                    if getattr(request.user, "is_staff", False) and name and name != creator.name:
                        creator.name = name
                        update_fields.append("name")

                    if not creator.bio and item.get("bio"):
                        creator.bio = item["bio"].strip()
                        update_fields.append("bio")
                    if not creator.avatar_url and item.get("avatar_url"):
                        creator.avatar_url = item["avatar_url"].strip()
                        update_fields.append("avatar_url")
                    if upstream_candidates:
                        cur_aliases = list(creator.upstream_aliases or [])
                        added = False
                        for a in upstream_candidates:
                            if a not in cur_aliases:
                                cur_aliases.append(a)
                                added = True
                        if added:
                            creator.upstream_aliases = cur_aliases
                            update_fields.append("upstream_aliases")
                    if update_fields:
                        creator.save(update_fields=update_fields)
                else:
                    creator = Creator.objects.create(
                        name=name,
                        bio=(item.get("bio") or "").strip(),
                        avatar_url=(item.get("avatar_url") or "").strip(),
                        created_by=request.user,
                        upstream_aliases=upstream_candidates,
                    )
                    created_count += 1

                # Process Links
                links = item.get("links", [])
                has_primary = creator.social_links.filter(is_primary=True).exists()
                for link_data in links:
                    if not link_data.get("selected", True):
                        continue
                    raw_url = (link_data.get("url") or "").strip()
                    if not raw_url:
                        continue
                    platform_slug = (
                        link_data.get("platform_slug")
                        or link_data.get("platform")
                        or "custom_web"
                    )
                    platform = SocialPlatform.objects.filter(slug=platform_slug).first()
                    if not platform:
                        platform, _ = SocialPlatform.objects.get_or_create(
                            slug="custom_web",
                            defaults={"label": "Web", "icon_slug": "web"},
                        )

                    is_primary = link_data.get("is_primary", False) or not has_primary
                    if is_primary:
                        has_primary = True

                    handle = link_data.get("handle_display") or extract_handle_display(
                        platform, raw_url
                    )

                    _, link_created = SocialLink.objects.get_or_create(
                        creator=creator,
                        platform=platform,
                        url=raw_url,
                        defaults={
                            "handle_display": handle,
                            "is_primary": is_primary,
                        },
                    )
                    if link_created:
                        links_created += 1

                # Process Taxonomy (Pillar & Tags)
                pillar_slug = (item.get("pillar") or "").strip().lower()
                pillar_obj = None
                if pillar_slug:
                    pillar_obj, _ = SubjectTag.objects.get_or_create(
                        slug=pillar_slug,
                        defaults={"label": pillar_slug.title(), "tier": "PILLAR"},
                    )
                    creator.tags.add(pillar_obj)
                    CreatorTagAttestation.objects.get_or_create(
                        creator=creator, tag=pillar_obj, user=request.user
                    )

                for t_slug in item.get("tags", []):
                    clean_t = str(t_slug).strip().lower()
                    if not clean_t or clean_t == pillar_slug:
                        continue
                    tag_obj, _ = SubjectTag.objects.get_or_create(
                        slug=clean_t,
                        defaults={
                            "label": clean_t.replace("-", " ").title(),
                            "tier": "NICHE",
                            "parent": pillar_obj,
                        },
                    )
                    creator.tags.add(tag_obj)
                    CreatorTagAttestation.objects.get_or_create(
                        creator=creator, tag=tag_obj, user=request.user
                    )

                # Process Curator Vote
                if item.get("add_to_registry", True):
                    priority_val = item.get("priority")
                    if priority_val is None:
                        max_priority = (
                            CuratorVote.objects.filter(user=request.user).aggregate(
                                m=Max("priority")
                            )["m"]
                            or 0
                        )
                        priority_val = max_priority + 1

                    _, created = CuratorVote.objects.get_or_create(
                        user=request.user,
                        creator=creator,
                        defaults={
                            "priority": priority_val,
                            "vote_country": country,
                            "vote_state": state,
                            "vote_locality": loc,
                        },
                    )
                    if created:
                        voted_count += 1

        return JsonResponse(
            {
                "valid": True,
                "created_count": created_count,
                "enriched_count": enriched_count,
                "voted_count": voted_count,
                "creators_created": created_count,
                "links_created": links_created,
                "votes_created": voted_count,
            }
        )


class ProposeCreatorNameView(View):
    def post(self, request, creator_id):
        if not request.user.is_authenticated:
            return JsonResponse({"error": "Authentication required."}, status=401)

        creator = get_object_or_404(Creator, pk=creator_id)

        proposed_name = ""
        try:
            if request.body:
                data = json.loads(request.body)
                proposed_name = (data.get("proposed_name") or data.get("name") or "").strip()
        except Exception:
            pass
        if not proposed_name:
            proposed_name = (
                request.POST.get("proposed_name") or request.POST.get("name") or ""
            ).strip()

        if not proposed_name:
            return JsonResponse({"error": "Proposed name is required."}, status=400)

        # Claimed or verified listing guard: only staff or owner can propose/change name
        is_staff = getattr(request.user, "is_staff", False)
        if (creator.is_verified or creator.claimed_by_did) and not is_staff:
            return JsonResponse(
                {
                    "error": (
                        "Claimed or verified creators can only be renamed by their owner or staff."
                    )
                },
                status=403,
            )

        # Staff can immediately rename
        if is_staff:
            creator.rename_canonical(proposed_name)
            return JsonResponse(
                {
                    "valid": True,
                    "status": "applied",
                    "canonical_name": creator.canonical_name,
                    "message": "Canonical name updated by staff.",
                }
            )

        # Unclaimed listing: consensus required (>= 2 curators)
        proposal = CreatorNameProposal.objects.filter(
            creator=creator,
            proposed_name__iexact=proposed_name,
            status="PENDING",
        ).first()

        if not proposal:
            proposal = CreatorNameProposal.objects.create(
                creator=creator,
                proposed_name=proposed_name,
                proposed_by=request.user,
                status="PENDING",
            )

        proposal.supporters.add(request.user)
        supporter_count = proposal.supporters.count()

        if supporter_count >= 2:
            creator.rename_canonical(proposal.proposed_name)
            proposal.status = "APPLIED"
            proposal.save(update_fields=["status"])
            return JsonResponse(
                {
                    "valid": True,
                    "status": "applied",
                    "canonical_name": creator.canonical_name,
                    "proposal_id": str(proposal.id),
                    "supporters_count": supporter_count,
                    "message": (
                        f"Consensus reached ({supporter_count}/2 curators). Canonical name updated."
                    ),
                }
            )
        else:
            return JsonResponse(
                {
                    "valid": True,
                    "status": "pending",
                    "proposal_id": str(proposal.id),
                    "proposed_name": proposal.proposed_name,
                    "supporters_count": supporter_count,
                    "required_supporters": 2,
                    "message": (
                        f"Proposal recorded. {2 - supporter_count} more curator agreement needed."
                    ),
                }
            )


class FlagCreatorDisputeView(View):
    def post(self, request, creator_id):
        if not request.user.is_authenticated:
            return JsonResponse({"error": "Authentication required."}, status=401)

        creator = get_object_or_404(Creator, pk=creator_id)
        creator.is_disputed = True
        creator.save(update_fields=["is_disputed"])

        return JsonResponse(
            {
                "valid": True,
                "is_disputed": True,
                "message": "Listing flagged for curator dispute / name review.",
            }
        )


def pwa_manifest_view(request):
    manifest_path = settings.BASE_DIR / "static" / "manifest.json"
    if not manifest_path.exists():
        manifest_path = settings.BASE_DIR / "apps" / "core" / "static" / "manifest.json"
    if manifest_path.exists():
        content = manifest_path.read_text(encoding="utf-8")
        return HttpResponse(content, content_type="application/manifest+json")
    raise Http404("Manifest not found")


def pwa_service_worker_view(request):
    sw_path = settings.BASE_DIR / "static" / "js" / "sw.js"
    if not sw_path.exists():
        sw_path = settings.BASE_DIR / "apps" / "core" / "static" / "js" / "sw.js"
    if sw_path.exists():
        content = sw_path.read_text(encoding="utf-8")
        response = HttpResponse(content, content_type="application/javascript")
        response["Service-Worker-Allowed"] = "/"
        response["Cache-Control"] = "no-cache, no-store, must-revalidate"
        return response
    raise Http404("Service worker script not found")


