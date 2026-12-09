// Analyse: upload BankLedger exports (or use the ledger) and read month / year / till-date stories.
// Charts are hand-built SVG. Amounts arrive in rupees. Gen Z mode swaps wording, never numbers.
import { S, api, esc, inr, fail, toast, confirmDialog, dm, MONTHS } from "./core.js";
import { genzOn, setGenz } from "./vibes.js";

const V = { source: "auto", view: "month", period: "", busy: false };   // auto: uploaded files if any, else the ledger
let D = null, key = "", seq = 0;
const ACCEPT = ".xlsx,.xls,.csv";

// categorical slots (fixed order, validated reference palette); the 8th position is always "Other"
const SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2"];
const OTHER = "#94A3B8";
const SEQ = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#0f4a96"];   // one-hue blue ramp
const IN = "#059669", OUT = "#1D4ED8", LINE = "#0F172A";

// ------------------------------------------------------------------ helpers
const g = (genz, plain) => genzOn() ? genz : plain;
const rup = n => inr(n, { decimals: false });
export function short(n) {
  const neg = n < 0, r = Math.abs(n || 0);
  for (const [d, u] of [[1e7, "Cr"], [1e5, "L"], [1e3, "k"]])
    if (r >= d) return (neg ? "−" : "") + "₹" + (+(r / d).toFixed(r / d >= 100 ? 0 : 1)) + u;
  return (neg ? "−" : "") + "₹" + Math.round(r);
}
const tip = s => esc(s);           // tooltip text: plain text in an attribute, shown with textContent
const pct = n => n == null ? "" : `${n > 0 ? "+" : n < 0 ? "−" : ""}${Math.abs(n)}%`;

function niceMax(v) {
  if (v <= 0) return 1;
  const p = 10 ** Math.floor(Math.log10(v)), f = v / p;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * p;
}
// column with a 4px rounded data-end and a square baseline
function col(x, y0, w, h, up = true) {
  if (h <= 0.5) return "";
  const r = Math.min(4, w / 2, h);
  if (up) { const y = y0 - h; return `M${x},${y0}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y0}Z`; }
  const y = y0 + h; return `M${x},${y0}V${y - r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y - r}V${y0}Z`;
}

async function refresh(force = false) {
  const k = JSON.stringify([V.source, V.view, V.period, S.txns.length, S.undo]);
  if (k === key && !force) return;
  key = k;
  const mine = ++seq;
  try {
    const d = await api("GET", `/api/analyse?source=${V.source}&view=${V.view}&period=${encodeURIComponent(V.period)}`);
    if (mine !== seq) return;
    D = d;
    if (!d.empty) V.period = d.period;
  } catch (e) { fail(e); }
  window.BL.rerender();
}

export function enter() { key = ""; D = null; }

