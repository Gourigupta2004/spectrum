"""
Everything on the public site: page copy, the navbar and the footer.

Text fields default to the copy the site shipped with, so a fresh database already
renders the current site. Wrap a word in [brackets] to paint it with the Spectrum
gradient, e.g. "Every Moment, [Yours] Forever".
"""

from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.core.models import ProcessedImage, SingletonModel

BRACKET_HELP = "Wrap words in [brackets] to show them in the Spectrum gradient."


def line(default: str, max_length: int = 200, help_text: str = "") -> models.CharField:
    return models.CharField(max_length=max_length, default=default, blank=True, help_text=help_text)


def para(default: str, help_text: str = "") -> models.TextField:
    return models.TextField(default=default, blank=True, help_text=help_text)


def percent(verbose_name: str, help_text: str) -> models.DecimalField:
    return models.DecimalField(verbose_name, max_digits=5, decimal_places=2, default=Decimal("0"),
                               help_text=help_text,
                               validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))])


def percent_of(rupees: int, rate: Decimal) -> int:
    """rate% of a whole-rupee amount, rounded half up to whole rupees. Integer
    arithmetic, mirrored exactly by the website's checkout (chargeOf)."""
    hundredths = int(rate * 100)
    return (rupees * hundredths + 5000) // 10000


def checkout_charges(subtotal: int) -> tuple[int, int]:
    """(GST, service charge) in rupees on a price in rupees, at the rates in Site settings.
    Both are on the price itself."""
    site = SiteSettings.load()
    return percent_of(subtotal, site.gst_percent), percent_of(subtotal, site.service_charge_percent)


def charge_rates() -> dict:
    """The rates as the website's checkouts take them."""
    site = SiteSettings.load()
    return {"gstPercent": float(site.gst_percent), "serviceChargePercent": float(site.service_charge_percent)}


class Seo(models.Model):
    seo_title = line("")
    seo_description = models.TextField(blank=True, default="")
    og_title = line("", help_text="Title when shared on WhatsApp or social media. Blank uses the page title.")
    og_description = models.TextField(blank=True, default="")

    class Meta:
        abstract = True

    def seo(self) -> dict:
        return {
            "title": self.seo_title,
            "description": self.seo_description,
            "ogTitle": self.og_title or self.seo_title,
            "ogDescription": self.og_description or self.seo_description,
        }


class Ordered(models.Model):
    sort_order = models.PositiveIntegerField("order", default=0, db_index=True)

    class Meta:
        abstract = True
        ordering = ["sort_order", "pk"]


# --------------------------------------------------------------------------- site


def site_upload(instance, filename):
    return f"site/{filename}"


