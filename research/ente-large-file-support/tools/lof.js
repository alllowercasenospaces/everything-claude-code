#!/usr/bin/env node
'use strict';

/**
 * lof.js - validate and render the Ente large-file-support manifest.
 *
 *   node tools/lof.js check       validate integrity and coverage; exit 1 on errors
 *   node tools/lof.js selftest    prove that each validator rule can fail
 *   node tools/lof.js render      write MATRIX.md, parameter-catalog/CROSSWALK.md,
 *                                 xkcl/lists/*.csv, xkcl/registration.json
 *                                 and xkcl/ente-large-file-support.xkcl.html
 *
 * The manifest is the single source of truth. Every table, matrix and list is derived.
 */

const fs = require('fs');
const path = require('path');

const PACK = path.resolve(__dirname, '..');
const MANIFEST = path.join(PACK, 'manifest', 'lof.manifest.json');

const load = (file = MANIFEST) => JSON.parse(fs.readFileSync(file, 'utf8'));
const clone = (x) => JSON.parse(JSON.stringify(x));
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const mdCell = (s) => String(s).replace(/\|/g, '\\|').replace(/\n/g, ' ');
const mdTable = (head, rows) => [
  `| ${head.join(' | ')} |`,
  `|${head.map(() => '---').join('|')}|`,
  ...rows.map((r) => `| ${r.map(mdCell).join(' | ')} |`),
].join('\n');
const fmt = (n) => (Math.round(n * 100) / 100).toString();

