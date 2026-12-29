"""Views: auth, questions, answers, AJAX endpoints and the PDF report."""
import io
from datetime import timedelta
from functools import wraps
from urllib.parse import urlencode
from xml.sax.saxutils import escape

from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, F, Prefetch, Q
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .forms import AnswerForm, CommentForm, QuestionForm, UserRegisterForm
from .models import (Answer, AnswerVote, Comment, Profile, Question,
                     QuestionVote, Tag, VoteError)

User = get_user_model()
PAGE_SIZE = 10
PDF_MAX_ROWS = 50

# Feed tabs and time windows ---------------------------------------------
TAB_LABELS = {"new": "Newest", "top": "Top Rated", "trending": "Trending", "unanswered": "Unanswered"}
WINDOWS = [  # (key, label, how far back)
    ("all", "All Time", None),
    ("day", "Last 24 Hours", timedelta(hours=24)),
    ("week", "Past Week", timedelta(days=7)),
    ("month", "Past Month", timedelta(days=30)),
]
WINDOW_LABELS = {key: label for key, label, _ in WINDOWS}
WINDOW_DELTAS = {key: delta for key, _, delta in WINDOWS}
# "Trending" means recent activity, so it starts on the past week.
DEFAULT_WINDOW = {"top": "all", "trending": "week"}


def _read_tab_and_window(source, tab_param="sort"):
    """Validate ?sort=/?tab= and ?window= from a request's GET dict."""
    tab = source.get(tab_param, "new")
    if tab not in TAB_LABELS:
        tab = "new"
    window = source.get("window")
    if window not in WINDOW_LABELS:
        window = DEFAULT_WINDOW.get(tab, "all")
    return tab, window


def _rank_questions(qs, tab, window):
    """
    Shared by the feed and the PDF export so both always agree.
    The window keeps questions asked within that period; "top" sorts by net
    votes, "trending" sorts by (upvotes*2) + (answers*3) + views.
    """
    delta = WINDOW_DELTAS[window]
    if delta:
        qs = qs.filter(created_at__gte=timezone.now() - delta)
    if tab == "trending":
        return qs.order_by("-trending_score", "-created_at")
    return qs.order_by("-vote_score", "-upvote_count", "-created_at")


def _qs(**params):
    """Build a query string, skipping empty values."""
    return urlencode({k: v for k, v in params.items() if v not in (None, "")})


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------
def _visible_questions(user):
    """Questions with stats; flagged ones are hidden from everyone but staff."""
    qs = Question.objects.select_related("author__profile").prefetch_related("tags").with_stats()
    if not (user.is_authenticated and user.is_staff):
        qs = qs.exclude(is_flagged=True)
    return qs