class SiteSettings(SingletonModel):
    logo_light = models.FileField("logo (light, for dark backgrounds)", upload_to=site_upload, blank=True)
    logo_mark = models.FileField("logo mark (small screens)", upload_to=site_upload, blank=True)
    favicon = models.FileField(upload_to=site_upload, blank=True)
    intro_video_webm = models.FileField("intro video (WebM)", upload_to=site_upload, blank=True)
    intro_video_mp4 = models.FileField("intro video (MP4)", upload_to=site_upload, blank=True)
    intro_audio = models.FileField("intro sound (MP3)", upload_to=site_upload, blank=True,
                                   help_text="Plays with the brand intro. Browsers only allow sound after the "
                                             "visitor has interacted, so it may start on their first tap/click.")
    intro_skip_label = line("Skip", 40)
    session_audio = models.FileField("background music (MP3)", upload_to=site_upload, blank=True,
                                     help_text="Soft loop that plays through the visit, starting a beat after "
                                               "the intro. Visitors can mute it from the navbar.")

    nav_home = line("Home", 40, help_text="Used in the footer; the navbar shows the logo instead.")
    nav_events = line("Events", 40)
    nav_about = line("About Us", 40)
    nav_contact = line("Contact", 40)
    nav_id_card = line("ID Card", 40, help_text="Navbar link to the duplicate ID card page.")
    nav_portal = line("Institution Portal", 40, help_text="Navbar link to the institution portal.")
    nav_help = line("Help", 40, help_text="Navbar link to the user guide for institutions.")

    # Footer. Its quick links reuse the navigation labels above.
    footer_tagline = line("Imagination That Works", 120, help_text="Under the logo.")
    footer_description = para("Premium photography and videography for institutions across India.")
    footer_links_heading = line("Quick Links", 60)
    footer_contact_heading = line("Contact", 60)
    footer_email = models.EmailField("email", blank=True, default="spectrum.support2026@gmail.com",
                                     help_text="Blank hides it.")
    footer_phone = line("", 40, help_text="Blank hides it.")
    footer_instagram_url = models.URLField("Instagram link", blank=True, default="", help_text="Blank hides the icon.")
    footer_youtube_url = models.URLField("YouTube link", blank=True, default="", help_text="Blank hides the icon.")

    # Everything paid on the website: photos and videos, and duplicate ID cards.
    gst_percent = percent("GST %", "Added on top of the price at checkout, e.g. 18. 0 for none.")
    service_charge_percent = percent("service charge %", "Added on top of the price at checkout, e.g. 3.6. "
                                                         "0 for none.")
    footer_facebook_url = models.URLField("Facebook link", blank=True, default="", help_text="Blank hides the icon.")
    footer_copyright = line("© {year} Spectrum. All rights reserved.",
                            help_text="{year} becomes the current year.")

    seo_title = line("Spectrum — Every Moment, Yours Forever")
    seo_description = para("Spectrum captures school and college events across India.")
    og_title = line("Spectrum — Every Moment, Yours Forever")
    og_description = para("Premium school and college event photography.")

    not_found_title = line("Page not found")
    not_found_body = para("The page you're looking for doesn't exist or has been moved.")
    not_found_cta = line("Go home", 60)
    error_title = line("This page didn't load")
    error_body = para("Something went wrong on our end. You can try refreshing or head back home.")
    error_retry = line("Try again", 60)

    # The parents' verification, asked before an institution's events or photos are shown.
    parent_gate_eyebrow = line("Parent verification", 60)
    parent_gate_title = line("Verify to see the photos", 120)
    parent_gate_body = para(
        "To protect students' privacy, {institution}'s events are open only to its parents. Enter the username "
        "and password your institution gave you.",
        help_text="{institution} is filled in with the institution's name.")
    parent_gate_username = line("Username", 60)
    parent_gate_password = line("Password", 60)
    parent_gate_button = line("Verify & view events", 60)
    parent_gate_error = line("That username or password isn't right. Please check with {institution}.")
    parent_gate_unavailable = para(
        "{institution} hasn't set up parent access yet. Please ask the institution for the username and password.")
    parent_gate_cancel = line("Not now", 40)
    parent_gate_locked_label = line("Verify to view", 40, help_text="On the blurred event cards.")

    class Meta:
        verbose_name = "site settings"
        verbose_name_plural = "site settings"


# --------------------------------------------------------------------------- home


class HomePage(Seo, SingletonModel):
    seo_title = line("Spectrum — School & College Event Photography")
    seo_description = para(
        "Spectrum captures the events that define institutions. Browse protected galleries, choose your photos, "
        "and own your memories in full resolution."
    )
    og_title = line("Spectrum — Every Moment, Yours Forever")
    og_description = para("Premium event photography for schools and colleges. Browse, choose, and own your memories.")
    hero_title = line("Every Moment, [Yours] Forever", help_text=BRACKET_HELP)
    hero_subtitle = para("Spectrum captures the moments for institutions. Browse, choose, and own your memories.")
    search_placeholder = line("Click here to browse institutions…",
                              help_text="Label on the search-bar-styled button that opens the institutions page.")
    institutions_heading = line("Browse by Institution")
    services_heading = line("Our Services")
    services_subtitle = para("We provide professional coverage.")
    featured_heading = line("Recently Captured")
    featured_cta = line("View All Events", 60)
    featured_count = models.PositiveSmallIntegerField("events to feature", default=6)

    class Meta:
        verbose_name = "home page"


class HeroSlide(Ordered, ProcessedImage):
    VARIANTS = {"web": 1200, "thumb": 400}

    page = models.ForeignKey(HomePage, default=1, on_delete=models.CASCADE, related_name="hero_slides", editable=False)
    caption = line("")

    class Meta(Ordered.Meta):
        verbose_name = "hero slide"

    def __str__(self):
        return self.caption or f"Slide {self.pk}"


