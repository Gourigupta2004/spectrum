import json

from apps.content.models import Enquiry, HomePage, Stat

from .base import SpectrumTestCase


class PublicApiTests(SpectrumTestCase):
    def setUp(self):
        super().setUp()
        self.make_catalog()
        self.photo(self.event, "One", 0)
        self.photo(self.event, "Two", 1)

    def test_event_detail_shape(self):
        data = self.client.get("/api/events/annual-day/").json()
        self.assertEqual(data["event"]["photos"], 2)
        self.assertEqual(data["event"]["institutionId"], "dps")
        self.assertEqual(data["event"]["bundleSavings"], 0)
        self.assertEqual([p["title"] for p in data["photos"]], ["One", "Two"])
        self.assertIn("preview.webp", data["photos"][0]["image"])
        self.assertIn("Annual Day", data["seo"]["title"])

    def test_cache_is_invalidated_on_save(self):
        self.assertEqual(self.client.get("/api/pages/home/").json()["stats"], [])
        Stat.objects.create(value=5, label="Events")
        self.assertEqual(len(self.client.get("/api/pages/home/").json()["stats"]), 1)
        page = HomePage.load()
        page.hero_title = "New [title]"
        page.save()
        self.assertEqual(self.client.get("/api/pages/home/").json()["copy"]["heroTitle"], "New [title]")

    def test_institution_routing_fields(self):
        institutions = {i["id"]: i for i in self.client.get("/api/events/").json()["institutions"]}
        self.assertEqual(institutions["dps"]["eventCount"], 1)
        self.assertEqual(institutions["dps"]["firstEventSlug"], "annual-day")

    def test_footer_comes_from_site_settings(self):
        from apps.content.models import SiteSettings

        copy = self.client.get("/api/site/").json()["copy"]
        self.assertEqual(copy["footerTagline"], "Imagination That Works")
        self.assertEqual(copy["footerEmail"], "spectrum.support2026@gmail.com")
        self.assertEqual(copy["footerCopyright"], "© {year} Spectrum. All rights reserved.")
        self.assertEqual(copy["footerInstagramUrl"], "")
        site = SiteSettings.load()
        site.footer_instagram_url = "https://instagram.com/spectrum"
        site.footer_phone = "+91 98765 43210"
        site.save()
        copy = self.client.get("/api/site/").json()["copy"]
        self.assertEqual(copy["footerInstagramUrl"], "https://instagram.com/spectrum")
        self.assertEqual(copy["footerPhone"], "+91 98765 43210")

    def test_cors_header(self):
        response = self.client.get("/api/site/", HTTP_ORIGIN="http://localhost:8080")
        self.assertEqual(response["Access-Control-Allow-Origin"], "http://localhost:8080")
        response = self.client.get("/api/site/", HTTP_ORIGIN="https://evil.example")
        self.assertFalse(response.has_header("Access-Control-Allow-Origin"))

    def test_contact_validation_and_create(self):
        bad = self.client.post("/api/contact/", json.dumps({"name": "A"}), content_type="application/json")
        self.assertEqual(bad.status_code, 400)
        good = self.client.post("/api/contact/", json.dumps({
            "name": "Asha", "email": "asha@example.com", "service": "Other", "serviceOther": "Drone"}),
            content_type="application/json")
        self.assertEqual(good.status_code, 201)
        self.assertEqual(Enquiry.objects.get().service, "Other: Drone")


