import hashlib
import json
import logging
import os

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import FileResponse, HttpResponse, HttpResponseRedirect
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from apps.catalog.models import Event, EventPhoto, EventVideo
from apps.catalog.parent_access import require_pass
from apps.content.models import GalleryPage, checkout_charges
from apps.core.http import ApiError, api, rate_limit, text
from apps.core.models import ImageStatus
from spectrum.storages import private_storage

from .models import Delivery, Order, OrderItem, WebhookEvent
from .services import (
    ProviderError, mark_paid, normalise_phone, razorpay_create_order, verify_checkout_signature,
    verify_twilio_signature, verify_webhook_signature,
)

log = logging.getLogger(__name__)
PAID_STATES = (Order.PAID, Order.DELIVERED)


def downloads_base(order: Order) -> str:
    return f"{settings.API_URL}/api/downloads/{order.download_token}"


def zip_url(order: Order) -> str:
    return f"{downloads_base(order)}/zip/"


def video_links(order) -> list[tuple[str, str]]:
    """(title, one-time url) for every purchased video."""
    items = order.items.filter(video__isnull=False).select_related("video").order_by("video__sort_order", "pk")
    return [(item.video.title or "Event video", f"{downloads_base(order)}/photos/{item.pk}/") for item in items]


def order_payload(order: Order) -> dict:
    paid = order.status in PAID_STATES
    return {
        "id": str(order.pk),
        "publicId": order.public_id,
        "status": order.status,
        "amount": order.amount,
        "amountPaise": order.amount_paise,
        "subtotal": order.subtotal_paise // 100,
        "gst": order.gst_paise // 100,
        "serviceCharge": order.service_charge_paise // 100,
        "currency": order.currency,
        "deliverVia": "whatsapp" if order.deliver_whatsapp else "email",
        "mock": settings.PAYMENTS_MOCK,
        "razorpay": {"keyId": settings.RAZORPAY_KEY_ID, "orderId": order.razorpay_order_id}
        if order.razorpay_order_id else None,
        "prefill": {"name": order.name, "email": order.email, "contact": order.phone},
        "paid": paid,
    }


@api(methods=("POST",))
def create_order(request):
    rate_limit(request, "orders", limit=20, window=600)
    data = request.json
    raw_ids = data.get("photoIds") or []
    raw_video_ids = data.get("videoIds") or []
    if not isinstance(raw_ids, list) or not isinstance(raw_video_ids, list):
        raise ApiError("photoIds and videoIds must be lists.")
    client_key = text(data, "idempotencyKey", 64)
    idempotency_key = None
    if len(client_key) >= 16:
        # Bound to the basket and contact, so a guessed key never returns someone else's order.
        basket = "|".join([client_key, text(data, "eventSlug", 120), str(bool(data.get("bundle"))),
                           ",".join(sorted(str(x) for x in raw_ids)),
                           ",".join(sorted(str(x) for x in raw_video_ids)),
                           text(data, "phone", 30), text(data, "email", 254)])
        idempotency_key = hashlib.sha256(basket.encode()).hexdigest()
        existing = Order.objects.filter(idempotency_key=idempotency_key).first()
        if existing:
            return order_payload(existing)

    event = (Event.objects.select_related("institution")
             .filter(slug=text(data, "eventSlug", 120), is_published=True).first())
    if event is None:
        raise ApiError("Event not found", status=404)
    # Buying delivers the originals: only parents verified for the institution may.
    require_pass(request, event.institution)
    if event.not_for_sale:
        raise ApiError(GalleryPage.load().not_for_sale_message, status=403)
    name = text(data, "name", 120, required=True)
    email = text(data, "email", 254)
    # Delivery goes wherever the buyer filled something in: WhatsApp, email, or both.
    raw_phone = text(data, "phone", 30)
    phone = normalise_phone(raw_phone)
    if raw_phone and not phone:
        raise ApiError("Please enter a valid WhatsApp number.", field="phone")
    if email:
        try:
            validate_email(email)
        except ValidationError:
            raise ApiError("Please check the email address.", field="email")
    if not phone and not email:
        raise ApiError("Add a WhatsApp number or email address.", field="phone")

    photos = EventPhoto.objects.filter(event=event, image_status=ImageStatus.READY)
    requested_videos = {int(x) for x in raw_video_ids[:200] if str(x).isdigit()}
    video_ids = list(EventVideo.objects.filter(event=event, pk__in=requested_videos)
                     .exclude(video="").values_list("pk", flat=True))
    bundle = bool(data.get("bundle"))
    if bundle:
        if not photos.exists():
            raise ApiError("This album has no photos yet.")
        photo_ids, subtotal = [], event.bundle_price
    else:
        requested = {int(x) for x in raw_ids[:2000] if str(x).isdigit()}
        photo_ids = list(photos.filter(pk__in=requested).values_list("pk", flat=True))
        if not photo_ids and not video_ids:
            raise ApiError("Select at least one photo or video.")
        subtotal = len(photo_ids) * event.price_per_photo
    subtotal += len(video_ids) * event.price_per_video
    if subtotal <= 0:
        raise ApiError("This order has no amount to pay.")
    # GST and the service charge go on top of the admin's prices; Razorpay takes the lot.
    gst, service_charge = checkout_charges(subtotal)

    try:
        with transaction.atomic():
            order = Order.objects.create(
                event=event, kind=Order.BUNDLE if bundle else Order.PHOTOS, name=name, email=email, phone=phone,
                deliver_whatsapp=bool(phone), deliver_email=bool(email),
                amount_paise=(subtotal + gst + service_charge) * 100, subtotal_paise=subtotal * 100,
                gst_paise=gst * 100, service_charge_paise=service_charge * 100, idempotency_key=idempotency_key,
            )
            OrderItem.objects.bulk_create(
                [OrderItem(order=order, photo_id=pk, unit_price_paise=event.price_per_photo * 100)
                 for pk in photo_ids]
                + [OrderItem(order=order, video_id=pk, unit_price_paise=event.price_per_video * 100)
                   for pk in video_ids],
                batch_size=500,
            )
    except IntegrityError:
        existing = Order.objects.filter(idempotency_key=idempotency_key).first()
        if existing:
            return order_payload(existing)
        raise

    if not settings.PAYMENTS_MOCK:
        try:
            order.razorpay_order_id = razorpay_create_order(order)
        except ProviderError as exc:
            log.error("Razorpay order failed for %s: %s", order, exc)
            order.status = Order.FAILED
            order.save(update_fields=["status"])
            raise ApiError("Payment could not be started. Please try again.", status=502)
        order.save(update_fields=["razorpay_order_id"])
    return order_payload(order)


