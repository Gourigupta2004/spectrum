import json

from django.core.files.base import ContentFile
from django.test import Client
from django.urls import reverse

from apps.catalog.models import Institution

from .base import SpectrumTestCase, jpeg_bytes


class ParentAccessTests(SpectrumTestCase):
    """An institution's galleries, sharp covers and orders need its parents' login."""

    def setUp(self):
        super().setUp()
        self.make_catalog()
        self.photo(self.event, "One", 0)
        self.institution.parent_username = "dps-parents"
        self.institution.set_parent_password("sunflower-26")
        self.institution.save()
        self.public = Client()  # no pass at all

    def verify(self, username="dps-parents", password="sunflower-26", institution="dps"):
        body = {"institution": institution, "username": username, "password": password}
        return self.public.post("/api/parents/verify/", json.dumps(body), content_type="application/json")

    def test_gallery_needs_a_pass_and_names_the_institution(self):
        response = self.public.get("/api/events/annual-day/")
        self.assertEqual(response.status_code, 401)
        data = response.json()
        self.assertEqual(data["code"], "parent-access")
        self.assertEqual(data["institution"], {"id": "dps", "name": "Delhi Public School", "city": "New Delhi",
                                               "parentAccess": True})
        self.assertNotIn("preview", response.content.decode())

    def test_unknown_event_is_still_a_404(self):
        self.assertEqual(self.public.get("/api/events/nope/").status_code, 404)

    def test_a_pass_opens_only_its_own_institution(self):
        token = self.verify().json()["token"]
        auth = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
        response = self.public.get("/api/events/annual-day/", **auth)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertEqual(len(response.json()["photos"]), 1)
        self.assertEqual(self.public.get("/api/events/founders/", **auth).status_code, 401)
        self.assertEqual(self.public.get("/api/events/annual-day/", HTTP_AUTHORIZATION="Bearer junk").status_code,
                         401)

    def test_verify_checks_the_login(self):
        self.assertEqual(self.verify(password="wrong").json()["code"], "wrong-login")
        self.assertEqual(self.verify(username="someone").status_code, 401)
        ok = self.verify(username=" DPS-Parents ")  # case and spaces don't matter
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.json()["institution"], {"id": "dps", "name": "Delhi Public School"})
        # The other school's login was never set: nobody gets in there.
        response = self.verify(institution="doon")
        self.assertEqual((response.status_code, response.json()["code"]), (403, "not-set-up"))
        self.assertEqual(self.verify(institution="nowhere").status_code, 404)

    def test_verify_is_rate_limited(self):
        for _ in range(10):
            self.verify(password="wrong")
        self.assertEqual(self.verify().status_code, 429)

    def test_new_password_and_sign_out_end_every_pass(self):
        auth = {"HTTP_AUTHORIZATION": f"Bearer {self.verify().json()['token']}"}
        self.institution.set_parent_password("tulip-2027")
        self.institution.save()
        self.assertEqual(self.public.get("/api/events/annual-day/", **auth).status_code, 401)

        auth = {"HTTP_AUTHORIZATION": f"Bearer {self.verify(password='tulip-2027').json()['token']}"}
        self.assertEqual(self.public.get("/api/events/annual-day/", **auth).status_code, 200)
        self.client.force_login(self.make_staff())
        self.client.post(reverse("admin:catalog_institution_changelist"),
                         {"action": "sign_out_parents", "_selected_action": [self.institution.pk]})
        self.assertEqual(self.public.get("/api/events/annual-day/", **auth).status_code, 401)

    def test_orders_need_a_pass(self):
        body = {"eventSlug": "annual-day", "bundle": True, "name": "Asha", "email": "asha@example.com"}
        response = self.public.post("/api/orders/", json.dumps(body), content_type="application/json")
        self.assertEqual(response.status_code, 401)

    def test_lists_show_blurred_covers_and_verified_parents_get_sharp_ones(self):
        self.event.original.save("cover.jpg", ContentFile(jpeg_bytes(800, 600)), save=False)
        with self.captureOnCommitCallbacks(execute=True):
            self.event.save()
        self.event.refresh_from_db()
        self.assertTrue(self.event.blurred.name.endswith("-blurred.webp"))

        for path in ("/api/events/", "/api/pages/home/"):
            events = {e["slug"]: e for e in self.public.get(path).json()["events"]}
            self.assertIn("-blurred.webp", events["annual-day"]["image"], path)
        institutions = {i["id"]: i for i in self.public.get("/api/events/").json()["institutions"]}
        self.assertEqual((institutions["dps"]["parentAccess"], institutions["doon"]["parentAccess"]), (True, False))

        self.assertEqual(self.public.get("/api/parents/dps/covers/").status_code, 401)
        auth = {"HTTP_AUTHORIZATION": f"Bearer {self.verify().json()['token']}"}
        covers = self.public.get("/api/parents/dps/covers/", **auth).json()["covers"]
        self.assertEqual(len(covers), 1)
        self.assertIn("-web.webp", covers[0]["image"])
        detail = self.public.get("/api/events/annual-day/", **auth).json()
        self.assertIn("-web.webp", detail["event"]["image"])

    def test_blurred_cover_is_actually_blurred(self):
        from PIL import Image, ImageDraw, ImageStat

        from apps.core.jobs import blurred

        sharp = Image.new("RGB", (640, 480), "white")
        ImageDraw.Draw(sharp).rectangle((0, 0, 320, 480), fill="black")  # a hard edge
        soft = blurred(sharp)
        edge = (300, 0, 340, 480)
        self.assertLess(ImageStat.Stat(soft.crop(edge)).stddev[0], ImageStat.Stat(sharp.crop(edge)).stddev[0])


class ParentAccessAdminTests(SpectrumTestCase):
    def setUp(self):
        super().setUp()
        self.make_catalog()

    def form(self, **data):
        from apps.catalog.forms import InstitutionForm

        base = {"slug": "dps", "name": "Delhi Public School", "kind": self.institution.kind_id, "sort_order": 0,
                "is_published": "on"}
        return InstitutionForm(data={**base, **data}, instance=Institution.objects.get(pk=self.institution.pk))

    def test_password_is_set_readable_and_needs_a_username(self):
        self.assertFalse(self.form(parent_password_new="sunflower").is_valid())
        self.assertFalse(self.form(parent_username="dps-parents").is_valid())
        self.assertFalse(self.form(parent_username="dps-parents", parent_password_new="abc").is_valid())
        form = self.form(parent_username="dps-parents", parent_password_new="sunflower")
        self.assertTrue(form.is_valid(), form.errors)
        row = form.save()
        self.assertTrue(row.check_parent_login("dps-parents", "sunflower"))
        self.assertEqual(self.form().fields["parent_password_new"].initial, "sunflower")

    def test_clearing_the_username_ends_parent_access(self):
        self.form(parent_username="dps-parents", parent_password_new="sunflower").save()
        version = Institution.objects.get(pk=self.institution.pk).parent_token_version
        row = self.form(parent_username="", parent_password_new="sunflower").save()
        self.assertFalse(row.has_parent_login)
        self.assertGreater(row.parent_token_version, version)
