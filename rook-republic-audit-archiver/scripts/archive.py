"""Render a complete daily audit log as a Markdown document."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
import re


def _md_text(value: str) -> str:
    return value.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")


def _link(label: str, url: str | None) -> str:
    safe_label = _md_text(label)
    if not url:
        return safe_label
    # Angle-bracket URLs avoid Markdown parsing problems with parentheses.
    return f"[{safe_label}](<{url}>)"


def render_daily(date_str: str, events: list[dict], pages_scanned: int,
                 scanned_at: str, pass_count: int) -> str:
    ordered = sorted(
        events,
        key=lambda e: (e.get("_page", 0), e.get("_position", 0)),
    )
    lines = [
        f"# Rook Republic Audit Log — {date_str}",
        "",
        f"> Last successful full crawl: {scanned_at}",
        "",
        f"**{len(ordered)} events** · **{pages_scanned} pages scanned** · "
        f"**{pass_count} verification pass(es)**",
        "",
        "---",
        "",
    ]

    if not ordered:
        lines += ["*No audit-log events were found for this date.*", ""]
    else:
        for event in ordered:
            actor = _link(event["actor"], event.get("actor_url"))
            line = f"- **{event['time']}** — {actor}"
            if event.get("action"):
                line += f" {event['action']}"
            if event.get("subject"):
                subject = _link(event["subject"], event.get("subject_url"))
                line += f" {subject}"
            lines.append(line)
        lines.append("")

    lines += [
        "---",
        "",
        "## Crawl summary",
        "",
        f"- Date archived: `{date_str}` (America/Chicago)",
        "- Status: **Complete**",
        f"- Completed at: `{scanned_at}`",
        f"- Pages scanned: `{pages_scanned}`",
        f"- Events archived: `{len(ordered)}`",
        f"- Verification passes: `{pass_count}`",
        "- Archive policy: rebuilt from the latest complete crawl; previous incomplete "
        "runs never replace a verified daily archive.",
        "",
    ]
    return "\n".join(lines)


def write_daily(repo_root: Path, date_str: str, content: str) -> Path:
    year, month, _day = date_str.split("-")
    target = repo_root / "audit-log" / year / month / f"{date_str}.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return target
