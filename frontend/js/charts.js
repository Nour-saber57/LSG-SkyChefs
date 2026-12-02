// Small, dependency-free charts following the dataviz rules:
// one hue per scale (brand blue), thin marks with rounded data ends,
// recessive grid, selective labels, hover tooltips, and a table for
// screen readers so no value depends on colour or hover alone.

import { el, formatDay, formatNumber } from "./core.js";

const NS = "http://www.w3.org/2000/svg";
const svgEl = (tag, attrs = {}) => {
  const node = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, String(v));
  return node;
};
const isRtl = () => document.documentElement.dir === "rtl";

// Top of the value axis: an even whole number, so the middle tick is whole too.
function niceMax(value) {
  if (value <= 2) return 2;
  if (value <= 4) return 4;
  const step = Math.pow(10, Math.floor(Math.log10(value))) / 2;
  const max = Math.ceil(value / step) * step;
  return max % 2 ? max + 1 : max;
}

/** Column path with a 4px rounded top and a square base. */
function columnPath(x, y, w, h) {
  const r = Math.min(4, w / 2, h);
  return `M${x},${y + h} V${y + r} Q${x},${y} ${x + r},${y} H${x + w - r} Q${x + w},${y} ${x + w},${y + r} V${y + h} Z`;
}

function srTable(caption, rows) {
  return el("table", { class: "sr-only" }, el("caption", { text: caption }),
    el("tbody", {}, rows.map(([a, b]) => el("tr", {}, el("th", { scope: "row", text: a }), el("td", { text: b })))));
}

/**
 * Daily counts: [{date: "2026-11-01", count: 3}, ...]. Time runs in the
 * reading direction (right to left in Arabic).
 */
export function columnChart(points, { caption, unit = "" } = {}) {
  const width = 640, height = 190, axisW = 34, pad = 8, top = 22, bottom = 26;
  const rtl = isRtl();
  // The value axis sits on the reading-start side (right in Arabic).
  const x0 = rtl ? pad : axisW;
  const x1 = rtl ? width - axisW : width - pad;
  const plotW = x1 - x0, plotH = height - top - bottom;
  const max = niceMax(Math.max(0, ...points.map((p) => p.count)));
  const slot = plotW / Math.max(points.length, 1);
  const barW = Math.min(24, Math.max(4, slot * 0.62));
  // Time runs in the reading direction: oldest at the start side.
  const xFor = (i) => x0 + (rtl ? points.length - 1 - i : i) * slot + (slot - barW) / 2;

  const svg = svgEl("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": caption });
  const grid = svgEl("g", { class: "grid" });
  const axis = svgEl("g", { class: "axis" });
  for (const tick of [0, max / 2, max]) {
    const y = top + plotH - (tick / max) * plotH;
    grid.append(svgEl("line", { x1: x0, x2: x1, y1: y, y2: y }));
    const label = svgEl("text", { x: rtl ? x1 + 6 : x0 - 6, y: y + 4, "text-anchor": rtl ? "start" : "end" });
    label.textContent = formatNumber(Math.round(tick));
    axis.append(label);
  }
  svg.append(grid, axis);

  const tip = el("div", { class: "chart-tip", role: "presentation" });
  const wrap = el("div", { class: "chart" }, svg, tip);
  const peak = points.reduce((best, p, i) => (p.count > (points[best]?.count ?? -1) ? i : best), 0);

  points.forEach((point, i) => {
    const h = (point.count / max) * plotH;
    const x = xFor(i);
    const y = top + plotH - h;
    if (point.count > 0) {
      const bar = svgEl("path", { class: "col", d: columnPath(x, y, barW, h) });
      bar.style.setProperty("--i", String(i));
      svg.append(bar);
    }
    if (i === peak && point.count > 0) {
      const label = svgEl("text", { class: "col-label", x: x + barW / 2, y: y - 6, "text-anchor": "middle" });
      label.textContent = formatNumber(point.count);
      svg.append(label);
    }
    if ((points.length - 1 - i) % 7 === 0) { // weekly, anchored on today
      const date = new Date(`${point.date}T12:00:00Z`);
      // Keep the first and last labels inside the chart.
      const cx = x + barW / 2;
      // In RTL, SVG "start" is the text's right edge.
      const side = cx - x0 < 30 ? "left" : x1 - cx < 30 ? "right" : "middle";
      const anchor = side === "middle" ? "middle" : (side === "left") !== rtl ? "start" : "end";
      const lx = side === "left" ? x0 : side === "right" ? x1 : cx;
      const label = svgEl("text", { x: lx, y: height - 6, "text-anchor": anchor });
      label.textContent = new Intl.DateTimeFormat("ar-EG-u-nu-latn", { day: "numeric", month: "short", timeZone: "UTC" }).format(date);
      axis.append(label);
    }
    // Hit area: the whole column slot, bigger than the mark.
    const hit = svgEl("rect", { class: "hit", x: x - (slot - barW) / 2, y: top, width: slot, height: plotH });
    hit.addEventListener("pointerenter", () => {
      const scale = svg.getBoundingClientRect().width / width;
      tip.replaceChildren(el("strong", { text: `${formatNumber(point.count)} ${unit}`.trim() }), el("span", { text: formatDay(point.date) }));
      tip.style.left = `${(x + barW / 2) * scale}px`;
      tip.style.top = `${Math.max(y, top) * scale}px`;
      tip.classList.add("show");
    });
    hit.addEventListener("pointerleave", () => tip.classList.remove("show"));
    svg.append(hit);
  });
  wrap.append(srTable(caption, points.map((p) => [formatDay(p.date), formatNumber(p.count)])));
  return wrap;
}

/** Ranked horizontal bars, one hue: [{label, value, href}] */
export function barList(items, { caption } = {}) {
  const max = Math.max(1, ...items.map((i) => i.value));
  return el("ul", { class: "bar-list", "aria-label": caption }, items.map((item) => {
    const fill = el("span", { class: "bar-fill" });
    fill.style.width = `${(item.value / max) * 100}%`;
    return el("li", { class: "bar-row" },
      item.href ? el("a", { href: item.href, text: item.label }) : el("span", { class: "name", text: item.label }),
      el("span", { class: "bar-track", "aria-hidden": "true" }, fill),
      el("span", { class: "bar-value", text: formatNumber(item.value) }));
  }));
}

/** Thin segmented bar for one whole: parts [{value, cls, label}] out of `total` (rest = track). */
export function segmentBar(parts, total, label) {
  const bar = el("div", { class: "seg", role: "img", "aria-label": label, title: label });
  for (const part of parts) {
    if (!part.value || !total) continue;
    const span = el("span", { class: part.cls });
    span.style.width = `${(part.value / total) * 100}%`;
    bar.append(span);
  }
  return bar;
}