class Stat(Ordered):
    EVENTS, INSTITUTIONS, PHOTOS = "events", "institutions", "photos"
    SOURCES = [
        ("", "Nothing — show the number as is"),
        (EVENTS, "Published events"),
        (INSTITUTIONS, "Published institutions"),
        (PHOTOS, "Photos delivered (paid orders)"),
    ]

    page = models.ForeignKey(HomePage, default=1, on_delete=models.CASCADE, related_name="stats", editable=False)
    value = models.PositiveIntegerField(help_text="Base number. The live count, if chosen, is added on top.")
    suffix = models.CharField(max_length=10, blank=True, help_text='Shown after the number, e.g. "+".')
    label = models.CharField(max_length=80)
    source = models.CharField("add live count of", max_length=12, choices=SOURCES, default="", blank=True,
                              help_text="The number grows by itself as the platform delivers more.")

    class Meta(Ordered.Meta):
        verbose_name = "stat"

    def __str__(self):
        return self.label


class Service(Ordered):
    page = models.ForeignKey(HomePage, default=1, on_delete=models.CASCADE, related_name="services", editable=False)
    label = models.CharField(max_length=120)

    class Meta(Ordered.Meta):
        verbose_name = "service"

    def __str__(self):
        return self.label


# --------------------------------------------------------------------------- about


class AboutPage(Seo, SingletonModel):
    seo_title = line("About Us — Spectrum")
    seo_description = para(
        "Established in 1980, Spectrum has spent nearly five decades photographing the institutions of the NCR — "
        "from film to digital, all in-house."
    )
    og_title = line("About Us — Spectrum")
    og_description = para("Nearly five decades of experience, precision, and trust in institutional photography.")
    back_label = line("Home", 40)
    lead_line = para(
        "Established in 1980 — Nearly [Five Decades] of Experience, Precision, and Trust.", BRACKET_HELP
    )
    pull_quote = para(
        "[Technology] has changed. [Photography] has evolved. Our [commitment] to quality remains constant.",
        BRACKET_HELP,
    )
    ticker_heading = line("Our [Story]", 80, help_text=BRACKET_HELP)
    ticker_text = para(
        "In 1980, a single camera and a belief: every institution's moments deserve to be kept beautifully.\n"
        "We began in the darkrooms of Delhi, printing school annual days frame by frame.\n"
        "Film gave way to digital; our standards never did.\n"
        "Four decades on, the same families recognise us at the school gate.\n"
        "Every event we cover is edited, curated and delivered entirely in-house.\n"
        "Because a photograph is not a file — it is the day itself, kept safe.\n"
        "Spectrum — imagination that works, since 1980.",
        help_text="The slowly rising story above the tie-ups. Each line scrolls past on its own; "
                  "wrap words in [brackets] for the gradient.",
    )
    tieups_heading = line("Our Tie-Ups")
    tieups_subtitle = para("Decades-long relationships with the institutions we're proud to call partners.")
    faqs_heading = line("FAQs")

    class Meta:
        verbose_name = "about page"


class Capability(Ordered):
    page = models.ForeignKey(AboutPage, default=1, on_delete=models.CASCADE, related_name="capabilities", editable=False)
    label = models.CharField(max_length=120)

    class Meta(Ordered.Meta):
        verbose_name_plural = "capabilities"

    def __str__(self):
        return self.label


class StoryBlock(Ordered, ProcessedImage):
    VARIANTS = {"web": 1200, "thumb": 400}

    page = models.ForeignKey(AboutPage, default=1, on_delete=models.CASCADE, related_name="story", editable=False)
    title = models.CharField(max_length=120)
    body = models.TextField()
    alt = models.CharField("image description", max_length=200, blank=True)

    class Meta(Ordered.Meta):
        verbose_name = "story section"

    def __str__(self):
        return self.title


class TieUp(Ordered, ProcessedImage):
    VARIANTS = {"web": 480, "thumb": 200}

    page = models.ForeignKey(AboutPage, default=1, on_delete=models.CASCADE, related_name="tie_ups", editable=False)
    name = models.CharField(max_length=160)
    note = models.CharField("line under the name", max_length=120, blank=True,
                            help_text='Shown as written, e.g. "Tied up for 15+ years". Blank shows nothing.')

    class Meta(Ordered.Meta):
        verbose_name = "tie-up"

    def __str__(self):
        return self.name


