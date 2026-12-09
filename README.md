# vobank-site

A static landing site for the Vobank family of Claude Code plugins: Autopilot, Autopilot Panel,
Autopilot Remote, fresh-web and claude-arms.

> **Live at `https://vobank.github.io/vobank-site/`.** Hosting is free on GitHub Pages:
> `.github/workflows/pages.yml` runs the site checks and deploys `site/` on every push to `main` (repository
> Settings → Pages → Build and deployment → Source: **GitHub Actions**; a custom domain can be added there too).

<p align="center"><a href="https://vobank.github.io/vobank-site/"><img src="docs/screenshot.jpg" alt="The English landing page of the Vobank site: headline, four feature cards and the Install button" width="720"></a></p>

## What is here

```
site/                       the web root (plain HTML/CSS/JS, no build step)
  index.html                language chooser; sends visitors to their browser language
  languages.json            the 13 languages (the 12 of the plugin READMEs, plus Italiano) and their status
  en/ ru/ zh-CN/ es/ pt-BR/ de/ fr/ it/ ja/ ko/ tr/ pl/ uk/
                            all 13 languages: landing page, one page per product, replay demo
  assets/site.css           one stylesheet, light and dark theme
  assets/theme.js           applies the saved theme before first paint
  assets/site.js            theme toggle and copy buttons (optional; the site works without JS)
  assets/lang.js            root-page language redirect
  assets/replay.js          the flight recorder replay player
  assets/replay/sample-run.json   SYNTHETIC sample run (hand-written, labelled as a sample)
  assets/media/autopilot-demo.*   the 67-second Autopilot demo (animated recreation) and its poster, served from the site itself
tools/redact.py             strips personal data from a replay or log before it goes on the site
tools/check_html.py        offline check: tags are well formed, every local link and #fragment exists (CI runs it)
tests/                      redaction tests and static checks of the site
```

Pages in each language: `index.html` (hero, install, the five products, safety and privacy, the
"how autopilot works" diagram as inline SVG, the flight recorder teaser, FAQ), `autopilot.html`,
`panel.html`, `remote.html`, `fresh-web.html`, `arms.html`, `wake.html`, `replay.html`.

Every statement about the plugins comes from their READMEs. There are no star counts, download
numbers or benchmarks; the only figure of that kind is the README's own early eval result, quoted
with its caveat (n=1, "not a benchmark"). The numbers inside the replay sample are invented and the
page says so.

## Preview locally

```bash
python -m http.server 8000 --bind 127.0.0.1 -d site
```

Then open <http://127.0.0.1:8000/>. Use a local server rather than opening the files directly: the
replay demo loads its sample with `fetch`, which browsers block for `file://` pages.

## Privacy and security of the site

- Nothing is loaded from other servers: no CDNs, web fonts, analytics, trackers or cookies.
- Every page carries a Content-Security-Policy (`default-src 'none'`, scripts, styles and data from
  the same origin only, no inline scripts or styles) and `referrer: no-referrer`.
- The only thing stored in the browser is the chosen theme (`localStorage`, wrapped in `try`).
- External links go only to the plugins' GitHub repositories (`rel="noopener noreferrer"`).
- The replay player inserts data with `textContent`, never as HTML.

`tests/test_site.py` checks all of this, plus internal links and fragments, i18n completeness and
basic accessibility (one `h1`, `lang`, labelled controls and SVGs, unique ids).

## Flight recorder replay (planned)

The flight recorder does not exist yet. `replay.html` shows the idea with a hand-written synthetic
run. Format (`vobank-replay/0`, may change):

```json
{
  "format": "vobank-replay/0",
  "sample": true,
  "notice": {"en": "SAMPLE: ...", "ru": "ОБРАЗЕЦ: ..."},
  "run": {"project": "...", "goal": {"en": "..."}, "bar_total": 18, "deadline_s": 10800},
  "kinds": {"commit": {"en": "commit", "ru": "коммит"}},
  "events": [{"t": 0, "kind": "start", "readiness": 0, "limit5h": 6, "text": {"en": "...", "ru": "..."}}]
}
```

`t` is seconds since the start, `readiness` counts met bar criteria, `limit5h` is the 5-hour limit in
percent. Strings may be plain strings or per-language objects (falls back to `en`).

### Before any real replay or log goes on the site

```bash
python tools/redact.py path/to/run.json --preview                    # unified diff, writes nothing
python tools/redact.py path/to/run.json -o site/assets/replay/run.json
python tools/redact.py site/assets/replay/run.json --check           # exit 1 if anything is left
```

It replaces absolute paths (Windows, UNC, POSIX, `file://`), user names (from home-directory paths,
this computer's account, and every `--name`), machine names (`--host`, this computer, `*.ts.net`,
`*.local`), emails, API keys and tokens (Anthropic, OpenAI, GitHub, Slack, AWS, Google, JWT, Bearer,
private key blocks, long random strings), secret `key=value` pairs, long hex strings, UUIDs and IPv4
addresses with placeholders such as `<path>` and `<user>`. JSON stays valid. Relative paths, `~/...`
paths, short commit hashes, dates and URLs are kept.

It is a safety net, not a guarantee: read the `--preview` diff yourself. Known gaps: IPv6 addresses,
phone numbers, and names that appear only in free text (pass them with `--name`). The test suite
runs `--check` on every file in `site/assets/replay/`, including this computer's account names.

## Tests

```bash
python -m unittest discover -s tests -v
```

Standard library only (Python 3.9+).

## Adding a language

1. Copy `site/en/*.html` into `site/<code>/` (the folder already exists) and translate the text,
   including the `data-*` labels on `<body>`, the theme button and the replay box, the SVG `<title>`,
   `<desc>` and labels (keep each diagram line short enough to fit its box), and `<html lang>`.
2. Add the language to the replay sample: a `<code>` key next to `en` in `notice`, `goal`, `kinds`
   and each event's `text`.
3. Set its `status` to `done` in `site/languages.json`, link it in the root chooser
   (`data-lang="<code>"`), and add it to the language switcher and the `hreflang` alternates of
   every page in every language.
4. Run the tests: they fail until every page exists and every switcher lists the language.
