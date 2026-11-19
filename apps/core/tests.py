import json
import unittest.mock

from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from .auth_pkce import PKCEAuthenticationBackend, evaluate_sovereign_admin_posture
from .crypto import sign_attestation_payload, verify_attestation_signature
from .forms import CreatorSuggestionForm, extract_handle_display, normalize_url
from .middleware import EcosystemLocalityMiddleware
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
from .nostr import (
    decode_npub,
    encode_npub,
    serialize_curator_registry_event,
    sign_nostr_claim,
    verify_nostr_claim_signature,
)
from .scraper import verify_token_in_profile
from .views import _build_annotated_queryset

UserModel = get_user_model()


class LeaderboardAnonymousTest(TestCase):
    def test_anonymous_can_read_leaderboard(self):
        resp = self.client.get(reverse("core:leaderboard"))
        self.assertEqual(resp.status_code, 200)

    def test_leaderboard_lists_creators(self):
        Creator.objects.create(name="Alice")
        Creator.objects.create(name="Bob")
        resp = self.client.get(reverse("core:leaderboard"))
        self.assertContains(resp, "Alice")
        self.assertContains(resp, "Bob")

    def test_leaderboard_row_avatar_typography_and_link_capping(self):
        c = Creator.objects.create(
            name="Mega Artist",
            bio="A long descriptive bio that should be clamped in the collapsed view.",
            avatar_url="https://example.com/avatar.jpg",
        )
        tag_music, _ = SubjectTag.objects.get_or_create(
            slug="music-pillar", defaults={"label": "Music", "tier": "PILLAR"}
        )
        c.tags.add(tag_music)

        platform = (
            SocialPlatform.objects.filter(slug="youtube").first()
            or SocialPlatform.objects.create(
                slug="youtube", label="YouTube", icon_slug="youtube"
            )
        )
        for i in range(8):
            SocialLink.objects.create(
                creator=c,
                platform=platform,
                url=f"https://example.com/link{i}",
                handle_display=f"link{i}",
            )

        resp = self.client.get(reverse("core:leaderboard"))
        self.assertEqual(resp.status_code, 200)
        # Check avatar
        self.assertContains(resp, "https://example.com/avatar.jpg")
        # Check canonical name typography class
        self.assertContains(resp, "text-base sm:text-lg font-extrabold")
        # Check metadata row
        self.assertContains(resp, f"@{c.slug_or_handle}")
        self.assertContains(resp, "[MUSIC]")
        # Check +2 more ▾ pill button (8 links total, 6 shown, 2 remaining)
        self.assertContains(resp, "+2 more ▾")


class CuratorVoteUniquenessTest(TestCase):
    def test_double_vote_raises_integrity_error(self):
        user = UserModel.objects.create_user("did:key:test123")
        creator = Creator.objects.create(name="Test Creator")
        CuratorVote.objects.create(user=user, creator=creator)
        with self.assertRaises(Exception):
            CuratorVote.objects.create(user=user, creator=creator)

    def test_vote_requires_unique_user_creator_pair(self):
        user_a = UserModel.objects.create_user("did:key:user-a")
        user_b = UserModel.objects.create_user("did:key:user-b")
        creator = Creator.objects.create(name="Shared Creator")
        CuratorVote.objects.create(user=user_a, creator=creator)
        CuratorVote.objects.create(user=user_b, creator=creator)
        self.assertEqual(CuratorVote.objects.count(), 2)


@override_settings(DEBUG=True)
class AuthenticatedToggleTest(TestCase):
    def setUp(self):
        self.user = UserModel.objects.create_user("did:key:toggle-test")
        self.creator = Creator.objects.create(name="Toggle Creator")
        self.client.force_login(self.user)

    def test_toggle_creates_vote(self):
        resp = self.client.post(
            reverse("core:toggle_vote", kwargs={"creator_id": self.creator.pk})
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["valid"])
        self.assertTrue(data["checked"])
        self.assertEqual(CuratorVote.objects.count(), 1)

    def test_toggle_removes_vote(self):
        CuratorVote.objects.create(user=self.user, creator=self.creator)
        resp = self.client.post(
            reverse("core:toggle_vote", kwargs={"creator_id": self.creator.pk})
        )
        data = resp.json()
        self.assertTrue(data["valid"])
        self.assertFalse(data["checked"])
        self.assertEqual(CuratorVote.objects.count(), 0)


class OIDCAuthBackendTest(TestCase):
    def setUp(self):
        self.backend = PKCEAuthenticationBackend()

    def test_get_or_create_user_uses_sub_as_username(self):
        user_info = {"sub": "did:key:z6Mkabc123", "email": "alice@example.com"}
        user = self.backend._get_or_create_user(user_info)
        self.assertIsNotNone(user)
        self.assertEqual(user.username, "did:key:z6Mkabc123")

    def test_get_or_create_user_sets_profile_fields(self):
        user_info = {
            "sub": "did:key:z6Mkcreate",
            "given_name": "Alice",
            "family_name": "Smith",
            "email": "alice@example.com",
        }
        user = self.backend._get_or_create_user(user_info)
        self.assertIsNotNone(user)
        self.assertEqual(user.username, "did:key:z6Mkcreate")
        self.assertEqual(user.first_name, "Alice")
        self.assertEqual(user.last_name, "Smith")
        self.assertEqual(user.email, "alice@example.com")

    def test_get_or_create_user_returns_none_without_sub(self):
        user_info = {"email": "no-sub@example.com"}
        user = self.backend._get_or_create_user(user_info)
        self.assertIsNone(user)

    def test_get_or_create_user_returns_existing_user(self):
        user_info = {"sub": "did:key:z6Mkexisting", "email": "existing@example.com"}
        user1 = self.backend._get_or_create_user(user_info)
        user2 = self.backend._get_or_create_user(user_info)
        self.assertEqual(user1.pk, user2.pk)


class SovereignAdminPostureTest(TestCase):
    @override_settings(ADMIN_DID="did:key:admin-user")
    def test_admin_elevation_grants_staff_and_superuser(self):
        user = UserModel.objects.create_user("did:key:admin-user")
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        evaluate_sovereign_admin_posture(user)
        user.refresh_from_db()
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)
        self.assertFalse(user.has_usable_password())

    @override_settings(ADMIN_DID="did:key:admin-user")
    def test_non_admin_user_not_elevated(self):
        user = UserModel.objects.create_user("did:key:normal-user")
        evaluate_sovereign_admin_posture(user)
        user.refresh_from_db()
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    @override_settings(ADMIN_DID="")
    def test_empty_admin_did_does_not_elevate(self):
        user = UserModel.objects.create_user("did:key:any-user")
        evaluate_sovereign_admin_posture(user)
        user.refresh_from_db()
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    @override_settings(ADMIN_DID="did:key:admin-user")
    def test_admin_elevation_is_idempotent(self):
        user = UserModel.objects.create_user("did:key:admin-user")
        evaluate_sovereign_admin_posture(user)
        evaluate_sovereign_admin_posture(user)
        user.refresh_from_db()
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)


class URLNormalizationTest(TestCase):
    def test_normalize_strips_www_and_trailing_slash(self):
        self.assertEqual(
            normalize_url("https://www.youtube.com/watch?v=abc"),
            normalize_url("http://youtube.com/watch?v=abc"),
        )

    def test_normalize_is_case_insensitive(self):
        self.assertEqual(
            normalize_url("HTTPS://YOUTUBE.COM/VIDEO"),
            normalize_url("https://youtube.com/video"),
        )


class DeduplicationFormTest(TestCase):
    def setUp(self):
        self.platform_youtube, _ = SocialPlatform.objects.get_or_create(
            slug="youtube", defaults={"label": "YouTube"}
        )
        self.creator = Creator.objects.create(name="Existing Creator")
        SocialLink.objects.create(
            creator=self.creator,
            platform=self.platform_youtube,
            url="https://www.youtube.com/@existing",
        )

    def test_duplicate_url_is_rejected(self):
        form = CreatorSuggestionForm(
            data={
                "name": "Dup Creator",
                "bio": "",
                "platform": self.platform_youtube.pk,
                "url": "https://youtube.com/@existing",
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn("url", form.errors)

    def test_unique_url_is_accepted(self):
        form = CreatorSuggestionForm(
            data={
                "name": "New Creator",
                "bio": "",
                "platform": self.platform_youtube.pk,
                "url": "https://youtube.com/@brandnew",
            }
        )
        self.assertTrue(form.is_valid())


class ClaimVerifyFlowTest(TestCase):
    def setUp(self):
        self.user = UserModel.objects.create_user("did:key:claim-test")
        self.creator = Creator.objects.create(name="Claimable Creator")
        self.platform, _ = SocialPlatform.objects.get_or_create(
            slug="x_twitter", defaults={"label": "X / Twitter"}
        )
        self.client.force_login(self.user)

    def test_unclaimed_creator_returns_token(self):
        resp = self.client.post(
            reverse("core:claim", kwargs={"creator_id": self.creator.pk})
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["valid"])
        self.assertIn("verification_token", data)

    def test_already_claimed_is_rejected(self):
        self.creator.claimed_by_did = "did:key:other"
        self.creator.save()
        resp = self.client.post(
            reverse("core:claim", kwargs={"creator_id": self.creator.pk})
        )
        self.assertEqual(resp.status_code, 409)
        data = resp.json()
        self.assertFalse(data["valid"])

    @override_settings(DEBUG=True)
    def test_verify_with_token_in_bio_query_param(self):
        token = self.creator.verification_token
        url_with_bio = (
            f"https://x.com/claimable?bio={token}"
        )
        SocialLink.objects.create(
            creator=self.creator,
            platform=self.platform,
            url=url_with_bio,
        )
        resp = self.client.post(
            reverse("core:verify", kwargs={"creator_id": self.creator.pk})
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["valid"])
        self.assertTrue(data["verified"])
        self.creator.refresh_from_db()
        self.assertTrue(self.creator.is_verified)
        self.assertEqual(self.creator.claimed_by_did, "did:key:claim-test")
        self.assertEqual(self.creator.verification_token, "")

    @override_settings(DEBUG=True)
    def test_verify_fails_when_token_not_in_bio(self):
        SocialLink.objects.create(
            creator=self.creator,
            platform=self.platform,
            url="https://x.com/claimable?bio=wrong-token",
        )
        resp = self.client.post(
            reverse("core:verify", kwargs={"creator_id": self.creator.pk})
        )
        self.assertEqual(resp.status_code, 400)
        self.creator.refresh_from_db()
        self.assertFalse(self.creator.is_verified)
        self.assertIsNone(self.creator.claimed_by_did)

    def test_verify_unauthenticated_redirects(self):
        self.client.logout()
        resp = self.client.post(
            reverse("core:verify", kwargs={"creator_id": self.creator.pk})
        )
        self.assertNotEqual(resp.status_code, 200)

    def test_verify_no_social_links_returns_error(self):
        resp = self.client.post(
            reverse("core:verify", kwargs={"creator_id": self.creator.pk})
        )
        self.assertEqual(resp.status_code, 400)
        data = resp.json()
        self.assertFalse(data["valid"])


class IngestViewTest(TestCase):
    def setUp(self):
        self.platform, _ = SocialPlatform.objects.get_or_create(
            slug="rumble", defaults={"label": "Rumble"}
        )

    def test_ingest_creates_creator(self):
        self.assertEqual(Creator.objects.count(), 0)
        resp = self.client.post(
            reverse("core:ingest_creator"),
            {
                "name": "Ingested Creator",
                "bio": "A test creator",
                "platform": self.platform.pk,
                "url": "https://rumble.com/c/testing",
            },
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["valid"])
        self.assertEqual(Creator.objects.count(), 1)

    def test_ingest_with_duplicate_url_fails(self):
        Creator.objects.create(name="First")
        SocialLink.objects.create(
            creator=Creator.objects.first(),
            platform=self.platform,
            url="https://rumble.com/c/testing",
        )
        resp = self.client.post(
            reverse("core:ingest_creator"),
            {
                "name": "Second",
                "bio": "",
                "platform": self.platform.pk,
                "url": "https://www.rumble.com/c/testing",
            },
        )
        self.assertEqual(resp.status_code, 400)
        data = resp.json()
        self.assertFalse(data["valid"])


class ScraperUnitTest(TestCase):
    @unittest.mock.patch("urllib.request.urlopen")
    def test_token_found_in_response(self, mock_urlopen):
        mock_urlopen.return_value.__enter__.return_value.read.return_value = (
            b"some profile content with token-abc-123 inside"
        )
        result = verify_token_in_profile("https://x.com/user", "token-abc-123")
        self.assertTrue(result)

    @unittest.mock.patch("urllib.request.urlopen")
    def test_token_not_found(self, mock_urlopen):
        mock_urlopen.return_value.__enter__.return_value.read.return_value = (
            b"no token here"
        )
        result = verify_token_in_profile("https://x.com/user", "missing-token")
        self.assertFalse(result)

    @unittest.mock.patch("urllib.request.urlopen")
    def test_network_error_returns_false(self, mock_urlopen):
        mock_urlopen.side_effect = TimeoutError("connection timed out")
        result = verify_token_in_profile("https://x.com/user", "any-token")
        self.assertFalse(result)

    @unittest.mock.patch("urllib.request.urlopen")
    def test_http_error_returns_false(self, mock_urlopen):
        from urllib.error import HTTPError
        mock_urlopen.side_effect = HTTPError(
            "https://x.com/user", 403, "Forbidden", {}, None
        )
        result = verify_token_in_profile("https://x.com/user", "any-token")
        self.assertFalse(result)


class VerifyProductionModeTest(TestCase):
    def setUp(self):
        self.user = UserModel.objects.create_user("did:key:prod-verify")
        self.creator = Creator.objects.create(name="Prod Creator")
        self.platform, _ = SocialPlatform.objects.get_or_create(
            slug="x_twitter", defaults={"label": "X / Twitter"}
        )
        self.client.force_login(self.user)
        SocialLink.objects.create(
            creator=self.creator,
            platform=self.platform,
            url="https://x.com/produser",
        )

    @override_settings(DEBUG=False)
    @unittest.mock.patch("apps.core.views.verify_token_in_profile")
    def test_production_verify_calls_scraper(self, mock_scraper):
        mock_scraper.return_value = True
        resp = self.client.post(
            reverse("core:verify", kwargs={"creator_id": self.creator.pk})
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["verified"])
        mock_scraper.assert_called_once_with(
            "https://x.com/produser", str(self.creator.verification_token)
        )

    @override_settings(DEBUG=False)
    @unittest.mock.patch("apps.core.views.verify_token_in_profile")
    def test_production_verify_token_mismatch(self, mock_scraper):
        mock_scraper.return_value = False
        resp = self.client.post(
            reverse("core:verify", kwargs={"creator_id": self.creator.pk})
        )
        self.assertEqual(resp.status_code, 400)
        data = resp.json()
        self.assertFalse(data["valid"])


class MiddlewareLocalityParsingTest(TestCase):
    def setUp(self):
        self.middleware = EcosystemLocalityMiddleware(lambda req: None)

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_base_domain_no_locality(self):
        request = RequestFactory().get("/")
        request.META["HTTP_HOST"] = "clar.iyou.me"
        self.middleware(request)
        self.assertEqual(
            request.locality, {"country": None, "state": None, "locality": None}
        )

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_country_only(self):
        request = RequestFactory().get("/")
        request.META["HTTP_HOST"] = "us.clar.iyou.me"
        self.middleware(request)
        self.assertEqual(
            request.locality,
            {"country": "us", "state": None, "locality": None},
        )

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_country_state(self):
        request = RequestFactory().get("/")
        request.META["HTTP_HOST"] = "il.us.clar.iyou.me"
        self.middleware(request)
        self.assertEqual(
            request.locality,
            {"country": "us", "state": "il", "locality": None},
        )

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_country_state_locality(self):
        request = RequestFactory().get("/")
        request.META["HTTP_HOST"] = "dkc.il.us.clar.iyou.me"
        self.middleware(request)
        self.assertEqual(
            request.locality,
            {"country": "us", "state": "il", "locality": "dkc"},
        )

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_deeply_nested_no_index_error(self):
        request = RequestFactory().get("/")
        request.META["HTTP_HOST"] = "a.b.c.d.e.clar.iyou.me"
        self.middleware(request)
        self.assertEqual(
            request.locality,
            {"country": "e", "state": "d", "locality": "c"},
        )

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_empty_host_does_not_crash(self):
        request = RequestFactory().get("/")
        request.META["HTTP_HOST"] = ""
        self.middleware(request)
        self.assertEqual(
            request.locality, {"country": None, "state": None, "locality": None}
        )


class GeographicVoteTest(TestCase):
    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_vote_on_locality_domain_stamps_geo(self):
        user = UserModel.objects.create_user("did:key:geo-test")
        creator = Creator.objects.create(name="Geo Creator")
        factory = RequestFactory()
        request = factory.post(
            reverse("core:toggle_vote", kwargs={"creator_id": creator.pk})
        )
        request.META["HTTP_HOST"] = "dkc.il.us.clar.iyou.me"
        request.user = user
        middleware = EcosystemLocalityMiddleware(lambda req: None)
        middleware(request)

        priority = 1
        locality = getattr(request, "locality", {})
        vote = CuratorVote.objects.create(
            user=user,
            creator=creator,
            vote_country=locality.get("country"),
            vote_state=locality.get("state"),
            vote_locality=locality.get("locality"),
            priority=priority,
        )
        self.assertEqual(vote.vote_country, "us")
        self.assertEqual(vote.vote_state, "il")
        self.assertEqual(vote.vote_locality, "dkc")
        self.assertEqual(vote.priority, 1)

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_vote_on_base_domain_has_none_geo(self):
        user = UserModel.objects.create_user("did:key:base-geo")
        creator = Creator.objects.create(name="Base Creator")
        vote = CuratorVote.objects.create(
            user=user,
            creator=creator,
            vote_country=None,
            vote_state=None,
            vote_locality=None,
        )
        self.assertIsNone(vote.vote_country)
        self.assertIsNone(vote.vote_state)
        self.assertIsNone(vote.vote_locality)


class PriorityVoteTest(TestCase):
    def setUp(self):
        self.user = UserModel.objects.create_user("did:key:priority-test")
        self.creator = Creator.objects.create(name="Priority Creator")
        self.client.force_login(self.user)

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me", DEBUG=True)
    def test_toggle_with_priority_creates_vote(self):
        resp = self.client.post(
            reverse("core:toggle_vote", kwargs={"creator_id": self.creator.pk}),
            {"priority": "5"},
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["valid"])
        self.assertTrue(data["checked"])
        vote = CuratorVote.objects.get(user=self.user, creator=self.creator)
        self.assertEqual(vote.priority, 5)

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me", DEBUG=True)
    def test_toggle_with_priority_updates_existing_vote(self):
        CuratorVote.objects.create(user=self.user, creator=self.creator, priority=1)
        resp = self.client.post(
            reverse("core:toggle_vote", kwargs={"creator_id": self.creator.pk}),
            {"priority": "10"},
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["valid"])
        self.assertTrue(data["checked"])
        vote = CuratorVote.objects.get(user=self.user, creator=self.creator)
        self.assertEqual(vote.priority, 10)

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me", DEBUG=True)
    def test_toggle_without_priority_deletes_vote(self):
        CuratorVote.objects.create(user=self.user, creator=self.creator, priority=3)
        resp = self.client.post(
            reverse("core:toggle_vote", kwargs={"creator_id": self.creator.pk})
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["valid"])
        self.assertFalse(data["checked"])
        self.assertEqual(CuratorVote.objects.count(), 0)

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_vote_priority_can_be_null(self):
        vote = CuratorVote.objects.create(
            user=self.user, creator=self.creator, priority=None
        )
        self.assertIsNone(vote.priority)


class AnnotationSortDispatchTest(TestCase):
    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_global_sort_total_regional_votes(self):
        cat = SubjectCategory.objects.create(label="Tech", slug="tech")
        c1 = Creator.objects.create(name="Alice")
        c2 = Creator.objects.create(name="Bob")
        cat.creators.add(c1, c2)
        u1 = UserModel.objects.create_user("did:key:sort-a")
        u2 = UserModel.objects.create_user("did:key:sort-b")
        CuratorVote.objects.create(user=u1, creator=c1, priority=1)
        CuratorVote.objects.create(user=u2, creator=c2, priority=2)

        qs = _build_annotated_queryset(
            locality={"country": None, "state": None, "locality": None},
            sort="total",
        )
        results = list(qs)
        self.assertEqual(len(results), 2)
        self.assertGreater(results[0].total_regional_votes, 0)

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_global_leaderboard_breaks_vote_ties_by_average_priority(self):
        # Both creators have identical totals (2) and identical #1 counts (0).
        # Alphabetically "Aardvark Band" would win the legacy name tie-breaker,
        # but its mean personal rank (#5) is worse than "Zebra Collective" (#2).
        aardvark = Creator.objects.create(name="Aardvark Band")
        zebra = Creator.objects.create(name="Zebra Collective")
        u1 = UserModel.objects.create_user("did:key:avg-rank-u1")
        u2 = UserModel.objects.create_user("did:key:avg-rank-u2")
        for user in (u1, u2):
            CuratorVote.objects.create(user=user, creator=aardvark, priority=5)
            CuratorVote.objects.create(user=user, creator=zebra, priority=2)

        qs = _build_annotated_queryset(
            locality={"country": None, "state": None, "locality": None},
            sort="total",
        )
        results = list(qs)
        self.assertEqual(len(results), 2)

        zebra_row = next(r for r in results if r.pk == zebra.pk)
        aardvark_row = next(r for r in results if r.pk == aardvark.pk)

        # The higher-priority sort keys are genuinely tied.
        self.assertEqual(
            zebra_row.total_regional_votes, aardvark_row.total_regional_votes
        )
        self.assertEqual(
            zebra_row.num_one_placements, aardvark_row.num_one_placements
        )
        self.assertEqual(zebra_row.num_one_placements, 0)

        # Average personal-list placement is annotated for display.
        self.assertEqual(zebra_row.avg_ranked_priority, 2.0)
        self.assertEqual(aardvark_row.avg_ranked_priority, 5.0)

        # The better average rank (#2 < #5) wins despite the alphabetical
        # disadvantage of its name.
        self.assertEqual(results[0].pk, zebra.pk)
        self.assertEqual(results[1].pk, aardvark.pk)

        # The rounded average is serialized into context and rendered as "Avg #".
        resp = self.client.get(reverse("core:leaderboard") + "?sort=total")
        ctx_by_name = {c["name"]: c for c in resp.context["creators"]}
        self.assertEqual(ctx_by_name["Zebra Collective"]["avg_priority"], 2.0)
        self.assertEqual(ctx_by_name["Aardvark Band"]["avg_priority"], 5.0)
        self.assertContains(resp, "Avg #2.0")

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_geo_annotation_filters_region(self):
        c1 = Creator.objects.create(name="Local Creator")
        c2 = Creator.objects.create(name="Other Creator")
        u1 = UserModel.objects.create_user("did:key:geo-a")
        u2 = UserModel.objects.create_user("did:key:geo-b")
        CuratorVote.objects.create(
            user=u1, creator=c1, priority=1,
            vote_country="us", vote_state="il", vote_locality="dkc"
        )
        CuratorVote.objects.create(
            user=u2, creator=c2, priority=2,
            vote_country="us", vote_state="il", vote_locality="dkc"
        )

        qs = _build_annotated_queryset(
            locality={"country": "us", "state": "il", "locality": "dkc"},
            sort="total",
        )
        results = list(qs)
        for r in results:
            self.assertEqual(r.total_regional_votes, 1)

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_top_slots_sort(self):
        c1 = Creator.objects.create(name="Top Creator")
        c2 = Creator.objects.create(name="Mid Creator")
        u1 = UserModel.objects.create_user("did:key:top-a")
        u2 = UserModel.objects.create_user("did:key:top-b")
        u3 = UserModel.objects.create_user("did:key:top-c")
        CuratorVote.objects.create(user=u1, creator=c1, priority=1)
        CuratorVote.objects.create(user=u2, creator=c1, priority=1)
        CuratorVote.objects.create(user=u3, creator=c2, priority=2)

        qs = _build_annotated_queryset(
            locality={"country": None, "state": None, "locality": None},
            sort="top_slots",
        )
        results = list(qs)
        self.assertEqual(results[0].pk, c1.pk)
        self.assertGreater(results[0].num_one_placements, results[1].num_one_placements)

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_dominance_sort(self):
        c1 = Creator.objects.create(name="High Ratio")
        c2 = Creator.objects.create(name="Low Ratio")
        u1 = UserModel.objects.create_user("did:key:dom-a")
        u2 = UserModel.objects.create_user("did:key:dom-b")
        u3 = UserModel.objects.create_user("did:key:dom-c")
        CuratorVote.objects.create(user=u1, creator=c1, priority=1)
        CuratorVote.objects.create(user=u2, creator=c2, priority=2)
        CuratorVote.objects.create(user=u3, creator=c2, priority=3)

        qs = _build_annotated_queryset(
            locality={"country": None, "state": None, "locality": None},
            sort="dominance",
        )
        results = list(qs)
        self.assertEqual(results[0].pk, c1.pk)

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_subject_filter(self):
        cat = SubjectCategory.objects.create(label="Music", slug="music")
        c1 = Creator.objects.create(name="Musician")
        Creator.objects.create(name="Chef")
        cat.creators.add(c1)

        qs = _build_annotated_queryset(
            locality={"country": None, "state": None, "locality": None},
            subject_slug="music",
        )
        results = list(qs)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].pk, c1.pk)