def ajax_login_required(view):
    """Like login_required, but answers with JSON (401) instead of a redirect."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            next_url = request.META.get("HTTP_REFERER", "/")
            return JsonResponse(
                {"ok": False, "error": "Please log in to vote.",
                 "login_url": f"{reverse('core:login')}?{urlencode({'next': next_url})}"},
                status=401,
            )
        return view(request, *args, **kwargs)
    return wrapper


# ----------------------------------------------------------------------
# Auth / profile
# ----------------------------------------------------------------------
def register(request):
    """Sign-up, then log the new user in straight away."""
    if request.user.is_authenticated:
        return redirect("core:index")
    form = UserRegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, f"Welcome, {user.username}! Your account has been created.")
        return redirect("core:index")
    return render(request, "users/register.html", {"form": form})


def _badges(profile, question_count, accepted_count):
    """Simple milestone badges: list of (label, bootstrap colour, description)."""
    badges = []
    rep = profile.reputation
    if rep >= 1000:
        badges.append(("Expert", "danger", "1000+ reputation"))
    elif rep >= 200:
        badges.append(("Trusted", "warning", "200+ reputation"))
    elif rep >= 50:
        badges.append(("Contributor", "info", "50+ reputation"))
    else:
        badges.append(("Newcomer", "secondary", "Just getting started"))
    if accepted_count >= 1:
        badges.append(("Problem Solver", "success", f"{accepted_count} accepted answer(s)"))
    if question_count >= 5:
        badges.append(("Curious", "primary", "Asked 5+ questions"))
    return badges


def _reputation_chart_data(user):
    """Cumulative reputation at the end of each active day, for Chart.js."""
    daily, running = {}, 0
    for log in user.reputation_logs.order_by("created_at", "id"):
        running += log.delta
        daily[timezone.localtime(log.created_at).date()] = running  # last value of the day wins
    return {
        "labels": ["Start"] + [d.strftime("%d %b") for d in daily],
        "values": [0] + list(daily.values()),
    }


def profile(request, username):
    """Public profile: reputation, badges, questions and recent reputation log."""
    profile_user = get_object_or_404(User, username=username)
    prof = Profile.for_user(profile_user)
    questions = _visible_questions(request.user).filter(author=profile_user).order_by("-created_at")
    answers = Answer.objects.filter(author=profile_user)
    accepted_count = answers.filter(is_accepted=True).count()
    chart_data = _reputation_chart_data(profile_user)
    context = {
        "chart_data": chart_data,
        "has_chart": len(chart_data["values"]) > 1,
        "profile_user": profile_user,
        "profile": prof,
        "questions": questions[:20],
        "question_count": questions.count(),
        "answer_count": answers.count(),
        "accepted_count": accepted_count,
        "badges": _badges(prof, questions.count(), accepted_count),
        "logs": profile_user.reputation_logs.all()[:10],
    }
    return render(request, "users/profile.html", context)


# ----------------------------------------------------------------------
# Questions
# ----------------------------------------------------------------------
def index(request):
    """Feed with tabs (new/top/trending/unanswered), time window, tag, search, paging."""
    sort, window = _read_tab_and_window(request.GET)
    tag_slug = request.GET.get("tag", "").strip()
    query = request.GET.get("q", "").strip()

    qs = _visible_questions(request.user)
    active_tag = None
    if tag_slug:
        active_tag = get_object_or_404(Tag, slug=tag_slug)
        qs = qs.filter(tags=active_tag)
    if query:
        qs = qs.filter(Q(title__icontains=query) | Q(body__icontains=query)
                       | Q(tags__name__icontains=query)).distinct()

    show_window = sort in ("top", "trending")
    if show_window:
        qs = _rank_questions(qs, sort, window)
    elif sort == "unanswered":
        qs = qs.filter(answer_count=0).order_by("-created_at")
    else:
        qs = qs.order_by("-created_at")

    # Links that keep the tag/search filters when switching tab or window.
    keep = {"tag": active_tag.slug if active_tag else "", "q": query}
    tabs = [{"key": k, "label": label, "active": k == sort, "url": "?" + _qs(sort=k, **keep)}
            for k, label in TAB_LABELS.items()]
    window_links = [{"key": k, "label": label, "active": k == window,
                     "url": "?" + _qs(sort=sort, window=k, **keep)}
                    for k, label, _ in WINDOWS]

    page_obj = Paginator(qs, PAGE_SIZE).get_page(request.GET.get("page"))
    popular_tags = Tag.objects.annotate(n=Count("questions")).filter(n__gt=0).order_by("-n", "name")[:30]
    return render(request, "questions/index.html", {
        "page_obj": page_obj, "sort": sort, "window": window, "query": query,
        "active_tag": active_tag, "popular_tags": popular_tags,
        "tabs": tabs, "window_links": window_links, "show_window": show_window,
        "base_qs": _qs(sort=sort, window=window if show_window else "", **keep),
        "export_url": reverse("core:export_pdf") + "?" + _qs(tab=sort, window=window),
    })


def question_detail(request, pk):
    """Question + tags + vote controls + answers (accepted first, then by score)."""
    # Flagged questions and answers are visible to staff only.
    visible = Question.objects.all()
    if not request.user.is_staff:
        visible = visible.exclude(is_flagged=True)
    # Count this visit (F() makes the increment atomic).
    visible.filter(pk=pk).update(views_count=F("views_count") + 1)
    comments = Comment.objects.select_related("author").order_by("created_at")
    question = get_object_or_404(
        visible.select_related("author__profile")
        .prefetch_related("tags", Prefetch("comments", queryset=comments)).with_stats(),
        pk=pk,
    )
    answers_qs = Answer.objects.filter(question=question)
    if not request.user.is_staff:
        answers_qs = answers_qs.exclude(is_flagged=True)
    answers = list(
        answers_qs.select_related("author__profile")
        .prefetch_related(Prefetch("comments", queryset=comments)).with_stats()
        .order_by("-is_accepted", "-vote_score", "created_at")
    )
    my_question_vote = 0
    if request.user.is_authenticated:
        my_question_vote = (QuestionVote.objects.filter(user=request.user, question=question)
                            .values_list("value", flat=True).first() or 0)
        answer_votes = dict(AnswerVote.objects.filter(user=request.user, answer__question=question)
                            .values_list("answer_id", "value"))
    else:
        answer_votes = {}
    for answer in answers:
        answer.my_vote = answer_votes.get(answer.pk, 0)

    return render(request, "questions/detail.html", {
        "question": question,
        "answers": answers,
        "my_question_vote": my_question_vote,
        "answer_form": AnswerForm(),
        "is_question_author": request.user == question.author,
    })


@login_required
def question_create(request):
    form = QuestionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            question = form.save(commit=False)
            question.author = request.user
            question.save()
            form.save_tags(question)
        messages.success(request, "Your question has been posted.")
        return redirect(question)
    return render(request, "questions/form.html", {"form": form, "heading": "Ask a question"})


@login_required
def question_update(request, pk):
    question = get_object_or_404(Question, pk=pk)
    if question.author != request.user:
        raise PermissionDenied("Only the author can edit this question.")
    form = QuestionForm(request.POST or None, instance=question)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            question = form.save()
            form.save_tags(question)
        messages.success(request, "Question updated.")
        return redirect(question)
    return render(request, "questions/form.html", {"form": form, "heading": "Edit question"})


@login_required
def question_delete(request, pk):
    """GET shows a confirmation page, POST deletes."""
    question = get_object_or_404(Question, pk=pk)
    if question.author != request.user:
        raise PermissionDenied("Only the author can delete this question.")
    if request.method == "POST":
        question.delete()
        messages.success(request, "Question deleted.")
        return redirect("core:index")
    return render(request, "questions/confirm_delete.html", {"question": question})


# ----------------------------------------------------------------------
# Answers
# ----------------------------------------------------------------------
@login_required
@require_POST
def answer_create(request, pk):
    question = get_object_or_404(Question, pk=pk)
    form = AnswerForm(request.POST)
    if form.is_valid():
        answer = form.save(commit=False)
        answer.question = question
        answer.author = request.user
        answer.save()
        messages.success(request, "Your answer has been posted.")
        return redirect(f"{question.get_absolute_url()}#answer-{answer.pk}")
    for errors in form.errors.values():
        for error in errors:
            messages.error(request, error)
    return redirect(question)


@login_required
@require_POST
def accept_answer(request, pk):
    """Toggle 'best answer'. Only the question's author may do this."""
    answer = get_object_or_404(Answer.objects.select_related("question", "author"), pk=pk)
    if answer.question.author != request.user:
        raise PermissionDenied("Only the question's author can accept an answer.")
    accepted = answer.toggle_accept()
    messages.success(request, "Answer marked as best answer." if accepted
                     else "Best answer mark removed.")
    return redirect(f"{answer.question.get_absolute_url()}#answer-{answer.pk}")


