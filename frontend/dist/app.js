const TCS_COLORS = [
  "#2563EB", "#0891B2", "#0D9488", "#059669", "#65A30D",
  "#D97706", "#EA580C", "#DC2626", "#7C3AED", "#DB2777",
];

function tcsColor(id) {
  let h = 0;
  for (let i = 0; i < id.length; i++) h = (h * 31 + id.charCodeAt(i)) % TCS_COLORS.length;
  return TCS_COLORS[h];
}

function fmtCh(m) {
  if (m === null || m === undefined) return "N/A";
  const km = Math.floor(m / 1000);
  const rem = Math.round(m % 1000);
  return `${km}+${String(rem).padStart(3, "0")}`;
}

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

const state = {
  bundle: null,
  tab: "observations",
  selectedObsId: null,
  sev: "All",
  suite: "All",
  dag: "All",
  status: "All",
  search: "",
  chRange: null,       // [from_m, to_m]
  sliderPosM: null,    // integer meters when user slides
};

async function loadAudit() {
  const res = await fetch("/api/audit");
  state.bundle = await res.json();
  if (state.bundle.observations.length && !state.selectedObsId) {
    state.selectedObsId = state.bundle.observations[0].obs_id;
  }
  const cs = state.bundle.corridor_strip || {};
  const slider = document.getElementById("ch-slider");
  if (slider && cs.start_m && cs.end_m) {
    slider.min = cs.start_m;
    slider.max = cs.end_m;
    slider.value = cs.start_m;
  }
  renderAll();
}