// ------------------------------------------------------------------ page
export function render() {
  queueMicrotask(refresh);
  if (!D) return `<div class="wrap"><div class="boot">Loading…</div></div>`;
  if (D.empty) return emptyPage();
  const f = D.figures, dl = D.delta;
  const prevTxt = D.prev_label ? `vs ${D.prev_label}` : "";
  return `<div class="wrap an ${genzOn() ? "gz" : ""}">
  <div class="head"><div><div class="eyebrow">Analyse · ${D.source === "ledger" ? "your BankLedger data" : "uploaded files"}</div>
    <h1>${esc(D.label)}</h1>
    <p class="lede">${esc(rangeText())}${f.moved ? ` · ${short(f.moved)} moved between your own accounts is not counted.` : ""}</p></div>
    ${controls()}</div>

  <section class="vibe paper tone-${D.verdict.tone}" aria-label="Summary">
    <div class="vibe-l"><div class="vk">${g("The vibe check", "Summary")}</div>
      <p class="vh">${esc(g(D.verdict.genz, D.verdict.plain))}</p>
      <p class="vs num">${esc(D.verdict.sub)}</p></div>
    ${ring(f.rate)}
  </section>

  <div class="kpis an-kpis">
    ${kpi(g("Money in", "Received"), f.received, dl && dl.received, prevTxt, true, `${D.income.length} source${D.income.length === 1 ? "" : "s"}`)}
    ${kpi(g("Money out", "Spent"), f.spent, dl && dl.spent, prevTxt, false, `${f.n_spend} payments · avg ${short(f.avg_spend)}`)}
    ${kpi(g("Kept", "Saved"), f.saved, null, "", true, dl ? `${dl.saved >= 0 ? "+" : "−"}${short(Math.abs(dl.saved))} ${prevTxt}` : (f.rate != null ? `${f.rate}% of money in` : ""), f.saved < 0)}
    ${kpi(g("Put to work", "Invested"), f.invested, null, "", true, f.received ? `${Math.round(f.invested / f.received * 100)}% of money in` : "")}
  </div>

  ${D.insights.length ? `<div class="ins" aria-label="Insights">${D.insights.map(i => `<div class="in tone-${i.tone}"><i aria-hidden="true">${{ good: "▲", bad: "▼", warn: "!", info: "•" }[i.tone]}</i><p>${esc(g(i.genz, i.plain))}</p></div>`).join("")}</div>` : ""}

  ${D.wrapped ? wrapped() : ""}

  <div class="an-grid">
    <div class="paper card span2">${whereItWent()}</div>
    ${D.series.length > 1 ? `<div class="paper card span2">${trend()}</div>` : ""}
    ${D.view === "all" && D.series.length > 1 ? `<div class="paper card span2">${cumulative()}</div>` : ""}
    ${D.view === "month" ? `<div class="paper card">${heatmap()}</div>` : ""}
    <div class="paper card">${weekday()}</div>
    <div class="paper card">${payees()}</div>
    <div class="paper card">${bigSpends()}</div>
    <div class="paper card">${subs()}</div>
    <div class="paper card">${natureAndIncome()}</div>
  </div>
  ${sourceBar()}
  <div class="atip" id="atip" role="tooltip" hidden></div></div>`;
}

function rangeText() {
  const r = D.range;
  const fmt = iso => `${+iso.slice(8, 10)} ${MONTHS[+iso.slice(5, 7) - 1]} ${iso.slice(0, 4)}`;
  if (D.view === "all") return `${fmt(r.first)} to ${fmt(r.last)}`;
  return `${fmt(r.from)} to ${fmt(r.to)}`;
}

function controls() {
  const list = D.view === "year" ? D.periods.years.map(y => ({ id: y, label: y })) : D.periods.months;
  const i = list.findIndex(p => p.id === D.period);
  return `<div class="an-ctl">
    <div class="segs" role="group" aria-label="Period">${[["month", "Month"], ["year", "Year"], ["all", "Till date"]].map(([v, l]) => `<button data-view="${v}" aria-pressed="${D.view === v}">${l}</button>`).join("")}</div>
    ${D.view !== "all" ? `<div class="pnav"><button class="btn sm" data-step="-1" ${i <= 0 ? "disabled" : ""} aria-label="Previous">‹</button>
      <select class="inp" id="anPeriod" aria-label="Choose period">${list.slice().reverse().map(p => `<option value="${p.id}" ${p.id === D.period ? "selected" : ""}>${esc(p.label)}</option>`).join("")}</select>
      <button class="btn sm" data-step="1" ${i >= list.length - 1 ? "disabled" : ""} aria-label="Next">›</button></div>` : ""}
    <label class="gzsw"><input type="checkbox" id="gzTog" ${genzOn() ? "checked" : ""}><span class="knob" aria-hidden="true"></span>Gen Z mode</label>
  </div>`;
}

function ring(rate) {
  const r = 46, c = 2 * Math.PI * r, v = rate == null ? 0 : Math.max(0, Math.min(100, rate));
  const col = rate == null ? OTHER : rate < 0 ? "#DC2626" : rate < 10 ? "#B45309" : "#059669";
  return `<div class="ringw" data-tip="${tip(rate == null ? "No money in, so no savings rate" : `Saved ${rate}% of what came in`)}">
    <svg viewBox="0 0 120 120" width="120" height="120" role="img" aria-label="Savings rate ${rate ?? "not available"}">
      <circle cx="60" cy="60" r="${r}" fill="none" stroke="#E2E8F0" stroke-width="10"/>
      <circle cx="60" cy="60" r="${r}" fill="none" stroke="${col}" stroke-width="10" stroke-linecap="round" stroke-dasharray="${c * v / 100} ${c}" transform="rotate(-90 60 60)"/>
      <text x="60" y="58" text-anchor="middle" class="rv">${rate == null ? "—" : rate + "%"}</text>
      <text x="60" y="76" text-anchor="middle" class="rl">saved</text></svg></div>`;
}

