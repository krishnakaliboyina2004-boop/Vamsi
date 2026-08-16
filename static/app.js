(() => {
  "use strict";

  const portalUrl = document.querySelector("footer a").href;
  const sessionId = crypto.randomUUID ? crypto.randomUUID().slice(0, 12) : String(Date.now());

  const el = (id) => document.getElementById(id);

  function showStatus(node, message, kind) {
    node.textContent = message;
    node.className = `status ${kind}`;
    node.hidden = false;
  }

  // --- Step 1: open portal. Credentials never leave the browser tab, and
  // are never appended to the portal URL or sent to this app's backend. ---
  el("open-portal-btn").addEventListener("click", () => {
    window.open(portalUrl, "_blank", "noopener");
    showStatus(
      el("portal-status"),
      "Official Income Tax portal opened in a new tab. Complete login there.",
      "info"
    );
    el("verification-card").hidden = false;
  });

  el("continue-btn").addEventListener("click", () => {
    el("range-card").hidden = false;
    el("range-card").scrollIntoView({ behavior: "smooth" });
  });

  // --- Step 3: validate & segment the requested date range ---
  el("range-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fromDate = el("from_date").value;
    const toDate = el("to_date").value;
    const statusNode = el("range-status");

    if (!fromDate || !toDate) {
      showStatus(statusNode, "Please provide both dates.", "error");
      return;
    }

    try {
      const resp = await fetch("/api/validate-range", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ from_date: fromDate, to_date: toDate }),
      });
      const data = await resp.json();

      if (!resp.ok) {
        showStatus(statusNode, data.error || "Invalid date range.", "error");
        return;
      }

      let messages = [];
      if (data.message) messages.push(data.message);
      if (data.warning) messages.push(data.warning);

      if (messages.length) {
        showStatus(statusNode, messages.join(" "), data.exceeded_max_range ? "error" : "info");
      } else {
        showStatus(statusNode, "Date range is within the permitted 24-month limit.", "ok");
      }

      const list = el("segments-list");
      list.innerHTML = "";
      data.segments.forEach((seg) => {
        const li = document.createElement("li");
        li.textContent = `${seg.from_date} to ${seg.to_date}`;
        list.appendChild(li);
      });
      el("segments-output").hidden = false;
      el("upload-card").hidden = false;
    } catch (err) {
      showStatus(statusNode, "Could not reach the application server. Please retry.", "error");
    }
  });

  // --- Step 4: upload downloaded CSI files for extraction ---
  el("upload-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const files = el("csi_files").files;
    const statusNode = el("process-status");

    if (!files.length) {
      showStatus(statusNode, "Please select at least one downloaded CSI file.", "error");
      return;
    }

    const formData = new FormData();
    for (const f of files) formData.append("csi_files", f);
    formData.append("from_date", el("from_date").value);
    formData.append("to_date", el("to_date").value);
    formData.append("session_id", sessionId);

    showStatus(statusNode, "Processing CSI file(s)...", "info");

    try {
      const resp = await fetch("/api/process", { method: "POST", body: formData });
      const data = await resp.json();

      if (!resp.ok) {
        showStatus(statusNode, data.error || "Processing failed.", "error");
        return;
      }
      if (data.error) {
        showStatus(statusNode, data.error, "error");
        return;
      }

      showStatus(statusNode, "Processing complete.", "ok");
      renderResult(data);
    } catch (err) {
      showStatus(statusNode, "The CSI file could not be processed. Please retry.", "error");
    }
  });

  function renderResult(data) {
    const table = el("summary-table");
    table.innerHTML = "";
    const rows = [
      ["CSI files processed", data.summary.csi_files_processed],
      ["CSI files failed", data.summary.csi_files_failed],
      ["Challans extracted", data.summary.challans_extracted],
      ["Total challan amount", data.summary.total_challan_amount],
      ["Duplicate records", data.summary.duplicate_records],
      ["Income-tax Act 1961 records", data.summary.act_1961_records],
      ["Income-tax Act 2025 records", data.summary.act_2025_records],
    ];
    rows.forEach(([label, value]) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `<td>${label}</td><td>${value}</td>`;
      table.appendChild(tr);
    });

    const excBlock = el("exceptions-block");
    const excList = el("exceptions-list");
    excList.innerHTML = "";
    if (data.exceptions && data.exceptions.length) {
      data.exceptions.forEach((e) => {
        const li = document.createElement("li");
        li.textContent = e;
        excList.appendChild(li);
      });
      excBlock.hidden = false;
    } else {
      excBlock.hidden = true;
    }

    const link = el("download-link");
    link.href = data.download_url;
    link.hidden = false;

    el("result-card").hidden = false;
    el("result-card").scrollIntoView({ behavior: "smooth" });
  }

  // --- Logout / Clear Session ---
  el("clear-session-btn").addEventListener("click", async () => {
    el("login-form").reset();
    el("range-form").reset();
    el("upload-form").reset();
    ["verification-card", "range-card", "upload-card", "result-card"].forEach((id) => {
      el(id).hidden = true;
    });
    ["portal-status", "range-status", "process-status"].forEach((id) => {
      el(id).hidden = true;
    });
    try {
      await fetch("/api/session/clear", { method: "POST" });
    } catch (err) {
      /* best-effort only; local state is already cleared */
    }
  });
})();
