"""Parse Chess.com club audit-log HTML into normalized event records."""
from __future__ import annotations

from datetime import datetime
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup

BASE_URL = "https://www.chess.com"


class ParseError(RuntimeError):
    pass


def _text(node) -> str:
    return " ".join(node.stripped_strings) if node else ""


def parse_page(html: str, page_url: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    root = soup.find(id="clubs-root-index")
    if root is None:
        raise ParseError("Missing #clubs-root-index; page may be a login, challenge, or error page.")

    current_page = root.get("data-current-page")
    total_pages = root.get("data-total-pages")
    if not current_page or not total_pages:
        raise ParseError("Pagination metadata is missing.")

    try:
        current_page = int(current_page)
        total_pages = int(total_pages)
    except ValueError as exc:
        raise ParseError("Pagination metadata is not numeric.") from exc

    if current_page < 1 or total_pages < 1 or current_page > total_pages:
        raise ParseError(f"Invalid pagination metadata: page {current_page} of {total_pages}.")

    events = []
    active_date = None

    # These two classes are siblings in document order. Tracking them in order
    # associates each event with the date heading immediately above its group.
    markers = root.find_all("div", class_=["clubs-audit-log-date", "clubs-audit-log-item"])
    for marker in markers:
        classes = marker.get("class", [])
        if "clubs-audit-log-date" in classes:
            date_text = _text(marker)
            try:
                active_date = datetime.strptime(date_text, "%b %d, %Y").date().isoformat()
            except ValueError as exc:
                raise ParseError(f"Unrecognized audit date heading: {date_text!r}") from exc
            continue

        if "clubs-audit-log-item" not in classes:
            continue

        content = marker.find(class_="clubs-audit-log-type")
        timestamp_node = marker.find("p", class_="clubs-audit-log-create-time")
        actor = content.find("a", class_="clubs-audit-log-titles") if content else None
        if not content or not timestamp_node or not actor or not active_date:
            raise ParseError("An audit-log entry is missing its actor, date, or timestamp.")

        subject = content.find("span", class_="clubs-audit-log-subject-title")
        actor_name = _text(actor)
        actor_url = urljoin(page_url, actor.get("href", ""))
        timestamp = _text(timestamp_node).replace("\u202f", " ").replace("\u00a0", " ")

        # Extract the action text while excluding the actor, subject, and empty
        # decorative paragraph. This keeps Chess.com's wording intact.
        pieces = []
        for child in content.children:
            if child is actor or (getattr(child, "name", None) == "span"
                                  and "clubs-audit-log-subject-title" in child.get("class", [])):
                continue
            if getattr(child, "name", None) == "p":
                continue
            if getattr(child, "name", None):
                value = _text(child)
            else:
                value = str(child).strip()
            if value:
                pieces.append(value)
        action = " ".join(" ".join(pieces).split())

        subject_text = _text(subject)
        subject_link = subject.find("a", href=True) if subject else None
        subject_url = urljoin(page_url, subject_link["href"]) if subject_link else None

        events.append({
            "date": active_date,
            "time": timestamp,
            "actor": actor_name,
            "actor_url": actor_url,
            "action": action,
            "subject": subject_text,
            "subject_url": subject_url,
        })

    if not events and not soup.find(id="pagination-bottom"):
        raise ParseError("Page contains no audit entries and no recognized pagination footer.")

    return {
        "page": current_page,
        "total_pages": total_pages,
        "events": events,
    }
