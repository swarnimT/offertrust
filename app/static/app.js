/* OfferTrust Vanilla JS Client */

const state = {
  token: localStorage.getItem("offertrust_token") || null,
  user: JSON.parse(localStorage.getItem("offertrust_user") || "null"),
  activeTab: "workspace",
};

const els = {
  mainNav: document.getElementById("main-nav"),
  userBadge: document.getElementById("user-badge"),
  logoutBtn: document.getElementById("logout-btn"),
  alertBanner: document.getElementById("alert-banner"),
  authSection: document.getElementById("auth-section"),
  candidateSection: document.getElementById("candidate-section"),
  hrSection: document.getElementById("hr-section"),
  adminSection: document.getElementById("admin-section"),
  transparencySection: document.getElementById("transparency-section"),
  fraudModal: document.getElementById("fraud-modal"),
};

function showAlert(message, type = "info") {
  const styles = {
    success: "bg-emerald-50 text-emerald-900 border-emerald-300",
    error: "bg-rose-50 text-rose-900 border-rose-300",
    warning: "bg-amber-50 text-amber-900 border-amber-300",
    info: "bg-indigo-50 text-indigo-900 border-indigo-300",
  };
  els.alertBanner.className = `rounded-lg p-4 border text-sm font-medium ${styles[type] || styles.info}`;
  els.alertBanner.textContent = message;
  els.alertBanner.classList.remove("hidden");
}

function clearAlert() {
  els.alertBanner.classList.add("hidden");
  els.alertBanner.textContent = "";
}

function formatCurrency(amount) {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(Number(amount || 0));
}

async function apiFetch(url, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (state.token) {
    headers["Authorization"] = `Bearer ${state.token}`;
  }
  const response = await fetch(url, { ...options, headers });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.detail || `Request failed (${response.status})`);
  }
  return data;
}

function setSession(token, user) {
  state.token = token;
  state.user = user;
  localStorage.setItem("offertrust_token", token);
  localStorage.setItem("offertrust_user", JSON.stringify(user));
}

function clearSession() {
  state.token = null;
  state.user = null;
  state.activeTab = "workspace";
  localStorage.removeItem("offertrust_token");
  localStorage.removeItem("offertrust_user");
}

function updateNavButtons() {
  document.querySelectorAll(".nav-tab-btn").forEach((btn) => {
    const isActive = btn.dataset.tab === state.activeTab;
    btn.className = isActive
      ? "nav-tab-btn px-3 py-2 rounded-md text-sm font-medium bg-indigo-600 text-white focus:outline-none focus:ring-2 focus:ring-indigo-400"
      : "nav-tab-btn px-3 py-2 rounded-md text-sm font-medium bg-slate-800 text-slate-100 hover:bg-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-400";
  });
}

function renderApp() {
  els.authSection.classList.add("hidden");
  els.candidateSection.classList.add("hidden");
  els.hrSection.classList.add("hidden");
  els.adminSection.classList.add("hidden");
  els.transparencySection.classList.add("hidden");

  if (!state.token || !state.user) {
    els.mainNav.classList.add("hidden");
    els.mainNav.classList.remove("flex");
    els.authSection.classList.remove("hidden");
    return;
  }

  els.mainNav.classList.remove("hidden");
  els.mainNav.classList.add("flex");
  els.userBadge.textContent = `${state.user.name} (${state.user.role.toUpperCase()})`;
  updateNavButtons();

  if (state.activeTab === "transparency") {
    els.transparencySection.classList.remove("hidden");
    loadTransparencyDashboard();
    return;
  }

  if (state.user.role === "candidate") {
    els.candidateSection.classList.remove("hidden");
    syncConsentUI();
    loadCandidateOffers();
  } else if (state.user.role === "hr") {
    els.hrSection.classList.remove("hidden");
    const hrCompany = document.getElementById("hr-company");
    if (hrCompany && !hrCompany.value && state.user.company_name) {
      hrCompany.value = state.user.company_name;
    }
    loadPendingOffers();
  } else if (state.user.role === "admin") {
    els.adminSection.classList.remove("hidden");
    loadFraudReports();
    loadAuditLogs();
  }
}

/* ---------- AUTHENTICATION ---------- */

