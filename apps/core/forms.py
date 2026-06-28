from urllib.parse import urlparse

from django import forms

from .models import Creator, SocialLink, SocialPlatform


def normalize_url(url):
    parsed = urlparse(url)
    netloc = parsed.netloc.lower().removeprefix("www.")
    path = parsed.path.lower().rstrip("/")
    return f"{netloc}{path}"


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
        SocialLink.objects.create(
            creator=creator,
            platform=self.cleaned_data["platform"],
            url=self.cleaned_data["url"],
        )
        return creator
