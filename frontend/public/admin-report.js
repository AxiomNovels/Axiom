(() => {
  const query = new URLSearchParams(location.search);
  const type = query.get("type"), id = query.get("id");
  const host = document.getElementById("report-detail");
  const feedback = document.getElementById("report-status");
  const pages = document.getElementById("report-pagination");
  const reasons = { spam: "Spam", harassment: "Harassment", hate: "Hate or abusive content", spoilers: "Unmarked spoilers", other: "Other" };
  const types = { novel_review: "Novel comment", novel_reply: "Novel reply", list_review: "List comment", list_reply: "List reply" };
  const date = value => value ? new Date(value).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "Not yet";
  function node(tag, value, className) {
    const element = document.createElement(tag);
    if (value !== undefined) element.textContent = value;
    if (className) element.className = className;
    return element;
  }
  function message(copy, error = false) {
    feedback.textContent = copy;
    feedback.classList.toggle("error", error);
  }
  async function api(path, options = {}) {
    const response = await authFetch(`${API_BASE}/api/admin/comment-reports${path}`, options);
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Could not load report.");
    return data;
  }
  function identity(label, name, id) {
    const detail = node("div");
    detail.append(node("dt", label), node("dd", name));
    if (id) detail.append(node("dd", id, "report-id"));
    return detail;
  }
  async function load(page = 1) {
    host.setAttribute("aria-busy", "true");
    try {
      const data = await api(`/${encodeURIComponent(type)}/${encodeURIComponent(id)}?page=${page}`);
      host.replaceChildren();
      pages.replaceChildren();
      host.hidden = false;
      message("");
      if (!data.items.length) {
        host.append(node("p", "No reports found for this comment.", "report-empty"));
        return;
      }
      const snapshot = data.items[0].snapshot;
      const context = node("section", undefined, "report-context");
      const heading = node("div", undefined, "report-section-heading");
      const title = node("div");
      title.append(node("p", types[type] || "Comment", "eyebrow"), node("h2", snapshot.context.title || snapshot.context.name || "Discussion"));
      const source = node("a", "Open discussion ↗", "report-source");
      source.href = `/${type.startsWith("list_") ? "list" : "novel"}.html?id=${encodeURIComponent(snapshot.context.id)}#${type.endsWith("reply") ? "reply" : "review"}-${encodeURIComponent(id)}`;
      heading.append(title, source);
      const meta = node("dl", undefined, "report-metadata");
      meta.append(identity("Comment author", snapshot.author.username, snapshot.author.id), identity("Posted", date(snapshot.comment.created_at)), identity("Last edited at report time", snapshot.comment.updated_at ? date(snapshot.comment.updated_at) : "Not edited"), identity("Comment ID", id));
      context.append(heading, meta, node("h3", "Current comment", "report-label"), node("blockquote", data.current_comment?.comment ?? "Comment has been deleted.", `report-quote${data.current_comment ? "" : " is-deleted"}`));
      host.append(context, node("h2", "Reader reports", "report-list-heading"));
      for (const report of data.items) {
        const section = node("section", undefined, "report-review-card");
        const top = node("div", undefined, "report-section-heading");
        top.append(node("h3", `Report #${report.id}`), node("span", report.status[0].toUpperCase() + report.status.slice(1), `report-badge is-${report.status}`));
        const byline = node("p", `Reported by ${report.reporter_name} · ${date(report.created_at)}`, "report-byline");
        const reason = node("div", undefined, "report-reason");
        reason.append(node("span", "Reason", "report-label"), node("strong", reasons[report.reason] || report.reason), node("p", report.details || "No additional details provided."));
        const audit = node("details", undefined, "report-audit");
        const auditMeta = node("dl", undefined, "report-metadata");
        auditMeta.append(identity("Reporter ID", report.reporter_id), identity("Last reviewed", date(report.reviewed_at)), identity("Reviewer ID", report.reviewed_by || "Not yet assigned"));
        audit.append(node("summary", "Review history & account IDs"), auditMeta);
        const form = node("form", undefined, "report-review-form");
        const label = node("label", "Review status");
        const select = document.createElement("select");
        for (const [value, title] of [["open", "Open"], ["reviewed", "Reviewed"], ["dismissed", "Dismissed"]]) {
          const option = node("option", title); option.value = value; select.append(option);
        }
        select.value = report.status;
        label.append(select);
        const notesLabel = node("label", "Admin notes");
        const notes = document.createElement("textarea");
        notes.rows = 3; notes.maxLength = 4000; notes.value = report.notes || "";
        notes.placeholder = "Add context for the next admin reviewing this report…";
        notesLabel.append(notes);
        const footer = node("div", undefined, "report-review-footer");
        const save = node("button", "Save review", "admin-primary");
        save.type = "submit";
        const status = node("p", "", "report-feedback");
        status.setAttribute("role", "status");
        footer.append(status, save);
        form.append(label, notesLabel, footer);
        form.onsubmit = async event => {
          event.preventDefault(); save.disabled = true; save.textContent = "Saving…";
          status.textContent = ""; status.classList.remove("error");
          try {
            await api(`/${report.id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status: select.value, notes: notes.value }) });
            await load(page);
            message("Review saved.");
          } catch (error) { status.textContent = error.message; status.classList.add("error"); }
          finally { save.disabled = false; save.textContent = "Save review"; }
        };
        section.append(top, byline, reason, node("h4", "Comment as reported", "report-label"), node("blockquote", report.snapshot.comment.comment, "report-quote"), audit, form);
        host.append(section);
      }
      for (const [label, next] of [["Previous", page - 1], ["Next", page + 1]]) {
        if (next < 1 || (next > page && !data.has_more)) continue;
        const button = node("button", label); button.type = "button";
        button.onclick = async () => {
          button.disabled = true;
          try { await load(next); host.scrollIntoView({ block: "start" }); }
          catch (error) { message(error.message, true); }
          finally { button.disabled = false; }
        };
        pages.append(button);
      }
      if (page > 1 || data.has_more) pages.prepend(node("span", `Page ${page}`));
    } finally { host.setAttribute("aria-busy", "false"); }
  }
  if (!types[type] || !id) message("Choose a comment from the report hub to view its reports.");
  else load().catch(error => { message(error.message, true); host.hidden = true; });
})();