document.getElementById("show-login-tab").addEventListener("click", () => {
  document.getElementById("login-form").classList.remove("hidden");
  document.getElementById("register-form").classList.add("hidden");
  document.getElementById("show-login-tab").setAttribute("aria-selected", "true");
  document.getElementById("show-register-tab").setAttribute("aria-selected", "false");
  document.getElementById("show-login-tab").className =
    "px-4 py-2 rounded-md text-sm font-semibold bg-slate-900 text-white focus:outline-none focus:ring-2 focus:ring-indigo-600";
  document.getElementById("show-register-tab").className =
    "px-4 py-2 rounded-md text-sm font-semibold bg-slate-100 text-slate-900 hover:bg-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-600";
});

document.getElementById("show-register-tab").addEventListener("click", () => {
  document.getElementById("register-form").classList.remove("hidden");
  document.getElementById("login-form").classList.add("hidden");
  document.getElementById("show-register-tab").setAttribute("aria-selected", "true");
  document.getElementById("show-login-tab").setAttribute("aria-selected", "false");
  document.getElementById("show-register-tab").className =
    "px-4 py-2 rounded-md text-sm font-semibold bg-slate-900 text-white focus:outline-none focus:ring-2 focus:ring-indigo-600";
  document.getElementById("show-login-tab").className =
    "px-4 py-2 rounded-md text-sm font-semibold bg-slate-100 text-slate-900 hover:bg-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-600";
});

document.getElementById("reg-role").addEventListener("change", (e) => {
  const companyWrap = document.getElementById("reg-company-wrap");
  const companyInput = document.getElementById("reg-company");
  if (e.target.value === "hr") {
    companyWrap.classList.remove("hidden");
    companyInput.required = true;
  } else {
    companyWrap.classList.add("hidden");
    companyInput.required = false;
  }
});

async function performLogin(email, password) {
  clearAlert();
  try {
    const data = await apiFetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
    setSession(data.access_token, data.user);
    state.activeTab = "workspace";
    showAlert(`Signed in as ${data.user.name} (${data.user.role}).`, "success");
    renderApp();
  } catch (err) {
    showAlert(err.message, "error");
  }
}

document.getElementById("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const email = document.getElementById("login-email").value.trim();
  const password = document.getElementById("login-password").value;
  await performLogin(email, password);
});

document.getElementById("register-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  clearAlert();
  const payload = {
    name: document.getElementById("reg-name").value.trim(),
    email: document.getElementById("reg-email").value.trim(),
    password: document.getElementById("reg-password").value,
    role: document.getElementById("reg-role").value,
    company_name: document.getElementById("reg-company").value.trim() || null,
  };
  try {
    const data = await apiFetch("/api/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    setSession(data.access_token, data.user);
    state.activeTab = "workspace";
    showAlert(`Welcome ${data.user.name}! Your account is ready.`, "success");
    renderApp();
  } catch (err) {
    showAlert(err.message, "error");
  }
});

document.querySelectorAll(".demo-login-btn").forEach((btn) => {
  btn.addEventListener("click", async () => {
    const email = btn.dataset.demoEmail;
    document.getElementById("login-email").value = email;
    document.getElementById("login-password").value = "Password123!";
    await performLogin(email, "Password123!");
  });
});

document.querySelectorAll(".nav-tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    state.activeTab = btn.dataset.tab;
    clearAlert();
    renderApp();
  });
});

els.logoutBtn.addEventListener("click", () => {
  clearSession();
  clearAlert();
  renderApp();
});

/* ---------- CANDIDATE VIEW ---------- */

function syncConsentUI() {
  const toggle = document.getElementById("consent-toggle");
  const pill = document.getElementById("consent-status-pill");
  const allowed = Boolean(state.user && state.user.consent_to_share_comp);
  toggle.checked = allowed;
  toggle.setAttribute("aria-checked", String(allowed));
  pill.textContent = allowed ? "Shared with HR" : "Private";
  pill.className = allowed
    ? "text-xs font-bold px-2.5 py-1 rounded-full bg-emerald-700 text-white"
    : "text-xs font-bold px-2.5 py-1 rounded-full bg-slate-900 text-white";
}

