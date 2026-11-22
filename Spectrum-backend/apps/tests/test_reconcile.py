import json
from datetime import timedelta
from unittest import mock

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from apps.idcards.models import DuplicateIdCardRequest
from apps.orders.models import Order, Payment
from apps.orders.reconcile import reconcile_recent

from .base import SpectrumTestCase
from .test_idcards import IdCardRequestCase
from .test_orders import sign


def razorpay_says(*payments):
    """Stands in for GET /v1/orders/<id>/payments."""
    def fake(url, **kwargs):
        order_id = url.split("/orders/")[1].split("/")[0]
        return {"items": [{"order_id": order_id, **p} for p in payments if p.get("for", order_id) == order_id]}
    return mock.patch("apps.orders.reconcile._request", side_effect=fake)


def age(model, pk, minutes):
    model.objects.filter(pk=pk).update(created_at=timezone.now() - timedelta(minutes=minutes))


class ReconcileOrderTests(SpectrumTestCase):
    """Paid on Razorpay, but neither the browser nor the webhook told us."""

    def setUp(self):
        super().setUp()
        self.make_catalog()
        self.photos = [self.photo(self.event, f"P{i}", i) for i in range(3)]

    def create(self, **overrides):
        body = {"eventSlug": "annual-day", "photoIds": [], "name": "Asha", "phone": "", "email": "asha@example.com",
                "idempotencyKey": "key-1-aaaaaaaaaaaaaaaa", **overrides}
        ids = iter(f"order_RZP{i}" for i in range(Order.objects.count() + 1, 100))
        with mock.patch("apps.orders.views.razorpay_create_order", side_effect=lambda order: next(ids)):
            return self.client.post("/api/orders/", json.dumps(body), content_type="application/json")

    def test_worker_marks_recent_unpaid_orders_paid_when_razorpay_captured_them(self):
        order = self.create(bundle=True).json()
        age(Order, order["id"], 30)
        with razorpay_says({"id": "pay_1", "status": "captured", "amount": 29900, "method": "upi"}):
            with self.captureOnCommitCallbacks(execute=True):
                self.assertEqual(reconcile_recent(), 1)
        paid = Order.objects.get(pk=order["id"])
        self.assertIn(paid.status, (Order.PAID, Order.DELIVERED))
        self.assertEqual(Payment.objects.get().verified_via, "reconcile")
        # Checked again (or the webhook arriving late): still the one payment.
        with razorpay_says({"id": "pay_1", "status": "captured", "amount": 29900}):
            self.assertEqual(reconcile_recent(), 0)
        self.assertEqual(Payment.objects.count(), 1)

    def test_unpaid_too_new_and_too_old_orders_are_left_alone(self):
        unpaid = self.create(bundle=True).json()
        age(Order, unpaid["id"], 30)
        fresh = self.create(bundle=True, idempotencyKey="key-2-aaaaaaaaaaaaaaaa").json()  # still at Checkout
        old = self.create(bundle=True, idempotencyKey="key-3-aaaaaaaaaaaaaaaa").json()
        age(Order, old["id"], 60 * 24 * 5)
        with razorpay_says({"id": "pay_x", "status": "failed", "amount": 29900, "for": "order_RZP1"},
                           {"id": "pay_y", "status": "captured", "amount": 29900, "for": "order_RZP2"},
                           {"id": "pay_z", "status": "captured", "amount": 29900, "for": "order_RZP3"}) as api:
            self.assertEqual(reconcile_recent(), 0)
        self.assertEqual(api.call_count, 1)  # only the 30-minute-old one was asked about
        statuses = set(Order.objects.filter(pk__in=[unpaid["id"], fresh["id"], old["id"]])
                       .values_list("status", flat=True))
        self.assertEqual(statuses, {Order.CREATED})

    def test_a_failed_first_attempt_then_a_successful_retry_is_caught(self):
        order = self.create(bundle=True).json()
        Order.objects.filter(pk=order["id"]).update(status=Order.FAILED)  # payment.failed webhook
        age(Order, order["id"], 30)
        with razorpay_says({"id": "pay_1", "status": "failed", "amount": 29900},
                           {"id": "pay_2", "status": "captured", "amount": 29900}):
            self.assertEqual(reconcile_recent(), 1)
        self.assertEqual(Payment.objects.get().razorpay_payment_id, "pay_2")

    def test_admin_action_checks_selected_orders(self):
        order = self.create(bundle=True).json()  # brand new: the admin can check it anyway
        self.client.force_login(self.make_staff())
        with razorpay_says({"id": "pay_1", "status": "captured", "amount": 29900}):
            response = self.client.post(reverse("admin:orders_order_changelist"),
                                        {"action": "check_payment", "_selected_action": [order["id"]]}, follow=True)
        self.assertContains(response, "now marked paid")
        self.assertIn(Order.objects.get(pk=order["id"]).status, (Order.PAID, Order.DELIVERED))

    def test_the_worker_checks_once_every_six_hours(self):
        from apps.orders.reconcile import reconcile_if_due

        order = self.create(bundle=True).json()
        age(Order, order["id"], 30)
        clock = [1_000_000.0]
        with razorpay_says() as api, mock.patch("time.time", side_effect=lambda: clock[0]):
            reconcile_if_due()
            self.assertEqual(api.call_count, 1)
            clock[0] += 5 * 3600  # five hours on, e.g. after a worker restart: not yet
            reconcile_if_due()
            self.assertEqual(api.call_count, 1)
            clock[0] += 3600 + 1
            reconcile_if_due()
            self.assertEqual(api.call_count, 2)

    @override_settings(PAYMENTS_MOCK=True)
    def test_nothing_is_asked_in_test_mode(self):
        order = self.create(bundle=True).json()
        age(Order, order["id"], 30)
        with razorpay_says() as api:
            self.assertEqual(reconcile_recent(), 0)
        api.assert_not_called()

    def test_webhook_accepts_a_convenience_fee_but_not_a_short_payment(self):
        order = self.create(bundle=True).json()

        def hook(event_id, amount):
            body = json.dumps({"event": "payment.captured", "payload": {"payment": {"entity": {
                "id": f"pay_{event_id}", "order_id": "order_RZP1", "amount": amount, "method": "card"}}}}).encode()
            self.client.post("/api/webhooks/razorpay/", body, content_type="application/json",
                             HTTP_X_RAZORPAY_SIGNATURE=sign("hooksecret", body), HTTP_X_RAZORPAY_EVENT_ID=event_id)

        hook("short", 29000)
        self.assertEqual(Order.objects.get(pk=order["id"]).status, Order.CREATED)
        hook("fee", 29900 + 708)  # the buyer paid Razorpay's fee on top
        self.assertIn(Order.objects.get(pk=order["id"]).status, (Order.PAID, Order.DELIVERED))


class ReconcileIdCardTests(IdCardRequestCase):
    def test_id_card_requests_are_reconciled_too(self):
        card = self.create().json()
        age(DuplicateIdCardRequest, card["id"], 30)
        row = DuplicateIdCardRequest.objects.get(pk=card["id"])
        with razorpay_says({"id": "pay_7", "status": "captured", "amount": row.amount_paise}):
            self.assertEqual(reconcile_recent(), 1)
        row.refresh_from_db()
        self.assertEqual((row.status, row.razorpay_payment_id, row.paid_via), ("paid", "pay_7", "reconcile"))
