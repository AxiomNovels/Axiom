(() => {
  const list = document.querySelector("[data-follow-list]");
  const status = document.querySelector("[data-follow-status]");
  const previous = document.querySelector("[data-follow-previous]");
  const next = document.querySelector("[data-follow-next]");
  let page = 1;
  async function load() {
    if (!getAccessToken()) { window.location.href = "/login.html"; return; }
    previous.disabled = next.disabled = true;
    status.textContent = "Loading followed comments...";
    try {
      const response = await authFetch(`${API_BASE}/api/comment-follows?page=${page}`);
      if (response.status === 401) { window.location.href = "/login.html"; return; }
      if (!response.ok) throw new Error("Couldn't load followed comments. Please try again.");
      const result = await response.json();
      list.replaceChildren();
      status.textContent = result.items.length ? `Page ${page} · Private to you` : "You aren't following any comments on this page.";
      for (const item of result.items) {
        const card = document.createElement("article");
        card.className = "followed-comment-card";
        card.classList.toggle("is-unavailable", Boolean(item.unavailable));
        const label = document.createElement("p");
        label.className = "followed-comment-label";
        label.textContent = item.unavailable ? "Unavailable discussion" : "Following this conversation";
        const heading = document.createElement("h2");
        heading.textContent = item.unavailable ? "Comment unavailable" : item.title;
        const text = document.createElement("p");
        text.className = "followed-comment-text";
        text.textContent = item.unavailable ? "This comment was removed or you no longer have access." : item.comment;
        card.append(label, heading, text);
        const actions = document.createElement("div");
        actions.className = "followed-comment-actions";
        if (item.url) {
          const link = document.createElement("a");
          link.href = item.url;
          link.textContent = "View discussion";
          actions.append(link);
        }
        const remove = document.createElement("button");
        remove.type = "button";
        remove.textContent = "Unfollow";
        remove.addEventListener("click", async () => {
          remove.disabled = true;
          try {
            const response = await authFetch(`${API_BASE}/api/comment-follows/${item.target_type}/${item.target_id}`, { method: "DELETE" });
            if (!response.ok) throw new Error("Couldn't unfollow this comment. Please try again.");
            await load();
          } catch (error) { status.textContent = error.message; remove.disabled = false; }
        });
        actions.append(remove);
        card.append(actions);
        list.append(card);
      }
      previous.hidden = page === 1;
      next.hidden = !result.has_more;
    } catch (error) { status.textContent = error.message; }
    finally { previous.disabled = next.disabled = false; }
  }
  previous.addEventListener("click", () => { page--; load(); });
  next.addEventListener("click", () => { page++; load(); });
  load();
})();
