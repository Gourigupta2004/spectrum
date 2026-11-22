import logging
import os
import shutil
import tempfile
import zipfile

from django.conf import settings
from django.core.files import File
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.text import slugify

from apps.core.tasks import enqueue, job
from spectrum.storages import private_storage

log = logging.getLogger(__name__)


@job("orders.reconcile_payments")
def reconcile_payments() -> None:
    """Recent unpaid orders that Razorpay says were paid become paid (see reconcile.py).
    Called often by the worker; does the check only once every six hours."""
    from .reconcile import reconcile_if_due

    reconcile_if_due()


@job("orders.fulfil_order")
def fulfil_order(order_id: str) -> None:
    from apps.catalog.models import EventPhoto
    from apps.core.models import ImageStatus

    from .models import Delivery, Order, OrderItem

    order = Order.objects.get(pk=order_id)
    # An unpaid order released by hand gets its items and zip but no sends of
    # its own: only what staff ask for in the admin (a resend, or by hand).
    if not order.downloadable:
        return
    if order.kind == Order.BUNDLE and not order.items.exists():
        ids = EventPhoto.objects.filter(event_id=order.event_id, image_status=ImageStatus.READY).values_list("pk", flat=True)
        OrderItem.objects.bulk_create([OrderItem(order=order, photo_id=pk) for pk in ids.iterator()],
                                      batch_size=500, ignore_conflicts=True)
    if order.is_paid:
        channels = ([Delivery.WHATSAPP] if order.deliver_whatsapp else []) + (
            [Delivery.EMAIL] if order.deliver_email else [])
        for channel in channels:
            Delivery.objects.get_or_create(order=order, channel=channel)
    # The message carries the actual download links, so the photos zip has to
    # exist before anything is sent: build it first and let build_zip queue the
    # sends. Videos are never zipped (they can be huge); each gets its own
    # one-time link in the message.
    photo_count = order.items.filter(photo__isnull=False).count()
    cap = settings.ORDER_ZIP_MAX_ITEMS
    if not order.zip_file and photo_count > 0 and (not cap or photo_count <= cap):
        enqueue("orders.build_zip", str(order.pk))
    else:
        send_pending_deliveries(order)


def whatsapp_body(order) -> str:
    """The WhatsApp text with the order's one-time links: sent as is when no
    approved template is set, and what staff paste when sending by hand."""
    from .views import video_links, zip_url

    photo_count = order.items.filter(photo__isnull=False).count()
    lines = [f"Hi {order.name}, your memories from {order.event.name} "
             f"({order.event.institution.name}) are ready."]
    if order.zip_file and photo_count:
        lines.append(f"Your {photo_count} photo{'s' if photo_count != 1 else ''} (zip, one-time link): "
                     f"{zip_url(order)}")
    for title, url in video_links(order):
        lines.append(f"{title} (one-time link): {url}")
    lines.append("Each link works once, so keep the page open until the download finishes.")
    lines.append(f"Order {order.public_id}.")
    return "\n".join(lines)


def email_context(order) -> dict:
    from .views import video_links, zip_url

    return {"order": order, "event": order.event, "count": order.items.count(),
            "photo_count": order.items.filter(photo__isnull=False).count(),
            "zip_url": zip_url(order) if order.zip_file else "", "videos": video_links(order)}


def email_subject(order) -> str:
    return f"Your memories from {order.event.name} are ready"


def email_body(order) -> str:
    """The plain-text delivery email: sent with its HTML twin, and what staff
    paste when sending by hand."""
    return render_to_string("orders/delivery_email.txt", email_context(order))


def whatsapp_variables(order) -> dict[str, str]:
    """Values for the approved WhatsApp template, which mirrors whatsapp_body:
    {{1}} name, {{2}} event (institution), {{3}} what the link holds,
    {{4}} the one-time link, {{5}} order number. A template carries a single
    link: the photos zip, or else the first video."""
    from .views import video_links, zip_url

    photo_count = order.items.filter(photo__isnull=False).count()
    videos = video_links(order)
    if order.zip_file and photo_count:
        what, link = f"{photo_count} photo{'s' if photo_count != 1 else ''} (zip)", zip_url(order)
    elif videos:
        what, link = videos[0]
    else:
        what, link = "download", ""
    return {"1": order.name, "2": f"{order.event.name} ({order.event.institution.name})", "3": what,
            "4": link, "5": order.public_id}