@login_required
@require_POST
def answer_delete(request, pk):
    answer = get_object_or_404(Answer, pk=pk)
    if answer.author != request.user:
        raise PermissionDenied("Only the author can delete this answer.")
    question = answer.question
    answer.delete()
    messages.success(request, "Answer deleted.")
    return redirect(question)


# ----------------------------------------------------------------------
# Comments
# ----------------------------------------------------------------------
@require_POST
def comment_create(request, kind, pk):
    """
    Add a comment to a question or answer (kind = "question" / "answer").
    Works with AJAX (returns JSON with the rendered comment) and as a normal
    form post (redirects back), so it also works without JavaScript.
    """
    if kind not in ("question", "answer"):
        raise Http404
    ajax = request.headers.get("x-requested-with") == "XMLHttpRequest"

    if not request.user.is_authenticated:
        if ajax:
            login_url = f"{reverse('core:login')}?{urlencode({'next': request.META.get('HTTP_REFERER', '/')})}"
            return JsonResponse({"ok": False, "error": "Please log in to comment.",
                                 "login_url": login_url}, status=401)
        return redirect_to_login(request.get_full_path())

    target = get_object_or_404(Question if kind == "question" else Answer, pk=pk)
    question = target if kind == "question" else target.question
    form = CommentForm(request.POST)
    if not form.is_valid():
        error = next(iter(form.errors.values()))[0]
        if ajax:
            return JsonResponse({"ok": False, "error": error}, status=400)
        messages.error(request, error)
        return redirect(question)

    comment = form.save(commit=False)
    comment.author = request.user
    setattr(comment, kind, target)   # sets .question or .answer, the other stays NULL
    comment.save()

    if ajax:
        html = render_to_string("questions/_comment.html", {"comment": comment}, request=request)
        return JsonResponse({"ok": True, "html": html, "count": target.comments.count()})
    messages.success(request, "Comment added.")
    return redirect(question)


