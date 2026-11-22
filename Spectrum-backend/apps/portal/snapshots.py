"""
Snapshots: proof of what a teacher locked on the portal (core.Snapshot).

`for_caption` and `for_students` run inside the request that locks something
and freeze exactly what was locked, with who did it. The worker then draws the
record as a PDF (`render`) and emails it (`email_snapshots`) — one email per
teacher a few minutes later, so titling forty photos in a row brings one email
with forty records, not forty emails. A class that locks by itself when its
time runs out is recorded too (`for_auto_lock`) and sent to whoever submitted
it last.
"""

import hashlib
import io
import logging

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone

from apps.core.http import client_ip
from apps.core.models import Snapshot
from apps.core.tasks import enqueue

log = logging.getLogger(__name__)

# The email waits this long, collecting the teacher's other submissions.
EMAIL_DELAY_SECONDS = 5 * 60
# Attachments per email stay under this; more records go in further emails.
EMAIL_MAX_BYTES = 15 * 1024 * 1024


# --------------------------------------------------------------------------- taking a snapshot


def _create(request, member, *, kind, action, institution, subject, name, phone, email, content) -> Snapshot:
    snapshot = Snapshot.objects.create(
        kind=kind, action=action, institution=institution, institution_name=institution.name, subject=subject[:200],
        name=name, phone=phone, email=email, content=content,
        portal_login=getattr(member, "login_id", "") if member else "",
        ip_address=client_ip(request) if request else "",
        user_agent=(request.headers.get("User-Agent", "") if request else "")[:300],
    )
    pk = snapshot.pk
    transaction.on_commit(lambda: enqueue("portal.render_snapshot", pk))
    if email:
        transaction.on_commit(lambda: enqueue("portal.email_snapshots", email, delay_seconds=EMAIL_DELAY_SECONDS))
    return snapshot


def for_caption(request, member, item, *, approved: bool, sent_for_approval: str) -> Snapshot:
    """A class photograph's title, as the teacher submitted or approved it."""
    event = item.event.name if item.event_id else ""
    content = {
        "type": "caption",
        "photo": item.moment_title,
        "fileName": item.source_name,
        "event": event,
        "status": "Approved" if approved else "Submitted",
        "title": item.caption,
        "image": item.web.name if item.web else "",
        "itemId": item.pk,
    }
    if approved:
        content["sentForApproval"] = sent_for_approval
    return _create(
        request, member, kind=Snapshot.CLASS_PHOTOGRAPH,
        action="Title approved" if approved else "Title submitted", institution=item.institution,
        subject=" · ".join(part for part in (event, item.moment_title or item.source_name) if part) or f"Photo {item.pk}",
        name=item.action_by, phone=item.action_by_phone, email=item.action_by_email, content=content)


def _students(rows) -> list[dict]:
    return [{"id": pk, "name": name, "fileName": source, "absentee": absentee, "photo": thumb or web}
            for pk, name, source, absentee, thumb, web in rows]


STUDENT_FIELDS = ("pk", "name", "source_name", "is_absentee", "thumb", "web")


def for_students(request, member, cls, students) -> Snapshot:
    """The student names one Submit locked."""
    return _create(
        request, member, kind=Snapshot.INDIVIDUAL_PHOTOGRAPHS, action="Names submitted",
        institution=cls.institution, subject=f"Class {cls.name}",
        name=cls.submitted_by, phone=cls.submitted_by_phone, email=cls.submitted_by_email,
        content={"type": "students", "class": cls.name, "classId": cls.pk, "comment": cls.comment,
                 "students": _students(students)})


def for_auto_lock(cls) -> Snapshot | None:
    """The class locked itself when its time ran out: the names given since
    the last Submit (and the comment) locked with it, by nobody's button."""
    from .models import Student

    rows = list(Student.objects.filter(school_class=cls, submitted_at=None).exclude(name="")
                .values_list(*STUDENT_FIELDS))
    if not rows and not cls.comment:
        return None
    return _create(
        None, None, kind=Snapshot.INDIVIDUAL_PHOTOGRAPHS,
        action="Class locked automatically (time to finish ran out)", institution=cls.institution,
        subject=f"Class {cls.name}", name=cls.submitted_by or "—", phone=cls.submitted_by_phone,
        email=cls.submitted_by_email,
        content={"type": "students", "class": cls.name, "classId": cls.pk, "comment": cls.comment, "auto": True,
                 "students": _students(rows)})


# --------------------------------------------------------------------------- the PDF

DPI = 150
PAGE_W, PAGE_H = 1240, 1754  # A4 at 150 DPI
MARGIN = 90
INK, MUTED, RULE, ACCENT = (28, 26, 34), (110, 106, 120), (220, 216, 226), (124, 77, 224)