document.getElementById("consent-toggle").addEventListener("change", async (e) => {
  clearAlert();
  try {
    const data = await apiFetch("/api/candidate/consent", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ consent_to_share_comp: e.target.checked }),
    });
    state.user.consent_to_share_comp = data.consent_to_share_comp;
    localStorage.setItem("offertrust_user", JSON.stringify(state.user));
    syncConsentUI();
    showAlert(
      data.consent_to_share_comp
        ? "Compensation sharing enabled for HR checks."
        : "Compensation sharing disabled. HR checks will hide pay details.",
      "info"
    );
  } catch (err) {
    syncConsentUI();
    showAlert(err.message, "error");
  }
});

document.getElementById("upload-offer-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  clearAlert();
  const warningEl = document.getElementById("upload-duplicate-warning");
  warningEl.classList.add("hidden");

  const formData = new FormData(e.target);
  try {
    const offer = await apiFetch("/api/candidate/offers/upload", {
      method: "POST",
      body: formData,
    });
    if (offer.is_duplicate) {
      warningEl.classList.remove("hidden");
      showAlert(`Offer ${offer.offer_code} uploaded, but flagged as a duplicate!`, "warning");
    } else {
      showAlert(`Offer ${offer.offer_code} uploaded and hashed successfully.`, "success");
    }
    e.target.reset();
    loadCandidateOffers();
  } catch (err) {
    showAlert(err.message, "error");
  }
});

function createBadge(text, colorClass) {
  const span = document.createElement("span");
  span.className = `inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold ${colorClass}`;
  span.textContent = text;
  return span;
}

async function loadCandidateOffers() {
  const container = document.getElementById("candidate-offers-container");
  container.textContent = "Loading offers...";
  try {
    const offers = await apiFetch("/api/candidate/offers");
    container.textContent = "";
    if (!offers.length) {
      const empty = document.createElement("p");
      empty.className = "text-sm text-slate-600";
      empty.textContent = "No offers uploaded or issued yet.";
      container.appendChild(empty);
      return;
    }

    offers.forEach((offer) => {
      const card = document.createElement("article");
      card.className = "rounded-lg border border-slate-200 bg-slate-50 p-4 flex flex-col md:flex-row md:items-center justify-between gap-4";

      const info = document.createElement("div");
      info.className = "space-y-1";

      const titleRow = document.createElement("div");
      titleRow.className = "flex flex-wrap items-center gap-2";
      const title = document.createElement("h4");
      title.className = "font-bold text-slate-900";
      title.textContent = `${offer.company_name} — ${offer.role_title}`;
      titleRow.appendChild(title);

      titleRow.appendChild(createBadge(offer.offer_code, "bg-slate-900 text-white"));
      const vColor =
        offer.verification_status === "Verified"
          ? "bg-emerald-100 text-emerald-900"
          : offer.verification_status === "Rejected"
            ? "bg-rose-100 text-rose-900"
            : "bg-amber-100 text-amber-900";
      titleRow.appendChild(createBadge(offer.verification_status, vColor));
      if (offer.is_duplicate) {
        titleRow.appendChild(createBadge("Duplicate Flagged", "bg-rose-700 text-white"));
      }

      const comp = document.createElement("p");
      comp.className = "text-sm text-slate-700";
      comp.textContent = `CTC: ${formatCurrency(offer.ctc)} (Fixed: ${formatCurrency(offer.fixed_pay)}, Variable: ${formatCurrency(offer.variable_pay)})`;

      const meta = document.createElement("p");
      meta.className = "text-xs text-slate-600 font-mono";
      meta.textContent = `File: ${offer.file_name} | SHA-256: ${offer.document_hash.slice(0, 16)}...`;

      info.appendChild(titleRow);
      info.appendChild(comp);
      info.appendChild(meta);

      const controls = document.createElement("div");
      controls.className = "flex flex-wrap items-center gap-3";

      const selectId = `candidate-status-${offer.id}`;
      const label = document.createElement("label");
      label.setAttribute("for", selectId);
      label.className = "text-xs font-semibold text-slate-900";
      label.textContent = "Status:";

      const select = document.createElement("select");
      select.id = selectId;
      select.className = "rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-600";
      ["Offered", "Accepted", "Declined", "Withdrawn", "Joined"].forEach((st) => {
        const opt = document.createElement("option");
        opt.value = st;
        opt.textContent = st;
        opt.selected = offer.candidate_status === st;
        select.appendChild(opt);
      });

      select.addEventListener("change", async () => {
        clearAlert();
        try {
          await apiFetch(`/api/candidate/offers/${offer.id}/status`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ candidate_status: select.value }),
          });
          showAlert(`Updated ${offer.offer_code} status to ${select.value}.`, "success");
        } catch (err) {
          showAlert(err.message, "error");
          loadCandidateOffers();
        }
      });

      const reportBtn = document.createElement("button");
      reportBtn.type = "button";
      reportBtn.className = "px-3 py-1.5 rounded-md bg-rose-700 text-white text-xs font-semibold hover:bg-rose-600 focus:outline-none focus:ring-2 focus:ring-rose-500";
      reportBtn.textContent = "Report Fraud";
      reportBtn.addEventListener("click", () => openFraudModal(offer.id));

      controls.appendChild(label);
      controls.appendChild(select);
      controls.appendChild(reportBtn);

      card.appendChild(info);
      card.appendChild(controls);
      container.appendChild(card);
    });
  } catch (err) {
    container.textContent = "";
    showAlert(err.message, "error");
  }
}