def _order(order_id) -> Order:
    order = Order.objects.filter(pk=order_id).first()
    if order is None:
        raise ApiError("Order not found", status=404)
    return order


@api(methods=("POST",))
def verify_order(request, order_id):
    order = _order(order_id)
    data = request.json
    if settings.PAYMENTS_MOCK:
        if not data.get("mock"):
            raise ApiError("Payments are in test mode.")
        order = mark_paid(order.pk, f"mock_{order.public_id}", via="mock")
        return order_payload(order)
    payment_id = text(data, "razorpayPaymentId", 40)
    signature = text(data, "razorpaySignature", 128)
    if text(data, "razorpayOrderId", 40) != order.razorpay_order_id or not verify_checkout_signature(
        order.razorpay_order_id or "", payment_id, signature
    ):
        raise ApiError("Payment could not be verified.", status=400)
    try:
        order = mark_paid(order.pk, payment_id, via="client")
    except ProviderError as exc:
        log.error("%s", exc)
        raise ApiError("Payment could not be verified.", status=400)
    return order_payload(order)


@api()
def order_status(request, order_id):
    return order_payload(_order(order_id))


@csrf_exempt
@require_POST
def razorpay_webhook(request):
    body = request.body
    if not verify_webhook_signature(body, request.headers.get("X-Razorpay-Signature", "")):
        return HttpResponse(status=400)
    try:
        data = json.loads(body)
    except ValueError:
        return HttpResponse(status=400)
    event_type = data.get("event", "")
    event_id = request.headers.get("X-Razorpay-Event-Id") or hashlib.sha256(body).hexdigest()[:64]
    payment = ((data.get("payload") or {}).get("payment") or {}).get("entity") or {}
    try:
        # One transaction: if handling fails, the dedupe row rolls back too and
        # Razorpay's retry is processed instead of being ignored.
        with transaction.atomic():
            WebhookEvent.objects.create(provider="razorpay", event_id=event_id, event_type=event_type)
            order = Order.objects.filter(razorpay_order_id=payment.get("order_id")).first() if payment else None
            if order is not None and event_type in ("payment.captured", "order.paid"):
                try:
                    mark_paid(order.pk, payment["id"], via="webhook",
                              amount_paise=int(payment.get("amount") or 0), method=payment.get("method", ""))
                except ProviderError as exc:
                    log.error("Webhook for %s rejected: %s", order, exc)
            elif order is not None and event_type == "payment.failed":
                Order.objects.filter(pk=order.pk, status=Order.CREATED).update(status=Order.FAILED)
            elif order is None and payment:
                # Not a photo order: perhaps an ID card request, paid the same way.
                from apps.idcards.services import handle_razorpay_event

                try:
                    handle_razorpay_event(event_type, payment)
                except ProviderError as exc:
                    log.error("Webhook for ID card request rejected: %s", exc)
    except IntegrityError:
        return HttpResponse(status=200)  # already handled
    return HttpResponse(status=200)


TWILIO_STATUS = {"delivered": Delivery.DELIVERED, "read": Delivery.DELIVERED, "failed": Delivery.FAILED,
                 "undelivered": Delivery.FAILED}


@csrf_exempt
@require_POST
def twilio_webhook(request):
    params = {key: request.POST.get(key) for key in request.POST}
    url = f"{settings.API_URL}{request.get_full_path()}"
    if not verify_twilio_signature(url, params, request.headers.get("X-Twilio-Signature", "")):
        return HttpResponse(status=403)
    status = TWILIO_STATUS.get(params.get("MessageStatus", ""))
    sid = params.get("MessageSid", "")
    if status and sid:
        updates = {"status": status}
        if status == Delivery.FAILED:
            updates["last_error"] = f"Twilio error {params.get('ErrorCode', '')}"
        Delivery.objects.filter(provider_message_id=sid).update(**updates)
    return HttpResponse(status=204)