function getFilteredObs() {
  const obs = state.bundle?.observations || [];
  return obs.filter((o) => {
    if (state.sev !== "All" && o.severity !== state.sev) return false;
    if (state.suite !== "All" && o.suite !== state.suite) return false;
    if (state.dag !== "All" && o.dag_node !== state.dag) return false;
    const rev = o.review?.status || "Pending";
    if (state.status !== "All" && rev !== state.status) return false;
    if (state.chRange) {
      if (o.chainage_start_m == null) return false;
      const oe = o.chainage_end_m ?? o.chainage_start_m;
      if (oe < state.chRange[0] || o.chainage_start_m > state.chRange[1]) return false;
    }
    if (state.search.trim()) {
      const q = state.search.toLowerCase();
      const hay = `${o.obs_id} ${o.title} ${o.description} ${o.discipline} ${o.rule_ref} ${o.chainage_label}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

function mapGeomFlagToObsId(type) {
  if (type === "H_ABS") return "IRC-01";
  if (type === "H_DES") return "IRC-02";
  if (type === "V_SSD" || type === "V_HSD") return "IRC-03";
  if (type === "V_ISD") return "IRC-04";
  return "IRC-05";
}

function renderEvidenceBox(label, prov) {
  if (!prov) {
    return `<div class="ev-box" style="background:#FAFAFA;color:#9CA3AF;font-size:12px;">No secondary cross-check source.</div>`;
  }
  const loc = Object.entries(prov.location || {})
    .filter(([, v]) => v !== null && v !== undefined && v !== "")
    .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : v}`)
    .join(" · ");

  let tableHtml = "";
  if (prov.table_preview && prov.table_preview.length) {
    const hdrs = prov.table_preview[0].map((h) => `<th>${esc(h)}</th>`).join("");
    const rows = prov.table_preview
      .slice(1, 7)
      .map((r) => `<tr>${r.map((c) => `<td style="font-family:monospace">${esc(c)}</td>`).join("")}</tr>`)
      .join("");
    tableHtml = `<div class="table-wrap"><table><thead><tr>${hdrs}</tr></thead><tbody>${rows}</tbody></table></div>`;
  }

  let imgHtml = "";
  if (prov.evidence_img) {
    imgHtml = `
      <div class="ev-img-wrap">
        <img class="ev-img" src="/${esc(prov.evidence_img)}" data-zoom-src="/${esc(prov.evidence_img)}" data-zoom-title="${esc(prov.file_name)}" />
        <button class="zoom-btn" data-zoom-src="/${esc(prov.evidence_img)}" data-zoom-title="${esc(prov.file_name)}">🔍 Enlarge</button>
      </div>`;
  }

  return `
    <div class="ev-box">
      <div class="ev-head">
        <span class="ev-lbl">${esc(label)}</span>
        <span class="ev-type">${esc((prov.doc_type || "").toUpperCase())}</span>
      </div>
      <div class="ev-file">${esc(prov.file_name)}</div>
      <div class="ev-loc">${esc(loc)}</div>
      ${tableHtml}
      ${imgHtml}
      ${
        prov.raw_text
          ? `<details class="raw-toggle"><summary>Extracted text snippet</summary><div class="ev-raw">${esc(prov.raw_text)}</div></details>`
          : ""
      }
    </div>`;
}

function updateCorridorReadout() {
  const b = state.bundle;
  if (!b) return;
  const badge = document.getElementById("slider-badge");
  const btnCh = document.getElementById("btn-clear-ch");

  if (state.sliderPosM !== null) {
    const pos = state.sliderPosM;
    const seg = (b.corridor_strip.tcs_segments || []).find((s) => pos >= s.from_m && pos <= s.to_m);
    const tcsLabel = seg ? seg.tcs_id : "—";
    badge.textContent = `Ch. ${fmtCh(pos)} · ${tcsLabel} (±1 km window)`;
    btnCh.classList.remove("hidden");
  } else if (state.chRange) {
    badge.textContent = `Range ${fmtCh(state.chRange[0])}–${fmtCh(state.chRange[1])}`;
    btnCh.classList.remove("hidden");
  } else {
    badge.textContent = `Full Corridor (${b.project.length_km} km)`;
    btnCh.classList.add("hidden");
  }
}

function renderAll() {
  const b = state.bundle;
  if (!b) return;
  const { project, summary, dag_nodes, corridor_strip, matrices } = b;

  document.getElementById("project-title").textContent = project.name;
  document.getElementById("project-sub").textContent =
    `Ch. ${project.design_chainage} (${project.length_km} km) · ${project.mode} · ₹${project.total_project_cost_cr} Cr · ${summary.cad_sheets_parsed} CAD Sheets · ${summary.curves_checked} Curves`;

  const confCount = b.observations.filter((o) => o.review?.status === "Confirmed").length;
  const btnConf = document.getElementById("btn-export-confirmed");
  if (confCount > 0) {
    btnConf.textContent = `✓ Confirmed (${confCount})`;
    btnConf.classList.remove("hidden");
  } else {
    btnConf.classList.add("hidden");
  }

  // Compact Header KPI Filter Chips
  const chipDefs = [
    { label: "Critical", val: summary.by_severity.Critical },
    { label: "Major", val: summary.by_severity.Major },
    { label: "Minor", val: summary.by_severity.Minor },
    { label: "Advisory", val: summary.by_severity.Advisory },
  ];
  document.getElementById("kpi-pills").innerHTML = chipDefs
    .map(
      (k) => `<button class="kpi-chip ${k.label} ${state.sev === k.label ? "active" : ""}" data-sev="${k.label}">
        <span>${k.val}</span><span>${k.label}</span>
      </button>`
    )
    .join("");

  // Slim DAG Stepper
  document.getElementById("btn-clear-dag").classList.toggle("hidden", state.dag === "All");
  document.getElementById("dag-grid").innerHTML = dag_nodes
    .map(
      (n) => `
      <button class="dag-pill ${n.status} ${state.dag === n.id ? "active" : ""}" data-dag="${n.id}" title="${esc(n.docs.join(", "))}">
        <div class="dag-pill-top">
          <span>${esc(n.id)}</span>
          <span class="dag-pill-cnt">${esc(n.status)} (${n.direct_count})</span>
        </div>
        <div class="dag-pill-name">${esc(n.label)}</div>
      </button>`
    )
    .join("");

  // Corridor Strip
  const startM = corridor_strip.start_m || 116670;
  const endM = corridor_strip.end_m || 172900;
  const span = Math.max(1, endM - startM);
  updateCorridorReadout();

  document.getElementById("tcs-strip").innerHTML = corridor_strip.tcs_segments
    .map((s) => {
      const pct = Math.max(0.25, ((s.length_m || 0) / span) * 100);
      return `<button class="tcs-seg" data-from="${s.from_m}" data-to="${s.to_m}"
        style="width:${pct}%;background:${tcsColor(s.tcs_id)}"
        title="${esc(s.tcs_id)}: Ch. ${esc(s.from_raw)}–${esc(s.to_raw)} (${s.length_m} m)"></button>`;
    })
    .join("");

  const geomDots = (corridor_strip.geometry_flags || [])
    .slice(0, 80)
    .map((g) => {
      const left = Math.min(99, Math.max(0.5, ((g.chainage_m - startM) / span) * 100));
      const targetObs = mapGeomFlagToObsId(g.type);
      return `<button class="geom-dot" data-geom-obs="${targetObs}" data-geom-ch="${g.chainage_m}"
        style="left:${left}%" title="Click to inspect ${targetObs} @ Ch. ${fmtCh(g.chainage_m)}: ${esc(g.detail)}"></button>`;
    })
    .join("");

  const obsPins = b.observations
    .filter((o) => o.chainage_start_m && (o.chainage_end_m == null || o.chainage_end_m - o.chainage_start_m < 25000))
    .map((o) => {
      const left = Math.min(98.5, Math.max(1, ((o.chainage_start_m - startM) / span) * 100));
      return `<button class="obs-pin ${o.severity}" data-pin-obs="${esc(o.obs_id)}" style="left:${left}%"
        title="${esc(o.obs_id)} @ ${esc(o.chainage_label)}: ${esc(o.title)}"></button>`;
    })
    .join("");
  document.getElementById("pin-strip").innerHTML = geomDots + obsPins;

  // Filtered Observations
  const filtered = getFilteredObs();
  document.getElementById("tab-obs-count").textContent = `(${filtered.length})`;
  document.getElementById("tab-cad-count").textContent = `(${matrices.tcs.cad_sheets.length})`;

  let selected = filtered.find((o) => o.obs_id === state.selectedObsId) || filtered[0] || null;
  if (selected) state.selectedObsId = selected.obs_id;

  document.getElementById("obs-list").innerHTML = filtered.length
    ? filtered
        .map((o) => {
          const rev = o.review?.status || "Pending";
          const isSel = selected && selected.obs_id === o.obs_id;
          const revIcon = rev === "Confirmed" ? "✓ Confirmed" : rev === "Dismissed" ? "✕ Dismissed" : "";
          return `
            <button class="obs-card ${o.severity} ${isSel ? "selected" : ""}" data-obs="${esc(o.obs_id)}">
              <div class="obs-card-top">
                <div class="badges-left">
                  <span class="sev-badge ${o.severity}">${esc(o.severity)}</span>
                  <span class="mono-tag">${esc(o.obs_id)}</span>
                  <span class="node-tag">${esc(o.chainage_label)}</span>
                </div>
                ${revIcon ? `<span class="rev-dot ${rev}">${revIcon}</span>` : `<span class="node-tag">${esc(o.dag_node)}</span>`}
              </div>
              <div class="obs-title">${esc(o.title)}</div>
            </button>`;
        })
        .join("")
    : `<div class="panel" style="text-align:center;color:#6B7280;font-size:13px">No findings in this chainage window. Click "Show All" to reset.</div>`;

  // Detail Inspector
  const detailEl = document.getElementById("obs-detail");
  if (!selected) {
    detailEl.innerHTML = `<div style="text-align:center;padding:40px;color:#6B7280">Select a finding on the left to inspect evidence.</div>`;
  } else {
    const rev = selected.review || { status: "Pending", remark: "" };
    detailEl.innerHTML = `
      <div class="detail-head">
        <div class="badges-left">
          <span class="sev-badge ${selected.severity}">${esc(selected.severity)}</span>
          <span class="mono-tag">${esc(selected.obs_id)}</span>
          <span class="node-tag">${esc(selected.discipline)}</span>
          <span class="node-tag">Ch. ${esc(selected.chainage_label)}</span>
          ${
            selected.impact_nodes?.length
              ? `<span class="node-tag" style="background:rgba(245,158,11,0.12);color:#B45309">Impacts: ${esc(selected.impact_nodes.join(", "))}</span>`
              : ""
          }
        </div>
        <h2 class="detail-title">${esc(selected.title)}</h2>
        <p class="detail-desc">${esc(selected.description)}</p>
      </div>

      <div class="rule-action-bar">
        <div class="mini-callout">
          <div class="mini-lbl">Code / Schedule Reference</div>
          <div><strong>${esc(selected.rule_ref)}</strong></div>
        </div>
        <div class="mini-callout action">
          <div class="mini-lbl">Recommended Compliance Action</div>
          <div>${esc(selected.suggested_action)}</div>
        </div>
      </div>

      <div class="two-col">
        ${renderEvidenceBox("Source A (Primary Evidence)", selected.source_a)}
        ${renderEvidenceBox("Source B (Cross-Check Reference)", selected.source_b)}
      </div>

      <div class="triage-bar">
        <button id="btn-confirm" class="btn-triage confirm ${rev.status === "Confirmed" ? "active" : ""}">✓ Confirm</button>
        <button id="btn-dismiss" class="btn-triage dismiss ${rev.status === "Dismissed" ? "active" : ""}">✕ Dismiss</button>
        <input id="remark-input" type="text" value="${esc(rev.remark || "")}" placeholder="Officer remark for PATSC memo..." />
        <button id="btn-save-remark" class="btn btn-dark">Save</button>
      </div>
    `;

    document.getElementById("btn-confirm").onclick = () => saveReview(selected.obs_id, "Confirmed", document.getElementById("remark-input").value);
    document.getElementById("btn-dismiss").onclick = () => saveReview(selected.obs_id, "Dismissed", document.getElementById("remark-input").value);
    document.getElementById("btn-save-remark").onclick = () =>
      saveReview(selected.obs_id, rev.status === "Dismissed" ? "Dismissed" : "Confirmed", document.getElementById("remark-input").value);
  }

  // Tab 2: Matrices
  document.getElementById("view-matrices").innerHTML = `
    <div class="main-stack" style="padding:0">
      <div class="panel">
        <h3 style="margin:0 0 2px;font-size:14px">1. Structure Count Reconciliation</h3>
        <p class="hint" style="margin:0 0 8px">Schedule B §7.7 vs PATSC PPT (Slides 15–16) vs Cost Estimate live BOQ tabs</p>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Structure Type</th><th>Schedule B (§7.7)</th><th>PATSC PPT</th><th>Cost Estimate (Live BOQ)</th><th>Status</th></tr></thead>
            <tbody>
              ${matrices.structures.rows
                .map(
                  (r) => `<tr class="${r.status === "Mismatch" ? "row-mismatch" : ""}">
                    <td><strong>${esc(r.structure_type)}</strong></td>
                    <td style="font-family:monospace">${esc(r.schedule_b ?? "-")}</td>
                    <td style="font-family:monospace">${esc(r.patsc_ppt ?? "-")}</td>
                    <td style="font-family:monospace">${esc(r.cost_estimate ?? "-")}</td>
                    <td><span class="status-chip ${r.status}">${esc(r.status)}</span></td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </div>

      <div class="panel">
        <h3 style="margin:0 0 2px;font-size:14px">2. Cost, Land &amp; Forest Area Reconciliation</h3>
        <p class="hint" style="margin:0 0 8px">Cost Estimate R4 (.xlsx) vs PATSC PPT (.pptx) vs Draft DPR Main Report (.pdf)</p>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Metric</th><th>Cost Estimate R4</th><th>PATSC PPT</th><th>Draft DPR</th><th>Status</th></tr></thead>
            <tbody>
              ${matrices.cost_land.rows
                .map(
                  (r) => `<tr class="${r.status === "Mismatch" ? "row-mismatch" : ""}">
                    <td><strong>${esc(r.metric)}</strong></td>
                    <td style="font-family:monospace">${esc(r.cost_estimate ?? "-")}</td>
                    <td style="font-family:monospace">${esc(r.patsc_ppt ?? "-")}</td>
                    <td style="font-family:monospace">${esc(r.draft_dpr ?? "-")}</td>
                    <td><span class="status-chip ${r.status}">${esc(r.status)}</span></td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </div>

      <div class="panel">
        <h3 style="margin:0 0 2px;font-size:14px">3. TCS Corridor Length Reconciliation</h3>
        <p class="hint" style="margin:0 0 8px">TCS Schedule PDF (${matrices.tcs.total_pdf_m.toLocaleString()} m) vs Cost Estimate Lane Configuration (${matrices.tcs.total_cost_lane_cfg_m.toLocaleString()} m)</p>
        <div class="table-wrap">
          <table>
            <thead><tr><th>TCS Type</th><th>TCS Schedule PDF (m)</th><th>Cost Estimate Lane Config (m)</th><th>Diff (m)</th><th>Status</th></tr></thead>
            <tbody>
              ${matrices.tcs.rows
                .map(
                  (r) => `<tr class="${r.status === "Mismatch" ? "row-mismatch" : ""}">
                    <td style="font-family:monospace;font-weight:700">${esc(r.tcs_id)}</td>
                    <td style="font-family:monospace">${r.tcs_schedule_pdf_m.toLocaleString()}</td>
                    <td style="font-family:monospace">${r.cost_lane_cfg_m.toLocaleString()}</td>
                    <td style="font-family:monospace">${r.diff_m}</td>
                    <td><span class="status-chip ${r.status}">${esc(r.status)}</span></td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </div>
    </div>`;

  // Tab 3: CAD Gallery
  document.getElementById("view-cad").innerHTML = `
    <div class="cad-grid">
      ${matrices.tcs.cad_sheets
        .map(
          (c) => `
          <div class="cad-card">
            <div>
              <div style="display:flex;justify-content:space-between;align-items:center">
                <span style="font-family:monospace;font-weight:800;color:#2563EB">${esc(c.tcs_id)}</span>
                <span class="node-tag">p.${c.page} · ${(c.vector_paths || 0).toLocaleString()} paths</span>
              </div>
              <div style="font-size:11.5px;font-weight:600;margin-top:4px;color:#374151">${esc(c.title_desc || "Typical Cross Section")}</div>
              <div class="cad-chips">
                ${(c.dimensions_mm || []).map((d) => `<span class="chip-mm">${d}mm</span>`).join("")}
                ${Object.entries(c.layers || {})
                  .map(([k, v]) => `<span class="chip-layer">${esc(k.replace("_mm", ""))}:${v}mm</span>`)
                  .join("")}
              </div>
            </div>
            ${
              c.evidence_img
                ? `<div class="ev-img-wrap" style="margin-top:8px">
                    <img class="ev-img" style="height:170px" src="/${esc(c.evidence_img)}" data-zoom-src="/${esc(c.evidence_img)}" data-zoom-title="${esc(c.tcs_id)} (Page ${c.page})" />
                    <button class="zoom-btn" data-zoom-src="/${esc(c.evidence_img)}" data-zoom-title="${esc(c.tcs_id)} (Page ${c.page})">🔍</button>
                  </div>`
                : ""
            }
          </div>`
        )
        .join("")}
    </div>`;

  // Tabs visibility
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === state.tab));
  document.getElementById("obs-filters").classList.toggle("hidden", state.tab !== "observations");
  document.getElementById("view-observations").classList.toggle("hidden", state.tab !== "observations");
  document.getElementById("view-matrices").classList.toggle("hidden", state.tab !== "matrices");
  document.getElementById("view-cad").classList.toggle("hidden", state.tab !== "cad");

  attachDynamicHandlers();
}

async function saveReview(obsId, status, remark) {
  const res = await fetch(`/api/review/${encodeURIComponent(obsId)}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status, remark }),
  });
  const data = await res.json();
  state.bundle.observations = state.bundle.observations.map((o) => (o.obs_id === obsId ? { ...o, review: data.review } : o));
  renderAll();
}