document.getElementById("refresh-candidate-offers").addEventListener("click", loadCandidateOffers);

/* ---------- HR VIEW ---------- */

document.getElementById("hr-issue-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  clearAlert();
  const payload = {
    candidate_email: document.getElementById("hr-candidate-email").value.trim(),
    company_name: document.getElementById("hr-company").value.trim(),
    role_title: document.getElementById("hr-role").value.trim(),
    ctc: Number(document.getElementById("hr-ctc").value),
    fixed_pay: Number(document.getElementById("hr-fixed").value),
    variable_pay: Number(document.getElementById("hr-variable").value),
  };
  try {
    const offer = await apiFetch("/api/hr/offers/issue", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    showAlert(`Issued verified offer ${offer.offer_code} to ${payload.candidate_email}.`, "success");
    e.target.reset();
    if (state.user.company_name) {
      document.getElementById("hr-company").value = state.user.company_name;
    }
  } catch (err) {
    showAlert(err.message, "error");
  }
});

document.getElementById("hr-check-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  clearAlert();
  const email = document.getElementById("hr-check-email").value.trim();
  const resultBox = document.getElementById("hr-check-result");
  try {
    const data = await apiFetch(`/api/hr/candidate-check?email=${encodeURIComponent(email)}`);
    resultBox.classList.remove("hidden");
    resultBox.textContent = "";

    const summary = document.createElement("p");
    summary.className = "font-semibold text-slate-900";
    summary.textContent = `Candidate: ${data.candidate_email} | Active Offers: ${data.offer_count} (${data.has_other_offers ? "Holds active offers" : "No active offers"})`;
    resultBox.appendChild(summary);

    const consentNote = document.createElement("p");
    consentNote.className = data.consent_to_share_comp
      ? "text-sm font-medium text-emerald-800 mt-1"
      : "text-sm font-bold text-amber-900 mt-1";
    consentNote.textContent = data.consent_to_share_comp
      ? "Consent Granted: Verified compensation details are visible below."
      : data.compensation_status || "Compensation hidden by candidate consent";
    resultBox.appendChild(consentNote);

    if (data.offers && data.offers.length) {
      const list = document.createElement("ul");
      list.className = "mt-3 space-y-1.5 text-sm text-slate-800";
      data.offers.forEach((o) => {
        const li = document.createElement("li");
        li.textContent = data.consent_to_share_comp
          ? `${o.offer_code} — ${o.company_name} (${o.role_title}) | ${o.candidate_status} | CTC: ${formatCurrency(o.ctc)} (Fixed ${formatCurrency(o.fixed_pay)}, Var ${formatCurrency(o.variable_pay)})`
          : `${o.offer_code} — ${o.company_name} (${o.role_title}) | ${o.candidate_status} | Compensation hidden by candidate consent`;
        list.appendChild(li);
      });
      resultBox.appendChild(list);
    }
  } catch (err) {
    resultBox.classList.add("hidden");
    showAlert(err.message, "error");
  }
});

