"use strict";
const byId = id => document.getElementById(id);
const version = byId("version"), scenario = byId("scenario");
let allScenarios = [], epoch = 0, detailEpoch = 0;
async function request(url) {
  const res = await fetch(url, {cache:"no-store"});
  if (!res.ok) throw new Error("Request failed: " + res.status);
  return res.json();
}
function element(tag, value, className = "") {
  const node = document.createElement(tag);
  node.textContent = value;
  node.className = className;
  return node;
}
function error(message) {
  byId("error").textContent = message;
  byId("error").hidden = !message;
}
function scenarioOptions() {
  scenario.replaceChildren(new Option("No simulation", ""));
  for (const item of allScenarios.filter(x => x.base === version.value)) {
    scenario.append(new Option(item.description, item.id));
  }
}
async function loadMatrix() {
  const requestEpoch = ++epoch;
  ++detailEpoch;
  byId("detail").hidden = true;
  byId("rows").replaceChildren();
  byId("summary").textContent = "Loading validated archive…";
  error("");
  try {
    const base = version.value;
    const query = scenario.value ? "?scenario=" + encodeURIComponent(scenario.value) : "";
    const data = await request("/api/fixtures/" + encodeURIComponent(base) + "/matrix" + query);
    if (requestEpoch !== epoch) return;
    const stale = data.rows.filter(row => row.stale).length;
    const counts = data.rows.reduce((acc,row) => { acc[row.observed_status] = (acc[row.observed_status] || 0) + 1; return acc; },{});
    byId("summary").textContent = data.candidate + " · " + data.rows.length + " requirements · " +
      Object.entries(counts).map(([k,v]) => v + " " + k.toLowerCase()).join(" · ") +
      (data.simulation ? " · " + stale + " stale in simulation" : " · no simulated changes");
    for (const row of data.rows) {
      const tr = document.createElement("tr");
      tr.append(element("td", row.requirement_id + " — " + row.requirement),
                element("td", row.observed_status, "status " + row.observed_status.toLowerCase()),
                element("td", data.simulation ? (row.stale ? "STALE · UNKNOWN" : row.simulated_status + " (retained)") : "NOT A LIVE CHECK",
                  "status " + (row.stale ? "stale" : "")));
      const cell = document.createElement("td"), button = element("button", row.observation_count + " observations");
      button.type = "button";
      button.addEventListener("click", () => loadReceipt(base, row.requirement_id));
      cell.append(button); tr.append(cell); byId("rows").append(tr);
    }
  } catch (e) {
    if (requestEpoch === epoch) { byId("summary").textContent = "Archive unavailable"; error(e.message); }
  }
}
async function loadReceipt(base, id) {
  const attempt = ++detailEpoch;
  byId("detail").hidden = true;
  try {
    const receipt = await request("/api/fixtures/" + encodeURIComponent(base) + "/receipts/" + encodeURIComponent(id));
    if (attempt !== detailEpoch) return;
    const row = receipt.row;
    byId("receipt-summary").textContent = row.requirement_id + ": " + row.observed_status + " — " + row.reason;
    byId("observation-list").replaceChildren();
    for (const o of receipt.observations) {
      byId("observation-list").append(element("li", o.step + " · " + o.method + " " + o.path +
        " · status " + o.status + (o.received_hmac_valid !== null ? " · HMAC valid: " + o.received_hmac_valid : "")));
    }
    if (!receipt.observations.length) byId("observation-list").append(element("li", "No executed observations."));
    byId("citation-list").replaceChildren();
    for (const c of row.citations) {
      const li = document.createElement("li");
      // Use text for all provenance; a future URL adapter can allowlist clickable origins.
      li.textContent = c.section + " · " + c.url + " · SHA-256 " + c.source_sha256;
      byId("citation-list").append(li);
    }
    if (!row.citations.length) byId("citation-list").append(element("li", "No source citation in this archived proof."));
    byId("receipt-hash").textContent = "Receipt SHA-256: " + row.receipt_sha256 + " · archived at " + row.observed_at;
    byId("detail").hidden = false;
    byId("detail").focus();
  } catch (e) { if (attempt === detailEpoch) error(e.message); }
}
version.addEventListener("change", () => { scenarioOptions(); loadMatrix(); });
scenario.addEventListener("change", loadMatrix);
(async () => {
  try { allScenarios = await request("/api/scenarios"); scenarioOptions(); await loadMatrix(); }
  catch (e) { error(e.message); }
})();
