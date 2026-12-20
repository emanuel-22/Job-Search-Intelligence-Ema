"""URL canonicalization and link identity (docs/DATA_MODEL.md, "Deduplicación").

Two links point to the same posting when their `link_key` is equal. The key is:
- an ATS/platform identity when the URL matches a known pattern (`greenhouse:<id>`,
  `lever:<company>/<uuid>`, `ashby:<board>/<uuid>`, `linkedin:<id>`, `getonbrd:<slug>`), so
  the board page, the apply page and a company site embedding the job all collapse; or
- `url:<canonical url>` otherwise: lowercase scheme/host, no `www.`, no fragment, no trailing
  slash, tracking parameters removed and the remaining query sorted.
"""

import re
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

TRACKING_PREFIXES = ("utm_", "mc_", "pk_", "hsa_", "lever-", "gh_src")
TRACKING_PARAMS = frozenset(
    {
        "ref",
        "refid",
        "ref_src",
        "referrer",
        "trk",
        "trkinfo",
        "trackingid",
        "src",
        "source",
        "gclid",
        "fbclid",
        "msclkid",
        "lipi",
        "originalsubdomain",
        "position",
        "pagenum",
        "ebp",
        "recommendedflavor",
        "alternatechannel",
        "via",
    }
)

_UUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
_GREENHOUSE_HOSTS = re.compile(r"^(job-)?boards(\.eu)?\.greenhouse\.io$")
_GREENHOUSE_PATH = re.compile(r"^/(?:embed/job_app\?for=)?([^/]+)/jobs/(\d+)")
_GREENHOUSE_API_PATH = re.compile(r"^/v1/boards/([^/]+)/jobs/(\d+)")
_LEVER_PATH = re.compile(rf"^/([^/]+)/({_UUID})")
_ASHBY_PATH = re.compile(rf"^/([^/]+)/({_UUID})")
_LINKEDIN_PATH = re.compile(r"^/jobs/view/(?:[^/]*?-)?(\d{6,})")
_GETONBRD_PATH = re.compile(r"^/jobs/[^/]+/([^/]+)")

URL_RE = re.compile(r"https?://[^\s<>\"'()\[\]]+", re.IGNORECASE)
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")

# Hosts where applying happens inside the platform (no direct employer link).
PLATFORM_HOSTS = (
    "linkedin.com",
    "getonbrd.com",
    "bumeran.com.ar",
    "computrabajo.com",
    "indeed.com",
    "zonajobs.com.ar",
)


@dataclass(frozen=True)
class LinkIdentity:
    canonical_url: str
    link_key: str


def _is_tracking(name: str) -> bool:
    lowered = name.lower()
    return lowered in TRACKING_PARAMS or lowered.startswith(TRACKING_PREFIXES)


def canonicalize(url: str | None) -> LinkIdentity | None:
    """Return the canonical form and identity of an http(s) URL, or None if it is not one."""
    if not url:
        return None
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return None
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        return None

    host = parts.hostname.lower().removeprefix("www.")
    path = re.sub(r"/{2,}", "/", parts.path).rstrip("/") or ""
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=False)]
    params = {k.lower(): v for k, v in query}

    ats = _ats_identity(host, path, params)
    if ats is not None:
        return ats

    kept = sorted((k, v) for k, v in query if not _is_tracking(k))
    canonical = urlunsplit(("https", host, path, urlencode(kept), ""))
    return LinkIdentity(canonical_url=canonical, link_key=f"url:{canonical}")


def _ats_identity(host: str, path: str, params: dict[str, str]) -> LinkIdentity | None:
    if _GREENHOUSE_HOSTS.match(host):
        match = _GREENHOUSE_PATH.match(path)
        if match:
            board, job_id = match.group(1).lower(), match.group(2)
            return LinkIdentity(
                f"https://boards.greenhouse.io/{board}/jobs/{job_id}", f"greenhouse:{job_id}"
            )
        if params.get("for") and params.get("token"):  # embed: ?for=<board>&token=<id>
            board, job_id = params["for"].lower(), params["token"]
            return LinkIdentity(
                f"https://boards.greenhouse.io/{board}/jobs/{job_id}", f"greenhouse:{job_id}"
            )
    if host == "boards-api.greenhouse.io":
        match = _GREENHOUSE_API_PATH.match(path)
        if match:
            board, job_id = match.group(1).lower(), match.group(2)
            return LinkIdentity(
                f"https://boards.greenhouse.io/{board}/jobs/{job_id}", f"greenhouse:{job_id}"
            )
    if params.get("gh_jid", "").isdigit():  # Greenhouse job embedded in a company site
        job_id = params["gh_jid"]
        return LinkIdentity(f"https://{host}{path}?gh_jid={job_id}", f"greenhouse:{job_id}")

    if host in ("jobs.lever.co", "jobs.eu.lever.co"):
        match = _LEVER_PATH.match(path)
        if match:
            company, uuid = match.group(1).lower(), match.group(2).lower()
            return LinkIdentity(
                f"https://jobs.lever.co/{company}/{uuid}", f"lever:{company}/{uuid}"
            )

    if host == "jobs.ashbyhq.com":
        match = _ASHBY_PATH.match(path)
        if match:
            board, uuid = match.group(1).lower(), match.group(2).lower()
            return LinkIdentity(f"https://jobs.ashbyhq.com/{board}/{uuid}", f"ashby:{board}/{uuid}")

    if host == "linkedin.com" or host.endswith(".linkedin.com"):
        match = _LINKEDIN_PATH.match(path)
        job_id = match.group(1) if match else params.get("currentjobid", "")
        if job_id.isdigit():
            return LinkIdentity(f"https://linkedin.com/jobs/view/{job_id}", f"linkedin:{job_id}")

    if host == "getonbrd.com":
        match = _GETONBRD_PATH.match(path)
        if match:
            slug = match.group(1).lower()
            category = path.split("/")[2].lower()
            return LinkIdentity(f"https://getonbrd.com/jobs/{category}/{slug}", f"getonbrd:{slug}")
    return None


def is_platform_url(url: str | None) -> bool:
    if not url:
        return False
    host = (urlsplit(url).hostname or "").lower().removeprefix("www.")
    return any(host == h or host.endswith(f".{h}") for h in PLATFORM_HOSTS)


def find_urls(text: str) -> list[str]:
    return [u.rstrip(".,;:!?") for u in URL_RE.findall(text)]


def find_emails(text: str) -> list[str]:
    return EMAIL_RE.findall(text)
