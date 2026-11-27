from django import forms
from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import Permission
from django.core.exceptions import PermissionDenied
from django.db import models
from django.db.models import Count, F, Q
from django.utils import timezone

from apps.core.admin_tools import AppendOrderMixin, BulkUploadMixin, ImagePreviewMixin, thumb_html
from apps.core.models import ImageStatus

from .forms import AccessEmailForm, password_display, password_status
from .models import (
    SPECTRUM_PORTAL_CODENAME, CaptionItem, CaptionStatus, CaptionWorkspace, PortalAccessEmail, SchoolClass, Student,
    class_edit_hours, natural_key,
)


def _institution_code(name: str) -> str:
    """Initials, as the website's download used: Delhi Public School -> DPS."""
    return "".join(word[0] for word in str(name).split()).upper()


def _safe_file_name(name: str) -> str:
    """A file name every OS accepts: no path separators or reserved characters."""
    import re as _re

    cleaned = _re.sub(r"\s+", " ", _re.sub(r'[\\/:*?"<>|]+', " ", name.strip())).lstrip(".")[:100].strip()
    return cleaned or "Student"


NOTHING_TO_DOWNLOAD = "Nothing to download: no student photos in the selection."


def zip_progress_key(user, token: str) -> str:
    """Where a download's packing progress is kept (the cache), per staff user."""
    return f"portal:photo-zip:{user.pk}:{token}"


def _progress_token(value: str) -> str:
    """The page's random token for one download, or "" if it isn't one."""
    import re

    return value if re.fullmatch(r"[A-Za-z0-9-]{8,64}", value or "") else ""


def class_photos_zip(request, classes, progress_key: str = ""):
    """
    The class folder the website used to build, now admin-only: one folder
    per class ({CODE}-{CLASS}-Photos), one file per student — called after
    the student once named, else "Unnamed <uploaded file name>" — from the
    uploaded originals, at full size, instead of the website's re-encoded web
    copies — plus comment.txt with the institution's comment for the class,
    when there is one. None when there is nothing to put in it (with a warning,
    unless the page asked for progress and shows the error itself).

    With a `progress_key`, how many files are packed so far is kept in the
    cache under it while the zip is built, for the page's progress bar.
    """
    import os
    import tempfile
    import time
    import zipfile

    from django.core.cache import cache
    from django.http import FileResponse

    if not request.user.has_perm("portal.view_student"):
        raise PermissionDenied
    # Every class's students first, so the progress bar knows the total.
    plan = [(cls, list(cls.students.all())) for cls in classes]  # file-name order (Student.Meta)
    total = sum(1 for _, students in plan for student in students if student.original) + sum(
        1 for cls, _ in plan if cls.comment.strip())
    last_report = 0.0

    def report(done: int, force: bool = False) -> None:
        nonlocal last_report
        if progress_key and (force or time.monotonic() - last_report >= 0.4):
            cache.set(progress_key, {"done": done, "total": total}, 600)
            last_report = time.monotonic()

    report(0, force=True)
    buffer = tempfile.TemporaryFile()  # spooled to disk, so huge classes never sit in RAM
    included = 0
    folders = []
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:  # photos are already compressed
        for cls, students in plan:
            folder = _safe_file_name(f"{_institution_code(cls.institution.name)}-{cls.name.upper()}-Photos")
            folders.append(folder)
            used: dict[str, int] = {}
            for position, student in enumerate(students, 1):
                if not student.original:
                    continue
                if student.name.strip():
                    base = _safe_file_name(student.name)
                else:
                    stem = os.path.splitext(student.source_name)[0].strip()
                    base = _safe_file_name(f"Unnamed {stem or position}")
                n = used.get(base.lower(), 0) + 1
                used[base.lower()] = n
                ext = os.path.splitext(student.original.name)[1].lower() or ".jpg"
                filename = f"{base}{'' if n == 1 else f' ({n})'}{ext}"
                with student.original.open("rb") as handle:
                    archive.writestr(f"{folder}/{filename}", handle.read())
                included += 1
                report(included)
            if cls.comment.strip():  # the institution's comment for this class, beside its photos
                archive.writestr(f"{folder}/comment.txt", cls.comment.strip() + "\n")
                included += 1
                report(included)
    report(included, force=True)
    if not included:
        buffer.close()
        if not progress_key:
            messages.warning(request, NOTHING_TO_DOWNLOAD)
        return None
    buffer.seek(0)
    zip_name = f"{folders[0]}.zip" if len(folders) == 1 else (
        f"{_institution_code(plan[0][0].institution.name)}-Class-Photos.zip")
    return FileResponse(buffer, as_attachment=True, filename=zip_name, content_type="application/zip")


