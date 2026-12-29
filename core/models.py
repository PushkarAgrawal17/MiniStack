"""
Data models and reputation logic.

Design note: reputation changes are made by explicit model methods
(`cast_vote`, `toggle_accept`) that views call. Every change goes through
`Profile.add_reputation`, which also writes a `ReputationLog` row, so the
score is auditable and can be recomputed (see the admin action).
"""
from django.conf import settings
from django.db import models, transaction
from django.db.models import (Count, Exists, ExpressionWrapper, F, IntegerField,
                              OuterRef, Q, Subquery, Sum)
from django.db.models.functions import Coalesce
from django.urls import reverse
from django.utils.text import slugify

# ----------------------------------------------------------------------
# Reputation rules
# ----------------------------------------------------------------------
UPVOTE_POINTS = 10      # author gains when their post is upvoted
DOWNVOTE_POINTS = -5    # author loses when their post is downvoted
ACCEPT_POINTS = 15      # answer author gains when answer is accepted


def vote_points(value):
    """Reputation effect on the author of one vote of the given value."""
    return UPVOTE_POINTS if value == 1 else DOWNVOTE_POINTS


class VoteError(Exception):
    """Raised for invalid votes (self-vote, bad value). Carries an HTTP status."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


# ----------------------------------------------------------------------
# Profile + reputation audit log
# ----------------------------------------------------------------------
class Profile(models.Model):
    """Extends the built-in User with a reputation score."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile"
    )
    reputation = models.IntegerField(default=0)
    bio = models.TextField(blank=True)

    def __str__(self):
        return f"{self.user} ({self.reputation})"

    @classmethod
    def for_user(cls, user):
        """Return the user's profile, creating it if it's missing."""
        profile, _ = cls.objects.get_or_create(user=user)
        return profile

    def add_reputation(self, delta, reason):
        """Atomically change reputation by `delta` and record it in the log."""
        if delta == 0:
            return
        # F() avoids lost updates when two votes arrive at the same time.
        Profile.objects.filter(pk=self.pk).update(reputation=F("reputation") + delta)
        ReputationLog.objects.create(user=self.user, delta=delta, reason=reason)
        self.refresh_from_db(fields=["reputation"])

    def recompute_from_log(self):
        """Rebuild the reputation from the audit log (admin action uses this)."""
        total = self.user.reputation_logs.aggregate(t=Sum("delta"))["t"] or 0
        self.reputation = total
        self.save(update_fields=["reputation"])
        return total


