# mcgale.dev: audit and plan

Audience: hiring managers at robotics, UAV and AV companies. Applications go out in December 2026.

## Audit (as of 2026-11-03)

### What works
- 13 project pages with real figures, real numbers and honest status lines. The copy is plain and states where results come from simulation.
- Plain HTML/CSS/JS. No framework, loads fast, and hosts anywhere.
- One design system (`styles.css`) with a dark theme.
- Strong technical depth on Rinnegan, pursuit-evasion and the radar.

### What doesn't
| Problem | Effect |
|---|---|
| Home leads with Submersivity, then 12 cards, 2 "next up" and 5 empty coursework cards | A reader skims 19 cards before seeing the robotics/defence pitch. Empty cards read as unfinished. |
| No pitch line, no LinkedIn, CV, YouTube or About page | Hiring managers can't find the basics in 10 seconds. |
| No OG/Twitter tags, canonical URL, sitemap or robots.txt | Links pasted into LinkedIn/Slack show no preview. |
| Header, footer, crumbs and prev/next links copied by hand into 13 pages | Every reorder means hand-editing 13 files. |
| Project pages use different section layouts | Hard to compare projects. The brief asks for: problem, role, architecture, decisions, results, next. |
| 7-inch quad and CarPark have no page; the radar has no name | 3 of the 5 named projects are missing or incomplete. |
| `--ink-faint` text is about 3.3:1 contrast on paper | Fails WCAG AA for small text (card labels, footer). |
| No skip link, no focus ring, no `aria-pressed` on theme toggle | Keyboard and screen-reader gaps. |
| Fonts block first paint; ~20 MB of images, some 2000 px PNGs at 1.3 MB | Slow first load on mobile. |
| Wide tables overflow at phone width | Horizontal scroll on mobile. |
| `CNAME` removed; mcgale.dev still parked at Porkbun | The site lives only at chrismcgale.github.io. |

## Plan

**Tool:** keep plain HTML. Add `scripts/build.py` (Python stdlib only):
1. Regenerates shared parts of every page in place: `<head>` (meta, OG, Twitter, canonical), header, footer, crumbs, prev/next nav, project numbers. One ordered list in `build.py` drives all of it.
2. Copies the public files to `_site/` and writes `sitemap.xml` and `robots.txt`. Planning docs and `.claude/` stay out.
3. Lists every TODO block still on the site.

`scripts/linkcheck.py` checks every internal `href`/`src` and `#anchor` in `_site/`. CI runs both and deploys `_site/` to GitHub Pages; a broken link blocks the deploy.

**Home:** name, one-line pitch, link row (GitHub, LinkedIn, CV, YouTube), three featured projects, then the rest as a compact grid. Drop the empty coursework and "next up" cards.

**Featured three:** Rinnegan (SLAM), Doppelgan (FPGA radar), BT defender/attacker sim. They cover estimation, embedded/RF and autonomy, and all three appear in your brief. See open question 1.

**Project pages:** Doppelgan, 7-inch quad, Rinnegan, CarPark and the BT sim all use the same six sections: problem, my role, architecture (HTML block diagram that stacks on mobile), key decisions, results, next. Existing text and numbers move into those sections unchanged. Anything not on record becomes a visible TODO block.

**New order:** 01 Rinnegan · 02 Doppelgan · 03 BT sim · 04 Submersivity · 05 7-inch quad · 06 CarPark · 07 gate navigation · 08 quadrotor control · 09 fixed-wing · 10 multirotor · 11 Rook · 12 kickbox · 13 OpenScribe · 14 AQI node · 15 Voron.

**About:** data engineering to robotics in under 150 words. No employer or client names.

**Fixes:** contrast, skip link, focus ring, toggle state, non-blocking fonts, image width/height to stop layout shift, PNG/JPEG downscale and recompress, table scroll on mobile, plain 404 copy.

**Deploy:** GitHub Pages through Actions. Custom domain set in repo settings, so no `CNAME` file, which avoids the redirect trap noted in the runbook. Porkbun steps are in `DEPLOY.md`.

## Open questions for you
1. **Featured three.** Your earlier rule kept unbuilt hardware out of the top slots, and Doppelgan's RF board isn't built yet. Its FPGA chain is verified, so I featured it. Swap in Submersivity (published, physical) if you prefer.
2. **Quad compute.** Your brief says Pi 5; the Rinnegan page said Jetson. Both pages now show a TODO until you confirm.
3. **CarPark.** Is it the ECE1647 (Nonlinear Control) project? It's marked TODO.
4. **Links.** The LinkedIn URL is unknown, so it renders as a TODO. YouTube uses `youtube.com/@tightlyCoupled`; I couldn't check it from this sandbox. No CV PDF yet: drop it at `assets/docs/chris-mcgale-cv.pdf` and the build links it.
5. **Dark mode default.** Your 2026-07-02 rule makes light the default, with dark only by toggle. I kept that rule. Following the OS setting is more accessible; say if you want it.
6. **Removed coursework cards** (AER1513, ECE1756, AER1516). They had no content. They come back as pages when the work exists.

## TODO checklist
`python3 scripts/build.py` prints every TODO block left, page by page. Clear these before December.
