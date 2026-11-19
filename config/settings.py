from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    DJANGO_DEBUG=(bool, False),
    DEBUG=(bool, False),
    DJANGO_SECRET_KEY=(str, ""),
    SECRET_KEY=(str, ""),
    CLAR_DATABASE_URL=(str, f"sqlite:///{BASE_DIR / 'db.sqlite3'}"),
    DATABASE_URL=(str, f"sqlite:///{BASE_DIR / 'db.sqlite3'}"),
    CLAR_ALLOWED_HOSTS=(str, ".clar.iyou.me,clar.iyou.me,127.0.0.1,localhost"),
    ALLOWED_HOSTS=(str, ".clar.iyou.me,clar.iyou.me,127.0.0.1,localhost"),
    CLAR_BASE_DOMAIN=(str, "clar.iyou.me"),
    OIDC_RP_CLIENT_ID=(str, "iyou-clar-satellite-client"),
    OIDC_OP_AUTHORIZATION_ENDPOINT=(str, "https://iyou.me/openid/authorize/"),
    OIDC_OP_TOKEN_ENDPOINT=(str, "https://iyou.me/openid/token/"),
    OIDC_OP_USER_ENDPOINT=(str, "https://iyou.me/openid/userinfo/"),
    OIDC_OP_JWKS_ENDPOINT=(str, "https://iyou.me/openid/jwks/"),
    OIDC_RP_CALLBACK_URL=(str, "https://clar.iyou.me/oidc/callback/"),
    IDP_BASE_PUBLIC_URL=(str, "https://iyou.me"),
    IDP_HOME_WS_URL=(str, "wss://home.iyou.me:9001/"),
    SECURE_PROXY_SSL_HEADER=(str, "HTTP_X_FORWARDED_PROTO,https"),
    USE_X_FORWARDED_HOST=(bool, True),
)

environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env.str("SECRET_KEY", default=env.str("DJANGO_SECRET_KEY", default=""))
if not SECRET_KEY:
    SECRET_KEY = env.str("DJANGO_SECRET_KEY", default="insecure-clar-dev-key")

DEBUG = env.bool("DEBUG", default=env.bool("DJANGO_DEBUG", default=False))

_allowed = env.str("CLAR_ALLOWED_HOSTS", default="") or env.str(
    "ALLOWED_HOSTS", default=".clar.iyou.me,clar.iyou.me,127.0.0.1,localhost"
)
ALLOWED_HOSTS = [h.strip() for h in _allowed.split(",") if h.strip()]

CLAR_BASE_DOMAIN = env.str("CLAR_BASE_DOMAIN", default="clar.iyou.me")
IDP_BASE_PUBLIC_URL = env.str("IDP_BASE_PUBLIC_URL", default="https://iyou.me")

# Federated logout redirect & loop-safe prompt=none silent SSO defaults
IDP_LOGOUT_RETURN_URL = env.str("IDP_LOGOUT_RETURN_URL", default="/")
SSO_SILENT_ENABLED = env.bool("SSO_SILENT_ENABLED", default=True)
IDP_HOME_WS_URL = env.str("IDP_HOME_WS_URL", default="wss://home.iyou.me:9001/")

# Cross-Satellite Satellite Jump URLs
SHOW_BASE_URL = env.str("SHOW_BASE_URL", default="https://show.iyou.me")
HEAR_BASE_URL = env.str(
    "HEAR_BASE_URL", default="http://127.0.0.1:8031" if DEBUG else "https://hear.iyou.me"
)
MUSE_BASE_URL = env.str("MUSE_BASE_URL", default="https://muse.iyou.me")
LIFE_BASE_URL = env.str("LIFE_BASE_URL", default="https://life.iyou.me")

# Nostr Relays for Kind 30024 Publication and Querying
NOSTR_RELAYS = env.list(
    "NOSTR_RELAYS",
    default=["wss://relay.iyou.me", "ws://127.0.0.1:9003"],
)

# Smart Creator Scout (Grounded LLM Extractor)
SCOUT_LLM_BASE_URL = env.str("SCOUT_LLM_BASE_URL", default="")
SCOUT_LLM_API_KEY = env.str("SCOUT_LLM_API_KEY", default="")
SCOUT_LLM_MODEL = env.str("SCOUT_LLM_MODEL", default="gpt-4o-mini")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "mozilla_django_oidc",
    "apps.core",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.core.auth_pkce.SilentSSOMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.core.middleware.EcosystemLocalityMiddleware",
]

_proxy_ssl = env.str("SECURE_PROXY_SSL_HEADER", default="HTTP_X_FORWARDED_PROTO,https")
if _proxy_ssl and "," in _proxy_ssl:
    _parts = _proxy_ssl.split(",", 1)
    SECURE_PROXY_SSL_HEADER = (_parts[0].strip(), _parts[1].strip())
else:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

USE_X_FORWARDED_HOST = env.bool("USE_X_FORWARDED_HOST", default=True)

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.core.context_processors.ecosystem_urls",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": env.db("CLAR_DATABASE_URL"),
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

SESSION_COOKIE_NAME = "clar_sessionid"
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_NAME = "clar_csrftoken"
CSRF_COOKIE_SECURE = True

AUTHENTICATION_BACKENDS = [
    "apps.core.auth_pkce.PKCEAuthenticationBackend",
    "django.contrib.auth.backends.ModelBackend",
]

OIDC_RP_CLIENT_ID = env("OIDC_RP_CLIENT_ID")
OIDC_OP_AUTHORIZATION_ENDPOINT = env("OIDC_OP_AUTHORIZATION_ENDPOINT")
OIDC_OP_TOKEN_ENDPOINT = env("OIDC_OP_TOKEN_ENDPOINT")
OIDC_OP_USER_ENDPOINT = env("OIDC_OP_USER_ENDPOINT")
OIDC_OP_JWKS_ENDPOINT = env("OIDC_OP_JWKS_ENDPOINT")
OIDC_RP_CALLBACK_URL = env.str("OIDC_RP_CALLBACK_URL", default="")
OIDC_RP_SIGN_ALGO = "RS256"
OIDC_RP_SCOPES = "openid profile email"
OIDC_STORE_ACCESS_TOKEN = True
OIDC_STORE_ID_TOKEN = True

ADMIN_DID = env.str("ADMIN_DID", default="")

# PKCE — public-client posture, no static secret required
OIDC_USE_PKCE = True
OIDC_PKCE_CODE_CHALLENGE_METHOD = "S256"
OIDC_PKCE_CODE_VERIFIER_SIZE = 64
OIDC_AUTHENTICATE_CLASS = "apps.core.auth_pkce.PKCEOIDCAuthenticationRequestView"
OIDC_CALLBACK_CLASS = "apps.core.auth_pkce.PKCEOIDCAuthenticationCallbackView"

LOGIN_URL = "oidc_authentication_init"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/"