def mark_sent(order, channel: str, message_id: str = "") -> None:
    """Record one channel's delivery as sent, and the order as delivered once
    every channel has gone out."""
    from .models import Delivery, Order

    delivery, _ = Delivery.objects.get_or_create(order=order, channel=channel)
    Delivery.objects.filter(pk=delivery.pk).update(
        status=Delivery.SENT, attempts=delivery.attempts + 1, sent_at=timezone.now(), last_error="",
        provider_message_id=message_id)
    if not order.deliveries.exclude(status__in=[Delivery.SENT, Delivery.DELIVERED]).exists():
        Order.objects.filter(pk=order.pk, status=Order.PAID).update(status=Order.DELIVERED, delivered_at=timezone.now())


def send_pending_deliveries(order) -> None:
    from .models import Delivery

    # An unpaid order only has deliveries staff asked for (OrderAdmin's resends).
    if not order.downloadable:
        return
    for pk in order.deliveries.filter(status=Delivery.PENDING).values_list("pk", flat=True):
        enqueue("orders.send_delivery", pk)


@job("orders.send_delivery")
def send_delivery(delivery_id: int) -> None:
    from .models import Delivery
    from .services import twilio_send_whatsapp

    delivery = Delivery.objects.select_related("order__event__institution").get(pk=delivery_id)
    order = delivery.order
    if delivery.status in (Delivery.SENT, Delivery.DELIVERED) or not order.downloadable:
        return
    try:
        if delivery.channel == Delivery.EMAIL:
            context = email_context(order)
            message = EmailMultiAlternatives(
                subject=email_subject(order),
                body=render_to_string("orders/delivery_email.txt", context),
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=[order.email],
            )
            message.attach_alternative(render_to_string("orders/delivery_email.html", context), "text/html")
            message.send()
            message_id = ""
        else:
            message_id = twilio_send_whatsapp(order.phone, whatsapp_variables(order), whatsapp_body(order))
    except Exception as exc:
        attempts = delivery.attempts + 1
        failed = attempts >= 3
        Delivery.objects.filter(pk=delivery.pk).update(
            attempts=attempts, last_error=str(exc)[:2000], status=Delivery.FAILED if failed else Delivery.PENDING)
        if failed:
            log.error("Delivery %s failed permanently: %s", delivery, exc)
            return
        raise
    mark_sent(order, delivery.channel, message_id)


@job("orders.build_zip")
def build_zip(order_id: str) -> None:
    """Streams originals into an uncompressed zip on disk (JPEGs don't compress), then stores it privately."""
    from .models import Order

    order = Order.objects.select_related("event").get(pk=order_id)
    if order.zip_file:
        send_pending_deliveries(order)
        return
    storage = private_storage()
    rows = (order.items.filter(photo__isnull=False).order_by("photo__sort_order", "pk")
            .values_list("pk", "photo__title", "photo__original"))
    settings.WORK_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(suffix=".zip", dir=settings.WORK_DIR) as tmp:
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as archive:
            for pk, title, name in rows.iterator():
                if not name:
                    continue
                ext = os.path.splitext(name)[1] or ".jpg"
                arcname = f"{slugify(title) or 'photo'}-{pk}{ext}"
                with storage.open(name, "rb") as source, archive.open(arcname, "w", force_zip64=True) as target:
                    shutil.copyfileobj(source, target, 1024 * 1024)
        tmp.flush()
        tmp.seek(0)
        saved = storage.save(f"orders/{order.public_id}.zip", File(tmp))
    Order.objects.filter(pk=order.pk).update(zip_file=saved)
    # The delivery message links straight to this zip, so the sends wait here.
    order.zip_file = saved
    send_pending_deliveries(order)
