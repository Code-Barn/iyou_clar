from urllib.parse import parse_qs, urlparse

from django.conf import settings
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views import View
from django.views.generic import FormView, TemplateView

from .forms import CreatorSuggestionForm
from .models import Creator, CuratorVote
from .scraper import verify_token_in_profile


def _mock_scrape_bio(url):
    parsed = urlparse(url)
    return parse_qs(parsed.query).get("bio", [""])[0]


PAGE_SIZE = 100


class LeaderboardView(TemplateView):
    template_name = "core/leaderboard.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        queryset = Creator.objects.annotate(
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

        paginator = Paginator(queryset, PAGE_SIZE)
        page_number = self.request.GET.get("page", 1)
        page_obj = paginator.get_page(page_number)

        ctx["page_obj"] = page_obj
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
            for c in page_obj.object_list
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
