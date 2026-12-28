# Rook Republic Audit Log Archive

Daily Markdown archives are stored as `YYYY/MM/YYYY-MM-DD.md`.

- Time zone: `America/Chicago`
- Schedule: every six hours, plus manual runs
- A daily file is replaced only after a complete, validated crawl.
- If a crawl fails, the previous archive is retained and the date is queued
  for recovery. Recovery starts again at page 1 because pagination can shift.
- The crawler keeps a persistent failure record in `state/failures.json`.