class DivisionZeroGuardTest(TestCase):
    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_no_creators_no_division_error(self):
        qs = _build_annotated_queryset(
            locality={"country": None, "state": None, "locality": None},
        )
        results = list(qs)
        self.assertEqual(len(results), 0)

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_creators_no_votes_no_division_error(self):
        Creator.objects.create(name="Solo")
        qs = _build_annotated_queryset(
            locality={"country": None, "state": None, "locality": None},
        )
        results = list(qs)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].total_regional_votes, 0)
        self.assertEqual(results[0].num_one_placements, 0)
        self.assertIsNone(results[0].dominance_ratio)

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_votes_but_none_in_region_no_division_error(self):
        c = Creator.objects.create(name="Regional Creator")
        user = UserModel.objects.create_user("did:key:div-zero")
        CuratorVote.objects.create(
            user=user, creator=c, priority=1,
            vote_country="us", vote_state="il", vote_locality="dkc"
        )
        qs = _build_annotated_queryset(
            locality={"country": "ca", "state": None, "locality": None},
        )
        results = list(qs)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].total_regional_votes, 0)
        self.assertIsNone(results[0].dominance_ratio)


class ExportRegistryEndpointTest(TestCase):
    def setUp(self):
        self.user = UserModel.objects.create_user("did:key:export-test")
        self.creator = Creator.objects.create(name="Export Creator")
        self.client.force_login(self.user)

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_export_returns_registry(self):
        cat = SubjectCategory.objects.create(label="Art", slug="art")
        self.creator.categories.add(cat)
        CuratorVote.objects.create(
            user=self.user,
            creator=self.creator,
            priority=3,
            vote_country="us",
            vote_state="ca",
            vote_locality="la",
        )
        resp = self.client.get(reverse("core:export_registry"))
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["app"], "iyou_clar")
        self.assertEqual(len(data["registry"]), 1)
        entry = data["registry"][0]
        self.assertEqual(entry["creator_id"], str(self.creator.pk))
        self.assertEqual(entry["priority"], 3)
        self.assertEqual(entry["vote_country"], "us")
        self.assertEqual(entry["vote_state"], "ca")
        self.assertEqual(entry["vote_locality"], "la")
        self.assertEqual(len(entry["categories"]), 1)
        self.assertEqual(entry["categories"][0]["slug"], "art")


class CryptographicAttestationLedgerTest(TestCase):
    def setUp(self):
        self.user = UserModel.objects.create_user("did:key:crypto-test")
        self.creator = Creator.objects.create(name="Attested Creator")
        self.client.force_login(self.user)
        self.factory = RequestFactory()

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me", DEBUG=False)
    def test_valid_signature_creates_or_updates_vote(self):
        payload = {"creator_id": str(self.creator.pk), "priority": "2"}
        priv_key = "B7E151628AED2A6ABF7158809CF4F3C762E7160F38B4DA56A784D9045190CFEF"
        pubkey, sig = sign_attestation_payload(priv_key, payload)
        self.assertTrue(verify_attestation_signature(pubkey, sig, payload))
        resp = self.client.post(
            reverse("core:toggle_vote", args=[self.creator.pk]),
            {
                "priority": "2",
                "signature": sig,
                "pubkey": pubkey,
            },
        )
        self.assertEqual(resp.status_code, 200)
        vote = CuratorVote.objects.get(user=self.user, creator=self.creator)
        self.assertEqual(vote.priority, 2)
        self.assertEqual(vote.signature, sig)
        self.assertEqual(vote.pubkey, pubkey)

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me", DEBUG=False)
    def test_malformed_signature_rejected_in_production(self):
        resp = self.client.post(
            reverse("core:toggle_vote", args=[self.creator.pk]),
            {
                "priority": "3",
                "signature": "bad00" * 32,
                "pubkey": "00" * 32,
            },
        )
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(
            CuratorVote.objects.filter(user=self.user, creator=self.creator).exists()
        )

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me", DEBUG=True)
    def test_missing_crypto_keys_accepted_in_debug(self):
        resp = self.client.post(
            reverse("core:toggle_vote", args=[self.creator.pk]),
            {"priority": "4"},
        )
        self.assertEqual(resp.status_code, 200)
        vote = CuratorVote.objects.get(user=self.user, creator=self.creator)
        self.assertEqual(vote.priority, 4)
        self.assertEqual(vote.signature, "")
        self.assertEqual(vote.pubkey, "")


class HandleExtractionTest(TestCase):
    def test_youtube_handle_extraction(self):
        platform = SocialPlatform(slug="youtube", label="YouTube")
        self.assertEqual(
            extract_handle_display(platform, "https://youtube.com/@techlead"),
            "@techlead",
        )
        self.assertEqual(
            extract_handle_display(platform, "https://www.youtube.com/c/Veritasium/videos"),
            "@Veritasium",
        )

    def test_x_twitter_handle_extraction(self):
        platform = SocialPlatform(slug="x_twitter", label="X")
        self.assertEqual(
            extract_handle_display(platform, "https://x.com/jack"),
            "@jack",
        )
        self.assertEqual(
            extract_handle_display(platform, "https://twitter.com/@elonmusk"),
            "@elonmusk",
        )

    def test_substack_handle_extraction(self):
        platform = SocialPlatform(slug="substack", label="Substack")
        self.assertEqual(
            extract_handle_display(platform, "https://astralcodexten.substack.com"),
            "@astralcodexten",
        )

    def test_nostr_handle_extraction(self):
        platform = SocialPlatform(slug="nostr", label="Nostr")
        self.assertEqual(
            extract_handle_display(platform, "nostr:npub1234567890abcdef"),
            "npub1234567890abcdef",
        )

    def test_github_handle_extraction(self):
        platform = SocialPlatform(slug="github", label="GitHub")
        self.assertEqual(
            extract_handle_display(platform, "https://github.com/torvalds"),
            "@torvalds",
        )


class HierarchicalTaxonomyTest(TestCase):
    def test_subject_tag_hierarchy(self):
        pillar = SubjectTag.objects.create(
            label="Music", slug="music", tier="PILLAR"
        )
        subgenre = SubjectTag.objects.create(
            label="Electronic", slug="electronic", tier="SUBGENRE", parent=pillar
        )
        niche = SubjectTag.objects.create(
            label="Synthwave", slug="synthwave", tier="NICHE", parent=subgenre
        )
        self.assertEqual(subgenre.parent, pillar)
        self.assertEqual(niche.parent, subgenre)
        self.assertIn("Pillar", str(pillar))

    def test_tag_filtering_in_queryset(self):
        tag_tech = SubjectTag.objects.create(label="Tech", slug="tech", tier="PILLAR")
        tag_art = SubjectTag.objects.create(label="Art", slug="art", tier="PILLAR")
        c1 = Creator.objects.create(name="Tech Guru")
        c2 = Creator.objects.create(name="Digital Artist")
        c1.tags.add(tag_tech)
        c2.tags.add(tag_art)

        qs = _build_annotated_queryset(
            locality={"country": None, "state": None, "locality": None},
            tag_slug="tech",
        )
        results = list(qs)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].pk, c1.pk)

    def test_pillar_filtering_in_queryset(self):
        pillar = SubjectTag.objects.create(label="Gaming", slug="gaming", tier="PILLAR")
        sub = SubjectTag.objects.create(
            label="Retro Gaming", slug="retro-gaming", tier="SUBGENRE", parent=pillar
        )
        c1 = Creator.objects.create(name="Gamer One")
        c2 = Creator.objects.create(name="Retro Lover")
        c1.tags.add(pillar)
        c2.tags.add(sub)

        qs = _build_annotated_queryset(
            locality={"country": None, "state": None, "locality": None},
            pillar_slug="gaming",
        )
        results = list(qs)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].pk, c1.pk)


class PlatformSeedCommandTest(TestCase):
    def test_seed_platforms_command(self):
        from django.core.management import call_command
        call_command("seed_platforms")
        self.assertTrue(SocialPlatform.objects.filter(slug="youtube").exists())
        self.assertTrue(SocialPlatform.objects.filter(slug="nostr").exists())
        self.assertTrue(SocialPlatform.objects.filter(slug="spotify").exists())
        self.assertTrue(SocialPlatform.objects.filter(slug="x_twitter").exists())
        self.assertTrue(SocialPlatform.objects.filter(slug="web").exists())