function dateLabel(day0, offset) {
  const d = new Date(`${day0}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + Math.ceil(offset - 1e-9));
  return d.toISOString().slice(0, 10);
}

/* ---------- schedule (critical path) ---------- */

function schedule(m) {
  const wps = new Map(m.wps.map((w) => [w.id, w]));
  const gates = new Map(m.gates.map((g) => [g.id, g]));
  const epochs = new Map(m.epochs.map((e) => [e.id, e]));
  const es = new Map();
  const ef = new Map();
  const via = new Map();
  const gateEf = new Map();
  const stack = new Set();

  function wpFinish(id) {
    if (ef.has(id)) return ef.get(id);
    if (stack.has(id)) throw new Error(`dependency cycle at ${id}`);
    stack.add(id);
    const w = wps.get(id);
    let start = 0;
    let from = null;
    for (const d of w.dep) {
      const f = wpFinish(d);
      if (f > start) { start = f; from = d; }
    }
    if (!w.early) {
      for (const g of epochs.get(w.e).after) {
        const f = gateFinish(g);
        if (f > start) { start = f; from = g; }
      }
    }
    es.set(id, start);
    ef.set(id, start + w.dur);
    via.set(id, from);
    stack.delete(id);
    return ef.get(id);
  }

  function gateFinish(id) {
    if (gateEf.has(id)) return gateEf.get(id);
    const key = `gate:${id}`;
    if (stack.has(key)) throw new Error(`gate cycle at ${id}`);
    stack.add(key);
    const g = gates.get(id);
    let t = 0;
    let from = null;
    for (const w of m.wps) {
      if (w.e === g.e && !w.stretch && !w.cond) {
        const f = wpFinish(w.id);
        if (f > t) { t = f; from = w.id; }
      }
    }
    for (const x of g.extra_deps) {
      const f = gateFinish(x);
      if (f > t) { t = f; from = x; }
    }
    gateEf.set(id, t);
    via.set(id, from);
    stack.delete(key);
    return t;
  }

  for (const w of m.wps) wpFinish(w.id);
  for (const g of m.gates) gateFinish(g.id);

  const trace = (id) => {
    const out = [];
    let cur = id;
    while (cur) { out.unshift(cur); cur = via.get(cur); }
    return out;
  };
  return { es, ef, gateEf, trace };
}

/* ---------- validation ---------- */

function check(m) {
  const errors = [];
  const warnings = [];
  const err = (s) => errors.push(s);
  const uniq = (name, arr, key = 'id') => {
    const seen = new Set();
    for (const x of arr) {
      if (seen.has(x[key])) err(`duplicate ${name} id ${x[key]}`);
      seen.add(x[key]);
    }
    return seen;
  };

  const epochIds = uniq('epoch', m.epochs);
  const loeIds = uniq('loe', m.loes);
  const wpIds = uniq('work package', m.wps);
  const gateIds = uniq('gate', m.gates);
  const reqIds = uniq('requirement', m.requirements);
  uniq('risk', m.risks);
  uniq('option', m.options);
  uniq('decision', m.decisions);
  uniq('question', m.questions);
  uniq('repo', m.repos);
  uniq('competitor', m.competitors);
  uniq('derived requirement', m.derived);

  const wp = new Map(m.wps.map((w) => [w.id, w]));
  const gate = new Map(m.gates.map((g) => [g.id, g]));
  const epoch = new Map(m.epochs.map((e) => [e.id, e]));

  for (const e of m.epochs) {
    if (!e.objective) err(`epoch ${e.id} has no objective`);
    for (const g of e.after) if (!gateIds.has(g)) err(`epoch ${e.id} waits on unknown gate ${g}`);
    if (e.exit_gate && !gateIds.has(e.exit_gate)) err(`epoch ${e.id} exits at unknown gate ${e.exit_gate}`);
  }

  for (const w of m.wps) {
    if (!epochIds.has(w.e)) err(`${w.id}: unknown epoch ${w.e}`);
    if (!loeIds.has(w.l)) err(`${w.id}: unknown line of effort ${w.l}`);
    if (!(w.dur > 0)) err(`${w.id}: duration must be positive`);
    if (!w.title || !w.out) err(`${w.id}: title and output are required`);
    for (const d of w.dep) {
      if (!wpIds.has(d)) { err(`${w.id}: unknown dependency ${d}`); continue; }
      const dw = wp.get(d);
      if ((dw.stretch || dw.cond) && !(w.stretch || w.cond)) err(`${w.id}: required work package depends on optional ${d}`);
    }
    for (const r of w.req) if (!reqIds.has(r)) err(`${w.id}: unknown requirement ${r}`);
  }

  for (const r of m.requirements) {
    if (!loeIds.has(r.lead)) err(`${r.id}: unknown lead line of effort ${r.lead}`);
    const real = m.wps.filter((w) => w.req.includes(r.id) && w.t !== 'audit' && !w.cond && !w.stretch);
    const audits = m.wps.filter((w) => w.req.includes(r.id) && w.t === 'audit');
    if (r.impact === 'baseline') {
      if (!audits.length) err(`${r.id}: baseline requirement has no audit work package`);
    } else if (!real.length) {
      err(`${r.id}: ${r.impact} requirement is not covered by any required work package`);
    }
    const verified = m.gates.some((g) => g.verifies.includes(r.id));
    const reported = m.gates.some((g) => g.reports.includes(r.id));
    if (r.impact !== 'baseline' && !verified) err(`${r.id}: ${r.impact} requirement is not verified at any gate`);
    if (!verified && !reported) err(`${r.id}: not verified or reported at any gate`);
  }

  for (const g of m.gates) {
    if (!epochIds.has(g.e)) err(`${g.id}: unknown epoch ${g.e}`);
    for (const x of g.extra_deps) if (!gateIds.has(x)) err(`${g.id}: unknown gate dependency ${x}`);
    if (!g.criteria.length) err(`${g.id}: no criteria`);
    for (const c of g.criteria) {
      if (!c.metric || !c.threshold || !c.method) err(`${g.id}.${c.id}: metric, threshold and method are required`);
      for (const ref of (c.method.match(/WP-\d+/g) || [])) {
        if (!wpIds.has(ref)) err(`${g.id}.${c.id}: method cites unknown ${ref}`);
      }
    }
    for (const r of g.verifies) {
      if (!reqIds.has(r)) { err(`${g.id}: verifies unknown requirement ${r}`); continue; }
      const ok = m.wps.some((w) => w.e === g.e && w.t !== 'audit' && w.req.includes(r));
      if (!ok) err(`${g.id}: verifies ${r} but no work package of ${g.e} addresses it`);
    }
    for (const r of g.reports) {
      if (!reqIds.has(r)) { err(`${g.id}: reports unknown requirement ${r}`); continue; }
      const ok = m.wps.some((w) => w.e === g.e && w.t === 'audit' && w.req.includes(r));
      if (!ok) err(`${g.id}: reports ${r} but no audit work package of ${g.e} covers it`);
    }
  }

  for (const e of m.epochs) {
    if (e.exit_gate && !m.wps.some((w) => w.e === e.id && !w.stretch && !w.cond)) err(`epoch ${e.id}: no required work package`);
  }

  for (const rk of m.risks) {
    for (const k of ['l', 'i', 'd']) if (!Number.isInteger(rk[k]) || rk[k] < 1 || rk[k] > 5) err(`${rk.id}: ${k} must be an integer from 1 to 5`);
    if (!rk.mit) err(`${rk.id}: mitigation is required`);
    if (!gateIds.has(rk.gate)) err(`${rk.id}: unknown gate ${rk.gate}`);
    if (!rk.wps.length && rk.cat !== 'programme') err(`${rk.id}: no mitigating work package`);
    for (const x of rk.wps) if (!wpIds.has(x)) err(`${rk.id}: unknown work package ${x}`);
  }

  // Spike names from the evidence pack and the catalog resolve to work packages.
  uniq('spike', m.spikes || []);
  for (const s of m.spikes || []) {
    if (!/^E0-S\d+$/.test(s.id)) err(`${s.id}: spike id must look like E0-S1`);
    if (!s.wps.length) err(`${s.id}: no work package`);
    for (const x of s.wps) if (!wpIds.has(x)) err(`${s.id}: unknown work package ${x}`);
  }

  // Crosswalk to the parameter catalog: every catalog identifier maps to exactly one plan identifier.
  if (m.meta.catalog) {
    const kinds = [['risks', m.risks, 'CR', 2], ['questions', m.questions, 'CQ', 2], ['adrs', m.decisions, 'ADR', 4]];
    for (const [key, list, prefix, width] of kinds) {
      const re = new RegExp(`^${prefix}-\\d{${width}}$`);
      const seen = new Set();
      for (const o of list) {
        for (const x of o.xref || []) {
          if (!re.test(x)) err(`${o.id}: catalog reference ${x} must look like ${prefix}-${'n'.repeat(width)}`);
          else if (seen.has(x)) err(`${o.id}: catalog reference ${x} is already mapped`);
          seen.add(x);
        }
      }
      const total = m.meta.catalog[key];
      for (let n = 1; n <= total; n++) {
        const id = `${prefix}-${String(n).padStart(width, '0')}`;
        if (!seen.has(id)) err(`catalog ${key}: ${id} is not mapped to a plan identifier`);
      }
      for (const x of seen) if (re.test(x) && Number(x.split('-')[1]) > total) err(`catalog ${key}: ${x} exceeds the declared count of ${total}`);
    }
  }

  for (const d of m.derived) {
    if (!reqIds.has(d.parent)) err(`${d.id}: unknown parent ${d.parent}`);
    if (!d.gates.length) err(`${d.id}: no gate`);
    for (const x of d.gates) if (!gateIds.has(x)) err(`${d.id}: unknown gate ${x}`);
  }

  for (const o of m.options) {
    for (const k of Object.keys(m.meta.option_weights)) {
      const s = o.scores[k];
      if (!Number.isInteger(s) || s < 1 || s > 5) err(`option ${o.id}: score ${k} must be an integer from 1 to 5`);
    }
  }

  let sched = null;
  try { sched = schedule(m); } catch (e) { err(e.message); }

  const stats = { epochs: m.epochs.length, loes: m.loes.length, wps: m.wps.length, gates: m.gates.length, requirements: m.requirements.length, risks: m.risks.length };
  if (sched) {
    const last = Math.max(...m.gates.map((g) => sched.gateEf.get(g.id)));
    stats.critical_days = last;
    if (last > 14) warnings.push(`critical path ${fmt(last)} d exceeds the 14-day window`);
  }
  return { errors, warnings, stats, sched, epoch, gate };
}

/* ---------- selftest: every rule must be able to fail ---------- */

function selftest() {
  const base = load();
  const baseline = check(base);
  const cases = [];
  const expect = (name, mutate, needle) => {
    const m = clone(base);
    mutate(m);
    const r = check(m);
    cases.push({ name, ok: r.errors.some((e) => e.includes(needle)), got: r.errors.slice(0, 2) });
  };
  expect('unknown requirement in a work package', (m) => { m.wps[0].req.push('R99'); }, 'unknown requirement R99');
  expect('requirement loses its only work package', (m) => { for (const w of m.wps) w.req = w.req.filter((r) => r !== 'R25' || w.t === 'audit'); }, 'R25');
  expect('dependency cycle', (m) => { m.wps.find((w) => w.id === 'WP-01').dep.push('WP-03'); }, 'cycle');
  expect('unknown dependency', (m) => { m.wps[1].dep.push('WP-999'); }, 'unknown dependency WP-999');
  expect('required work package depends on a stretch package', (m) => { m.wps.find((w) => w.id === 'WP-16').dep.push('WP-41'); }, 'optional WP-41');
  expect('gate verifies a requirement its epoch does not address', (m) => { m.gates[0].verifies.push('R33'); }, 'no work package of E0');
  expect('gate criterion without a threshold', (m) => { m.gates[1].criteria[0].threshold = ''; }, 'metric, threshold and method');
  expect('gate cites an unknown work package', (m) => { m.gates[2].criteria[0].method = 'WP-998'; }, 'unknown WP-998');
  expect('risk score out of range', (m) => { m.risks[0].l = 9; }, 'must be an integer from 1 to 5');
  expect('risk without mitigation', (m) => { m.risks[1].mit = ''; }, 'mitigation is required');
  expect('baseline requirement without an audit', (m) => { for (const w of m.wps) if (w.t === 'audit') w.req = w.req.filter((r) => r !== 'R30'); }, 'R30');
  expect('duplicate id', (m) => { m.wps[2].id = m.wps[1].id; }, 'duplicate work package');
  expect('option score out of range', (m) => { m.options[0].scores.r10 = 0; }, 'option A');
  expect('catalog risk left unmapped', (m) => { for (const r of m.risks) r.xref = (r.xref || []).filter((x) => x !== 'CR-01'); }, 'CR-01');
  expect('spike names an unknown work package', (m) => { m.spikes[0].wps.push('WP-997'); }, 'unknown work package WP-997');
  const failed = cases.filter((c) => !c.ok);
  console.log(`baseline manifest: ${baseline.errors.length} errors`);
  for (const c of cases) console.log(`${c.ok ? 'PASS' : 'FAIL'}  ${c.name}`);
  if (baseline.errors.length || failed.length) {
    for (const c of failed) console.log('  expected an error; got', JSON.stringify(c.got));
    process.exit(1);
  }
  console.log(`selftest: ${cases.length} negative cases all detected`);
}

/* ---------- derived views ---------- */

function views(m, sched) {
  const wps = m.wps;
  const byEpochLoe = (e, l) => wps.filter((w) => w.e === e && w.l === l);
  const mark = (w) => `${w.id}${w.stretch ? '*' : ''}${w.cond ? '†' : ''}`;
  const gateOf = (id) => m.gates.find((g) => g.id === id);
  const gateCell = (r, g) => (g.verifies.includes(r.id) ? 'V' : g.reports.includes(r.id) ? 'R' : '');
  const optionScore = (o) => {
    const w = m.meta.option_weights;
    const total = Object.values(w).reduce((a, b) => a + b, 0);
    return Math.round(Object.keys(w).reduce((a, k) => a + w[k] * o.scores[k], 0) / (5 * total) * 100);
  };
  const riskScore = (r) => r.l * r.i;
  const band = (s) => (s >= 15 ? 'High' : s >= 8 ? 'Medium' : 'Low');
  const eRange = (e) => {
    const ws = wps.filter((w) => w.e === e.id && !w.stretch && !w.cond);
    const timed = ws.filter((w) => !w.early);
    const start = Math.min(...(timed.length ? timed : ws).map((w) => sched.es.get(w.id)));
    const end = e.exit_gate ? sched.gateEf.get(e.exit_gate) : Math.max(...ws.map((w) => sched.ef.get(w.id)));
    return { start, end };
  };
  const epochHead = (e) => {
    if (!e.exit_gate) return `${e.id} ${e.name} · rolling`;
    const r = eRange(e);
    return `${e.id} ${e.name} · day ${fmt(r.start)}-${fmt(r.end)}`;
  };
  const leads = { agent: 0, owner: 0, both: 0 };
  for (const w of wps) if (!w.cond) leads[w.lead] += 1;
  return { byEpochLoe, mark, gateOf, gateCell, optionScore, riskScore, band, eRange, epochHead, leads };
}

/* ---------- markdown ---------- */

function renderMarkdown(m, sched, v) {
  const d0 = m.meta.day0;
  const out = [];
  out.push(`# Cross-check matrices: ${m.meta.title}`);
  out.push('');
  out.push(`Generated from \`manifest/lof.manifest.json\` by \`tools/lof.js render\`. As of ${m.meta.as_of}. Do not edit by hand. Day 0 is ${d0}; offsets are elapsed days and are estimates [I].`);
  out.push('');
  out.push('## 1. Schedule');
  out.push('');
  out.push(mdTable(['Gate', 'Name', 'Finish (day)', 'Date', 'Critical chain'], m.gates.map((g) => {
    const f = sched.gateEf.get(g.id);
    return [g.id, g.name, fmt(f), dateLabel(d0, f), sched.trace(g.id).join(' > ')];
  })));
  out.push('');
  out.push('## 2. Epoch by line of effort');
  out.push('');
  out.push('`*` marks a stretch package that does not block its gate. `†` marks a conditional package that runs only if a gate triggers a pivot.');
  out.push('');
  const head = ['Line of effort', ...m.epochs.map(v.epochHead)];
  const rows = m.loes.map((l) => [`${l.id} ${l.name}`, ...m.epochs.map((e) => v.byEpochLoe(e.id, l.id).map(v.mark).join(' ') || '-')]);
  rows.push(['Exit gate', ...m.epochs.map((e) => (e.exit_gate ? `${e.exit_gate} ${v.gateOf(e.exit_gate).name}` : 'rolling'))]);
  out.push(mdTable(head, rows));
  out.push('');
  out.push('## 3. Work packages');
  out.push('');
  out.push(mdTable(['ID', 'Epoch', 'Line', 'Type', 'Lead', 'Days', 'Start', 'Finish', 'Depends on', 'Requirements', 'Title'], m.wps.map((w) => [
    v.mark(w), w.e, w.l, w.t, w.lead, fmt(w.dur), fmt(sched.es.get(w.id)), fmt(sched.ef.get(w.id)), w.dep.join(' ') || '-',
    w.t === 'audit' ? 'audit set' : w.req.join(' '), w.title,
  ])));
  out.push('');
  out.push(`Lead split (excluding conditional packages): agent ${v.leads.agent}, owner ${v.leads.owner}, both ${v.leads.both}.`);
  out.push('');
  out.push('## 4. Requirement by gate');
  out.push('');
  out.push('`V` = the gate verifies the requirement. `R` = the gate reports a stock-behavior verdict. Impact: direct (this effort changes it), guard (must not regress; tested here), baseline (stock behavior only; audited).');
  out.push('');
  out.push(mdTable(['ID', 'Requirement', 'Impact', 'Stock verdict', 'Lead', ...m.gates.map((g) => g.id), 'Required work packages'], m.requirements.map((r) => [
    r.id, r.name, r.impact, r.base, r.lead, ...m.gates.map((g) => v.gateCell(r, g) || '-'),
    m.wps.filter((w) => w.req.includes(r.id) && w.t !== 'audit' && !w.cond && !w.stretch).map((w) => w.id).join(' ') || '(audit only)',
  ])));
  out.push('');
  out.push('## 5. R10 decomposition');
  out.push('');
  out.push(mdTable(['ID', 'Statement', 'Gates'], m.derived.map((d) => [d.id, d.text, d.gates.join(' ')])));
  out.push('');
  out.push('## 6. Gates');
  out.push('');
  for (const g of m.gates) {
    out.push(`### ${g.id} ${g.name}`);
    out.push('');
    out.push(`Decision: ${g.decision}`);
    out.push('');
    out.push(mdTable(['Criterion', 'Metric', 'Pass threshold', 'Method'], g.criteria.map((c) => [`${g.id}.${c.id}`, c.metric, c.threshold, c.method])));
    out.push('');
  }
  out.push('## 7. Options');
  out.push('');
  const w = m.meta.option_weights;
  out.push(`Weights: ${Object.keys(w).map((k) => `${m.meta.option_labels[k]} ${w[k]}`).join(', ')}. Scores are expert judgments from 1 (poor) to 5 (strong) [I]. A knockout option fails R10 or R21 as a final answer and serves only as an interim step.`);
  out.push('');
  out.push(mdTable(['Option', 'Name', ...Object.keys(w).map((k) => m.meta.option_labels[k]), 'Weighted %', 'Knockout'], m.options.map((o) => [
    o.id, o.name, ...Object.keys(w).map((k) => o.scores[k]), v.optionScore(o), o.knockout ? 'yes' : 'no',
  ])));
  out.push('');
  out.push('## 8. Risks');
  out.push('');
  out.push(mdTable(['ID', 'Risk', 'Category', 'L', 'I', 'D', 'Score', 'Band', 'RPN', 'Gate', 'Mitigating packages', 'Label', 'Catalog'], [...m.risks].sort((a, b) => v.riskScore(b) - v.riskScore(a) || b.d - a.d).map((r) => [
    r.id, r.title, r.cat, r.l, r.i, r.d, v.riskScore(r), v.band(v.riskScore(r)), r.l * r.i * r.d, r.gate, r.wps.join(' ') || '-', r.ev, (r.xref || []).join(' ') || '-',
  ])));
  out.push('');
  out.push('Score = likelihood x impact (1-25). RPN = likelihood x impact x detectability difficulty (1-125). Bands: High 15 or more, Medium 8-14, Low 7 or less.');
  out.push('');
  out.push('## 9. Decisions and open questions');
  out.push('');
  out.push(mdTable(['ID', 'Decision', 'Status', 'Decide by', 'Options', 'Driver', 'Catalog'], m.decisions.map((d) => [d.id, d.title, d.status, d.by, d.options, d.driver, (d.xref || []).join(' ') || '-'])));
  out.push('');
  out.push(mdTable(['ID', 'Question for the owner', 'Default', 'Needed by', 'Catalog'], m.questions.map((q) => [q.id, q.text, q.default, q.by, (q.xref || []).join(' ') || '-'])));
  out.push('');
  return out.join('\n');
}

/* ---------- catalog crosswalk ---------- */

function renderCrosswalk(m, v) {
  const out = [];
  const cat = m.meta.catalog;
  const num = (x) => Number(x.split('-')[1]);
  const pairs = (list) => list.flatMap((o) => (o.xref || []).map((x) => ({ x, o }))).sort((a, b) => num(a.x) - num(b.x));
  const wpTitle = new Map(m.wps.map((w) => [w.id, w.title]));
  out.push('# Catalog crosswalk');
  out.push('');
  out.push('Generated from `manifest/lof.manifest.json` by `node tools/lof.js render`. Do not edit by hand.');
  out.push('');
  out.push('The parameter catalog in this directory and the delivery plan in `../MATRIX.md` both number their risks `RK-nn` and their questions `Q-nn`. The plan keeps its own numbers. This file maps each catalog identifier to the plan identifier that carries it. Plan text writes the catalog identifiers as `CR-nn` (risk), `CQ-nn` (question) and `ADR-nnnn` (decision).');
  out.push('');
  out.push(`## Risks (${cat.risks})`);
  out.push('');
  out.push(mdTable(['Catalog', 'Plan alias', 'Plan', 'Plan risk', 'Band'], pairs(m.risks).map(({ x, o }) => [
    `RK-${x.slice(3)}`, x, o.id, o.title, v.band(v.riskScore(o)),
  ])));
  out.push('');
  out.push(`## Questions for the owner (${cat.questions})`);
  out.push('');
  out.push(mdTable(['Catalog', 'Plan alias', 'Plan', 'Plan question', 'Needed by'], pairs(m.questions).map(({ x, o }) => [
    `Q-${x.slice(3)}`, x, o.id, o.text, o.by,
  ])));
  out.push('');
  out.push(`Catalog questions Q-${cat.questions + 1} to Q-${cat.questions + cat.maintainer_questions} ask the maintainers, not the owner. They have no plan entry; the upstream discussion draft in \`../rfc/\` carries them.`);
  out.push('');
  out.push(`## Decisions (${cat.adrs})`);
  out.push('');
  out.push(mdTable(['Catalog', 'Plan', 'Plan decision', 'Status'], pairs(m.decisions).map(({ x, o }) => [x, o.id, o.title, o.status])));
  out.push('');
  out.push('## Spike names');
  out.push('');
  out.push('The catalog and the first evidence pack call the epoch 0 spikes E0-S1 to E0-S7. The plan splits them into work packages.');
  out.push('');
  out.push(mdTable(['Spike', 'Subject', 'Work packages'], (m.spikes || []).map((s) => [s.id, s.name, s.wps.map((w) => `${w} ${wpTitle.get(w)}`).join('; ')])));
  out.push('');
  out.push('## Known differences');
  out.push('');
  out.push('- The catalog README tallies evidence labels as 70 verified, 22 agent-reported, 29 inferred and 29 unverified. `parameters.yaml` holds 71, 21, 29 and 29. The plan quotes the YAML counts.');
  out.push('- Hypothesis H-53 warns that a build keeping the production default endpoint sends parts through the vendor upload proxy. The proxy applies only while the effective endpoint equals the production endpoint, and a saved endpoint setting overrides the build default. See `../EVIDENCE.md` section 3, item 9.');
  out.push('- `parameters.yaml` says Python scripts under `fixtures/tools/` generate it. Those scripts are not part of this snapshot. Edit the YAML directly, append new parameters at the end and never reuse an identifier.');
  out.push('- `00-README.md` lists catalog files that this snapshot omits: the threat model, the fixtures, the risk-register CSV, the competitor watch, the governance file, the upstream draft, the glossary, the completeness audit and ADRs 0004, 0005, 0007 and 0009. The plan carries their substance through the tables above and through `../EVIDENCE.md`. The outcomes of hypotheses H-01 to H-45 sat in the omitted audit, so `SEED-HYPOTHESES.md` lists those hypotheses without outcomes.');
  out.push('');
  return out.join('\n');
}

/* ---------- csv and registration manifest ---------- */

const csvCell = (x) => {
  const s = Array.isArray(x) ? x.join(';') : x === undefined || x === null ? '' : String(x);
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
};
const csv = (cols, rows) => `${[cols.join(','), ...rows.map((r) => cols.map((c) => csvCell(r[c])).join(','))].join('\n')}\n`;

const PAGE_BLOCKS = [
  { id: 'gate-status', kind: 'widget', region: 'main', importance: 95, primary: true, group: 'status', r0: 'Current gate, next work packages, days to G4.', r1: 'Gate lights G0-G4 with the blocking work package for each.' },
  { id: 'problem', kind: 'narrative', region: 'main', importance: 80, primary: false, group: 'status', r0: 'Stock Ente rejects files of 10 GiB or more.', r1: 'Cap, ceiling and what the cap blocks, in three sentences.' },
  { id: 'crosscheck-epoch-loe', kind: 'list', region: 'main', importance: 85, primary: false, group: 'plan', r0: '6 epochs by 12 lines of effort; counts only.', r1: 'The matrix with package IDs per cell.' },
  { id: 'crosscheck-req-gate', kind: 'list', region: 'main', importance: 80, primary: false, group: 'plan', r0: 'Requirements verified: n of 33.', r1: 'Requirement by gate matrix.' },
  { id: 'gates', kind: 'list', region: 'main', importance: 75, primary: false, group: 'plan', r0: 'Five gates with pass state.', r1: 'Gate criteria with thresholds.' },
  { id: 'risks', kind: 'list', region: 'main', importance: 70, primary: false, group: 'risk', r0: 'Top three risks by score.', r1: 'Risk register sorted by score.' },
  { id: 'options', kind: 'list', region: 'main', importance: 60, primary: false, group: 'decision', r0: 'Recommended option and runner-up.', r1: 'Six options with weighted scores.' },
  { id: 'open-questions', kind: 'list', region: 'right', importance: 65, primary: false, group: 'decision', r0: 'Count of open owner questions.', r1: 'Questions with defaults and deadlines.' },
  { id: 'owner-hands', kind: 'widget', region: 'right', importance: 55, primary: false, group: 'status', r0: 'Owner-hands packages ready now.', r1: 'Ready packages that need a device or an account.' },
  { id: 'repos', kind: 'list', region: 'right', importance: 40, primary: false, group: 'reference', r0: 'Ten repositories tracked.', r1: 'Repository list with role and license.' },
  { id: 'competitors', kind: 'list', region: 'right', importance: 40, primary: false, group: 'reference', r0: 'One subject, eleven alternatives reviewed.', r1: 'Competitor verdicts with evidence labels.' },
];

function listFiles(m, sched, v) {
  const files = {};
  files['requirements.csv'] = csv(['id', 'group', 'name', 'prio', 'impact', 'lead', 'base', 'note'], m.requirements);
  files['requirements-derived.csv'] = csv(['id', 'parent', 'text', 'gates'], m.derived);
  files['epochs.csv'] = csv(['id', 'name', 'after', 'objective', 'entry', 'exit_gate', 'start_day', 'end_day'], m.epochs.map((e) => {
    const r = v.eRange(e);
    return { ...e, start_day: fmt(r.start), end_day: fmt(r.end) };
  }));
  files['lines-of-effort.csv'] = csv(['id', 'name', 'role', 'scope'], m.loes);
  files['work-packages.csv'] = csv(['id', 'e', 'l', 't', 'lead', 'dur', 'start_day', 'finish_day', 'dep', 'req', 'stretch', 'cond', 'title', 'out'], m.wps.map((w) => ({
    ...w, start_day: fmt(sched.es.get(w.id)), finish_day: fmt(sched.ef.get(w.id)), stretch: !!w.stretch, cond: !!w.cond,
  })));
  files['gates.csv'] = csv(['gate', 'epoch', 'name', 'criterion', 'metric', 'threshold', 'method', 'finish_day'], m.gates.flatMap((g) => g.criteria.map((c) => ({
    gate: g.id, epoch: g.e, name: g.name, criterion: `${g.id}.${c.id}`, metric: c.metric, threshold: c.threshold, method: c.method, finish_day: fmt(sched.gateEf.get(g.id)),
  }))));
  files['risks.csv'] = csv(['id', 'title', 'cat', 'l', 'i', 'd', 'score', 'rpn', 'band', 'gate', 'owner', 'wps', 'mit', 'ev', 'catalog'], m.risks.map((r) => ({
    ...r, score: v.riskScore(r), rpn: r.l * r.i * r.d, band: v.band(v.riskScore(r)), catalog: (r.xref || []).join(' '),
  })));
  files['options.csv'] = csv(['id', 'name', 'role', ...Object.keys(m.meta.option_weights), 'weighted_pct', 'knockout'], m.options.map((o) => ({
    ...o, ...o.scores, weighted_pct: v.optionScore(o),
  })));
  files['decisions.csv'] = csv(['id', 'title', 'status', 'by', 'options', 'driver', 'catalog'], m.decisions.map((d) => ({ ...d, catalog: (d.xref || []).join(' ') })));
  files['open-questions.csv'] = csv(['id', 'text', 'default', 'by', 'catalog'], m.questions.map((q) => ({ ...q, catalog: (q.xref || []).join(' ') })));
  files['repos.csv'] = csv(['id', 'name', 'url', 'role', 'license', 'verified'], m.repos);
  files['competitors.csv'] = csv(['id', 'name', 'verdict', 'why', 'ev'], m.competitors);
  files['crosscheck-epoch-loe.csv'] = csv(['line', ...m.epochs.map((e) => e.id)], m.loes.map((l) => {
    const row = { line: `${l.id} ${l.name}` };
    for (const e of m.epochs) row[e.id] = v.byEpochLoe(e.id, l.id).map(v.mark).join(' ');
    return row;
  }));
  files['crosscheck-req-gate.csv'] = csv(['id', 'name', 'impact', 'base', 'lead', ...m.gates.map((g) => g.id)], m.requirements.map((r) => {
    const row = { id: r.id, name: r.name, impact: r.impact, base: r.base, lead: r.lead };
    for (const g of m.gates) row[g.id] = v.gateCell(r, g);
    return row;
  }));
  return files;
}

function registration(m, files) {
  const lists = [
    { list: 'REPO', file: 'repos.csv', rows: m.repos.length, note: 'Ente upstream, planned fork and tracked competitor repositories. Unverified URLs are flagged.' },
    { list: 'COMPETITORS', file: 'competitors.csv', rows: m.competitors.length, note: 'Verdicts with evidence labels; re-check monthly (WP-113).' },
    { list: 'REQUIREMENTS', file: 'requirements.csv', rows: m.requirements.length, note: 'The 33 selection criteria with impact and stock verdict.' },
    { list: 'REQUIREMENTS-DERIVED', file: 'requirements-derived.csv', rows: m.derived.length, note: 'R10 decomposed into 8 verifiable statements.' },
    { list: 'STRATEGY: EPOCHS', file: 'epochs.csv', rows: m.epochs.length, note: 'Epochs with gate and day range.' },
    { list: 'STRATEGY: LINES OF EFFORT', file: 'lines-of-effort.csv', rows: m.loes.length, note: 'Twelve lines with role and scope.' },
    { list: 'STRATEGY: WORK PACKAGES', file: 'work-packages.csv', rows: m.wps.length, note: 'Packages with dependencies and schedule.' },
    { list: 'STRATEGY: GATES', file: 'gates.csv', rows: m.gates.reduce((a, g) => a + g.criteria.length, 0), note: 'One row per gate criterion.' },
    { list: 'STRATEGY: OPTIONS', file: 'options.csv', rows: m.options.length, note: 'Six options with weighted scores.' },
    { list: 'RISKS', file: 'risks.csv', rows: m.risks.length, note: 'Likelihood, impact, detectability, mitigation, gate.' },
    { list: 'DECISIONS', file: 'decisions.csv', rows: m.decisions.length, note: 'Decision records with decide-by gate.' },
    { list: 'OPEN QUESTIONS', file: 'open-questions.csv', rows: m.questions.length, note: 'Owner decisions with defaults.' },
    { list: 'CROSS-CHECK: EPOCH x LINE', file: 'crosscheck-epoch-loe.csv', rows: m.loes.length, note: 'Synchronization matrix.' },
    { list: 'CROSS-CHECK: REQUIREMENT x GATE', file: 'crosscheck-req-gate.csv', rows: m.requirements.length, note: 'Traceability matrix.' },
  ];
  return {
    generated_from: m.meta.source_of_truth,
    as_of: m.meta.as_of,
    mapping_status: 'UNCONFIRMED. The XKCL database schema is not visible from the build session. List names and columns below are proposals. Confirm them against the LISTS inventory and xkcl_cms.page_blocks before loading.',
    page: { slug: 'ente-large-file-support', title: m.meta.title, section: 'DEVELOPER', archetype: 'subject', cross_links: ['FAMILY', 'STRATEGY', 'SECURITY', 'LEGAL', 'LISTS'], blocks: PAGE_BLOCKS },
    doctrine_checks: {
      exactly_one_primary: PAGE_BLOCKS.filter((b) => b.primary).length === 1,
      every_block_has_r0_and_r1: PAGE_BLOCKS.every((b) => b.r0 && b.r1),
    },
    lists,
    files: Object.keys(files),
  };
}

/* ---------- html (XKCL spec-sheet style) ---------- */

const CSS = `
:root{--ground:#f6f8fb;--raise:#fff;--sunk:#eef2f7;--ink:#0b1826;--ink2:#24384c;--mut:#566f89;--faint:#8fa3b8;--rule:rgba(11,24,38,.14);--rule2:rgba(11,24,38,.28);--accent:#0a6c85;--accent-dim:#e2f1f5;--bad:#a81f2c;--bad-dim:#fbecee;--warn:#7a5600;--warn-dim:#fcf3dd;--ok:#17683a;--ok-dim:#e6f4ec;--display:'Archivo','Helvetica Neue',Helvetica,sans-serif;--body:'Source Serif 4','Iowan Old Style',Georgia,serif;--data:'IBM Plex Mono',ui-monospace,'SF Mono',Menlo,monospace}
@media (prefers-color-scheme:dark){:root{--ground:#07111f;--raise:#0b1628;--sunk:#050d18;--ink:#f2f6fb;--ink2:#cfe0f2;--mut:#9fb3ca;--faint:#6f8399;--rule:rgba(238,246,255,.16);--rule2:rgba(238,246,255,.34);--accent:#6fe8ff;--accent-dim:rgba(111,232,255,.12);--bad:#ff5c6a;--bad-dim:rgba(255,92,106,.13);--warn:#ffd45a;--warn-dim:rgba(255,212,90,.12);--ok:#54d27a;--ok-dim:rgba(84,210,122,.13)}}
*{box-sizing:border-box}body{margin:0;background:var(--ground);color:var(--ink);font-family:var(--body);font-size:17px;line-height:1.6;-webkit-font-smoothing:antialiased}
.sheet{max-width:1080px;margin:0 auto;padding:0 28px 110px}
.mast{padding:60px 0 28px;border-bottom:2px solid var(--ink)}
.eyebrow{font-family:var(--data);font-size:11px;font-weight:500;letter-spacing:.16em;text-transform:uppercase;color:var(--accent);margin:0 0 14px}
h1{font-family:var(--display);font-weight:700;font-size:clamp(30px,5vw,50px);line-height:1.04;letter-spacing:-.022em;margin:0 0 14px;max-width:20ch;text-wrap:balance}
.sub{font-size:19px;line-height:1.5;color:var(--ink2);margin:0 0 26px;max-width:66ch;text-wrap:pretty}
.mastgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:18px 32px;border-top:1px solid var(--rule);padding-top:18px;margin:0}
.mastgrid dt{font-family:var(--data);font-size:10.5px;letter-spacing:.13em;text-transform:uppercase;color:var(--mut);margin:0 0 4px}
.mastgrid dd{margin:0;font-family:var(--data);font-size:12.5px;line-height:1.55}
.sec{padding:48px 0 0;border-top:1px solid var(--rule);margin-top:44px}.mast+.sec{border-top:0;margin-top:0}
.sechead{display:flex;gap:18px;align-items:baseline;margin:0 0 20px}
.secno{font-family:var(--data);font-size:12px;font-weight:600;color:var(--accent);flex:none}
h2{font-family:var(--display);font-weight:600;font-size:clamp(22px,2.8vw,30px);line-height:1.14;letter-spacing:-.014em;margin:0;text-wrap:balance}
h3{font-family:var(--display);font-weight:600;font-size:18px;margin:30px 0 10px}
p{margin:0 0 16px;max-width:74ch;text-wrap:pretty}
a{color:var(--accent)}code{font-family:var(--data);font-size:.86em;background:var(--sunk);padding:1px 5px;border-radius:3px;border:1px solid var(--rule)}
ul,ol{max-width:74ch;padding-left:22px;margin:0 0 16px}li{margin:0 0 8px}
.scroll{overflow-x:auto;margin:0 0 22px;border:1px solid var(--rule);border-radius:5px;background:var(--raise)}
table{border-collapse:collapse;width:100%;font-family:var(--data);font-size:12px;font-variant-numeric:tabular-nums;line-height:1.5}
thead th{text-align:left;font-weight:600;font-size:10.5px;letter-spacing:.1em;text-transform:uppercase;color:var(--mut);padding:10px 12px;border-bottom:1px solid var(--rule2);background:var(--sunk);vertical-align:bottom}
td{padding:9px 12px;border-bottom:1px solid var(--rule);vertical-align:top;color:var(--ink2)}tbody tr:last-child td{border-bottom:0}td:first-child{color:var(--ink);font-weight:500}
td.c,th.c{text-align:center}.hot{color:var(--bad);font-weight:600}.cool{color:var(--accent);font-weight:600}.good{color:var(--ok);font-weight:600}.none{color:var(--mut)}
.wp{display:inline-block;margin:0 6px 3px 0;white-space:nowrap}.wp.opt{opacity:.7;font-style:italic}
.badge{font-family:var(--data);font-size:9.5px;font-weight:600;letter-spacing:.12em;text-transform:uppercase;padding:2px 6px;border-radius:3px;white-space:nowrap;vertical-align:2px;margin-right:6px}
.b-v{color:var(--ok);background:var(--ok-dim);border:1px solid var(--ok)}.b-a{color:var(--accent);background:var(--accent-dim);border:1px solid var(--accent)}.b-i{color:var(--mut);border:1px solid var(--rule2)}.b-u{color:var(--bad);background:var(--bad-dim);border:1px solid var(--bad)}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:1px;background:var(--rule);border:1px solid var(--rule);border-radius:5px;overflow:hidden;margin:0 0 26px}
.stat{background:var(--raise);padding:16px}.statv{font-family:var(--display);font-weight:700;font-size:28px;line-height:1;letter-spacing:-.02em;margin:0 0 6px}.statl{font-family:var(--data);font-size:10.5px;line-height:1.45;color:var(--mut);margin:0}
.bar{display:inline-block;height:9px;background:var(--accent);vertical-align:middle;margin-right:6px;border-radius:1px}.bar.hi{background:var(--bad)}.bar.md{background:var(--warn)}
.note{border:1px solid var(--warn);background:var(--warn-dim);border-radius:5px;padding:12px 14px;max-width:none}
.foot{margin-top:64px;padding-top:20px;border-top:2px solid var(--ink);font-family:var(--data);font-size:11.5px;line-height:1.7;color:var(--mut)}
@media(max-width:720px){body{font-size:16px}.sheet{padding:0 16px 80px}.sechead{flex-direction:column;gap:4px}}
`;

function renderHtml(m, sched, v) {
  const d0 = m.meta.day0;
  const g4 = sched.gateEf.get('G4');
  const total = m.wps.length;
  const optional = `${m.wps.filter((w) => w.cond).length} conditional, ${m.wps.filter((w) => w.stretch).length} stretch`;
  const badge = (ev) => ({ V: '<span class="badge b-v">verified</span>', A: '<span class="badge b-a">agent-reported</span>', I: '<span class="badge b-i">inferred</span>', U: '<span class="badge b-u">unverified</span>' }[ev] || '');
  const table = (head, rows, cls = []) => `<div class="scroll"><table><thead><tr>${head.map((h, i) => `<th${cls[i] ? ` class="${cls[i]}"` : ''}>${esc(h)}</th>`).join('')}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c, i) => `<td${cls[i] ? ` class="${cls[i]}"` : ''}>${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  const wpLink = (w) => `<span class="wp${w.stretch || w.cond ? ' opt' : ''}" title="${esc(w.title)}">${esc(v.mark(w))}</span>`;
  const sec = (no, title, body) => `<section class="sec" id="s${no}"><div class="sechead"><span class="secno">${no}</span><h2>${esc(title)}</h2></div>${body}</section>`;
  const startNow = m.wps.filter((w) => w.e === 'E0' && !w.dep.length && !w.cond && w.lead !== 'agent');

  const s00 = sec('00', 'Why this exists', `
<p>Ente Photos rejects every file of 10 GiB or more. Three constants and four server call sites create the cap. The multipart protocol itself carries about 195 GiB per file, so the cap is policy, not protocol.</p>
<p>A household that stores 50 GB+ HDR videos with end-to-end encryption cannot use Ente until that cap moves, and moving it is only the first step. Playback, download, iOS background behavior and fork maintenance decide whether the fix works in daily use.</p>
<p>This page is the cross-check. It lays out ${m.epochs.length - 1} gated epochs and one rolling epoch against ${m.loes.length} lines of effort, then traces every one of the ${m.requirements.length} selection criteria to a gate that verifies it.</p>
<p><strong>Start here.</strong> Four packages need no prerequisite and need either a device or an account from the owner: ${startNow.map((w) => `<code>${w.id}</code> ${esc(w.title.toLowerCase())}`).join('; ')}.</p>`);

  const s01 = sec('01', 'Ground truth', `
<div class="stats">
<div class="stat"><p class="statv hot">10 GiB</p><p class="statl">per-file cap on stock server and clients</p></div>
<div class="stat"><p class="statv">3 + 4</p><p class="statl">constants + server call sites that enforce it</p></div>
<div class="stat"><p class="statv cool">195.3 GiB</p><p class="statl">multipart ceiling: 10,000 parts x 20 MiB</p></div>
<div class="stat"><p class="statv">${total}</p><p class="statl">work packages across ${m.loes.length} lines (${optional})</p></div>
<div class="stat"><p class="statv cool">${fmt(g4)} d</p><p class="statl">critical path to G4 [estimate]</p></div>
</div>
${table(['claim', 'value', 'label', 'source'], [
    ['Per-file cap', '10 GiB; 20 GiB for internal accounts', badge('V'), '<code>server/pkg/controller/file.go:76,78</code>'],
    ['Enforcement', 'Server, mobile, web and desktop; web rejects exactly 10 GiB', badge('V'), '<code>file_uploader.dart:55-56</code>, <code>upload-service.ts:527-529</code>'],
    ['Multipart ceiling', '10,000 parts at 20 MiB = 195.3125 GiB', badge('V') + badge('I'), '<code>file.go:82</code>, <code>constants.dart:38</code>'],
    ['Patched limit', '194 GiB of encrypted bytes', badge('I'), '<code>patches/0001</code>'],
    ['Streaming derivative', 'SDR 720p; automatic only below 500 MiB and 60 s', badge('V'), '<code>video_preview_service.dart:1218</code>'],
    ['Crash reports', 'Default on, sent to a vendor host', badge('V'), '<code>super_logging.dart:528</code>'],
    ['Upstream path', 'Discussion first; large pull requests do not merge', badge('V'), '<code>CONTRIBUTING.md</code>'],
    ['Android playback', 'Originals of 3.24 GB and above fail to start', badge('A'), 'upstream issue #14457'],
    ['Existing fork or sideload', 'None found', badge('A'), 'research agents'],
    ['iOS 50 GB behavior', 'Unmeasured', badge('U'), 'WP-11, WP-13, WP-15'],
  ])}`);

  const matrixHead = ['Line of effort', ...m.epochs.map(v.epochHead)];
  const matrixRows = m.loes.map((l) => [`${l.id} ${esc(l.name)}`, ...m.epochs.map((e) => v.byEpochLoe(e.id, l.id).map(wpLink).join('') || '<span class="none">-</span>')]);
  matrixRows.push(['Exit gate', ...m.epochs.map((e) => (e.exit_gate ? `<strong>${e.exit_gate}</strong> ${esc(v.gateOf(e.exit_gate).name)}<br><span class="none">day ${fmt(sched.gateEf.get(e.exit_gate))} · ${dateLabel(d0, sched.gateEf.get(e.exit_gate))}</span>` : 'rolling'))]);
  const s02 = sec('02', 'Cross-check I: epoch by line of effort', `
<p>Each cell lists the work packages that line of effort delivers in that epoch. Hover a package for its title. Italic packages with <code>*</code> are stretch work that does not block the gate; <code>†</code> marks the conditional contingency spike.</p>
${table(matrixHead, matrixRows)}
<p class="note"><strong>Reading the matrix.</strong> An empty cell is a decision, not an omission: that line has nothing to deliver in that epoch. Day offsets count elapsed days from ${d0}. The schedule assumes the owner supplies devices and accounts when a package needs them (${v.leads.owner} owner-led, ${v.leads.both} shared, ${v.leads.agent} agent-led packages).</p>`);

  const reqRows = m.requirements.map((r) => [
    `<code>${r.id}</code>`, esc(r.name), r.impact === 'direct' ? '<span class="hot">direct</span>' : r.impact === 'guard' ? '<span class="cool">guard</span>' : '<span class="none">baseline</span>',
    esc(r.base), r.lead, ...m.gates.map((g) => { const c = v.gateCell(r, g); return c === 'V' ? '<span class="good">●&nbsp;V</span>' : c === 'R' ? '<span class="none">○&nbsp;R</span>' : '<span class="none">·</span>'; }),
  ]);
  const s03 = sec('03', 'Cross-check II: requirement by gate', `
<p><strong>●&nbsp;V</strong> means the gate verifies the requirement with a measured criterion. <strong>○&nbsp;R</strong> means the gate reports a stock-behavior verdict without fixing it. <em>Direct</em> requirements change with this effort. <em>Guard</em> requirements must not regress and are tested here. <em>Baseline</em> requirements depend only on stock Ente, so the effort audits them and reports.</p>
${table(['id', 'requirement', 'impact', 'stock verdict', 'lead', ...m.gates.map((g) => g.id)], reqRows, ['', '', '', '', '', 'c', 'c', 'c', 'c', 'c'])}
<h3>R10 decomposed</h3>
${table(['id', 'statement', 'gates'], m.derived.map((d) => [`<code>${d.id}</code>`, esc(d.text), d.gates.join(' ')]))}`);

  const s04 = sec('04', 'Gates', `
<p>Every gate states measurable pass thresholds. The generator proves each integrity rule can fail before this page is trusted: <code>node tools/lof.js selftest</code>.</p>
${m.gates.map((g) => `<h3>${g.id} ${esc(g.name)} · day ${fmt(sched.gateEf.get(g.id))} · ${dateLabel(d0, sched.gateEf.get(g.id))}</h3><p><strong>Decision.</strong> ${esc(g.decision)}</p>${table(['criterion', 'metric', 'pass threshold', 'method'], g.criteria.map((c) => [`${g.id}.${c.id}`, esc(c.metric), esc(c.threshold), esc(c.method)]))}`).join('')}`);

  const s05 = sec('05', 'Work packages', table(['id', 'epoch', 'line', 'type', 'lead', 'days', 'start→finish', 'depends on', 'title'], m.wps.map((w) => [
    `<code>${esc(v.mark(w))}</code>`, w.e, w.l, w.t, w.lead, fmt(w.dur), `${fmt(sched.es.get(w.id))}→${fmt(sched.ef.get(w.id))}`, w.dep.join(' ') || '<span class="none">-</span>', `${esc(w.title)}<br><span class="none">${esc(w.out)}</span>`,
  ])));

  const w = m.meta.option_weights;
  const s06 = sec('06', 'Options and recommendation', `
<p>Scores run from 1 (poor) to 5 (strong) and are expert judgment ${badge('I')}, weighted as shown. A knockout option fails a hard requirement as a final answer. It still serves as an interim step.</p>
${table(['option', 'name', ...Object.keys(w).map((k) => `${m.meta.option_labels[k]} (${w[k]})`), 'weighted %', 'knockout'], m.options.map((o) => [`<strong>${o.id}</strong>`, `${esc(o.name)}<br><span class="none">${esc(o.role)}</span>`, ...Object.keys(w).map((k) => o.scores[k]), `<strong>${v.optionScore(o)}</strong>`, o.knockout ? '<span class="hot">yes</span>' : 'no']), ['', '', ...Object.keys(w).map(() => 'c'), 'c', 'c'])}
<p><strong>Recommendation.</strong> Run B on a test server on day 0 to measure the stock iOS client. Build A in E1 for the first proof. Evolve A into C so that the patch shrinks and upstream can accept it. Operate under D. Hold E as the contingency that G0 can trigger. Do not adopt F as the primary path.</p>`);

  const s07 = sec('07', 'Risk register', table(['id', 'risk', 'L', 'I', 'D', 'score', 'gate', 'mitigation', 'label'], [...m.risks].sort((a, b) => v.riskScore(b) - v.riskScore(a) || b.d - a.d).map((r) => {
    const s = v.riskScore(r);
    const cls = s >= 15 ? 'hi' : s >= 8 ? 'md' : '';
    return [`<code>${r.id}</code>`, esc(r.title), r.l, r.i, r.d, `<span class="bar ${cls}" style="width:${s * 3}px"></span>${s} ${v.band(s)}`, r.gate, esc(r.mit), badge(r.ev)];
  }), ['', '', 'c', 'c', 'c', '', 'c', '', '']));

  const reg = registration(m, listFiles(m, sched, v));
  const s08 = sec('08', 'Registration plan for XKCL', `
<p class="note"><strong>Unconfirmed mapping.</strong> ${esc(reg.mapping_status)}</p>
<p>Place one page, <code>${reg.page.slug}</code>, in the <strong>${reg.page.section}</strong> section with archetype <code>${reg.page.archetype}</code>. Cross-link it from ${reg.page.cross_links.join(', ')}. Register the lists below from <code>xkcl/lists/</code>.</p>
${table(['list', 'rows', 'file', 'note'], reg.lists.map((l) => [esc(l.list), l.rows, `<a href="lists/${l.file}"><code>${l.file}</code></a>`, esc(l.note)]), ['', 'c', '', ''])}
<p>The placement proposal and doctrine checks also ship as <a href="registration.json"><code>registration.json</code></a>.</p>
<h3>Page placement, checked against the Placement Doctrine</h3>
${table(['block', 'kind', 'region', 'importance', 'primary', 'group', 'R0 glance', 'R1 card'], PAGE_BLOCKS.map((b) => [`<code>${b.id}</code>`, b.kind, b.region, b.importance, b.primary ? '<span class="good">yes</span>' : '-', b.group, esc(b.r0), esc(b.r1)]), ['', '', '', 'c', 'c', '', '', ''])}
<p>Doctrine checks: exactly one primary block (G2) ${reg.doctrine_checks.exactly_one_primary ? '<span class="good">passes</span>' : '<span class="hot">fails</span>'}; every block declares R0 and R1 (G1) ${reg.doctrine_checks.every_block_has_r0_and_r1 ? '<span class="good">passes</span>' : '<span class="hot">fails</span>'}.</p>`);

  const s09 = sec('09', 'Repositories and competitors', `
${table(['id', 'repository', 'role', 'license', 'url verified'], m.repos.map((r) => [`<code>${r.id}</code>`, esc(r.name) + (r.url ? `<br><span class="none">${esc(r.url)}</span>` : ''), esc(r.role), esc(r.license), r.verified ? '<span class="good">yes</span>' : '<span class="none">no</span>']))}
${table(['id', 'candidate', 'verdict', 'deciding evidence', 'label'], m.competitors.map((c) => [`<code>${c.id}</code>`, esc(c.name), esc(c.verdict), esc(c.why), badge(c.ev)]))}`);

  const s10 = sec('10', 'Decisions and open questions: genuinely the owner’s', `
${table(['id', 'decision', 'status', 'decide by', 'options', 'driver'], m.decisions.map((d) => [`<code>${d.id}</code>`, esc(d.title), esc(d.status), d.by, esc(d.options), esc(d.driver)]))}
${table(['id', 'question', 'default if unanswered', 'needed by'], m.questions.map((q) => [`<code>${q.id}</code>`, esc(q.text), esc(q.default), q.by]))}`);

  return `<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Ente Large-File Support · XKCL specification</title>
<meta name="claude:search" content="A technical specification sheet that scopes one engineering effort: removing a 10 GiB per-file limit from a self-hosted encrypted photo server. It shows epoch-by-line-of-effort and requirement-by-gate cross-check matrices, gates with measurable thresholds, options, risks and a registration plan. It resembles an engineering design review or program plan.">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wght@600;700&family=Source+Serif+4:ital,opsz,wght@0,8..60,400;0,8..60,600;1,8..60,400&family=IBM+Plex+Mono:wght@400;500;600&display=swap">
<style>${CSS}</style></head><body><div class="sheet">
<header class="mast"><p class="eyebrow">XKCL · technical specification · draft</p><h1>Ente large-file support</h1>
<p class="sub">Remove the 10 GiB per-file cap so 50 GB+ HDR videos upload, play, download and export intact, and trace every selection criterion to a gate that proves it.</p>
<dl class="mastgrid"><div><dt>Status</dt><dd>DRAFT · ${m.meta.as_of}</dd></div><div><dt>Placement</dt><dd>DEVELOPER · cross-links FAMILY,<br>STRATEGY, SECURITY, LEGAL</dd></div><div><dt>Source of truth</dt><dd>${esc(m.meta.source_of_truth)}</dd></div><div><dt>Subject commit</dt><dd>ente/ente ${m.meta.ente_commit.slice(0, 10)}</dd></div></dl></header>
${s00}${s01}${s02}${s03}${s04}${s05}${s06}${s07}${s08}${s09}${s10}
<footer class="foot"><p><strong>Provenance.</strong> Evidence labels: verified = source read at the pinned commit; agent-reported = research agents, not re-read; inferred = derived from verified facts; unverified = needs a spike. Details: EVIDENCE.md. Everything on this page is generated from the manifest; re-run <code>node tools/lof.js render</code> after editing it.</p></footer>
</div></body></html>`;
}

/* ---------- main ---------- */

function render() {
  const m = load();
  const result = check(m);
  if (result.errors.length) { console.error(result.errors.join('\n')); process.exit(1); }
  const v = views(m, result.sched);
  fs.writeFileSync(path.join(PACK, 'MATRIX.md'), `${renderMarkdown(m, result.sched, v).trimEnd()}\n`);
  fs.mkdirSync(path.join(PACK, 'parameter-catalog'), { recursive: true });
  fs.writeFileSync(path.join(PACK, 'parameter-catalog', 'CROSSWALK.md'), `${renderCrosswalk(m, v).trimEnd()}\n`);
  const listDir = path.join(PACK, 'xkcl', 'lists');
  fs.mkdirSync(listDir, { recursive: true });
  const files = listFiles(m, result.sched, v);
  for (const [name, body] of Object.entries(files)) fs.writeFileSync(path.join(listDir, name), body);
  fs.writeFileSync(path.join(PACK, 'xkcl', 'registration.json'), `${JSON.stringify(registration(m, files), null, 2)}\n`);
  fs.writeFileSync(path.join(PACK, 'xkcl', 'ente-large-file-support.xkcl.html'), renderHtml(m, result.sched, v));
  console.log(`rendered: MATRIX.md, CROSSWALK.md, ${Object.keys(files).length} csv files, registration.json, xkcl page`);
}

function main() {
  const cmd = process.argv[2];
  if (cmd === 'check') {
    const m = load();
    const r = check(m);
    for (const w of r.warnings) console.warn(`warning: ${w}`);
    if (r.errors.length) { console.error(r.errors.map((e) => `error: ${e}`).join('\n')); process.exit(1); }
    const s = r.stats;
    console.log(`ok: ${s.epochs} epochs, ${s.loes} lines, ${s.wps} work packages, ${s.gates} gates, ${s.requirements} requirements, ${s.risks} risks; critical path ${fmt(s.critical_days)} d`);
  } else if (cmd === 'selftest') selftest();
  else if (cmd === 'render') render();
  else { console.error('usage: node tools/lof.js <check|selftest|render>'); process.exit(2); }
}

if (require.main === module) main();
module.exports = { load, check, schedule, views, renderMarkdown, renderCrosswalk, listFiles, registration };