function kpi(label, val, d, vs, upGood, sub, bad = false) {
  const dTxt = d == null ? "" : `<span class="dl ${(d > 0) === upGood ? "pos" : d === 0 ? "dim" : "neg"}">${d > 0 ? "▲" : d < 0 ? "▼" : "•"} ${pct(d)} ${esc(vs)}</span>`;
  return `<div><small>${label}</small><b class="num ${bad ? "neg" : ""}">${rup(val)}</b>${dTxt}<em>${esc(sub)}</em></div>`;
}

// ------------------------------------------------------------------ where it went: donut + list
function whereItWent() {
  const cats = D.categories;
  const total = cats.reduce((s, c) => s + c.amount, 0);
  const head = `<h3>${g("Where it went", "Spending by category")} <small>money out${D.figures.invested ? ", including investments" : ""}</small></h3>`;
  if (!total) return head + `<p class="muted">${g("Nothing spent. Wallet is untouched.", "No spending in this period.")}</p>`;
  const top = cats.slice(0, 7), rest = cats.slice(7);
  let k = 0;
  const parts = top.map(c => ({ ...c, color: c.name === "Uncategorised" ? "#CBD5E1" : SERIES[k++] }));
  if (rest.length) parts.push({ name: `Other (${rest.length})`, amount: rest.reduce((s, c) => s + c.amount, 0), count: rest.reduce((s, c) => s + c.count, 0), color: OTHER });
  const R = 84, r0 = 56, cx = 100, cy = 100;
  let a = -Math.PI / 2;
  const arcs = parts.map(p => {
    const sweep = p.amount / total * Math.PI * 2;
    const a1 = a, a2 = a + sweep; a = a2;
    const share = Math.round(p.amount / total * 1000) / 10;
    const t = tip(`${p.name}\n${rup(p.amount)} · ${share}% · ${p.count} payment${p.count === 1 ? "" : "s"}`);
    if (sweep >= Math.PI * 2 - 1e-6) return `<circle cx="${cx}" cy="${cy}" r="${(R + r0) / 2}" fill="none" stroke="${p.color}" stroke-width="${R - r0}" data-tip="${t}"/>`;
    const L = sweep > Math.PI ? 1 : 0, P = (rr, ang) => `${(cx + rr * Math.cos(ang)).toFixed(2)},${(cy + rr * Math.sin(ang)).toFixed(2)}`;
    return `<path d="M${P(R, a1)}A${R},${R} 0 ${L} 1 ${P(R, a2)}L${P(r0, a2)}A${r0},${r0} 0 ${L} 0 ${P(r0, a1)}Z" fill="${p.color}" stroke="#fff" stroke-width="2" stroke-linejoin="round" data-tip="${t}"/>`;
  }).join("");
  const max = Math.max(...parts.map(p => p.amount));
  return head + `<div class="donutw">
    <svg viewBox="0 0 200 200" class="donut" role="img" aria-label="Spending by category">${arcs}
      <text x="100" y="96" text-anchor="middle" class="dv">${short(total)}</text><text x="100" y="114" text-anchor="middle" class="dlb">total out</text></svg>
    <div class="clist">${parts.map(p => `<div class="crow" data-tip="${tip(`${p.name}: ${rup(p.amount)}, ${p.count} payment${p.count === 1 ? "" : "s"}`)}">
      <i class="sw" style="background:${p.color}"></i><span class="cn">${esc(p.name)}</span>
      <span class="t"><i style="width:${p.amount / max * 100}%;background:${p.color}"></i></span>
      <span class="v num">${rup(p.amount)}</span><span class="s num dim">${Math.round(p.amount / total * 100)}%</span></div>`).join("")}</div></div>`;
}

