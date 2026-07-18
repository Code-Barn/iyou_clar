"""
PKCE-first OIDC authentication layer for CLAR.

Conforms to the 5 Uncompromising Rules of Ingress Federation
(OMNI_SOCIAL_AUTH_STANDARDIZATION.md):

  Rule 1 — Reverse-proxy header awareness (settings)
  Rule 2 — Public client, no OIDC_RP_CLIENT_SECRET
  Rule 3 — Instance state relay via get_backend_kwargs()
  Rule 4 — Sovereign profile anchoring (username = sub DID)
  Rule 5 — Explicit OIDC logout route
"""

import hashlib
import logging
import secrets
from base64 import urlsafe_b64encode
from urllib.parse import urlencode

import requests
from django.conf import settings
from django.contrib.auth.backends import ModelBackend
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.utils.crypto import get_random_string
from mozilla_django_oidc.utils import (
    absolutify,
    add_state_and_verifier_and_nonce_to_session,
    import_from_settings,
)
from mozilla_django_oidc.views import (
    OIDCAuthenticationCallbackView,
    OIDCAuthenticationRequestView,
)

logger = logging.getLogger(__name__)

SESSION_KEY_CODE_VERIFIER = "pkce_code_verifier"
SESSION_KEY_OIDC_LOGIN_NEXT = "oidc_login_next"


# ---------------------------------------------------------------------------
# Cryptographic helpers
# ---------------------------------------------------------------------------

def _generate_code_verifier(length=64):
    if not (43 <= length <= 128):
        raise ValueError(f"code_verifier length must be between 43 and 128, got {length}")
    return secrets.token_urlsafe(length)


def _compute_code_challenge(verifier):
    hash_bytes = hashlib.sha256(verifier.encode("utf-8")).digest()
    challenge = urlsafe_b64encode(hash_bytes).decode("utf-8")
    return challenge.rstrip("=")


# ---------------------------------------------------------------------------
# Sovereign Admin Posture Hook (AUTH_FLOW_SPECIFICATION.md s6.2)
# ---------------------------------------------------------------------------

def evaluate_sovereign_admin_posture(user):
    target_admin_did = getattr(settings, "ADMIN_DID", None)
    if not target_admin_did or not user or user.is_anonymous:
        return user

    if user.username == target_admin_did:
        dirty = False
        if not user.is_staff:
            user.is_staff = True
            dirty = True
        if not user.is_superuser:
            user.is_superuser = True
            dirty = True
        if user.has_usable_password():
            user.set_unusable_password()
            dirty = True
        if dirty:
            user.save(update_fields=["is_staff", "is_superuser", "password"])

    return user


# ---------------------------------------------------------------------------
# Authorization Request - RP -> iyou_idp (Rule 3: session contract)
# ---------------------------------------------------------------------------

class PKCEOIDCAuthenticationRequestView(OIDCAuthenticationRequestView):
    """Generate PKCE pair, redirect to iyou_idp.

    Stores code_verifier in request.session['pkce_code_verifier'] for
    retrieval by the callback view's get_backend_kwargs() hook.
    """

    http_method_names = ["get"]

    def get(self, request):
        try:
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

            code_verifier = _generate_code_verifier(
                self.get_settings("OIDC_PKCE_CODE_VERIFIER_SIZE", 64)
            )
            code_challenge = _compute_code_challenge(code_verifier)

            request.session[SESSION_KEY_CODE_VERIFIER] = code_verifier

            params = {
                "response_type": "code",
                "scope": self.get_settings("OIDC_RP_SCOPES", "openid profile email"),
                "client_id": self.OIDC_RP_CLIENT_ID,
                "redirect_uri": absolutify(request, reverse(reverse_url)),
                "state": state,
                "code_challenge": code_challenge,
                "code_challenge_method": "S256",
            }

            params.update(self.get_extra_params(request))

            if self.get_settings("OIDC_USE_NONCE", True):
                nonce = get_random_string(
                    self.get_settings("OIDC_NONCE_SIZE", 32)
                )
                params["nonce"] = nonce

            add_state_and_verifier_and_nonce_to_session(
                request, state, params, code_verifier=code_verifier,
            )

            request.session[SESSION_KEY_OIDC_LOGIN_NEXT] = self._get_next_url(
                request, redirect_field_name
            )
            request.session.save()

            query = urlencode(params)
            redirect_url = f"{self.OIDC_OP_AUTH_ENDPOINT}?{query}"
            return HttpResponseRedirect(redirect_url)

        except Exception:
            logger.exception("PKCE auth request failed")
            return HttpResponseRedirect(
                self.get_settings("LOGIN_REDIRECT_URL_FAILURE", "/")
            )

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
# Authorization Callback - iyou_idp -> RP
# Rule 3: Override get_backend_kwargs(), NOT get()
# ---------------------------------------------------------------------------

