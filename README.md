# MiniStack

A crowdsourced Q&A platform inspired by Stack Overflow, built with Django. Users ask and answer questions, comment, vote, and earn reputation.

![Home feed](screenshots/home.png)

## Features

- **Accounts:** register, login, logout and public profiles with badges and a reputation-over-time chart
- **Questions and answers:** Markdown (sanitised), up to 5 tags per question, edit/delete by the author, one accepted answer
- **Voting and reputation:** one vote per user per post, no self-votes, every reputation change logged
- **Feeds:** Newest, Top Rated, Trending and Unanswered, with tag filter, search, pagination and time windows
- **Live updates (AJAX):** search, voting and comments without page reloads
- **PDF export:** up to 50 Top Rated or Trending questions for the chosen time window
- **Moderation:** flag or unflag posts and recalculate reputation from the Django admin
- **UI:** responsive layout with light and dark themes

## Screenshots

| Question detail | Ask a question |
|---|---|
| ![Question detail](screenshots/question-detail.png) | ![Ask a question](screenshots/ask-question.png) |

| User profile | PDF report |
|---|---|
| ![User profile](screenshots/user-profile.png) | ![PDF report](screenshots/pdf-report.png) |

## Tech stack

| Layer | Technology |
|---|---|
| Backend | Python 3.12+, Django 6.0 |
| Database | SQLite (Django ORM) |
| Frontend | Django templates, Bootstrap 5, jQuery, Chart.js |
| Other | ReportLab (PDF), Python-Markdown and bleach (safe rich text) |

## Getting started

```bash
git clone https://github.com/PushkarAgrawal17/MiniStack.git
cd MiniStack
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_data      # optional demo data
python manage.py runserver
```

Open http://127.0.0.1:8000/. The admin panel is at `/admin/`.

### Demo data

`seed_data` creates 5 users, 10 tags and 15 questions with answers, comments, votes and reputation history. Use `--flush` to rebuild it.

All demo users (`pushkarAg`, `adityaGarg`, `sparshAg`, `rudraB`, `kushK`) use the password `Demo@12345`. `pushkarAg` is also a superuser.

> These credentials are for local use only. Do not seed a public deployment with them.

### Configuration

The defaults are for local development. Set these environment variables before deploying:

| Variable | Purpose | Default |
|---|---|---|
| `DJANGO_SECRET_KEY` | Secret key | insecure development key |
| `DJANGO_DEBUG` | `1` for debug mode, `0` to disable | `1` |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated host names | `localhost,127.0.0.1` |

With debug off, static files must be served separately (for example with WhiteNoise or a web server).

## Project structure

```
qa_platform/     settings and root URLs
core/
  models.py      data models and reputation rules
  views.py       pages, AJAX endpoints, PDF export
  forms.py       forms and validation
  admin.py       moderation tools
  management/    seed_data command
templates/       HTML templates
static/          CSS and JavaScript
```

## Reputation and ranking

| Event | Effect on the post author |
|---|---|
| Upvote | +10 |
| Downvote | -5 |
| Vote switched from up to down | -15 |
| Vote switched from down to up | +15 |
| Vote retracted | previous effect reversed |
| Answer accepted | +15 (reversed if unaccepted) |
| Accepting your own answer | 0 |

Trending score = `upvotes × 2 + answers × 3 + views`. The time window filters by when the question was asked.

Reputation changes are made by explicit model methods (`cast_vote`, `toggle_accept`) rather than signals, so the logic is easy to trace.

## Known limitations

- Deleting a post does not roll back reputation already earned.
- Every page visit counts as a view.
- Answer counts in the feed include flagged answers.
- Comments are one level deep.
- No automated tests yet.

## Author

[Pushkar Agrawal](https://github.com/PushkarAgrawal17)