class _Page:
    """One A4 page being drawn top to bottom."""

    def __init__(self, fonts):
        from PIL import Image, ImageDraw

        self.image = Image.new("RGB", (PAGE_W, PAGE_H), "white")
        self.draw = ImageDraw.Draw(self.image)
        self.fonts = fonts
        self.y = MARGIN

    def text(self, value: str, size: int = 26, colour=INK, x: int = MARGIN, width: int | None = None,
             gap: int = 10) -> int:
        """Wrapped text from the current line; returns its height."""
        font = self.fonts(size)
        width = width or PAGE_W - MARGIN - x
        top = self.y
        for line in _wrap(self.draw, value or "—", font, width):
            self.draw.text((x, self.y), line, font=font, fill=colour)
            self.y += int(size * 1.3)
        self.y += gap
        return self.y - top

    def rule(self, gap: int = 24):
        self.draw.line((MARGIN, self.y, PAGE_W - MARGIN, self.y), fill=RULE, width=2)
        self.y += gap

    def room(self) -> int:
        return PAGE_H - MARGIN - 60 - self.y


def _wrap(draw, text: str, font, width: int) -> list[str]:
    lines = []
    for paragraph in str(text).splitlines() or [""]:
        line = ""
        for word in paragraph.split(" "):
            candidate = f"{line} {word}".strip()
            if line and draw.textlength(candidate, font=font) > width:
                lines.append(line)
                line = word
            else:
                line = candidate
        lines.append(line)
    return lines


def _fonts():
    from PIL import ImageFont

    cache = {}

    def get(size):
        if size not in cache:
            try:
                cache[size] = ImageFont.load_default(size=size)
            except TypeError:  # Pillow without FreeType
                cache[size] = ImageFont.load_default()
        return cache[size]

    return get


def _photo(name: str, box: tuple[int, int]):
    """The public variant the teacher saw, fitted in `box`; None when it is gone."""
    from PIL import Image

    from spectrum.storages import public_storage

    if not name:
        return None
    try:
        with public_storage().open(name, "rb") as handle:
            image = Image.open(handle)
            image.load()
    except Exception:
        return None
    image = image.convert("RGB")
    image.thumbnail(box)
    return image


def _header(page: _Page, snapshot: Snapshot, continued: bool = False):
    page.text("SPECTRUM · SUBMISSION RECORD", 22, ACCENT, gap=4)
    page.text(f"{snapshot.reference}{'  (continued)' if continued else ''}", 40, gap=16)
    page.rule()


def _details(page: _Page, snapshot: Snapshot):
    taken = timezone.localtime(snapshot.created_at)
    rows = [
        ("Institution", snapshot.institution_name),
        ("What", snapshot.action),
        ("About", snapshot.subject),
        ("Date & time", f"{taken:%d %B %Y, %I:%M:%S %p} ({taken.tzname()})"),
        ("Submitted by", snapshot.name),
        ("Mobile number", snapshot.phone or "—"),
        ("Email", snapshot.email or "—"),
        ("Portal sign-in", snapshot.portal_login or "—"),
        ("IP address", snapshot.ip_address or "—"),
    ]
    for label, value in rows:
        top = page.y
        page.text(label.upper(), 18, MUTED, gap=0)
        page.y = top
        page.text(value, 24, x=MARGIN + 260, gap=6)
    page.rule()


def _footer(pages, snapshot: Snapshot):
    fonts = pages[0].fonts if pages else _fonts()
    for number, page in enumerate(pages, 1):
        note = (f"Recorded by Spectrum the moment this was locked on the institution portal. "
                f"{snapshot.reference} · page {number} of {len(pages)}")
        page.draw.text((MARGIN, PAGE_H - MARGIN), note, font=fonts(16), fill=MUTED)