class PKCEOIDCAuthenticationCallbackView(OIDCAuthenticationCallbackView):
    """Pop PKCE verifier from session and forward to backend via kwargs.

    The parent class's get() method calls get_backend_kwargs() internally
    and passes the returned dict as keyword arguments to auth.authenticate().
    """

    def get_backend_kwargs(self, request):
        kwargs = super().get_backend_kwargs(request)

        code_verifier = request.session.pop(SESSION_KEY_CODE_VERIFIER, None)

        if code_verifier is None:
            logger.warning(
                "No pkce_code_verifier in session - possible replay, "
                "cookie rotation failure, or direct callback access"
            )

        kwargs.update({"code_verifier": code_verifier})
        return kwargs


# ---------------------------------------------------------------------------
# Authentication Backend - Rule 2 + Rule 4 + s6.2
# Inherits auth.Backend, NOT OIDCAuthenticationBackend
# ---------------------------------------------------------------------------

class PKCEAuthenticationBackend(ModelBackend):
    """Public-client OIDC backend for PKCE-only flows.

    Inherits from django.contrib.auth.Backend to avoid
    OIDCAuthenticationBackend's __init__ which enforces
    OIDC_RP_CLIENT_SECRET presence (Rule 2).
    """

    def authenticate(self, request, code_verifier=None, nonce=None, **kwargs):
        if not request:
            return None

        code = request.GET.get("code")
        state = request.GET.get("state")

        if not (code and state):
            return None

        token_payload = {
            "client_id": self._get_setting("OIDC_RP_CLIENT_ID"),
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": absolutify(
                request,
                reverse(
                    self._get_setting(
                        "OIDC_AUTHENTICATION_CALLBACK_URL",
                        "oidc_authentication_callback",
                    )
                ),
            ),
        }

        client_secret = self._get_setting("OIDC_RP_CLIENT_SECRET", "")
        if client_secret:
            token_payload["client_secret"] = client_secret

        if code_verifier is not None:
            token_payload["code_verifier"] = code_verifier

        try:
            token_info = self._do_token_request(token_payload)
        except requests.ConnectionError:
            logger.error("Connection refused by token endpoint")
            return None
        except requests.Timeout:
            logger.error("Token endpoint timed out")
            return None
        except requests.RequestException as exc:
            logger.error("Token exchange failed: %s", exc)
            return None

        if "error" in token_info:
            logger.warning(
                "Token error [%s]: %s",
                token_info.get("error"),
                token_info.get("error_description", "(no description)"),
            )
            return None

        try:
            user_info = self._do_userinfo_request(token_info)
        except requests.ConnectionError:
            logger.error("Connection refused by userinfo endpoint")
            return None
        except requests.Timeout:
            logger.error("UserInfo endpoint timed out")
            return None
        except requests.RequestException as exc:
            logger.error("UserInfo request failed: %s", exc)
            return None

        return self._get_or_create_user(user_info)

    def get_user(self, user_id):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        try:
            return User.objects.get(pk=user_id)
        except User.DoesNotExist:
            return None

    # ------------------------------------------------------------------
    # Back-channel HTTP helpers
    # ------------------------------------------------------------------

    def _do_token_request(self, payload):
        auth_header = None
        if self._get_setting("OIDC_TOKEN_USE_BASIC_AUTH", False):
            auth_header = requests.auth.HTTPBasicAuth(
                payload.pop("client_id", ""),
                payload.pop("client_secret", ""),
            )

        response = requests.post(
            self._get_setting("OIDC_OP_TOKEN_ENDPOINT"),
            data=payload,
            auth=auth_header,
            verify=self._get_setting("OIDC_VERIFY_SSL", True),
            timeout=self._get_setting("OIDC_TIMEOUT", 10),
        )
        response.raise_for_status()
        return response.json()

    def _do_userinfo_request(self, token_info):
        access_token = token_info.get("access_token")
        if not access_token:
            raise ValueError("Token response missing access_token")

        response = requests.get(
            self._get_setting("OIDC_OP_USER_ENDPOINT"),
            headers={"Authorization": f"Bearer {access_token}"},
            verify=self._get_setting("OIDC_VERIFY_SSL", True),
            timeout=self._get_setting("OIDC_TIMEOUT", 10),
        )
        response.raise_for_status()
        return response.json()

    # ------------------------------------------------------------------
    # User provisioning - Rule 4: username = sub DID, no email lookup
    # ------------------------------------------------------------------

    def _get_or_create_user(self, user_info):
        from django.contrib.auth import get_user_model

        User = get_user_model()

        sub = user_info.get("sub")
        if not sub:
            logger.warning("OIDC userinfo missing 'sub' claim")
            return None

        try:
            user, created = User.objects.get_or_create(
                username=sub,
                defaults={
                    "email": user_info.get("email", ""),
                    "first_name": user_info.get("given_name", ""),
                    "last_name": user_info.get("family_name", ""),
                },
            )
        except Exception:
            logger.exception("User provisioning failed for %s", sub)
            return None

        evaluate_sovereign_admin_posture(user)

        return user

    # ------------------------------------------------------------------
    # Settings helper
    # ------------------------------------------------------------------

    @staticmethod
    def _get_setting(key, default=None):
        return getattr(settings, key, default)