class Faq(Ordered):
    page = models.ForeignKey(AboutPage, default=1, on_delete=models.CASCADE, related_name="faqs", editable=False)
    question = models.CharField(max_length=300)
    answer = models.TextField()

    class Meta(Ordered.Meta):
        verbose_name = "FAQ"

    def __str__(self):
        return self.question


# --------------------------------------------------------------------------- contact


class ContactPage(Seo, SingletonModel):
    seo_title = line("Contact Spectrum — Book Event Photography")
    seo_description = para(
        "Talk to Spectrum about covering your school or college event. Email, WhatsApp or send us a message "
        "and we'll plan the shoot."
    )
    og_title = line("Contact Spectrum")
    og_description = para("Get in touch with Spectrum for school and college event photography in India.")
    back_label = line("Home", 40)
    title = line("Get In [Touch]", help_text=BRACKET_HELP)
    subtitle = para("Planning an annual day, fest or graduation? Tell us the date and we'll take it from there.")
    name_placeholder = line("Your Name")
    email_placeholder = line("Email Address")
    phone_placeholder = line("Phone Number")
    institution_placeholder = line("Institution")
    service_placeholder = line("Services")
    other_service_option = line("Other", 60)
    other_service_placeholder = line("Tell us which service you need")
    message_placeholder = line("Tell us about your event")
    submit_label = line("Send Message", 60)
    success_message = para("Thank you. We'll get back to you within one working day.")
    details_heading = line("Reach us directly")
    reply_note = para(
        "We reply to every enquiry within one working day. For an event happening this week, WhatsApp is fastest."
    )

    class Meta:
        verbose_name = "contact page"


class ContactDetail(Ordered):
    ICONS = [("mail", "Email"), ("phone", "Phone"), ("whatsapp", "WhatsApp"), ("map", "Address"), ("clock", "Hours")]

    page = models.ForeignKey(ContactPage, default=1, on_delete=models.CASCADE, related_name="details", editable=False)
    icon = models.CharField(max_length=20, choices=ICONS, default="mail")
    label = models.CharField(max_length=60)
    value = models.CharField(max_length=200)

    class Meta(Ordered.Meta):
        verbose_name = "contact detail"

    def __str__(self):
        return self.label


