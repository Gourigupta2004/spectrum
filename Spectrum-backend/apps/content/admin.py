from django import forms
from django.conf import settings
from django.contrib import admin
from django.core.files.uploadedfile import UploadedFile
from django.utils import timezone
from django.utils.html import format_html, format_html_join

from apps.core.admin_tools import BulkUploadMixin, ImagePreviewMixin, SingletonAdmin, thumb_html

from .models import (
    AboutPage, Capability, ContactDetail, ContactPage, Enquiry, EventsPage, Faq, GalleryPage, HeroSlide, HomePage,
    HelpGuide, IdCardPage, IdCardType, LanyardColour, PortalPage, Service, SiteSettings, Stat, StoryBlock, TieUp,
)

SEO = ("Search & sharing", {"classes": ("collapse",),
                            "fields": ("seo_title", "seo_description", "og_title", "og_description")})


class OrderedInline(admin.TabularInline):
    extra = 0
    ordering = ("sort_order", "pk")


class ImageInline(ImagePreviewMixin, OrderedInline):
    pass


@admin.register(SiteSettings)
class SiteSettingsAdmin(SingletonAdmin):
    fieldsets = (
        ("Logo & intro video", {"fields": ("logo_light", "logo_mark", "favicon", "intro_video_webm",
                                           "intro_video_mp4", "intro_audio", "session_audio", "intro_skip_label")}),
        ("Navigation", {"fields": ("nav_home", "nav_events", "nav_about", "nav_contact", "nav_id_card",
                                       "nav_portal", "nav_help")}),
        ("Footer", {"description": "Quick links use the Navigation labels above; the logo is the light logo.",
                    "fields": ("footer_tagline", "footer_description", "footer_links_heading",
                               "footer_contact_heading", "footer_email", "footer_phone", "footer_instagram_url",
                               "footer_youtube_url", "footer_facebook_url", "footer_copyright")}),
        ("GST & service charge", {
            "description": "Added on top of every price paid on the website, photos and videos and duplicate ID "
                           "cards alike: e.g. ₹250 with 8% GST and 3.6% service charge is ₹279 in all, and "
                           "Razorpay charges ₹279. Each is a percentage of the price, rounded to the nearest "
                           "rupee. Orders and requests already made keep the amounts they were made with.",
            "fields": ("gst_percent", "service_charge_percent")}),
        ("Parent verification", {
            "description": "Asked before an institution's events or photos are shown. Each institution's "
                           "username and password are set on the institution (Parent access).",
            "fields": ("parent_gate_eyebrow", "parent_gate_title", "parent_gate_body", "parent_gate_username",
                       "parent_gate_password", "parent_gate_button", "parent_gate_error",
                       "parent_gate_unavailable", "parent_gate_cancel", "parent_gate_locked_label")}),
        ("Default search & sharing", {"fields": ("seo_title", "seo_description", "og_title", "og_description")}),
        ("Error pages", {"classes": ("collapse",), "fields": ("not_found_title", "not_found_body",
                                                             "not_found_cta", "error_title", "error_body",
                                                             "error_retry")}),
    )


class HeroSlideInline(ImageInline):
    model = HeroSlide
    fields = ("original", "caption", "sort_order")


class StatInline(OrderedInline):
    model = Stat
    fields = ("value", "suffix", "label", "source", "sort_order")


class ServiceInline(OrderedInline):
    model = Service
    fields = ("label", "sort_order")


@admin.register(HomePage)
class HomePageAdmin(BulkUploadMixin, SingletonAdmin):
    bulk_upload_targets = ("content.heroslide",)
    inlines = [HeroSlideInline, StatInline, ServiceInline]
    fieldsets = (
        ("Hero", {"fields": ("hero_title", "hero_subtitle")}),
        ("Sections", {"fields": ("search_placeholder", "institutions_heading", "services_heading",
                                 "services_subtitle", "featured_heading", "featured_cta", "featured_count")}),
        SEO,
    )


class CapabilityInline(OrderedInline):
    model = Capability
    fields = ("label", "sort_order")


class StoryInline(ImageInline):
    model = StoryBlock
    fields = ("original", "title", "body", "alt", "sort_order")


class TieUpInline(ImageInline):
    model = TieUp
    fields = ("original", "name", "note", "sort_order")


class FaqInline(OrderedInline):
    model = Faq
    fields = ("question", "answer", "sort_order")


@admin.register(AboutPage)
class AboutPageAdmin(BulkUploadMixin, SingletonAdmin):
    bulk_upload_targets = ("content.tieup",)
    inlines = [CapabilityInline, StoryInline, TieUpInline, FaqInline]
    fieldsets = (
        ("Copy", {"fields": ("back_label", "lead_line", "pull_quote", "tieups_heading", "tieups_subtitle",
                             "faqs_heading")}),
        ("Our story ticker", {"description": "The slim band above the tie-ups where the story text rises and "
                                             "fades away. One line per sentence.",
                              "fields": ("ticker_heading", "ticker_text")}),
        SEO,
    )