// ------------------------------------------------------------------ trend: monthly in vs out
function trend() {
  const s = D.series, W = 1160, H = 250, L = 52, B = 26, T = 10, Rr = 8;
  const max = niceMax(Math.max(1, ...s.map(m => Math.max(m.received, m.spent))));
  const iw = (W - L - Rr) / s.length, bw = Math.min(24, (iw - 10) / 2);
  const y = v => T + (H - T - B) * (1 - v / max);
  const ticks = [0, .25, .5, .75, 1].map(f => f * max);
  const sel = D.view === "month" ? D.period : null;
  const bars = s.map((m, i) => {
    const x0 = L + i * iw + (iw - bw * 2 - 2) / 2;
    const t = tip(`${m.label}\nIn ${rup(m.received)}\nOut ${rup(m.spent)}${m.invested ? `\nInvested ${rup(m.invested)}` : ""}\nKept ${rup(m.saved)}`);
    const lbl = s.length <= 14 || i % Math.ceil(s.length / 12) === 0 ? `<text x="${L + i * iw + iw / 2}" y="${H - 8}" text-anchor="middle" class="ax">${MONTHS[+m.month.slice(5, 7) - 1]}${m.month.slice(5, 7) === "01" || i === 0 ? " ’" + m.month.slice(2, 4) : ""}</text>` : "";
    return `<g class="mcol ${sel === m.month ? "on" : ""}" data-month="${m.month}" data-tip="${t}">
      <rect x="${L + i * iw}" y="${T}" width="${iw}" height="${H - T - B}" class="hit"/>
      <path d="${col(x0, y(0), bw, y(0) - y(m.received))}" fill="${IN}"/>
      <path d="${col(x0 + bw + 2, y(0), bw, y(0) - y(m.spent))}" fill="${OUT}"/>${lbl}</g>`;
  }).join("");
  return `<h3>${g("The trend", "Month by month")} <small>${g("tap a month to zoom in", "click a month to open it")}</small></h3>
    <svg viewBox="0 0 ${W} ${H}" class="chart" role="img" aria-label="Money in and out by month">
      ${ticks.map(v => `<line x1="${L}" x2="${W - Rr}" y1="${y(v)}" y2="${y(v)}" class="grid"/><text x="${L - 8}" y="${y(v) + 4}" text-anchor="end" class="ax">${short(v)}</text>`).join("")}
      ${bars}</svg>
    <div class="leg2"><span><i style="background:${IN}"></i>Money in</span><span><i style="background:${OUT}"></i>Money out</span></div>
    <details class="tview"><summary>Show as table</summary><table class="mt num"><thead><tr><th>Month</th><th>In</th><th>Out</th><th>Invested</th><th>Kept</th></tr></thead>
      <tbody>${s.map(m => `<tr><td>${m.label}</td><td>${rup(m.received)}</td><td>${rup(m.spent)}</td><td>${rup(m.invested)}</td><td class="${m.saved < 0 ? "neg" : ""}">${rup(m.saved)}</td></tr>`).join("")}</tbody></table></details>`;
}

function cumulative() {
  const s = D.series, W = 1160, H = 210, L = 52, B = 26, T = 14, Rr = 16;
  const vals = s.map(m => m.cumulative);
  const lo = Math.min(0, ...vals), hi = Math.max(0, ...vals);
  const top = niceMax(hi), bot = lo < 0 ? -niceMax(-lo) : 0;
  const y = v => T + (H - T - B) * (top - v) / ((top - bot) || 1);
  const x = i => L + (s.length === 1 ? 0 : i * (W - L - Rr) / (s.length - 1));
  const pts = s.map((m, i) => `${x(i).toFixed(1)},${y(m.cumulative).toFixed(1)}`);
  const last = s[s.length - 1];
  const ticks = bot < 0 ? [bot, 0, top] : [0, top / 2, top];
  return `<h3>${g("The stash over time", "Savings so far")} <small>running total of money kept</small></h3>
    <svg viewBox="0 0 ${W} ${H}" class="chart" role="img" aria-label="Running savings">
      ${ticks.map(v => `<line x1="${L}" x2="${W - Rr}" y1="${y(v)}" y2="${y(v)}" class="grid"/><text x="${L - 8}" y="${y(v) + 4}" text-anchor="end" class="ax">${short(v)}</text>`).join("")}
      <path d="M${x(0)},${y(0)}L${pts.join("L")}L${x(s.length - 1)},${y(0)}Z" fill="${IN}" opacity=".1"/>
      <polyline points="${pts.join(" ")}" fill="none" stroke="${IN}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
      ${s.map((m, i) => `<g data-tip="${tip(`${m.label}\nKept this month ${rup(m.saved)}\nTotal so far ${rup(m.cumulative)}`)}"><rect x="${x(i) - (W - L) / s.length / 2}" y="${T}" width="${(W - L) / s.length}" height="${H - T - B}" class="hit"/>
        ${i === s.length - 1 ? `<circle cx="${x(i)}" cy="${y(m.cumulative)}" r="5" fill="${IN}" stroke="#fff" stroke-width="2"/>` : ""}</g>`).join("")}
      <text x="${x(s.length - 1) - 8}" y="${y(last.cumulative) - 10}" text-anchor="end" class="endl">${rup(last.cumulative)}</text>
      ${s.map((m, i) => s.length <= 14 || i % Math.ceil(s.length / 12) === 0 ? `<text x="${x(i)}" y="${H - 8}" text-anchor="middle" class="ax">${MONTHS[+m.month.slice(5, 7) - 1]} ’${m.month.slice(2, 4)}</text>` : "").join("")}
    </svg>`;
}

