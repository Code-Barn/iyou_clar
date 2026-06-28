import unittest.mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from .auth import MyOIDCAuthenticationBackend
from .forms import CreatorSuggestionForm, normalize_url
from .models import Creator, CuratorVote, SocialLink, SocialPlatform
from .scraper import verify_token_in_profile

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
        self.backend = MyOIDCAuthenticationBackend()

    def test_get_username_uses_sub_claim(self):
        claims = {"sub": "did:key:z6Mkabc123"}
        username = self.backend.get_username(claims)
        self.assertEqual(username, "did:key:z6Mkabc123")

    def test_create_user_sets_unusable_password(self):
        claims = {
            "sub": "did:key:z6Mkcreate",
            "given_name": "Alice",
            "family_name": "Smith",
            "email": "alice@example.com",
        }
        user = self.backend.create_user(claims)
        self.assertEqual(user.username, "did:key:z6Mkcreate")
        self.assertEqual(user.first_name, "Alice")
        self.assertEqual(user.last_name, "Smith")
        self.assertEqual(user.email, "alice@example.com")
        self.assertFalse(user.has_usable_password())

    def test_update_user_updates_fields(self):
        user = UserModel.objects.create_user("did:key:z6Mkupd")
        claims = {
            "sub": "did:key:z6Mkupd",
            "given_name": "Bob",
            "family_name": "Jones",
            "email": "bob@example.com",
        }
        self.backend.update_user(claims, user)
        user.refresh_from_db()
        self.assertEqual(user.first_name, "Bob")
        self.assertEqual(user.last_name, "Jones")
        self.assertEqual(user.email, "bob@example.com")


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