async function loadPendingOffers() {
  const container = document.getElementById("hr-pending-container");
  container.textContent = "Loading pending verification queue...";
  try {
    const offers = await apiFetch("/api/hr/offers/pending");
    container.textContent = "";
    if (!offers.length) {
      const p = document.createElement("p");
      p.className = "text-sm text-slate-600";
      p.textContent = "No offers awaiting verification.";
      container.appendChild(p);
      return;
    }

    offers.forEach((offer) => {
      const row = document.createElement("article");
      row.className = "rounded-lg border border-slate-200 bg-slate-50 p-4 flex flex-col md:flex-row md:items-center justify-between gap-4";

      const info = document.createElement("div");
      info.className = "space-y-1";
      const h4 = document.createElement("h4");
      h4.className = "font-bold text-slate-900";
      h4.textContent = `${offer.offer_code}: ${offer.company_name} — ${offer.role_title}`;
      const sub = document.createElement("p");
      sub.className = "text-sm text-slate-700";
      sub.textContent = `Candidate: ${offer.candidate_name} (${offer.candidate_email}) | CTC: ${formatCurrency(offer.ctc)}`;
      info.appendChild(h4);
      info.appendChild(sub);
      if (offer.is_duplicate) {
        info.appendChild(createBadge("Duplicate Document/Offer Flagged", "bg-rose-700 text-white"));
      }

      const actions = document.createElement("div");
      actions.className = "flex flex-wrap gap-2";

      const verifyBtn = document.createElement("button");
      verifyBtn.type = "button";
      verifyBtn.className = "px-3 py-1.5 rounded-md bg-emerald-700 text-white text-xs font-semibold hover:bg-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-500";
      verifyBtn.textContent = "Verify";
      verifyBtn.addEventListener("click", () => handleVerifyOffer(offer.id, "Verified"));

      const rejectBtn = document.createElement("button");
      rejectBtn.type = "button";
      rejectBtn.className = "px-3 py-1.5 rounded-md bg-slate-900 text-white text-xs font-semibold hover:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-slate-500";
      rejectBtn.textContent = "Reject";
      rejectBtn.addEventListener("click", () => handleVerifyOffer(offer.id, "Rejected"));

      const fraudBtn = document.createElement("button");
      fraudBtn.type = "button";
      fraudBtn.className = "px-3 py-1.5 rounded-md bg-rose-700 text-white text-xs font-semibold hover:bg-rose-600 focus:outline-none focus:ring-2 focus:ring-rose-500";
      fraudBtn.textContent = "Report Fraud";
      fraudBtn.addEventListener("click", () => openFraudModal(offer.id));

      actions.appendChild(verifyBtn);
      actions.appendChild(rejectBtn);
      actions.appendChild(fraudBtn);

      row.appendChild(info);
      row.appendChild(actions);
      container.appendChild(row);
    });
  } catch (err) {
    container.textContent = "";
    showAlert(err.message, "error");
  }
}

async function handleVerifyOffer(offerId, verificationStatus) {
  clearAlert();
  try {
    const updated = await apiFetch(`/api/hr/offers/${offerId}/verify`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ verification_status: verificationStatus }),
    });
    showAlert(`Offer ${updated.offer_code} marked as ${verificationStatus}.`, "success");
    loadPendingOffers();
  } catch (err) {
    showAlert(err.message, "error");
  }
}

document.getElementById("refresh-pending-btn").addEventListener("click", loadPendingOffers);

/* ---------- TRANSPARENCY & VERIFICATION TAB ---------- */

document.getElementById("verify-code-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  clearAlert();
  const code = document.getElementById("verify-code-input").value.trim();
  const resultBox = document.getElementById("verify-code-result");
  try {
    const data = await apiFetch(`/api/verify/${encodeURIComponent(code)}`);
    resultBox.classList.remove("hidden");
    resultBox.textContent = "";
    const title = document.createElement("p");
    title.className = "font-bold text-slate-900";
    title.textContent = `${data.offer_code} — ${data.verification_status}`;
    const details = document.createElement("p");
    details.className = "text-sm text-slate-700 mt-1";
    details.textContent = `Company: ${data.company_name} | Role: ${data.role_title} | Duplicate Flag: ${data.is_duplicate ? "Yes" : "No"}`;
    resultBox.appendChild(title);
    resultBox.appendChild(details);
  } catch (err) {
    resultBox.classList.add("hidden");
    showAlert(err.message, "error");
  }
});

