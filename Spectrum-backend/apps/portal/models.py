import re
from datetime import timedelta

from django.db import models, transaction
from django.utils import timezone
from django.utils.functional import cached_property

from apps.core.models import ProcessedImage


def natural_key(value: str) -> tuple:
    """
    Sort key for file-name-like titles: numeric first, then alphabetical. The
    first number in the name is the primary key, whatever text surrounds it
    ("2.jpg" < "DSC_10" < "IMG_11"); names sharing that number — and names with
    no number at all, which sort after every numbered one — fall back to a
    natural alphabetical order ("IMG_2" < "IMG_10").
    """
    value = (value or "").lower()
    match = re.search(r"\d+", value)
    return (
        0 if match else 1,
        int(match.group()) if match else 0,
        [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", value)],
    )


def padded(value: str) -> str:
    """Lower-cased, every number zero-padded, so plain text order is natural
    order ("img_2" < "img_10") and the database can sort by it."""
    return re.sub(r"\d+", lambda m: m.group().zfill(10), (value or "").strip().lower())[:200]


# Classes in school order from their names, "NUR" to "12th":
#  - classes without a class number (NUR, KG, LKG, UKG-A, Play Group, …) come
#    first, alphabetically;
#  - then classes with one, by the number (1 to 12, also as Roman numerals:
#    "XII-B"), and alphabetically by the rest of the name within a number
#    ("10A", "10 B", "Class 10C").
# The number is found anywhere in the name ("Class 6C", "Std10", "G43 1A");
# one glued to other letters, like the school code in "G43", never counts,
# and pre-primary names stay with the other unnumbered classes even when they
# carry a section number ("KG-1", "PP-2", "NUR-I").
WORD_START = r"(?<![a-z0-9])"
PRE_PRIMARY = re.compile(WORD_START + r"(play|pg(?![a-z])|pp(?![a-z])|pre[\s.-]*(nur|kg|primary|school)|prep|nur|"
                         r"toddler|lkg|ukg|(jr|sr)kg|kg)")
CLASS_WORD = re.compile(WORD_START + r"(class|cls|std|standard|grade|gr)(?![a-z])\.?")
CLASS_NUMBER = re.compile(r"(?:(?<![a-z0-9])|(?<=class)|(?<=cls)|(?<=std)|(?<=standard)|(?<=grade)|(?<=gr))"
                          r"(\d+)(?!\d)")
ROMAN = ("i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii")
CLASS_ROMAN = re.compile(WORD_START + r"(xii|xi|ix|x|viii|vii|vi|iv|v|iii|ii|i)(?![a-z])")


def _letters(value: str) -> str:
    """Only letters and (padded) numbers: "UKG-A", "UKG A" and "UKGA" sort together."""
    return re.sub(r"[^a-z0-9]+", "", padded(value))


def _class_number(value: str) -> tuple[int | None, str]:
    """The class number in a lower-cased name (1 to 12 first, else any
    number), and the name without it or words like "Class"."""
    numbers = list(CLASS_NUMBER.finditer(value))
    match = next((m for m in numbers if 1 <= int(m.group(1)) <= 12), numbers[0] if numbers else None)
    if match is not None:
        number = int(match.group(1))
    elif match := CLASS_ROMAN.search(value):
        number = ROMAN.index(match.group(1)) + 1
    else:
        return None, value
    return number, CLASS_WORD.sub(" ", value[:match.start()] + " " + value[match.end():])


def class_sort_key(name: str) -> str:
    value = (name or "").strip().lower()
    pre_primary = PRE_PRIMARY.search(value)
    number, rest = (None, value) if pre_primary else _class_number(value)
    if number is None:
        # From the pre-primary word on, so a school code before it ("G43 Lkga") doesn't count.
        return f"0{_letters(value[pre_primary.start():] if pre_primary else value)} {padded(value)}"[:200]
    return f"1{number:010d}{_letters(rest)} {padded(value)}"[:200]


def class_edit_hours() -> int:
    """Hours a class stays open after its first Submit (Institution portal
    pages: Individual photos TTL)."""
    from apps.content.models import PortalPage

    return PortalPage.load().class_edit_hours


class PortalAccessEmail(models.Model):
    """
    One sign-in to an institution's portal: an email with its own username and
    password. Visitors enter the email on the website; only addresses listed
    here reveal the Portal link and the institution's personalised sign-in,
    where this row's username and password are then required. Sign-in checks a
    hash of the password (like a Django user's); an encrypted copy lets the
    admin read it back. Bumping the token version signs out every device
    holding a portal session from this sign-in.
    """

    institution = models.ForeignKey("catalog.Institution", on_delete=models.CASCADE, related_name="portal_emails")
    email = models.EmailField(unique=True)
    username = models.CharField(max_length=150, blank=True, db_index=True,
                                help_text='What they type to sign in after entering this email, e.g. "dps-newdelhi".')
    password = models.CharField(max_length=128, blank=True, editable=False)  # hashed: what sign-in checks
    # The same password, encrypted (apps.core.crypto) so the admin can read it
    # back. Empty for passwords set before it was kept.
    password_encrypted = models.CharField(max_length=512, blank=True, editable=False)
    token_version = models.PositiveIntegerField(default=1, editable=False)
    note = models.CharField(max_length=120, blank=True, help_text='Who this is, e.g. "Principal" or "Class 6 coordinator".')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["institution__name", "email"]
        verbose_name = "institution credential"
        verbose_name_plural = "institution credentials"

    def __str__(self):
        return self.email

    def save(self, *args, **kwargs):
        self.email = self.email.strip().lower()
        self.username = self.username.strip()
        super().save(*args, **kwargs)

    @property
    def has_login(self) -> bool:
        return bool(self.username and self.password)

    def set_password(self, raw: str):
        """Hashes and stores a new password; a new password signs out every device."""
        from django.contrib.auth.hashers import make_password

        from apps.core.crypto import encrypt

        self.password = make_password(raw)
        self.password_encrypted = encrypt(raw)
        if self.pk:
            self.token_version += 1

    @property
    def visible_password(self) -> str:
        """The password as the admin set it; "" if it was set before passwords
        were kept readable (it then has to be set again to be shown)."""
        from apps.core.crypto import decrypt

        return decrypt(self.password_encrypted)

    def check_password(self, raw: str) -> bool:
        from django.contrib.auth.hashers import check_password, make_password

        if not self.password:
            return False

        def upgrade(raw_password):  # the hasher's settings changed: re-hash, keep sessions
            self.password = make_password(raw_password)
            type(self).objects.filter(pk=self.pk).update(password=self.password)

        return check_password(raw, self.password, upgrade)


# Users holding this permission (or superusers) sign in to the website portal
# with their own username and password and may open every institution.
SPECTRUM_PORTAL_CODENAME = "spectrum_portal_access"
SPECTRUM_PORTAL_PERM = f"portal.{SPECTRUM_PORTAL_CODENAME}"


class CaptionWorkspace(models.Model):
    """
    One per institution: the batch of photos that institution titles, approves
    and corrects. Photos are bulk-uploaded onto this entry in the admin and
    every row appears beneath it with its title and state.
    """

    institution = models.OneToOneField("catalog.Institution", on_delete=models.CASCADE,
                                       related_name="caption_workspace")
    notes = models.TextField(blank=True, help_text="Internal notes, e.g. who to talk to at the institution.")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["institution__name"]
        verbose_name = "institution workspace"
        permissions = [(SPECTRUM_PORTAL_CODENAME, "Can sign in to the institution portal as the Spectrum team")]

    def __str__(self):
        return str(self.institution)

    @classmethod
    def for_institution(cls, institution_id: int) -> "CaptionWorkspace":
        return cls.objects.get_or_create(institution_id=institution_id)[0]


class CaptionStatus(models.TextChoices):
    """Stored values keep their historic names; the labels say "title". The
    definition order is the order admin dropdowns offer the request tags.

    Two rounds: a first upload asks for a title (the website shows it as
    Pending); the teacher writes it, reviews it and saves — Submitted, locked.
    Edited photos come back For Approval, where the wording can still be
    adjusted before approving — Approved, locked. ("For Correction" was folded
    into For Approval; portal 0010 retagged its rows.)"""

    NEEDS_CAPTION = "needs-caption", "For Title"
    NEEDS_APPROVAL = "needs-approval", "For Approval"
    APPROVED = "approved", "Approved"
    CORRECTED = "corrected", "Submitted"


REQUEST_CHOICES = [c for c in CaptionStatus.choices if c[0].startswith("needs-")]


class CaptionItem(ProcessedImage):
    """
    A photo the institution titles, approves or corrects. Separate from the
    public gallery. A correction is the teacher rewriting the title, so it is
    saved straight into `caption`; re-uploading a file with the same name
    replaces this row's photo (see `source_name`) and sends it to the
    institution afresh, without the last teacher's title or details.
    """

    VARIANTS = {"web": 1600, "thumb": 400}
    # The portal shows `web`, marked with where the photo stands; the admin's
    # thumbnails (`thumb`) and the original stay unmarked.
    WATERMARKED = frozenset({"web"})
    WATERMARKS = {
        CaptionStatus.NEEDS_CAPTION: "For Title",
        CaptionStatus.NEEDS_APPROVAL: "For Approval",
        CaptionStatus.CORRECTED: "Submitted",
        CaptionStatus.APPROVED: "Submitted",
    }

    workspace = models.ForeignKey(CaptionWorkspace, on_delete=models.CASCADE, related_name="items", null=True,
                                  blank=True, editable=False)
    event = models.ForeignKey("catalog.Event", on_delete=models.CASCADE, related_name="caption_items", null=True,
                              blank=True, help_text="Optional: the event this photo is from.")
    institution = models.ForeignKey("catalog.Institution", on_delete=models.CASCADE, related_name="caption_items",
                                    editable=False)
    moment_title = models.CharField(max_length=200, blank=True)
    # The uploaded file's name, the lookup key for re-uploads: a file arriving
    # with the same name lands in this row (new photo, a new round: core/uploads.py `_new_round`).
    source_name = models.CharField("file name", max_length=200, blank=True, editable=False)
    caption = models.TextField("title", blank=True)
    requested = models.CharField(max_length=20, choices=REQUEST_CHOICES, default=CaptionStatus.NEEDS_APPROVAL)
    status = models.CharField(max_length=20, choices=CaptionStatus.choices, default=CaptionStatus.NEEDS_APPROVAL,
                              db_index=True)
    action_by = models.CharField(max_length=120, blank=True)
    action_by_phone = models.CharField("action by (phone)", max_length=20, blank=True,
                                       help_text="Mobile number given alongside the name when the action was taken.")
    action_by_email = models.EmailField("action by (email)", blank=True,
                                        help_text="Where the record of what was locked was emailed (System › Snapshots).")
    updated_at = models.DateTimeField(default=timezone.now)
    sort_order = models.PositiveIntegerField("order", default=0)

    class Meta:
        ordering = ["sort_order", "pk"]
        indexes = [models.Index(fields=["institution", "image_status", "sort_order"])]
        verbose_name = "class photograph item"
        verbose_name_plural = "class photograph items"

    def __str__(self):
        return self.moment_title or f"Title item {self.pk}"

    def watermark_text(self) -> str:
        return self.WATERMARKS.get(self.status, "Preview")

    @classmethod
    def from_db(cls, db, field_names, values):
        obj = super().from_db(db, field_names, values)
        obj._loaded_status = obj.__dict__.get("status")
        return obj

    @classmethod
    def refresh_watermarks(cls, pks) -> None:
        """Re-marks these photos' portal images, e.g. after their status changed in bulk."""
        from apps.core.tasks import enqueue

        for pk in pks:
            transaction.on_commit(lambda pk=pk: enqueue("core.refresh_watermark", cls._meta.label_lower, pk))

    def save(self, *args, **kwargs):
        # The institution and its workspace follow from whichever was given:
        # an event (public gallery flow), a workspace (admin bulk upload) or the
        # institution itself (portal upload / seed data).
        if self.event_id and not self.institution_id:
            from apps.catalog.models import Event

            self.institution_id = Event.objects.values_list("institution_id", flat=True).get(pk=self.event_id)
        if self.workspace_id and not self.institution_id:
            self.institution_id = CaptionWorkspace.objects.values_list("institution_id", flat=True).get(
                pk=self.workspace_id)
        if self.institution_id and not self.workspace_id:
            self.workspace_id = CaptionWorkspace.for_institution(self.institution_id).pk
        before = getattr(self, "_loaded_status", None)
        super().save(*args, **kwargs)
        self._loaded_status = self.status
        if before is not None and self.WATERMARKS.get(before) != self.WATERMARKS.get(self.status):
            self.refresh_watermarks([self.pk])  # e.g. For Title -> Submitted


class SchoolClass(models.Model):
    GROUPS = [("Primary", "Primary"), ("Middle", "Middle"), ("Senior", "Senior")]

    institution = models.ForeignKey("catalog.Institution", on_delete=models.CASCADE, related_name="classes")
    name = models.CharField(max_length=60, help_text='e.g. "6C" or "Nursery". Uploaded folders become classes of '
                                                     'the same name.')
    slug = models.SlugField(max_length=70, blank=True, help_text="Filled from the name.")
    group = models.CharField(max_length=10, choices=GROUPS, default="Primary")
    sort_order = models.PositiveIntegerField("order", default=0)  # no longer used for ordering; kept with its data
    # Classes are listed in school order — KG, LKG, NUR, UKG, 1A, 1B … 12C —
    # from their names (see `class_sort_key`), filled on save.
    sort_key = models.CharField(max_length=200, blank=True, editable=False, db_index=True)
    comment = models.TextField(
        "comment from the institution", blank=True,
        help_text="Written by the institution on the website (Add Comments). The photo download puts it in the "
                  "class folder as comment.txt.")
    # The teacher's first Submit (Review, then Submit)
    # opens a window (Individual photos TTL, on Institution portal pages) to finish the class: each Submit
    # locks the photos named so far, and the rest — unnamed photos,
    # absentees, the comment — stay open until the window ends.
    first_submitted_at = models.DateTimeField("first submitted", null=True, blank=True)
    # When the class locked for the institution — names, absentees and the
    # comment — until the team unlocks it in the admin: the end of that
    # window, recorded once it has passed (classes submitted before windows
    # existed locked at their one Submit).
    submitted_at = models.DateTimeField("names submitted", null=True, blank=True)
    # Who pressed Submit last: a class that then locks by itself emails them
    # the record of the names it locked (System › Snapshots).
    submitted_by = models.CharField(max_length=120, blank=True)
    submitted_by_phone = models.CharField("submitted by (phone)", max_length=20, blank=True)
    submitted_by_email = models.EmailField("submitted by (email)", blank=True)

    class Meta:
        ordering = ["institution", "sort_key", "pk"]
        constraints = [models.UniqueConstraint(fields=["institution", "slug"], name="uniq_class_slug")]
        verbose_name = "class"
        verbose_name_plural = "all classes"

    def __str__(self):
        return f"{self.name} · {self.institution}" if self.institution_id else self.name

    def clean(self):
        from django.core.exceptions import ValidationError
        from django.utils.text import slugify

        if not (self.slug or slugify(self.name)):
            raise ValidationError({"name": "Use letters or numbers, e.g. 6C."})

    @cached_property
    def edit_hours(self) -> int:
        """Read once per object; a list sets it on each row from one read."""
        return class_edit_hours()

    @property
    def deadline(self):
        """When the class locks by itself: `edit_hours` after the first Submit."""
        if self.first_submitted_at is None:
            return None
        return self.first_submitted_at + timedelta(hours=self.edit_hours)

    def lock_if_due(self) -> None:
        """Records the automatic submit once the window has run out, with a
        snapshot of the names it locked (only the request that locks it)."""
        if self.submitted_at is None and self.deadline and timezone.now() >= self.deadline:
            with transaction.atomic():
                locked = type(self).objects.filter(pk=self.pk, submitted_at=None).update(submitted_at=self.deadline)
                self.submitted_at = self.deadline
                if locked:
                    from .snapshots import for_auto_lock

                    for_auto_lock(self)

    @classmethod
    def lock_all_due(cls) -> int:
        hours = class_edit_hours()
        cutoff = timezone.now() - timedelta(hours=hours)
        due = list(cls.objects.select_related("institution").filter(submitted_at=None, first_submitted_at__lte=cutoff))
        from .snapshots import for_auto_lock

        locked = 0
        for school_class in due:
            school_class.edit_hours = hours
            school_class.submitted_at = school_class.deadline
            # One class at a time, and only if still open: each lock takes its
            # snapshot once, whichever request or the worker gets there first.
            with transaction.atomic():
                if cls.objects.filter(pk=school_class.pk, submitted_at=None).update(
                        submitted_at=school_class.submitted_at):
                    for_auto_lock(school_class)
                    locked += 1
        return locked

    def save(self, *args, **kwargs):
        if not self.slug:
            from django.utils.text import slugify

            self.slug = slugify(self.name)[:70]
        self.sort_key = class_sort_key(self.name)
        kwargs = _with_field(kwargs, "sort_key")
        super().save(*args, **kwargs)


def _with_field(kwargs: dict, name: str) -> dict:
    """A save limited to `update_fields` still writes the derived field."""
    if kwargs.get("update_fields") is not None:
        kwargs = {**kwargs, "update_fields": {*kwargs["update_fields"], name}}
    return kwargs


class Student(ProcessedImage):
    VARIANTS = {"web": 600, "thumb": 300}
    # The portal shows `web`; the admin's thumbnails and the download (originals) stay unmarked.
    WATERMARKED = frozenset({"web"})
    WATERMARK_TEXT = "Preview"

    school_class = models.ForeignKey(SchoolClass, on_delete=models.CASCADE, related_name="students",
                                     verbose_name="class")
    name = models.CharField(max_length=120, blank=True)
    # The uploaded file's name: photos are listed in file-name order (numbers
    # numeric), and re-uploading a file of the same name into the same class
    # replaces that photo and keeps the student's name.
    source_name = models.CharField("file name", max_length=200, blank=True, editable=False)
    sort_key = models.CharField(max_length=200, blank=True, editable=False)
    sort_order = models.PositiveIntegerField("order", default=0)
    # Photos of students missing on the day, added by the institution on the
    # website (Add Absentees) and named like the rest. Listed after the
    # class's own photos.
    is_absentee = models.BooleanField("absentee", default=False,
                                      help_text="Added by the institution on the website (Add Absentees).")
    # Set by the teacher's Submit once the photo has a name: from then on the
    # name is locked on the website (the team can still edit it here).
    submitted_at = models.DateTimeField("name submitted", null=True, blank=True)

    class Meta:
        # Photos uploaded before file names were kept have no sort key and
        # stay in upload order among themselves.
        ordering = ["sort_key", "sort_order", "pk"]
        indexes = [models.Index(fields=["school_class", "sort_order"]),
                   models.Index(fields=["school_class", "sort_key"], name="portal_stud_class_sortkey")]

    def __str__(self):
        return self.name or f"Student {self.pk}"

    def save(self, *args, **kwargs):
        # "~" sorts after every letter and digit: absentees come last.
        self.sort_key = ("~" if self.is_absentee else "") + padded(self.source_name)
        kwargs = _with_field(kwargs, "sort_key")
        super().save(*args, **kwargs)
