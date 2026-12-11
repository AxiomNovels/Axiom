(() => {
  let page = 1;
  const host = document.getElementById("reports-results");
  const pages = document.getElementById("reports-pages");
  const feedback = document.getElementById("reports-status");
  const date = value => value ? new Date(value).toLocaleString() : "â€”";
  function text(tag, value) { const node = document.createElement(tag); node.textContent = value; return node; }
  function button(label, callback) {
    const node = text("button", label); node.type = "button";
    node.onclick = async () => { node.disabled = true; try { await callback(); } catch(e) { feedback.textContent=e.message; } finally { node.disabled=false; } };
    return node;
  }
  function pagination(hasMore, load, current) {
    pages.replaceChildren();
    if(current > 1) pages.append(button("Previous", () => load(current-1)));
    pages.append(text("span", `Page ${current}`));
    if(hasMore) pages.append(button("Next", () => load(current+1)));
  }
  async function list(next = 1) {
    feedback.textContent = "Loading reportsâ€¦";
    const data = await request(`/comment-reports?page=${next}`); page=next;
    host.replaceChildren(); feedback.textContent = data.items.length ? "" : "No reported comments.";
    for(const row of data.items) {
      const card = text("article", ""); card.className="admin-workspace";
      const snap=row.snapshot;
      card.append(text("h3", `${snap.author.username} Â· ${snap.context.title || snap.context.name}`),
        text("p", `${row.report_count} reports Â· ${row.open_count} open Â· Latest: ${date(row.last_reported_at)}`));
      const link=text("a", snap.comment.comment);
      link.href=`/admin-report.html?type=${encodeURIComponent(row.target_type)}&id=${row.target_id}`;
      card.append(link); host.append(card);
    }
    pagination(data.has_more, list, page);
  }
  document.getElementById("reports-tab").onclick = async () => {
    for(const name of ["users","novels","home","definition","deletion","analytics","reports"]) {
      document.getElementById(`${name}-panel`).hidden=name!=="reports";
      document.getElementById(`${name}-tab`).setAttribute("aria-pressed", String(name==="reports"));
    }
    try { await list(); } catch(e) { feedback.textContent=e.message; }
  };
  document.getElementById("reports-refresh").onclick=async()=>{try{await list(page);}catch(e){feedback.textContent=e.message;}};
})();
