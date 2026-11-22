from django import forms

from .models import Institution


class InstitutionForm(forms.ModelForm):
    """Adds the parents' password, shown as it was set so the team can read it
    out to the institution; editing it sets a new one (and ends every
    parent's access)."""

    parent_password_new = forms.CharField(
        label="Parents' password", required=False, strip=False,
        widget=forms.TextInput(attrs={"autocomplete": "off", "size": 24, "spellcheck": "false"}),
        help_text="Shown as set. Changing it signs every parent out on every device; they then need the new one.")

    class Meta:
        model = Institution
        fields = "__all__"
        widgets = {"parent_username": forms.TextInput(attrs={"size": 24, "autocomplete": "off"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        field = self.fields["parent_password_new"]
        field.initial = self.instance.visible_parent_password if self.instance.pk else ""

    def clean_parent_username(self):
        return (self.cleaned_data.get("parent_username") or "").strip()

    def clean(self):
        cleaned = super().clean()
        username, password = cleaned.get("parent_username"), cleaned.get("parent_password_new")
        # The box shows the current password: only a changed one is a new password.
        new = bool(password) and password != self.fields["parent_password_new"].initial
        if username and not (password or self.instance.parent_password):
            self.add_error("parent_password_new", "Set a password for this username.")
        if new and not username:
            self.add_error("parent_username", "Add the username this password goes with.")
        if new and len(password) < 6:
            self.add_error("parent_password_new", "Use at least 6 characters: a whole school shares this password.")
        return cleaned

    def save(self, commit=True):
        row = super().save(commit=False)
        password = self.cleaned_data.get("parent_password_new")
        if not row.parent_username:
            # No username, no parent access: drop the password too, and end
            # passes issued under the old one.
            if row.parent_password:
                row.parent_token_version += 1
            row.parent_password = row.parent_password_encrypted = ""
        elif "parent_password_new" in self.changed_data and password:
            row.set_parent_password(password)
        if commit:
            row.save()
            self.save_m2m()
        return row
