import json
import logging
import re
from urllib.parse import urlparse

import requests
from django.conf import settings

from .forms import normalize_url
from .harvester import harvest
from .models import Creator, SocialLink, SubjectTag

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a strict, grounded creator dossier extraction engine.
Given a creator query, webpage snippets, and a pre-verified list of HARVESTED_URLS, extract:
1. "name": The clean canonical artist/creator name.
2. "bio": A concise 1-2 sentence biography or focus summary.
3. "pillar": One primary taxonomy pillar slug ("music", "technology", "culture", "science", "art").
4. "tags": An array of 2-5 lowercase niche topic or subgenre slugs (e.g. ["electronic", "ambient"]).
5. "selected_urls": An array of URLs chosen exclusively from the HARVESTED_URLS list.

CRITICAL INVARIANT: You must NEVER invent or output any URL absent from HARVESTED_URLS.
Respond with pure JSON only."""


def clean_inferred_name(raw_name: str) -> str:
    """Cleans page titles (removing site suffixes like ' - YouTube', ' | Linktree', etc.)."""
    if not raw_name:
        return ""
    name = raw_name.strip()
    name = re.sub(
        r"\s*([\|\-\–—]\s*(YouTube|Linktree|Beacons|Bandcamp|Spotify|SoundCloud|Home|Official)).*$",
        "",
        name,
        flags=re.IGNORECASE,
    )
    # Remove leading @ if present
    if name.startswith("@") and len(name) > 1:
        name = name[1:]
    return name.strip() or raw_name.strip()


def infer_fallback_pillar(links: list[dict]) -> str:
    """Infers default pillar tag based on discovered platforms."""
    platform_slugs = {lnk.get("platform_slug") for lnk in links}
    if {"spotify", "bandcamp", "soundcloud"} & platform_slugs:
        return "music"
    if "github" in platform_slugs:
        return "technology"
    if "substack" in platform_slugs:
        return "culture"
    # Fallback to existing pillar in DB or "culture"
    pillar = SubjectTag.objects.filter(tier="PILLAR").first()
    return pillar.slug if pillar else "culture"


def call_llm_extractor(
    query: str,
    title: str,
    description: str,
    harvested_links: list[dict],
) -> dict | None:
    """Calls the configured OpenAI-compatible endpoint to extract structured dossier."""
    base_url = getattr(settings, "SCOUT_LLM_BASE_URL", "")
    if not base_url:
        return None

    api_key = getattr(settings, "SCOUT_LLM_API_KEY", "")
    model = getattr(settings, "SCOUT_LLM_MODEL", "gpt-4o-mini")

    url_list_str = "\n".join(lnk["url"] for lnk in harvested_links)
    user_prompt = (
        f"Query: {query}\n"
        f"Page Title: {title}\n"
        f"Page Description: {description}\n"
        f"HARVESTED_URLS:\n{url_list_str}"
    )

    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    endpoint = f"{base_url.rstrip('/')}/chat/completions"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.1,
    }

    try:
        resp = requests.post(endpoint, json=payload, headers=headers, timeout=5.0)
        resp.raise_for_status()
        data = resp.json()
        raw_content = data["choices"][0]["message"]["content"].strip()
        # Strip ```json wrapper if model outputs markdown
        if raw_content.startswith("```"):
            raw_content = re.sub(r"^```(?:json)?\s*", "", raw_content)
            raw_content = re.sub(r"\s*```$", "", raw_content)
        return json.loads(raw_content)
    except Exception as exc:
        logger.warning("Scout LLM extraction failed: %s; falling back to deterministic", exc)
        return None


def scout_creator_candidate(query_or_url: str) -> dict:
    """Executes the full Scout pipeline: deterministic harvesting, optional LLM structuring,

    strict anti-hallucination URL verification, and database duplicate/enrichment matching.
    """
    harvest_data = harvest(query_or_url)
    harvested_links = harvest_data.get("links", [])
    harvested_urls_by_norm = {normalize_url(lnk["url"]): lnk for lnk in harvested_links}

    llm_result = call_llm_extractor(
        query=query_or_url,
        title=harvest_data.get("title", ""),
        description=harvest_data.get("description", ""),
        harvested_links=harvested_links,
    )

    if llm_result and isinstance(llm_result, dict):
        name = clean_inferred_name(llm_result.get("name") or harvest_data.get("title") or "")
        bio = llm_result.get("bio") or harvest_data.get("description", "")
        pillar = (llm_result.get("pillar") or "").lower().strip()
        tags = [str(t).lower().strip() for t in llm_result.get("tags", []) if t]

        # Hard Anti-Hallucination Gate: Verify all selected URLs exist in harvested list
        selected_raw = llm_result.get("selected_urls", [])
        verified_selected_norms = set()
        for raw_u in selected_raw:
            norm = normalize_url(raw_u)
            if norm in harvested_urls_by_norm:
                verified_selected_norms.add(norm)
            else:
                logger.warning("Anti-hallucination gate pruned unharvested link: %s", raw_u)

        candidate_links = []
        for lnk in harvested_links:
            item = dict(lnk)
            is_primary_tier = (item.get("tier", "primary") == "primary")
            if verified_selected_norms:
                item["selected"] = (
                    normalize_url(lnk["url"]) in verified_selected_norms
                ) and is_primary_tier
            else:
                item["selected"] = is_primary_tier
            candidate_links.append(item)
    else:
        # Deterministic Fallback
        raw_title = harvest_data.get("title") or ""
        if not raw_title and harvest_data.get("is_url"):
            parsed_u = urlparse(query_or_url)
            raw_title = parsed_u.netloc.split(".")[0].title()
        name = clean_inferred_name(raw_title or query_or_url)
        bio = harvest_data.get("description", "")
        pillar = infer_fallback_pillar(harvested_links)
        tags = []
        candidate_links = [
            dict(lnk, selected=(lnk.get("tier", "primary") == "primary"))
            for lnk in harvested_links
        ]

    if not pillar:
        pillar = infer_fallback_pillar(harvested_links)

    # Database Duplicate & Enrichment Detection
    existing_creator = None
    # 1. Match via any candidate link URL
    for lnk in candidate_links:
        norm_candidate = normalize_url(lnk["url"])
        matching_link = (
            SocialLink.objects.filter(url=lnk["url"])
            .select_related("creator")
            .first()
        )
        if matching_link:
            existing_creator = matching_link.creator
            break
        # Also check normalized url across links
        for sl in SocialLink.objects.select_related("creator").all():
            if normalize_url(sl.url) == norm_candidate:
                existing_creator = sl.creator
                break
        if existing_creator:
            break

    # 2. Match via case-insensitive creator name
    if not existing_creator and name:
        existing_creator = Creator.objects.filter(name__iexact=name).first()

    existing_creator_id = str(existing_creator.id) if existing_creator else None
    is_enrichment = existing_creator is not None

    existing_urls = set()
    if existing_creator:
        existing_urls = {
            normalize_url(sl.url) for sl in existing_creator.social_links.all()
        }

    for lnk in candidate_links:
        lnk["already_linked"] = normalize_url(lnk["url"]) in existing_urls

    return {
        "query": query_or_url,
        "name": name,
        "bio": bio,
        "avatar_url": harvest_data.get("avatar_url", ""),
        "pillar": pillar,
        "tags": tags,
        "links": candidate_links,
        "existing_creator_id": existing_creator_id,
        "matched_creator_id": existing_creator_id,
        "is_enrichment": is_enrichment,
    }
