"""Demo content for `manage.py seed_data` (underscore prefix: not a command)."""

P, A, S, R, K = "pushkarAg", "adityaGarg", "sparshAg", "rudraB", "kushK"

# Demo-only credentials.
USERS = [
    {"username": P, "password": "Demo@12345", "first_name": "Pushkar", "email": "pushkar@example.com"},
    {"username": A, "password": "Demo@12345", "first_name": "Aditya", "email": "aditya@example.com"},
    {"username": S, "password": "Demo@12345", "first_name": "Sparsh", "email": "sparsh@example.com"},
    {"username": R, "password": "Demo@12345", "first_name": "Rudra", "email": "rudra@example.com"},
    {"username": K, "password": "Demo@12345", "first_name": "Kush", "email": "kush@example.com"},
]

TAGS = ["python", "django", "javascript", "sql", "react", "git", "docker",
        "algorithms", "css", "rest-api"]

Q_COMMENTS = [
    "Could you share the exact error message or traceback?",
    "Which version are you using? It might matter here.",
    "Can you add a minimal example that reproduces this?",
    "I ran into the same thing last week, interesting question.",
    "Have you checked the official docs? There is a good section on this.",
]
A_COMMENTS = [
    "Thanks, this worked perfectly!",
    "Great explanation, the example made it click.",
    "+1, this is how I solved it too.",
    "Small note: this also works in older versions.",
    "Could you explain a bit more why this happens?",
]

