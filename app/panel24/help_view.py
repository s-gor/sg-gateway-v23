from __future__ import annotations

from app.help.content import get_topic, list_topics


def _allowed(topic) -> bool:
    return topic.slug != "xray"


def build_help_view() -> dict:
    return {"topics":[
        {"slug": topic.slug, "title": topic.title, "summary": topic.summary}
        for topic in list_topics() if _allowed(topic)
    ]}


def build_help_topic_view(slug: str) -> dict | None:
    topic = get_topic(slug)
    if topic is None or not _allowed(topic):
        return None
    return {
        "slug": topic.slug,
        "title": topic.title,
        "summary": topic.summary,
        "body": list(topic.body),
    }