class LeaderboardDrawerContextTest(TestCase):
    def test_leaderboard_context_contains_tags_and_rich_links(self):
        platform, _ = SocialPlatform.objects.get_or_create(
            slug="youtube", defaults={"label": "YouTube", "icon_slug": "youtube"}
        )
        tag = SubjectTag.objects.create(label="Science", slug="science", tier="PILLAR")
        creator = Creator.objects.create(name="Science Host", bio="Explaining the universe.")
        creator.tags.add(tag)
        SocialLink.objects.create(
            creator=creator,
            platform=platform,
            url="https://youtube.com/@sciencehost",
            handle_display="@sciencehost",
            is_primary=True,
            is_verified=True,
        )

        resp = self.client.get(reverse("core:leaderboard"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Science Host")
        self.assertContains(resp, "CREATOR DOSSIER // Science Host")
        self.assertContains(resp, "@sciencehost")
        self.assertContains(resp, "Science")

    def test_velocity_sort_orders_by_vote_count(self):
        c1 = Creator.objects.create(name="Slow Creator")
        c2 = Creator.objects.create(name="Viral Creator")
        u1 = UserModel.objects.create_user("did:key:u1")
        u2 = UserModel.objects.create_user("did:key:u2")
        CuratorVote.objects.create(user=u1, creator=c2)
        CuratorVote.objects.create(user=u2, creator=c2)
        CuratorVote.objects.create(user=u1, creator=c1)

        qs = _build_annotated_queryset(
            locality={"country": None, "state": None, "locality": None},
            sort="velocity",
        )
        results = list(qs)
        self.assertEqual(results[0].pk, c2.pk)
        self.assertEqual(results[1].pk, c1.pk)

    def test_export_includes_tags(self):
        user = UserModel.objects.create_user("did:key:export-tag-user")
        self.client.force_login(user)
        tag = SubjectTag.objects.create(label="Physics", slug="physics", tier="PILLAR")
        creator = Creator.objects.create(name="Physicist")
        creator.tags.add(tag)
        CuratorVote.objects.create(user=user, creator=creator, priority=1)

        resp = self.client.get(reverse("core:export_registry"))
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(len(data["registry"]), 1)
        self.assertEqual(data["registry"][0]["tags"][0]["slug"], "physics")


class TagAttestationConsensusTest(TestCase):
    def setUp(self):
        self.creator = Creator.objects.create(name="Cybersecurity Analyst")
        self.tag, _ = SubjectTag.objects.get_or_create(
            slug="cybersecurity", defaults={"label": "Cybersecurity", "tier": "PILLAR"}
        )
        self.user1 = UserModel.objects.create_user("did:key:attest-user-1")
        self.user2 = UserModel.objects.create_user("did:key:attest-user-2")
        self.user3 = UserModel.objects.create_user("did:key:attest-user-3")

    def test_unauthenticated_tag_attestation_blocked(self):
        resp = self.client.post(
            reverse("core:toggle_tag_attestation", args=[self.creator.pk, self.tag.slug])
        )
        self.assertNotEqual(resp.status_code, 200)

    def test_tag_attestation_toggle_create_and_delete(self):
        self.client.force_login(self.user1)
        resp1 = self.client.post(
            reverse("core:toggle_tag_attestation", args=[self.creator.pk, self.tag.slug])
        )
        self.assertEqual(resp1.status_code, 200)
        data1 = resp1.json()
        self.assertTrue(data1["valid"])
        self.assertEqual(data1["status"], "added")
        self.assertEqual(data1["attestation_count"], 1)
        self.assertTrue(
            CreatorTagAttestation.objects.filter(
                creator=self.creator, tag=self.tag, user=self.user1
            ).exists()
        )

        # Toggle off
        resp2 = self.client.post(
            reverse("core:toggle_tag_attestation", args=[self.creator.pk, self.tag.slug])
        )
        self.assertEqual(resp2.status_code, 200)
        data2 = resp2.json()
        self.assertTrue(data2["valid"])
        self.assertEqual(data2["status"], "removed")
        self.assertEqual(data2["attestation_count"], 0)
        self.assertFalse(
            CreatorTagAttestation.objects.filter(
                creator=self.creator, tag=self.tag, user=self.user1
            ).exists()
        )

    def test_tag_attestation_consensus_promotion(self):
        self.assertFalse(self.creator.tags.filter(pk=self.tag.pk).exists())

        # Attest user 1
        self.client.force_login(self.user1)
        self.client.post(
            reverse("core:toggle_tag_attestation", args=[self.creator.pk, self.tag.slug])
        )

        # Attest user 2
        self.client.force_login(self.user2)
        self.client.post(
            reverse("core:toggle_tag_attestation", args=[self.creator.pk, self.tag.slug])
        )
        self.assertFalse(self.creator.tags.filter(pk=self.tag.pk).exists())

        # Attest user 3 -> threshold 3 reached
        self.client.force_login(self.user3)
        resp3 = self.client.post(
            reverse("core:toggle_tag_attestation", args=[self.creator.pk, self.tag.slug])
        )
        self.assertEqual(resp3.status_code, 200)
        data3 = resp3.json()
        self.assertEqual(data3["attestation_count"], 3)
        self.assertTrue(data3["is_verified"])
        self.assertTrue(self.creator.tags.filter(pk=self.tag.pk).exists())

    def test_get_consensus_tags(self):
        self.assertEqual(self.creator.get_consensus_tags(threshold=3).count(), 0)

        # 3 attestations
        CreatorTagAttestation.objects.create(creator=self.creator, tag=self.tag, user=self.user1)
        CreatorTagAttestation.objects.create(creator=self.creator, tag=self.tag, user=self.user2)
        CreatorTagAttestation.objects.create(creator=self.creator, tag=self.tag, user=self.user3)

        consensus_tags = self.creator.get_consensus_tags(threshold=3)
        self.assertIn(self.tag, consensus_tags)

    def test_claimed_creator_tag_priority(self):
        self.creator.claimed_by_did = self.user1.username
        self.creator.tags.add(self.tag)
        self.creator.save()

        self.client.force_login(self.user1)
        resp = self.client.get(reverse("core:leaderboard"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "[OWNER]")


class NostrProtocolAndClaimTest(TestCase):
    def setUp(self):
        self.user = UserModel.objects.create_user("did:key:nostr-tester")
        self.creator = Creator.objects.create(name="Nostr Podcaster")
        self.client.force_login(self.user)
        self.privkey = "B7E151628AED2A6ABF7158809CF4F3C762E7160F38B4DA56A784D9045190CFEF"
        self.pubkey, _ = sign_nostr_claim(self.privkey, "dummy")

    def test_nostr_kind_30024_serialization_format(self):
        tag = SubjectTag.objects.create(label="Podcasting", slug="podcasting", tier="PILLAR")
        self.creator.tags.add(tag)
        CuratorVote.objects.create(user=self.user, creator=self.creator, priority=1)

        votes_qs = CuratorVote.objects.filter(user=self.user)
        event = serialize_curator_registry_event(self.user, votes_qs)

        self.assertEqual(event["kind"], 30024)
        self.assertIn(["d", "iyou_clar_registry"], event["tags"])
        self.assertTrue(
            any(t[0] == "creator" and t[1] == str(self.creator.pk) for t in event["tags"])
        )
        self.assertIn(["t", "podcasting"], event["tags"])

        content_list = json.loads(event["content"])
        self.assertEqual(len(content_list), 1)
        self.assertEqual(content_list[0]["name"], "Nostr Podcaster")

    def test_nostr_claim_verification_success_and_tamper_rejection(self):
        token = str(self.creator.verification_token)
        pubkey, sig = sign_nostr_claim(self.privkey, token)

        # 1. Tampered signature fails
        bad_resp = self.client.post(
            reverse("core:claim_nostr", args=[self.creator.pk]),
            json.dumps({
                "pubkey": pubkey,
                "signature": "ff" * 64,
                "challenge": token,
            }),
            content_type="application/json",
        )
        self.assertEqual(bad_resp.status_code, 400)
        self.creator.refresh_from_db()
        self.assertFalse(self.creator.is_verified)

        # 2. Valid signature succeeds
        good_resp = self.client.post(
            reverse("core:claim_nostr", args=[self.creator.pk]),
            json.dumps({
                "pubkey": pubkey,
                "signature": sig,
                "challenge": token,
            }),
            content_type="application/json",
        )
        self.assertEqual(good_resp.status_code, 200)
        data = good_resp.json()
        self.assertTrue(data["valid"])
        self.assertTrue(data["verified"])
        self.creator.refresh_from_db()
        self.assertTrue(self.creator.is_verified)
        self.assertEqual(self.creator.claimed_by_did, f"nostr:{pubkey}")

        # 3. Subsequent claim attempt returns 409 Conflict
        conflict_resp = self.client.post(
            reverse("core:claim_nostr", args=[self.creator.pk]),
            json.dumps({
                "pubkey": pubkey,
                "signature": sig,
                "challenge": token,
            }),
            content_type="application/json",
        )
        self.assertEqual(conflict_resp.status_code, 409)

    def test_batch_reorder_registry_priorities(self):
        c1 = Creator.objects.create(name="Creator A")
        c2 = Creator.objects.create(name="Creator B")
        c3 = Creator.objects.create(name="Creator C")

        v1 = CuratorVote.objects.create(user=self.user, creator=c1, priority=10)
        v2 = CuratorVote.objects.create(user=self.user, creator=c2, priority=20)
        v3 = CuratorVote.objects.create(user=self.user, creator=c3, priority=30)

        # Reorder to C, A, B
        resp = self.client.post(
            reverse("core:batch_reorder_registry"),
            json.dumps({"order": [str(c3.pk), str(c1.pk), str(c2.pk)]}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["valid"])
        self.assertEqual(data["updated_count"], 3)

        v1.refresh_from_db()
        v2.refresh_from_db()
        v3.refresh_from_db()
        self.assertEqual(v3.priority, 1)
        self.assertEqual(v1.priority, 2)
        self.assertEqual(v2.priority, 3)

    def test_batch_reorder_move_to_top_preserves_every_vote(self):
        first = Creator.objects.create(name="Registry First")
        second = Creator.objects.create(name="Registry Second")
        third = Creator.objects.create(name="Registry Third")
        for priority, creator in enumerate((first, second, third), start=1):
            CuratorVote.objects.create(
                user=self.user, creator=creator, priority=priority
            )

        # One-click crown: move the last creator straight to #1.
        resp = self.client.post(
            reverse("core:batch_reorder_registry"),
            json.dumps({"order": [str(third.pk), str(first.pk), str(second.pk)]}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["valid"])
        self.assertEqual(data["count"], 3)

        priorities = {
            v.creator_id: v.priority
            for v in CuratorVote.objects.filter(user=self.user)
        }
        self.assertEqual(CuratorVote.objects.filter(user=self.user).count(), 3)
        self.assertEqual(
            priorities,
            {third.pk: 1, first.pk: 2, second.pk: 3},
        )
        self.assertEqual(sorted(priorities.values()), [1, 2, 3])

    def test_batch_reorder_splice_to_arbitrary_index(self):
        creators = [
            Creator.objects.create(name=f"Splice Seat {i}") for i in range(1, 5)
        ]
        for priority, creator in enumerate(creators, start=1):
            CuratorVote.objects.create(
                user=self.user, creator=creator, priority=priority
            )

        # Splice the fourth creator into slot #2: A, D, B, C.
        a, b, c, d = creators
        resp = self.client.post(
            reverse("core:batch_reorder_registry"),
            json.dumps({"order": [str(x.pk) for x in (a, d, b, c)]}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()["valid"])

        priorities = {
            v.creator_id: v.priority
            for v in CuratorVote.objects.filter(user=self.user)
        }
        self.assertEqual(CuratorVote.objects.filter(user=self.user).count(), 4)
        self.assertEqual(
            priorities,
            {a.pk: 1, d.pk: 2, b.pk: 3, c.pk: 4},
        )
        self.assertEqual(sorted(priorities.values()), [1, 2, 3, 4])

    def test_batch_reorder_partial_payload_still_normalizes_all_votes(self):
        creators = [
            Creator.objects.create(name=f"Partial Seat {i}") for i in range(1, 4)
        ]
        for priority, creator in enumerate(creators, start=1):
            CuratorVote.objects.create(
                user=self.user, creator=creator, priority=priority
            )

        # A payload naming only one creator must not leave the others stale.
        resp = self.client.post(
            reverse("core:batch_reorder_registry"),
            json.dumps({"order": [str(creators[2].pk)]}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["count"], 3)

        votes = list(CuratorVote.objects.filter(user=self.user).order_by("priority"))
        self.assertEqual(len(votes), 3)
        self.assertEqual([v.priority for v in votes], [1, 2, 3])
        self.assertEqual(votes[0].creator_id, creators[2].pk)

    def test_export_format_nostr_30024(self):
        CuratorVote.objects.create(user=self.user, creator=self.creator, priority=1)
        resp = self.client.get(reverse("core:export_registry") + "?format=nostr_30024")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["kind"], 30024)
        self.assertIn(["d", "iyou_clar_registry"], data["tags"])

    def test_decode_npub_and_verify_helpers(self):
        token = "test-challenge-12345"
        pubkey, sig = sign_nostr_claim(self.privkey, token)
        self.assertTrue(verify_nostr_claim_signature(pubkey, token, sig))
        self.assertFalse(verify_nostr_claim_signature(pubkey, "different-token", sig))
        self.assertEqual(decode_npub(pubkey), pubkey)
        self.assertEqual(decode_npub(""), "")
        encoded = encode_npub(pubkey)
        self.assertTrue(encoded.startswith("npub1"))
        self.assertEqual(decode_npub(encoded), pubkey)
        self.assertEqual(encode_npub(""), "")
        self.assertEqual(encode_npub("not_a_valid_hex"), "not_a_valid_hex")

    def test_blossom_media_fields_in_views_and_exports(self):
        self.creator.avatar_url = "https://cdn.iyou.me/avatar.png"
        self.creator.avatar_blossom_hash = "a" * 64
        self.creator.save()

        # 1. Leaderboard View renders avatar and Blossom hash
        resp = self.client.get(reverse("core:leaderboard"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "https://cdn.iyou.me/avatar.png")
        self.assertContains(resp, "BUD-01")

        # 2. Export View includes avatar fields
        CuratorVote.objects.create(user=self.user, creator=self.creator, priority=1)
        exp_resp = self.client.get(reverse("core:export_registry"))
        self.assertEqual(exp_resp.status_code, 200)
        exp_data = exp_resp.json()
        self.assertEqual(exp_data["registry"][0]["avatar_blossom_hash"], "a" * 64)


class RegistryReorderUITest(TestCase):
    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_registry_view_renders_full_rank_control_cluster(self):
        user = UserModel.objects.create_user("did:key:registry-ui")
        first = Creator.objects.create(name="UI First")
        second = Creator.objects.create(name="UI Second")
        CuratorVote.objects.create(user=user, creator=first, priority=1)
        CuratorVote.objects.create(user=user, creator=second, priority=2)
        self.client.force_login(user)

        resp = self.client.get(reverse("core:leaderboard") + "?view=registry")
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode("utf-8")
        for marker in (
            "data-drag-handle",
            "cursor-grab active:cursor-grabbing",
            "data-rank-pill",
            "data-reorder-dir=\"up\"",
            "data-reorder-dir=\"down\"",
            "data-set-tier=\"crown\"",
            "data-set-tier=\"top\"",
            "data-set-tier=\"mid\"",
            "data-set-tier=\"unranked\"",
            "★ #1",
            "registry_reorder.js",
        ):
            self.assertIn(marker, html)

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_anonymous_registry_view_redirects_to_login(self):
        Creator.objects.create(name="Anonymous Entry")
        resp = self.client.get(reverse("core:leaderboard") + "?view=registry")
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp["Location"], reverse("oidc_authentication_init"))

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_anonymous_global_view_is_read_only(self):
        Creator.objects.create(name="Public Entry")
        resp = self.client.get(reverse("core:leaderboard"))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode("utf-8")

        # Public discovery & browsing remain fully accessible.
        self.assertContains(resp, "[ 🌐 Global ]")
        self.assertContains(resp, "[ 🔥 Velocity ]")
        self.assertContains(resp, "[ 👥 Curators ]")
        self.assertContains(resp, "Public Entry")
        self.assertIn("registry-search-input", html)

        # Curation affordances are gone; guests get a sign-in lock instead.
        self.assertNotIn("data-drag-handle", html)
        self.assertNotIn("data-rank-pill", html)
        self.assertNotIn('data-set-tier="crown"', html)
        self.assertNotIn('class="vote-checkbox', html)
        self.assertNotIn("clar_my_registry", html)
        self.assertIn("Sign in via iyou_idp to curate", html)
        self.assertNotIn("⭐ My Registry", html)

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_authenticated_view_exposes_curation_controls(self):
        user = UserModel.objects.create_user("did:key:nav-auth")
        Creator.objects.create(name="Curator Entry")
        self.client.force_login(user)

        resp = self.client.get(reverse("core:leaderboard"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "⭐ My Registry")
        self.assertIn('class="vote-checkbox', resp.content.decode("utf-8"))


class RegistryTierTest(TestCase):
    def setUp(self):
        self.user = UserModel.objects.create_user("did:key:tier-owner")
        self.client.force_login(self.user)

    def _post_tier(self, creator, tier):
        return self.client.post(
            reverse("core:set_vote_tier"),
            json.dumps({"creator_id": str(creator.pk), "tier": tier}),
            content_type="application/json",
        )

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me", DEBUG=True)
    def test_new_vote_defaults_to_unranked_and_does_not_pollute_average(self):
        ranked = Creator.objects.create(name="Ranked Creator")
        fresh = Creator.objects.create(name="Fresh Creator")
        CuratorVote.objects.create(user=self.user, creator=ranked, priority=2)

        resp = self.client.post(
            reverse("core:toggle_vote", args=[fresh.pk]),
            json.dumps({}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        vote = CuratorVote.objects.get(user=self.user, creator=fresh)
        self.assertIsNone(vote.priority)

        qs = _build_annotated_queryset(
            locality={"country": None, "state": None, "locality": None},
            sort="total",
        )
        by_pk = {row.pk: row for row in qs}
        self.assertEqual(by_pk[ranked.pk].avg_ranked_priority, 2.0)
        self.assertIsNone(by_pk[fresh.pk].avg_ranked_priority)
        # Unranked still counts as a full +1 global vote.
        self.assertEqual(by_pk[fresh.pk].total_regional_votes, 1)

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_set_tier_crown_demotes_previous_number_one(self):
        first = Creator.objects.create(name="Crown First")
        second = Creator.objects.create(name="Crown Second")
        CuratorVote.objects.create(user=self.user, creator=first, priority=1)
        CuratorVote.objects.create(user=self.user, creator=second, priority=5)

        resp = self._post_tier(second, "crown")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["valid"])
        self.assertEqual(data["priority"], 1)
        self.assertEqual(data["tier_label"], "★ #1 Pick")

        self.assertEqual(
            CuratorVote.objects.get(user=self.user, creator=first).priority, 2
        )
        self.assertEqual(
            CuratorVote.objects.get(user=self.user, creator=second).priority, 1
        )

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_set_tier_top_mid_and_unranked_share_buckets(self):
        creators = [
            Creator.objects.create(name=f"Bucket {i}") for i in range(1, 5)
        ]
        for creator in creators:
            CuratorVote.objects.create(user=self.user, creator=creator, priority=None)

        for creator in creators[:2]:
            resp = self._post_tier(creator, "top")
            self.assertEqual(resp.json()["priority"], 2)
            self.assertEqual(resp.json()["tier_label"], "Top Tier")
        for creator in creators[2:]:
            resp = self._post_tier(creator, "mid")
            self.assertEqual(resp.json()["priority"], 5)
            self.assertEqual(resp.json()["tier_label"], "Mid Tier")

        self.assertEqual(
            CuratorVote.objects.filter(user=self.user, priority=2).count(), 2
        )
        self.assertEqual(
            CuratorVote.objects.filter(user=self.user, priority=5).count(), 2
        )

        resp = self._post_tier(creators[3], "unranked")
        self.assertIsNone(resp.json()["priority"])
        self.assertEqual(resp.json()["tier_label"], "Unranked")
        self.assertEqual(
            CuratorVote.objects.filter(user=self.user, priority__isnull=True).count(), 1
        )

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_set_tier_explicit_priority_and_validation(self):
        crowned = Creator.objects.create(name="Explicit Crown")
        target = Creator.objects.create(name="Explicit Target")
        CuratorVote.objects.create(user=self.user, creator=crowned, priority=1)
        CuratorVote.objects.create(user=self.user, creator=target, priority=None)

        resp = self._post_tier(target, 3)
        self.assertEqual(resp.json()["priority"], 3)
        self.assertEqual(resp.json()["tier_label"], "#3")

        resp = self._post_tier(target, "nonsense")
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(resp.json()["valid"])

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_ranked_ids_reorder_leaves_unranked_pool_null(self):
        podium = [
            Creator.objects.create(name=f"Podium {i}") for i in range(1, 4)
        ]
        pool = [
            Creator.objects.create(name=f"Pool {i}") for i in range(1, 3)
        ]
        for index, creator in enumerate(podium, start=1):
            CuratorVote.objects.create(user=self.user, creator=creator, priority=index)
        for creator in pool:
            CuratorVote.objects.create(user=self.user, creator=creator, priority=None)

        resp = self.client.post(
            reverse("core:batch_reorder_registry"),
            json.dumps({"ranked_ids": [
                str(podium[2].pk), str(podium[0].pk), str(podium[1].pk)
            ]}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["valid"])
        self.assertEqual(data["count"], 3)

        priorities = {
            vote.creator_id: vote.priority
            for vote in CuratorVote.objects.filter(user=self.user)
        }
        self.assertEqual(priorities[podium[2].pk], 1)
        self.assertEqual(priorities[podium[0].pk], 2)
        self.assertEqual(priorities[podium[1].pk], 3)
        for creator in pool:
            self.assertIsNone(priorities[creator.pk])

    @override_settings(CLAR_BASE_DOMAIN="clar.iyou.me")
    def test_registry_view_orders_podium_first_and_renders_unranked_divider(self):
        crowned = Creator.objects.create(name="Crowned Entry")
        top = Creator.objects.create(name="Top Entry")
        pool = Creator.objects.create(name="Pool Entry")
        CuratorVote.objects.create(user=self.user, creator=crowned, priority=1)
        CuratorVote.objects.create(user=self.user, creator=top, priority=2)
        CuratorVote.objects.create(user=self.user, creator=pool, priority=None)

        resp = self.client.get(reverse("core:leaderboard") + "?view=registry")
        self.assertEqual(resp.status_code, 200)
        creators = resp.context["creators"]
        self.assertEqual(
            [c["name"] for c in creators[:2]], ["Crowned Entry", "Top Entry"]
        )
        self.assertEqual(creators[-1]["name"], "Pool Entry")
        self.assertTrue(creators[-1]["show_unranked_divider"])
        self.assertEqual(resp.context["registry_unranked_count"], 1)
        self.assertContains(resp, "Unranked Roster (1)")
        self.assertContains(resp, 'data-section-divider="unranked"')


class CuratorPublicRosterViewTest(TestCase):
    def setUp(self):
        self.curator = UserModel.objects.create_user("alice")
        self.did_curator = UserModel.objects.create_user("did:key:z6MkhaX12345")

        self.platform_yt, _ = SocialPlatform.objects.get_or_create(
            slug="youtube", defaults={"label": "YouTube", "icon_slug": "yt"}
        )
        self.platform_sp, _ = SocialPlatform.objects.get_or_create(
            slug="spotify", defaults={"label": "Spotify", "icon_slug": "sp"}
        )

        self.music_pillar, _ = SubjectTag.objects.get_or_create(
            slug="music", defaults={"label": "Music", "tier": "PILLAR"}
        )
        self.tech_pillar, _ = SubjectTag.objects.get_or_create(
            slug="technology", defaults={"label": "Technology", "tier": "PILLAR"}
        )
        self.ambient_tag, _ = SubjectTag.objects.get_or_create(
            slug="ambient",
            defaults={"label": "Ambient", "tier": "NICHE", "parent": self.music_pillar},
        )

        # Creator 1
        self.c1 = Creator.objects.create(name="Apex Twin", bio="IDM producer")
        self.c1.tags.add(self.music_pillar, self.ambient_tag)
        SocialLink.objects.create(
            creator=self.c1,
            platform=self.platform_yt,
            url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            handle_display="@apextwin",
            is_primary=True,
        )
        CuratorVote.objects.create(user=self.curator, creator=self.c1, priority=1)

        # Creator 2
        self.c2 = Creator.objects.create(name="Quantum Bit", bio="Physics educator")
        self.c2.tags.add(self.tech_pillar)
        SocialLink.objects.create(
            creator=self.c2,
            platform=self.platform_sp,
            url="https://open.spotify.com/artist/4Z8W4fKeB5YxbusRsdQVPb",
            handle_display="@quantumbit",
            is_primary=True,
        )
        CuratorVote.objects.create(user=self.curator, creator=self.c2, priority=2)

    def test_public_roster_by_handle_renders_correctly(self):
        resp = self.client.get("/@alice/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "@alice")
        self.assertContains(resp, "Apex Twin")
        self.assertContains(resp, "Quantum Bit")
        self.assertContains(resp, "#1")
        self.assertContains(resp, "#2")
        self.assertEqual(resp.context["curator_handle"], "alice")
        self.assertEqual(resp.context["total_rated"], 2)

    def test_public_roster_by_handle_without_trailing_slash(self):
        resp = self.client.get("/@alice")
        self.assertEqual(resp.status_code, 200)

    def test_public_roster_by_did(self):
        CuratorVote.objects.create(user=self.did_curator, creator=self.c1, priority=1)
        resp = self.client.get("/u/did:key:z6MkhaX12345/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Apex Twin")

    def test_public_roster_404_for_unknown_curator(self):
        resp = self.client.get("/@ghost/")
        self.assertEqual(resp.status_code, 404)
        resp_did = self.client.get("/u/did:key:unknown/")
        self.assertEqual(resp_did.status_code, 404)

    def test_public_roster_pillar_and_tag_filtering(self):
        resp_music = self.client.get("/@alice/?pillar=music")
        self.assertEqual(resp_music.status_code, 200)
        self.assertContains(resp_music, "Apex Twin")
        self.assertNotContains(resp_music, "Quantum Bit")

        resp_tech = self.client.get("/@alice/?pillar=technology")
        self.assertEqual(resp_tech.status_code, 200)
        self.assertContains(resp_tech, "Quantum Bit")
        self.assertNotContains(resp_tech, "Apex Twin")

        resp_tag = self.client.get("/@alice/?tag=ambient")
        self.assertEqual(resp_tag.status_code, 200)
        self.assertContains(resp_tag, "Apex Twin")
        self.assertNotContains(resp_tag, "Quantum Bit")

    def test_open_graph_meta_tags_unfurling(self):
        resp = self.client.get("/@alice/")
        self.assertEqual(resp.status_code, 200)
        content = resp.content.decode("utf-8")
        self.assertIn(
            '<meta property="og:title" content="Top Creators Rated by @alice on CLAR"',
            content,
        )
        self.assertIn("Curated by @alice: #1 Apex Twin · #2 Quantum Bit", content)
        self.assertIn('<meta name="twitter:card" content="summary_large_image"', content)


class CreatorManifestEndpointTest(TestCase):
    def setUp(self):
        self.user = UserModel.objects.create_user("manifest-curator")
        self.platform, _ = SocialPlatform.objects.get_or_create(
            slug="bandcamp", defaults={"label": "Bandcamp", "icon_slug": "bc"}
        )
        self.pillar, _ = SubjectTag.objects.get_or_create(
            slug="music", defaults={"label": "Music", "tier": "PILLAR"}
        )
        self.creator = Creator.objects.create(
            name="Modular Sound",
            bio="Analog synth artisan",
            is_verified=True,
            claimed_by_did="nostr:3bf0c63fcb93463407af97b5e0903dcc3cedb50a4d429cb7381d30528f374f3c",
            avatar_url="https://blossom.example/avatar.jpg",
            avatar_blossom_hash="b" * 64,
        )
        self.creator.tags.add(self.pillar)
        self.link = SocialLink.objects.create(
            creator=self.creator,
            platform=self.platform,
            url="https://modularsound.bandcamp.com",
            handle_display="@modularsound",
            is_primary=True,
            is_verified=True,
        )
        CuratorVote.objects.create(user=self.user, creator=self.creator, priority=1)

    def test_manifest_by_creator_id(self):
        resp = self.client.get(f"/api/v1/creators/{self.creator.id}/manifest.json")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["version"], "1.0.0")
        self.assertEqual(data["creator"]["id"], str(self.creator.id))
        self.assertEqual(data["creator"]["canonical_name"], "Modular Sound")
        self.assertEqual(data["creator"]["handle"], "@modularsound")
        self.assertEqual(
            data["creator"]["nostr_pubkey"],
            "3bf0c63fcb93463407af97b5e0903dcc3cedb50a4d429cb7381d30528f374f3c",
        )
        self.assertTrue(data["creator"]["is_verified"])
        self.assertEqual(data["creator"]["avatar"]["blossom_sha256"], "b" * 64)
        self.assertEqual(data["creator"]["taxonomy"]["pillar"], "music")
        self.assertEqual(len(data["platforms"]), 1)
        self.assertEqual(data["platforms"][0]["platform_slug"], "bandcamp")
        self.assertEqual(data["curation"]["total_attested_curators"], 1)
        self.assertEqual(data["curation"]["dominance_ratio"], 1.0)

    def test_manifest_by_handle(self):
        resp = self.client.get("/api/v1/creators/by-handle/@modularsound/manifest.json")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["creator"]["canonical_name"], "Modular Sound")

        resp_no_at = self.client.get(
            "/api/v1/creators/by-handle/modularsound/manifest.json"
        )
        self.assertEqual(resp_no_at.status_code, 200)

    def test_manifest_404_for_unknown(self):
        import uuid

        resp = self.client.get(f"/api/v1/creators/{uuid.uuid4()}/manifest.json")
        self.assertEqual(resp.status_code, 404)
        resp_h = self.client.get("/api/v1/creators/by-handle/@nobody/manifest.json")
        self.assertEqual(resp_h.status_code, 404)


class MediaEmbedsHelperTest(TestCase):
    def test_youtube_embed_derivation(self):
        from .media_embeds import get_embed_url

        self.assertEqual(
            get_embed_url("youtube", "https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
            "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ",
        )
        self.assertEqual(
            get_embed_url("youtube", "https://youtu.be/dQw4w9WgXcQ"),
            "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ",
        )
        self.assertEqual(
            get_embed_url("youtube", "https://www.youtube.com/shorts/dQw4w9WgXcQ"),
            "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ",
        )
        self.assertEqual(
            get_embed_url("youtube", "https://www.youtube.com/embed/dQw4w9WgXcQ"),
            "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ",
        )

    def test_spotify_embed_derivation(self):
        from .media_embeds import get_embed_url

        self.assertEqual(
            get_embed_url(
                "spotify", "https://open.spotify.com/artist/4Z8W4fKeB5YxbusRsdQVPb"
            ),
            "https://open.spotify.com/embed/artist/4Z8W4fKeB5YxbusRsdQVPb",
        )
        self.assertEqual(
            get_embed_url(
                "spotify", "https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT"
            ),
            "https://open.spotify.com/embed/track/4cOdK2wGLETKBW3PvgPWqT",
        )
        self.assertEqual(
            get_embed_url(
                "spotify", "https://open.spotify.com/album/4cOdK2wGLETKBW3PvgPWqT"
            ),
            "https://open.spotify.com/embed/album/4cOdK2wGLETKBW3PvgPWqT",
        )

    def test_soundcloud_embed_derivation(self):
        from .media_embeds import get_embed_url

        embed = get_embed_url("soundcloud", "https://soundcloud.com/artist-name/track-name")
        self.assertIsNotNone(embed)
        self.assertTrue(embed.startswith("https://w.soundcloud.com/player/?url="))

    def test_rejection_of_invalid_urls(self):
        from .media_embeds import get_embed_url

        self.assertIsNone(get_embed_url("youtube", "javascript:alert(1)"))
        self.assertIsNone(get_embed_url("spotify", "http://evil.com/fake"))
        self.assertIsNone(get_embed_url("unknown", "https://example.com"))
        self.assertIsNone(get_embed_url("youtube", ""))
        self.assertIsNone(get_embed_url("youtube", None))

    def test_get_creator_preview(self):
        from .media_embeds import get_creator_preview

        links = [
            {"platform_slug": "github", "url": "https://github.com/torvalds"},
            {
                "platform_slug": "youtube",
                "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            },
        ]
        preview = get_creator_preview(links)
        self.assertIsNotNone(preview)
        self.assertEqual(preview["platform"], "youtube")
        self.assertEqual(
            preview["embed_url"], "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ"
        )


class HarvesterSSRFAndParsingTest(TestCase):
    def test_ssrf_rejects_private_and_loopback_ips(self):
        from .harvester import UnsafeTargetError, validate_public_url

        with self.assertRaises(UnsafeTargetError):
            validate_public_url("http://127.0.0.1:8000/test")

        with self.assertRaises(UnsafeTargetError):
            validate_public_url("http://localhost:8000/")

        with self.assertRaises(UnsafeTargetError):
            validate_public_url("http://10.0.0.1/admin")

        with self.assertRaises(UnsafeTargetError):
            validate_public_url("http://192.168.1.100/status")

        with self.assertRaises(UnsafeTargetError):
            validate_public_url("http://169.254.169.254/latest/meta-data/")

        with self.assertRaises(UnsafeTargetError):
            validate_public_url("http://[::1]/")

        with self.assertRaises(UnsafeTargetError):
            validate_public_url("ftp://example.com/file")

    @unittest.mock.patch("socket.getaddrinfo")
    def test_validate_public_url_allows_public_ip(self, mock_getaddrinfo):
        import socket

        from .harvester import validate_public_url

        # Mock public IP 93.184.216.34 (example.com)
        mock_getaddrinfo.return_value = [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))
        ]
        url = "https://example.com/artist"
        self.assertEqual(validate_public_url(url), url)

    def test_clean_tracking_params(self):
        from .harvester import clean_tracking_params

        url = (
            "https://open.spotify.com/artist/12345"
            "?si=abcdef123&utm_source=linktree&utm_medium=bio&foo=bar"
        )
        cleaned = clean_tracking_params(url)
        self.assertNotIn("si=", cleaned)
        self.assertNotIn("utm_source=", cleaned)
        self.assertNotIn("utm_medium=", cleaned)
        self.assertIn("foo=bar", cleaned)

    def test_detect_platform_slug(self):
        from .harvester import detect_platform_slug

        self.assertEqual(detect_platform_slug("https://youtube.com/@channel"), "youtube")
        self.assertEqual(detect_platform_slug("https://youtu.be/12345"), "youtube")
        self.assertEqual(detect_platform_slug("https://open.spotify.com/artist/123"), "spotify")
        self.assertEqual(detect_platform_slug("https://artist.bandcamp.com"), "bandcamp")
        self.assertEqual(detect_platform_slug("https://soundcloud.com/artist"), "soundcloud")
        self.assertEqual(detect_platform_slug("https://x.com/creator"), "x_twitter")
        self.assertEqual(detect_platform_slug("https://twitter.com/creator"), "x_twitter")
        self.assertEqual(detect_platform_slug("https://creator.substack.com"), "substack")
        self.assertEqual(detect_platform_slug("https://github.com/developer"), "github")
        self.assertEqual(detect_platform_slug("https://rumble.com/c/creator"), "rumble")
        self.assertEqual(detect_platform_slug("https://odysee.com/@creator"), "odysee")
        self.assertEqual(detect_platform_slug("https://t.me/channel"), "telegram")
        self.assertEqual(detect_platform_slug("https://personal-blog.org"), "custom_web")

    def test_extract_links_from_webpage(self):
        from .harvester import extract_links_from_webpage

        mock_html = """
        <!DOCTYPE html>
        <html>
        <head>
          <title>Apex Sound - Official Links</title>
          <meta property="og:title" content="Apex Sound" />
          <meta property="og:description" content="Electronic producer and sound designer" />
          <meta property="og:image" content="https://example.com/avatar.jpg" />
          <link rel="me" href="https://youtube.com/@apexsound" />
          <script type="application/ld+json">
          {
            "@context": "https://schema.org",
            "@type": "MusicGroup",
            "name": "Apex Sound",
            "sameAs": [
              "https://soundcloud.com/apexsound",
              "https://x.com/apexsound"
            ]
          }
          </script>
        </head>
        <body>
          <a href="https://apexsound.bandcamp.com">Bandcamp</a>
          <a href="https://open.spotify.com/artist/99999?si=tracking123">Spotify</a>
        </body>
        </html>
        """
        data = extract_links_from_webpage("https://linktr.ee/apexsound", mock_html)
        self.assertEqual(data["title"], "Apex Sound")
        self.assertEqual(data["description"], "Electronic producer and sound designer")
        self.assertEqual(data["avatar_url"], "https://example.com/avatar.jpg")

        from .harvester import normalize_harvested_links

        all_urls = data["links"] + data["rel_me_links"] + data["same_as_links"]
        normalized = normalize_harvested_links(all_urls)
        urls = [lnk["url"] for lnk in normalized]
        self.assertTrue(any("youtube.com/@apexsound" in u for u in urls))
        self.assertTrue(any("soundcloud.com/apexsound" in u for u in urls))
        self.assertTrue(any("x.com/apexsound" in u for u in urls))
        self.assertTrue(any("apexsound.bandcamp.com" in u for u in urls))
        self.assertTrue(any("open.spotify.com/artist/99999" in u for u in urls))

        # Check tracking parameters stripped on spotify link
        spotify_entry = next(lnk for lnk in normalized if lnk["platform_slug"] == "spotify")
        self.assertNotIn("si=", spotify_entry["url"])

    @unittest.mock.patch("apps.core.harvester.safe_fetch_url")
    def test_resolve_odesli_links(self, mock_fetch):
        from .harvester import resolve_odesli_links

        mock_fetch.return_value = (
            "https://api.song.link/...",
            json.dumps({
                "linksByPlatform": {
                    "youtube": {"url": "https://youtube.com/watch?v=mock123"},
                    "spotify": {"url": "https://open.spotify.com/track/mock456"},
                    "soundcloud": {"url": "https://soundcloud.com/mock/track"},
                }
            }),
            {},
        )
        links = resolve_odesli_links("https://open.spotify.com/track/mock456")
        self.assertEqual(len(links), 3)
        self.assertTrue(any("youtube.com" in u for u in links))
        self.assertTrue(any("spotify.com" in u for u in links))
        self.assertTrue(any("soundcloud.com" in u for u in links))

    @unittest.mock.patch("apps.core.harvester.safe_fetch_url")
    def test_search_musicbrainz_artist(self, mock_fetch):
        from .harvester import search_musicbrainz_artist

        def side_effect(url, **kwargs):
            if "/artist/?query=" in url:
                return (
                    url,
                    json.dumps({
                        "artists": [
                            {"id": "mbid-123", "name": "Test Artist"}
                        ]
                    }),
                    {},
                )
            elif "/artist/mbid-123" in url:
                return (
                    url,
                    json.dumps({
                        "name": "Test Artist",
                        "relations": [
                            {
                                "type": "bandcamp",
                                "url": {"resource": "https://testartist.bandcamp.com"},
                            },
                            {
                                "type": "official homepage",
                                "url": {"resource": "https://testartist.com"},
                            },
                        ],
                    }),
                    {},
                )
            return (url, "{}", {})

        mock_fetch.side_effect = side_effect
        data = search_musicbrainz_artist("Test Artist")
        self.assertEqual(data["name"], "Test Artist")
        self.assertEqual(len(data["links"]), 2)


class GroundedScoutAntiHallucinationTest(TestCase):
    def setUp(self):
        SocialPlatform.objects.get_or_create(
            slug="youtube",
            defaults={"name": "YouTube", "icon_slug": "youtube", "base_url": "https://youtube.com"},
        )
        SocialPlatform.objects.get_or_create(
            slug="bandcamp",
            defaults={
                "name": "Bandcamp",
                "icon_slug": "bandcamp",
                "base_url": "https://bandcamp.com",
            },
        )
        SubjectTag.objects.get_or_create(
            slug="music", defaults={"label": "Music", "tier": "PILLAR"}
        )

    @unittest.mock.patch("apps.core.scout.harvest")
    @unittest.mock.patch("apps.core.scout.call_llm_extractor")
    def test_zero_hallucination_validation_gate(self, mock_llm, mock_harvest):
        from .scout import scout_creator_candidate

        # Real links discovered deterministically
        mock_harvest.return_value = {
            "query": "Real Band",
            "candidate_name": "Real Band",
            "candidate_bio": "Original bio from webpage",
            "candidate_avatar": "https://example.com/pic.jpg",
            "links": [
                {
                    "url": "https://youtube.com/@realband",
                    "canonical_url": "https://youtube.com/@realband",
                    "platform_slug": "youtube",
                    "handle_display": "@realband",
                    "is_primary": True,
                },
                {
                    "url": "https://realband.bandcamp.com",
                    "canonical_url": "https://realband.bandcamp.com",
                    "platform_slug": "bandcamp",
                    "handle_display": "realband",
                    "is_primary": False,
                },
            ],
        }

        # Simulated hallucinating LLM returning a fabricated link
        mock_llm.return_value = {
            "name": "Real Band Official",
            "bio": "Extracted bio",
            "pillar": "music",
            "tags": ["rock", "indie"],
            "selected_urls": [
                "https://youtube.com/@realband",
                "https://hallucinated-scam.com/fake-link",  # Fabricated!
            ],
        }

        candidate = scout_creator_candidate("Real Band")

        urls = [lnk["url"] for lnk in candidate["links"]]
        # Invariant: Never allow an unharvested link to pass the gate
        self.assertNotIn("https://hallucinated-scam.com/fake-link", urls)
        self.assertIn("https://youtube.com/@realband", urls)
        self.assertIn("https://realband.bandcamp.com", urls)
        self.assertEqual(candidate["name"], "Real Band Official")
        self.assertEqual(candidate["pillar"], "music")
        self.assertEqual(candidate["tags"], ["rock", "indie"])

    @unittest.mock.patch("apps.core.scout.harvest")
    @unittest.mock.patch("apps.core.scout.call_llm_extractor")
    def test_deterministic_fallback_when_llm_unavailable(self, mock_llm, mock_harvest):
        from .scout import scout_creator_candidate

        mock_llm.return_value = None
        mock_harvest.return_value = {
            "query": "Solo Dev",
            "is_url": False,
            "title": "Solo Dev | Linktree",
            "description": "Building open source tools",
            "avatar_url": "",
            "snippets": [],
            "links": [
                {
                    "url": "https://github.com/solodev",
                    "canonical_url": "https://github.com/solodev",
                    "platform_slug": "github",
                    "handle_display": "solodev",
                    "is_primary": True,
                }
            ],
        }

        candidate = scout_creator_candidate("Solo Dev")
        self.assertEqual(candidate["name"], "Solo Dev")
        self.assertEqual(candidate["bio"], "Building open source tools")
        self.assertEqual(len(candidate["links"]), 1)
        self.assertTrue(candidate["links"][0]["selected"])

    def test_scout_detects_existing_creator_enrichment(self):
        from .scout import scout_creator_candidate

        creator = Creator.objects.create(name="Existing Band")
        plat, _ = SocialPlatform.objects.get_or_create(
            slug="youtube", defaults={"name": "YouTube"}
        )
        SocialLink.objects.create(
            creator=creator,
            platform=plat,
            url="https://youtube.com/@existingband",
            handle_display="@existingband",
        )

        with (
            unittest.mock.patch("apps.core.scout.harvest") as mock_harvest,
            unittest.mock.patch("apps.core.scout.call_llm_extractor") as mock_llm,
        ):
            mock_llm.return_value = None
            mock_harvest.return_value = {
                "query": "Existing Band",
                "candidate_name": "Existing Band",
                "candidate_bio": "",
                "candidate_avatar": "",
                "links": [
                    {
                        "url": "https://youtube.com/@existingband",
                        "canonical_url": "https://youtube.com/@existingband",
                        "platform_slug": "youtube",
                        "handle_display": "@existingband",
                        "is_primary": False,
                    },
                    {
                        "url": "https://existingband.bandcamp.com",
                        "canonical_url": "https://existingband.bandcamp.com",
                        "platform_slug": "bandcamp",
                        "handle_display": "existingband",
                        "is_primary": False,
                    },
                ],
            }

            candidate = scout_creator_candidate("Existing Band")
            self.assertTrue(candidate["is_enrichment"])
            self.assertEqual(candidate["existing_creator_id"], str(creator.pk))
            yt_link = next(lnk for lnk in candidate["links"] if lnk["platform_slug"] == "youtube")
            bc_link = next(lnk for lnk in candidate["links"] if lnk["platform_slug"] == "bandcamp")
            self.assertTrue(yt_link["already_linked"])
            self.assertFalse(bc_link["already_linked"])


class ScoutPreviewAndBatchCommitViewTest(TestCase):
    def setUp(self):
        self.user = UserModel.objects.create_user("scout_curator")
        self.plat_yt, _ = SocialPlatform.objects.get_or_create(
            slug="youtube",
            defaults={"name": "YouTube", "icon_slug": "youtube", "base_url": "https://youtube.com"},
        )
        self.plat_bc, _ = SocialPlatform.objects.get_or_create(
            slug="bandcamp",
            defaults={
                "name": "Bandcamp",
                "icon_slug": "bandcamp",
                "base_url": "https://bandcamp.com",
            },
        )
        SubjectTag.objects.get_or_create(
            slug="music", defaults={"label": "Music", "tier": "PILLAR"}
        )

    def test_preview_requires_auth(self):
        resp = self.client.post(
            reverse("core:scout_preview"),
            data=json.dumps({"queries": ["test"]}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 401)

    def test_preview_validates_queries_count(self):
        self.client.force_login(self.user)
        # Empty
        resp = self.client.post(
            reverse("core:scout_preview"),
            data=json.dumps({"queries": []}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 400)
        # > 50
        resp51 = self.client.post(
            reverse("core:scout_preview"),
            data=json.dumps({"queries": [f"query_{i}" for i in range(51)]}),
            content_type="application/json",
        )
        self.assertEqual(resp51.status_code, 400)

    @unittest.mock.patch("apps.core.views.scout_creator_candidate")
    def test_preview_successful_batch(self, mock_scout):
        self.client.force_login(self.user)
        mock_scout.side_effect = lambda q: {
            "query": q,
            "name": f"Name for {q}",
            "bio": "Bio",
            "avatar_url": "",
            "pillar": "music",
            "tags": ["ambient"],
            "is_enrichment": False,
            "existing_creator_id": None,
            "links": [
                {
                    "url": f"https://youtube.com/@{q}",
                    "platform_slug": "youtube",
                    "handle_display": f"@{q}",
                    "selected": True,
                    "already_linked": False,
                }
            ],
        }
        resp = self.client.post(
            reverse("core:scout_preview"),
            data=json.dumps({"queries": ["ambient_artist", "techno_artist"]}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["valid"])
        self.assertEqual(len(data["candidates"]), 2)
        self.assertEqual(data["candidates"][0]["name"], "Name for ambient_artist")

    def test_commit_requires_auth(self):
        resp = self.client.post(
            reverse("core:scout_commit"),
            data=json.dumps({"candidates": []}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 401)

    def test_commit_rejects_empty_candidates(self):
        self.client.force_login(self.user)
        resp = self.client.post(
            reverse("core:scout_commit"),
            data=json.dumps({"candidates": []}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 400)

    def test_commit_creates_new_creator_and_records_vote(self):
        self.client.force_login(self.user)
        payload = {
            "candidates": [
                {
                    "name": "Nova Waves",
                    "bio": "Electronic dreams",
                    "avatar_url": "https://example.com/nova.jpg",
                    "pillar": "music",
                    "tags": ["synthwave", "ambient"],
                    "links": [
                        {
                            "url": "https://youtube.com/@novawaves",
                            "platform_slug": "youtube",
                            "handle_display": "@novawaves",
                            "selected": True,
                        },
                        {
                            "url": "https://novawaves.bandcamp.com",
                            "platform_slug": "bandcamp",
                            "handle_display": "novawaves",
                            "selected": False,  # unselected, should not be created
                        },
                    ],
                }
            ]
        }
        resp = self.client.post(
            reverse("core:scout_commit"),
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["valid"])
        self.assertEqual(data["creators_created"], 1)
        self.assertEqual(data["links_created"], 1)
        self.assertEqual(data["votes_created"], 1)

        creator = Creator.objects.get(name="Nova Waves")
        self.assertEqual(creator.bio, "Electronic dreams")
        self.assertEqual(creator.avatar_url, "https://example.com/nova.jpg")
        self.assertEqual(creator.social_links.count(), 1)
        self.assertEqual(creator.social_links.first().platform.slug, "youtube")

        # Check tags
        tag_slugs = set(creator.tags.values_list("slug", flat=True))
        self.assertIn("music", tag_slugs)
        self.assertIn("synthwave", tag_slugs)
        self.assertIn("ambient", tag_slugs)

        # Check tag attestation
        self.assertEqual(
            CreatorTagAttestation.objects.filter(user=self.user, creator=creator).count(),
            3,
        )

        # Check curator vote
        vote = CuratorVote.objects.get(user=self.user, creator=creator)
        self.assertEqual(vote.priority, 1)

    def test_commit_enriches_existing_creator_without_duplication(self):
        self.client.force_login(self.user)
        existing = Creator.objects.create(name="Original Creator", bio="Original bio")
        SocialLink.objects.create(
            creator=existing,
            platform=self.plat_yt,
            url="https://youtube.com/@original",
            handle_display="@original",
        )

        payload = {
            "candidates": [
                {
                    "existing_creator_id": str(existing.pk),
                    "name": "Original Creator",
                    "bio": "Updated bio",
                    "avatar_url": "https://example.com/new_avatar.jpg",
                    "pillar": "music",
                    "tags": ["folk"],
                    "links": [
                        {
                            "url": "https://youtube.com/@original",
                            "platform_slug": "youtube",
                            "handle_display": "@original",
                            "selected": True,
                        },
                        {
                            "url": "https://original.bandcamp.com",
                            "platform_slug": "bandcamp",
                            "handle_display": "original",
                            "selected": True,
                        },
                    ],
                }
            ]
        }
        resp = self.client.post(
            reverse("core:scout_commit"),
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["valid"])
        self.assertEqual(data["creators_created"], 0)
        self.assertEqual(data["links_created"], 1)

        self.assertEqual(Creator.objects.filter(name="Original Creator").count(), 1)
        existing.refresh_from_db()
        self.assertEqual(existing.avatar_url, "https://example.com/new_avatar.jpg")
        self.assertEqual(existing.social_links.count(), 2)
        self.assertTrue(CuratorVote.objects.filter(user=self.user, creator=existing).exists())

    def test_scout_commit_guards_existing_creator_name_from_non_staff_rename(self):
        self.client.force_login(self.user)
        self.assertFalse(self.user.is_staff)

        existing = Creator.objects.create(name="Authentic Band", bio="Original bio")
        payload = {
            "candidates": [
                {
                    "existing_creator_id": str(existing.id),
                    "name": "Malicious Tampered Rename",
                    "bio": "New bio",
                    "pillar": "music",
                    "links": [
                        {
                            "url": "https://authentic.bandcamp.com",
                            "platform_slug": "bandcamp",
                            "handle_display": "authentic",
                            "selected": True,
                        }
                    ],
                }
            ]
        }
        resp = self.client.post(
            reverse("core:scout_commit"),
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)

        existing.refresh_from_db()
        # Canonical name protected from rename!
        self.assertEqual(existing.name, "Authentic Band")
        # New link was safely added
        self.assertTrue(existing.social_links.filter(url="https://authentic.bandcamp.com").exists())


class AutoCheckAndPriorityStackingTest(TestCase):
    def setUp(self):
        self.user = UserModel.objects.create_user("did:key:stacking-user")
        self.plat, _ = SocialPlatform.objects.get_or_create(
            slug="youtube",
            defaults={
                "name": "YouTube",
                "icon_slug": "youtube",
                "base_url": "https://youtube.com",
            },
        )
        self.c1 = Creator.objects.create(name="Existing Creator 1")
        self.c2 = Creator.objects.create(name="Existing Creator 2")
        CuratorVote.objects.create(user=self.user, creator=self.c1, priority=1)
        CuratorVote.objects.create(user=self.user, creator=self.c2, priority=2)

    def test_ingest_auto_check_appends_to_bottom_of_stack(self):
        self.client.force_login(self.user)
        resp = self.client.post(
            reverse("core:ingest_creator"),
            data={
                "name": "Ingested Artist",
                "bio": "Fresh bio",
                "platform": self.plat.pk,
                "url": "https://youtube.com/@ingestedartist",
                "add_to_registry": "true",
            },
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["valid"])
        self.assertTrue(data["voted"])

        new_creator = Creator.objects.get(name="Ingested Artist")
        vote = CuratorVote.objects.get(user=self.user, creator=new_creator)
        self.assertEqual(vote.priority, 3)

        # Invariant: existing #1 is not displaced
        vote_c1 = CuratorVote.objects.get(user=self.user, creator=self.c1)
        self.assertEqual(vote_c1.priority, 1)

    def test_ingest_default_add_to_registry_when_omitted(self):
        self.client.force_login(self.user)
        resp = self.client.post(
            reverse("core:ingest_creator"),
            data={
                "name": "Omitted Flag Artist",
                "bio": "Bio",
                "platform": self.plat.pk,
                "url": "https://youtube.com/@omittedflag",
            },
        )
        self.assertEqual(resp.status_code, 200)
        new_creator = Creator.objects.get(name="Omitted Flag Artist")
        vote = CuratorVote.objects.get(user=self.user, creator=new_creator)
        self.assertEqual(vote.priority, 3)

    def test_ingest_with_add_to_registry_false_does_not_create_vote(self):
        self.client.force_login(self.user)
        resp = self.client.post(
            reverse("core:ingest_creator"),
            data={
                "name": "Unvoted Artist",
                "bio": "Bio",
                "platform": self.plat.pk,
                "url": "https://youtube.com/@unvotedartist",
                "add_to_registry": "false",
            },
        )
        self.assertEqual(resp.status_code, 200)
        new_creator = Creator.objects.get(name="Unvoted Artist")
        self.assertFalse(
            CuratorVote.objects.filter(user=self.user, creator=new_creator).exists()
        )

    def test_scout_commit_bottom_of_stack_priority_assignment(self):
        self.client.force_login(self.user)
        payload = {
            "candidates": [
                {
                    "name": "Scout Batch 1",
                    "bio": "Bio 1",
                    "avatar_url": "",
                    "pillar": "music",
                    "tags": [],
                    "links": [
                        {
                            "url": "https://youtube.com/@scoutbatch1",
                            "platform_slug": "youtube",
                            "handle_display": "@scoutbatch1",
                            "selected": True,
                        }
                    ],
                },
                {
                    "name": "Scout Batch 2",
                    "bio": "Bio 2",
                    "avatar_url": "",
                    "pillar": "music",
                    "tags": [],
                    "links": [
                        {
                            "url": "https://youtube.com/@scoutbatch2",
                            "platform_slug": "youtube",
                            "handle_display": "@scoutbatch2",
                            "selected": True,
                        }
                    ],
                },
            ]
        }
        resp = self.client.post(
            reverse("core:scout_commit"),
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)

        c_scout1 = Creator.objects.get(name="Scout Batch 1")
        c_scout2 = Creator.objects.get(name="Scout Batch 2")

        vote1 = CuratorVote.objects.get(user=self.user, creator=c_scout1)
        vote2 = CuratorVote.objects.get(user=self.user, creator=c_scout2)

        # Base had max_priority=2, so candidates get 3 and 4 sequentially
        self.assertEqual(vote1.priority, 3)
        self.assertEqual(vote2.priority, 4)

        # Invariant: existing #1 is never displaced
        self.assertEqual(
            CuratorVote.objects.get(user=self.user, creator=self.c1).priority, 1
        )


class TransparentLeaderboardSortLensesTest(TestCase):
    def setUp(self):
        self.u1 = UserModel.objects.create_user("did:key:lens-u1")
        self.u2 = UserModel.objects.create_user("did:key:lens-u2")
        self.u3 = UserModel.objects.create_user("did:key:lens-u3")

        # Star Artist: 2 votes, both #1 -> total=2, num_ones=2, conviction=4
        self.star = Creator.objects.create(name="Star Artist")
        CuratorVote.objects.create(user=self.u1, creator=self.star, priority=1)
        CuratorVote.objects.create(user=self.u2, creator=self.star, priority=1)

        # Mild Artist: 3 votes, 0 #1 -> total=3, num_ones=0, conviction=3
        self.mild = Creator.objects.create(name="Mild Artist")
        CuratorVote.objects.create(user=self.u1, creator=self.mild, priority=2)
        CuratorVote.objects.create(user=self.u2, creator=self.mild, priority=3)
        CuratorVote.objects.create(user=self.u3, creator=self.mild, priority=4)

    def test_conviction_sort_double_weights_number_one_placements(self):
        # On total votes: Mild (3) beats Star (2)
        resp_total = self.client.get(reverse("core:leaderboard") + "?sort=total")
        creators_total = resp_total.context["creators"]
        self.assertEqual(creators_total[0]["name"], "Mild Artist")
        self.assertEqual(creators_total[1]["name"], "Star Artist")

        # On conviction: Star (2 total + 2 #1 = 4) beats Mild (3 total + 0 #1 = 3)
        resp_conv = self.client.get(reverse("core:leaderboard") + "?sort=conviction")
        creators_conv = resp_conv.context["creators"]
        self.assertEqual(creators_conv[0]["name"], "Star Artist")
        self.assertEqual(creators_conv[0]["conviction_score"], 4)
        self.assertEqual(creators_conv[1]["name"], "Mild Artist")
        self.assertEqual(creators_conv[1]["conviction_score"], 3)

    def test_dominance_sort_orders_two_votes_ahead_of_single_vote_ties(self):
        # Create a single-vote 100% dominance creator
        solo = Creator.objects.create(name="Solo Artist")
        CuratorVote.objects.create(user=self.u3, creator=solo, priority=1)

        # Star Artist has 2 votes, 2 #1s -> 100%
        # Solo Artist has 1 vote, 1 #1 -> 100%
        # Star Artist (2 votes) must be ordered ahead of single-vote tie Solo Artist
        resp_dom = self.client.get(reverse("core:leaderboard") + "?sort=dominance")
        creators_dom = resp_dom.context["creators"]
        names = [c["name"] for c in creators_dom]
        star_idx = names.index("Star Artist")
        solo_idx = names.index("Solo Artist")
        self.assertLess(star_idx, solo_idx)

    def test_leaderboard_renders_transparent_sort_pills(self):
        resp = self.client.get(reverse("core:leaderboard"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Most Rated")
        self.assertContains(resp, "⚡ Conviction")
        self.assertContains(resp, "#1 Share %")
        self.assertContains(resp, "🔥 Velocity")


class PWAAndBrandAssetIntegrationTest(TestCase):
    def test_pwa_manifest_endpoint(self):
        resp = self.client.get("/manifest.json")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "application/manifest+json")
        data = json.loads(resp.content.decode("utf-8"))
        self.assertEqual(data.get("name"), "iyou_clar")
        self.assertEqual(data.get("short_name"), "Clar")
        self.assertEqual(data.get("display"), "standalone")
        icons = data.get("icons", [])
        self.assertTrue(any(i.get("src") == "/static/img/icon-192.png" for i in icons))
        self.assertTrue(any(i.get("src") == "/static/img/icon-512.png" for i in icons))

    def test_pwa_service_worker_endpoint(self):
        resp = self.client.get("/sw.js")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "application/javascript")
        self.assertEqual(resp.headers.get("Service-Worker-Allowed"), "/")
        self.assertIn("no-cache", resp.headers.get("Cache-Control", ""))
        content = resp.content.decode("utf-8")
        self.assertIn("iyou-clar-v1", content)
        self.assertIn("/static/css/output.css", content)
        self.assertIn("/api/", content)
        self.assertIn("127.0.0.1:9001", content)

    def test_base_template_standards_and_assets(self):
        resp = self.client.get(reverse("core:leaderboard"))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode("utf-8")

        # Zero Tailwind CDN (Rule 7)
        self.assertNotIn("cdn.tailwindcss.com", html)
        self.assertIn("css/output.css", html)

        # Dual light/dark Capricorn logo in header
        self.assertIn("img/logo_square_light.png", html)
        self.assertIn("img/logo_square_dark.gif", html)
        self.assertIn("img/logo_square_dark.png", html)
        self.assertIn("block dark:hidden", html)
        self.assertIn("hidden dark:block", html)

        # Favicons & PWA links
        self.assertIn("img/favicon.ico", html)
        self.assertIn("img/logo_square_sm.png", html)
        self.assertIn("img/icon-192.png", html)
        self.assertIn('href="/manifest.json"', html)
        self.assertIn("navigator.serviceWorker.register('/sw.js'", html)

        # Standard Footer ("The Polly Pattern") & Telemetry Strip
        self.assertIn("Curated Ledger of Authority & Ranking", html)
        self.assertIn("v1.0", html)
        self.assertIn("ws://127.0.0.1:9003", html)
        self.assertIn("127.0.0.1:9001", html)
        self.assertIn("AGPL-3.0", html)


class SmartScoutHarvesterFilteringAndInspectionTest(TestCase):
    def setUp(self):
        self.user = UserModel.objects.create_user(
            username="scout_curator",
            email="scout@example.com",
            password="testpassword123",
        )

    def test_harvester_noise_pruning(self):
        from .harvester import normalize_harvested_links

        noise_urls = [
            "https://bandcamp.com/login",
            "https://bandcamp.com/logout",
            "https://devlemons.bandcamp.com/cart",
            "https://devlemons.bandcamp.com/settings",
            "https://get.bandcamp.help/hc/en-us",
            "https://devlemons.bandcamp.com/album-art.jpg",
            "https://devlemons.bandcamp.com/logo.svg",
            "https://www.youtube.com",  # bare root
            "https://bandcamp.com",  # bare root
        ]
        results = normalize_harvested_links(noise_urls)
        self.assertEqual(len(results), 0)

    def test_bandcamp_canonical_root_collapsing(self):
        from .harvester import normalize_harvested_links

        urls = [
            "https://devlemons.bandcamp.com/album/delusional",
            "https://devlemons.bandcamp.com/track/night-owl",
            "https://devlemons.bandcamp.com/track/cyberpunk",
            "https://devlemons.bandcamp.com",
        ]
        results = normalize_harvested_links(urls)
        # Should collapse into a single canonical entry
        self.assertEqual(len(results), 1)
        item = results[0]
        self.assertEqual(item["url"], "https://devlemons.bandcamp.com")
        self.assertEqual(item["domain_display"], "devlemons.bandcamp.com")
        self.assertEqual(item["handle_display"], "devlemons")
        self.assertEqual(item["platform_slug"], "bandcamp")
        self.assertEqual(item["tier"], "primary")
        self.assertEqual(item["preview_url"], "https://devlemons.bandcamp.com/album/delusional")

    def test_youtube_subpath_canonical_root_collapsing(self):
        from .harvester import normalize_harvested_links

        urls = [
            "https://www.youtube.com/@devlemons/videos",
            "https://www.youtube.com/@devlemons/shorts",
            "https://www.youtube.com/@devlemons/releases",
            "https://www.youtube.com/@devlemons",
        ]
        results = normalize_harvested_links(urls)
        self.assertEqual(len(results), 1)
        item = results[0]
        self.assertEqual(item["url"], "https://www.youtube.com/@devlemons")
        self.assertEqual(item["domain_display"], "youtube.com/@devlemons")
        self.assertEqual(item["handle_display"], "@devlemons")
        self.assertEqual(item["platform_slug"], "youtube")
        self.assertEqual(item["tier"], "primary")

    def test_reference_tier_classification_and_humanized_labels(self):
        from .harvester import normalize_harvested_links

        urls = [
            "https://www.discogs.com/artist/18143030",
            "https://www.wikidata.org/wiki/Q108749321",
            "https://viaf.org/viaf/18143030",
            "https://www.allmusic.com/artist/dev-lemons-mn0003889123",
            "https://genius.com/artists/Dev-lemons",
            "https://www.instagram.com/devlemons",
            "https://www.tiktok.com/@devlemons",
            "https://music.apple.com/us/artist/dev-lemons/152912345",
        ]
        results = normalize_harvested_links(urls)
        by_domain = {r["domain_display"]: r for r in results}

        # Discogs: tier="reference", handle="Discogs · 18143030"
        discogs = by_domain["discogs.com/artist/18143030"]
        self.assertEqual(discogs["tier"], "reference")
        self.assertEqual(discogs["handle_display"], "Discogs · 18143030")

        # Wikidata: tier="reference", handle="Wikidata · Q108749321"
        wikidata = by_domain["wikidata.org/wiki/Q108749321"]
        self.assertEqual(wikidata["tier"], "reference")
        self.assertEqual(wikidata["handle_display"], "Wikidata · Q108749321")

        # VIAF: tier="reference", handle="VIAF Authority · 18143030"
        viaf = by_domain["viaf.org/viaf/18143030"]
        self.assertEqual(viaf["tier"], "reference")
        self.assertEqual(viaf["handle_display"], "VIAF Authority · 18143030")

        # AllMusic: tier="reference", handle="AllMusic · dev-lemons"
        allmusic = by_domain["allmusic.com/artist/dev-lemons-mn0003889123"]
        self.assertEqual(allmusic["tier"], "reference")
        self.assertEqual(allmusic["handle_display"], "AllMusic · dev-lemons")

        # Genius: tier="reference", handle="Genius · Dev-lemons"
        genius = by_domain["genius.com/artists/Dev-lemons"]
        self.assertEqual(genius["tier"], "reference")
        self.assertEqual(genius["handle_display"], "Genius · Dev-lemons")

        # Instagram: tier="primary", handle="Instagram · @devlemons"
        instagram = by_domain["instagram.com/devlemons"]
        self.assertEqual(instagram["tier"], "primary")
        self.assertEqual(instagram["handle_display"], "Instagram · @devlemons")

        # TikTok: tier="primary", handle="TikTok · @devlemons"
        tiktok = by_domain["tiktok.com/@devlemons"]
        self.assertEqual(tiktok["tier"], "primary")
        self.assertEqual(tiktok["handle_display"], "TikTok · @devlemons")

        # Apple Music: tier="primary", handle="Apple Music · dev-lemons"
        apple = by_domain["music.apple.com/us/artist/dev-lemons/152912345"]
        self.assertEqual(apple["tier"], "primary")
        self.assertEqual(apple["handle_display"], "Apple Music · dev-lemons")

    def test_scout_inspect_url_endpoint_ssrf_blocking(self):
        self.client.force_login(self.user)
        # 1. Loopback blocking
        resp_loopback = self.client.post(
            reverse("core:scout_inspect_url"),
            data=json.dumps({"url": "http://127.0.0.1:8000/internal"}),
            content_type="application/json",
        )
        self.assertEqual(resp_loopback.status_code, 400)
        data = resp_loopback.json()
        self.assertFalse(data.get("valid"))
        self.assertIn("Security check failed", data.get("error", ""))

        # 2. Private IP blocking
        resp_private = self.client.post(
            reverse("core:scout_inspect_url"),
            data=json.dumps({"url": "http://192.168.1.1/admin"}),
            content_type="application/json",
        )
        self.assertEqual(resp_private.status_code, 400)
        self.assertFalse(resp_private.json().get("valid"))

    @unittest.mock.patch("apps.core.views.safe_fetch_url")
    def test_scout_inspect_url_valid_metadata_and_embed(self, mock_fetch):
        self.client.force_login(self.user)
        mock_html = """
        <html>
        <head>
          <title>Dev Lemons Official</title>
          <meta property="og:title" content="Dev Lemons - Musician & Creator" />
          <meta property="og:description" content="Independent alt-pop producer." />
          <meta property="og:image" content="https://example.com/devlemons.jpg" />
        </head>
        <body><h1>Hello</h1></body>
        </html>
        """
        mock_fetch.return_value = ("https://example.com/devlemons", mock_html, {})

        resp = self.client.post(
            reverse("core:scout_inspect_url"),
            data=json.dumps({"url": "https://example.com/devlemons"}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data.get("valid"))
        self.assertEqual(data.get("status_code"), 200)
        self.assertEqual(data.get("title"), "Dev Lemons - Musician & Creator")
        self.assertEqual(data.get("description"), "Independent alt-pop producer.")
        self.assertEqual(data.get("image"), "https://example.com/devlemons.jpg")

class CreatorLifecycleAndLineageTest(TestCase):
    def setUp(self):
        self.user = UserModel.objects.create_user(
            username="did:key:z6MkhaXgBZDvotDkL5257faiz4zMr4YD45GNFHEX266pm8MR",
            email="curator@example.com",
        )

    def test_model_fields_and_lineage_relations(self):
        # Ensemble and solo member
        ensemble = Creator.objects.create(
            name="The Beatles",
            entity_kind="GROUP_ENSEMBLE",
            lifecycle_status="DEFUNCT_ARCHIVAL",
        )
        john = Creator.objects.create(
            name="John Lennon",
            entity_kind="INDIVIDUAL",
            lifecycle_status="IN_MEMORIAM",
        )
        paul = Creator.objects.create(
            name="Paul McCartney",
            entity_kind="INDIVIDUAL",
            lifecycle_status="ACTIVE",
        )
        ensemble.members.add(john, paul)

        # Show brand with predecessor
        show = Creator.objects.create(
            name="The Charlie Kirk Show",
            entity_kind="SHOW_BRAND",
            lifecycle_status="ACTIVE",
            successor_to=john,
        )

        self.assertIn(john, ensemble.members.all())
        self.assertIn(paul, ensemble.members.all())
        self.assertIn(ensemble, john.ensembles.all())
        self.assertIn(show, john.successors.all())
        self.assertEqual(show.successor_to, john)

    def test_claim_lockout_for_in_memoriam_and_defunct_archival(self):
        self.client.force_login(self.user)

        dead_creator = Creator.objects.create(
            name="Deceased Artist",
            entity_kind="INDIVIDUAL",
            lifecycle_status="IN_MEMORIAM",
            verification_token="token-in-mem",
        )
        archival_group = Creator.objects.create(
            name="Disbanded Band",
            entity_kind="GROUP_ENSEMBLE",
            lifecycle_status="DEFUNCT_ARCHIVAL",
            verification_token="token-defunct",
        )

        # 1. Standard DID claim view
        resp_dead = self.client.post(
            reverse("core:claim", kwargs={"creator_id": dead_creator.pk}),
            data={"did": "did:key:attacker"},
        )
        self.assertEqual(resp_dead.status_code, 403)

        resp_arch = self.client.post(
            reverse("core:claim", kwargs={"creator_id": archival_group.pk}),
            data={"did": "did:key:attacker"},
        )
        self.assertEqual(resp_arch.status_code, 403)

        # 2. Nostr claim view
        resp_nostr_dead = self.client.post(
            reverse("core:claim_nostr", kwargs={"creator_id": dead_creator.pk}),
            data=json.dumps({"pubkey": "deadbeef", "signature": "sig"}),
            content_type="application/json",
        )
        self.assertEqual(resp_nostr_dead.status_code, 403)

        resp_nostr_arch = self.client.post(
            reverse("core:claim_nostr", kwargs={"creator_id": archival_group.pk}),
            data=json.dumps({"pubkey": "deadbeef", "signature": "sig"}),
            content_type="application/json",
        )
        self.assertEqual(resp_nostr_arch.status_code, 403)

        # 3. Token verify view
        resp_verify_dead = self.client.post(
            reverse("core:verify", kwargs={"creator_id": dead_creator.pk}),
        )
        self.assertEqual(resp_verify_dead.status_code, 403)

    def test_leaderboard_lifecycle_filtering(self):
        active_creator = Creator.objects.create(
            name="Active Artist",
            lifecycle_status="ACTIVE",
        )
        in_mem_creator = Creator.objects.create(
            name="In Memoriam Legend",
            lifecycle_status="IN_MEMORIAM",
        )
        defunct_band = Creator.objects.create(
            name="Defunct Historic Band",
            lifecycle_status="DEFUNCT_ARCHIVAL",
        )

        # All creators (default)
        resp_all = self.client.get(reverse("core:leaderboard"))
        self.assertContains(resp_all, active_creator.name)
        self.assertContains(resp_all, in_mem_creator.name)
        self.assertContains(resp_all, defunct_band.name)

        # Active filter (?lifecycle=active)
        resp_active = self.client.get(reverse("core:leaderboard") + "?lifecycle=active")
        self.assertContains(resp_active, active_creator.name)
        self.assertNotContains(resp_active, in_mem_creator.name)
        self.assertNotContains(resp_active, defunct_band.name)

        # Archival filter (?lifecycle=archival)
        resp_archival = self.client.get(reverse("core:leaderboard") + "?lifecycle=archival")
        self.assertNotContains(resp_archival, active_creator.name)
        self.assertContains(resp_archival, in_mem_creator.name)
        self.assertContains(resp_archival, defunct_band.name)

    def test_leaderboard_renders_badges_claims_locked_and_lineage(self):
        ensemble = Creator.objects.create(
            name="The Velvet Underground",
            entity_kind="GROUP_ENSEMBLE",
            lifecycle_status="DEFUNCT_ARCHIVAL",
        )
        lou = Creator.objects.create(
            name="Lou Reed",
            entity_kind="INDIVIDUAL",
            lifecycle_status="IN_MEMORIAM",
        )
        ensemble.members.add(lou)

        resp = self.client.get(reverse("core:leaderboard"))
        self.assertEqual(resp.status_code, 200)

        # Badges
        self.assertContains(resp, "🕯️ In Memoriam")
        self.assertContains(resp, "🏛️ Archival Group")

        # Claims locked indicator
        self.assertContains(resp, "🔒 Claims Locked")

        # Lineage chips
        self.assertContains(resp, "Lineage & Affiliations")
        self.assertContains(resp, "The Velvet Underground")
        self.assertContains(resp, "Lou Reed")

    def test_creator_manifest_api_lineage_and_lifecycle(self):
        founder = Creator.objects.create(
            name="Founder Creator",
            entity_kind="INDIVIDUAL",
            lifecycle_status="IN_MEMORIAM",
        )
        show = Creator.objects.create(
            name="Sovereign Broadcast Show",
            entity_kind="SHOW_BRAND",
            lifecycle_status="ACTIVE",
            successor_to=founder,
        )

        resp = self.client.get(
            reverse("core:creator_manifest_by_id", kwargs={"creator_id": show.pk})
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()

        self.assertEqual(data.get("entity_kind"), "SHOW_BRAND")
        self.assertEqual(data.get("lifecycle_status"), "ACTIVE")
        self.assertIn("lineage", data)
        self.assertEqual(data["lineage"]["successor_to"]["id"], str(founder.id))
        self.assertEqual(data["lineage"]["successor_to"]["name"], "Founder Creator")
        self.assertEqual(data["lineage"]["successor_to"]["lifecycle_status"], "IN_MEMORIAM")

    def test_creator_manifest_by_handle_unified_fields(self):
        founder = Creator.objects.create(
            name="Ancient Maestro",
            entity_kind="INDIVIDUAL",
            lifecycle_status="IN_MEMORIAM",
        )
        band = Creator.objects.create(
            name="Cosmic Ensemble",
            entity_kind="GROUP_ENSEMBLE",
            lifecycle_status="ACTIVE",
            successor_to=founder,
        )
        member1 = Creator.objects.create(
            name="Synthesizer Lead",
            entity_kind="INDIVIDUAL",
            lifecycle_status="ACTIVE",
        )
        band.members.add(member1)

        platform, _ = SocialPlatform.objects.get_or_create(
            slug="youtube",
            defaults={
                "label": "YouTube",
                "icon_slug": "youtube",
                "order_rank": 1,
            },
        )
        SocialLink.objects.create(
            creator=band,
            platform=platform,
            url="https://youtube.com/@cosmicensemble",
            handle_display="@cosmicensemble",
            is_primary=True,
        )

        resp = self.client.get("/api/v1/creators/by-handle/@cosmicensemble/manifest.json")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()

        self.assertEqual(data.get("entity_kind"), "GROUP_ENSEMBLE")
        self.assertEqual(data.get("lifecycle_status"), "ACTIVE")
        self.assertIn("lineage", data)
        self.assertEqual(data["lineage"]["successor_to"]["id"], str(founder.id))
        self.assertEqual(len(data["lineage"]["members"]), 1)
        self.assertEqual(data["lineage"]["members"][0]["id"], str(member1.id))
        self.assertIn("platforms", data)
        self.assertEqual(data["platforms"][0]["platform_slug"], "youtube")
        self.assertIn("curation", data)

    def test_cross_satellite_jump_links_in_drawer(self):
        yt_platform, _ = SocialPlatform.objects.get_or_create(
            slug="youtube",
            defaults={"label": "YouTube", "icon_slug": "youtube", "order_rank": 10},
        )
        video_creator = Creator.objects.create(
            name="Video Broadcaster",
            entity_kind="SHOW_BRAND",
            lifecycle_status="ACTIVE",
        )
        SocialLink.objects.create(
            creator=video_creator,
            platform=yt_platform,
            url="https://youtube.com/@videocaster",
            handle_display="@videocaster",
            is_primary=True,
        )

        art_tag = SubjectTag.objects.create(
            label="Visual Arts",
            slug="visual-arts",
            tier="PILLAR",
        )
        art_creator = Creator.objects.create(
            name="Canvas Painter",
            entity_kind="INDIVIDUAL",
            lifecycle_status="ACTIVE",
        )
        art_creator.tags.add(art_tag)

        sp_platform, _ = SocialPlatform.objects.get_or_create(
            slug="spotify",
            defaults={"label": "Spotify", "icon_slug": "spotify", "order_rank": 20},
        )
        audio_creator = Creator.objects.create(
            name="Sonic Musician",
            entity_kind="INDIVIDUAL",
            lifecycle_status="ACTIVE",
        )
        SocialLink.objects.create(
            creator=audio_creator,
            platform=sp_platform,
            url="https://open.spotify.com/artist/sonic123",
            handle_display="@sonicmusician",
            is_primary=True,
        )

        podcast_tag = SubjectTag.objects.create(
            label="Podcasts",
            slug="podcasts",
            tier="PILLAR",
        )
        podcast_creator = Creator.objects.create(
            name="Deep Dive Podcast",
            entity_kind="SHOW_BRAND",
            lifecycle_status="ACTIVE",
        )
        podcast_creator.tags.add(podcast_tag)

        _ = Creator.objects.create(
            name="Historic Legend",
            entity_kind="INDIVIDUAL",
            lifecycle_status="IN_MEMORIAM",
        )

        resp = self.client.get(reverse("core:leaderboard"))
        self.assertEqual(resp.status_code, 200)
        content = resp.content.decode("utf-8")

        self.assertIn("[ 📺 Open Channel on iyou_show ↗ ]", content)
        self.assertIn("https://show.iyou.me/@videocaster", content)

        self.assertIn("[ 🎧 Listen on iyou_hear ↗ ]", content)
        from django.conf import settings
        hear_base = getattr(settings, "HEAR_BASE_URL", "https://hear.iyou.me").rstrip("/")
        self.assertIn(f"{hear_base}/@sonicmusician", content)
        self.assertIn(f"{hear_base}/@deep-dive-podcast", content)

        self.assertIn("[ 🖼️ View Gallery on iyou_muse ↗ ]", content)
        self.assertIn("https://muse.iyou.me/@canvas-painter", content)

        self.assertIn("[ 🕯️ Memorial on iyou_life ↗ ]", content)
        self.assertIn("https://life.iyou.me", content)

    def test_creator_lineage_update_permissions_and_mutation(self):
        staff_user = UserModel.objects.create_user("staff-lineage", is_staff=True)
        normal_user = UserModel.objects.create_user("normal-curator", is_staff=False)
        claimed_user = UserModel.objects.create_user("owner-user", is_staff=False)

        c1 = Creator.objects.create(
            name="Main Broadcast",
            entity_kind="INDIVIDUAL",
            lifecycle_status="ACTIVE",
            claimed_by_did=claimed_user.username,
            is_verified=True,
        )
        c2 = Creator.objects.create(
            name="Predecessor Show",
            entity_kind="SHOW_BRAND",
            lifecycle_status="DEFUNCT_ARCHIVAL",
        )
        c3 = Creator.objects.create(
            name="Ensemble Musician",
            entity_kind="INDIVIDUAL",
            lifecycle_status="ACTIVE",
        )

        url = reverse("core:creator_lineage_update", kwargs={"creator_id": c1.pk})

        # 1. Unauthenticated -> 302 redirect
        resp = self.client.post(url, {"entity_kind": "SHOW_BRAND"})
        self.assertEqual(resp.status_code, 302)

        # 2. Non-staff, non-owner -> 403 Forbidden
        self.client.force_login(normal_user)
        resp = self.client.post(url, {"entity_kind": "SHOW_BRAND"})
        self.assertEqual(resp.status_code, 403)

        # 3. Verified owner of ACTIVE creator -> Allowed
        self.client.force_login(claimed_user)
        payload = {
            "entity_kind": "SHOW_BRAND",
            "lifecycle_status": "ACTIVE",
            "successor_to_id": str(c2.pk),
            "member_ids": [str(c3.pk)],
        }
        resp = self.client.post(url, data=payload, content_type="application/json")
        self.assertEqual(resp.status_code, 200)
        c1.refresh_from_db()
        self.assertEqual(c1.entity_kind, "SHOW_BRAND")
        self.assertEqual(c1.successor_to, c2)
        self.assertEqual(list(c1.members.all()), [c3])

        # 4. Self as successor rejected with 400
        self.client.force_login(staff_user)
        bad_payload = {"successor_to_id": str(c1.pk)}
        resp = self.client.post(url, data=bad_payload, content_type="application/json")
        self.assertEqual(resp.status_code, 400)

        # 5. Staff user can mutate lifecycle_status to IN_MEMORIAM and remove successor
        staff_payload = {
            "lifecycle_status": "IN_MEMORIAM",
            "successor_to_id": "",
            "member_ids": [],
        }
        resp = self.client.post(url, data=staff_payload, content_type="application/json")
        self.assertEqual(resp.status_code, 200)
        c1.refresh_from_db()
        self.assertEqual(c1.lifecycle_status, "IN_MEMORIAM")
        self.assertIsNone(c1.successor_to)
        self.assertEqual(c1.members.count(), 0)


class SmartScoutUpgradesTest(TestCase):
    def setUp(self):
        self.yt, _ = SocialPlatform.objects.get_or_create(
            slug="youtube",
            defaults={"label": "YouTube", "icon_slug": "youtube", "order_rank": 10},
        )
        self.sp, _ = SocialPlatform.objects.get_or_create(
            slug="spotify",
            defaults={"label": "Spotify", "icon_slug": "spotify", "order_rank": 20},
        )
        self.ap, _ = SocialPlatform.objects.get_or_create(
            slug="apple_music",
            defaults={"label": "Apple Music", "icon_slug": "app", "order_rank": 30},
        )

    @unittest.mock.patch("apps.core.harvester.safe_fetch_url")
    def test_second_hop_spidering_preserves_multiple_youtube_channels(self, mock_fetch):
        from .harvester import harvest

        def fake_fetch(url, **kwargs):
            if "/artist/?query=" in url:
                return (
                    url,
                    json.dumps({
                        "artists": [
                            {"id": "mbid-dev", "name": "Dev Lemons"}
                        ]
                    }),
                    {},
                )
            elif "/artist/mbid-dev" in url:
                return (
                    url,
                    json.dumps({
                        "name": "Dev Lemons",
                        "relations": [
                            {
                                "type": "official homepage",
                                "url": {"resource": "https://devlemons.org"},
                            }
                        ],
                    }),
                    {},
                )
            elif "devlemons.org" in url:
                html = """
                <html>
                  <body>
                    <a href="https://www.youtube.com/@devlimes">Dev Limes Channel</a>
                    <a href="https://www.youtube.com/@DevLemons">Dev Lemons Main Channel</a>
                    <a href="https://www.instagram.com/devlemons">Instagram</a>
                  </body>
                </html>
                """
                return (url, html, {})
            return (url, "{}", {})

        mock_fetch.side_effect = fake_fetch
        data = harvest("Dev Lemons")

        yt_links = [lnk for lnk in data["links"] if lnk["platform_slug"] == "youtube"]
        self.assertEqual(len(yt_links), 2)
        urls = {lnk["url"] for lnk in yt_links}
        self.assertIn("https://www.youtube.com/@devlimes", urls)
        self.assertIn("https://www.youtube.com/@DevLemons", urls)
        for lnk in yt_links:
            self.assertEqual(lnk["tier"], "primary")

        # Verify Instagram captured from second hop
        ig_links = [lnk for lnk in data["links"] if "instagram.com" in lnk["url"]]
        self.assertTrue(len(ig_links) >= 1)

    @unittest.mock.patch("apps.core.harvester.safe_fetch_url")
    def test_fallback_itunes_and_wikidata_when_musicbrainz_empty(self, mock_fetch):
        from .harvester import harvest

        def fake_fetch(url, **kwargs):
            if "/artist/?query=" in url:
                return (url, json.dumps({"artists": []}), {})
            elif "itunes.apple.com/search" in url:
                return (
                    url,
                    json.dumps({
                        "results": [
                            {
                                "artistName": "Dizzee Rascal",
                                "artistLinkUrl": (
                                    "https://music.apple.com/us/artist/dizzee-rascal/215783"
                                ),
                            }
                        ]
                    }),
                    {},
                )
            elif "wikidata.org" in url:
                wikidata_json = {
                    "entities": {
                        "Q361735": {
                            "labels": {"en": {"value": "Dizzee Rascal"}},
                            "descriptions": {"en": {"value": "British MC and rapper"}},
                            "claims": {
                                "P856": [{
                                    "mainsnak": {
                                        "datavalue": {"value": "http://www.dizzeerascal.co.uk"}
                                    }
                                }],
                                "P2397": [{
                                    "mainsnak": {
                                        "datavalue": {"value": "UCxyz123channel"}
                                    }
                                }],
                                "P1902": [{
                                    "mainsnak": {
                                        "datavalue": {"value": "0w11spid"}
                                    }
                                }],
                            },
                        }
                    }
                }
                return (url, json.dumps(wikidata_json), {})
            return (url, "{}", {})

        mock_fetch.side_effect = fake_fetch
        data = harvest("Dizzee Rascal")

        self.assertEqual(data["title"], "Dizzee Rascal")
        self.assertEqual(data["description"], "British MC and rapper")

        urls = [lnk["url"] for lnk in data["links"]]
        self.assertIn("https://music.apple.com/us/artist/dizzee-rascal/215783", urls)
        self.assertIn("http://www.dizzeerascal.co.uk", urls)
        self.assertIn("https://www.youtube.com/channel/UCxyz123channel", urls)
        self.assertIn("https://open.spotify.com/artist/0w11spid", urls)
        self.assertIn("https://en.wikipedia.org/wiki/Dizzee_Rascal", urls)

    def test_apple_music_regional_deduplication(self):
        from .harvester import normalize_apple_music_url, normalize_harvested_links

        norm_gb = normalize_apple_music_url(
            "https://music.apple.com/gb/artist/dizzee-rascal/215783"
        )
        norm_de = normalize_apple_music_url(
            "https://music.apple.com/de/artist/dizzee-rascal/215783?l=en"
        )
        self.assertEqual(norm_gb, "https://music.apple.com/us/artist/dizzee-rascal/215783")
        self.assertEqual(norm_de, "https://music.apple.com/us/artist/dizzee-rascal/215783")

        links = normalize_harvested_links([
            "https://music.apple.com/gb/artist/dizzee-rascal/215783",
            "https://music.apple.com/us/artist/dizzee-rascal/215783",
        ])
        apple_links = [lnk for lnk in links if lnk["platform_slug"] == "apple_music"]
        self.assertEqual(len(apple_links), 1)
        self.assertEqual(
            apple_links[0]["url"],
            "https://music.apple.com/us/artist/dizzee-rascal/215783",
        )
        self.assertEqual(apple_links[0]["handle_display"], "Apple Music · dizzee-rascal")

    def test_clean_platform_labels_and_handles(self):
        from .harvester import classify_link

        res = classify_link("https://open.spotify.com/artist/0w11spid")
        self.assertEqual(res["handle_display"], "Spotify Artist")
        self.assertEqual(res["domain_display"], "open.spotify.com/artist/...")
        self.assertEqual(res["tier"], "primary")

        res = classify_link("https://tidal.com/artist/12345")
        self.assertEqual(res["handle_display"], "Tidal · Artist")
        self.assertEqual(res["platform_label"], "Tidal")

        res = classify_link("https://deezer.com/artist/12345")
        self.assertEqual(res["handle_display"], "Deezer · Artist")
        self.assertEqual(res["platform_label"], "Deezer")

        res = classify_link("https://open.qobuz.com/artist/12345")
        self.assertEqual(res["handle_display"], "Qobuz · Artist")
        self.assertEqual(res["platform_label"], "Qobuz")

        res = classify_link("https://music.amazon.com/artists/B00123")
        self.assertEqual(res["handle_display"], "Amazon Music")
        self.assertEqual(res["platform_label"], "Amazon Music")

        res = classify_link("https://audiomack.com/dizzee-rascal")
        self.assertEqual(res["handle_display"], "Audiomack · dizzee-rascal")
        self.assertEqual(res["platform_label"], "Audiomack")

        res = classify_link("https://threads.net/@dizzeerascal")
        self.assertEqual(res["handle_display"], "Threads · @dizzeerascal")
        self.assertEqual(res["platform_label"], "Threads")

        res = classify_link("https://facebook.com/dizzeerascal")
        self.assertEqual(res["handle_display"], "Facebook · dizzeerascal")
        self.assertEqual(res["platform_label"], "Facebook")

        res = classify_link("https://rateyourmusic.com/artist/dizzee-rascal")
        self.assertEqual(res["handle_display"], "RateYourMusic · dizzee-rascal")
        self.assertEqual(res["tier"], "reference")
        self.assertEqual(res["platform_label"], "RateYourMusic")


class CreatorSearchApiTest(TestCase):
    def setUp(self):
        self.yt, _ = SocialPlatform.objects.get_or_create(
            slug="youtube",
            defaults={"label": "YouTube", "icon_slug": "youtube", "order_rank": 10},
        )
        self.sp, _ = SocialPlatform.objects.get_or_create(
            slug="spotify",
            defaults={"label": "Spotify", "icon_slug": "spotify", "order_rank": 20},
        )
        self.bc, _ = SocialPlatform.objects.get_or_create(
            slug="bandcamp",
            defaults={"label": "Bandcamp", "icon_slug": "bandcamp", "order_rank": 30},
        )
        self.tw, _ = SocialPlatform.objects.get_or_create(
            slug="x_twitter",
            defaults={"label": "X / Twitter", "icon_slug": "x_twitter", "order_rank": 40},
        )

        music_tag = SubjectTag.objects.create(
            label="Music", slug="music", tier="PILLAR"
        )
        visual_tag = SubjectTag.objects.create(
            label="Visual Art", slug="visual-art", tier="PILLAR"
        )
        tech_tag = SubjectTag.objects.create(
            label="Technology", slug="technology", tier="PILLAR"
        )

        # 1. Dev Lemons (Music, Active, YouTube + Spotify + Bandcamp, 2 votes)
        self.dev = Creator.objects.create(
            name="Dev Lemons",
            entity_kind="INDIVIDUAL",
            lifecycle_status="ACTIVE",
            bio="Indie pop artist and music educator",
        )
        self.dev.tags.add(music_tag)
        SocialLink.objects.create(
            creator=self.dev,
            platform=self.yt,
            url="https://youtube.com/@devlemons",
            handle_display="@devlemons",
            is_primary=True,
        )
        SocialLink.objects.create(
            creator=self.dev,
            platform=self.sp,
            url="https://open.spotify.com/artist/devlemons",
            handle_display="Spotify Artist",
        )
        SocialLink.objects.create(
            creator=self.dev,
            platform=self.bc,
            url="https://devlemons.bandcamp.com",
            handle_display="devlemons",
        )
        u1 = UserModel.objects.create_user("did:key:user1")
        u2 = UserModel.objects.create_user("did:key:user2")
        CuratorVote.objects.create(user=u1, creator=self.dev, priority=1)
        CuratorVote.objects.create(user=u2, creator=self.dev, priority=2)

        # 2. Dizzee Rascal (Music, Active, Spotify)
        self.dizzee = Creator.objects.create(
            name="Dizzee Rascal",
            entity_kind="INDIVIDUAL",
            lifecycle_status="ACTIVE",
            bio="Pioneer of grime music and British MC",
        )
        self.dizzee.tags.add(music_tag)
        SocialLink.objects.create(
            creator=self.dizzee,
            platform=self.sp,
            url="https://open.spotify.com/artist/dizzee",
            handle_display="@dizzeerascal",
            is_primary=True,
        )

        # 3. Historic Legend (In Memoriam, Defunct/Archival)
        self.legend = Creator.objects.create(
            name="Historic Legend",
            entity_kind="INDIVIDUAL",
            lifecycle_status="IN_MEMORIAM",
            bio="Archival jazz composer and pioneer",
        )

        # 4. Visual Artisan (Visual Art, Blossom avatar)
        self.artisan = Creator.objects.create(
            name="Visual Artisan",
            entity_kind="INDIVIDUAL",
            lifecycle_status="ACTIVE",
            bio="Digital canvas painter and 3D sculptor",
            avatar_blossom_hash="a" * 64,
        )
        self.artisan.tags.add(visual_tag)

        # 5. Tech Video Reviewer (Show, Active, YouTube)
        self.tech = Creator.objects.create(
            name="Tech Video Reviewer",
            entity_kind="SHOW_BRAND",
            lifecycle_status="ACTIVE",
            bio="Weekly hardware teardowns and tech reviews",
        )
        self.tech.tags.add(tech_tag)
        SocialLink.objects.create(
            creator=self.tech,
            platform=self.yt,
            url="https://youtube.com/@techreviews",
            handle_display="@techreviews",
            is_primary=True,
        )

    def test_search_all_default(self):
        resp = self.client.get(reverse("core:api_creator_search"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Access-Control-Allow-Origin"], "*")
        data = resp.json()
        self.assertEqual(data["spec"], "OMNI-CREATOR-SPEC-V1")
        self.assertEqual(data["count"], 5)
        self.assertEqual(len(data["results"]), 5)

        # First result should be Dev Lemons due to highest curator vote count (2)
        top = data["results"][0]
        self.assertEqual(top["canonical_name"], "Dev Lemons")
        self.assertEqual(top["handle"], "devlemons")
        self.assertEqual(top["pillar"], "MUSIC")
        self.assertEqual(top["entity_kind"], "INDIVIDUAL")
        self.assertEqual(top["lifecycle_status"], "ACTIVE")
        self.assertFalse(top["is_verified"])
        self.assertIn("/api/v1/creators/by-handle/@devlemons/manifest.json", top["manifest_url"])
        self.assertEqual(top["platforms"], ["youtube", "spotify", "bandcamp"])
        self.assertEqual(top["curation"]["total_attested_curators"], 2)
        self.assertEqual(top["curation"]["number_one_picks"], 1)

    def test_search_by_query_q(self):
        # Match by name
        resp = self.client.get(reverse("core:api_creator_search") + "?q=lemons")
        data = resp.json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["canonical_name"], "Dev Lemons")

        # Match by handle with @
        resp = self.client.get(reverse("core:api_creator_search") + "?q=@techreviews")
        data = resp.json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["canonical_name"], "Tech Video Reviewer")

        # Match by bio substring
        resp = self.client.get(reverse("core:api_creator_search") + "?q=sculptor")
        data = resp.json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["canonical_name"], "Visual Artisan")

    def test_search_by_pillar(self):
        resp = self.client.get(reverse("core:api_creator_search") + "?pillar=music")
        data = resp.json()
        self.assertEqual(data["count"], 2)
        names = {r["canonical_name"] for r in data["results"]}
        self.assertEqual(names, {"Dev Lemons", "Dizzee Rascal"})

        resp = self.client.get(reverse("core:api_creator_search") + "?pillar=visual-art")
        data = resp.json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["canonical_name"], "Visual Artisan")

    def test_search_by_lifecycle(self):
        resp = self.client.get(reverse("core:api_creator_search") + "?lifecycle=IN_MEMORIAM")
        data = resp.json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["canonical_name"], "Historic Legend")

        resp = self.client.get(reverse("core:api_creator_search") + "?lifecycle=active")
        data = resp.json()
        self.assertEqual(data["count"], 4)

    def test_search_by_media(self):
        # Video: Dev Lemons & Tech Video Reviewer have YouTube links
        resp = self.client.get(reverse("core:api_creator_search") + "?media=video")
        data = resp.json()
        names = {r["canonical_name"] for r in data["results"]}
        self.assertEqual(names, {"Dev Lemons", "Tech Video Reviewer"})

        # Audio: Dev Lemons & Dizzee Rascal have Spotify / Bandcamp / Music tag
        resp = self.client.get(reverse("core:api_creator_search") + "?media=audio")
        data = resp.json()
        names = {r["canonical_name"] for r in data["results"]}
        self.assertEqual(names, {"Dev Lemons", "Dizzee Rascal"})

        # Visual: Visual Artisan has visual-art tag and Blossom hash
        resp = self.client.get(reverse("core:api_creator_search") + "?media=visual")
        data = resp.json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["canonical_name"], "Visual Artisan")

    def test_search_limit_clamping(self):
        resp = self.client.get(reverse("core:api_creator_search") + "?limit=2")
        data = resp.json()
        self.assertEqual(data["count"], 2)
        self.assertEqual(len(data["results"]), 2)

        # Negative limit falls back to default 20
        resp = self.client.get(reverse("core:api_creator_search") + "?limit=-10")
        data = resp.json()
        self.assertEqual(data["count"], 5)

        # Excessive limit clamped to 50
        resp = self.client.get(reverse("core:api_creator_search") + "?limit=999")
        data = resp.json()
        self.assertEqual(data["count"], 5)

    def test_cors_options_preflight(self):
        resp = self.client.options(reverse("core:api_creator_search"))
        self.assertEqual(resp.status_code, 204)
        self.assertEqual(resp["Access-Control-Allow-Origin"], "*")
        self.assertIn("GET", resp["Access-Control-Allow-Methods"])
        self.assertIn("OPTIONS", resp["Access-Control-Allow-Methods"])


class Nip05AndBacklinkVerificationTest(TestCase):
    def setUp(self):
        self.custom_platform, _ = SocialPlatform.objects.get_or_create(
            slug="custom_web",
            defaults={"label": "Custom Web", "icon_slug": "web", "order_rank": 99},
        )
        self.nostr_platform, _ = SocialPlatform.objects.get_or_create(
            slug="nostr",
            defaults={"label": "Nostr", "icon_slug": "nos", "order_rank": 95},
        )

        self.dev_pubkey = "3bf0c63fcb93463407af97b5e0903dcc3cedb50a4d429cb7381d30528f374f3c"
        self.jack_pubkey = "7b13e9a062dc4db29426382902f5a6b100000000000000000000000000000000"

        # 1. Dev Lemons - Verified with nostr: DID
        self.dev = Creator.objects.create(
            name="Dev Lemons",
            is_verified=True,
            claimed_by_did=f"nostr:{self.dev_pubkey}",
        )
        SocialLink.objects.create(
            creator=self.dev,
            platform=self.custom_platform,
            url="https://devlemons.org",
            handle_display="@devlemons",
            is_primary=True,
        )

        # 2. Jack Mallers - Verified with did:key + verified Nostr SocialLink
        self.jack = Creator.objects.create(
            name="Jack Mallers",
            is_verified=True,
            claimed_by_did="did:key:z6MkhaXgBZDvotDkL5257faiz45748hfK488484hf848",
        )
        SocialLink.objects.create(
            creator=self.jack,
            platform=self.nostr_platform,
            url=f"nostr:{self.jack_pubkey}",
            handle_display=f"nostr:{self.jack_pubkey}",
            is_verified=True,
            is_primary=True,
        )

        # 3. Unverified Creator - nostr: DID but is_verified=False
        self.unverified = Creator.objects.create(
            name="Unverified Creator",
            is_verified=False,
            claimed_by_did="nostr:1111111111111111111111111111111111111111111111111111111111111111",
        )

        # 4. DidKey Only - is_verified=True but no Nostr link/key
        self.did_only = Creator.objects.create(
            name="DidKey Only",
            is_verified=True,
            claimed_by_did="did:key:z6Mkk7yqnGF3YwTrLpqqW6LsV55S13uqzThpdBNGuCviMWJh",
        )

    def test_nip05_endpoint_all_verified_creators(self):
        resp = self.client.get("/.well-known/nostr.json")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Access-Control-Allow-Origin"], "*")
        data = resp.json()

        self.assertIn("names", data)
        self.assertIn("relays", data)
        names = data["names"]

        # Dev Lemons & Jack Mallers must resolve
        self.assertEqual(names.get("devlemons"), self.dev_pubkey)
        self.assertEqual(names.get("jackmallers"), self.jack_pubkey)

        # Unverified and DidKey Only must be excluded
        self.assertNotIn("unverifiedcreator", names)
        self.assertNotIn("didkeyonly", names)

        # Relays must map pubkeys to default relay
        self.assertEqual(data["relays"].get(self.dev_pubkey), ["wss://relay.iyou.me"])
        self.assertEqual(data["relays"].get(self.jack_pubkey), ["wss://relay.iyou.me"])

    def test_nip05_name_filtering(self):
        resp = self.client.get("/.well-known/nostr.json?name=devlemons")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["names"], {"devlemons": self.dev_pubkey})
        self.assertEqual(data["relays"], {self.dev_pubkey: ["wss://relay.iyou.me"]})

        # Name with @
        resp = self.client.get("/.well-known/nostr.json?name=@devlemons")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["names"], {"devlemons": self.dev_pubkey})

        # Unmatched returns 200 with empty maps per NIP-05 spec
        resp = self.client.get("/.well-known/nostr.json?name=nonexistent")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["names"], {})
        self.assertEqual(data["relays"], {})

    def test_nip05_cors_options(self):
        resp = self.client.options("/.well-known/nostr.json")
        self.assertEqual(resp.status_code, 204)
        self.assertEqual(resp["Access-Control-Allow-Origin"], "*")
        self.assertIn("GET", resp["Access-Control-Allow-Methods"])
        self.assertIn("OPTIONS", resp["Access-Control-Allow-Methods"])

    @unittest.mock.patch("apps.core.verifier.safe_fetch_url")
    @unittest.mock.patch("apps.core.verifier.validate_public_url")
    def test_verify_backlink_rel_me_success(self, mock_validate, mock_fetch):
        from .verifier import verify_creator_website_backlink

        mock_validate.return_value = "https://alice.example.com"
        mock_fetch.return_value = (
            "https://alice.example.com",
            '<html><head><link rel="me" href="https://clar.iyou.me/@alice"></head></html>',
            {},
        )

        alice = Creator.objects.create(name="Alice", is_verified=True)
        link = SocialLink.objects.create(
            creator=alice,
            platform=self.custom_platform,
            url="https://alice.example.com",
            handle_display="@alice",
            is_verified=False,
            is_primary=False,
        )

        res = verify_creator_website_backlink(alice, link)
        self.assertTrue(res["valid"])
        self.assertTrue(res["verified"])
        self.assertEqual(res["method"], "rel_me")

        link.refresh_from_db()
        self.assertTrue(link.is_verified)
        self.assertTrue(link.is_primary)

    @unittest.mock.patch("apps.core.verifier.safe_fetch_url")
    @unittest.mock.patch("apps.core.verifier.validate_public_url")
    def test_verify_backlink_nip05_domain_success(self, mock_validate, mock_fetch):
        from .verifier import verify_creator_website_backlink

        mock_validate.side_effect = lambda u: u

        def fake_fetch(url, **kwargs):
            if ".well-known/nostr.json" in url:
                return (
                    url,
                    json.dumps({
                        "names": {"bob": self.dev_pubkey}
                    }),
                    {},
                )
            return (url, "<html><body>Personal website without rel me</body></html>", {})

        mock_fetch.side_effect = fake_fetch

        bob = Creator.objects.create(
            name="Bob",
            is_verified=True,
            claimed_by_did=f"nostr:{self.dev_pubkey}",
        )
        link = SocialLink.objects.create(
            creator=bob,
            platform=self.custom_platform,
            url="https://bob.example.com",
            handle_display="bob.example.com",
            is_verified=False,
            is_primary=False,
        )

        res = verify_creator_website_backlink(bob, link)
        self.assertTrue(res["valid"])
        self.assertTrue(res["verified"])
        self.assertEqual(res["method"], "nip05_domain")

        link.refresh_from_db()
        self.assertTrue(link.is_verified)
        self.assertTrue(link.is_primary)

    @unittest.mock.patch("apps.core.verifier.safe_fetch_url")
    @unittest.mock.patch("apps.core.verifier.validate_public_url")
    def test_verify_backlink_missing_proof_fails(self, mock_validate, mock_fetch):
        from .verifier import verify_creator_website_backlink

        mock_validate.return_value = "https://charlie.example.com"
        mock_fetch.return_value = (
            "https://charlie.example.com",
            "<html><body>No backlink here</body></html>",
            {},
        )

        charlie = Creator.objects.create(name="Charlie")
        link = SocialLink.objects.create(
            creator=charlie,
            platform=self.custom_platform,
            url="https://charlie.example.com",
            is_verified=False,
        )

        res = verify_creator_website_backlink(charlie, link)
        self.assertFalse(res["verified"])
        self.assertIn("error", res)

        link.refresh_from_db()
        self.assertFalse(link.is_verified)

    def test_verify_backlink_ssrf_blocked(self):
        from .verifier import verify_creator_website_backlink

        attacker = Creator.objects.create(name="Attacker")
        link = SocialLink.objects.create(
            creator=attacker,
            platform=self.custom_platform,
            url="http://127.0.0.1:8000/internal",
            is_verified=False,
        )

        res = verify_creator_website_backlink(attacker, link)
        self.assertFalse(res["verified"])
        self.assertIn("SSRF", res["error"])

        link.refresh_from_db()
        self.assertFalse(link.is_verified)

    @unittest.mock.patch("apps.core.verifier.verify_creator_website_backlink")
    def test_verify_backlink_view_permissions_and_responses(self, mock_verifier):
        staff_user = UserModel.objects.create_user("staff-user", is_staff=True)
        owner_user = UserModel.objects.create_user("owner-user", is_staff=False)
        random_user = UserModel.objects.create_user("random-user", is_staff=False)

        creator = Creator.objects.create(
            name="Claimed Creator",
            is_verified=True,
            claimed_by_did=owner_user.username,
        )
        link = SocialLink.objects.create(
            creator=creator,
            platform=self.custom_platform,
            url="https://claimed.example.com",
        )

        url = reverse("core:verify_creator_backlink", kwargs={"creator_id": creator.id})

        # 1. Unauthenticated -> 401
        resp = self.client.post(url, {"link_id": str(link.id)})
        self.assertEqual(resp.status_code, 401)

        # 2. Non-owner / non-staff -> 403
        self.client.force_login(random_user)
        resp = self.client.post(url, {"link_id": str(link.id)})
        self.assertEqual(resp.status_code, 403)

        # 3. Owner -> verified success -> 200
        self.client.force_login(owner_user)
        mock_verifier.return_value = {
            "valid": True,
            "verified": True,
            "method": "rel_me",
            "url": link.url,
        }
        resp = self.client.post(
            url,
            data=json.dumps({"link_id": str(link.id)}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["verified"])
        self.assertEqual(data["method"], "rel_me")

        # 4. Staff -> verification fails -> 422
        self.client.force_login(staff_user)
        mock_verifier.return_value = {
            "valid": False,
            "verified": False,
            "error": "No matching backlink found.",
        }
        resp = self.client.post(url, {"link_id": str(link.id)})
        self.assertEqual(resp.status_code, 422)
        data = resp.json()
        self.assertFalse(data["verified"])


class NostrRegistryPublishAndImportTest(TestCase):
    def setUp(self):
        self.user = UserModel.objects.create_user(username="nostr_curator")
        self.platform_yt = (
            SocialPlatform.objects.filter(slug="youtube").first()
            or SocialPlatform.objects.create(
                slug="youtube", label="YouTube", icon_slug="youtube"
            )
        )
        self.platform_web = (
            SocialPlatform.objects.filter(slug="web").first()
            or SocialPlatform.objects.create(
                slug="web", label="Website", icon_slug="web"
            )
        )
        self.tag_music, _ = SubjectTag.objects.get_or_create(
            slug="music", defaults={"label": "Music", "tier": "PILLAR"}
        )
        self.tag_synth, _ = SubjectTag.objects.get_or_create(
            slug="synthesizer", defaults={"label": "Synthesizer", "tier": "NICHE"}
        )

        self.c1 = Creator.objects.create(
            name="Dev Lemons", entity_kind="INDIVIDUAL", lifecycle_status="ACTIVE"
        )
        self.c1.tags.add(self.tag_music, self.tag_synth)
        SocialLink.objects.create(
            creator=self.c1,
            platform=self.platform_yt,
            url="https://youtube.com/@devlemons",
            handle_display="@devlemons",
            is_primary=True,
            is_verified=True,
        )

        self.c2 = Creator.objects.create(
            name="Apex Twin", entity_kind="INDIVIDUAL", lifecycle_status="ACTIVE"
        )
        self.c2.tags.add(self.tag_music)
        SocialLink.objects.create(
            creator=self.c2,
            platform=self.platform_web,
            url="https://apextwin.me",
            handle_display="apextwin",
            is_primary=True,
        )

        self.c3 = Creator.objects.create(
            name="Quantum Sound", entity_kind="INDIVIDUAL", lifecycle_status="ACTIVE"
        )

    def test_build_unsigned_curation_event_structure(self):
        from .nostr_curation import build_unsigned_curation_event

        CuratorVote.objects.create(user=self.user, creator=self.c1, priority=1)
        CuratorVote.objects.create(user=self.user, creator=self.c2, priority=2)

        votes_qs = CuratorVote.objects.filter(user=self.user)
        event = build_unsigned_curation_event(self.user, votes_qs)

        self.assertEqual(event["kind"], 30024)
        self.assertIsInstance(event["created_at"], int)
        self.assertGreater(event["created_at"], 0)

        self.assertIn(["d", "iyou-clar-registry"], event["tags"])
        self.assertIn(
            ["title", f"CLAR Curated Registry — {self.user.username}"],
            event["tags"],
        )
        self.assertIn(["client", "iyou_clar"], event["tags"])

        # Creator tags in priority order
        creator_tags = [t for t in event["tags"] if t[0] == "creator"]
        self.assertEqual(len(creator_tags), 2)
        self.assertEqual(
            creator_tags[0],
            ["creator", str(self.c1.id), self.c1.slug_or_handle, self.c1.canonical_name, "1"],
        )
        self.assertEqual(
            creator_tags[1],
            ["creator", str(self.c2.id), self.c2.slug_or_handle, self.c2.canonical_name, "2"],
        )

        # Topic tags
        t_tags = [t[1] for t in event["tags"] if t[0] == "t"]
        self.assertIn("music", t_tags)
        self.assertIn("synthesizer", t_tags)

        # Content is JSON list of entries
        content = json.loads(event["content"])
        self.assertIsInstance(content, list)
        self.assertEqual(len(content), 2)
        top = content[0]
        self.assertEqual(top["id"], str(self.c1.id))
        self.assertEqual(top["canonical_name"], "Dev Lemons")
        self.assertEqual(top["pillar"], "MUSIC")
        self.assertEqual(top["lifecycle_status"], "ACTIVE")
        self.assertIn("manifest_url", top)
        self.assertEqual(len(top["links"]), 1)

    def test_get_nostr_payload_endpoint_auth_gate(self):
        # 1. Anonymous request -> 401
        resp = self.client.get(reverse("core:api_nostr_curation_payload"))
        self.assertEqual(resp.status_code, 401)

        # 2. Authenticated -> 200
        self.client.force_login(self.user)
        CuratorVote.objects.create(user=self.user, creator=self.c1, priority=1)

        resp = self.client.get(reverse("core:api_nostr_curation_payload"))
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["valid"])
        self.assertEqual(data["event"]["kind"], 30024)
        self.assertIn("relays", data)
        self.assertIn("wss://relay.iyou.me", data["relays"])

    @unittest.mock.patch("apps.core.views.fetch_curator_nostr_list")
    def test_import_nostr_preview_mode(self, mock_fetch):
        self.client.force_login(self.user)
        pubkey_hex = "a" * 64
        mock_fetch.return_value = {
            "event_id": "test_event_123",
            "curator_pubkey": pubkey_hex,
            "kind": 30024,
            "event_created_at": 1700000000,
            "matched_creators": [
                {
                    "id": str(self.c1.id),
                    "handle": self.c1.slug_or_handle,
                    "canonical_name": self.c1.canonical_name,
                    "avatar_url": self.c1.avatar_url,
                    "avatar_blossom_hash": "",
                    "pillar": "MUSIC",
                    "lifecycle_status": "ACTIVE",
                    "is_verified": False,
                    "creator": self.c1,
                }
            ],
            "unmatched_entries": [
                {
                    "handle": "unknown_artist",
                    "canonical_name": "Unknown",
                    "urls": [],
                    "pillar": None,
                }
            ],
        }

        url = reverse("core:import_nostr_registry")
        resp = self.client.post(
            url,
            data=json.dumps({"npub_or_hex": pubkey_hex, "mode": "preview"}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["valid"])
        self.assertEqual(data["curator_pubkey"], pubkey_hex)
        self.assertEqual(len(data["matched"]), 1)
        self.assertEqual(data["matched"][0]["canonical_name"], "Dev Lemons")
        self.assertEqual(len(data["unmatched"]), 1)

    @unittest.mock.patch("apps.core.views.fetch_curator_nostr_list")
    def test_import_nostr_commit_mode_idempotent_and_preserves_number_one(self, mock_fetch):
        self.client.force_login(self.user)
        pubkey_hex = "b" * 64

        # Existing #1 pick
        existing_vote = CuratorVote.objects.create(
            user=self.user, creator=self.c1, priority=1
        )

        mock_fetch.return_value = {
            "event_id": "test_event_456",
            "curator_pubkey": pubkey_hex,
            "kind": 30024,
            "event_created_at": 1700000000,
            "matched_creators": [
                {
                    "id": str(self.c1.id),
                    "handle": self.c1.slug_or_handle,
                    "canonical_name": self.c1.canonical_name,
                    "creator": self.c1,
                },
                {
                    "id": str(self.c2.id),
                    "handle": self.c2.slug_or_handle,
                    "canonical_name": self.c2.canonical_name,
                    "creator": self.c2,
                },
                {
                    "id": str(self.c3.id),
                    "handle": self.c3.slug_or_handle,
                    "canonical_name": self.c3.canonical_name,
                    "creator": self.c3,
                },
            ],
            "unmatched_entries": [],
        }

        url = reverse("core:import_nostr_registry")

        # 1st commit: c1 is already in registry; c2 and c3 should be added
        resp = self.client.post(
            url,
            data=json.dumps({"npub_or_hex": pubkey_hex, "mode": "commit"}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["valid"])
        self.assertEqual(data["added_count"], 2)
        self.assertEqual(data["already_in_registry"], 1)

        # Verify priority ordering
        existing_vote.refresh_from_db()
        self.assertEqual(existing_vote.priority, 1)  # #1 pick preserved!

        vote_c2 = CuratorVote.objects.get(user=self.user, creator=self.c2)
        vote_c3 = CuratorVote.objects.get(user=self.user, creator=self.c3)
        self.assertEqual(vote_c2.priority, 2)
        self.assertEqual(vote_c3.priority, 3)

        # 2nd commit: should be completely idempotent
        resp2 = self.client.post(
            url,
            data=json.dumps({"npub_or_hex": pubkey_hex, "mode": "commit"}),
            content_type="application/json",
        )
        self.assertEqual(resp2.status_code, 200)
        data2 = resp2.json()
        self.assertEqual(data2["added_count"], 0)
        self.assertEqual(data2["already_in_registry"], 3)

        # Verify #1 pick is still 1
        existing_vote.refresh_from_db()
        self.assertEqual(existing_vote.priority, 1)

    def test_import_nostr_invalid_npub_or_empty(self):
        self.client.force_login(self.user)
        url = reverse("core:import_nostr_registry")

        # Empty
        resp = self.client.post(
            url, data=json.dumps({"npub_or_hex": ""}), content_type="application/json"
        )
        self.assertEqual(resp.status_code, 400)

        # Invalid format
        resp2 = self.client.post(
            url,
            data=json.dumps({"npub_or_hex": "not_a_valid_key"}),
            content_type="application/json",
        )
        self.assertEqual(resp2.status_code, 400)

    @unittest.mock.patch("apps.core.views.fetch_curator_nostr_list")
    def test_import_nostr_no_event_found_returns_404(self, mock_fetch):
        self.client.force_login(self.user)
        mock_fetch.return_value = None

        url = reverse("core:import_nostr_registry")
        resp = self.client.post(
            url,
            data=json.dumps({"npub_or_hex": "c" * 64, "mode": "preview"}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 404)
        self.assertFalse(resp.json()["valid"])


class AntiVandalismGovernanceTests(TestCase):
    def setUp(self):
        self.user1 = UserModel.objects.create_user(
            username="curator_one", email="one@test.com"
        )
        self.user2 = UserModel.objects.create_user(
            username="curator_two", email="two@test.com"
        )
        self.staff_user = UserModel.objects.create_user(
            username="staff_admin", email="admin@test.com", is_staff=True
        )
        self.web_platform, _ = SocialPlatform.objects.get_or_create(
            slug="web",
            defaults={"label": "Website", "icon_slug": "web", "order_rank": 1},
        )
        self.yt_platform, _ = SocialPlatform.objects.get_or_create(
            slug="youtube",
            defaults={"label": "YouTube", "icon_slug": "youtube", "order_rank": 2},
        )

    def test_scout_commit_creator_attribution_and_upstream_aliases(self):
        self.client.force_login(self.user1)
        url = reverse("core:scout_commit")
        payload = {
            "query": "Dev Lemons Music",
            "items": [
                {
                    "name": "Dev Lemons",
                    "candidate_title": "Dev Lemons Official",
                    "aliases": ["Dev Limes"],
                    "bio": "Music producer and educator.",
                    "avatar_url": "https://example.com/avatar.jpg",
                    "links": [
                        {
                            "platform_slug": "youtube",
                            "url": "https://youtube.com/@devlemons",
                            "handle_display": "@devlemons",
                            "selected": True,
                        }
                    ],
                }
            ],
        }
        resp = self.client.post(
            url, data=json.dumps(payload), content_type="application/json"
        )
        self.assertEqual(resp.status_code, 200)

        creator = Creator.objects.get(name="Dev Lemons")
        self.assertEqual(creator.created_by, self.user1)
        self.assertIn("Dev Lemons Music", creator.upstream_aliases)
        self.assertIn("Dev Lemons Official", creator.upstream_aliases)
        self.assertIn("Dev Limes", creator.upstream_aliases)

    def test_creator_search_matches_upstream_aliases(self):
        creator = Creator.objects.create(
            name="William Corgan",
            created_by=self.user1,
            upstream_aliases=["Billy Corgan", "Smashing Pumpkins"],
        )
        SocialLink.objects.create(
            creator=creator,
            platform=self.web_platform,
            url="https://wpc.example.com",
            handle_display="@wpc",
            is_primary=True,
        )

        search_url = reverse("core:api_creator_search")
        # Search by alias "billy"
        resp = self.client.get(f"{search_url}?q=billy")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        names = [item["canonical_name"] for item in data["results"]]
        self.assertIn("William Corgan", names)

        # Search by alias "pumpkins"
        resp = self.client.get(f"{search_url}?q=pumpkins")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        names = [item["canonical_name"] for item in data["results"]]
        self.assertIn("William Corgan", names)

    def test_unclaimed_consensus_rename_and_previous_slugs_archival(self):
        creator = Creator.objects.create(name="Original Unclaimed Band")
        orig_slug = creator.slug_or_handle
        self.assertEqual(orig_slug, "original-unclaimed-band")

        propose_url = reverse("core:propose_creator_name", kwargs={"creator_id": creator.id})

        # 1st vote by user1 -> status pending
        self.client.force_login(self.user1)
        resp1 = self.client.post(
            propose_url,
            data=json.dumps({"proposed_name": "Corrected Band Name"}),
            content_type="application/json",
        )
        self.assertEqual(resp1.status_code, 200)
        data1 = resp1.json()
        self.assertEqual(data1["status"], "pending")
        self.assertEqual(data1["supporters_count"], 1)

        creator.refresh_from_db()
        self.assertEqual(creator.name, "Original Unclaimed Band")
        self.assertTrue(CreatorNameProposal.objects.filter(creator=creator).exists())

        # 2nd vote by user2 -> status applied, reaches consensus
        self.client.force_login(self.user2)
        resp2 = self.client.post(
            propose_url,
            data=json.dumps({"proposed_name": "Corrected Band Name"}),
            content_type="application/json",
        )
        self.assertEqual(resp2.status_code, 200)
        data2 = resp2.json()
        self.assertEqual(data2["status"], "applied")
        self.assertEqual(data2["canonical_name"], "Corrected Band Name")

        creator.refresh_from_db()
        self.assertEqual(creator.name, "Corrected Band Name")
        self.assertIn(orig_slug, creator.previous_slugs)

        # Historical slug resolution via manifest API
        manifest_url = reverse(
            "core:creator_manifest_by_handle", kwargs={"handle": f"@{orig_slug}"}
        )
        resp_manifest = self.client.get(manifest_url)
        self.assertEqual(resp_manifest.status_code, 200)
        manifest_data = resp_manifest.json()
        self.assertEqual(manifest_data["creator"]["canonical_name"], "Corrected Band Name")
        self.assertIn(orig_slug, manifest_data["creator"]["previous_slugs"])

    def test_claimed_creator_rename_guard_and_staff_override(self):
        claimed_creator = Creator.objects.create(
            name="Claimed Artist",
            claimed_by_did="nostr:0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
            is_verified=True,
        )
        propose_url = reverse(
            "core:propose_creator_name", kwargs={"creator_id": claimed_creator.id}
        )

        # Non-staff curator attempt -> 403 Forbidden
        self.client.force_login(self.user1)
        resp_forbidden = self.client.post(
            propose_url,
            data=json.dumps({"proposed_name": "Hacked Name"}),
            content_type="application/json",
        )
        self.assertEqual(resp_forbidden.status_code, 403)
        claimed_creator.refresh_from_db()
        self.assertEqual(claimed_creator.name, "Claimed Artist")

        # Staff curator attempt -> immediate rename
        self.client.force_login(self.staff_user)
        resp_staff = self.client.post(
            propose_url,
            data=json.dumps({"proposed_name": "Verified Artist Canonical"}),
            content_type="application/json",
        )
        self.assertEqual(resp_staff.status_code, 200)
        self.assertEqual(resp_staff.json()["status"], "applied")
        claimed_creator.refresh_from_db()
        self.assertEqual(claimed_creator.name, "Verified Artist Canonical")

    def test_flag_creator_dispute(self):
        creator = Creator.objects.create(name="Questionable Listing")
        self.assertFalse(creator.is_disputed)

        flag_url = reverse("core:flag_creator_dispute", kwargs={"creator_id": creator.id})

        # Unauthenticated -> 401
        resp_anon = self.client.post(flag_url)
        self.assertEqual(resp_anon.status_code, 401)

        # Authenticated -> sets is_disputed = True
        self.client.force_login(self.user1)
        resp_flag = self.client.post(flag_url)
        self.assertEqual(resp_flag.status_code, 200)
        self.assertTrue(resp_flag.json()["is_disputed"])

        creator.refresh_from_db()
        self.assertTrue(creator.is_disputed)

        # Applying a canonical rename clears dispute
        creator.rename_canonical("Resolved Listing Name")
        creator.refresh_from_db()
        self.assertFalse(creator.is_disputed)

    def test_dossier_drawer_renders_attribution_upstream_and_disputed(self):
        creator = Creator.objects.create(
            name="Test Attributed Creator",
            created_by=self.user1,
            upstream_aliases=["Legacy Upstream Title"],
            is_disputed=True,
        )
        SocialLink.objects.create(
            creator=creator,
            platform=self.web_platform,
            url="https://example.com/test",
            handle_display="@testattributed",
            is_primary=True,
        )

        self.client.force_login(self.user1)
        resp = self.client.get(reverse("core:leaderboard"))
        self.assertEqual(resp.status_code, 200)
        content = resp.content.decode("utf-8")

        self.assertIn(f"@{self.user1.username}", content)
        self.assertIn("Legacy Upstream Title", content)
        self.assertIn("Name / Listing Disputed", content)
        self.assertIn("[ ✎ Propose Name Fix ]", content)
        self.assertIn("Provenance", content)

        # Verified creator suppresses uploader credit on public UI
        creator.is_verified = True
        creator.save(update_fields=["is_verified"])
        resp_verified = self.client.get(reverse("core:leaderboard"))
        self.assertEqual(resp_verified.status_code, 200)
        content_verified = resp_verified.content.decode("utf-8")
        self.assertNotIn(f"Indexed by @{self.user1.username}", content_verified)


class PublicCuratorPageTests(TestCase):
    def setUp(self):
        self.curator1 = UserModel.objects.create_user(
            username="satoshi_curator", email="satoshi@clar.local"
        )
        self.curator2 = UserModel.objects.create_user(
            username="alice_curator", email="alice@clar.local"
        )

        self.web_platform, _ = SocialPlatform.objects.get_or_create(
            slug="web",
            defaults={"label": "Website", "icon_slug": "web", "order_rank": 1},
        )
        self.yt_platform, _ = SocialPlatform.objects.get_or_create(
            slug="youtube",
            defaults={"label": "YouTube", "icon_slug": "youtube", "order_rank": 2},
        )
        self.bc_platform, _ = SocialPlatform.objects.get_or_create(
            slug="bandcamp",
            defaults={"label": "Bandcamp", "icon_slug": "bandcamp", "order_rank": 3},
        )

        # Creator 1 (curator1 #1 pick)
        self.creator1 = Creator.objects.create(
            name="Sovereign Sounds",
            bio="Decentralized audio producer",
            avatar_url="https://example.com/sound.png",
            is_verified=True,
        )
        SocialLink.objects.create(
            creator=self.creator1,
            platform=self.bc_platform,
            url="https://sovereignsounds.bandcamp.com",
            handle_display="@sovereignsounds",
            is_primary=True,
        )
        CuratorVote.objects.create(
            user=self.curator1,
            creator=self.creator1,
            priority=1,
            pubkey="3bf0c63fcb93463407af97b5e0903dcc3cedb50a4d429cb7381d30528f374f3c",
        )

        # Creator 2 (curator1 #2 pick)
        self.creator2 = Creator.objects.create(
            name="Visual Pioneer",
            bio="Generative visual artist",
            avatar_blossom_hash="a" * 64,
        )
        SocialLink.objects.create(
            creator=self.creator2,
            platform=self.yt_platform,
            url="https://youtube.com/@visualpioneer",
            handle_display="@visualpioneer",
            is_primary=True,
        )
        CuratorVote.objects.create(
            user=self.curator1,
            creator=self.creator2,
            priority=2,
        )

        # Creator 3 (curator2 existing #1 pick)
        self.creator3 = Creator.objects.create(
            name="Alice Favorite",
            bio="Alice independent #1 pick",
        )
        CuratorVote.objects.create(
            user=self.curator2,
            creator=self.creator3,
            priority=1,
        )

    def test_anonymous_view_public_curator_page(self):
        url = reverse("core:public_curator_page", kwargs={"username": "satoshi_curator"})
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        content = resp.content.decode("utf-8")

        self.assertIn("@satoshi_curator", content)
        self.assertIn("2 creators indexed", content)
        # Check Nostr npub rendered
        self.assertIn(
            "npub180cvv07tjdrrgpa0j767pypaes7wmdg2f4pfedecr5c99rehfu7qkp97dv"[:10],
            content,
        )
        # Check #1 pick spotlight
        self.assertIn("Sovereign Sounds", content)
        self.assertIn("#1 Pick Spotlight", content)
        self.assertIn("Visual Pioneer", content)

        # Test path without @
        resp_no_at = self.client.get("/curator/satoshi_curator/")
        self.assertEqual(resp_no_at.status_code, 200)

    def test_public_curator_page_404_unknown_user(self):
        resp = self.client.get("/curator/@nonexistent_curator_xyz/")
        self.assertEqual(resp.status_code, 404)

        resp2 = self.client.get("/curator/nonexistent_curator_xyz/")
        self.assertEqual(resp2.status_code, 404)

    def test_authenticated_one_click_import_preserves_number_one_pick(self):
        self.client.force_login(self.curator2)
        url = reverse("core:public_curator_page", kwargs={"username": "satoshi_curator"})

        # Viewing page shows import button for authenticated visitor
        resp_get = self.client.get(url)
        self.assertEqual(resp_get.status_code, 200)
        self.assertIn("Import All to My Registry", resp_get.content.decode("utf-8"))

        # AJAX one-click import
        resp_post = self.client.post(
            url,
            data={"action": "import_all"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp_post.status_code, 200)
        data = resp_post.json()
        self.assertTrue(data.get("valid"))
        self.assertEqual(data.get("added_count"), 2)

        # Verify curator2's votes:
        # Original creator3 must still have priority=1!
        alice_vote3 = CuratorVote.objects.get(user=self.curator2, creator=self.creator3)
        self.assertEqual(alice_vote3.priority, 1)

        # Newly imported creators must have priority > 1
        alice_vote1 = CuratorVote.objects.get(user=self.curator2, creator=self.creator1)
        alice_vote2 = CuratorVote.objects.get(user=self.curator2, creator=self.creator2)
        self.assertGreater(alice_vote1.priority, 1)
        self.assertGreater(alice_vote2.priority, 1)
        self.assertEqual(self.curator2.votes.count(), 3)

        # Idempotency test: importing again adds 0
        resp_again = self.client.post(
            url,
            data={"action": "import_all"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp_again.status_code, 200)
        data_again = resp_again.json()
        self.assertEqual(data_again.get("added_count"), 0)
        self.assertEqual(data_again.get("already_count"), 2)
        self.assertEqual(self.curator2.votes.count(), 3)

    def test_cannot_import_own_roster(self):
        self.client.force_login(self.curator1)
        url = reverse("core:public_curator_page", kwargs={"username": "satoshi_curator"})

        resp = self.client.post(
            url,
            data={"action": "import_all"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(resp.json().get("valid"))


class CuratorsIndexTests(TestCase):
    def setUp(self):
        self.curator1 = UserModel.objects.create_user(
            username="top_curator", email="top@clar.local"
        )
        self.curator2 = UserModel.objects.create_user(
            username="second_curator", email="second@clar.local"
        )
        self.inactive_user = UserModel.objects.create_user(
            username="lurker_user", email="lurker@clar.local"
        )

        self.web_platform, _ = SocialPlatform.objects.get_or_create(
            slug="web",
            defaults={"label": "Website", "icon_slug": "web", "order_rank": 1},
        )

        self.c1 = Creator.objects.create(name="Master Musician", bio="Legendary artist")
        SocialLink.objects.create(
            creator=self.c1,
            platform=self.web_platform,
            url="https://mastermusician.com",
            handle_display="@mastermusician",
            is_primary=True,
        )

        self.c2 = Creator.objects.create(name="Second Act", bio="Great painter")
        self.c3 = Creator.objects.create(name="Third Discovery", bio="Indie producer")

        # curator1 votes for c1 (priority=1), c2 (priority=2) -> total 2 votes
        CuratorVote.objects.create(user=self.curator1, creator=self.c1, priority=1)
        CuratorVote.objects.create(user=self.curator1, creator=self.c2, priority=2)

        # curator2 votes for c3 (priority=1) -> total 1 vote
        CuratorVote.objects.create(user=self.curator2, creator=self.c3, priority=1)

    def test_curators_index_renders_active_curators_and_top_picks(self):
        url = reverse("core:curators_index")
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        content = resp.content.decode("utf-8")

        # Both active curators rendered
        self.assertIn("@top_curator", content)
        self.assertIn("@second_curator", content)

        # Inactive user without votes is NOT rendered
        self.assertNotIn("@lurker_user", content)

        # #1 Pick highlight rendered
        self.assertIn("Master Musician", content)
        self.assertIn("Third Discovery", content)

        # Links to public roster rendered
        self.assertIn("/curator/@top_curator/", content)
        self.assertIn("/curator/@second_curator/", content)

    def test_claim_via_signed_nip07_event(self):
        creator = Creator.objects.create(name="Unclaimed Artist")
        claim_url = reverse("core:claim", kwargs={"creator_id": creator.id})
        self.client.force_login(self.curator1)

        # Request verification token
        resp_token = self.client.post(claim_url)
        self.assertEqual(resp_token.status_code, 200)
        token = resp_token.json().get("verification_token")
        self.assertTrue(token)

        # Build and sign a claim event using real Schnorr signer
        import hashlib

        privkey_hex = "B7E151628AED2A6ABF7158809CF4F3C762E7160F38B4DA56A784D9045190CFEF"
        from .nostr import sign_schnorr

        event_dict = {
            "kind": 27235,
            "created_at": 1700000000,
            "tags": [["challenge", token]],
            "content": token,
        }
        event_str = json.dumps(
            [
                0,
                "",
                event_dict["created_at"],
                event_dict["kind"],
                event_dict["tags"],
                event_dict["content"],
            ],
            separators=(",", ":"),
            ensure_ascii=False,
        )
        event_id = hashlib.sha256(event_str.encode("utf-8")).hexdigest()
        pubkey_hex, sig_hex = sign_schnorr(privkey_hex, bytes.fromhex(event_id))

        signed_event = {
            "id": event_id,
            "pubkey": pubkey_hex,
            "created_at": event_dict["created_at"],
            "kind": event_dict["kind"],
            "tags": event_dict["tags"],
            "content": event_dict["content"],
            "sig": sig_hex,
        }

        verify_url = reverse("core:claim_nostr", kwargs={"creator_id": creator.id})
        resp_verify = self.client.post(
            verify_url,
            data=json.dumps({"signed_event": signed_event}),
            content_type="application/json",
        )
        self.assertEqual(resp_verify.status_code, 200)
        self.assertTrue(resp_verify.json().get("valid"))

        creator.refresh_from_db()
        self.assertTrue(creator.is_verified)
        self.assertEqual(creator.claimed_by_did, f"nostr:{pubkey_hex}")