# ----------------------------------------------------------------------
# AJAX endpoints (all return JsonResponse)
# ----------------------------------------------------------------------
@require_GET
def ajax_live_search(request):
    """Up to 8 questions whose title or tag name contains ?q= (min 2 chars)."""
    q = request.GET.get("q", "").strip()
    if len(q) < 2:
        return JsonResponse({"results": []})
    questions = (
        Question.objects.filter(is_flagged=False)
        .filter(Q(title__icontains=q) | Q(tags__name__icontains=q))
        .distinct().prefetch_related("tags").order_by("-created_at")[:8]
    )
    results = [
        {"id": x.pk, "title": x.title, "url": x.get_absolute_url(),
         "tags": [t.name for t in x.tags.all()]}
        for x in questions
    ]
    return JsonResponse({"results": results})


def _vote_response(request, obj):
    """Shared by both vote endpoints: apply the vote and report new totals."""
    try:
        value = int(request.POST.get("value", ""))
    except ValueError:
        return JsonResponse({"ok": False, "error": "Invalid vote value."}, status=400)
    try:
        my_vote = obj.cast_vote(request.user, value)
    except VoteError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=exc.status)
    return JsonResponse({
        "ok": True,
        "score": obj.current_score(),
        "my_vote": my_vote,
        "author_id": obj.author_id,
        "author_reputation": Profile.for_user(obj.author).reputation,
    })


@require_POST
@ajax_login_required
def ajax_vote_question(request, pk):
    return _vote_response(request, get_object_or_404(Question.objects.select_related("author"), pk=pk))


@require_POST
@ajax_login_required
def ajax_vote_answer(request, pk):
    return _vote_response(request, get_object_or_404(Answer.objects.select_related("author"), pk=pk))


# ----------------------------------------------------------------------
# PDF report (ReportLab)
# ----------------------------------------------------------------------
def export_questions_pdf(request):
    """
    PDF of the Top-Rated or Trending feed (?tab=top|trending) for the chosen
    time window (?window=all|day|week|month). At most 50 questions.
    """
    tab, window = _read_tab_and_window(request.GET, tab_param="tab")
    if tab not in ("top", "trending"):
        tab, window = "top", request.GET.get("window") if request.GET.get("window") in WINDOW_LABELS else "all"

    questions = list(_rank_questions(
        Question.objects.filter(is_flagged=False).select_related("author").with_stats(),
        tab, window,
    )[:PDF_MAX_ROWS])

    tab_name = "Trending" if tab == "trending" else "Top-Rated"
    window_name = WINDOW_LABELS[window]
    heading = (f"Top {len(questions)} {tab_name} Questions - {window_name}" if questions
               else f"{tab_name} Questions - {window_name}")

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=1.5 * cm, rightMargin=1.5 * cm,
                            topMargin=1.5 * cm, bottomMargin=1.5 * cm,
                            title=heading, author="MiniStack")
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("T", parent=styles["Title"], textColor=colors.HexColor("#0d6efd"))
    head = ParagraphStyle("H", parent=styles["Normal"], textColor=colors.white, fontName="Helvetica-Bold", fontSize=9)
    cell = ParagraphStyle("C", parent=styles["Normal"], fontSize=9, leading=11)

    stamp = timezone.localtime().strftime("%d %b %Y, %I:%M %p")
    story = [
        Paragraph(escape(heading), title_style),
        Paragraph(f"<b>Filter:</b> {tab_name} &middot; {window_name} &nbsp;&nbsp; <b>Generated:</b> {stamp}",
                  styles["Normal"]),
        Spacer(1, 0.6 * cm),
    ]

    columns = ("Rank", "Title", "Author", "Votes", "Views", "Answers", "Accepted")
    rows = [[Paragraph(h, head) for h in columns]]
    for rank, q in enumerate(questions, start=1):
        rows.append([
            Paragraph(str(rank), cell),
            Paragraph(escape(q.title), cell),          # escape: Paragraph parses markup
            Paragraph(escape(q.author.username), cell),
            Paragraph(str(q.vote_score), cell),
            Paragraph(str(q.views_count), cell),
            Paragraph(str(q.answer_count), cell),
            Paragraph("Yes" if q.has_accepted else "No", cell),
        ])
    if not questions:
        rows.append([Paragraph("", cell), Paragraph("No questions in this period.", cell)]
                    + [Paragraph("", cell)] * 5)

    table = Table(rows, colWidths=[1.3 * cm, 6.7 * cm, 2.6 * cm, 1.6 * cm, 1.6 * cm, 1.9 * cm, 2.3 * cm],
                  repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0d6efd")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5fb")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(table)
    doc.build(story)

    buffer.seek(0)
    return FileResponse(buffer, as_attachment=True, filename=f"{tab}_questions_{window}.pdf",
                        content_type="application/pdf")
