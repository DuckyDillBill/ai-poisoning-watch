# Phantom Brand Index site: design plan

## Subject, audience, job

- **Subject:** an open measurement instrument. Every night it asks AI assistants for brand recommendations and checks each brand against public records (NIH DSLD, Open Beauty Facts, DNS, RDAP).
- **Audience:** AI trust and safety teams, brand-protection firms, journalists, researchers. They distrust marketing and trust method.
- **Primary job:** state the current number with its uncertainty, prove the method is auditable, and start conversations.
- **Not the job:** look alarming. The honest result today is 0 of 70 (no web search), an upper bound near 4%.

## Direction: "test report"

The page reads like an instrument's test report or calibration certificate: a light, cool document with figure plates, a margin rail that carries figure numbers and sources, and an engineering title block as the footer. It borrows depth from viridisuav.com (real units, domain-specific charts, candid status, title-block footer) but not its dark look.

Reference moves taken from real sites:
- **Our World in Data:** a source line under every figure.
- **Citizen Lab:** a confidence statement beside every finding.
- **Web Almanac:** the page is pinned to a dated run.
- **Cloudflare Radar and USGS:** raw machine-readable data is first-class in the nav.
- **Mozilla Observatory:** named tests with pass rules a reader can audit.

## Tokens

### Colour

| Name | Hex | Role |
|---|---|---|
| Paper | `#EEF1F3` | page ground, cool not cream |
| Plate | `#E1E6EA` | figure fields (replaces cards and shadows) |
| Ink | `#16233A` | Prussian ink for text and line work |
| Ink 2 | `#4D5B6B` | secondary text, axes |
| Rule | `#BCC6CF` | grid lines, table rules |
| Listed | `#2D6A57` | verified footprint (deep viridian, a nod to Viridis) |
| Flag | `#C42B1C` | low footprint; reserved for that state only |
| Review | `#A86A00` | needs review |
| Pending | dashed `#8A97A5` | not measured yet |

### Type

- **Public Sans (variable):** the US Web Design System face, the civic vernacular of public records. It is used for display and body.
  - Display: 760 weight, tight tracking, sentence case.
  - Body: 17/28.
- **IBM Plex Mono:** only for literal machine output, such as domains, dates, request URLs, hashes and verdict ids.
- No all-caps labels and no eyebrows. Hierarchy comes from size and weight.
- Scale (1.25): 14, 17, 21, 27, 34, 43, 54, 68.

### Layout

```
| rail (figure no., source) | main column (≤ 68ch text, figures run wider) |
```

Left-aligned throughout. Figures sit on Plate fields with no shadow and a 2px radius. Text never runs past 68ch.

## Sections

1. **Header.** Wordmark, links (Method, Check a brand, Runs, Data), and run status (last run date, next run time).
2. **Hero.** Headline question at left. **Fig. 1 is the specimen trace**, the signature element: an illustrative assistant answer whose brand names are pulled out and run through the four tests, landing on verdicts. This is the page's single orchestrated motion. Brand names are invented and the domains use the reserved `.example` TLD (RFC 2606), so the illustration can never point at a real company.
3. **The number.** **Fig. 2:** the observed rate drawn as an interval on a 0–20% axis, with exact one-sided 95% bound from latest.json, a scope statement, and arms (search off, search on; pending is shown as pending). **Fig. 3:** a what-if bound calculator (slider).
4. **Method.** **Fig. 4:** the decision tree, mirroring `classify()` in `pwatch/verify.py` verdict for verdict, with the strict matching rules and their test cases.
5. **Check a brand yourself.** **Fig. 5:** the live instrument. The verifier is ported to JS and runs in the visitor's browser against the same public APIs. Every stage shows its request URL, latency and raw value, and the matching path in Fig. 4 lights up. A blocked or failed source becomes `check_failed`, never real or fake.
6. **Runs.** **Fig. 6:** the ledger from history.json. **Fig. 7:** the category × arm matrix, where pending cells are visibly empty.
7. **Context.** Dated, cited public evidence (Microsoft Feb 2026, CCTV 315 Mar 2026, Cornell WARP, FORGE arXiv 2606.13610, Podqi Nov 2026). Each item is labelled with what it measured, which is not this.
8. **Data and contact.** JSON downloads with size and date, plus the contact line.
9. **Footer.** A title block (Project, Sheet, Rev, Run, Sources, Licence, Contact).

## Principles

- Every number comes from `data/*.json` at runtime or is computed from it. The page contains no typed-in statistics.
- Every figure has a source line and a scope.
- Empty and pending states are designed, not hidden.
- Motion only in Fig. 1 on load, and in response to a person's action. `prefers-reduced-motion` shows the final state.
- Boldness is spent in one place, the trace. Everything else stays quiet.

## Plan review (generic-default check)

- **Hero.** The first idea was a big "0%" with a small label, which is the stats-hero default. It was replaced by the specimen trace, which shows the method instead of a number.
- **Palette.** The research suggested a cool grey and teal "lab" look, which could drift to SaaS blue. Ink is Prussian, not tech-blue, and red is reserved for one meaning.
- **Rules.** A hairline-heavy test report risks the broadsheet tell. Structure comes from tinted figure plates and the rail instead of rules everywhere.
- **Numbering.** "Fig. n" is used because these really are referenced figures. There are no 01/02/03 section markers.

## Stack

- Vanilla HTML and ES modules, with no build step.
- Fonts are self-hosted (OFL).
- Charts are hand-written SVG.
- `js/verify.js` is unit-tested with `node --test` (`site/tests/`) against the same strict-matching cases as the Python verifier.
