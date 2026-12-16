/* Shared helpers for the NeuroDrive review dashboard. */
(function () {
  "use strict";

  function escapeHtml(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  async function api(url, options) {
    const opts = Object.assign({ cache: "no-store" }, options || {});
    if (opts.body && typeof opts.body !== "string") {
      opts.body = JSON.stringify(opts.body);
      opts.headers = Object.assign({ "Content-Type": "application/json" }, opts.headers || {});
    }
    const response = await fetch(url, opts);
    let data = null;
    try { data = await response.json(); } catch (error) { data = null; }
    if (!response.ok) {
      const message = (data && (data.error || (data.errors && data.errors.join("; ")))) || ("HTTP " + response.status);
      const err = new Error(message);
      err.status = response.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  function toast(message, kind) {
    const root = document.getElementById("toast-root");
    if (!root) return;
    const el = document.createElement("div");
    el.className = "toast " + (kind || "");
    el.textContent = String(message || "");
    root.appendChild(el);
    requestAnimationFrame(function () { el.classList.add("show"); });
    window.setTimeout(function () {
      el.classList.remove("show");
      window.setTimeout(function () { el.remove(); }, 250);
    }, 2600);
  }

  function fmtMMSS(seconds) {
    const value = Math.max(0, Math.round(Number(seconds) || 0));
    const m = Math.floor(value / 60);
    const s = value % 60;
    return String(m).padStart(2, "0") + ":" + String(s).padStart(2, "0");
  }

  function parseMMSS(text) {
    const raw = String(text == null ? "" : text).trim();
    if (!raw) return NaN;
    if (raw.indexOf(":") >= 0) {
      const parts = raw.split(":");
      if (parts.length !== 2) return NaN;
      const m = Number(parts[0]);
      const s = Number(parts[1]);
      if (!Number.isFinite(m) || !Number.isFinite(s)) return NaN;
      return m * 60 + s;
    }
    const n = Number(raw);
    return Number.isFinite(n) ? n : NaN;
  }

  function fmtDate(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso);
    return d.toLocaleString([], { year: "numeric", month: "short", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false });
  }

  function fmtDuration(seconds) {
    const value = Number(seconds);
    if (!Number.isFinite(value)) return "—";
    if (value < 60) return value.toFixed(0) + " s";
    const m = Math.floor(value / 60);
    const s = Math.round(value % 60);
    return m + "m " + String(s).padStart(2, "0") + "s";
  }

  function statusClass(status) {
    if (status === "ready") return "ok";
    if (status === "needs_labels") return "info";
    if (status === "needs_review") return "warn";
    if (status === "excluded" || status === "empty") return "bad";
    return "violet";
  }

  function statusPill(status, label) {
    return '<span class="pill ' + statusClass(status) + '">' + escapeHtml(label || status) + "</span>";
  }

  function qualityBar(pct) {
    const value = Number(pct) || 0;
    const cls = value >= 70 ? "" : (value >= 40 ? "warn" : "bad");
    return '<span class="progress ' + cls + '"><span style="width:' + Math.max(0, Math.min(100, value)) + '%"></span></span>';
  }

  function parseNumber(value) {
    if (value === null || value === undefined || value === "") return null;
    const n = Number(value);
    return Number.isFinite(n) ? n : null;
  }

  async function pollJob(jobId, onUpdate) {
    let job = null;
    for (;;) {
      const data = await api("/api/jobs/" + encodeURIComponent(jobId));
      job = data.job;
      if (onUpdate) onUpdate(job);
      if (job.status !== "running") return job;
      await new Promise(function (resolve) { window.setTimeout(resolve, 1000); });
    }
  }

  async function runJob(kind, onUpdate) {
    let response;
    try {
      response = await api("/api/jobs/" + kind, { method: "POST", body: {} });
    } catch (error) {
      if (error.status === 409 && error.data && error.data.job) {
        return await pollJob(error.data.job.id, onUpdate);
      }
      throw error;
    }
    return await pollJob(response.job.id, onUpdate);
  }

  function wirePipeline(panel, options) {
    const opts = options || {};
    const log = panel.querySelector(".job-log");
    const statusEl = panel.querySelector(".job-status");
    const exportBtn = panel.querySelector('[data-job="export"]');
    const trainBtn = panel.querySelector('[data-job="train"]');
    let busy = false;

    function setBusy(value) {
      busy = value;
      if (exportBtn) exportBtn.disabled = value;
      if (trainBtn) trainBtn.disabled = value;
    }

    function update(job) {
      if (log) {
        log.textContent = job.log || "";
        log.scrollTop = log.scrollHeight;
      }
      if (statusEl) {
        if (job.status === "running") {
          statusEl.innerHTML = '<span class="spinner"></span><span class="muted">' + (job.kind === "export" ? "Exporting dataset…" : "Running study analysis…") + '</span><span class="dim">started ' + escapeHtml(job.started_at || "") + '</span>';
        } else if (job.status === "ok") {
          statusEl.innerHTML = '<span class="pill ok">Finished</span><span class="dim">' + escapeHtml(job.finished_at || "") + '</span>';
        } else {
          statusEl.innerHTML = '<span class="pill bad">Failed</span><span class="dim">' + escapeHtml(job.error || ("exit code " + job.return_code)) + '</span>';
        }
      }
    }

    async function run(kind) {
      if (busy) return;
      setBusy(true);
      if (log) log.textContent = "";
      if (statusEl) statusEl.innerHTML = '<span class="spinner"></span><span class="muted">Starting…</span>';
      try {
        const job = await runJob(kind, update);
        update(job);
        if (job.status === "ok") {
          toast(kind === "export" ? "Dataset exported" : "Study analysis finished", "ok");
          if (opts.onFinish) opts.onFinish(kind, job);
        } else {
          toast(kind === "export" ? "Export failed — see log" : "Study analysis failed — see log", "error");
        }
      } catch (error) {
        toast(error.message, "error");
        if (statusEl) statusEl.innerHTML = '<span class="pill bad">Failed</span><span class="dim">' + escapeHtml(error.message) + "</span>";
      } finally {
        setBusy(false);
      }
    }

    if (exportBtn) exportBtn.addEventListener("click", function () { run("export"); });
    if (trainBtn) trainBtn.addEventListener("click", function () { run("train"); });

    // Resume a running job when the page opens.
    api("/api/jobs").then(function (data) {
      if (!data.running) return;
      setBusy(true);
      pollJob(data.running, update).then(function (job) {
        setBusy(false);
        if (job.status === "ok" && opts.onFinish) opts.onFinish(job.kind, job);
      });
    }).catch(function () {});
  }

  // ----------------------------------------------------------------
  // Simple / detailed view toggle
  // ----------------------------------------------------------------
  function isDetailsView() {
    return document.documentElement.classList.contains("review-details");
  }

  function applyReviewView(details, persist) {
    document.documentElement.classList.toggle("review-details", details);
    document.documentElement.classList.toggle("review-simple", !details);
    const button = document.getElementById("review-view-toggle");
    if (button) button.textContent = details ? "Simple view" : "Details";
    if (persist) {
      try { localStorage.setItem("neurodrive-review-view", details ? "details" : "simple"); } catch (error) { /* ignore */ }
    }
    document.dispatchEvent(new CustomEvent("nd-view-change", { detail: { detailed: details } }));
    window.setTimeout(function () { window.dispatchEvent(new Event("resize")); }, 60);
  }

  function wirePipelineDrawer() {
    const panel = document.getElementById("pipeline-panel");
    if (!panel) return;
    const openBtn = document.getElementById("pipeline-open-btn");
    const backdrop = document.getElementById("pipeline-backdrop");
    const closeBtn = panel.querySelector(".pipeline-close");
    function setOpen(open) {
      panel.classList.toggle("open", open);
      if (backdrop) backdrop.classList.toggle("open", open);
    }
    if (openBtn) openBtn.addEventListener("click", function () { setOpen(!panel.classList.contains("open")); });
    if (backdrop) backdrop.addEventListener("click", function () { setOpen(false); });
    if (closeBtn) closeBtn.addEventListener("click", function () { setOpen(false); });
    document.addEventListener("keydown", function (event) { if (event.key === "Escape") setOpen(false); });
    document.addEventListener("nd-view-change", function (event) {
      if (event.detail && event.detail.detailed) setOpen(false);
    });
  }

  window.ND = {
    escapeHtml: escapeHtml,
    api: api,
    toast: toast,
    fmtMMSS: fmtMMSS,
    parseMMSS: parseMMSS,
    fmtDate: fmtDate,
    fmtDuration: fmtDuration,
    statusClass: statusClass,
    statusPill: statusPill,
    qualityBar: qualityBar,
    parseNumber: parseNumber,
    runJob: runJob,
    pollJob: pollJob,
    wirePipeline: wirePipeline,
    isDetailsView: isDetailsView,
    applyReviewView: applyReviewView,
    wirePipelineDrawer: wirePipelineDrawer
  };

  const viewButton = document.getElementById("review-view-toggle");
  if (viewButton) {
    viewButton.textContent = isDetailsView() ? "Simple view" : "Details";
    viewButton.addEventListener("click", function () { applyReviewView(!isDetailsView(), true); });
  }
  wirePipelineDrawer();
})();