class ContactDetailInline(OrderedInline):
    model = ContactDetail
    fields = ("icon", "label", "value", "sort_order")


@admin.register(ContactPage)
class ContactPageAdmin(SingletonAdmin):
    inlines = [ContactDetailInline]
    fieldsets = (
        ("Heading", {"fields": ("back_label", "title", "subtitle")}),
        ("Form", {"fields": ("name_placeholder", "email_placeholder", "phone_placeholder",
                             "institution_placeholder", "service_placeholder", "other_service_option",
                             "other_service_placeholder", "message_placeholder", "submit_label",
                             "success_message")}),
        ("Details panel", {"fields": ("details_heading", "reply_note")}),
        SEO,
    )


@admin.register(EventsPage)
class EventsPageAdmin(SingletonAdmin):
    fieldsets = (
        (None, {"fields": ("back_label", "title", "empty_state", "photos_label", "price_prefix")}),
        ("Browse institutions step", {"fields": ("browse_title", "browse_subtitle", "browse_events_template")}),
        ("Search", {"fields": ("search_placeholder", "search_empty")}),
        ("Filters", {"description": "The type chips (Schools, Colleges, …) are edited under "
                                    "Catalog → Institution types.",
                     "fields": ("filter_all", "filter_recent", "filter_popular")}),
        SEO,
    )


@admin.register(GalleryPage)
class GalleryPageAdmin(SingletonAdmin):
    fieldsets = (
        ("Gallery", {"fields": ("seo_title_template", "seo_description_template", "back_label", "watermark_text",
                                "select_label", "selected_label")}),
        ("Selection bar", {"fields": ("selection_one", "selection_many", "selection_mixed",
                                      "bundle_selected", "bundle_button",
                                      "bundle_button_no_saving", "pay_cta")}),
        ("GST & service charge lines", {
            "description": "The percentages themselves are set in Site settings.",
            "fields": ("price_label", "gst_label", "service_charge_label")}),
        ("Checkout", {"fields": ("summary_heading", "bundle_line", "total_label", "name_placeholder",
                                 "whatsapp_placeholder", "whatsapp_hint", "email_placeholder", "email_hint",
                                 "contact_required", "pay_button", "checkout_error", "not_for_sale_message")}),
        ("After payment", {"fields": ("success_title", "success_body_whatsapp", "success_body_email",
                                      "success_note", "success_back")}),
    )


class IdCardTypeInline(OrderedInline):
    model = IdCardType
    fields = ("label", "sort_order")
    verbose_name_plural = "type of card — the dropdown's choices"


class LanyardColourInline(OrderedInline):
    model = LanyardColour
    fields = ("label", "sort_order")
    verbose_name_plural = "color of lanyard — the dropdown's choices"


@admin.register(IdCardPage)
class IdCardPageAdmin(SingletonAdmin):
    inlines = [IdCardTypeInline, LanyardColourInline]
    fieldsets = (
        ("Heading", {"fields": ("back_label", "title", "subtitle")}),
        ("Form", {"description": "Which institutions are listed, and at what price, is set on each institution "
                                 "under ID cards.",
                  "fields": ("name_placeholder", "class_placeholder", "admission_no_placeholder",
                             "card_type_placeholder", "lanyard_placeholder", "institution_placeholder", "email_placeholder", "phone_placeholder", "price_label",
                             "price_hint", "submit_label", "pay_button", "checkout_error", "unavailable_message")}),
        ("GST & service charge lines", {
            "description": "Shown under the price once a school is chosen. The percentages themselves are set "
                           "in Site settings.",
            "fields": ("subtotal_label", "gst_label", "service_charge_label", "total_label")}),
        ("After payment", {"fields": ("success_title", "success_body", "success_again")}),
        ("Guidelines popup", {"fields": ("guidelines_title", "guidelines_intro", "guidelines_points",
                                         "guidelines_outro", "guidelines_link", "guidelines_dismiss")}),
        SEO,
    )


