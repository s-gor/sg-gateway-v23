from __future__ import annotations

from app.help.content import list_topics


def build_help_view() -> dict:
    items = []
    for topic in list_topics():
        if topic.slug == "xray":
            continue
        items.append({
            "slug": topic.slug,
            "title": topic.title,
            "summary": topic.summary,
        })
    return {"topics": items}
