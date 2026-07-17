import unittest.mock

from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from .auth_pkce import PKCEAuthenticationBackend, evaluate_sovereign_admin_posture
from .crypto import sign_attestation_payload, verify_attestation_signature
from .forms import CreatorSuggestionForm, normalize_url
from .middleware import EcosystemLocalityMiddleware
from .models import (
    Creator,
    CuratorVote,
    SocialLink,
    SocialPlatform,
    SubjectCategory,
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
        self.platform_youtube = SocialPlatform.objects.create(
            label="YouTube", slug="youtube"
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
        self.platform = SocialPlatform.objects.create(label="X", slug="x")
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
        self.platform = SocialPlatform.objects.create(label="Rumble", slug="rumble")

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
        self.platform = SocialPlatform.objects.create(label="X", slug="x")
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