class Enquiry(models.Model):
    name = models.CharField(max_length=120)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    institution = models.CharField(max_length=160, blank=True)
    service = models.CharField(max_length=160, blank=True)
    message = models.TextField(blank=True)
    handled = models.BooleanField(default=False, db_index=True)
    ip = models.GenericIPAddressField(null=True, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "enquiries"

    def __str__(self):
        return f"{self.name} · {self.institution or self.email}"


# --------------------------------------------------------------------------- events, gallery, portal copy


class EventsPage(Seo, SingletonModel):
    seo_title = line("All Events — Spectrum Event Photography")
    seo_description = para(
        "Browse every school and college event captured by Spectrum — annual days, sports meets, graduations "
        "and cultural fests."
    )
    og_title = line("All Events — Spectrum")
    og_description = para("Browse every school and college event captured by Spectrum.")
    back_label = line("Home", 40)
    title = line("All Events")
    browse_title = line("Choose Your [Institution]", help_text=BRACKET_HELP)
    browse_subtitle = para("Pick your school or college to see every event we've covered there.")
    browse_events_template = line("{count} events", 60, help_text="Under each icon; {count} is the event count.")
    filter_all = line("All", 40)
    # The chips between "All" and "Recent" come from the institution types in the catalog.
    filter_recent = line("Recent", 40)
    filter_popular = line("Popular", 40)
    empty_state = line("No events match this filter.")
    search_placeholder = line("Search events or institutions…", 80)
    search_empty = line("Nothing matches “{query}”. Try the institution's name or the event.")
    photos_label = line("photos", 40, help_text='Shown on event cards: "March 15, 2025 · 182 photos".')
    price_prefix = line("From ₹", 40)

    class Meta:
        verbose_name = "events page"


class GalleryPage(SingletonModel):
    seo_title_template = line("{event} Gallery — {institution} | Spectrum",
                              help_text="{event} and {institution} are filled in per event.")
    seo_description_template = para(
        "Browse every photo from {event} at {institution}. Select the ones you love and get full-resolution files instantly."
    )
    back_label = line("All Events", 40)
    watermark_text = line("Preview Only", 60)
    select_label = line("Select This Photo", 60)
    selected_label = line("Selected", 60)
    selection_one = line("{count} photo selected · ₹{price}")
    selection_many = line("{count} photos selected · ₹{price}")
    selection_mixed = line("{photos} photos + {videos} videos · ₹{price}",
                           help_text="Shown when the selection includes videos.")
    bundle_selected = line("Full album selected · {photos} photos · ₹{price}")
    bundle_button = line("Full Album Bundle — Save {savings}% · ₹{price} for all {photos} photos")
    bundle_button_no_saving = line("Full Album Bundle — ₹{price} for all {photos} photos")
    pay_cta = line("Pay & Get Photos →", 60)

    summary_heading = line("Order Summary", 60)
    bundle_line = line("Full Album Bundle — all {photos} photos")
    price_label = line("Price", 60)
    gst_label = line("GST ({percent}%)", 60, help_text="{percent} is filled in with the GST percentage.")
    service_charge_label = line("Service charge ({percent}%)", 60,
                                help_text="{percent} is filled in with the service charge percentage.")
    total_label = line("Total", 40)
    name_placeholder = line("Your Name")
    whatsapp_placeholder = line("WhatsApp Number")
    whatsapp_hint = line("Add, if you want photographs on WhatsApp")
    email_placeholder = line("Email Address")
    email_hint = line("Add, if you want photographs on email")
    contact_required = line("Add a WhatsApp number or email address so we can deliver your memories.")
    pay_button = line("Pay ₹{total} with Razorpay →")
    checkout_error = line("Payment could not be completed. Please try again.")
    not_for_sale_message = para(
        "These photographs are not available for sale. Please contact your Institute’s management.",
        help_text="Shown in place of the checkout for events marked Not for sale.")

    success_title = line("Your Memories Are On Their Way.")
    success_body_whatsapp = para(
        "We're sending your full-resolution photos to your WhatsApp right now. Check your messages in a while."
    )
    success_body_email = para(
        "We're sending your full-resolution photos to your email right now. Check your inbox in a while."
    )
    success_note = line("Didn't receive? Contact us at support@spectrum.in")
    success_back = line("Back to Events", 60)

    class Meta:
        verbose_name = "gallery & checkout page"


class IdCardPage(Seo, SingletonModel):
    """The ID Card page: a duplicate ID card request, paid for online. The
    requests themselves arrive under ID cards › Duplicate ID card."""

    seo_title = line("Duplicate ID Card — Spectrum")
    seo_description = para("Request a duplicate student ID card and pay online.")
    og_title = line("Request a Duplicate ID Card — Spectrum")
    og_description = para("Request a duplicate student ID card and pay online.")
    back_label = line("Home", 40)
    title = line("Request a Duplicate [ID Card]", help_text=BRACKET_HELP)
    subtitle = para("Lost or damaged an ID card? Fill in the student's details and pay online to request a "
                    "duplicate.")
    name_placeholder = line("Student's Name")
    class_placeholder = line("Class")
    admission_no_placeholder = line("Admission No.")
    card_type_placeholder = line("Type of card", 60, help_text="The choices are the card types below.")
    lanyard_placeholder = line("Color of Lanyard", 60, help_text="The choices are the lanyard colors below.")
    institution_placeholder = line("School Name/Branch")
    email_placeholder = line("Email Address")
    phone_placeholder = line("Phone Number")
    price_label = line("Duplicate ID card", 80, help_text="Beside the price, once a school is chosen.")
    price_hint = line("Choose the school to see the price.")
    submit_label = line("Pay & Request →", 60, help_text="The button before a school is chosen.")
    subtotal_label = line("Price", 60, help_text="The school's price, when GST or a service charge is added.")
    gst_label = line("GST ({percent}%)", 60, help_text="{percent} is filled in with the GST percentage.")
    service_charge_label = line("Service charge ({percent}%)", 60,
                                help_text="{percent} is filled in with the service charge percentage.")
    total_label = line("Total", 40)
    pay_button = line("Pay ₹{price} with Razorpay →",
                      help_text="{price} is the total: the school's price plus GST and the service charge.")
    checkout_error = line("Payment could not be completed. Please try again.")
    unavailable_message = para(
        "Duplicate ID cards can't be requested online right now. Please contact us.",
        help_text="Shown in place of the form when no institution offers duplicate ID cards.")
    success_title = line("Request Received")
    success_body = para("Your request number is {number}. Please keep it handy if you contact us about this card.",
                        help_text="{number} is the request number.")
    success_again = line("Request another card", 60)

    # The guidelines popup: shown every time the page is opened, and again
    # from the "View guidelines" link. Placeholder wording until the real
    # guidelines are written.
    guidelines_title = line("Before You Request")
    guidelines_intro = para("The new card is printed from what you enter here, so please read these before you "
                            "fill in the form.")
    guidelines_points = para(
        "Type the student's name exactly as it appears in the school's records.\n"
        "Enter the class and section, e.g. 7B.\n"
        "Double-check the admission number: it is how the school matches the card to the student.\n"
        "Choose the right school and branch; the price shown is set for that school.\n"
        "Give an email address and phone number you check, in case we need to reach you about the card.",
        help_text="One pointer per line.",
    )
    guidelines_outro = para("Payment confirms the request, so please check every detail before you pay.")
    guidelines_link = line("View guidelines", 60)
    guidelines_dismiss = line("Got it", 40)

    class Meta:
        verbose_name = "ID card page"


class IdCardType(Ordered):
    """A choice under "Type of card" on the ID Card page, e.g. Student. Without any, the dropdown is hidden."""

    page = models.ForeignKey(IdCardPage, default=1, on_delete=models.CASCADE, related_name="card_types",
                             editable=False)
    label = models.CharField(max_length=60)

    class Meta(Ordered.Meta):
        verbose_name = "card type"

    def __str__(self):
        return self.label


class LanyardColour(Ordered):
    """A choice under "Color of Lanyard" on the ID Card page. Without any, the dropdown is hidden."""

    page = models.ForeignKey(IdCardPage, default=1, on_delete=models.CASCADE, related_name="lanyard_colours",
                             editable=False)
    label = models.CharField(max_length=60)

    class Meta(Ordered.Meta):
        verbose_name = "lanyard color"

    def __str__(self):
        return self.label


def help_upload(instance, filename):
    return f"help/{filename}"


class HelpGuide(SingletonModel):
    """The website's Help page: the User Guide for Institutions. The team uploads
    the guide's PDF and the page is read from it (apps/content/guide.py); nothing
    is typed in field by field. Until a PDF is uploaded the website shows the
    edition it was built with."""

    pdf = models.FileField(
        "user guide (PDF)", upload_to=help_upload, blank=True,
        help_text="Upload the User Guide for Institutions as a PDF. The Help page takes its wording, steps and "
                  "screenshots from it. To update the page, upload the new PDF here: it replaces the old one.")
    content = models.JSONField(default=dict, blank=True, editable=False)
    read_at = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        verbose_name = "help page (user guide)"
        verbose_name_plural = "help page (user guide)"


class PortalPage(SingletonModel):
    access_eyebrow = line("Institution Access", 60)
    access_title = line("Enter your institution email")
    access_subtitle = para(
        "The workspace is open to institutions Spectrum works with. Use the email address registered with us."
    )
    access_placeholder = line("you@yourschool.edu", 60)
    access_button = line("Continue →", 60)
    access_error = line("This email doesn't have workspace access yet. Contact support@spectrum.in.")
    access_change = line("Use a different email", 60)

    login_eyebrow = line("Institution Login", 60)
    login_subtitle = line("Institution Workspace")
    login_title = line("Sign in to your workspace")
    login_id_placeholder = line("Institution ID", 60)
    login_password_placeholder = line("Password", 60)
    login_button = line("Log In →", 60)
    login_error = line("That ID or password didn't match.")
    signed_in_as = line("Signed in as", 60)
    sign_out = line("Sign Out", 40)

    workspace_title = line("What would you like to work on?")
    workspace_subtitle = line("One institution account, everything in one place.")
    events_card_title = line("Class Photographs", 60)
    events_card_copy = line("Review and correct photo titles for event moments.")
    students_card_title = line("Individual Photographs", 60)
    students_card_copy = line("Identify students in class photos and export a labeled roster.")
    # Announced but not built yet: the card shows, and cannot be opened.
    idcards_card_title = line("ID Cards", 60)
    idcards_card_copy = line("Design, proof and order student ID cards from the class photos.")
    idcards_card_badge = line("Coming soon", 40)

    captions_title = line("Title Workspace")

    # The guidelines popup: shown once per session when a teacher opens the
    # title workspace, and again from the link beside the status tag in the
    # title editor. Placeholder wording until the real guidelines are written.
    guidelines_title = line("Title Guidelines")
    guidelines_intro = para(
        "Titles travel with every photo we deliver, so a little care here saves a round of corrections "
        "later. Please read these before you write or approve a title."
    )
    guidelines_points = para(
        "Write one clear sentence per photo: who is in it, what is happening, and where or when.\n"
        "Use full names and correct titles for staff and guests, exactly as the institution spells them.\n"
        "Check spellings of student names against the class register before approving.\n"
        "Keep to plain, present-tense language; avoid slang and abbreviations.\n"
        "If a title is wrong, write the corrected title in its place.",
        help_text="One pointer per line.",
    )
    guidelines_outro = para("Approved titles are locked, so take a moment before you approve.")
    guidelines_prompt = line("Please follow the guidelines", 80, help_text="Shown beside the status tag in the editor.")
    guidelines_link = line("View guidelines", 60)
    guidelines_dismiss = line("Got it", 40)
    # A separate popup for photos sent back For Approval: the link beside the
    # status tag opens this one instead of the title guidelines above.
    approval_guidelines_title = line("Approval Guidelines")
    approval_guidelines_intro = para(
        "This photo has been edited and sent back to you for approval. Please read these before you approve it."
    )
    approval_guidelines_points = para(
        "Look over the edited photo carefully before you approve it.\n"
        "Check the title against the photo: names, spellings, and what is happening.\n"
        "Correct the title in the box if anything is wrong; this is the last chance to change it.\n"
        "Only approve once you are happy with both the photo and its title.",
        help_text="One pointer per line.",
    )
    approval_guidelines_outro = para("Approved photos are locked, so take a moment before you approve.")
    approval_guidelines_prompt = line("Please follow the approval guidelines", 80,
                                      help_text="Shown beside the For Approval tag in the editor.")
    approval_guidelines_link = line("View guidelines", 60)
    approval_guidelines_dismiss = line("Got it", 40)
    # The same kind of popup for Individual Photographs: shown each time a
    # teacher enters that section, and again from its "View guidelines" link.
    roster_guidelines_title = line("Naming Guidelines")
    roster_guidelines_intro = para(
        "Student names travel with every photo we deliver, so please read these before you name the students."
    )
    roster_guidelines_points = para(
        "Type each student's full name exactly as it appears in the class register.\n"
        "Check the spelling before moving on — Enter saves the name and jumps to the next photo.\n"
        "Leave a photo blank if you can't identify the student; please don't guess.\n"
        "Use Add Absentees for students missing from the class photos, then name them like the rest.\n"
        "Use Add Comments to tell the Spectrum team anything about this class.",
        help_text="One pointer per line.",
    )
    roster_guidelines_outro = para("Names go on the photos we deliver, so take a moment to check them.")
    roster_guidelines_link = line("View guidelines", 60)
    roster_guidelines_dismiss = line("Got it", 40)
    captions_empty_all = line("No images yet.")
    captions_empty_pending = line("Nothing pending — all caught up.")
    captions_empty_submitted = line("Nothing submitted yet.")
    captions_empty_approved = line("No approved images yet.")
    locked_title = line("Locked", 40)
    locked_body = line("This title has been submitted and locked. Only the Spectrum team can change it now.")

    classes_subtitle = line("{count} classes · tap a class to name its students.")
    roster_title = line("{class} — Name the Students")
    student_placeholder = line("Add student's name…", 60)
    # Not copy: how long a class stays open after its first Submit.
    class_edit_hours = models.PositiveSmallIntegerField(
        "Individual photos TTL", default=48, validators=[MinValueValidator(1), MaxValueValidator(720)],
        help_text="In hours. After a teacher's first Submit on a class, how long they have to name the rest, add "
                  "absentees and comment, before the class locks by itself. A change applies to classes still "
                  "open too: their time counts from their first Submit.")

    class Meta:
        verbose_name = "institution portal page"
        verbose_name_plural = "institution portal pages"
