"""
Asking Razorpay itself whether something was paid.

A payment normally reaches us twice: from the buyer's browser right after
Checkout, and from Razorpay's webhook. Both can miss. The browser never comes
back when a phone switches to a UPI app and the page is killed, the tab is
closed, or the network drops, and a webhook can fail or be turned off in the
dashboard. The order then sits at "Awaiting payment" although Razorpay has the
money. So the worker checks every recent unpaid order against Razorpay (every
six hours), and the admin can check any order by hand.

Works for photo orders and duplicate ID card requests alike: both carry a
Razorpay order id and become paid through their own `mark_paid`.
"""

import logging
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from .services import ProviderError, _request

log = logging.getLogger(__name__)

PAID, UNPAID, NOT_CHECKED = "paid", "unpaid", "not-checked"

# The worker checks unpaid orders made between these two ages. Younger ones may
# still be at Checkout; after two days a buyer has long given up.
SETTLE_MINUTES = 5
LOOKBACK_HOURS = 48
PER_RUN = 300
# How often the worker runs the check. The last run is kept in the cache, so the
# worker restarting (it does every 500 tasks) doesn't make it run more often.
EVERY_HOURS = 6
LAST_RUN_KEY = "orders:reconcile:last-run"


def enabled() -> bool:
    return bool(settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET) and not settings.PAYMENTS_MOCK


def captured_payment(razorpay_order_id: str) -> dict | None:
    """The captured payment on this Razorpay order, if there is one."""
    result = _request(
        f"https://api.razorpay.com/v1/orders/{razorpay_order_id}/payments",
        method="GET",
        auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET),
        data=None,
        content_type="application/json",
    )
    for payment in result.get("items") or []:
        if payment.get("status") == "captured" and payment.get("order_id") == razorpay_order_id:
            return payment
    return None


def reconcile(row) -> str:
    """Marks an Order or DuplicateIdCardRequest paid if Razorpay captured its payment.
    Raises ProviderError when Razorpay can't be asked (or the amount is short)."""
    if not row.razorpay_order_id or not enabled():
        return NOT_CHECKED
    payment = captured_payment(row.razorpay_order_id)
    if payment is None:
        return UNPAID
    amount = int(payment.get("amount") or 0)
    from apps.idcards.models import DuplicateIdCardRequest

    if isinstance(row, DuplicateIdCardRequest):
        from apps.idcards.services import mark_paid as mark_card_paid

        mark_card_paid(row.pk, payment["id"], via="reconcile", amount_paise=amount)
    else:
        from .services import mark_paid

        mark_paid(row.pk, payment["id"], via="reconcile", amount_paise=amount, method=payment.get("method", ""))
    log.warning("%s was paid on Razorpay (%s) but not marked paid here; now it is.", row, payment["id"])
    return PAID


def unpaid_recent(model, hours: int = LOOKBACK_HOURS):
    now = timezone.now()
    return (model.objects.filter(status__in=[model.CREATED, model.FAILED], razorpay_order_id__isnull=False,
                                 created_at__gte=now - timedelta(hours=hours),
                                 created_at__lte=now - timedelta(minutes=SETTLE_MINUTES))
            .order_by("-created_at"))


def reconcile_recent(hours: int = LOOKBACK_HOURS, limit: int | None = PER_RUN) -> int:
    """Checks recent unpaid orders and ID card requests; returns how many turned out paid."""
    if not enabled():
        return 0
    from apps.idcards.models import DuplicateIdCardRequest

    from .models import Order

    fixed = 0
    for model in (Order, DuplicateIdCardRequest):
        rows = unpaid_recent(model, hours)
        for row in (rows[:limit] if limit else rows.iterator()):
            try:
                fixed += reconcile(row) == PAID
            except ProviderError as exc:
                log.error("Couldn't check %s with Razorpay: %s", row, exc)
    return fixed


def reconcile_if_due() -> int:
    """The worker's periodic check: runs `reconcile_recent` at most every EVERY_HOURS."""
    import time

    from django.core.cache import cache

    if not enabled() or time.time() - (cache.get(LAST_RUN_KEY) or 0) < EVERY_HOURS * 3600:
        return 0
    cache.set(LAST_RUN_KEY, time.time(), EVERY_HOURS * 3600 * 2)
    return reconcile_recent()