# hours_ago controls the created date so the time filters have something to show:
# 6 questions are under 24h old, 10 under a week, 13 under a month.
# Each answer is (author, body, accepted).
QUESTIONS = [
    {
        "title": 'How do I fix "CSRF verification failed" on an AJAX POST in Django?',
        "author": R, "hours_ago": 5, "views": 120, "tags": ["django", "javascript", "rest-api"],
        "body": """My jQuery `$.post()` call to a Django view keeps returning **403 Forbidden** with "CSRF verification failed". Normal forms work fine.

```js
$.post('/api/save/', {name: 'test'});
```

What am I missing?""",
        "answers": [
            (P, """Django expects the token in the `X-CSRFToken` header for AJAX calls. Read it from the cookie and set it on every request:

```js
$.ajaxSetup({
  beforeSend: function (xhr) {
    xhr.setRequestHeader('X-CSRFToken', getCookie('csrftoken'));
  }
});
```""", True),
            (A, "Also check that the cookie exists at all. If the page has no `{% csrf_token %}` tag, decorate the view that renders it with `@ensure_csrf_cookie`.", False),
        ],
    },
    {
        "title": "What is the difference between select_related and prefetch_related?",
        "author": K, "hours_ago": 30, "views": 340, "tags": ["django", "sql"],
        "body": "I keep seeing both in Django code reviews. When should I use which, and do they really make my queries faster?",
        "answers": [
            (S, """`select_related` follows **foreign key / one-to-one** relations with a SQL `JOIN`, so everything arrives in a single query.

`prefetch_related` runs a **separate query** per relation and joins the results in Python. Use it for many-to-many and reverse foreign keys.""", True),
            (P, "Rule of thumb: one object on the other side means `select_related`, a collection means `prefetch_related`. Install django-debug-toolbar to see how many queries a page really runs.", False),
        ],
    },
    {
        "title": "Why does my Python list change when I modify a copy of it?",
        "author": A, "hours_ago": 70, "views": 560, "tags": ["python"],
        "body": """```python
a = [1, 2, 3]
b = a
b.append(4)
print(a)  # [1, 2, 3, 4]
```

I only changed `b`, so why did `a` change?""",
        "answers": [
            (R, "`b = a` does not copy anything. It gives the **same list** a second name. Make a real copy with `a.copy()` or `a[:]`. For nested lists use `copy.deepcopy(a)`.", True),
            (K, "You can verify this with `a is b`, which is `True`. Both names point to one object in memory.", False),
        ],
    },
    {
        "title": "What is the difference between == and is in Python?",
        "author": S, "hours_ago": 100, "views": 410, "tags": ["python"],
        "body": "When should I use `is` instead of `==`? I get confusing results with small numbers and strings.",
        "answers": [
            (P, "`==` asks *are the values equal?* while `is` asks *is it the exact same object?* Use `is` only for singletons like `None`: `if x is None`. Small-integer caching is an implementation detail, so never rely on it.", True),
            (K, "Example: `[1] == [1]` is `True`, but `[1] is [1]` is `False` because they are two different list objects.", False),
        ],
    },
    {
        "title": "How do I center a div horizontally and vertically in CSS?",
        "author": K, "hours_ago": 200, "views": 890, "tags": ["css"],
        "body": "I tried `margin: auto` but it only centers horizontally. What is the modern way?",
        "answers": [
            (A, """Use flexbox on the parent:

```css
.parent {
  display: flex;
  justify-content: center;
  align-items: center;
  min-height: 100vh;
}
```""", True),
            (R, "CSS grid is even shorter: `display: grid; place-items: center;` on the parent.", False),
        ],
    },
    {
        "title": "Why does useEffect run twice in React 18?",
        "author": P, "hours_ago": 15, "views": 230, "tags": ["react", "javascript"],
        "body": "My `useEffect` logs twice on every page load in development. Is this a bug in my code?",
        "answers": [
            (S, "It is not a bug. In **StrictMode** during development React mounts, unmounts and mounts every component again to help you find missing cleanups. It does not happen in production builds.", True),
            (A, "Write a cleanup function that undoes whatever the effect does (clear timers, abort fetches, remove listeners). Then the double run is harmless.", False),
        ],
    },
    {
        "title": "How do I undo the last Git commit without losing my changes?",
        "author": R, "hours_ago": 400, "views": 1200, "tags": ["git"],
        "body": "I committed too early. I want the commit gone but my edits kept in the working folder.",
        "answers": [
            (K, "Run `git reset --soft HEAD~1`. This removes the commit but keeps your changes staged. Use `--mixed` (the default) if you want them unstaged.", True),
            (P, "If the commit is **already pushed**, do not rewrite history on a shared branch. Use `git revert HEAD` to create a new commit that undoes it.", False),
        ],
    },
    {
        "title": "Docker container exits immediately after starting",
        "author": A, "hours_ago": 50, "views": 180, "tags": ["docker"],
        "body": "I run `docker run myapp` and it stops right away with exit code 0. Where do I look?",
        "answers": [
            (S, "A container lives only as long as its main process. If your `CMD` finishes (or the app runs in the background) the container stops. Run `docker logs <id>` first, and make sure the app runs in the **foreground**.", True),
        ],
    },
    {
        "title": "What is the time complexity of list.append and list.insert in Python?",
        "author": P, "hours_ago": 600, "views": 300, "tags": ["python", "algorithms"],
        "body": "I need to build a queue and want to know which list operations are cheap.",
        "answers": [
            (R, "`append` is **amortized O(1)**. `insert(0, x)` is **O(n)** because every element shifts. For queues use `collections.deque`, where both ends are O(1).", True),
            (K, "`pop(0)` is O(n) on a list for the same reason. Another reason to prefer `deque`.", False),
        ],
    },
    {
        "title": "SQL: how to get the top 3 salaries in each department?",
        "author": S, "hours_ago": 900, "views": 640, "tags": ["sql"],
        "body": "Table `employees(id, name, dept_id, salary)`. I need the 3 highest paid people per department.",
        "answers": [
            (P, """Use a window function:

```sql
SELECT * FROM (
  SELECT *, DENSE_RANK() OVER (
    PARTITION BY dept_id ORDER BY salary DESC) AS rnk
  FROM employees
) t
WHERE rnk <= 3;
```""", True),
            (A, "On databases without window functions you can use a correlated subquery that counts how many higher salaries exist in the same department.", False),
        ],
    },
    {
        "title": "How can I return paginated JSON from a plain Django view?",
        "author": K, "hours_ago": 2, "views": 45, "tags": ["django", "rest-api"],
        "body": "I do not want to install Django REST Framework just for one endpoint.",
        "answers": [
            (R, """Use `Paginator`:

```python
from django.core.paginator import Paginator

page = Paginator(qs, 10).get_page(request.GET.get('page'))
return JsonResponse({
    'results': list(page.object_list.values()),
    'has_next': page.has_next(),
})
```""", False),
        ],
    },
    {
        "title": "Why does 0.1 + 0.2 not equal 0.3 in JavaScript?",
        "author": R, "hours_ago": 20, "views": 700, "tags": ["javascript"],
        "body": "`0.1 + 0.2 === 0.3` returns `false`. Is JavaScript broken?",
        "answers": [
            (A, "JavaScript uses IEEE 754 double-precision floats. Numbers like 0.1 cannot be stored exactly in binary, so tiny rounding errors appear. Python, Java and C behave the same way.", True),
            (S, "Compare with a tolerance: `Math.abs(a - b) < Number.EPSILON`. For money, store integer cents instead of floats.", False),
        ],
    },
    {
        "title": "Do I need to hash passwords myself in Django?",
        "author": S, "hours_ago": 8, "views": 95, "tags": ["django"],
        "body": "I am building a signup page. Should I hash the password before saving the user?",
        "answers": [
            (P, "No. Use `User.objects.create_user(...)` or `user.set_password(raw)`. Both hash the password for you (PBKDF2 by default). `UserCreationForm` already does this.", True),
        ],
    },
    {
        "title": "Recursion vs iteration: which is faster for Fibonacci?",
        "author": A, "hours_ago": 1000, "views": 150, "tags": ["algorithms", "python"],
        "body": "My recursive `fib(35)` takes seconds. Is a loop really that much faster?",
        "answers": [
            (K, "Naive recursion is O(2^n) because it recomputes the same values. Add memoization with `functools.lru_cache` and it drops to O(n).", True),
            (R, "An iterative loop with two variables is O(n) time and O(1) space, and has no recursion depth limit.", False),
        ],
    },
    {
        "title": "How do I send a JSON POST request with fetch?",
        "author": P, "hours_ago": 3, "views": 60, "tags": ["javascript", "rest-api"],
        "body": "I need to send an object to my backend and read the JSON reply. What are the right headers and body setup?",
        "answers": [],  # left unanswered on purpose, for the "Unanswered" tab
    },
]