async function loadTransparencyDashboard() {
  const tbody = document.getElementById("transparency-tbody");
  tbody.textContent = "";
  try {
    const rows = await apiFetch("/api/transparency/dashboard");
    if (!rows.length) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 6;
      td.className = "px-4 py-4 text-center text-slate-600";
      td.textContent = "No verified offers available yet.";
      tr.appendChild(td);
      tbody.appendChild(tr);
      return;
    }

    rows.forEach((row) => {
      const tr = document.createElement("tr");
      const cells = [
        { text: row.company_name, align: "text-left font-medium" },
        { text: row.role_title, align: "text-left" },
        { text: formatCurrency(row.avg_ctc), align: "text-right font-semibold" },
        { text: formatCurrency(row.min_ctc), align: "text-right" },
        { text: formatCurrency(row.max_ctc), align: "text-right" },
        { text: String(row.offer_count), align: "text-right font-semibold" },
      ];
      cells.forEach((c) => {
        const td = document.createElement("td");
        td.className = `px-4 py-2.5 ${c.align}`;
        td.textContent = c.text;
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    });
  } catch (err) {
    showAlert(err.message, "error");
  }
}

document.getElementById("refresh-transparency-btn").addEventListener("click", loadTransparencyDashboard);

/* ---------- ADMIN & FRAUD VIEW ---------- */

async function loadFraudReports() {
  const container = document.getElementById("admin-fraud-container");
  container.textContent = "Loading fraud reports...";
  try {
    const reports = await apiFetch("/api/fraud/reports");
    container.textContent = "";
    if (!reports.length) {
      const p = document.createElement("p");
      p.className = "text-sm text-slate-600";
      p.textContent = "No fraud reports filed.";
      container.appendChild(p);
      return;
    }

    reports.forEach((rep) => {
      const card = document.createElement("article");
      card.className = "rounded-lg border border-slate-200 bg-slate-50 p-4 space-y-3";

      const header = document.createElement("div");
      header.className = "flex flex-wrap items-center justify-between gap-2";
      const h4 = document.createElement("h4");
      h4.className = "font-bold text-slate-900";
      h4.textContent = `Report #${rep.id} (Offer #${rep.offer_id}) — ${rep.reason}`;
      header.appendChild(h4);
      header.appendChild(createBadge(rep.status, "bg-slate-900 text-white"));

      const ev = document.createElement("p");
      ev.className = "text-sm text-slate-700";
      ev.textContent = `Evidence: ${rep.evidence_text}`;

      card.appendChild(header);
      card.appendChild(ev);

      if (rep.appeal_text) {
        const appeal = document.createElement("p");
        appeal.className = "text-sm font-medium text-indigo-900 bg-indigo-50 p-2 rounded border border-indigo-200";
        appeal.textContent = `User Appeal: ${rep.appeal_text}`;
        card.appendChild(appeal);
      }

      if (rep.admin_decision_reason) {
        const dec = document.createElement("p");
        dec.className = "text-xs text-slate-700";
        dec.textContent = `Admin Decision Reason: ${rep.admin_decision_reason}`;
        card.appendChild(dec);
      }

      const actionBar = document.createElement("div");
      actionBar.className = "flex flex-wrap items-end gap-3 pt-2 border-t border-slate-200";

      const reasonWrap = document.createElement("div");
      reasonWrap.className = "flex-1 min-w-[220px]";
      const reasonInputId = `admin-reason-${rep.id}`;
      const reasonLabel = document.createElement("label");
      reasonLabel.setAttribute("for", reasonInputId);
      reasonLabel.className = "block text-xs font-semibold text-slate-900 mb-1";
      reasonLabel.textContent = "Mandatory Decision Reason";
      const reasonInput = document.createElement("input");
      reasonInput.id = reasonInputId;
      reasonInput.type = "text";
      reasonInput.placeholder = "Enter justification for Blacklist or Dismiss...";
      reasonInput.className = "w-full rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-600";
      reasonWrap.appendChild(reasonLabel);
      reasonWrap.appendChild(reasonInput);

      const blacklistBtn = document.createElement("button");
      blacklistBtn.type = "button";
      blacklistBtn.className = "px-3 py-1.5 rounded-md bg-rose-700 text-white text-xs font-semibold hover:bg-rose-600 focus:outline-none focus:ring-2 focus:ring-rose-500";
      blacklistBtn.textContent = "Blacklist";
      blacklistBtn.addEventListener("click", () => reviewFraudReport(rep.id, "Blacklisted", reasonInput.value));

      const dismissBtn = document.createElement("button");
      dismissBtn.type = "button";
      dismissBtn.className = "px-3 py-1.5 rounded-md bg-slate-900 text-white text-xs font-semibold hover:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-slate-500";
      dismissBtn.textContent = "Dismiss";
      dismissBtn.addEventListener("click", () => reviewFraudReport(rep.id, "Dismissed", reasonInput.value));

      actionBar.appendChild(reasonWrap);
      actionBar.appendChild(blacklistBtn);
      actionBar.appendChild(dismissBtn);
      card.appendChild(actionBar);
      container.appendChild(card);
    });
  } catch (err) {
    container.textContent = "";
    showAlert(err.message, "error");
  }
}

async function reviewFraudReport(reportId, statusValue, reasonText) {
  clearAlert();
  if (!reasonText.trim()) {
    showAlert("Please provide a mandatory decision reason before submitting.", "error");
    return;
  }
  try {
    await apiFetch(`/api/fraud/reports/${reportId}/review`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        status: statusValue,
        admin_decision_reason: reasonText.trim(),
      }),
    });
    showAlert(`Fraud report #${reportId} marked as ${statusValue}.`, "success");
    loadFraudReports();
    loadAuditLogs();
  } catch (err) {
    showAlert(err.message, "error");
  }
}