function attachDynamicHandlers() {
  document.querySelectorAll("[data-sev]").forEach((el) => {
    el.onclick = () => {
      state.tab = "observations";
      state.sev = state.sev === el.dataset.sev ? "All" : el.dataset.sev;
      document.getElementById("f-sev").value = state.sev;
      renderAll();
    };
  });
  document.querySelectorAll("[data-dag]").forEach((el) => {
    el.onclick = () => {
      state.tab = "observations";
      state.dag = state.dag === el.dataset.dag ? "All" : el.dataset.dag;
      renderAll();
    };
  });
  document.querySelectorAll("[data-obs]").forEach((el) => {
    el.onclick = () => {
      state.selectedObsId = el.dataset.obs;
      renderAll();
    };
  });
  document.querySelectorAll("[data-pin-obs]").forEach((el) => {
    el.onclick = () => {
      state.tab = "observations";
      state.chRange = null;
      state.sliderPosM = null;
      state.selectedObsId = el.dataset.pinObs;
      renderAll();
    };
  });
  document.querySelectorAll("[data-geom-obs]").forEach((el) => {
    el.onclick = () => {
      state.tab = "observations";
      state.chRange = null;
      state.sliderPosM = null;
      state.selectedObsId = el.dataset.geomObs;
      renderAll();
    };
  });
  document.querySelectorAll(".tcs-seg").forEach((el) => {
    el.onclick = () => {
      state.tab = "observations";
      state.sliderPosM = null;
      state.chRange = [Number(el.dataset.from), Number(el.dataset.to)];
      renderAll();
    };
  });
  document.querySelectorAll("[data-zoom-src]").forEach((el) => {
    el.onclick = () => {
      document.getElementById("zoom-img").src = el.dataset.zoomSrc;
      document.getElementById("zoom-title").textContent = el.dataset.zoomTitle;
      document.getElementById("zoom-modal").classList.remove("hidden");
    };
  });
}

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".tab").forEach((t) => {
    t.onclick = () => {
      state.tab = t.dataset.tab;
      renderAll();
    };
  });
  document.getElementById("f-sev").onchange = (e) => { state.sev = e.target.value; renderAll(); };
  document.getElementById("f-suite").onchange = (e) => { state.suite = e.target.value; renderAll(); };
  document.getElementById("f-status").onchange = (e) => { state.status = e.target.value; renderAll(); };
  document.getElementById("f-search").oninput = (e) => { state.search = e.target.value; renderAll(); };
  document.getElementById("btn-clear-dag").onclick = () => { state.dag = "All"; renderAll(); };
  document.getElementById("btn-clear-ch").onclick = () => {
    state.chRange = null;
    state.sliderPosM = null;
    renderAll();
  };

  const slider = document.getElementById("ch-slider");
  slider.oninput = (e) => {
    const pos = Number(e.target.value);
    state.tab = "observations";
    state.sliderPosM = pos;
    state.chRange = [pos - 1000, pos + 1000];
    renderAll();
  };

  document.getElementById("zoom-close").onclick = () => document.getElementById("zoom-modal").classList.add("hidden");
  document.getElementById("zoom-modal").onclick = (e) => {
    if (e.target.id === "zoom-modal") document.getElementById("zoom-modal").classList.add("hidden");
  };
  loadAudit();
});
