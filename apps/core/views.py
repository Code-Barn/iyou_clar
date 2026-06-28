from urllib.parse import parse_qs, urlparse

import requests
from django.conf import settings
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.db.models import Count
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views import View
from django.views.generic import FormView, TemplateView

from .forms import CreatorSuggestionForm
from .models import Creator, CuratorVote


def scrape_profile_bio(url):
    if settings.DEBUG:
        parsed = urlparse(url)
        params = parse_qs(parsed.query)
        return params.get("bio", [""])[0]
    try:
        resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        return resp.text
    except requests.RequestException:
        return ""


class LeaderboardView(TemplateView):
    template_name = "core/leaderboard.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        creators = Creator.objects.annotate(
            vote_count=Count("votes")
        ).order_by("-vote_count", "name")

        if self.request.user.is_authenticated:
            user_votes = set(
                CuratorVote.objects.filter(user=self.request.user).values_list(
                    "creator_id", flat=True
                )
            )
        else:
            user_votes = set()

        ctx["app_prefix"] = "clar"
        ctx["idp_home_url"] = "http://127.0.0.1:9001/"
        ctx["creators"] = [
            {
                "id": c.pk,
                "name": c.name,
                "bio": c.bio,
                "is_verified": c.is_verified,
                "vote_count": c.vote_count,
                "checked": c.pk in user_votes,
                "social_links": list(
                    c.social_links.select_related("platform").values(
                        "platform__label", "platform__slug", "url"
                    )
                ),
            }
            for c in creators
        ]
        ctx["is_authenticated"] = self.request.user.is_authenticated
        ctx["ingest_form"] = CreatorSuggestionForm()
        return ctx


class ToggleVoteView(LoginRequiredMixin, View):
    def post(self, request, creator_id):
        try:
            creator = Creator.objects.get(pk=creator_id)
        except Creator.DoesNotExist:
            return JsonResponse(
                {"valid": False, "error": "Creator not found"}, status=404
            )

        with transaction.atomic():
            vote = CuratorVote.objects.filter(
                user=request.user, creator=creator
            ).first()
            if vote is not None:
                vote.delete()
                checked = False
            else:
                CuratorVote.objects.create(user=request.user, creator=creator)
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

        page_text = scrape_profile_bio(social_link.url)
        if creator.verification_token in page_text:
            creator.is_verified = True
            creator.claimed_by_did = request.user.username
            creator.verification_token = ""
            creator.save(update_fields=["is_verified", "claimed_by_did", "verification_token"])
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
