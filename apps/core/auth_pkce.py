"""
PKCE-first OIDC authentication layer for CLAR.

Wraps mozilla_django_oidc's native PKCE support (v5.0.2+) into
session-managed structures with zero-secret fallback posture for
public-client deployments.
"""

import logging

from django.contrib import auth
from django.http import HttpResponseRedirect
from django.shortcuts import resolve_url
from django.urls import reverse
from django.utils.crypto import get_random_string

from mozilla_django_oidc.auth import OIDCAuthenticationBackend
from mozilla_django_oidc.utils import (
    absolutify,
    add_state_and_verifier_and_nonce_to_session,
    generate_code_challenge,
    import_from_settings,
)
from mozilla_django_oidc.views import (
    OIDCAuthenticationCallbackView,
    OIDCAuthenticationRequestView,
)

LOGGER = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Request View — forces S256 code-challenge generation into the session
# ---------------------------------------------------------------------------

class PKCEOIDCAuthenticationRequestView(OIDCAuthenticationRequestView):
    """Session-verifier injection endpoint.

    Guarantees every authorization request carries an S256 code_challenge
    regardless of the global ``OIDC_USE_PKCE`` flag, and stashes the
    corresponding code_verifier in the session for later retrieval by the
    callback view.
    """

    def get(self, request):
        state = get_random_string(
            self.get_settings("OIDC_STATE_SIZE", 32)
        )
        redirect_field_name = self.get_settings(
            "OIDC_REDIRECT_FIELD_NAME", "next"
        )
        reverse_url = self.get_settings(
            "OIDC_AUTHENTICATION_CALLBACK_URL",
            "oidc_authentication_callback",
        )

        params = {
            "response_type": "code",
            "scope": self.get_settings("OIDC_RP_SCOPES", "openid email"),
            "client_id": self.OIDC_RP_CLIENT_ID,
            "redirect_uri": self.get_settings(
                "OIDC_RP_CALLBACK_URL",
                absolutify(request, reverse(reverse_url)),
            ),
            "state": state,
        }

        params.update(self.get_extra_params(request))

        if self.get_settings("OIDC_USE_NONCE", True):
            nonce = get_random_string(
                self.get_settings("OIDC_NONCE_SIZE", 32)
            )
            params.update({"nonce": nonce})

        # --- PKCE: always inject S256 challenge ---
        code_verifier_length = self.get_settings(
            "OIDC_PKCE_CODE_VERIFIER_SIZE", 64
        )
        if not (43 <= code_verifier_length <= 128):
            raise ValueError(
                "code_verifier_length must be between 43 and 128"
            )

        code_verifier = get_random_string(code_verifier_length)
        code_challenge_method = self.get_settings(
            "OIDC_PKCE_CODE_CHALLENGE_METHOD", "S256"
        )
        code_challenge = generate_code_challenge(
            code_verifier, code_challenge_method
        )

        params.update(
            {
                "code_challenge": code_challenge,
                "code_challenge_method": code_challenge_method,
            }
        )

        add_state_and_verifier_and_nonce_to_session(
            request, state, params, code_verifier
        )

        request.session["oidc_login_next"] = self._get_next_url(
            request, redirect_field_name
        )

        from urllib.parse import urlencode

        query = urlencode(params)
        redirect_url = f"{self.OIDC_OP_AUTH_ENDPOINT}?{query}"
        return HttpResponseRedirect(redirect_url)

    # Re-export the helper so the parent class machinery still works if
    # any internal reference resolves through ``self``.
    get_extra_params = OIDCAuthenticationRequestView.get_extra_params

    @staticmethod
    def _get_next_url(request, redirect_field_name):
        next_url = request.GET.get(redirect_field_name)
        if next_url:
            from django.utils.http import url_has_allowed_host_and_scheme

            hosts = list(
                import_from_settings("OIDC_REDIRECT_ALLOWED_HOSTS", [])
            )
            hosts.append(request.get_host())
            if url_has_allowed_host_and_scheme(
                url=next_url,
                allowed_hosts=hosts,
                require_https=import_from_settings(
                    "OIDC_REDIRECT_REQUIRE_HTTPS", request.is_secure()
                ),
            ):
                return next_url
        return None


