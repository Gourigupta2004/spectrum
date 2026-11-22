import json
from datetime import timedelta

from django.core import mail
from django.core.files.base import ContentFile
from django.urls import reverse
from django.utils import timezone

from apps.core.models import Snapshot, Task
from apps.portal.models import CaptionItem, SchoolClass, Student, class_edit_hours
from apps.portal.snapshots import email_snapshots

from .base import SpectrumTestCase, jpeg_bytes
from . import test_portal  # the module, not its classes: importing those would run their tests here too

TEACHER = {"actionBy": "S. Rao", "actionByPhone": "98765 00000", "actionByEmail": "S.Rao@School.in"}


class SnapshotCase(SpectrumTestCase):
    login = test_portal.PortalTests.login
    api = test_portal.PortalTests.api

    def setUp(self):
        super().setUp()
        self.make_catalog()
        test_portal.give_portal_login(self.institution, "dps-newdelhi", "demo")
        self.token = self.login("dps-newdelhi", "demo")["access"]

    def caption(self, status, caption="", title="Lamp lighting"):
        item = CaptionItem(event=self.event, moment_title=title, source_name=f"{title}.jpg", caption=caption,
                           status=status, requested=status)
        item.original.save("c.jpg", ContentFile(jpeg_bytes(320, 240)), save=False)
        with self.captureOnCommitCallbacks(execute=True):
            item.save()
        return item

    def resolve(self, item, data):
        with self.captureOnCommitCallbacks(execute=True):
            return self.api("post", f"/api/portal/captions/{item.pk}/resolve/", data)


class ClassPhotographSnapshotTests(SnapshotCase):
    def test_email_is_required_to_submit_a_title(self):
        item = self.caption("needs-caption")
        response = self.resolve(item, {"text": "Chief guest", "actionBy": "S. Rao", "actionByPhone": "9876500000"})
        self.assertEqual((response.status_code, response.json()["field"]), (400, "actionByEmail"))
        bad = self.resolve(item, {"text": "Chief guest", **TEACHER, "actionByEmail": "not-an-email"})
        self.assertEqual(bad.status_code, 400)
        self.assertFalse(Snapshot.objects.exists())

    def test_submitting_a_title_takes_a_snapshot_with_its_pdf(self):
        item = self.caption("needs-caption")
        self.resolve(item, {"text": "Chief guest lights the lamp", **TEACHER})
        snapshot = Snapshot.objects.get()
        self.assertEqual((snapshot.kind, snapshot.action), (Snapshot.CLASS_PHOTOGRAPH, "Title submitted"))
        self.assertEqual((snapshot.name, snapshot.phone, snapshot.email),
                         ("S. Rao", "98765 00000", "s.rao@school.in"))
        self.assertEqual((snapshot.portal_login, snapshot.ip_address), ("dps-newdelhi", "127.0.0.1"))
        self.assertEqual(snapshot.institution_name, "Delhi Public School")
        self.assertEqual(snapshot.content["title"], "Chief guest lights the lamp")
        self.assertEqual(snapshot.content["fileName"], "Lamp lighting.jpg")
        self.assertIn("Annual Day", snapshot.subject)
        self.assertTrue(snapshot.reference.startswith("SN-"))
        # The PDF is made straight away and fingerprinted.
        self.assertTrue(snapshot.pdf.name.endswith(f"{snapshot.reference}.pdf"))
        from apps.portal.snapshots import render_pages

        with self.assertNoLogs("apps.portal.snapshots", "WARNING"):  # the photo is on the page
            render_pages(snapshot)
        with snapshot.pdf.open("rb") as handle:
            data = handle.read()
        self.assertTrue(data.startswith(b"%PDF"))
        import hashlib

        self.assertEqual(hashlib.sha256(data).hexdigest(), snapshot.pdf_sha256)
        item.refresh_from_db()
        self.assertEqual(item.action_by_email, "s.rao@school.in")
        # The email waits a few minutes to gather the teacher's other submissions.
        self.assertTrue(Task.objects.filter(name="portal.email_snapshots", args=["s.rao@school.in"]).exists())
        self.assertEqual(len(mail.outbox), 0)

    def test_approving_records_both_the_wording_sent_and_the_wording_approved(self):
        item = self.caption("needs-approval", caption="Chief guest light lamp")
        self.resolve(item, {"status": "approved", "text": "The chief guest lights the lamp", **TEACHER})
        content = Snapshot.objects.get().content
        self.assertEqual(content["status"], "Approved")
        self.assertEqual(content["title"], "The chief guest lights the lamp")
        self.assertEqual(content["sentForApproval"], "Chief guest light lamp")

    def test_one_email_carries_every_record_not_yet_sent(self):
        first, second = self.caption("needs-caption", title="One"), self.caption("needs-caption", title="Two")
        self.resolve(first, {"text": "First title", **TEACHER})
        self.resolve(second, {"text": "Second title", **TEACHER})
        self.assertEqual(email_snapshots("s.rao@school.in"), 2)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["s.rao@school.in"])
        self.assertEqual(len(message.attachments), 2)
        self.assertIn("First title", message.body)
        self.assertIn("Second title", message.alternatives[0][0])
        self.assertEqual(email_snapshots("s.rao@school.in"), 0)  # nothing sent twice
        self.assertFalse(Snapshot.objects.filter(emailed_at=None).exists())

    def test_a_locked_title_takes_no_second_snapshot(self):
        item = self.caption("needs-caption")
        self.resolve(item, {"text": "Title", **TEACHER})
        self.assertEqual(self.resolve(item, {"text": "Changed", **TEACHER}).status_code, 409)
        self.assertEqual(Snapshot.objects.count(), 1)