// ------------------------------------------------------------------ calendar heatmap (month)
function heatmap() {
  const days = D.daily;
  if (!days.length) return "";
  const max = Math.max(...days.map(d => d.amount));
  const step = v => v <= 0 ? -1 : Math.min(SEQ.length - 1, Math.floor(v / max * SEQ.length - 1e-9));
  const lead = (new Date(days[0].date + "T00:00").getDay() + 6) % 7;
  const cells = Array(lead).fill(`<span class="hd blank"></span>`).concat(days.map(d => {
    const s = step(d.amount), n = +d.date.slice(8, 10);
    return `<span class="hd ${s < 0 ? "zero" : s >= 3 ? "dk" : ""}" style="${s >= 0 ? `background:${SEQ[s]}` : ""}" data-tip="${tip(`${dm(d.date)}: ${d.amount ? rup(d.amount) + " spent" : "no spend"}`)}">${n}</span>`;
  }));
  return `<h3>${g("Spend calendar", "Daily spending")} <small>${D.no_spend_days} no-spend day${D.no_spend_days === 1 ? "" : "s"}</small></h3>
    <div class="hm">${["M", "T", "W", "T", "F", "S", "S"].map(d => `<span class="hw">${d}</span>`).join("")}${cells.join("")}</div>
    <div class="hmleg"><span>${g("chill", "less")}</span>${SEQ.map(c => `<i style="background:${c}"></i>`).join("")}<span>${g("big spend", "more")}</span>
      <span class="zk"><i class="zero"></i>no spend</span></div>
    ${D.best_streak >= 2 ? `<p class="note">${g(`Longest no-spend streak: ${D.best_streak} days.`, `Longest run without spending: ${D.best_streak} days.`)}</p>` : ""}`;
}

function weekday() {
  const w = D.weekday, W = 340, H = 170, B = 24, T = 18;
  const key = D.view === "month" ? "amount" : "avg";
  const max = niceMax(Math.max(1, ...w.map(d => d[key])));
  const iw = W / 7, bw = Math.min(24, iw - 14);
  const topI = w.reduce((b, d, i) => d[key] > w[b][key] ? i : b, 0);
  const y = v => T + (H - T - B) * (1 - v / max);
  return `<h3>${g("Weekday energy", "By day of week")} <small>${D.view === "month" ? "total spent" : "average per day"}</small></h3>
    <svg viewBox="0 0 ${W} ${H}" class="chart" role="img" aria-label="Spending by weekday">
      <line x1="0" x2="${W}" y1="${y(0)}" y2="${y(0)}" class="grid"/>
      ${w.map((d, i) => `<g data-tip="${tip(`${d.day}: ${rup(d.amount)} total · ${rup(d.avg)} a day on average`)}"><rect x="${i * iw}" y="0" width="${iw}" height="${H - B}" class="hit"/>
        <path d="${col(i * iw + (iw - bw) / 2, y(0), bw, y(0) - y(d[key]))}" fill="${i === topI && d[key] ? OUT : "#93C5FD"}"/>
        ${i === topI && d[key] ? `<text x="${i * iw + iw / 2}" y="${y(d[key]) - 6}" text-anchor="middle" class="endl">${short(d[key])}</text>` : ""}
        <text x="${i * iw + iw / 2}" y="${H - 6}" text-anchor="middle" class="ax">${d.day}</text></g>`).join("")}</svg>
    ${D.weekend_ratio ? `<p class="note">${D.weekend_ratio >= 1.15 ? `Weekends cost ${D.weekend_ratio}× a weekday.` : D.weekend_ratio <= 0.85 ? "Weekdays cost more than weekends." : "Weekends and weekdays cost about the same."}</p>` : ""}`;
}