# ---------------------------------------------------------------------------
# Callback View — back-channel verifier payload mapping
# ---------------------------------------------------------------------------

class PKCEOIDCAuthenticationCallbackView(OIDCAuthenticationCallbackView):
    """Callback endpoint that ensures the PKCE code_verifier is always
    extracted from the session and forwarded to the authentication backend.

    The parent class already handles this when ``OIDC_USE_PKCE`` is set, but
    this subclass adds a safety net: if the session entry exists but the
    parent's conditional path was skipped, we still inject the verifier.
    """

    def get(self, request):
        if "code" in request.GET and "state" in request.GET:
            if "oidc_states" not in request.session:
                return self.login_failure()

            state = request.GET.get("state")
            if state not in request.session["oidc_states"]:
                return self.login_failure()

            # Extract verifier and nonce regardless of global flag — the
            # request view always stored them.
            state_entry = request.session["oidc_states"][state]
            code_verifier = state_entry.get("code_verifier")
            nonce = state_entry["nonce"]

            # Clean up to prevent replay
            del request.session["oidc_states"][state]
            request.session.save()

            # Reset session to avoid cross-tab overwrites
            request.session = request.session.__class__(
                request.session.session_key
            )

            self.user = auth.authenticate(
                request=request,
                nonce=nonce,
                code_verifier=code_verifier,
            )

            if self.user and self.user.is_active:
                return self.login_success()

        return self.login_failure()


# ---------------------------------------------------------------------------
# Backend — zero-secret fallback posture
# ---------------------------------------------------------------------------

class PKCEAuthenticationBackend(OIDCAuthenticationBackend):
    """Public-client OIDC backend for PKCE-only flows.

    Drops the hard requirement for ``OIDC_RP_CLIENT_SECRET``.  When the
    secret is absent or empty the token exchange relies entirely on the
    PKCE code_verifier for caller proof, which is the correct posture for
    browser-based public clients.

    User provisioning follows the standard ``sub``-basedusername model
    derived from OIDC userinfo claims.
    """

    def __init__(self, *args, **kwargs):
        # Patch the secret to an empty string before the parent __init__
        # runs its validation.  PKCE public clients do not carry a secret.
        from django.conf import settings

        if not getattr(settings, "OIDC_RP_CLIENT_SECRET", ""):
            settings.OIDC_RP_CLIENT_SECRET = ""

        super().__init__(*args, **kwargs)

    def get_token(self, payload):
        """Override to strip client_secret from the token exchange payload
        when operating in zero-secret mode.  The PKCE code_verifier is the
        only proof required."""
        from django.conf import settings

        zero_secret = not getattr(settings, "OIDC_RP_CLIENT_SECRET", "")

        if zero_secret:
            payload.pop("client_secret", None)

        return super().get_token(payload)

    def get_username(self, claims):
        """Derive username from the OIDC ``sub`` claim."""
        return claims.get("sub", "")

    def create_user(self, claims):
        """Provision a new user straight from OIDC userinfo claims."""
        user = super().create_user(claims)
        user.set_unusable_password()
        user.first_name = claims.get("given_name", "")
        user.last_name = claims.get("family_name", "")
        user.email = claims.get("email", "")
        user.save(update_fields=["first_name", "last_name", "email"])
        return user

    def update_user(self, user, claims):
        """Sync userinfo claims on every login."""
        user.first_name = claims.get("given_name", "")
        user.last_name = claims.get("family_name", "")
        user.email = claims.get("email", "")
        user.save(update_fields=["first_name", "last_name", "email"])
        return user
