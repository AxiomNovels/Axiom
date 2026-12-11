(() => {
  const query=new URLSearchParams(location.search), type=query.get("type"), id=query.get("id");
  const host=document.getElementById("report-detail"), feedback=document.getElementById("report-status");
  const date=v=>v?new Date(v).toLocaleString():"â€”";
  const node=(tag,value)=>{const n=document.createElement(tag);n.textContent=value;return n;};
  async function api(path, options={}) {
    const response=await authFetch(`${API_BASE}/api/admin/comment-reports${path}`, options);
    const data=await response.json(); if(!response.ok) throw new Error(data.detail || "Could not load report."); return data;
  }
  async function load(page=1) {
    const data=await api(`/${encodeURIComponent(type)}/${encodeURIComponent(id)}?page=${page}`);
    host.replaceChildren(); host.hidden=false; feedback.textContent="";
    const snapshot=data.items[0].snapshot;
    host.append(node("h2", snapshot.context.title || snapshot.context.name),
      node("p", `Comment type: ${type} Â· Comment ID: ${id} Â· Author: ${snapshot.author.username} (${snapshot.author.id})`),
      node("p", `Posted: ${date(snapshot.comment.created_at)} Â· Last edited at report time: ${date(snapshot.comment.updated_at)}`),
      node("h3", "Current comment"),node("p", data.current_comment?.comment || "Comment has been deleted."));
    const source=node("a", "Open original discussion");
    const list=type.startsWith("list_");
    source.href=`/${list ? "list" : "novel"}.html?id=${encodeURIComponent(snapshot.context.id)}#${type.endsWith("reply") ? "reply" : "review"}-${id}`;
    host.append(source);
    for(const report of data.items) {
      const section=node("section", ""); section.className="admin-workspace";
      section.append(node("h3", `Report #${report.id}`),node("p", `Reported by ${report.reporter_name} (${report.reporter_id}) on ${date(report.created_at)}`),
        node("p", `Reason: ${report.reason}`),node("p", report.details || "No additional details."),
        node("h4", "Comment as reported"),node("p", report.snapshot.comment.comment),
        node("p", `Last reviewed: ${date(report.reviewed_at)} Â· Reviewer: ${report.reviewed_by || "â€”"}`));
      const form=node("form", ""), label=node("label", "Review status "), select=document.createElement("select");
      for(const value of ["open","reviewed","dismissed"]) {const option=node("option",value);option.value=value;select.append(option);} select.value=report.status;label.append(select);
      const notesLabel=node("label", "Admin notes "), notes=document.createElement("textarea"); notes.rows=3;notes.maxLength=4000;notes.value=report.notes;notesLabel.append(notes);
      const save=node("button", "Save review");save.type="submit";
      form.append(label,notesLabel,save);
      form.onsubmit=async event=>{event.preventDefault();save.disabled=true;try{await api(`/${report.id}`,{method:"PATCH",headers:{"Content-Type":"application/json"},body:JSON.stringify({status:select.value,notes:notes.value})});await load(page);feedback.textContent="Review saved.";}catch(e){feedback.textContent=e.message;}finally{save.disabled=false;}};
      section.append(form); host.append(section);
    }
    const pages=document.getElementById("report-pagination");pages.replaceChildren();
    for(const [label,next] of [["Previous",page-1],["Next",page+1]]) {if(next<1 || (next>page&&!data.has_more))continue;const b=node("button",label);b.onclick=()=>load(next).catch(e=>feedback.textContent=e.message);pages.append(b);}
  }
  load().catch(e=>{feedback.textContent=e.message;host.hidden=true;});
})();
