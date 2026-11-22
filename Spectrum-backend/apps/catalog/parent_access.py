"""
Parent access: what stands between the public and an institution's photos.

Each institution has one parents' username and password (Institution admin ›
Parent access), which Spectrum hands to the institution and the institution
to its parents. Verifying them on the website returns a pass for that one
institution: a token signed with SECRET_KEY, carried as a Bearer token. Event
galleries, sharp event covers and new orders all need a pass for the event's
institution. A new password, or the admin action "Sign parents out
everywhere", bumps the institution's version and ends every pass it issued.
"""

from django.conf import settings
from django.core import signing

from apps.core.http import ApiError

SALT = "catalog.parent-access"


def issue_pass(institution) -> dict:
    payload = {"i": institution.pk, "v": institution.parent_token_version}
    return {"token": signing.dumps(payload, salt=SALT), "expiresIn": settings.PARENT_ACCESS_TTL}


def _bearer(request) -> str:
    header = request.headers.get("Authorization", "")
    return header[7:].strip() if header.startswith("Bearer ") else ""


def has_pass(request, institution_id: int, version: int) -> bool:
    token = _bearer(request)
    if not token:
        return False
    try:
        payload = signing.loads(token, salt=SALT, max_age=settings.PARENT_ACCESS_TTL)
    except signing.BadSignature:  # also an expired one
        return False
    return payload.get("i") == institution_id and payload.get("v") == version


def require_pass(request, institution) -> None:
    """401 unless the request carries a live pass for this institution. The
    error names the institution, so the website can ask for its login."""
    if has_pass(request, institution.pk, institution.parent_token_version):
        return
    raise ApiError(
        "Verify with the username and password your institution gave you.", status=401, code="parent-access",
        institution={"id": institution.slug, "name": institution.name, "city": institution.city,
                     "parentAccess": institution.has_parent_login})