@admin.register(SchoolClass)
class SchoolClassAdmin(BulkUploadMixin, admin.ModelAdmin):
    # Listed in school order (KG, LKG, NUR, UKG, 1A … 12C), from the names.
    bulk_upload_targets = ("portal.student",)
    list_display = ("name", "institution", "group", "student_count", "named_count", "submitted", "has_comment")
    list_editable = ("group",)
    list_filter = ("institution", "group", ("submitted_at", admin.EmptyFieldListFilter))
    list_select_related = ("institution",)
    search_fields = ("name", "institution__name")
    prepopulated_fields = {"slug": ("name",)}
    fields = ("institution", "name", "slug", "group", "comment", "first_submitted_at", "submitted_at",
              "submitted_by", "submitted_by_phone", "submitted_by_email")
    readonly_fields = ("first_submitted_at", "submitted_at", "submitted_by", "submitted_by_phone",
                       "submitted_by_email")
    autocomplete_fields = ("institution",)
    actions = ["download_photos", "unlock_for_institution"]

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            size=Count("students"), named=Count("students", filter=~Q(students__name="")))

    @admin.action(description="Unlock for the institution (undo Submit)")
    def unlock_for_institution(self, request, queryset):
        """Everything opens again — submitted names too — and the next Submit starts a fresh window."""
        queryset = queryset.filter(Q(submitted_at__isnull=False) | Q(first_submitted_at__isnull=False))
        Student.objects.filter(school_class__in=queryset).update(submitted_at=None)
        count = queryset.update(submitted_at=None, first_submitted_at=None)
        messages.success(request, f"Unlocked {count} class(es): the institution can edit and submit them again, "
                                  f"with a fresh {class_edit_hours()} hours from their next Submit.")

    @admin.action(description="Download photos — folder of originals, named after the students")
    def download_photos(self, request, queryset):
        return class_photos_zip(request, queryset.select_related("institution"))

    @admin.display(description="Students", ordering="size")
    def student_count(self, obj):
        return obj.size

    @admin.display(description="Named", ordering="named")
    def named_count(self, obj):
        return obj.named

    @admin.display(description="Names submitted", ordering="submitted_at")
    def submitted(self, obj):
        obj.lock_if_due()
        if obj.submitted_at:
            return f"Locked {timezone.localtime(obj.submitted_at):%d %b %Y, %H:%M}"
        if obj.deadline:
            return f"Open until {timezone.localtime(obj.deadline):%d %b %Y, %H:%M}"
        return "—"

    @admin.display(description="Comment", boolean=True)
    def has_comment(self, obj):
        return bool(obj.comment.strip())


@admin.register(Student)
class StudentAdmin(AppendOrderMixin, ImagePreviewMixin, admin.ModelAdmin):
    # Listed by class, then file name (numbers numeric) — the portal's order.
    list_display = ("thumbnail", "name", "source_name", "school_class", "is_absentee", "image_status")
    list_editable = ("name",)
    list_filter = ("school_class__institution", "school_class", "is_absentee")
    list_select_related = ("school_class__institution",)
    list_per_page = 100
    search_fields = ("name", "source_name")
    fields = ("school_class", "name", "original", "source_name", "is_absentee", "submitted_at", "sort_order")
    readonly_fields = ("source_name", "submitted_at")
    ordering = ("school_class__institution", "school_class__sort_key", "school_class", "sort_key", "sort_order", "pk")
    autocomplete_fields = ("school_class",)
    actions = ["reprocess_images"]