// ------------------------------------------------------------------ lists
function payees() {
  const p = D.payees;
  const max = Math.max(1, ...p.map(x => x.amount));
  return `<h3>${g("Top spots", "Top payees")} <small>where the money went</small></h3>
    ${p.length ? p.map(x => `<div class="hbar" data-tip="${tip(`${x.name}\n${rup(x.amount)} over ${x.count} payment${x.count === 1 ? "" : "s"}\n${x.category}`)}"><span>${esc(x.name)}</span><span class="t"><i style="width:${x.amount / max * 100}%"></i></span><span class="v num">${rup(x.amount)} <small class="dim">×${x.count}</small></span></div>`).join("") : `<p class="muted">No payments.</p>`}`;
}

function bigSpends() {
  return `<h3>${g("Biggest flexes", "Largest payments")} <small>top 5</small></h3>
    ${D.biggest.length ? `<ol class="big">${D.biggest.map(b => `<li><span class="bd num dim">${dm(b.date)}</span><span class="bp"><b>${esc(b.payee)}</b><small class="dim">${esc(b.category)}</small></span><span class="num">${rup(b.amount)}</span></li>`).join("")}</ol>` : `<p class="muted">No payments.</p>`}
    ${D.small.count ? `<p class="note">${D.small.count} small payment${D.small.count === 1 ? "" : "s"} under ₹100 added up to ${rup(D.small.amount)}.</p>` : ""}`;
}

function subs() {
  return `<h3>${g("On autopay", "Recurring payments")} <small>${D.subs.length ? `about ${rup(D.subs_monthly)} a month` : ""}</small></h3>
    ${D.subs.length ? `<ol class="big two">${D.subs.map(s => `<li><span class="bp"><b>${esc(s.payee)}</b><small class="dim">${esc(s.category)} · seen in ${s.months} month${s.months === 1 ? "" : "s"}</small></span><span class="num">${rup(s.avg)}<small class="dim">/mo</small></span></li>`).join("")}</ol>
      <p class="note">≈ ${rup(D.subs_monthly * 12)} a year. Subscriptions plus payees that repeat at a similar amount.</p>`
    : `<p class="muted">${g("No repeat payments spotted. Clean.", "No recurring payments found.")}</p>`}`;
}

function natureAndIncome() {
  const n = D.nature, reg = n.Regular || 0, exc = n.Exceptional || 0, tot = reg + exc;
  const inc = D.income, imax = Math.max(1, ...inc.map(x => x.amount));
  return `<h3>${g("Regular vs one-offs", "By nature")} <small>money out</small></h3>
    ${tot ? `<div class="segbar" role="img" aria-label="Regular ${rup(reg)}, Exceptional ${rup(exc)}">
      <i style="flex:${reg};background:${OUT}" data-tip="${tip(`Regular: ${rup(reg)}`)}"></i>${exc ? `<i style="flex:${exc};background:#f47230" data-tip="${tip(`Exceptional: ${rup(exc)}`)}"></i>` : ""}</div>
      <div class="leg2"><span><i style="background:${OUT}"></i>Regular ${rup(reg)} (${Math.round(reg / tot * 100)}%)</span><span><i style="background:#f47230"></i>Exceptional ${rup(exc)}</span></div>` : `<p class="muted">No spending.</p>`}
    <h3 style="margin-top:22px">${g("Where the money came from", "Money in by source")}</h3>
    ${inc.length ? inc.slice(0, 5).map(x => `<div class="hbar"><span>${esc(x.name)}</span><span class="t"><i style="width:${x.amount / imax * 100}%;background:${IN}"></i></span><span class="v num">${rup(x.amount)}</span></div>`).join("") : `<p class="muted">Nothing came in.</p>`}`;
}

