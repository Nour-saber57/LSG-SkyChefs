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

## Components (frontend/js/core.js)

`kpi` (number tile) · `segments` (quick views) · `searchBox` · `drawer` (side panel) · `section` (card) · `dateChip` · `statusBadge` · `pager` · `modal` / `confirmDialog` · `toast`.