class EventOrderAndRecentTests(SpectrumTestCase):
    """The All Events page: newest first, and Recent on its own for the last two months."""

    def setUp(self):
        super().setUp()
        self.make_catalog()

    def test_newest_first_and_recent_by_date(self):
        import datetime

        from django.utils import timezone

        from apps.catalog.models import Event

        today = timezone.localdate()
        Event.objects.filter(pk=self.event.pk).update(date=today - datetime.timedelta(days=200), sort_order=0,
                                                      is_recent=False)
        Event.objects.filter(pk=self.other_event.pk).update(date=today - datetime.timedelta(days=10), sort_order=9)
        Event.objects.create(slug="undated", name="Undated", institution=self.institution)
        Event.objects.create(slug="flagged", name="Flagged", institution=self.other, sort_order=0,
                             date=today - datetime.timedelta(days=400), is_recent=True)
        events = self.client.get("/api/events/").json()["events"]
        self.assertEqual([e["slug"] for e in events], ["founders", "annual-day", "flagged", "undated"],
                         "newest date first, whatever the admin order; undated last")
        tags = {e["slug"]: e["tags"] for e in events}
        self.assertIn("recent", tags["founders"], "dated within two months: Recent on its own")
        self.assertNotIn("recent", tags["annual-day"])
        self.assertIn("recent", tags["flagged"], "the tick box still tags older events")

    def test_months_before(self):
        import datetime

        from apps.catalog.models import months_before

        self.assertEqual(months_before(datetime.date(2026, 10, 13), 2), datetime.date(2026, 8, 13))
        self.assertEqual(months_before(datetime.date(2026, 12, 31), 2), datetime.date(2026, 10, 31))
        self.assertEqual(months_before(datetime.date(2026, 4, 30), 2), datetime.date(2026, 2, 28))
        self.assertEqual(months_before(datetime.date(2026, 1, 15), 2), datetime.date(2025, 11, 15))


class PortalCopyTests(SpectrumTestCase):
    def test_approval_guidelines_are_their_own_section_in_the_admin_and_reach_the_portal(self):
        from apps.content.models import PortalPage

        self.client.force_login(self.make_staff())
        page = self.client.get("/admin/content/portalpage/", follow=True).content.decode()
        self.assertIn("Approval guidelines popup", page)
        for field in ("title", "intro", "points", "outro", "prompt", "link", "dismiss"):
            self.assertIn(f'name="approval_guidelines_{field}"', page)
        self.client.get("/api/pages/portal/")  # cached now
        copy = PortalPage.load()
        copy.approval_guidelines_title = "Before You Approve"
        copy.approval_guidelines_points = "Check the photo.\nCheck the title."
        copy.save()
        data = self.client.get("/api/pages/portal/").json()["copy"]
        self.assertEqual((data["approvalGuidelinesTitle"], data["approvalGuidelinesPoints"]),
                         ("Before You Approve", "Check the photo.\nCheck the title."))
        # The title guidelines are untouched.
        self.assertEqual(data["guidelinesTitle"], "Title Guidelines")


