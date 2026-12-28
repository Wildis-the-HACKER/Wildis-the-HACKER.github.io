# Rook Republic Audit Archiver

A GitHub Actions project that archives the public Chess.com club audit log:

`https://www.chess.com/club/the-rook-republic-chess-club/log`

## Setup

1. Create a GitHub repository and upload this project.
2. In **Settings → Actions → General**, ensure workflow permissions allow
   read/write access to repository contents.
3. Push to the default branch. The workflow runs every six hours; it can also
   be started manually from the Actions tab.
4. Review the first run's log. Chess.com may rate-limit or challenge automated
   requests; the crawler deliberately refuses to treat challenge pages as
   successful crawls.

## Archive layout

`audit-log/YYYY/MM/YYYY-MM-DD.md`

Persistent state:
- `state/crawler.json`: dates waiting for recovery and their retry deadlines.
- `state/failures.json`: timestamped failure history.

## Recovery behavior

- The current calendar date is determined in `America/Chicago`.
- Each run crawls from page 1 through the last page containing that date.
- A date's Markdown file is rewritten only after a complete crawl and a page-1
  stability check.
- On failure, the first failure timestamp is retained and the date is retried
  six hours later. Older incomplete dates are recovered alongside the new
  current date after midnight.
- Recovery re-crawls from page 1 rather than resuming at an old page number.
  This catches entries added while pagination shifted; duplicates are removed.
- `recovery_from` records six hours before the first failure. The crawler
  re-fetches the whole target date, which is safer than limiting recovery to a
  timestamp window.

## Important first-run check

The supplied HTML sample was captured while signed in. This first implementation
uses ordinary HTTP requests and does not store login cookies or credentials.
If Chess.com serves the workflow a login page, challenge page, or different
HTML, the parser will fail safely and preserve the previous archive. Check the
first GitHub Actions run before relying on the schedule.