async function loadAuditLogs() {
  const tbody = document.getElementById("audit-logs-tbody");
  tbody.textContent = "";
  try {
    const logs = await apiFetch("/api/audit-logs");
    if (!logs.length) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 5;
      td.className = "px-3 py-4 text-center text-slate-600";
      td.textContent = "No audit logs recorded yet.";
      tr.appendChild(td);
      tbody.appendChild(tr);
      return;
    }

    logs.forEach((log) => {
      const tr = document.createElement("tr");
      const cells = [
        new Date(log.timestamp).toLocaleString(),
        log.offer_code,
        `${log.actor_email} (${log.actor_role})`,
        log.action,
        log.details,
      ];
      cells.forEach((text, idx) => {
        const td = document.createElement("td");
        td.className = idx === 3 ? "px-3 py-2 font-semibold text-slate-900" : "px-3 py-2 text-slate-800";
        td.textContent = text;
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    });
  } catch (err) {
    showAlert(err.message, "error");
  }
}

document.getElementById("refresh-fraud-btn").addEventListener("click", loadFraudReports);
document.getElementById("refresh-audit-btn").addEventListener("click", loadAuditLogs);

/* ---------- FRAUD REPORT MODAL ---------- */

function openFraudModal(offerId) {
  document.getElementById("fraud-offer-id").value = String(offerId);
  document.getElementById("fraud-reason").value = "";
  document.getElementById("fraud-evidence").value = "";
  els.fraudModal.showModal();
}

function closeFraudModal() {
  els.fraudModal.close();
}

document.getElementById("close-fraud-modal").addEventListener("click", closeFraudModal);
document.getElementById("cancel-fraud-modal").addEventListener("click", closeFraudModal);

document.getElementById("fraud-report-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  clearAlert();
  const payload = {
    offer_id: Number(document.getElementById("fraud-offer-id").value),
    reason: document.getElementById("fraud-reason").value.trim(),
    evidence_text: document.getElementById("fraud-evidence").value.trim(),
  };
  try {
    const report = await apiFetch("/api/fraud/report", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    closeFraudModal();
    showAlert(`Fraud report #${report.id} submitted for Admin review.`, "success");
  } catch (err) {
    showAlert(err.message, "error");
  }
});

/* ---------- INITIALIZE ---------- */
renderApp();
