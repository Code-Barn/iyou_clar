import json
from urllib.parse import parse_qs, urlparse

from django.conf import settings
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, ExpressionWrapper, F, FloatField, Func, Q, Value
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views import View
from django.views.generic import FormView, TemplateView

from .crypto import verify_attestation_signature
from .forms import CreatorSuggestionForm
from .models import (
    Creator,
    CreatorTagAttestation,
    CuratorVote,
    SubjectCategory,
    SubjectTag,
)
from .scraper import verify_token_in_profile


def _mock_scrape_bio(url):
    parsed = urlparse(url)
    return parse_qs(parsed.query).get("bio", [""])[0]


PAGE_SIZE = 100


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
    locality, subject_slug=None, sort="total", tag_slug=None, pillar_slug=None
):
    raw_geo = _geo_filter_kwargs_from_locality(locality)
    geo_kwargs = {f"votes__{k}": v for k, v in raw_geo.items()}
    total_filter = Q(**geo_kwargs) if geo_kwargs else Q()
    one_filter = Q(votes__priority=1, **geo_kwargs) if geo_kwargs else Q(votes__priority=1)

    qs = Creator.objects.annotate(
        total_regional_votes=Count("votes", filter=total_filter, distinct=True),
        num_one_placements=Count("votes", filter=one_filter, distinct=True),
        vote_count=Count("votes", distinct=True),
    ).annotate(
        dominance_ratio=ExpressionWrapper(
            F("num_one_placements") * Value(1.0)
            / Func(F("total_regional_votes"), Value(0), function="NULLIF"),
            output_field=FloatField(),
        )
    )

    if tag_slug:
        qs = qs.filter(tags__slug=tag_slug)
    elif pillar_slug:
        qs = qs.filter(tags__slug=pillar_slug, tags__tier="PILLAR")
    elif subject_slug:
        qs = qs.filter(Q(categories__slug=subject_slug) | Q(tags__slug=subject_slug))

    order_map = {
        "total": "-total_regional_votes",
        "top_slots": "-num_one_placements",
        "dominance": "-dominance_ratio",
        "velocity": "-vote_count",
    }
    order = order_map.get(sort, "-total_regional_votes")
    return qs.distinct().order_by(order, "name")


class LeaderboardView(TemplateView):
    template_name = "core/leaderboard.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)

        locality = getattr(self.request, "locality", {})
        subject_slug = self.request.GET.get("subject")
        tag_slug = self.request.GET.get("tag")
        pillar_slug = self.request.GET.get("pillar")
        sort = self.request.GET.get("sort", "total")
        view_mode = self.request.GET.get("view", "global")

        queryset = _build_annotated_queryset(
            locality,
            subject_slug=subject_slug,
            sort=sort,
            tag_slug=tag_slug,
            pillar_slug=pillar_slug,
        )

        if view_mode == "registry" and self.request.user.is_authenticated:
            queryset = queryset.filter(
                votes__user=self.request.user
            ).distinct()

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

        creators_context = []
        for c in page_obj.object_list:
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

            creators_context.append({
                "id": c.pk,
                "name": c.name,
                "bio": c.bio,
                "avatar_url": c.avatar_url,
                "avatar_blossom_hash": c.avatar_blossom_hash,
                "is_verified": c.is_verified,
                "claimed_by_did": c.claimed_by_did,
                "vote_count": c.vote_count,
                "total_regional_votes": getattr(c, "total_regional_votes", 0),
                "num_one_placements": getattr(c, "num_one_placements", 0),
                "dominance_ratio": getattr(c, "dominance_ratio", None),
                "checked": c.pk in user_votes,
                "priority": (
                    user_vote_map.get(c.pk, {}).get("priority")
                    if self.request.user.is_authenticated else None
                ),
                "social_links": [
                    {
                        "platform__label": link.platform.label,
                        "platform__slug": link.platform.slug,
                        "platform__icon_slug": link.platform.icon_slug,
                        "url": link.url,
                        "handle_display": link.handle_display,
                        "is_primary": link.is_primary,
                        "is_verified": link.is_verified,
                    }
                    for link in c.social_links.select_related("platform").all()
                ],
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
        ctx["active_footprint"] = active_footprint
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

        order = body.get("order")
        if not isinstance(order, list):
            return JsonResponse(
                {"valid": False, "error": "Expected 'order' array of creator IDs."},
                status=400,
            )

        with transaction.atomic():
            updated_count = 0
            for index, creator_id in enumerate(order, start=1):
                updated = CuratorVote.objects.filter(
                    user=request.user, creator_id=creator_id
                ).update(priority=index)
                updated_count += updated

        return JsonResponse(
            {"valid": True, "updated_count": updated_count}
        )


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
        return JsonResponse(
            {
                "valid": True,
                "creator_id": str(creator.pk),
                "name": creator.name,
            }
        )

    def form_invalid(self, form):
        errors = {field: errs for field, errs in form.errors.items()}
        return JsonResponse({"valid": False, "errors": errors}, status=400)


class ClaimView(LoginRequiredMixin, View):
    def post(self, request, creator_id):
        creator = get_object_or_404(Creator, pk=creator_id)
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

        from .nostr import decode_npub, verify_nostr_claim_signature

        if not verify_nostr_claim_signature(pubkey, challenge, signature):
            return JsonResponse(
                {"valid": False, "error": "Cryptographic Schnorr signature verification failed."},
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