function wrapped() {
  const w = D.wrapped;
  const t = (k, v, s) => v ? `<div class="wc"><small>${k}</small><b>${v}</b><em>${s || ""}</em></div>` : "";
  return `<section class="wrapd" aria-label="Wrapped"><div class="wh">${g(`Your ${D.view === "all" ? "all-time" : D.label} Wrapped`, `${D.view === "all" ? "All-time" : D.label} highlights`)}</div><div class="wgrid">
    ${t(g("Top category", "Top category"), w.top_category && esc(w.top_category.name), w.top_category && rup(w.top_category.amount))}
    ${t(g("Fav spot", "Top payee"), w.top_payee && esc(w.top_payee.name), w.top_payee && rup(w.top_payee.amount))}
    ${t(g("On repeat", "Most frequent"), w.frequent && esc(w.frequent.name), w.frequent && `${w.frequent.count} payments`)}
    ${t(g("Best saving month", "Best saving month"), esc(w.best_month.label), rup(w.best_month.saved) + " kept")}
    ${t(g("Spendiest month", "Highest-spend month"), esc(w.big_month.label), rup(w.big_month.spent) + " out")}
    ${t(g("Biggest flex", "Largest payment"), w.biggest && esc(w.biggest.payee), w.biggest && rup(w.biggest.amount))}
    ${t("Avg month", rup(w.avg_month_spend), "spent")}
    ${t(g("No-spend days", "Days with no spend"), String(w.no_spend_days), `${w.transactions} transactions`)}
  </div></section>`;
}

function sourceBar() {
  const files = D.files || [];
  return `<div class="srcbar paper">
    <div><b>Data:</b> ${D.source === "ledger" ? `your BankLedger transactions (${D.ledger_rows}). Excluded rows are left out.`
      : `${files.length} uploaded file${files.length === 1 ? "" : "s"}: ${files.map(f => `${esc(f.name)} <span class="dim">(${f.added} new${f.rows - f.added ? `, ${f.rows - f.added} duplicates skipped` : ""})</span>`).join(", ")}`}</div>
    <div class="row">${D.source === "file" ? `<button class="btn sm" id="anAdd">Add another file</button><button class="btn sm" id="anClear">Clear uploaded files</button>
      ${D.ledger_rows ? `<button class="btn sm" data-src="ledger">Use my BankLedger data</button>` : ""}`
      : `<button class="btn sm" data-src="file">Use uploaded files</button>`}
      <input type="file" id="anFile" accept="${ACCEPT}" multiple hidden></div></div>`;
}

function emptyPage() {
  const ledger = D.ledger_rows;
  return `<div class="wrap an"><div class="eyebrow">Analyse</div><h1>${g("Let's see where the money went", "Analyse your spending")}</h1>
    <p class="lede">Upload an Excel or CSV file you exported from BankLedger, and see monthly, yearly and till-date figures with charts.
      Uploads are kept apart from your ledger and stay on this computer.</p>
    <div class="drop an-drop" id="anDrop" tabindex="0" role="button" aria-label="Choose exported files">
      <h2>${V.busy ? "Reading…" : "Drop your exported file here"}</h2><p>or click to browse. You can add more than one; overlapping rows are counted once.</p>
      <div class="fm">XLSX · XLS · CSV</div><input type="file" id="anFile" accept="${ACCEPT}" multiple hidden></div>
    <p style="margin-top:18px">${ledger ? `<button class="btn acc" data-src="ledger">Use my BankLedger data (${ledger} transactions)</button>`
      : `<span class="muted">Or add bank statements under <a class="link" href="#/review">Review Bank Statement</a> and they show up here automatically.</span>`}</p>
    <label class="gzsw" style="margin-top:22px"><input type="checkbox" id="gzTog" ${genzOn() ? "checked" : ""}><span class="knob" aria-hidden="true"></span>Gen Z mode</label></div>`;
}

