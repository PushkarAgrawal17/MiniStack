"""
python manage.py seed_data [--flush]

Fills the database with demo users, tags, questions, answers, comments,
votes and reputation history so the project can be shown straight away.

Votes and best-answer picks go through the REAL model methods
(`cast_vote`, `toggle_accept`), so reputation and the audit log are consistent.
Timestamps are then spread over the past weeks so the time filters and the
profile reputation chart have data to show.
"""
import random
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from core.models import Answer, Comment, Question, ReputationLog, Tag

from ._seed_content import A_COMMENTS, Q_COMMENTS, QUESTIONS, TAGS, USERS

User = get_user_model()


def last_log_id():
    return ReputationLog.objects.aggregate(m=Max("id"))["m"] or 0


class Command(BaseCommand):
    help = "Populate the database with demo data (users, tags, questions, answers, comments, votes)."

    def add_arguments(self, parser):
        parser.add_argument("--flush", action="store_true",
                            help="Delete the demo users (and their content) first, then re-seed.")

    @transaction.atomic
    def handle(self, *args, **options):
        usernames = [u["username"] for u in USERS]

        if options["flush"]:
            User.objects.filter(username__in=usernames).delete()   # cascades to their content
            Tag.objects.filter(name__in=TAGS).delete()
            self.stdout.write("Old demo data removed.")
        elif Question.objects.filter(author__username__in=usernames).exists():
            self.stdout.write(self.style.WARNING(
                "Demo data already exists. Run `python manage.py seed_data --flush` to rebuild it."))
            return

        rng = random.Random(2026)          # fixed seed: same demo every time
        now = timezone.now()

        users = self.create_users()
        tags = {name: Tag.objects.get_or_create(name=name, defaults={"slug": name})[0] for name in TAGS}

        for q in QUESTIONS:
            self.create_question(q, users, tags, rng, now)

        self.stdout.write(self.style.SUCCESS(
            f"Seeded {len(users)} users, {len(tags)} tags, {Question.objects.count()} questions, "
            f"{Answer.objects.count()} answers, {Comment.objects.count()} comments."))
        self.stdout.write("\nDemo logins:")
        for u in USERS:
            self.stdout.write(f"  {u['username']:<12} password: {u['password']}")
        self.stdout.write("\n(pushkarAg is also a superuser, so use it for /admin/.)")

    # ------------------------------------------------------------------
    def create_users(self):
        users = {}
        for data in USERS:
            user, _ = User.objects.get_or_create(
                username=data["username"],
                defaults={"email": data["email"], "first_name": data["first_name"]},
            )
            user.email = data["email"]
            user.first_name = data["first_name"]
            user.set_password(data["password"])
            if data["username"] == "pushkarAg":      # project owner can open the admin panel
                user.is_staff = user.is_superuser = True
            user.save()
            users[user.username] = user
        return users

    def create_question(self, data, users, tags, rng, now):
        author = users[data["author"]]
        created = now - timedelta(hours=data["hours_ago"])

        question = Question.objects.create(
            title=data["title"], body=data["body"], author=author, views_count=data["views"])
        # auto_now_add ignores values passed to create(), so backdate with update().
        Question.objects.filter(pk=question.pk).update(created_at=created, updated_at=created)
        question.tags.set([tags[name] for name in data["tags"]])

        others = [u for u in users.values() if u.pk != author.pk]
        self.vote(question, users, 0.7, created, rng, now)

        for commenter in rng.sample(others, rng.choice([0, 1, 1, 2])):
            self.add_comment(commenter, rng.choice(Q_COMMENTS), created, rng, now, question=question)

        for answer_author, body, accepted in data["answers"]:
            a_created = min(now - timedelta(minutes=1), created + timedelta(minutes=rng.randint(15, 600)))
            answer = Answer.objects.create(question=question, author=users[answer_author], body=body)
            Answer.objects.filter(pk=answer.pk).update(created_at=a_created)

            self.vote(answer, users, 0.75 if accepted else 0.45, a_created, rng, now)
            if rng.random() < 0.6:
                pool = [u for u in users.values() if u.pk != answer.author_id]
                self.add_comment(rng.choice(pool), rng.choice(A_COMMENTS), a_created, rng, now, answer=answer)

            if accepted:                              # the question author picks the best answer
                before = last_log_id()
                answer.toggle_accept()
                when = a_created + (now - a_created) * rng.random()
                ReputationLog.objects.filter(id__gt=before).update(created_at=when)

    def vote(self, target, users, probability, start, rng, now):
        """Random voters (never the author), 85% upvotes, via the real cast_vote()."""
        for voter in users.values():
            if voter.pk == target.author_id or rng.random() > probability:
                continue
            value = 1 if rng.random() < 0.85 else -1
            before = last_log_id()
            target.cast_vote(voter, value)
            when = start + (now - start) * rng.random()
            ReputationLog.objects.filter(id__gt=before).update(created_at=when)
            target.votes.filter(user=voter).update(created_at=when)

    def add_comment(self, author, body, start, rng, now, **parent):
        comment = Comment.objects.create(author=author, body=body, **parent)
        when = start + (now - start) * rng.random()
        Comment.objects.filter(pk=comment.pk).update(created_at=when)
