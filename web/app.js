(() => {
  "use strict";

  const byId = (id) => document.getElementById(id);
  const svgNS = "http://www.w3.org/2000/svg";
  let dashboard = null;
  let latestAssignments = [];
  let latestComparison = null;
  let latestPlanRequest = null;
  let latestComparisonRequest = null;
  let toastTimer = null;

  function element(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = String(text);
    return node;
  }

  function svgElement(tag, attributes, text) {
    const node = document.createElementNS(svgNS, tag);
    Object.entries(attributes || {}).forEach(([key, value]) => node.setAttribute(key, String(value)));
    if (text !== undefined) node.textContent = String(text);
    return node;
  }

  let csrfToken = null;
  let authRequired = false;
  let dashboardInitialized = false;

  async function api(path, options = {}) {
    const method = String(options.method || "GET").toUpperCase();
    const headers = {};
    if (options.body !== undefined) headers["Content-Type"] = "application/json";
    if (method === "POST" && csrfToken) headers["X-DRIVE-CSRF"] = csrfToken;
    const response = await fetch(path, {
      method,
      headers,
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
      cache: "no-store",
      credentials: "same-origin",
    });
    const body = await response.json().catch(() => ({}));
    if (response.status === 401 && authRequired && !path.startsWith("/api/auth/")) {
      lockDashboard("Your session expired. Sign in again to continue.");
    }
    if (!response.ok) {
      const error = new Error(body.error || ("Request failed (" + response.status + ")."));
      error.status = response.status;
      throw error;
    }
    return body;
  }

  function lockDashboard(message) {
    byId("app-shell").classList.add("hidden");
    byId("auth-gate").classList.remove("hidden");
    byId("auth-status").textContent = message;
    csrfToken = null;
    fetch("/api/auth/session", { cache: "no-store", credentials: "same-origin" })
      .then((response) => response.json())
      .then((state) => {
        if (state.auth_required) csrfToken = state.login_token || null;
      })
      .catch(() => {});
  }

  function revealDashboard(username, role, requiresLogin) {
    byId("auth-gate").classList.add("hidden");
    byId("app-shell").classList.remove("hidden");
    byId("user-display").textContent = username;
    byId("user-role").textContent = role === "administrator" ? "Authenticated administrator" : "Loopback session";
    byId("logout-button").classList.toggle("hidden", !requiresLogin);
    byId("auth-status").textContent = "Sign in with your configured administrator account.";
  }

  async function refreshAuthenticationState() {
    const response = await fetch("/api/auth/session", {
      cache: "no-store",
      credentials: "same-origin",
    });
    const state = await response.json();
    authRequired = Boolean(state.auth_required);
    if (!authRequired) {
      csrfToken = null;
      revealDashboard(state.username || "Local operator", state.role || "local", false);
      return true;
    }
    if (state.authenticated) {
      csrfToken = state.csrf_token;
      revealDashboard(state.username, state.role, true);
      return true;
    }
    csrfToken = state.login_token;
    byId("app-shell").classList.add("hidden");
    byId("auth-gate").classList.remove("hidden");
    byId("auth-status").textContent = "Sign in with your configured administrator account.";
    return false;
  }

  async function submitLogin(event) {
    event.preventDefault();
    const button = byId("auth-submit");
    const status = byId("auth-status");
    button.disabled = true;
    status.textContent = "Verifying administrator credentials...";
    try {
      const username = byId("auth-username").value.trim();
      const password = byId("auth-password").value;
      const result = await api("/api/auth/login", {
        method: "POST",
        body: { username, password },
      });
      byId("auth-password").value = "";
      csrfToken = result.csrf_token;
      revealDashboard(result.username, result.role, true);
      initializeDashboard();
    } catch (error) {
      status.textContent = error.message;
      fetch("/api/auth/session", { cache: "no-store", credentials: "same-origin" })
        .then((response) => response.json())
        .then((state) => { csrfToken = state.login_token || null; })
        .catch(() => {});
    } finally {
      button.disabled = false;
    }
  }

  async function signOut() {
    const button = byId("logout-button");
    button.disabled = true;
    try {
      await api("/api/auth/logout", { method: "POST", body: {} });
      csrfToken = null;
      await refreshAuthenticationState();
      byId("auth-password").value = "";
      byId("auth-password").focus();
    } catch (error) {
      showToast("Sign-out failed: " + error.message);
    } finally {
      button.disabled = false;
    }
  }

  function showToast(message) {
    const toast = byId("toast");
    toast.textContent = message;
    toast.classList.add("show");
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => toast.classList.remove("show"), 3400);
  }

  function formatNumber(value) {
    return new Intl.NumberFormat("en-IN").format(value);
  }

  function renderMetrics(data) {
    const totals = data.totals;
    byId("metric-units").textContent = `${totals.available_units}`;
    byId("metric-units-total").textContent = `of ${totals.total_units} total`;
    byId("metric-calls").textContent = formatNumber(totals.calls_24h);
    byId("metric-queue").textContent = formatNumber(totals.active_calls);
    byId("metric-coverage").replaceChildren(document.createTextNode(String(totals.coverage_index)), element("small", "", "%"));
    byId("map-zone-count").textContent = totals.zones_monitored;
    byId("unit-count-label").textContent = `${totals.total_units} UNITS`;
    byId("last-updated").textContent = `Updated ${new Date().toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}`;
  }

  function renderUnits(units) {
    const list = byId("unit-list");
    list.replaceChildren();
    units.forEach((unit) => {
      const row = element("div", "unit-row");
      row.append(element("div", "unit-badge", unit.callsign.split(" ").map((part) => part[0]).join("")));
      const main = element("div", "unit-row-main");
      main.append(element("strong", "", unit.callsign), element("span", "", `${unit.id} · ${unit.home_zone}`));
      const load = element("progress", "unit-progress");
      load.max = 100;
      load.value = Math.round(unit.shift_load * 100);
      load.setAttribute("aria-label", `Shift load ${Math.round(unit.shift_load * 100)} percent`);
      main.append(load);
      row.append(main);
      row.append(element("span", `unit-state${unit.status === "Standby" ? " standby" : ""}`, unit.status.toUpperCase()));
      list.append(row);
    });
  }

  function renderActivity(events) {
    const list = byId("activity-list");
    list.replaceChildren();
    events.forEach((event) => {
      const row = element("div", "activity-row");
      row.append(element("span", "activity-time", event.time));
      const main = element("div", "activity-main");
      main.append(element("strong", "", event.type), element("span", "", `${event.id} · ${event.zone_id} · ${event.status}`));
      row.append(main, element("span", `activity-tag${event.priority === "Elevated" ? " elevated" : ""}`, event.priority.toUpperCase()));
      list.append(row);
    });
  }

  function renderDemand(zones) {
    const chart = byId("demand-chart");
    chart.replaceChildren();
    const max = Math.max(1, ...zones.map((zone) => zone.calls_24h));
    zones.slice().sort((a, b) => b.calls_24h - a.calls_24h).forEach((zone) => {
      const row = element("div", "bar-row");
      row.append(element("span", "bar-label", zone.name));
      const track = element("progress", "bar-progress");
      track.max = max;
      track.value = zone.calls_24h;
      track.setAttribute("aria-label", `${zone.name}: ${zone.calls_24h} sample calls`);
      row.append(track, element("span", "bar-value", zone.calls_24h));
      chart.append(row);
    });
  }

  function renderTimeBands(analytics) {
    const chart = byId("time-band-chart");
    chart.replaceChildren();
    const max = Math.max(1, ...analytics.periods.map((period) => period.calls));
    analytics.periods.forEach((period) => {
      const row = element("div", "time-row");
      const label = element("div", "time-label");
      label.append(element("strong", "", period.label), element("small", "", period.window));
      const track = element("progress", "time-progress");
      track.max = max;
      track.value = period.calls;
      track.setAttribute("aria-label", `${period.label}: ${period.calls} synthetic calls`);
      row.append(label, track, element("span", "time-value", period.calls));
      chart.append(row);
    });
    byId("time-band-total").textContent = `${formatNumber(analytics.total_calls)} sample calls`;
  }

  function renderMap(zones, units, assignments = []) {
    const zoneLayer = byId("map-zones");
    const unitLayer = byId("map-units");
    const linkLayer = byId("map-connections");
    zoneLayer.replaceChildren();
    unitLayer.replaceChildren();
    linkLayer.replaceChildren();
    const assignedZones = new Set(assignments.map((item) => item.zone_id));
    const maxCalls = Math.max(1, ...zones.map((zone) => zone.calls_24h));

    assignments.forEach((assignment) => {
      const unit = units.find((entry) => entry.id === assignment.unit_id);
      const zone = zones.find((entry) => entry.id === assignment.zone_id);
      if (unit && zone) {
        linkLayer.append(svgElement("line", { x1: unit.x, y1: unit.y, x2: zone.x, y2: zone.y, class: "assignment-link" }));
      }
    });

    zones.forEach((zone) => {
      const radius = 2.5 + (zone.calls_24h / maxCalls) * 3.5;
      const className = zone.calls_24h >= 15 ? "zone-ring" : zone.calls_24h >= 9 ? "zone-ring medium" : "zone-ring low";
      const group = svgElement("g", { "aria-label": `${zone.id}, ${zone.name}, ${zone.calls_24h} synthetic service calls` });
      group.append(svgElement("circle", { cx: zone.x, cy: zone.y, r: radius + (assignedZones.has(zone.id) ? 1.7 : 0), class: className, opacity: assignedZones.has(zone.id) ? 1 : 0.68 }));
      group.append(svgElement("circle", { cx: zone.x, cy: zone.y, r: 1.15, fill: "#ff7887" }));
      group.append(svgElement("text", { x: zone.x, y: zone.y + radius + 4.3, class: "zone-label" }, zone.id));
      zoneLayer.append(group);
    });

    units.forEach((unit, index) => {
      const group = svgElement("g", { "aria-label": `${unit.callsign}, ${unit.status}` });
      group.append(svgElement("circle", { cx: unit.x, cy: unit.y, r: 2.05, class: "unit-marker", opacity: unit.status === "Available" ? 1 : 0.48 }));
      group.append(svgElement("text", { x: unit.x, y: unit.y - 3.4 - (index % 2) * 1.1, class: "unit-label" }, unit.id.slice(-2)));
      unitLayer.append(group);
    });
  }

  function renderOverview(data) {
    dashboard = data;
    renderMetrics(data);
    renderUnits(data.units);
    renderActivity(data.activity);
    renderDemand(data.zones);
    renderMap(data.zones, data.units, latestAssignments);
  }

  function updateRange(id, outputId) {
    const input = byId(id);
    const output = byId(outputId);
    output.textContent = `${input.value}%`;
    const total = ["demand-weight", "coverage-weight", "travel-weight"].reduce((sum, key) => sum + Number(byId(key).value), 0);
    byId("weight-total").textContent = `${total}%`;
    byId("weight-total").classList.toggle("weight-zero", total === 0);
    byId("generate-plan").disabled = total === 0;
  }

  function renderPlan(plan) {
    latestAssignments = plan.assignments;
    byId("plan-empty").classList.add("hidden");
    byId("plan-content").classList.remove("hidden");
    byId("plan-assignment-count").textContent = plan.summary.assignments_created;
    byId("plan-id").textContent = plan.plan_id;
    byId("plan-status-text").textContent = `Generated ${new Date(plan.created_at).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })} · advisory`;
    byId("review-note").textContent = "Review does not dispatch units.";
    byId("review-plan").disabled = false;
    byId("save-plan-run").disabled = false;
    const list = byId("assignment-list");
    list.replaceChildren();
    plan.assignments.forEach((assignment, index) => {
      const row = element("div", "assignment-row");
      row.append(element("span", "assignment-icon", String(index + 1).padStart(2, "0")));
      const main = element("div", "assignment-main");
      main.append(element("strong", "", `${assignment.callsign} → ${assignment.zone_name}`));
      main.append(element("span", "", `${assignment.zone_id} · ${assignment.reasons.join(" · ")}`));
      const score = element("span", "assignment-score");
      score.append(document.createTextNode(`${assignment.score}`), element("small", "", "RELATIVE SCORE"));
      row.append(main, score);
      list.append(row);
    });
    if (dashboard) renderMap(dashboard.zones, dashboard.units, latestAssignments);
    byId("review-plan").onclick = () => {
      byId("review-note").textContent = "Reviewed locally · no unit was dispatched.";
      byId("review-plan").disabled = true;
      showToast("Review recorded in this page only. No dispatch action was taken.");
    };
  }

  async function loadDashboard() {
    byId("refresh-button").disabled = true;
    try {
      const [data, analytics] = await Promise.all([api("/api/overview"), api("/api/analytics")]);
      renderOverview(data);
      renderTimeBands(analytics);
      byId("current-date").textContent = new Date().toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" }).toUpperCase();
    } catch (error) {
      showToast(`Dashboard unavailable: ${error.message}`);
    } finally {
      byId("refresh-button").disabled = false;
    }
  }

  async function generatePlan(event) {
    event.preventDefault();
    const total = ["demand-weight", "coverage-weight", "travel-weight"].reduce((sum, key) => sum + Number(byId(key).value), 0);
    if (total === 0) {
      showToast("Increase at least one planning priority above zero.");
      return;
    }
    const button = byId("generate-plan");
    button.disabled = true;
    button.textContent = "Calculating simulation…";
    byId("plan-status-text").textContent = "Calculating advisory options";
    try {
      const requestBody = {
        demand_weight: Number(byId("demand-weight").value) / 100,
        coverage_weight: Number(byId("coverage-weight").value) / 100,
        travel_weight: Number(byId("travel-weight").value) / 100,
        max_assignments: Number(byId("assignment-count").value),
      };
      const plan = await api("/api/plan", { method: "POST", body: requestBody });
      latestPlanRequest = requestBody;
      renderPlan(plan);
      showToast(`${plan.summary.assignments_created} advisory assignments generated from synthetic data.`);
    } catch (error) {
      byId("plan-status-text").textContent = "Plan could not be generated";
      showToast(error.message);
    } finally {
      button.disabled = false;
      button.innerHTML = "<span aria-hidden=\"true\">✦</span> Generate simulation plan";
      updateRange("demand-weight", "demand-output");
      updateRange("coverage-weight", "coverage-output");
      updateRange("travel-weight", "travel-output");
    }
  }

  function renderScenarioComparison(comparison) {
    latestComparison = comparison;
    byId("scenario-empty").classList.add("hidden");
    byId("scenario-results").classList.remove("hidden");
    byId("scenario-summary").textContent = `${comparison.scenario_count} synthetic cases · generated ${new Date(comparison.created_at).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}`;
    byId("scenario-footnote").textContent = comparison.comparison_note;
    byId("export-scenario-json").disabled = false;
    byId("export-scenario-csv").disabled = false;
    byId("save-comparison-run").disabled = false;
    const grid = byId("scenario-grid");
    grid.replaceChildren();
    comparison.scenarios.forEach((scenario) => {
      const card = element("article", "scenario-card");
      const header = element("div", "scenario-card-header");
      const title = element("h3", "", scenario.name);
      const code = element("span", "scenario-code", scenario.id.replaceAll("_", " ").toUpperCase());
      header.append(title, code);
      card.append(header, element("p", "scenario-description", scenario.description));
      const metrics = element("div", "scenario-metrics");
      [
        ["Assignments", scenario.metrics.assignments_created],
        ["Available units", scenario.metrics.available_units],
        ["Avg. grid distance", scenario.metrics.average_distance_units],
        ["Avg. coverage gap", `${scenario.metrics.average_selected_coverage_gap}%`],
        ["Relative score total", scenario.metrics.total_relative_score],
        ["Sample calls in zones", scenario.metrics.selected_zone_sample_calls],
      ].forEach(([label, value]) => {
        const item = element("div", "scenario-metric");
        item.append(element("span", "", label), element("strong", "", value));
        metrics.append(item);
      });
      card.append(metrics);
      const assignmentList = element("div", "scenario-mini-list");
      scenario.assignments.slice(0, 3).forEach((assignment) => {
        const row = element("div", "scenario-mini-row");
        row.append(element("span", "", assignment.callsign), element("strong", "", assignment.zone_id));
        assignmentList.append(row);
      });
      if (scenario.assignments.length > 3) {
        assignmentList.append(element("small", "scenario-more", `+${scenario.assignments.length - 3} more assignments`));
      }
      if (!scenario.assignments.length) assignmentList.append(element("small", "scenario-more", "No synthetic unit available for this case."));
      card.append(assignmentList);
      const view = element("button", "button button-secondary scenario-view", "View allocation on grid");
      view.type = "button";
      view.addEventListener("click", () => {
        latestAssignments = scenario.assignments;
        if (dashboard) renderMap(dashboard.zones, dashboard.units, latestAssignments);
        showToast(`${scenario.name} allocation displayed on the illustrative grid.`);
      });
      card.append(view);
      grid.append(card);
    });
  }

  async function compareScenarios() {
    const button = byId("compare-scenarios");
    button.disabled = true;
    button.textContent = "Comparing synthetic cases…";
    byId("scenario-state").textContent = "RUNNING COMPARISON";
    try {
      const requestBody = {
        demand_weight: Number(byId("demand-weight").value) / 100,
        coverage_weight: Number(byId("coverage-weight").value) / 100,
        travel_weight: Number(byId("travel-weight").value) / 100,
        max_assignments: Number(byId("assignment-count").value),
      };
      const comparison = await api("/api/scenarios/compare", { method: "POST", body: requestBody });
      latestComparisonRequest = requestBody;
      renderScenarioComparison(comparison);
      byId("scenario-state").textContent = "COMPARISON COMPLETE";
      showToast(`${comparison.scenario_count} what-if cases compared using synthetic inputs.`);
    } catch (error) {
      byId("scenario-state").textContent = "COMPARISON FAILED";
      showToast(error.message);
    } finally {
      button.disabled = false;
      button.innerHTML = 'Compare scenarios <span aria-hidden="true">→</span>';
    }
  }

  function downloadScenarioReport(format) {
    if (!latestComparison) return;
    let content;
    let mime;
    let extension;
    if (format === "json") {
      content = JSON.stringify(latestComparison, null, 2);
      mime = "application/json";
      extension = "json";
    } else {
      const columns = ["scenario_id", "scenario_name", "assignments_created", "available_units", "unassigned_units", "total_relative_score", "average_distance_units", "average_selected_coverage_gap", "selected_zone_sample_calls"];
      const rows = latestComparison.scenarios.map((scenario) => [
        scenario.id,
        scenario.name,
        scenario.metrics.assignments_created,
        scenario.metrics.available_units,
        scenario.metrics.unassigned_units,
        scenario.metrics.total_relative_score,
        scenario.metrics.average_distance_units,
        scenario.metrics.average_selected_coverage_gap,
        scenario.metrics.selected_zone_sample_calls,
      ]);
      const quote = (value) => `"${String(value).replaceAll('"', '""')}"`;
      content = [columns.join(","), ...rows.map((row) => row.map(quote).join(","))].join("\r\n");
      mime = "text/csv;charset=utf-8";
      extension = "csv";
    }
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const anchor = element("a");
    anchor.href = url;
    anchor.download = `drive-scenario-comparison-${new Date().toISOString().slice(0, 10)}.${extension}`;
    document.body.append(anchor);
    anchor.click();
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    showToast(`Scenario report exported as ${extension.toUpperCase()}.`);
  }

  function setAuditStatus(message, valid = null) {
    const status = byId("audit-status");
    status.classList.toggle("audit-valid", valid === true);
    status.classList.toggle("audit-invalid", valid === false);
    status.replaceChildren(
      element("span", "audit-dot"),
      element("span", "", message)
    );
  }

  async function verifyHistory() {
    try {
      const result = await api("/api/audit/verify");
      setAuditStatus(
        result.valid
          ? `Integrity valid · ${result.checked_events} saved events checked`
          : `Integrity issue at event ${result.first_invalid_sequence} · review the local database`,
        result.valid
      );
    } catch (error) {
      setAuditStatus(`Integrity check unavailable · ${error.message}`, false);
    }
  }

  async function openSavedRun(runId) {
    try {
      const response = await api(`/api/simulation-runs/${encodeURIComponent(runId)}`);
      const run = response.run;
      if (run.run_type === "plan") {
        latestPlanRequest = run.parameters;
        renderPlan(run.result);
        byId("planning").scrollIntoView({ behavior: "smooth", block: "start" });
      } else {
        latestComparisonRequest = run.parameters;
        renderScenarioComparison(run.result);
        byId("scenario-lab").scrollIntoView({ behavior: "smooth", block: "start" });
      }
      showToast(`Opened saved ${run.run_type} · ${run.title}`);
    } catch (error) {
      showToast(`Saved run could not be opened: ${error.message}`);
    }
  }

  async function loadRunHistory() {
    const refresh = byId("refresh-history");
    refresh.disabled = true;
    byId("history-empty").classList.add("hidden");
    byId("history-count").textContent = "Loading history…";
    try {
      const history = await api("/api/simulation-runs?limit=20");
      byId("history-count").textContent = `${history.total} saved run${history.total === 1 ? "" : "s"}`;
      const list = byId("history-list");
      list.replaceChildren();
      if (!history.runs.length) {
        byId("history-empty").classList.remove("hidden");
      } else {
        history.runs.forEach((run) => {
          const row = element("article", "history-row");
          const icon = element("span", "history-kind", run.run_type === "plan" ? "PLAN" : "COMPARE");
          const main = element("div", "history-main");
          main.append(
            element("strong", "", run.title),
            element("span", "", `#${String(run.sequence).padStart(4, "0")} · ${new Date(run.created_at).toLocaleString("en-IN")}`)
          );
          const hash = element("span", "history-hash", run.event_hash.slice(0, 12));
          const open = element("button", "button button-secondary history-open", "Open");
          open.type = "button";
          open.setAttribute("aria-label", `Open saved ${run.run_type}: ${run.title}`);
          open.addEventListener("click", () => openSavedRun(run.run_id));
          row.append(icon, main, hash, open);
          list.append(row);
        });
      }
    } catch (error) {
      byId("history-count").textContent = "History unavailable";
      byId("history-empty").classList.remove("hidden");
      byId("history-empty").replaceChildren(
        element("strong", "", "Local workspace unavailable"),
        element("p", "", error.message)
      );
    } finally {
      refresh.disabled = false;
    }
  }

  async function saveSimulationRun(kind) {
    const parameters = kind === "plan" ? latestPlanRequest : latestComparisonRequest;
    if (!parameters) {
      showToast("Generate a result before saving it.");
      return;
    }
    const button = byId(kind === "plan" ? "save-plan-run" : "save-comparison-run");
    button.disabled = true;
    const title = `${kind === "plan" ? "Plan" : "Comparison"} · ${new Date().toLocaleString("en-IN")}`;
    try {
      const response = await api("/api/simulation-runs", {
        method: "POST",
        body: { kind, title, parameters },
      });
      showToast(`Saved to local workspace · sequence #${response.run.sequence}`);
      await loadRunHistory();
      await verifyHistory();
    } catch (error) {
      showToast(`Save failed: ${error.message}`);
    } finally {
      button.disabled = false;
    }
  }

  function bindNavigation() {
    document.querySelectorAll(".nav-link[href^='#']").forEach((link) => {
      link.addEventListener("click", () => {
        document.querySelectorAll(".nav-link").forEach((item) => {
          item.classList.remove("active");
          item.removeAttribute("aria-current");
        });
        link.classList.add("active");
        link.setAttribute("aria-current", "page");
      });
    });
    byId("jump-to-planning").addEventListener("click", () => byId("planning").scrollIntoView({ behavior: "smooth" }));
  }

  function initializeDashboard() {
    if (dashboardInitialized) return;
    dashboardInitialized = true;
    [
      ["demand-weight", "demand-output"],
      ["coverage-weight", "coverage-output"],
      ["travel-weight", "travel-output"],
    ].forEach(([inputId, outputId]) => {
      byId(inputId).addEventListener("input", () => updateRange(inputId, outputId));
      updateRange(inputId, outputId);
    });
    byId("plan-form").addEventListener("submit", generatePlan);
    byId("compare-scenarios").addEventListener("click", compareScenarios);
    byId("export-scenario-json").addEventListener("click", () => downloadScenarioReport("json"));
    byId("export-scenario-csv").addEventListener("click", () => downloadScenarioReport("csv"));
    byId("save-plan-run").addEventListener("click", () => saveSimulationRun("plan"));
    byId("save-comparison-run").addEventListener("click", () => saveSimulationRun("comparison"));
    byId("refresh-history").addEventListener("click", loadRunHistory);
    byId("verify-history").addEventListener("click", verifyHistory);
    byId("refresh-button").addEventListener("click", loadDashboard);
    bindNavigation();
    loadDashboard();
    loadRunHistory();
    verifyHistory();
  }

  async function bootstrap() {
    byId("auth-form").addEventListener("submit", submitLogin);
    byId("logout-button").addEventListener("click", signOut);
    try {
      if (await refreshAuthenticationState()) initializeDashboard();
    } catch (error) {
      byId("auth-gate").classList.remove("hidden");
      byId("auth-status").textContent = "Authentication service unavailable: " + error.message;
    }
  }

  document.addEventListener("DOMContentLoaded", bootstrap, { once: true });
})();
