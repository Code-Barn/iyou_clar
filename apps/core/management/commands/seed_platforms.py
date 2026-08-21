from django.core.management.base import BaseCommand

from apps.core.models import SocialPlatform

CANONICAL_PLATFORMS = [
    # Video / Streams
    {
        "slug": "youtube",
        "label": "YouTube",
        "icon_slug": "youtube",
        "base_url_pattern": "https://youtube.com/@{handle}",
        "order_rank": 10,
    },
    {
        "slug": "rumble",
        "label": "Rumble",
        "icon_slug": "rumble",
        "base_url_pattern": "https://rumble.com/c/{handle}",
        "order_rank": 20,
    },
    {
        "slug": "odysee",
        "label": "Odysee",
        "icon_slug": "odysee",
        "base_url_pattern": "https://odysee.com/@{handle}",
        "order_rank": 30,
    },
    {
        "slug": "twitch",
        "label": "Twitch",
        "icon_slug": "twitch",
        "base_url_pattern": "https://twitch.tv/{handle}",
        "order_rank": 40,
    },
    # Decentralized / P2P
    {
        "slug": "nostr",
        "label": "Nostr",
        "icon_slug": "nostr",
        "base_url_pattern": "nostr:{handle}",
        "order_rank": 50,
    },
    {
        "slug": "blossom",
        "label": "Blossom",
        "icon_slug": "blossom",
        "base_url_pattern": "https://{handle}",
        "order_rank": 60,
    },
    {
        "slug": "ipfs",
        "label": "IPFS",
        "icon_slug": "ipfs",
        "base_url_pattern": "ipfs://{handle}",
        "order_rank": 70,
    },
    {
        "slug": "urbit",
        "label": "Urbit",
        "icon_slug": "urbit",
        "base_url_pattern": "~{handle}",
        "order_rank": 80,
    },
    # Audio / Music
    {
        "slug": "spotify",
        "label": "Spotify",
        "icon_slug": "spotify",
        "base_url_pattern": "https://open.spotify.com/artist/{handle}",
        "order_rank": 90,
    },
    {
        "slug": "soundcloud",
        "label": "SoundCloud",
        "icon_slug": "soundcloud",
        "base_url_pattern": "https://soundcloud.com/{handle}",
        "order_rank": 100,
    },
    {
        "slug": "bandcamp",
        "label": "Bandcamp",
        "icon_slug": "bandcamp",
        "base_url_pattern": "https://{handle}.bandcamp.com",
        "order_rank": 110,
    },
    {
        "slug": "apple_music",
        "label": "Apple Music",
        "icon_slug": "apple_music",
        "base_url_pattern": "https://music.apple.com/artist/{handle}",
        "order_rank": 120,
    },
    {
        "slug": "rss_feed",
        "label": "RSS Podcast",
        "icon_slug": "rss",
        "base_url_pattern": "{handle}",
        "order_rank": 130,
    },
    # Publishing & Social
    {
        "slug": "x_twitter",
        "label": "X / Twitter",
        "icon_slug": "x_twitter",
        "base_url_pattern": "https://x.com/{handle}",
        "order_rank": 140,
    },
    {
        "slug": "substack",
        "label": "Substack",
        "icon_slug": "substack",
        "base_url_pattern": "https://{handle}.substack.com",
        "order_rank": 150,
    },
    {
        "slug": "telegram",
        "label": "Telegram",
        "icon_slug": "telegram",
        "base_url_pattern": "https://t.me/{handle}",
        "order_rank": 160,
    },
    {
        "slug": "github",
        "label": "GitHub",
        "icon_slug": "github",
        "base_url_pattern": "https://github.com/{handle}",
        "order_rank": 170,
    },
    {
        "slug": "web",
        "label": "Website",
        "icon_slug": "web",
        "base_url_pattern": "https://{handle}",
        "order_rank": 180,
    },
]


class Command(BaseCommand):
    help = "Idempotently seeds the canonical platform directory."

    def handle(self, *args, **options):
        count = 0
        for item in CANONICAL_PLATFORMS:
            platform = SocialPlatform.objects.filter(slug=item["slug"]).first()
            if platform:
                platform.label = item["label"]
                platform.icon_slug = item["icon_slug"]
                platform.base_url_pattern = item["base_url_pattern"]
                platform.order_rank = item["order_rank"]
                platform.save()
            else:
                existing_by_label = SocialPlatform.objects.filter(label=item["label"]).first()
                if existing_by_label:
                    existing_by_label.slug = item["slug"]
                    existing_by_label.icon_slug = item["icon_slug"]
                    existing_by_label.base_url_pattern = item["base_url_pattern"]
                    existing_by_label.order_rank = item["order_rank"]
                    existing_by_label.save()
                else:
                    SocialPlatform.objects.create(**item)
            count += 1
        self.stdout.write(self.style.SUCCESS(f"Successfully seeded/updated {count} platforms."))
