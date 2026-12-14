#!/usr/bin/env python3
"""Read public metadata from one explicitly supplied social profile URL."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

MAX_RESPONSE_BYTES = 1024 * 1024
TIMEOUT_SECONDS = 8
USER_AGENT = "SocialProfileAudit/1.0 (public metadata; no crawling)"

PLATFORMS = {
    "instagram.com": "Instagram",
    "www.instagram.com": "Instagram",
    "x.com": "X",
    "www.x.com": "X",
    "twitter.com": "X/Twitter",
    "www.twitter.com": "X/Twitter",
    "tiktok.com": "TikTok",
    "www.tiktok.com": "TikTok",
    "linkedin.com": "LinkedIn",
    "www.linkedin.com": "LinkedIn",
    "github.com": "GitHub",
    "www.github.com": "GitHub",
    "youtube.com": "YouTube",
    "www.youtube.com": "YouTube",
}

RESERVED_PATHS = {
    "instagram.com": {"accounts", "explore", "direct", "p", "reel", "reels", "stories"},
    "x.com": {"home", "explore", "search", "settings", "i", "intent"},
    "www.x.com": {"home", "explore", "search", "settings", "i", "intent"},
    "twitter.com": {"home", "explore", "search", "settings", "i", "intent"},
    "www.twitter.com": {"home", "explore", "search", "settings", "i", "intent"},
    "github.com": {"features", "marketplace", "login", "logout", "settings", "topics", "orgs", "enterprise"},
    "www.github.com": {"features", "marketplace", "login", "logout", "settings", "topics", "orgs", "enterprise"},
}


@dataclass(frozen=True)
class ProfileLink:
    platform: str
    identifier: str
    url: str


@dataclass(frozen=True)
class ProfileReport:
    platform: str
    identifier: str
    url: str
    fetched_at: str
    title: str | None
    description: str | None
    og_title: str | None
    og_description: str | None


class MetadataParser(HTMLParser):
    """Extract a small allow-list of public page metadata fields."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title: str | None = None
        self.description: str | None = None
        self.og_title: str | None = None
        self.og_description: str | None = None
        self._inside_title = False
        self._title_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "title":
            self._inside_title = True
            return
        if tag.lower() != "meta":
            return

        values = {key.lower(): (value or "") for key, value in attrs}
        key = values.get("property", "").lower() or values.get("name", "").lower()
        content = _clean(values.get("content", ""))
        if not content:
            return
        if key == "description":
            self.description = self.description or content
        elif key == "og:title":
            self.og_title = self.og_title or content
        elif key == "og:description":
            self.og_description = self.og_description or content

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self._inside_title = False
            if self.title is None:
                self.title = _clean("".join(self._title_parts)) or None

    def handle_data(self, data: str) -> None:
        if self._inside_title:
            self._title_parts.append(data)


def _clean(value: str) -> str:
    return " ".join(value.split())[:500]


def validate_profile_url(raw_url: str) -> ProfileLink:
    """Validate an allow-listed HTTPS profile URL and remove query/fragment data."""
    try:
        parts = urlsplit(raw_url.strip())
        hostname = (parts.hostname or "").lower().rstrip(".")
        port = parts.port
    except ValueError as exc:
        raise ValueError("URL invalide.") from exc

    if parts.scheme.lower() != "https":
        raise ValueError("Seules les URL HTTPS sont acceptées.")
    if parts.username is not None or parts.password is not None:
        raise ValueError("Les URL avec identifiants intégrés sont interdites.")
    if port not in (None, 443):
        raise ValueError("Les ports personnalisés ne sont pas autorisés.")
    platform = PLATFORMS.get(hostname)
    if platform is None:
        raise ValueError("Domaine non pris en charge; seuls les réseaux sociaux autorisés sont acceptés.")

    segments = [unquote(segment) for segment in parts.path.split("/") if segment]
    if not segments or any(segment in {".", ".."} for segment in segments):
        raise ValueError("Le lien ne correspond pas à un profil public reconnu.")

    first = segments[0].lower()
    if hostname in {"linkedin.com", "www.linkedin.com"}:
        valid = len(segments) == 2 and first in {"in", "company"}
        identifier = "/".join(segments) if valid else ""
    elif hostname in {"tiktok.com", "www.tiktok.com"}:
        valid = len(segments) == 1 and segments[0].startswith("@") and len(segments[0]) > 1
        identifier = segments[0] if valid else ""
    elif hostname in {"youtube.com", "www.youtube.com"}:
        valid = (len(segments) == 1 and segments[0].startswith("@")) or (
            len(segments) == 2 and first in {"channel", "c", "user"}
        )
        identifier = "/".join(segments) if valid else ""
    else:
        reserved = RESERVED_PATHS.get(hostname, RESERVED_PATHS.get(hostname.removeprefix("www."), set()))
        valid = len(segments) == 1 and first not in reserved
        identifier = segments[0] if valid else ""

    if not valid or not identifier or any(ord(char) < 32 for char in identifier):
        raise ValueError("Le lien ne correspond pas à un profil public reconnu.")

    safe_url = urlunsplit(("https", hostname, parts.path or "/", "", ""))
    return ProfileLink(platform=platform, identifier=identifier, url=safe_url)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


def fetch_metadata(profile: ProfileLink) -> ProfileReport:
    request = Request(profile.url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
    opener = build_opener(_NoRedirect())
    try:
        with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
            content_type = response.headers.get_content_type()
            if content_type != "text/html":
                raise ValueError(f"Type de contenu non pris en charge: {content_type}.")
            body = response.read(MAX_RESPONSE_BYTES + 1)
            charset = response.headers.get_content_charset() or "utf-8"
    except HTTPError as exc:
        if 300 <= exc.code < 400:
            raise ValueError(f"Redirection HTTP {exc.code} bloquée par sécurité.") from exc
        raise ValueError(f"Le site a répondu avec HTTP {exc.code}.") from exc
    except URLError as exc:
        raise ValueError(f"Impossible de joindre le profil: {exc.reason}") from exc

    if len(body) > MAX_RESPONSE_BYTES:
        raise ValueError("La page dépasse la limite de lecture de 1 Mio.")

    parser = MetadataParser()
    parser.feed(body.decode(charset, errors="replace"))
    return ProfileReport(
        platform=profile.platform,
        identifier=profile.identifier,
        url=profile.url,
        fetched_at=datetime.now(timezone.utc).isoformat(),
        title=parser.title,
        description=parser.description,
        og_title=parser.og_title,
        og_description=parser.og_description,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Lit des métadonnées publiques depuis un lien de profil autorisé."
    )
    parser.add_argument("url", help="URL HTTPS publique d'un profil que vous êtes autorisé à vérifier")
    parser.add_argument("--json", action="store_true", help="Afficher le résultat au format JSON")
    args = parser.parse_args(argv)

    try:
        profile = validate_profile_url(args.url)
        report = fetch_metadata(profile)
    except (ValueError, OSError) as exc:
        print(f"Erreur: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(asdict(report), ensure_ascii=False, indent=2))
    else:
        print(f"Plateforme : {report.platform}")
        print(f"Profil     : {report.identifier}")
        print(f"URL        : {report.url}")
        print(f"Vérifié    : {report.fetched_at}")
        for label, value in (
            ("Titre", report.title),
            ("Description", report.description),
            ("Titre OG", report.og_title),
            ("Description OG", report.og_description),
        ):
            print(f"{label:<14}: {value or '(non disponible)'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