def _paid_order(token: str) -> Order:
    """The order behind a download link: paid, or released by hand without payment."""
    order = (Order.objects.select_related("event__institution")
             .filter(Q(status__in=PAID_STATES) | Q(released_at__isnull=False), download_token=token).first())
    if order is None:
        raise ApiError("This download link is not valid.", status=404)
    return order


def _serve_private(name: str, filename: str):
    storage = private_storage()
    if hasattr(storage, "bucket_name"):
        url = storage.url(name, parameters={"ResponseContentDisposition": f'attachment; filename="{filename}"'},
                          expire=settings.DOWNLOAD_URL_EXPIRE)
        return HttpResponseRedirect(url)
    if settings.PRIVATE_ACCEL_PREFIX:
        # nginx streams the file itself; the Django thread is freed immediately.
        response = HttpResponse()
        response["X-Accel-Redirect"] = f"{settings.PRIVATE_ACCEL_PREFIX}{name}"
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        response["Content-Type"] = ""
        return response
    return FileResponse(storage.open(name, "rb"), as_attachment=True, filename=filename)


SUPPORT_EMAIL = "support@spectrum.in"


def _page(request, heading: str, body: str, *, status: int = 200, order=None, title: str = "", size: str = "",
          button: bool = False):
    """The small page every download link opens. Only its button (a POST)
    takes the download: email scanners and chat link previews open links on
    their own, and must never use up a one-time link."""
    from django.shortcuts import render

    return render(request, "orders/download_page.html", {
        "heading": heading, "body": body, "order": order, "title": title, "size": size, "button": button,
        "support_email": SUPPORT_EMAIL,
    }, status=status)


def _human_size(name: str) -> str:
    try:
        size = private_storage().size(name)
    except Exception:  # a missing file or a storage hiccup: the page still works
        return ""
    for unit in ("bytes", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit in ("bytes", "KB") else f"{size:.1f} {unit}"
        size /= 1024
    return ""


def _one_time(request, order, *, claim, used: bool, title: str, source: str, filename: str):
    """GET shows the page with a Download button; POST claims the link (once,
    atomically) and hands over the file."""
    if request.method == "POST":
        if not claim():
            return _used_page(request, order)
        return _serve_private(source, filename)
    if used:
        return _used_page(request, order)
    return _page(request, "Your download is ready",
                 "This link works once. Press Download when you're ready, and keep this page open until the "
                 "file has finished saving.", order=order, title=title, size=_human_size(source), button=True)


def _used_page(request, order):
    return _page(request, "This link has already been used",
                 f"Each download link works once. If your download didn't finish, write to {SUPPORT_EMAIL} with "
                 f"order {order.public_id} and we'll send you a new link.", status=410, order=order)


@csrf_exempt  # the link's own token is the credential; there is no session to forge
def download_photo(request, token, item_id):
    try:
        order = _paid_order(token)
    except ApiError:
        return _page(request, "This download link is not valid", "Please check the link in your message.", status=404)
    item = (order.items.select_related("photo", "video")
            .only("pk", "video_used_at", "photo__title", "photo__original", "video__title", "video__video")
            .filter(pk=item_id).first())
    if item is None:
        return _page(request, "This download link is not valid", "Please check the link in your message.", status=404)
    source = item.video.video if item.video_id else item.photo.original
    if not source:
        return _page(request, "This file isn't available", f"Please write to {SUPPORT_EMAIL} with order "
                     f"{order.public_id}.", status=404, order=order)
    ext = os.path.splitext(source.name)[1] or (".mp4" if item.video_id else ".jpg")
    filename = f"{slugify(item.media.title) or ('video' if item.video_id else 'photo')}-{item.pk}{ext}"
    if not item.video_id:  # single photos aren't one-time links
        return _serve_private(source.name, filename)

    def claim():
        return order.items.filter(pk=item.pk, video_used_at__isnull=True).update(video_used_at=timezone.now())

    return _one_time(request, order, claim=claim, used=item.video_used_at is not None,
                     title=item.video.title or "Event video", source=source.name, filename=filename)


@csrf_exempt
def download_zip(request, token):
    try:
        order = _paid_order(token)
    except ApiError:
        return _page(request, "This download link is not valid", "Please check the link in your message.", status=404)
    if not order.zip_file:
        return _page(request, "Your photos are still being prepared",
                     "Please open this link again in a few minutes.", status=404, order=order)

    def claim():
        return Order.objects.filter(pk=order.pk, zip_used_at__isnull=True).update(zip_used_at=timezone.now())

    count = order.items.filter(photo__isnull=False).count()
    return _one_time(request, order, claim=claim, used=order.zip_used_at is not None,
                     title=f"{count} photo{'s' if count != 1 else ''} from {order.event.name}",
                     source=order.zip_file.name, filename=f"{slugify(order.event.name)}-{order.public_id}.zip")
