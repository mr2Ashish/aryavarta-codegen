import json
from html import escape


def build_ladder_viewer_html(rungs_list, project_name="Aryavarta_PLC"):
    """Generates an interactive HTML/JS Ladder Logic Diagram viewer & live PLC simulator."""
    safe_json = json.dumps(rungs_list).replace("</", "<\\/")
    safe_proj = escape(project_name)

    template = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<style>
  * { box-sizing: border-box; font-family: 'Segoe UI', Consolas, monospace; }
  body { margin: 0; padding: 12px; background: #0f172a; color: #e2e8f0; }
  .bar {
    display: flex; flex-wrap: wrap; gap: 10px; align-items: center;
    justify-content: space-between; background: #1e293b;
    padding: 10px 14px; border-radius: 10px; border: 1px solid #334155;
    margin-bottom: 10px; position: sticky; top: 0; z-index: 20;
  }
  .bar-group { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .badge { font-weight: 700; font-size: 14px; color: #38bdf8; }
  .search {
    background: #0f172a; border: 1px solid #475569; color: #f8fafc;
    padding: 6px 10px; border-radius: 6px; font-size: 12px; width: 200px;
  }
  .btn {
    border: none; padding: 6px 11px; border-radius: 6px; font-size: 12px;
    font-weight: 600; cursor: pointer; color: #fff;
  }
  .btn-on { background: #16a34a; }
  .btn-off { background: #475569; }
  .btn-rst { background: #dc2626; }
  .btn-prt { background: #2563eb; }
  .tip {
    font-size: 12px; color: #cbd5e1; background: #1e293b; padding: 8px 12px;
    border-radius: 6px; border-left: 4px solid #22c55e; margin-bottom: 12px;
  }
  .card {
    background: #1e293b; border: 1px solid #334155; border-radius: 8px;
    margin-bottom: 12px; overflow: hidden; page-break-inside: avoid;
  }
  .head {
    background: #0f172a; padding: 6px 12px; font-size: 12px;
    border-bottom: 1px solid #334155; display: flex; gap: 8px; align-items: center;
  }
  .rnum {
    background: #334155; color: #38bdf8; font-weight: 700;
    padding: 2px 7px; border-radius: 4px; font-size: 11px;
  }
  .rbody { display: flex; align-items: stretch; padding: 12px 10px; overflow-x: auto; }
  .rail-l { width: 5px; min-width: 5px; background: #22c55e; box-shadow: 0 0 8px #22c55e; }
  .rail-r { width: 5px; min-width: 5px; background: #64748b; }
  .rail-r.hot { background: #22c55e; box-shadow: 0 0 8px #22c55e; }
  .track { display: flex; align-items: center; flex: 1; min-width: max-content; }
  .wire { height: 3px; min-width: 16px; flex: 0 0 16px; background: #64748b; }
  .wire.grow { flex: 1 1 20px; }
  .wire.hot { background: #22c55e; box-shadow: 0 0 6px #22c55e; }
  .bgrp {
    display: flex; flex-direction: column; border-left: 3px solid #64748b;
    border-right: 3px solid #64748b; padding: 4px 0;
  }
  .bgrp.hi { border-left-color: #22c55e; }
  .bgrp.ho { border-right-color: #22c55e; }
  .brow { display: flex; align-items: center; padding: 6px 0; }
  .el {
    display: flex; flex-direction: column; align-items: center;
    padding: 2px 4px; user-select: none;
  }
  .click { cursor: pointer; }
  .click:hover .tag { color: #38bdf8; }
  .tag {
    font-size: 11px; color: #f8fafc; margin-bottom: 2px;
    max-width: 150px; text-align: center; word-break: break-all;
  }
  .sym {
    font-weight: 700; font-size: 15px; color: #cbd5e1;
    padding: 2px 6px; border-radius: 4px; border: 1px solid transparent;
  }
  .sym.hot {
    color: #4ade80; background: rgba(34, 197, 94, 0.16);
    border-color: #22c55e; text-shadow: 0 0 6px #4ade80;
  }
  .sub {
    font-size: 9px; margin-top: 2px; padding: 1px 5px; border-radius: 3px;
    background: #334155; color: #94a3b8;
  }
  .sub.on { background: #14532d; color: #86efac; }
  .box {
    background: #0f172a; border: 2px solid #64748b; border-radius: 6px;
    min-width: 126px; overflow: hidden; font-size: 11px;
  }
  .box.hot { border-color: #22c55e; box-shadow: 0 0 8px rgba(34, 197, 94, 0.45); }
  .btitle {
    background: #334155; color: #38bdf8; text-align: center;
    font-weight: 700; padding: 2px 6px;
  }
  .box.hot .btitle { background: #166534; color: #dcfce7; }
  .binfo { padding: 4px 7px; color: #cbd5e1; line-height: 1.4; }
  @media print {
    body { background: #fff; color: #000; }
    .bar, .tip { display: none; }
    .card { border-color: #000; background: #fff; }
    .head { background: #eee; color: #000; }
    .tag, .sym, .binfo { color: #000; }
    .box { background: #fff; border-color: #000; }
  }
</style>
</head>
<body>
  <div class="bar">
    <div class="bar-group">
      <span class="badge">🪜 __PROJ__ — Visual Ladder Diagram</span>
      <input id="q" class="search" placeholder="Filter tag or equipment..." oninput="render()" />
    </div>
    <div class="bar-group">
      <button id="simBtn" class="btn btn-on" onclick="toggleSim()">⚡ Live Simulation: ON</button>
      <button class="btn btn-rst" onclick="resetTags()">↺ Reset All Bits</button>
      <button class="btn btn-prt" onclick="window.print()">🖨️ Print FAT Sheet</button>
    </div>
  </div>
  <div class="tip">
    <b>Interactive PLC Simulator:</b> Click any Contact (<code>--| |--</code> / <code>--|/|--</code>), Comparator (<code>GRT/LES/EQU</code>), or Timer (<code>TON</code>) to toggle its state and watch green power energize the coils!
  </div>
  <div id="app"></div>

<script>
const RUNGS = __RUNGS__;
let simMode = true;
const tags = { "E_STOP_OK": true, "TANK_LVL_OK": true, "VACUUM_OK": true, "FEED_TANK_OK": true, "PANEL_HEALTHY": true };

function parseSeq(str) {
  str = str.trim().replace(/;+$/, "");
  const nodes = [];
  let i = 0;
  while (i < str.length) {
    if (str[i] === " ") { i++; continue; }
    if (str[i] === "[") {
      let depth = 0, start = i + 1;
      for (; i < str.length; i++) {
        if (str[i] === "[") depth++;
        else if (str[i] === "]") { depth--; if (depth === 0) break; }
      }
      const inner = str.slice(start, i);
      i++;
      const parts = [];
      let buf = "", d = 0, p = 0;
      for (const ch of inner) {
        if (ch === "[") d++; else if (ch === "]") d--;
        if (ch === "(") p++; else if (ch === ")") p--;
        if (ch === "," && d === 0 && p === 0) { parts.push(buf); buf = ""; }
        else buf += ch;
      }
      if (buf.trim()) parts.push(buf);
      nodes.push({ type: "branch", branches: parts.map(parseSeq) });
    } else {
      const m = str.slice(i).match(/^([A-Z0-9_]+)\(([^)]*)\)/);
      if (!m) break;
      nodes.push({ type: "inst", op: m[1], args: m[2].split(",").map(s => s.trim()) });
      i += m[0].length;
    }
  }
  return nodes;
}

const PARSED = RUNGS.map(r => ({ ...r, ast: parseSeq(r.text) }));

function evalSeq(nodes, pIn, writeState) {
  let p = pIn;
  for (const n of nodes) {
    if (n.type === "branch") {
      let anyOut = false;
      for (const br of n.branches) {
        if (evalSeq(br, p, writeState)) anyOut = true;
      }
      p = anyOut;
    } else {
      const { op, args } = n;
      const key = op + "(" + args.join(",") + ")";
      if (op === "XIC") p = p && !!tags[args[0]];
      else if (op === "XIO") p = p && !tags[args[0]];
      else if (op === "GRT" || op === "LES" || op === "EQU") p = p && !!tags[key];
      else if (op === "TON") { /* passes rung-in power to next element */ }
      else if (op === "OTE") { if (writeState) tags[args[0]] = p; }
      else if (op === "OTL") { if (writeState && p) tags[args[0]] = true; }
      else if (op === "OTU") { if (writeState && p) tags[args[0]] = false; }
    }
  }
  return p;
}

function runPlcScan() {
  for (let pass = 0; pass < 2; pass++) {
    for (const r of PARSED) evalSeq(r.ast, true, true);
  }
}

function esc(s) {
  return String(s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
}

function toggleKey(k) {
  if (!simMode) return;
  tags[k] = !tags[k];
  render();
}

function toggleSim() {
  simMode = !simMode;
  const b = document.getElementById("simBtn");
  b.textContent = simMode ? "⚡ Live Simulation: ON" : "⚡ Live Simulation: OFF";
  b.className = "btn " + (simMode ? "btn-on" : "btn-off");
  render();
}

function resetTags() {
  for (const k of Object.keys(tags)) delete tags[k];
  render();
}

function renderSeq(nodes, pIn) {
  let html = "";
  let p = pIn;
  for (const n of nodes) {
    if (n.type === "branch") {
      let anyOut = false;
      const rows = n.branches.map(br => {
        const res = renderSeq(br, p);
        if (res.out) anyOut = true;
        return `<div class="brow"><div class="wire ${simMode && p ? 'hot' : ''}"></div>${res.html}<div class="wire grow ${simMode && res.out ? 'hot' : ''}"></div></div>`;
      }).join("");
      const hi = simMode && p ? "hi" : "";
      const ho = simMode && anyOut ? "ho" : "";
      html += `<div class="bgrp ${hi} ${ho}">${rows}</div><div class="wire ${simMode && anyOut ? 'hot' : ''}"></div>`;
      p = anyOut;
    } else {
      const { op, args } = n;
      const key = op + "(" + args.join(",") + ")";
      if (op === "XIC" || op === "XIO") {
        const isTrue = op === "XIC" ? !!tags[args[0]] : !tags[args[0]];
        const pOut = p && isTrue;
        const hot = simMode && p && isTrue;
        const sym = op === "XIC" ? "—| |—" : "—|/|—";
        const bitVal = tags[args[0]] ? "1" : "0";
        html += `<div class="el click" onclick="toggleKey('${esc(args[0])}')">
          <div class="tag">${esc(args[0])}</div>
          <div class="sym ${hot ? 'hot' : ''}">${sym}</div>
          <div class="sub ${tags[args[0]] ? 'on' : ''}">${op} (${bitVal})</div>
        </div><div class="wire ${simMode && pOut ? 'hot' : ''}"></div>`;
        p = pOut;
      } else if (op === "OTE" || op === "OTL" || op === "OTU") {
        const sym = op === "OTE" ? "—( )—" : (op === "OTL" ? "—(L)—" : "—(U)—");
        const on = !!tags[args[0]];
        const hot = simMode && (op === "OTE" ? p : on);
        html += `<div class="wire grow ${simMode && p ? 'hot' : ''}"></div>
        <div class="el">
          <div class="tag">${esc(args[0])}</div>
          <div class="sym ${hot ? 'hot' : ''}">${sym}</div>
          <div class="sub ${on ? 'on' : ''}">${op} (${on ? 'ON' : 'OFF'})</div>
        </div><div class="wire ${simMode && p ? 'hot' : ''}"></div>`;
      } else if (op === "TON") {
        const dnKey = args[0] + ".DN";
        const dn = !!tags[dnKey];
        const hot = simMode && p;
        html += `<div class="el click" onclick="toggleKey('${esc(dnKey)}')">
          <div class="box ${hot ? 'hot' : ''}">
            <div class="btitle">TON (Timer)</div>
            <div class="binfo">
              <div><b>Tag:</b> ${esc(args[0])}</div>
              <div><b>Preset:</b> ${esc(args[1])} ms</div>
              <div><b>.DN:</b> ${dn ? '1 (DONE)' : '0 (Click)'}</div>
            </div>
          </div>
        </div><div class="wire ${simMode && p ? 'hot' : ''}"></div>`;
      } else if (op === "GRT" || op === "LES" || op === "EQU") {
        const isTrue = !!tags[key];
        const pOut = p && isTrue;
        const hot = simMode && pOut;
        const label = op === "GRT" ? "GRT (&gt;)" : (op === "LES" ? "LES (&lt;)" : "EQU (=)");
        html += `<div class="el click" onclick="toggleKey('${esc(key)}')">
          <div class="box ${hot ? 'hot' : ''}">
            <div class="btitle">${label}</div>
            <div class="binfo">
              <div><b>Src A:</b> ${esc(args[0])}</div>
              <div><b>Src B:</b> ${esc(args[1])}</div>
              <div><b>State:</b> ${isTrue ? 'TRUE' : 'FALSE (Click)'}</div>
            </div>
          </div>
        </div><div class="wire ${simMode && pOut ? 'hot' : ''}"></div>`;
        p = pOut;
      } else if (op === "MOV") {
        const hot = simMode && p;
        html += `<div class="wire grow ${simMode && p ? 'hot' : ''}"></div>
        <div class="el">
          <div class="box ${hot ? 'hot' : ''}">
            <div class="btitle">MOV</div>
            <div class="binfo">
              <div><b>Source:</b> ${esc(args[0])}</div>
              <div><b>Dest:</b> ${esc(args[1])}</div>
            </div>
          </div>
        </div><div class="wire ${simMode && p ? 'hot' : ''}"></div>`;
      }
    }
  }
  return { html, out: p };
}

function render() {
  if (simMode) runPlcScan();
  const q = document.getElementById("q").value.trim().toLowerCase();
  const list = PARSED.filter(r =>
    !q || r.comment.toLowerCase().includes(q) || r.text.toLowerCase().includes(q)
  );
  const app = document.getElementById("app");
  if (!list.length) {
    app.innerHTML = "<p style='color:#94a3b8'>No matching rungs found.</p>";
    return;
  }
  app.innerHTML = list.map(r => {
    const res = renderSeq(r.ast, true);
    return `<div class="card">
      <div class="head">
        <span class="rnum">RUNG ${r.number}</span>
        <span>${esc(r.comment)}</span>
      </div>
      <div class="rbody">
        <div class="rail-l"></div>
        <div class="track">
          <div class="wire ${simMode ? 'hot' : ''}"></div>
          ${res.html}
          <div class="wire grow ${simMode && res.out ? 'hot' : ''}"></div>
        </div>
        <div class="rail-r ${simMode && res.out ? 'hot' : ''}"></div>
      </div>
    </div>`;
  }).join("");
}

render();
</script>
</body>
</html>"""
    return template.replace("__RUNGS__", safe_json).replace("__PROJ__", safe_proj)