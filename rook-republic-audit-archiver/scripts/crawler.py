"""Scheduled Chess.com audit-log crawler with retry/recovery state."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import hashlib
import json
import os
import sys
import time

import requests

from parser import ParseError, parse_page
from archive import render_daily, write_daily

CLUB_URL = "https://www.chess.com/club/the-rook-republic-chess-club/log"
LOCAL_TZ = ZoneInfo("America/Chicago")
RETRY_HOURS = 6
MAX_HTTP_ATTEMPTS = 3
MAX_STABILITY_PASSES = 3
REQUEST_TIMEOUT = 35
ROOT = Path(__file__).resolve().parents[1]
STATE_DIR = ROOT / "state"
CRAWLER_STATE = STATE_DIR / "crawler.json"
FAILURE_LOG = STATE_DIR / "failures.json"


def now_local() -> datetime:
    return datetime.now(LOCAL_TZ)


def iso_now() -> str:
    return now_local().isoformat(timespec="seconds")


def read_json(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        raise RuntimeError(f"State file {path} is unreadable; refusing to overwrite it.")


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temp.replace(path)


def fingerprint(event: dict) -> str:
    stable = "|".join(str(event.get(k, "")) for k in
                      ("date", "time", "actor_url", "action", "subject", "subject_url"))
    return hashlib.sha256(stable.encode("utf-8")).hexdigest()


def get_page(session: requests.Session, page: int) -> dict:
    url = CLUB_URL if page == 1 else f"{CLUB_URL}?&page={page}"
    last_error = None
    for attempt in range(1, MAX_HTTP_ATTEMPTS + 1):
        try:
            response = session.get(url, timeout=REQUEST_TIMEOUT)
            if response.status_code >= 500 or response.status_code in (408, 429):
                raise requests.HTTPError(f"HTTP {response.status_code}", response=response)
            response.raise_for_status()
            content_type = response.headers.get("Content-Type", "")
            if "html" not in content_type.lower():
                raise RuntimeError(f"Unexpected Content-Type: {content_type!r}")
            if len(response.text) < 1500:
                raise RuntimeError("Response is suspiciously short; not treating it as a valid page.")
            lowered = response.text.lower()
            if any(token in lowered for token in ("captcha", "verify you are human",
                                                   "temporarily unavailable")):
                raise RuntimeError("Chess.com returned a challenge or maintenance page.")
            return parse_page(response.text, response.url)
        except (requests.RequestException, ParseError, RuntimeError) as exc:
            last_error = exc
            if attempt < MAX_HTTP_ATTEMPTS:
                time.sleep(2 ** (attempt - 1))
    raise RuntimeError(f"Page {page} failed after {MAX_HTTP_ATTEMPTS} attempts: {last_error}")


def crawl_pass(session: requests.Session, target_date: str) -> tuple[list[dict], int, str]:
    first = get_page(session, 1)
    if first["page"] != 1:
        raise RuntimeError(f"Requested page 1, received page {first['page']}.")
    total_pages = first["total_pages"]
    collected = []
    pages_scanned = 0
    first_page_signature = [fingerprint(e) for e in first["events"] if e["date"] == target_date]

    def consume(page_data: dict, page_number: int) -> bool:
        """Return True once the requested date boundary has been crossed."""
        nonlocal pages_scanned
        pages_scanned += 1
        found_older = False
        for position, event in enumerate(page_data["events"]):
            if event["date"] == target_date:
                event["_page"] = page_number
                event["_position"] = position
                collected.append(event)
            elif event["date"] < target_date:
                found_older = True
            elif event["date"] > target_date:
                # Future-dated content is unusual; keep scanning rather than
                # incorrectly concluding that today's entries are complete.
                continue
        return found_older

    if consume(first, 1):
        return collected, pages_scanned, "|".join(first_page_signature)

    for page in range(2, total_pages + 1):
        page_data = get_page(session, page)
        if page_data["page"] != page:
            raise RuntimeError(f"Requested page {page}, received page {page_data['page']}.")
        if page_data["total_pages"] != total_pages:
            raise RuntimeError(
                f"Pagination changed during crawl ({total_pages} to "
                f"{page_data['total_pages']} pages); retrying from page 1 next run."
            )
        if consume(page_data, page):
            break
        # Reaching the final page is also a valid end condition.
    else:
        # The for loop completed without an older-date marker.
        pass

    return collected, pages_scanned, "|".join(first_page_signature)


def crawl_stable_day(session: requests.Session, target_date: str):
    """Repeat if page 1 changes during a pass, reducing pagination-shift gaps."""
    prior_signature = None
    union = {}
    max_pages = 0
    for pass_number in range(1, MAX_STABILITY_PASSES + 1):
        events, pages, start_signature = crawl_pass(session, target_date)
        for event in events:
            union[fingerprint(event)] = event

        # Re-read page 1. If its target-date entries changed, a new event may
        # have shifted the pagination while pages were being traversed.
        end_page = get_page(session, 1)
        end_signature = "|".join(
            fingerprint(e) for e in end_page["events"] if e["date"] == target_date
        )
        max_pages = max(max_pages, pages)

        if start_signature == end_signature and (
            prior_signature is None or prior_signature == start_signature
        ):
            return list(union.values()), max_pages, pass_number

        prior_signature = end_signature

    raise RuntimeError(
        f"Page 1 kept changing during {MAX_STABILITY_PASSES} verification passes; "
        "leaving the existing archive untouched and retrying later."
    )


def record_failure(target_date: str, error: str, state: dict, failures: list):
    now = now_local()
    pending = state.setdefault("pending_dates", {})
    entry = pending.setdefault(target_date, {})
    first_failure = entry.get("first_failure_at") or now.isoformat(timespec="seconds")
    retry_at = (now + timedelta(hours=RETRY_HOURS)).isoformat(timespec="seconds")
    entry.update({
        "status": "incomplete",
        "first_failure_at": first_failure,
        "last_failure_at": now.isoformat(timespec="seconds"),
        "next_retry_at": retry_at,
        "last_error": error,
        "recovery_from": (
            datetime.fromisoformat(first_failure) - timedelta(hours=RETRY_HOURS)
        ).isoformat(timespec="seconds"),
    })
    failures.append({
        "date": target_date,
        "failed_at": now.isoformat(timespec="seconds"),
        "first_failure_at": first_failure,
        "retry_at": retry_at,
        "error": error,
    })


def process_date(session: requests.Session, target_date: str, state: dict, failures: list):
    pending = state.setdefault("pending_dates", {})
    existing = pending.get(target_date, {})
    if existing.get("next_retry_at"):
        retry_at = datetime.fromisoformat(existing["next_retry_at"])
        if now_local() < retry_at:
            print(f"SKIP {target_date}: next retry is {retry_at.isoformat()}")
            return

    try:
        events, pages, passes = crawl_stable_day(session, target_date)
        completed = iso_now()
        content = render_daily(target_date, events, pages, completed, passes)
        path = write_daily(ROOT, target_date, content)
        pending.pop(target_date, None)
        state.setdefault("last_success", {})[target_date] = {
            "completed_at": completed,
            "event_count": len(events),
            "pages_scanned": pages,
            "verification_passes": passes,
        }
        print(f"COMPLETE {target_date}: {len(events)} events, {pages} pages -> {path}")
    except Exception as exc:
        message = str(exc)
        record_failure(target_date, message, state, failures)
        print(f"INCOMPLETE {target_date}: {message}")


def main() -> int:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    state = read_json(CRAWLER_STATE, {"pending_dates": {}, "last_success": {}})
    failures = read_json(FAILURE_LOG, [])

    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (compatible; RookRepublicAuditArchive/1.0; "
                      "+https://github.com/)",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    })

    today = now_local().date().isoformat()
    # Pending dates are older recovery targets. Always include today, but do
    # not retry an older target until its six-hour retry time has arrived.
    targets = sorted(set(state.get("pending_dates", {}).keys()) | {today})
    for target in targets:
        process_date(session, target, state, failures)

    state["last_run_at"] = iso_now()
    state["timezone"] = "America/Chicago"
    state["retry_interval_hours"] = RETRY_HOURS
    write_json(CRAWLER_STATE, state)
    write_json(FAILURE_LOG, failures)

    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as out:
            out.write("# Rook Republic audit archiver\n\n")
            out.write(f"- Run time: `{iso_now()}`\n- Club: [Rook Republic]({CLUB_URL})\n")
            out.write(f"- Pending recovery dates: {len(state.get('pending_dates', {}))}\n")
            for date, item in sorted(state.get("pending_dates", {}).items()):
                out.write(f"- **{date}**: incomplete; next retry `{item.get('next_retry_at')}`\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