class ReputationLog(models.Model):
    """One row per reputation change. Sum of `delta` == profile.reputation."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reputation_logs"
    )
    delta = models.IntegerField()
    reason = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.user}: {self.delta:+d} ({self.reason})"


# ----------------------------------------------------------------------
# Tags
# ----------------------------------------------------------------------
class Tag(models.Model):
    name = models.CharField(max_length=50, unique=True)
    slug = models.SlugField(max_length=60, unique=True, blank=True)

    class Meta:
        ordering = ["name"]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


# ----------------------------------------------------------------------
# Votable mixin: shared voting logic for Question and Answer
# ----------------------------------------------------------------------
class VotableMixin:
    """
    Requires: `author` FK, a reverse manager called `votes`, and `vote_label`.
    """

    vote_label = "post"

    def current_score(self):
        """Net vote total (sum of +1 / -1)."""
        return self.votes.aggregate(t=Sum("value"))["t"] or 0

    @transaction.atomic
    def cast_vote(self, user, value):
        """
        Apply a vote and return the user's resulting vote (1, -1 or 0).

        - New vote:               author gets vote_points(value)
        - Same direction again:   vote retracted, author loses what they gained
        - Opposite direction:     net change, e.g. up -> down = -5 - 10 = -15
        """
        if value not in (1, -1):
            raise VoteError("Invalid vote value.")
        if user.pk == self.author_id:
            raise VoteError("You cannot vote on your own post.", status=403)

        existing = self.votes.select_for_update().filter(user=user).first()
        tag = f"{self.vote_label} #{self.pk}"

        if existing is None:
            self.votes.create(user=user, value=value)
            delta = vote_points(value)
            reason = f"{'Upvote' if value == 1 else 'Downvote'} on {tag}"
            my_vote = value
        elif existing.value == value:
            existing.delete()
            delta = -vote_points(value)
            reason = f"Vote retracted on {tag}"
            my_vote = 0
        else:
            old = existing.value
            existing.value = value
            existing.save(update_fields=["value"])
            delta = vote_points(value) - vote_points(old)
            reason = f"Vote changed to {'up' if value == 1 else 'down'} on {tag}"
            my_vote = value

        Profile.for_user(self.author).add_reputation(delta, reason)
        return my_vote


# ----------------------------------------------------------------------
# Questions
# ----------------------------------------------------------------------
class QuestionQuerySet(models.QuerySet):
    def with_stats(self):
        """
        Annotate vote_score, upvote_count, answer_count, has_accepted, trending_score.
        Subqueries are used so joins can't multiply the sums.
        """
        score = (
            QuestionVote.objects.filter(question=OuterRef("pk"))
            .order_by().values("question").annotate(t=Sum("value")).values("t")
        )
        ups = (
            QuestionVote.objects.filter(question=OuterRef("pk"), value=1)
            .order_by().values("question").annotate(t=Count("pk")).values("t")
        )
        answers = (
            Answer.objects.filter(question=OuterRef("pk"))
            .order_by().values("question").annotate(t=Count("pk")).values("t")
        )
        return self.annotate(
            vote_score=Coalesce(Subquery(score), 0),
            upvote_count=Coalesce(Subquery(ups), 0),
            answer_count=Coalesce(Subquery(answers), 0),
            has_accepted=Exists(
                Answer.objects.filter(question=OuterRef("pk"), is_accepted=True)
            ),
        ).annotate(
            # Trending formula: (upvotes * 2) + (answers * 3) + views
            trending_score=ExpressionWrapper(
                F("upvote_count") * 2 + F("answer_count") * 3 + F("views_count"),
                output_field=IntegerField(),
            )
        )


class Question(VotableMixin, models.Model):
    vote_label = "question"

    title = models.CharField(max_length=200)
    body = models.TextField(help_text="Markdown is supported.")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="questions"
    )
    tags = models.ManyToManyField(Tag, related_name="questions", blank=True)
    is_flagged = models.BooleanField(default=False, help_text="Hidden from public lists.")
    views_count = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = QuestionQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("core:question_detail", args=[self.pk])


# ----------------------------------------------------------------------
# Answers
# ----------------------------------------------------------------------
class AnswerQuerySet(models.QuerySet):
    def with_stats(self):
        score = (
            AnswerVote.objects.filter(answer=OuterRef("pk"))
            .order_by().values("answer").annotate(t=Sum("value")).values("t")
        )
        return self.annotate(vote_score=Coalesce(Subquery(score), 0))


class Answer(VotableMixin, models.Model):
    vote_label = "answer"

    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="answers")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="answers"
    )
    body = models.TextField(help_text="Markdown is supported.")
    is_accepted = models.BooleanField(default=False)
    is_flagged = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = AnswerQuerySet.as_manager()

    class Meta:
        ordering = ["-is_accepted", "created_at"]
        constraints = [
            # DB-level guarantee: at most one accepted answer per question.
            models.UniqueConstraint(
                fields=["question"],
                condition=Q(is_accepted=True),
                name="one_accepted_answer_per_question",
            )
        ]

    def __str__(self):
        return f"Answer #{self.pk} to question #{self.question_id}"

    def _adjust_author_reputation(self, delta, reason):
        # Accepting your own answer earns nothing (same as Stack Overflow).
        if self.author_id == self.question.author_id:
            return
        Profile.for_user(self.author).add_reputation(delta, reason)

    @transaction.atomic
    def toggle_accept(self):
        """
        Mark / un-mark this answer as the best answer. Returns the new state.
        Any previously accepted answer is un-accepted first (its +15 reversed).
        """
        tag = f"answer #{self.pk}"
        if self.is_accepted:
            self.is_accepted = False
            self.save(update_fields=["is_accepted"])
            self._adjust_author_reputation(-ACCEPT_POINTS, f"Acceptance removed from {tag}")
            return False

        previous = self.question.answers.filter(is_accepted=True).exclude(pk=self.pk)
        for other in previous.select_related("author", "question"):
            other.is_accepted = False
            other.save(update_fields=["is_accepted"])
            other._adjust_author_reputation(
                -ACCEPT_POINTS, f"Acceptance moved away from answer #{other.pk}"
            )

        self.is_accepted = True
        self.save(update_fields=["is_accepted"])
        self._adjust_author_reputation(ACCEPT_POINTS, f"{tag} accepted as best answer")
        return True


# ----------------------------------------------------------------------
# Votes
# ----------------------------------------------------------------------
class BaseVote(models.Model):
    VALUE_CHOICES = ((1, "Upvote"), (-1, "Downvote"))

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="%(class)ss"
    )
    value = models.SmallIntegerField(choices=VALUE_CHOICES)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True


class QuestionVote(BaseVote):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="votes")

    class Meta:
        unique_together = ("user", "question")  # one vote per user per question
        constraints = [
            models.CheckConstraint(condition=Q(value__in=[1, -1]), name="question_vote_valid")
        ]

    def __str__(self):
        return f"{self.user} {self.value:+d} on question #{self.question_id}"


class AnswerVote(BaseVote):
    answer = models.ForeignKey(Answer, on_delete=models.CASCADE, related_name="votes")

    class Meta:
        unique_together = ("user", "answer")  # one vote per user per answer
        constraints = [
            models.CheckConstraint(condition=Q(value__in=[1, -1]), name="answer_vote_valid")
        ]

    def __str__(self):
        return f"{self.user} {self.value:+d} on answer #{self.answer_id}"


# ----------------------------------------------------------------------
# Comments (flat, one level: directly under a question OR an answer)
# ----------------------------------------------------------------------
class Comment(models.Model):
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="comments"
    )
    body = models.TextField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)
    question = models.ForeignKey(
        Question, on_delete=models.CASCADE, null=True, blank=True, related_name="comments"
    )
    answer = models.ForeignKey(
        Answer, on_delete=models.CASCADE, null=True, blank=True, related_name="comments"
    )

    class Meta:
        ordering = ["created_at"]
        constraints = [
            # Exactly one parent: a question XOR an answer. No replies to comments.
            models.CheckConstraint(
                condition=(Q(question__isnull=False, answer__isnull=True)
                           | Q(question__isnull=True, answer__isnull=False)),
                name="comment_on_question_xor_answer",
            )
        ]

    def __str__(self):
        return f"Comment by {self.author} on {self.question or self.answer}"