class IndividualPhotographSnapshotTests(SnapshotCase):
    def setUp(self):
        super().setUp()
        self.cls = SchoolClass.objects.create(institution=self.institution, name="6C")
        self.students = [self.student(f"{i}.jpg") for i in range(1, 4)]

    def student(self, source):
        student = Student(school_class=self.cls, source_name=source)
        student.original.save(source, ContentFile(jpeg_bytes(90, 120)), save=False)
        with self.captureOnCommitCallbacks(execute=True):
            student.save()
        return student

    def name(self, student, value):
        return self.api("put", "/api/portal/classes/6c/names/", {"names": {str(student.pk): value}})

    def submit(self, data=test_portal.SUBMITTER):
        with self.captureOnCommitCallbacks(execute=True):
            return self.api("post", "/api/portal/classes/6c/submit/", data)

    def test_submit_needs_who_is_submitting(self):
        self.name(self.students[0], "Aarav")
        response = self.submit({})
        self.assertEqual((response.status_code, response.json()["field"]), (400, "submittedBy"))
        self.assertIsNone(Student.objects.get(pk=self.students[0].pk).submitted_at)

    def test_each_submit_records_exactly_the_names_it_locked(self):
        self.name(self.students[0], "Aarav")
        self.submit()
        first = Snapshot.objects.get()
        self.assertEqual((first.kind, first.action, first.subject),
                         (Snapshot.INDIVIDUAL_PHOTOGRAPHS, "Names submitted", "Class 6C"))
        self.assertEqual([s["name"] for s in first.content["students"]], ["Aarav"])
        self.assertTrue(first.pdf)
        self.cls.refresh_from_db()
        self.assertEqual(self.cls.submitted_by_email, "teacher@school.in")

        self.name(self.students[1], "Diya")
        self.submit()
        latest = Snapshot.objects.order_by("-pk").first()
        self.assertEqual([s["name"] for s in latest.content["students"]], ["Diya"])
        self.submit()  # nothing new named: nothing new to record
        self.assertEqual(Snapshot.objects.count(), 2)

    def test_a_class_that_locks_by_itself_records_the_rest_and_tells_the_last_submitter(self):
        self.name(self.students[0], "Aarav")
        self.submit()
        self.name(self.students[1], "Diya")  # typed after Submit, never submitted
        self.api("put", "/api/portal/classes/6c/comment/", {"comment": "Kabir was absent"})
        SchoolClass.objects.filter(pk=self.cls.pk).update(
            first_submitted_at=timezone.now() - timedelta(hours=class_edit_hours(), minutes=1))
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(SchoolClass.lock_all_due(), 1)
            self.assertEqual(SchoolClass.lock_all_due(), 0)
        # The page asking afterwards finds it locked, and records nothing again.
        self.api("get", "/api/portal/classes/6c/")
        auto = Snapshot.objects.order_by("-pk").first()
        self.assertEqual(Snapshot.objects.count(), 2)
        self.assertTrue(auto.content["auto"])
        self.assertEqual([s["name"] for s in auto.content["students"]], ["Diya"])
        self.assertEqual(auto.content["comment"], "Kabir was absent")
        self.assertEqual((auto.email, auto.name, auto.ip_address), ("teacher@school.in", "R. Menon", ""))
        email_snapshots("teacher@school.in")
        self.assertEqual(len(mail.outbox[0].attachments), 2)

    def test_the_pdf_runs_onto_more_pages_for_a_big_class(self):
        from apps.portal.snapshots import render_pages

        snapshot = Snapshot(reference="SN-TEST", kind=Snapshot.INDIVIDUAL_PHOTOGRAPHS, action="Names submitted",
                            institution_name="DPS", subject="Class 6C", name="R", email="r@x.in",
                            created_at=timezone.now(),
                            content={"type": "students", "comment": "A note",
                                     "students": [{"name": f"Student {i}", "fileName": f"{i}.jpg"}
                                                  for i in range(40)]})
        self.assertGreaterEqual(len(render_pages(snapshot)), 3)


class SnapshotAdminTests(SnapshotCase):
    def test_records_are_read_only_downloadable_and_can_be_resent(self):
        item = self.caption("needs-caption")
        self.resolve(item, {"text": "Title", **TEACHER})
        snapshot = Snapshot.objects.get()
        self.client.force_login(self.make_staff())
        listing = self.client.get(reverse("admin:core_snapshot_changelist"))
        self.assertContains(listing, snapshot.reference)
        page = self.client.get(reverse("admin:core_snapshot_change", args=[snapshot.pk]))
        self.assertContains(page, "Title")
        self.assertNotContains(page, 'name="_save"')  # nothing to save: it can't be edited
        pdf = self.client.get(reverse("admin:core_snapshot_pdf", args=[snapshot.pk]))
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        self.assertTrue(b"".join(pdf.streaming_content).startswith(b"%PDF"))

        email_snapshots("s.rao@school.in")
        self.client.post(reverse("admin:core_snapshot_changelist"),
                         {"action": "resend", "_selected_action": [snapshot.pk]})
        email_snapshots("s.rao@school.in")
        self.assertEqual(len(mail.outbox), 2)
