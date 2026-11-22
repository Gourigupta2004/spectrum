from apps.content.models import EventsPage, GalleryPage, charge_rates
from apps.content.serializers import copy_of
from apps.core.cache import cached_bytes
from apps.core.http import ApiError, api, rate_limit, text

from .models import Institution
from .parent_access import issue_pass, require_pass
from .serializers import (
    bundle_savings, event_dict, event_list, event_queryset, gallery, institution_list, kind_list, published_events,
    sharp_covers, video_gallery,
)

MAX_AGE = 60


def build_events() -> dict:
    page = EventsPage.load()
    return {"seo": page.seo(), "copy": copy_of(page), "types": kind_list(), "events": event_list(newest_first=True),
            "institutions": institution_list()}


def _today() -> str:
    # Part of the cache keys: "Recent" depends on today's date, so cached
    # event lists roll over at midnight instead of lagging up to a day.
    from django.utils import timezone

    return timezone.localdate().isoformat()


@api(max_age=MAX_AGE)
def events(request):
    return cached_bytes(f"events:{_today()}", build_events)


class _NotFound(Exception):
    pass


def build_event(slug: str) -> dict:
    event = event_queryset().filter(slug=slug).first()
    if event is None:
        raise _NotFound
    data = event_dict(event, sharp=True)  # only ever served behind require_pass
    data["bundleSavings"] = bundle_savings(data["photos"], event.price_per_photo, event.bundle_price)
    page = GalleryPage.load()
    fill = {"event": event.name, "institution": event.institution.name}
    return {
        "event": data,
        "photos": gallery(event.pk),
        "videos": video_gallery(event.pk),
        "seo": {
            "title": page.seo_title_template.format_map(_Safe(fill)),
            "description": page.seo_description_template.format_map(_Safe(fill)),
        },
        "copy": copy_of(page),
        # Added on top of the prices at checkout; the server charges the same.
        "charges": charge_rates(),
    }


class _Safe(dict):
    def __missing__(self, key):
        return "{" + key + "}"


# No max_age: a gallery is personal to the parent holding the pass, so it is
# never stored by a browser or shared cache (no-store); the server-side cache
# below is read only after the pass has been checked.
@api()
def event_detail(request, slug):
    event = published_events().select_related("institution").only(
        "institution__slug", "institution__name", "institution__city", "institution__parent_username",
        "institution__parent_password", "institution__parent_token_version").filter(slug=slug).first()
    if event is None:
        raise ApiError("Event not found", status=404)
    require_pass(request, event.institution)
    try:
        return cached_bytes(f"event:{slug}:{_today()}", lambda: build_event(slug))
    except _NotFound:
        raise ApiError("Event not found", status=404)


@api(methods=("POST",))
def parent_verify(request):
    """The parents' username and password for one institution -> a pass for it."""
    rate_limit(request, "parent-verify", limit=10, window=600)
    slug = text(request.json, "institution", 50, required=True)
    # One password is shared by a whole school's parents: cap guesses at it
    # from everywhere, not just per visitor.
    rate_limit(request, "parent-verify-inst", limit=300, window=3600, extra=slug)
    username = text(request.json, "username", 150, required=True)
    password = request.json.get("password") or ""
    if not isinstance(password, str) or not password:
        raise ApiError("password is required", field="password")
    institution = Institution.objects.filter(slug=slug, is_published=True).first()
    if institution is None:
        raise ApiError("Institution not found", status=404)
    if not institution.has_parent_login:
        raise ApiError(f"{institution.name} hasn't set up parent access yet.", status=403, code="not-set-up")
    if not institution.check_parent_login(username, password):
        raise ApiError("That username or password isn't right.", status=401, code="wrong-login")
    return {**issue_pass(institution), "institution": {"id": institution.slug, "name": institution.name}}


@api()
def parent_covers(request, institution):
    """The institution's event covers unblurred, for a verified parent (no-store)."""
    row = Institution.objects.filter(slug=institution, is_published=True).first()
    if row is None:
        raise ApiError("Institution not found", status=404)
    require_pass(request, row)
    return {"covers": sharp_covers(row.pk)}