# --------------------------------------------------------------------------- caption workspace


class CaptionItemForm(forms.ModelForm):
    """
    Re-tagging an item sends it back to the institution in that state, even
    an approved one: change "Requested" from For Title to For Approval once
    the edited photo carries the title, and the teacher sees it under Pending
    again — with the title box emptied, as the photo itself now shows it.
    Clearing the title of a submitted item reopens it the same way — it was
    uploaded For Title, so picking that tag again isn't a change by itself —
    and the teacher can write it afresh.

    "Unlock" does the same for any item, approved ones included, without
    touching the tag: the title is emptied and the item goes back to the state
    its tag asks for — For Title stays pending a title, For Approval waits for
    approval again. It's for a teacher who submitted or approved by mistake,
    even with no change to the wording, so clearing the title can't undo it.
    """

    unlock = forms.BooleanField(
        label="Unlock", required=False,
        help_text="Tick and save to empty the title and send the photo back to the institution, tag unchanged.")

    class Meta:
        model = CaptionItem
        fields = "__all__"

    def save(self, commit=True):
        item = super().save(commit=False)
        unlock = self.cleaned_data.get("unlock")
        retagged = "requested" in self.changed_data
        cleared = ("caption" in self.changed_data and not item.caption.strip()
                   and item.status == CaptionStatus.CORRECTED)
        if unlock:
            item.caption = ""
        if unlock or retagged or cleared:
            item.status = item.requested
            item.updated_at = timezone.now()
            # Back with the institution: the previous teacher's details no longer apply.
            item.action_by = item.action_by_phone = item.action_by_email = ""
            if item.status == CaptionStatus.NEEDS_APPROVAL and "caption" not in self.changed_data:
                item.caption = ""  # unless a new title was typed in the same save
        if commit:
            item.save()
            self.save_m2m()
        return item


class NaturalTitleFormSet(forms.models.BaseInlineFormSet):
    """
    Rows in file-name order: the title comes from the uploaded file's name, and
    plain DB ordering would put "IMG_10" before "IMG_2". Sorting in Python keeps
    numbers numeric — the same order the website's workspace shows.
    """

    def get_queryset(self):
        if not hasattr(self, "_natural_order"):
            self._natural_order = sorted(
                super().get_queryset(), key=lambda item: (natural_key(item.moment_title), item.pk))
        return self._natural_order


class CaptionItemInline(admin.TabularInline):
    """
    Every photo in the workspace as a row: image, the title Spectrum wrote and
    — once the teacher has acted — who did it. A teacher's correction rewrites
    the title in place, so there is one text per photo, always current.
    """

    model = CaptionItem
    form = CaptionItemForm
    formset = NaturalTitleFormSet
    fk_name = "workspace"
    extra = 0
    fields = ("image", "moment_title", "caption", "requested", "status", "unlock", "action_by",
              "action_by_phone", "action_by_email", "updated_at")
    readonly_fields = ("image", "status", "action_by", "action_by_phone", "action_by_email", "updated_at")
    ordering = ("sort_order", "pk")
    formfield_overrides = {
        models.TextField: {"widget": forms.Textarea(attrs={"rows": 3, "cols": 34})},
        models.CharField: {"widget": forms.TextInput(attrs={"size": 22})},
    }

    @admin.display(description="Photo")
    def image(self, obj):
        return thumb_html(obj, 84)

    def has_add_permission(self, request, obj=None):
        return False  # photos come in through the uploader below