class HelpGuideTests(SpectrumTestCase):
    """The Help page is read from the user guide's PDF, uploaded in the admin."""

    @staticmethod
    def guide_pdf(steps=("Open the website", "Sign in")) -> bytes:
        """A small guide in the real one's layout: a page per step, with its screenshot."""
        import io

        from PIL import Image, ImageDraw, ImageFont

        font = ImageFont.load_default(size=20)

        def text_page(lines):
            page = Image.new("RGB", (1240, 900), "white")
            draw = ImageDraw.Draw(page)
            for i, line in enumerate(lines):
                draw.text((60, 60 + 40 * i), line, fill="black", font=font)
            return page

        # Pillow writes pictures, not text, so the wording goes in through pypdf's own writer.
        from pypdf import PdfWriter
        from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

        writer = PdfWriter()
        font_object = writer._add_object(DictionaryObject({
            NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica")}))

        def add(lines, shot=False):
            if shot:
                picture = io.BytesIO()
                Image.new("RGB", (1240, 900), "navy").save(picture, "PDF")
                page = writer.append(picture) or writer.pages[-1]
            else:
                page = writer.add_blank_page(1240, 900)
            page = writer.pages[-1]
            body = "BT /F1 18 Tf 60 840 Td 24 TL " + " ".join(
                "(%s) Tj T*" % line.replace("(", "\\(").replace(")", "\\)") for line in lines) + " ET"
            stream = DecodedStreamObject()
            stream.set_data(body.encode("latin-1"))
            resources = page.get("/Resources") or DictionaryObject()
            resources[NameObject("/Font")] = DictionaryObject({NameObject("/F1"): font_object})
            page[NameObject("/Resources")] = resources
            from pypdf.generic import ArrayObject
            existing = page.get("/Contents")
            new = writer._add_object(stream)
            page[NameObject("/Contents")] = ArrayObject(
                ([existing] if existing is not None and not isinstance(existing, ArrayObject) else list(existing or []))
                + [new])

        add(["GUIDE", "A short guide", "Keep it safe"])
        add(["GUIDE", "PART A", "LOGGING IN", "Steps 01-%02d" % len(steps), "Sign in to the portal."]
            + ["%02d %s" % (i, title) for i, title in enumerate(steps, 1)])
        for i, title in enumerate(steps, 1):
            add(["GUIDE", "PART A - LOGGING IN", "STEP %02d | %s" % (i, title), "- placeholder",
                 "IMPORTANT - placeholder"], shot=True)
        out = io.BytesIO()
        writer.write(out)
        return out.getvalue()

    def upload(self, data: bytes, name="guide.pdf"):
        from django.core.files.uploadedfile import SimpleUploadedFile

        self.client.get("/admin/content/helpguide/", follow=True)  # opening the page creates its row
        return self.client.post("/admin/content/helpguide/1/change/",
                                {"pdf": SimpleUploadedFile(name, data, "application/pdf")}, follow=True)

    def setUp(self):
        super().setUp()
        self.client.force_login(self.make_staff())

    def test_no_guide_until_a_pdf_is_uploaded(self):
        self.assertEqual(self.client.get("/api/pages/help/").json(), {"guide": None, "pdf": ""})
        self.assertContains(self.client.get("/admin/content/helpguide/", follow=True), "No PDF uploaded yet")

    def test_an_uploaded_pdf_becomes_the_help_page_and_a_new_one_replaces_it(self):
        response = self.upload(self.guide_pdf())
        self.assertContains(response, "1 parts, 2 steps")
        page = self.client.get("/admin/content/helpguide/1/change/")  # the page's own summary
        self.assertContains(page, "1 parts, 2 steps, read from")
        self.assertContains(page, "Part A — LOGGING IN (Steps 01-02, 2 steps)")
        data = self.client.get("/api/pages/help/").json()
        part = data["guide"]["parts"][0]
        self.assertEqual((part["letter"], part["title"], part["range"]), ("A", "LOGGING IN", "Steps 01-02"))
        self.assertEqual([(s["number"], s["title"], s["listed"]) for s in part["steps"]],
                         [("01", "Open the website", "Open the website"), ("02", "Sign in", "Sign in")])
        self.assertIn("/help/", part["steps"][0]["image"])
        self.assertTrue(data["pdf"].endswith(".pdf"))
        first_image = part["steps"][0]["image"]

        self.upload(self.guide_pdf(("Open the website", "Sign in", "Choose a class")), "guide-v2.pdf")
        data = self.client.get("/api/pages/help/").json()
        steps = data["guide"]["parts"][0]["steps"]
        self.assertEqual([s["title"] for s in steps], ["Open the website", "Sign in", "Choose a class"])
        self.assertNotEqual(steps[0]["image"], first_image)

    def test_a_file_that_is_not_a_guide_changes_nothing(self):
        self.upload(self.guide_pdf())
        before = self.client.get("/api/pages/help/").json()
        self.assertContains(self.upload(b"not a pdf at all"), "could not be read as a PDF")
        import io

        from PIL import Image

        picture = io.BytesIO()
        Image.new("RGB", (600, 400), "white").save(picture, "PDF")
        self.assertContains(self.upload(picture.getvalue()), "No steps were found")
        self.assertEqual(self.client.get("/api/pages/help/").json(), before)
