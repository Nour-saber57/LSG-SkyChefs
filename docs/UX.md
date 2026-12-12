# Interface design notes

Written after the first Arabic version was reviewed as "overwhelming".
These rules keep new screens consistent.

## What made it feel heavy

| Problem | Example (before) |
|---|---|
| Too many equal choices | HR sidebar: 20 links at the same weight; request inbox: 9 filters shown before any request |
| Everything competing for attention | 9 number cards with coloured stripes on the HR dashboard; dark navy sidebar; bold everywhere |
| Details pushed the list away | Opening a request appended a long panel under the list |
| Mixed controls | Reply, internal note, decisions, assignment, deadline and upload all visible at once |
| Duplicates | Sign-out twice, notifications twice, the same links three times on the employee home |

## Principles

1. **One primary task per screen.** Employee home: "what do you need today?". HR dashboard: "what needs attention?".
2. **Progressive disclosure.** Rare filters sit behind "فلاتر إضافية"; secondary statistics behind "المزيد من الإحصاءات"; uploads behind "إرفاق مستند".
3. **Quick views before filters.** Pill-shaped views with counts (المفتوحة، الجديدة، المتأخرة، غير المسندة، المسندة إليّ) cover the common questions in one click.
4. **Details beside the list.** Requests, employees and courses open in a side panel (drawer); the list keeps its place. Escape or clicking outside closes it.
5. **Next action first.** In a request: the action area comes first, with a clear switch between "رد على الموظف" and "ملاحظة داخلية"; one primary button, rejection styled as a warning.
6. **Colour means something.** Neutral surfaces; colour only for status, attention (overdue) and the primary button. Numbers are quiet unless they need action.
7. **Short navigation.** Grouped sidebar with small section labels; sub-items only open inside their section; profile and sign-out in the account menu.
8. **Mobile first-class.** Two-column tiles and numbers, off-canvas menu, no horizontal scrolling (checked by the end-to-end test).

## Brand layer (December 2026)

Colours come from the logo: navy `#0a2559` (sidebar, hero banners, icons) and gold `#f5a623`
(the one call-to-action per banner, the active menu item, the logo stripes). Gold is never used for
text on white (contrast) and never for status. The sign-in page is unchanged.

* **Hero banner** (`.hero`) opens both home screens: navy gradient, the logo's gold stripes and the
  sign-in page's gold corner diagonal. It holds one sentence that explains the situation in plain
  Arabic, one headline figure (HR: open requests) and one gold primary action.
* **HR dashboard order** — answers one question per block, top to bottom: *how much is open?*
  (hero) → *what needs attention?* (four tiles with an icon and a one-line explanation, each opens the
  matching list) → *where are requests now?* (four-stage journey: waiting → in review → waiting to
  close → closed) → *what do I do first?* (requests HR still owes, in deadline order, with "late N
  days / due today / N days left" chips) beside *which services?* (bars) → *how busy has it been?*
  (30-day columns) → courses (stacked participation bar) and workload. Secondary numbers and recent
  actions stay behind "المزيد من الإحصاءات".
* **Employee home** — hero with "can I submit today?", three counts; service tiles; a parcel-style
  tracker of the most recent open request (submitted → review → answer/decision → closed), other
  open requests, the latest HR reply, and what is coming up.
* **Charts** (`frontend/js/charts.js`): thin marks with 4 px rounded ends, recessive grid, the value
  axis on the reading-start side, time running right-to-left in Arabic, a label only on the peak,
  hover tooltips, and a screen-reader table for every chart. Palette validated with the dataviz
  checks: series `#3366cc` / `#c77d0a` on light, `#5b8def` / `#c78a24` on dark (`--series-1/2`).
  Raw logo navy/gold fail chart contrast checks, so charts use these derived steps.
* **Motion**: screens rise in one after another (70 ms apart), numbers count up, bars grow from the
  baseline, side panels slide in from the reading side, dialogs pop. Loading shows skeleton lines.
  Everything is switched off under `prefers-reduced-motion`.

## Components (frontend/js/core.js)

`kpi` (number tile, optional icon and hint) · `countUp` · `stagger` · `logo` · `segments` (quick views) · `searchBox` · `drawer` (side panel) · `section` (card) · `dateChip` · `statusBadge` · `pager` · `modal` / `confirmDialog` · `toast`.
Charts: `columnChart` · `barList` · `segmentBar` (`frontend/js/charts.js`).
Phase 3 (`frontend/js/cases.js`, `frontend/js/survey.js`): `caseBadge` · `caseTimeline` · `employeePicker` (search, tick one or several people) · `openSurvey` (evaluation form in a side panel).

## Phase 3 patterns

* **Say what an action means.** "تأكيد الاطلاع" is always followed by a hint that it means "I have seen it", not consent or a signature (contracts, disciplinary notices). The complaint form says the complaint is not anonymous. The evaluation form says who will see the answers. "Aggregate" results are never presented as anonymous.
* **One fixed sequence per service.** Document services show only the next valid buttons: start review → ready for collection → record collection. Decisive and collection steps ask for confirmation. Clarification needs a message.
* **The employee's next step is visible.** When HR asks a question or a document is ready, the request opens with a coloured note (warning = answer needed; success = come and collect), and the reply box sits at the top.
* **Private by default.** Medical certificates, complaints and disciplinary notices show generic text in notifications. The disciplinary page shows the fixed notice only; internal references and notes are visibly marked "internal".
* **Navigation follows permissions.** HR staff see only the sections they may open. An account without the request inbox gets a short home page listing its areas instead of empty request charts.
* **Evaluation results without decoration.** One average per question plus a 1–5 distribution bar (orange–neutral–blue, distinguishable with colour blindness, with legend and an accessible text label), response rate, comments, and CSV export.
* **Settings stay plain.** Targets are a number and a unit per service. Message templates show the approved default text, and only changed wording is stored.
