"""Template filter that renders user Markdown safely."""
import bleach
import markdown as md
from django import template
from django.utils.safestring import mark_safe

register = template.Library()

ALLOWED_TAGS = [
    "p", "br", "hr", "strong", "em", "b", "i", "del", "code", "pre", "blockquote",
    "ul", "ol", "li", "h1", "h2", "h3", "h4", "h5", "h6", "a",
    "table", "thead", "tbody", "tr", "th", "td",
]
ALLOWED_ATTRS = {"a": ["href", "title"], "code": ["class"]}
ALLOWED_PROTOCOLS = ["http", "https", "mailto"]


@register.filter(name="markdown")
def render_markdown(text):
    """
    Markdown -> HTML -> sanitised with bleach (strips <script>, onclick=...,
    javascript: links, etc.) -> marked safe for the template.
    """
    html = md.markdown(text or "", extensions=["fenced_code", "nl2br", "tables"])
    clean = bleach.clean(
        html, tags=ALLOWED_TAGS, attributes=ALLOWED_ATTRS,
        protocols=ALLOWED_PROTOCOLS, strip=True,
    )
    return mark_safe(clean)


@register.filter
def tag_class(name):
    """Stable colour class (tag-c0 ... tag-c7) derived from the tag name."""
    return f"tag-c{sum(ord(c) for c in str(name)) % 8}"