// ------------------------------------------------------------------ actions
async function uploadFiles(list) {
  const files = [...list].filter(f => /\.(xlsx|xls|csv)$/i.test(f.name));
  if (!files.length) { toast("Choose an .xlsx, .xls or .csv file exported from BankLedger.", { error: true }); return; }
  V.busy = true; window.BL.rerender();
  try {
    for (const f of files) {
      const fd = new FormData(); fd.append("file", f);
      try {
        const r = await api("POST", "/api/analyse/upload", fd);
        toast(r.added ? `${esc(r.file)}: ${r.added} transactions added${r.skipped ? `, ${r.skipped} already there` : ""}.` : `${esc(r.file)}: every row was already uploaded.`);
      } catch (e) { toast(`${esc(f.name)}: ${esc(e.message)}`, { error: true }); }
    }
  } finally { V.busy = false; }
  setSource("file");
}

function setSource(s) {
  V.source = s;
  refresh(true);
}

function stepPeriod(k) {
  const list = D.view === "year" ? D.periods.years : D.periods.months.map(m => m.id);
  const i = list.indexOf(D.period) + k;
  if (i >= 0 && i < list.length) { V.period = list[i]; refresh(); }
}

export function bind(root) {
  root.onclick = async e => {
    const t = e.target;
    const v = t.closest("[data-view]");
    if (v) { V.view = v.dataset.view; V.period = V.view === "year" && D.period ? D.period.slice(0, 4)
      : V.view === "month" && D.view === "year" ? (D.periods.months.filter(p => p.id.startsWith(D.period)).pop() || {}).id || "" : ""; refresh(); return; }
    const st = t.closest("[data-step]");
    if (st) { stepPeriod(+st.dataset.step); return; }
    const m = t.closest("[data-month]");
    if (m) { V.view = "month"; V.period = m.dataset.month; refresh(); return; }
    const src = t.closest("[data-src]");
    if (src) { setSource(src.dataset.src); return; }
    if (t.closest("#anDrop") || t.closest("#anAdd")) { root.querySelector("#anFile").click(); return; }
    if (t.closest("#anClear")) {
      if (await confirmDialog({ title: "Clear uploaded files?", text: "This removes the uploaded files from Analyse. Your BankLedger transactions are not touched.", yes: "Clear", danger: true })) {
        try { await api("DELETE", "/api/analyse"); toast("Uploaded files cleared."); V.source = "auto"; refresh(true); } catch (err) { fail(err); }
      }
    }
  };
  root.onchange = e => {
    if (e.target.id === "anPeriod") { V.period = e.target.value; refresh(); }
    else if (e.target.id === "gzTog") { setGenz(e.target.checked); window.BL.rerender(); }
    else if (e.target.id === "anFile") { uploadFiles(e.target.files); e.target.value = ""; }
  };
  root.onkeydown = e => {
    if (e.target.id === "anDrop" && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); root.querySelector("#anFile").click(); }
  };
  const drop = root.querySelector("#anDrop");
  if (drop) {
    ["dragenter", "dragover"].forEach(t => drop.addEventListener(t, e => { e.preventDefault(); drop.classList.add("drag"); }));
    ["dragleave", "drop"].forEach(t => drop.addEventListener(t, e => { e.preventDefault(); drop.classList.remove("drag"); }));
    drop.addEventListener("drop", e => uploadFiles(e.dataTransfer.files));
  }
  // one tooltip for every chart mark
  const tipEl = root.querySelector("#atip");
  if (tipEl) {
    root.onpointermove = e => {
      const el = e.target.closest?.("[data-tip]");
      if (!el) { tipEl.hidden = true; return; }
      tipEl.textContent = el.getAttribute("data-tip");
      tipEl.hidden = false;
      const w = tipEl.offsetWidth, h = tipEl.offsetHeight;
      let x = e.clientX + 14, y = e.clientY + 14;
      if (x + w > innerWidth - 8) x = e.clientX - w - 14;
      if (y + h > innerHeight - 8) y = e.clientY - h - 14;
      tipEl.style.left = x + "px"; tipEl.style.top = y + "px";
    };
    root.onpointerleave = () => { tipEl.hidden = true; };
  }
}

export function onKey(e) {
  if (!D || D.empty || e.target.closest?.("input, select, textarea")) return;
  if (e.key === "ArrowLeft" && !e.altKey) stepPeriod(-1);
  else if (e.key === "ArrowRight" && !e.altKey) stepPeriod(1);
}
