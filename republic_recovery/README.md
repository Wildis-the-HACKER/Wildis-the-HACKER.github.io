# Rook Republic Recovery

Backend scaffold for rebuilding the Rook Republic Chess.com sidebar while
preserving its original sections, content, links, and blue/cyan visual identity.

## Current stage

This starter contains:
- `config.json` — club identity, theme, dimensions, API settings, and paths.
- `data/*.json` — editable structured sidebar content seeded from the supplied
  after-crash HTML.
- `data/events.txt` — event database placeholder using the established format.
- `generator/api.py` — Chess.com PubAPI client with serial requests, a 12-hour
  minimum cache, ETag/Last-Modified support, retries, and stale-cache fallback.

The renderer exports separate PNG sections for the census, newest citizens,
achievements, Hall of Heroes, partner clubs, and Quick Links. HTML companions and
the GitHub Actions workflow will be added in later stages.

## Setup

```bash
python -m pip install -r requirements.txt
python -m generator.api
python -m generator.build
```

Run commands from this directory. `python -m generator.api` prints and caches an API snapshot.
`python -m generator.build` refreshes the snapshot and renders PNGs into `images/`.
The first build needs network access to Chess.com; avatar downloads are optional and cached locally.

## API notes

- Club member count comes from the club profile's `members_count` field.
- Newest citizens are derived by merging `weekly`, `monthly`, and `all_time`,
  de-duplicating usernames, and sorting by their `joined` Unix timestamps.
- Active matches count both `registered` and `in_progress` matches, matching
  the original sidebar's calculation.
- Newest-citizen profile and stats lookups are serial and limited to the
  configured top N.
- Chess.com says PubAPI endpoint data refreshes at most once every 12 hours.
  The client therefore enforces a minimum 12-hour local cache interval.
- If a refresh fails and a cached response exists, the client can use stale
  data and add a warning instead of breaking the whole build.

## Important data review items

- `partners.json` preserves the partner name and URL from the HTML, but flags
  their mismatch for review.
- `quick_links.json` preserves source URLs and flags malformed-looking
  addresses rather than guessing corrections.
- `heroes.json` imports the ROOOK records and their displayed labels from the
  supplied HTML, including source numbering irregularities.
- The achievement completion states are copied from the supplied HTML and
  should be checked against the current club status before launch.

## Attribution

This is an independent community project and is not affiliated with Chess.com.


## HTML companion pages

The `pages/` folder contains the browser-based companions for features that no
longer fit inside the Chess.com sidebar:

- `pages/index.html` — interactive hub
- `pages/navbar.html` — Republic navigation directory
- `pages/calendar.html` — reads `../data/events.txt` in the original
  blank-line-separated `Date / Event / Time / Link` format
- `pages/snake.html` — standalone Snake game
- `pages/extras.html` — Royal Emergency, Rat Cursor, Mouse Mutation, and
  Custom Cursor effects

Shared styling and scripts live in `assets/css/` and `assets/js/`. Publish the
repository with GitHub Pages enabled, then open the pages at
`https://<your-github-pages-domain>/republic_recovery/pages/`.

Important: the current `data/events.txt` in the starter project is only a
template. The calendar will show an empty-state message until the actual event
records are added. These pages do not use iframes or embed themselves into
Chess.com; link to them from a place where Chess.com permits ordinary links.


## Image-to-companion connection

`pages/sidebar.html` stacks the generated PNG sections in the original sidebar
order. The census and newest-citizen sections link to the Chess.com club and
member list; Hall of Heroes links to its submission form; achievements,
partners, and Quick Links lead to the relevant companion directory anchors.
The top navigation links to the calendar, Snake, and Republic Extras pages.

The PNGs must exist in `images/` for this page to display them. Generate them
with `python -m generator.build`, then commit the output images. The
`07-announcements.png` section is optional and is emitted only when
`data/announcements.json` has items.

Raster text cannot make each individual word or link independently clickable.
The Quick Links image therefore opens the full HTML directory; its individual
destinations remain accessible there. This keeps the original image-based
appearance while providing working navigation.



## Automated sidebar refresh

The repository-root workflow at `.github/workflows/refresh-sidebar.yml`
rebuilds the sidebar PNGs automatically twice per day and can also be run
manually from GitHub Actions.

### What the workflow does

1. Checks out the repository and installs `requirements.txt`.
2. Restores the Chess.com PubAPI response cache between workflow runs.
3. Runs `python -m generator.build` from the `republic_recovery/` folder.
4. Commits and pushes only changed files in `republic_recovery/images/`.
5. Leaves the editable data files, companion pages, and event calendar alone.

The workflow uses GitHub's built-in `GITHUB_TOKEN`; no personal access token
or repository secret needs to be created. The repository must allow GitHub
Actions to write to repository contents.

### Enable it in GitHub

1. Put `.github/workflows/refresh-sidebar.yml` in the **repository root**,
   not inside `republic_recovery/`.
2. In the repository, open **Settings → Actions → General**.
3. Under **Workflow permissions**, select **Read and write permissions**
   and save.
4. Open the **Actions** tab and select **Refresh Rook Republic Sidebar**.
5. Choose **Run workflow** to test the first build.

Scheduled runs are set for 06:17 and 18:17 UTC. GitHub-hosted scheduled
workflows are best-effort and may start later than the exact cron time.
The generator enforces its 12-hour API cache window, so a manual run soon
after a successful refresh may reuse cached Chess.com responses rather than
making another batch of API requests.

### First-run notes

- The first run has no saved API cache, so it makes the initial Chess.com
  PubAPI requests and may take a little longer.
- If Chess.com is temporarily unavailable and a prior cache exists, the
  generator can render from stale cached data and report warnings in the
  workflow log.
- If the first run fails because no cache exists and Chess.com cannot be
  reached, check the Actions log and retry later.
- Generated PNGs are committed to `republic_recovery/images/`. The
  `pages/sidebar.html` companion page reads those files, so GitHub Pages
  will serve the updated sections after the commit is published.
- GitHub Pages must already be enabled for the repository.

### Before the first public refresh

Review `config.json`: the current `founded_date` and `member_goal` are
starter values and should be corrected if they are not current. Also review
the seeded achievements, partner destination, and flagged Quick Links
before treating the generated images as final.