@admin.register(CaptionWorkspace)
class CaptionWorkspaceAdmin(BulkUploadMixin, admin.ModelAdmin):
    # Class photographs go to the institution for titles (edited in the table
    # on this page — they have no admin list of their own); individual
    # (student) photographs come in as class folders, one class per folder.
    bulk_upload_targets = ("portal.captionitem", "portal.workspacestudent")
    inlines = (CaptionItemInline,)
    list_display = ("institution", "photo_count", "needs_caption", "awaiting", "corrected_count", "approved_count",
                    "created_at")
    list_select_related = ("institution",)
    search_fields = ("institution__name", "institution__short")
    autocomplete_fields = ("institution",)
    fields = ("institution", "notes")

    # ---- Workspace tools: export every class photograph to Excel, and one button
    # ---- that clears the workspace so a fresh batch can be uploaded.

    def get_urls(self):
        from django.urls import path

        return [
            path("<path:object_id>/delete-photos/", self.admin_site.admin_view(self.delete_photos),
                 name="portal_captionworkspace_delete_photos"),
            path("<path:object_id>/export-titles/", self.admin_site.admin_view(self.export_titles),
                 name="portal_captionworkspace_export_titles"),
            path("<path:object_id>/download-students/progress/",
                 self.admin_site.admin_view(self.download_students_progress),
                 name="portal_captionworkspace_download_students_progress"),
            path("<path:object_id>/download-students/", self.admin_site.admin_view(self.download_students),
                 name="portal_captionworkspace_download_students"),
            path("<path:object_id>/delete-class/", self.admin_site.admin_view(self.delete_class),
                 name="portal_captionworkspace_delete_class"),
            *super().get_urls(),
        ]

    def export_titles(self, request, object_id):
        """Every photo's S3 link with its title beside it, as an .xlsx download."""
        from django.http import HttpResponse
        from django.shortcuts import get_object_or_404
        from django.utils.text import slugify

        from apps.core.models import storage_url
        from apps.core.xlsx import workbook_bytes

        if not request.user.has_perm("portal.view_captionitem"):
            raise PermissionDenied
        workspace = get_object_or_404(CaptionWorkspace, pk=object_id)
        items = sorted(workspace.items.all(), key=lambda i: (natural_key(i.moment_title), i.pk))
        rows = [("File name", "Image (S3 link)", "Title", "Status", "Action by", "Mobile number", "Email",
                 "Updated")]
        for item in items:
            rows.append((
                item.source_name or item.moment_title,
                storage_url(item.web.name if item.web else ""),
                item.caption,
                item.get_status_display(),
                item.action_by,
                item.action_by_phone,
                item.action_by_email,
                timezone.localtime(item.updated_at).strftime("%d %b %Y, %H:%M"),
            ))
        content = workbook_bytes(rows, widths=(30, 85, 60, 14, 22, 16, 28, 18), sheet_name="Titles")
        filename = f"{slugify(str(workspace.institution)) or 'workspace'}-titles.xlsx"
        response = HttpResponse(
            content, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response

    def download_students(self, request, object_id):
        """The zip of one class's (or every class's) originals, from the pick
        under Individual Photographs. The page fetches it with a `progress`
        token, polls `download_students_progress` while it is packed, then
        shows the transfer itself; the plain link still works without it."""
        from django.http import JsonResponse
        from django.shortcuts import get_object_or_404, redirect

        workspace = get_object_or_404(CaptionWorkspace, pk=object_id)
        classes = SchoolClass.objects.filter(institution_id=workspace.institution_id).select_related("institution")
        choice = request.GET.get("class", "all")
        if choice != "all":
            classes = classes.filter(pk=int(choice) if choice.isdigit() else 0)
        token = _progress_token(request.GET.get("progress", ""))
        response = class_photos_zip(request, classes, zip_progress_key(request.user, token) if token else "")
        if response is None and token:
            return JsonResponse({"error": NOTHING_TO_DOWNLOAD}, status=404)
        return response or redirect("admin:portal_captionworkspace_change", workspace.pk)

    def download_students_progress(self, request, object_id):
        """How far the packing of the page's download has got: {done, total},
        or {} before it has started."""
        from django.core.cache import cache
        from django.http import JsonResponse

        if not request.user.has_perm("portal.view_student"):
            raise PermissionDenied
        token = _progress_token(request.GET.get("token", ""))
        state = cache.get(zip_progress_key(request.user, token)) if token else None
        response = JsonResponse(state or {})
        response["Cache-Control"] = "no-store"
        return response

    def delete_class(self, request, object_id):
        """The class picked under Individual Photographs — or, on "All
        classes", every class — with all its photos and names, from the
        "Delete photos" button beside Download."""
        from django.http import HttpResponseNotAllowed
        from django.shortcuts import get_object_or_404, redirect

        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        if not (request.user.has_perm("portal.delete_schoolclass") and request.user.has_perm("portal.delete_student")):
            raise PermissionDenied
        workspace = get_object_or_404(CaptionWorkspace, pk=object_id)
        classes = SchoolClass.objects.filter(institution_id=workspace.institution_id)
        pk = request.POST.get("group", "")
        if pk == "all":
            count, photos = classes.count(), Student.objects.filter(school_class__in=classes).count()
            classes.delete()  # students go with them; signals queue the S3 cleanup
            messages.success(request, f"Deleted all {count} class(es) and their {photos} photo(s).")
            return redirect("admin:portal_captionworkspace_change", workspace.pk)
        cls = classes.filter(pk=int(pk) if pk.isdigit() else 0).first()
        if cls is None:
            messages.warning(request, "That class is no longer there.")
        else:
            photos = cls.students.count()
            cls.delete()  # its students go with it; signals queue the S3 cleanup
            messages.success(request, f"Deleted class {cls.name} and its {photos} photo(s).")
        return redirect("admin:portal_captionworkspace_change", workspace.pk)

    def delete_photos(self, request, object_id):
        from django.http import HttpResponseNotAllowed
        from django.shortcuts import get_object_or_404, redirect

        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        if not request.user.has_perm("portal.delete_captionitem"):
            raise PermissionDenied
        workspace = get_object_or_404(CaptionWorkspace, pk=object_id)
        items = workspace.items.all()
        # Rows ticked in the table's Delete? column narrow it to just those.
        ids = [int(pk) for pk in request.POST.getlist("ids") if pk.isdigit()]
        if ids:
            items = items.filter(pk__in=ids)
        count, _ = items.delete()  # signals queue the S3 cleanup
        which = "selected " if ids else ""
        messages.success(request, f"Deleted {count} {which}class photograph(s) from {workspace}.")
        return redirect("admin:portal_captionworkspace_change", workspace.pk)

    def render_change_form(self, request, context, add=False, change=False, form_url="", obj=None):
        from django.urls import reverse

        context["bulk_tools_target"] = "portal.captionitem"
        if obj is not None and obj.pk:
            count = obj.items.count()
            if count and request.user.has_perm("portal.view_captionitem"):
                context["bulk_export_url"] = reverse("admin:portal_captionworkspace_export_titles",
                                                     args=[obj.pk])
            if count and request.user.has_perm("portal.delete_captionitem"):
                context["bulk_delete_all_url"] = reverse("admin:portal_captionworkspace_delete_photos",
                                                         args=[obj.pk])
                context["bulk_delete_all_count"] = count
                context["bulk_delete_prefix"] = "items"  # the inline formset's prefix (CaptionItem related_name)
        return super().render_change_form(request, context, add, change, form_url, obj)

    def get_queryset(self, request):
        ready = Q(items__image_status=ImageStatus.READY)
        return super().get_queryset(request).annotate(
            photos=Count("items", filter=ready),
            n_caption=Count("items", filter=ready & Q(items__status=CaptionStatus.NEEDS_CAPTION)),
            n_waiting=Count("items", filter=ready & Q(
                items__status=CaptionStatus.NEEDS_APPROVAL)),
            n_corrected=Count("items", filter=ready & Q(items__status=CaptionStatus.CORRECTED)),
            n_approved=Count("items", filter=ready & Q(items__status=CaptionStatus.APPROVED)),
        )

    def get_readonly_fields(self, request, obj=None):
        return ("institution",) if obj else ()  # one workspace per institution; never re-pointed

    @admin.display(description="Photos", ordering="photos")
    def photo_count(self, obj):
        return obj.photos

    @admin.display(description="Titled", ordering="n_caption")
    def needs_caption(self, obj):
        return obj.n_caption

    @admin.display(description="Pending", ordering="n_waiting")
    def awaiting(self, obj):
        return obj.n_waiting

    @admin.display(description="Submitted", ordering="n_corrected")
    def corrected_count(self, obj):
        return obj.n_corrected

    @admin.display(description="Approved", ordering="n_approved")
    def approved_count(self, obj):
        return obj.n_approved


# --------------------------------------------------------------------------- institution credentials (access emails)


@admin.register(PortalAccessEmail)
class PortalAccessEmailAdmin(admin.ModelAdmin):
    """Every sign-in: an email that unlocks an institution's portal, with the
    username and password that sign in through it, readable by the team."""

    form = AccessEmailForm
    list_display = ("email", "institution", "username", "password_shown", "note", "created_at")
    list_filter = ("institution",)
    list_select_related = ("institution",)
    search_fields = ("email", "username", "note", "institution__name")
    autocomplete_fields = ("institution",)
    fields = ("institution", "email", "username", "new_password", "password_set", "note")
    readonly_fields = ("password_set",)
    actions = ["sign_out_everywhere"]

    @admin.display(description="Password set?")
    def password_set(self, obj):
        return password_status(obj)

    @admin.display(description="Password")
    def password_shown(self, obj):
        return password_display(obj)

    @admin.action(description="Sign out of the portal everywhere")
    def sign_out_everywhere(self, request, queryset):
        count = queryset.update(token_version=F("token_version") + 1)
        messages.success(request, f"Signed {count} sign-in(s) out of the portal on every device.")


# --------------------------------------------------------------------------- Spectrum team portal access


def _portal_permission():
    return Permission.objects.get(content_type__app_label="portal", codename=SPECTRUM_PORTAL_CODENAME)


class PortalAccessUserForm(UserAdmin.form):
    portal_access = forms.BooleanField(
        label="Institution portal access", required=False,
        help_text="Lets this user sign in to the website's institution portal with this username and password, as "
                  "the Spectrum team, and open every institution. Superusers always can.")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["portal_access"].initial = self.instance.user_permissions.filter(
                content_type__app_label="portal", codename=SPECTRUM_PORTAL_CODENAME).exists()


class PortalAccessUserAdmin(UserAdmin):
    """The Users table, with the Spectrum team's portal access beside the rest
    of what a user may do (it replaces the old Portal logins table)."""

    form = PortalAccessUserForm
    list_display = (*UserAdmin.list_display, "portal_access")
    fieldsets = (
        UserAdmin.fieldsets[0],
        UserAdmin.fieldsets[1],
        ("Institution portal", {"fields": ("portal_access",)}),
        *UserAdmin.fieldsets[2:],
    )

    @admin.display(description="Portal access", boolean=True)
    def portal_access(self, obj):
        from .auth import has_spectrum_access

        return has_spectrum_access(obj)

    def save_related(self, request, form, formsets, change):
        # After the permissions list is saved, so the tick box has the last word.
        super().save_related(request, form, formsets, change)
        if "portal_access" in form.cleaned_data:
            permission = _portal_permission()
            if form.cleaned_data["portal_access"]:
                form.instance.user_permissions.add(permission)
            else:
                form.instance.user_permissions.remove(permission)


User = get_user_model()
if admin.site.is_registered(User):
    admin.site.unregister(User)
admin.site.register(User, PortalAccessUserAdmin)
