from django.contrib import admin, messages
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html, format_html_join

from .models import Snapshot, Task
from .tasks import REGISTRY

admin.site.unregister(Group)


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("name", "args", "status", "attempts", "run_after", "short_error")
    list_filter = ("status", "name")
    readonly_fields = ("name", "args", "status", "attempts", "max_attempts", "run_after", "last_error", "created_at")
    actions = ["retry"]

    def has_add_permission(self, request):
        return False

    @admin.display(description="Error")
    def short_error(self, obj):
        return obj.last_error.strip().splitlines()[-1][:120] if obj.last_error else ""

    @admin.action(description="Retry selected tasks")
    def retry(self, request, queryset):
        count = queryset.filter(name__in=REGISTRY).update(
            status=Task.QUEUED, attempts=0, run_after=timezone.now())
        messages.success(request, f"Queued {count} task(s) again.")


@admin.register(Snapshot)
class SnapshotAdmin(admin.ModelAdmin):
    """Proof of what institutions locked on the portal, emailed to the teacher
    too. Read-only: a record that could be edited would prove nothing."""

    list_display = ("reference", "created_at", "kind", "institution_name", "subject", "action", "name", "email",
                    "emailed")
    list_filter = ("kind", "institution", ("emailed_at", admin.EmptyFieldListFilter))
    search_fields = ("reference", "subject", "name", "email", "phone", "institution_name")
    date_hierarchy = "created_at"
    actions = ["resend"]
    fields = ("reference", "created_at", "kind", "action", "institution_name", "subject", "name", "phone", "email",
              "portal_login", "ip_address", "user_agent", "what_was_locked", "pdf_link", "pdf_sha256", "emailed_at",
              "email_error")
    readonly_fields = fields

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False  # viewing still works (view permission)

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser

    @admin.display(description="Emailed", boolean=True)
    def emailed(self, obj):
        return obj.emailed_at is not None if obj.email else None

    @admin.display(description="What was locked")
    def what_was_locked(self, obj):
        content = obj.content or {}
        if content.get("type") == "caption":
            rows = [("Title", content.get("title", "")), ("Status", content.get("status", "")),
                    ("Photo", content.get("photo", "")), ("File", content.get("fileName", ""))]
            if "sentForApproval" in content:
                rows.append(("Sent for approval as", content["sentForApproval"]))
        else:
            rows = [(s.get("fileName") or f"Student {s.get('id')}", s.get("name", ""))
                    for s in content.get("students", [])]
            if content.get("comment"):
                rows.append(("Comment", content["comment"]))
        return format_html_join("", "<div><b>{}</b>: {}</div>", rows) or "—"

    @admin.display(description="PDF")
    def pdf_link(self, obj):
        if not obj.pdf:
            return "Being made…"
        return format_html('<a href="{}">Download {}.pdf</a>',
                           reverse("admin:core_snapshot_pdf", args=[obj.pk]), obj.reference)

    def get_urls(self):
        return [path("<int:pk>/pdf/", self.admin_site.admin_view(self.pdf_view), name="core_snapshot_pdf"),
                *super().get_urls()]

    def pdf_view(self, request, pk):
        if not self.has_view_permission(request):
            raise PermissionDenied
        snapshot = get_object_or_404(Snapshot, pk=pk)
        if not snapshot.pdf:
            raise Http404
        return FileResponse(snapshot.pdf.open("rb"), as_attachment=True, filename=f"{snapshot.reference}.pdf",
                            content_type="application/pdf")

    @admin.action(description="Email the record to the teacher again")
    def resend(self, request, queryset):
        from apps.core.tasks import enqueue

        emails = set(queryset.exclude(email="").values_list("email", flat=True))
        queryset.exclude(email="").update(emailed_at=None, email_error="")
        for email in emails:
            enqueue("portal.email_snapshots", email)
        messages.success(request, f"Emailing again to {len(emails)} address(es).")
