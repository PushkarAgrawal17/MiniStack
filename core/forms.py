"""Forms with Bootstrap 5 styling."""
import re

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.utils.text import slugify

from .models import Answer, Comment, Question, Tag

MAX_TAGS = 5


class UserRegisterForm(UserCreationForm):
    """Sign-up form: built-in username/password fields plus a required email."""

    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = ("username", "email", "password1", "password2")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email


class QuestionForm(forms.ModelForm):
    """
    Title + Markdown body + comma-separated tags (friendlier than a
    multi-select). Call `save_tags(question)` after saving the question.
    """

    tags_input = forms.CharField(
        label="Tags",
        help_text=f"Comma-separated, 1 to {MAX_TAGS} tags (e.g. python, django, orm).",
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "python, django"}),
    )

    class Meta:
        model = Question
        fields = ["title", "body"]
        widgets = {
            "title": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "Be specific and clear"}
            ),
            "body": forms.Textarea(
                attrs={"class": "form-control", "rows": 10, "placeholder": "Describe your problem (Markdown supported)"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["tags_input"].initial = ", ".join(
                self.instance.tags.values_list("name", flat=True)
            )

    def clean_title(self):
        title = self.cleaned_data["title"].strip()
        if len(title) < 10:
            raise forms.ValidationError("Title must be at least 10 characters.")
        return title

    def clean_body(self):
        body = self.cleaned_data["body"].strip()
        if len(body) < 20:
            raise forms.ValidationError("Please describe your question in at least 20 characters.")
        return body

    def clean_tags_input(self):
        """Normalise to a de-duplicated list of slug-style tag names."""
        names = []
        for raw in self.cleaned_data["tags_input"].split(","):
            name = slugify(raw.strip())
            if name and name not in names:
                names.append(name)
        if not names:
            raise forms.ValidationError("Add at least one tag.")
        if len(names) > MAX_TAGS:
            raise forms.ValidationError(f"Use at most {MAX_TAGS} tags.")
        if any(len(n) > 30 for n in names):
            raise forms.ValidationError("Each tag must be 30 characters or fewer.")
        return names

    def save_tags(self, question):
        """Create missing tags and attach them to the (already saved) question."""
        tags = [Tag.objects.get_or_create(name=n, defaults={"slug": n})[0]
                for n in self.cleaned_data["tags_input"]]
        question.tags.set(tags)


class AnswerForm(forms.ModelForm):
    class Meta:
        model = Answer
        fields = ["body"]
        labels = {"body": "Your answer"}
        widgets = {
            "body": forms.Textarea(
                attrs={"class": "form-control", "rows": 7, "placeholder": "Write your answer (Markdown supported)"}
            )
        }

    def clean_body(self):
        body = self.cleaned_data["body"].strip()
        if len(body) < 10:
            raise forms.ValidationError("Answer must be at least 10 characters.")
        return body


class CommentForm(forms.ModelForm):
    """Short plain-text comment (3 to 500 characters)."""

    class Meta:
        model = Comment
        fields = ["body"]
        widgets = {
            "body": forms.Textarea(
                attrs={"class": "form-control form-control-sm", "rows": 2,
                       "placeholder": "Add a comment..."}
            )
        }

    def clean_body(self):
        body = self.cleaned_data["body"].strip()
        if len(body) < 3:
            raise forms.ValidationError("Comment must be at least 3 characters.")
        if len(body) > 500:
            raise forms.ValidationError("Comment must be 500 characters or fewer.")
        return body
