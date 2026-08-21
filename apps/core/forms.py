from urllib.parse import urlparse

from django import forms

from .models import Creator, SocialLink, SocialPlatform


def normalize_url(url):
    parsed = urlparse(url)
    netloc = parsed.netloc.lower().removeprefix("www.")
    path = parsed.path.lower().rstrip("/")
    return f"{netloc}{path}"


def extract_handle_display(platform, url):
    if not url:
        return ""
    parsed = urlparse(url)
    path = parsed.path.strip("/")
    netloc = parsed.netloc.lower()

    if platform.slug in ("youtube", "odysee"):
        if "@" in path:
            return "@" + path.split("@")[-1].split("/")[0]
        if path.startswith("c/"):
            return "@" + path.split("c/")[1].split("/")[0]
        if path:
            return "@" + path.split("/")[0]
    elif platform.slug in ("x_twitter", "x", "twitter", "rumble", "twitch", "github", "telegram"):
        if path:
            first_part = path.split("/")[0]
            if first_part.startswith("@"):
                return first_part
            return "@" + first_part
    elif platform.slug == "substack":
        subdomain = netloc.split(".substack.com")[0]
        if subdomain and subdomain != "www" and subdomain != netloc:
            return f"@{subdomain}"
    elif platform.slug == "bandcamp":
        subdomain = netloc.split(".bandcamp.com")[0]
        if subdomain and subdomain != "www" and subdomain != netloc:
            return subdomain
    elif platform.slug == "nostr":
        return url.removeprefix("nostr:")
    elif platform.slug == "urbit":
        return url.removeprefix("~")

    if path:
        return path.split("/")[-1]
    return netloc


class CreatorSuggestionForm(forms.Form):
    name = forms.CharField(max_length=255, label="Creator name")
    bio = forms.CharField(widget=forms.Textarea, required=False, label="Bio")
    platform = forms.ModelChoiceField(
        queryset=SocialPlatform.objects.all(), label="Platform"
    )
    url = forms.URLField(max_length=2048, label="Profile URL")

    def clean_url(self):
        url = self.cleaned_data["url"]
        normalized = normalize_url(url)
        existing_links = SocialLink.objects.select_related("creator").all()
        for link in existing_links:
            if normalize_url(link.url) == normalized:
                raise forms.ValidationError(
                    f"A link matching this profile already exists for "
                    f"'{link.creator.name}'. Duplicate entries are not allowed."
                )
        return url

    def save(self):
        creator = Creator.objects.create(
            name=self.cleaned_data["name"],
            bio=self.cleaned_data.get("bio", ""),
        )
        platform = self.cleaned_data["platform"]
        url = self.cleaned_data["url"]
        handle = extract_handle_display(platform, url)
        SocialLink.objects.create(
            creator=creator,
            platform=platform,
            url=url,
            handle_display=handle,
            is_primary=True,
        )
        return creator

