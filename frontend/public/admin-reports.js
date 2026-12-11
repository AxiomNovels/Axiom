(() => {
  let page = 1;
  let version = 0;
  const host = document.getElementById("reports-results");
  const pages = document.getElementById("reports-pages");
  const feedback = document.getElementById("reports-status");
  const refresh = document.getElementById("reports-refresh");
  const date = value => value ? new Date(value).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "Unknown";
  const types = { novel_review: "Novel comment", novel_reply: "Novel reply", list_review: "List comment", list_reply: "List reply" };
  function text(tag, value, className) {
    const node = document.createElement(tag); node.textContent = value;
    if (className) node.className = className;
    return node;
  }
  function button(label, callback) {
    const node = text("button", label); node.type = "button";
    node.onclick = async () => {
      node.disabled = true;
      try { await callback(); }
      catch (error) { feedback.textContent = error.message; feedback.classList.add("error"); }
      finally { node.disabled = false; }
    };
    return node;
  }
  async function list(next = 1) {
    const current = ++version;
    feedback.textContent = "Loading reports…";
    feedback.classList.remove("error");
    host.setAttribute("aria-busy", "true");
    refresh.disabled = true;
    try {
      const data = await request(`/comment-reports?page=${next}`);
      if (current !== version) return;
      page = next;
      host.replaceChildren(); pages.replaceChildren(); feedback.textContent = "";
      if (!data.items.length) {
        const empty = text("div", "", "report-empty");
        empty.append(text("span", "✓", "report-empty-mark"), text("h3", "All quiet here"), text("p", "No reported comments on this page. New reports will appear here when readers send them."));
        host.append(empty);
      }
      for (const row of data.items) {
        const card = text("article", "", "report-queue-card");
        const snap = row.snapshot;
        const header = text("div", "", "report-section-heading");
        const title = text("div", "");
        title.append(text("p", types[row.target_type] || "Comment", "eyebrow"), text("h3", snap.context.title || snap.context.name || "Discussion"));
        header.append(title, text("span", row.open_count ? `${row.open_count} open` : "No open reports", `report-badge ${row.open_count ? "is-open" : "is-reviewed"}`));
        const quote = text("blockquote", snap.comment.comment, "report-quote report-preview");
        const footer = text("div", "", "report-queue-footer");
        const meta = text("div", "", "report-queue-meta");
        meta.append(text("span", `By ${snap.author.username}`), text("span", `${row.report_count} ${row.report_count === 1 ? "report" : "reports"} · Latest ${date(row.last_reported_at)}`));
        const link = text("a", "Review reports →", "report-source");
        link.href = `/admin-report.html?type=${encodeURIComponent(row.target_type)}&id=${encodeURIComponent(row.target_id)}`;
        link.setAttribute("aria-label", `Review reports for ${snap.author.username}'s comment on ${snap.context.title || snap.context.name || "discussion"}`);
        footer.append(meta, link);
        card.append(header, quote, footer); host.append(card);
      }
      if (page > 1) pages.append(button("Previous", () => list(page - 1)));
      if (page > 1 || data.has_more) pages.append(text("span", `Page ${page}`));
      if (data.has_more) pages.append(button("Next", () => list(page + 1)));
    } finally {
      if (current === version) { host.setAttribute("aria-busy", "false"); refresh.disabled = false; }
    }
  }
  document.getElementById("reports-tab").onclick = async () => {
    for (const name of ["users", "novels", "home", "definition", "deletion", "analytics", "reports"]) {
      document.getElementById(`${name}-panel`).hidden = name !== "reports";
      document.getElementById(`${name}-tab`).setAttribute("aria-pressed", String(name === "reports"));
    }
    document.getElementById("vote-workspace").hidden = true;
    try { await list(); }
    catch (error) { feedback.textContent = error.message; feedback.classList.add("error"); }
  };
  refresh.onclick = async () => {
    try { await list(page); }
    catch (error) { feedback.textContent = error.message; feedback.classList.add("error"); }
  };
  // Keep the return link from a report in the reports workspace after access is checked.
  if (location.hash === "#reports") {
    const content = document.getElementById("admin-content");
    const openReports = () => document.getElementById("reports-tab").click();
    if (!content.hidden) openReports();
    else {
      const observer = new MutationObserver(() => {
        if (!content.hidden) { observer.disconnect(); openReports(); }
      });
      observer.observe(content, { attributes: true, attributeFilter: ["hidden"] });
    }
  }
})();