@admin.register(PortalPage)
class PortalPageAdmin(SingletonAdmin):
    fieldsets = (
        ("Access & sign-in", {"fields": ("access_eyebrow", "access_title", "access_subtitle", "access_placeholder",
                                          "access_button", "access_error", "access_change", "login_eyebrow",
                                          "login_subtitle", "login_title", "login_id_placeholder",
                                          "login_password_placeholder", "login_button", "login_error",
                                          "signed_in_as", "sign_out")}),
        ("Workspace", {"fields": ("workspace_title", "workspace_subtitle", "events_card_title", "events_card_copy",
                                  "students_card_title", "students_card_copy", "idcards_card_title",
                                  "idcards_card_copy", "idcards_card_badge")}),
        ("Caption workspace", {"fields": ("captions_title", "captions_empty_all", "captions_empty_pending",
                                          "captions_empty_submitted", "captions_empty_approved", "locked_title",
                                          "locked_body")}),
        ("Class photographs guidelines popup", {"fields": (
            "guidelines_title", "guidelines_intro", "guidelines_points", "guidelines_outro", "guidelines_prompt",
            "guidelines_link", "guidelines_dismiss")}),
        ("Approval guidelines popup", {
            "description": "Shown instead of the guidelines above when a teacher opens a Class Photographs photo "
                           "that is waiting For Approval, from the link beside its status tag.",
            "fields": (
                "approval_guidelines_title", "approval_guidelines_intro", "approval_guidelines_points",
                "approval_guidelines_outro", "approval_guidelines_prompt", "approval_guidelines_link",
                "approval_guidelines_dismiss")}),
        ("Individual photographs guidelines popup", {"fields": (
            "roster_guidelines_title", "roster_guidelines_intro", "roster_guidelines_points",
            "roster_guidelines_outro", "roster_guidelines_link", "roster_guidelines_dismiss")}),
        ("Individual photos TTL", {"fields": ("class_edit_hours",)}),
        ("Students", {"fields": ("classes_subtitle", "roster_title", "student_placeholder")}),
    )


class HelpGuideForm(forms.ModelForm):
    class Meta:
        model = HelpGuide
        fields = ("pdf",)
        widgets = {"pdf": forms.FileInput(attrs={"accept": "application/pdf,.pdf"})}

    def clean_pdf(self):
        from .guide import parse_guide

        upload = self.cleaned_data.get("pdf")
        if not isinstance(upload, UploadedFile):
            return upload  # nothing new chosen: the guide on the site stays
        if not upload.name.lower().endswith(".pdf"):
            raise forms.ValidationError("Choose a PDF file.")
        if upload.size > settings.UPLOAD_MAX_BYTES:
            raise forms.ValidationError(
                f"This file is too large (the limit is {settings.UPLOAD_MAX_BYTES // (1024 * 1024)} MB).")
        # Read before anything is saved, so a PDF that can't be shown changes nothing.
        self.parsed = parse_guide(upload)
        upload.seek(0)
        return upload


@admin.register(HelpGuide)
class HelpGuideAdmin(SingletonAdmin):
    form = HelpGuideForm
    readonly_fields = ("on_the_website",)
    fieldsets = (
        ("User guide", {
            "description": "The website's Help page is this PDF: its wording, its steps and its screenshots. "
                           "Nothing is typed in here. When the guide changes, upload the new PDF and save; the "
                           "page follows it. Keep the guide's layout (a page per step headed “STEP 01 | …”, "
                           "notes starting IMPORTANT or CAUTION), so the page can be read from it.",
            "fields": ("pdf", "on_the_website")}),
    )

    @admin.display(description="On the website now")
    def on_the_website(self, obj):
        parts = (obj.content or {}).get("parts") or []
        if not parts:
            return "No PDF uploaded yet: the Help page shows the guide the website was built with."
        steps = sum(len(part["steps"]) for part in parts)
        missing = [step["number"] for part in parts for step in part["steps"] if not step.get("image")]
        rows = format_html_join("", "<li>Part {} — {} ({}, {} steps)</li>", (
            (part["letter"], part["title"], part["range"], len(part["steps"])) for part in parts))
        return format_html(
            "{} parts, {} steps, read from <a href=\"{}\" target=\"_blank\">{}</a> on {}."
            "<ul style=\"margin:.5em 0 0 1.2em\">{}</ul>{}",
            len(parts), steps, obj.pdf.url if obj.pdf else "#", (obj.pdf.name or "").rsplit("/", 1)[-1],
            timezone.localtime(obj.read_at).strftime("%d %b %Y, %H:%M"), rows,
            format_html("<p>No screenshot was found for step(s) {}.</p>", ", ".join(missing)) if missing else "")

    def save_model(self, request, obj, form, change):
        from .guide import store_guide

        parsed = getattr(form, "parsed", None)
        if parsed is None:
            return super().save_model(request, obj, form, change)
        old_pdf = HelpGuide.load().pdf.name
        store_guide(obj, parsed)
        if old_pdf and old_pdf != obj.pdf.name:
            obj.pdf.storage.delete(old_pdf)
        self.message_user(request, f"The Help page now shows this guide: {len(parsed.content['parts'])} parts, "
                                   f"{parsed.steps} steps.")


@admin.register(Enquiry)
class EnquiryAdmin(admin.ModelAdmin):
    list_display = ("name", "institution", "service", "email", "phone", "created_at", "handled")
    list_editable = ("handled",)
    list_filter = ("handled",)
    search_fields = ("name", "institution", "email", "phone", "message")
    readonly_fields = ("name", "email", "phone", "institution", "service", "message", "ip", "created_at")
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False


# Keep the thumbnail helper importable for other admins.
__all__ = ["thumb_html"]
