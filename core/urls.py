"""URL routes for the core app (namespace: `core`)."""
from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    # Questions
    path("", views.index, name="index"),
    path("questions/ask/", views.question_create, name="question_create"),
    path("questions/<int:pk>/", views.question_detail, name="question_detail"),
    path("questions/<int:pk>/edit/", views.question_update, name="question_update"),
    path("questions/<int:pk>/delete/", views.question_delete, name="question_delete"),
    # Answers
    path("questions/<int:pk>/answer/", views.answer_create, name="answer_create"),
    path("answers/<int:pk>/accept/", views.accept_answer, name="accept_answer"),
    path("answers/<int:pk>/delete/", views.answer_delete, name="answer_delete"),
    # AJAX
    path("ajax/search/", views.ajax_live_search, name="ajax_live_search"),
    path("ajax/vote/question/<int:pk>/", views.ajax_vote_question, name="vote_question"),
    path("ajax/vote/answer/<int:pk>/", views.ajax_vote_answer, name="vote_answer"),
    # Comments (kind is "question" or "answer")
    path("comments/<str:kind>/<int:pk>/add/", views.comment_create, name="comment_create"),
    # Reports
    path("reports/export/", views.export_questions_pdf, name="export_pdf"),
    # Auth + profile
    path("accounts/register/", views.register, name="register"),
    path("accounts/login/",
         auth_views.LoginView.as_view(template_name="registration/login.html",
                                      redirect_authenticated_user=True),
         name="login"),
    # LogoutView only accepts POST in Django 5+; the navbar uses a small form.
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("users/<str:username>/", views.profile, name="profile"),
]
