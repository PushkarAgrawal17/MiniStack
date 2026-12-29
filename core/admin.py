"""Admin customisation: moderation tools, reputation history, tag management."""
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import User

from .models import (Answer, AnswerVote, Comment, Profile, Question,
                     QuestionVote, ReputationLog, Tag)


# ---------- Users: profile + reputation history shown on the user page ----------
class ProfileInline(admin.StackedInline):
    model = Profile
    can_delete = False
    extra = 0


class ReputationLogInline(admin.TabularInline):
    """Read-only reputation history for a user."""
    model = ReputationLog
    extra = 0
    can_delete = False
    readonly_fields = ("delta", "reason", "created_at")
    ordering = ("-created_at",)
    max_num = 0  # no "add another" rows

    def has_change_permission(self, request, obj=None):
        return False


admin.site.unregister(User)  # replace Django's default User admin


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    inlines = [ProfileInline, ReputationLogInline]


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "reputation")
    search_fields = ("user__username", "user__email")
    ordering = ("-reputation",)
    actions = ["recompute_reputation"]

    @admin.action(description="Recalculate reputation from the audit log")
    def recompute_reputation(self, request, queryset):
        for prof in queryset.select_related("user"):
            prof.recompute_from_log()
        self.message_user(request, f"Recalculated {queryset.count()} profile(s).", messages.SUCCESS)


@admin.register(ReputationLog)
class ReputationLogAdmin(admin.ModelAdmin):
    list_display = ("user", "delta", "reason", "created_at")
    list_filter = ("created_at",)
    search_fields = ("user__username", "reason")
    date_hierarchy = "created_at"


# ---------- Tags ----------
@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    list_display = ("name", "slug")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}


# ---------- Questions & answers (moderation) ----------
class AnswerInline(admin.StackedInline):
    model = Answer
    extra = 0
    fields = ("author", "body", "is_accepted", "is_flagged")


class QuestionCommentInline(admin.TabularInline):
    model = Comment
    fk_name = "question"
    extra = 0
    fields = ("author", "body")


class FlagActionsMixin:
    @admin.action(description="Flag selected as inappropriate (hide from public)")
    def flag_selected(self, request, queryset):
        self.message_user(request, f"Flagged {queryset.update(is_flagged=True)} item(s).", messages.WARNING)

    @admin.action(description="Remove flag from selected")
    def unflag_selected(self, request, queryset):
        self.message_user(request, f"Unflagged {queryset.update(is_flagged=False)} item(s).", messages.SUCCESS)


@admin.register(Question)
class QuestionAdmin(FlagActionsMixin, admin.ModelAdmin):
    list_display = ("title", "author", "views_count", "is_flagged", "created_at")
    list_filter = ("is_flagged", "created_at", "tags")
    search_fields = ("title", "body", "author__username")
    filter_horizontal = ("tags",)
    date_hierarchy = "created_at"
    inlines = [AnswerInline, QuestionCommentInline]
    actions = ["flag_selected", "unflag_selected"]  # "delete selected" is built in


@admin.register(Answer)
class AnswerAdmin(FlagActionsMixin, admin.ModelAdmin):
    list_display = ("__str__", "author", "is_accepted", "is_flagged", "created_at")
    list_filter = ("is_flagged", "is_accepted", "created_at")
    search_fields = ("body", "author__username", "question__title")
    actions = ["flag_selected", "unflag_selected"]


@admin.register(QuestionVote)
class QuestionVoteAdmin(admin.ModelAdmin):
    list_display = ("user", "question", "value", "created_at")
    list_filter = ("value",)


@admin.register(AnswerVote)
class AnswerVoteAdmin(admin.ModelAdmin):
    list_display = ("user", "answer", "value", "created_at")
    list_filter = ("value",)


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ("author", "short_body", "question", "answer", "created_at")
    list_filter = ("created_at",)
    search_fields = ("body", "author__username")

    @admin.display(description="Comment")
    def short_body(self, obj):
        return obj.body[:60]
