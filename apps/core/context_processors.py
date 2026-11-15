from django.conf import settings


def ecosystem_urls(request):
    return {
        "show_base_url": getattr(settings, "SHOW_BASE_URL", "https://show.iyou.me").rstrip("/"),
        "hear_base_url": getattr(
            settings,
            "HEAR_BASE_URL",
            "http://127.0.0.1:8031" if getattr(settings, "DEBUG", False) else "https://hear.iyou.me",
        ).rstrip("/"),
        "muse_base_url": getattr(settings, "MUSE_BASE_URL", "https://muse.iyou.me").rstrip("/"),
        "life_base_url": getattr(settings, "LIFE_BASE_URL", "https://life.iyou.me").rstrip("/"),
    }
