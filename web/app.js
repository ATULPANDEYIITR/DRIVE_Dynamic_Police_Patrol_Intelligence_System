(() => {
  "use strict";

  const byId = (id) => document.getElementById(id);
  const svgNS = "http://www.w3.org/2000/svg";
  let dashboard = null;
  let latestAssignments = [];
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

  async function api(path, options = {}) {
    const response = await fetch(path, {
      method: options.method || "GET",
      headers: options.body ? { "Content-Type": "application/json" } : {},
      body: options.body ? JSON.stringify(options.body) : undefined,
      cache: "no-store",
      credentials: "same-origin",
    });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(body.error || `Request failed (${response.status}).`);
    return body;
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
    renderMap(dashboard.zones, dashboard.units, latestAssignments);
    byId("review-plan").onclick = () => {
      byId("review-note").textContent = "Reviewed locally · no unit was dispatched.";
      byId("review-plan").disabled = true;
      showToast("Review recorded in this page only. No dispatch action was taken.");
    };
  }

  async function loadDashboard() {
    byId("refresh-button").disabled = true;
    try {
      const data = await api("/api/overview");
      renderOverview(data);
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
      const plan = await api("/api/plan", {
        method: "POST",
        body: {
          demand_weight: Number(byId("demand-weight").value) / 100,
          coverage_weight: Number(byId("coverage-weight").value) / 100,
          travel_weight: Number(byId("travel-weight").value) / 100,
          max_assignments: Number(byId("assignment-count").value),
        },
      });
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

  function bootstrap() {
    [
      ["demand-weight", "demand-output"],
      ["coverage-weight", "coverage-output"],
      ["travel-weight", "travel-output"],
    ].forEach(([inputId, outputId]) => {
      byId(inputId).addEventListener("input", () => updateRange(inputId, outputId));
      updateRange(inputId, outputId);
    });
    byId("plan-form").addEventListener("submit", generatePlan);
    byId("refresh-button").addEventListener("click", loadDashboard);
    bindNavigation();
    loadDashboard();
  }

  document.addEventListener("DOMContentLoaded", bootstrap, { once: true });
})();