def render_pages(snapshot: Snapshot) -> list:
    fonts = _fonts()
    page = _Page(fonts)
    pages = [page]
    _header(page, snapshot)
    _details(page, snapshot)
    content = snapshot.content or {}

    if content.get("type") == "caption":
        box = (PAGE_W - 2 * MARGIN, 620)
        photo = _photo(content.get("image", ""), box)
        if photo is None and content.get("itemId"):
            # Locking re-marks the photo ("For Title" -> "Submitted"), which
            # replaces the file the teacher saw: the same photo, newly marked.
            from .models import CaptionItem

            current = CaptionItem.objects.filter(pk=content["itemId"]).values_list("web", flat=True).first()
            photo = _photo(current or "", box)
        if photo is None:
            log.warning("%s: the photo could not be read for its PDF", snapshot)
        if photo is not None:
            page.image.paste(photo, ((PAGE_W - photo.width) // 2, page.y))
            page.y += photo.height + 24
            photo.close()
        else:
            page.text("(photo no longer available)", 20, MUTED)
        if content.get("fileName"):
            page.text(f"File: {content['fileName']}", 18, MUTED)
        label = "TITLE AS APPROVED" if content.get("status") == "Approved" else "TITLE AS SUBMITTED"
        page.text(label, 20, ACCENT, gap=4)
        page.text(content.get("title", ""), 34, gap=20)
        if "sentForApproval" in content:
            page.text("TITLE AS SENT BY SPECTRUM FOR APPROVAL", 18, MUTED, gap=4)
            page.text(content["sentForApproval"] or "(blank)", 24, MUTED)
    else:
        if content.get("auto"):
            page.text("These names were typed on the portal and locked when the class's time to finish ran out.",
                      20, MUTED)
        students = content.get("students") or []
        page.text(f"{len(students)} name{'' if len(students) == 1 else 's'} locked", 24, ACCENT, gap=16)
        columns, gutter = 4, 24
        cell_w = (PAGE_W - 2 * MARGIN - gutter * (columns - 1)) // columns
        photo_h, cell_h = int(cell_w * 1.2), int(cell_w * 1.2) + 110
        for index, student in enumerate(students):
            column = index % columns
            if column == 0 and page.room() < cell_h:
                page = _Page(fonts)
                pages.append(page)
                _header(page, snapshot, continued=True)
            x = MARGIN + column * (cell_w + gutter)
            top = page.y
            photo = _photo(student.get("photo", ""), (cell_w, photo_h))
            if photo is not None:
                page.image.paste(photo, (x + (cell_w - photo.width) // 2, top))
                photo.close()
            else:
                page.draw.rectangle((x, top, x + cell_w, top + photo_h), outline=RULE, width=2)
            page.y = top + photo_h + 8
            page.text(student.get("name", ""), 22, x=x, width=cell_w, gap=0)
            page.text(("Absentee · " if student.get("absentee") else "") + (student.get("fileName") or ""),
                      15, MUTED, x=x, width=cell_w, gap=0)
            page.y = top if column < columns - 1 and index < len(students) - 1 else top + cell_h
        if content.get("comment"):
            if page.room() < 160:
                page = _Page(fonts)
                pages.append(page)
                _header(page, snapshot, continued=True)
            page.rule()
            page.text("COMMENT", 20, ACCENT, gap=4)
            page.text(content["comment"], 24)
    _footer(pages, snapshot)
    return pages


def render(snapshot: Snapshot) -> None:
    """Draws the PDF once; a record that already has one is never redrawn."""
    if snapshot.pdf:
        return
    from apps.core.pdf import write_pdf

    buffer = io.BytesIO()
    pages = [page.image for page in render_pages(snapshot)]
    write_pdf(pages, buffer, dpi=DPI, quality=82)
    data = buffer.getvalue()
    snapshot.pdf.save(f"snapshots/{snapshot.reference}.pdf", ContentFile(data), save=False)
    snapshot.pdf_sha256 = hashlib.sha256(data).hexdigest()
    Snapshot.objects.filter(pk=snapshot.pk, pdf="").update(pdf=snapshot.pdf.name, pdf_sha256=snapshot.pdf_sha256)


# --------------------------------------------------------------------------- the email


def email_snapshots(email: str) -> int:
    """Every record for this address not yet emailed, in as few emails as fit; returns how many were sent."""
    from django.core.mail import EmailMultiAlternatives
    from django.template.loader import render_to_string

    pending = list(Snapshot.objects.filter(email__iexact=email, emailed_at=None).order_by("created_at", "pk"))
    if not pending:
        return 0
    batches, batch, size = [], [], 0
    for snapshot in pending:
        render(snapshot)
        with snapshot.pdf.open("rb") as handle:
            data = handle.read()
        if batch and size + len(data) > EMAIL_MAX_BYTES:
            batches.append(batch)
            batch, size = [], 0
        batch.append((snapshot, data))
        size += len(data)
    batches.append(batch)

    sent = 0
    for batch in batches:
        records = [snapshot for snapshot, _ in batch]
        institutions = sorted({s.institution_name for s in records})
        context = {"records": records, "institutions": ", ".join(institutions), "name": records[-1].name}
        subject = (f"Your record of what you submitted — {context['institutions']}" if len(records) > 1 else
                   f"Your record: {records[0].action} — {records[0].subject}")
        message = EmailMultiAlternatives(
            subject=subject[:200],
            body=render_to_string("portal/snapshot_email.txt", context),
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[email],
        )
        message.attach_alternative(render_to_string("portal/snapshot_email.html", context), "text/html")
        for snapshot, data in batch:
            message.attach(f"{snapshot.reference}.pdf", data, "application/pdf")
        try:
            message.send()
        except Exception as exc:
            Snapshot.objects.filter(pk__in=[s.pk for s in records]).update(email_error=str(exc)[:300])
            raise  # the task is retried; records already sent stay sent
        Snapshot.objects.filter(pk__in=[s.pk for s in records]).update(emailed_at=timezone.now(), email_error="")
        sent += len(records)
    return sent
