// Dedicated voting page. Identity and eligibility are checked by the API.
let hasPendingVotes = false;
window.addEventListener("beforeunload", event => {
  if (!hasPendingVotes) return;
  event.preventDefault();
  event.returnValue = "";
});

async function loadProtagonistVotes(novelId) {
  const host = document.getElementById("protagonist-votes");
  if (!host) return;
  const node = (tag, text, className) => {
    const el = document.createElement(tag);
    if (text !== undefined) el.textContent = text;
    if (className) el.className = className;
    return el;
  };
  async function call(trait = "", method = "GET", score, revision) {
    const response = await authFetch(`${API_BASE}/api/novels/${novelId}/protagonist-votes${trait ? `/${encodeURIComponent(trait)}` : ""}`, {
      method,
      ...(score !== undefined ? { headers: { "Content-Type": "application/json" }, body: JSON.stringify({ score, revision }) } : {}),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || "Voting is temporarily unavailable.");
    return data;
  }
  try {
    let data = await call();
    host.replaceChildren();
    if (!data.eligible) {
      host.append(node("p", "The protagonist profile is currently unavailable. Voting opens after its initial values are initialized."));
      return;
    }
    const signedIn = Boolean(getAccessToken());
    const summary = node("div", undefined, "voting-summary");
    const summaryText = node("div");
    summaryText.append(node("h3", "Your take on the protagonist"), node("p", "Move a slider to rate a trait. Skip any you're unsure about."));
    const readerCount = node("span", undefined, "voting-reader-count");
    summary.append(summaryText, readerCount);
    host.append(summary);
    const locked = node("p", "Scores locked by a moderator. Your votes are still collected, but the displayed scores stay fixed until unlocked.", "voting-notice");
    host.append(locked);
    if (!signedIn) {
      const login = node("a", "Log in to vote", "voting-login");
      login.href = "/login.html";
      host.append(login);
    }
    const form = node("form", undefined, "voting-form");
    const fields = node("fieldset", undefined, "voting-traits");
    fields.disabled = !signedIn;
    fields.append(node("legend", "Rate individual traits from 0 to 100"));
    form.append(fields);
    const rows = [];
    let saving = false;
    for (const { key, name: title, prompt } of data.traits) {
      const card = node("article", undefined, "trait-vote-form");
      const heading = node("div", undefined, "vote-trait-heading");
      const description = node("div", undefined, "vote-trait-description");
      const titleNode = node("h4", title);
      titleNode.id = `vote-title-${key}`;
      card.setAttribute("aria-labelledby", titleNode.id);
      const state = node("span", undefined, "vote-trait-state");
      description.append(titleNode, state);
      const scoreLabel = node("label", "Your score", "vote-score-label");
      const input = node("input");
      input.setAttribute("aria-label", title);
      input.type = "number"; input.min = "0"; input.max = "100"; input.step = "1";
      input.inputMode = "numeric";
      input.placeholder = "—";
      input.value = data.my_votes[key] ?? "";
      scoreLabel.append(input, node("span", "/ 100"));
      heading.append(description, scoreLabel);
      const scale = node("div", undefined, "vote-scale");
      const slider = node("input", undefined, "vote-slider");
      slider.type = "range"; slider.min = "0"; slider.max = "100"; slider.step = "1";
      slider.setAttribute("aria-label", `${title} slider`);
      const ends = node("div", undefined, "vote-scale-labels");
      ends.append(node("span", "0"), node("span", "50"), node("span", "100"));
      scale.append(slider, ends);
      const meta = node("div", undefined, "vote-trait-meta");
      const current = node("span", undefined, "vote-current");
      const currentLabel = node("span", "Profile score ");
      currentLabel.append(current);
      const remove = node("button", "Clear vote", "vote-remove");
      remove.type = "button";
      remove.setAttribute("aria-label", `Clear ${title} vote`);
      meta.append(currentLabel, remove);
      card.append(heading, scale, meta);
      if (prompt) {
        const guide = node("details", undefined, "vote-trait-guide");
        guide.append(node("summary", "Scoring guide"), node("p", prompt));
        card.append(guide);
      }
      rows.push({ key, card, input, slider, state, current, remove });
      input.addEventListener("input", edit);
      slider.addEventListener("input", () => { input.value = slider.value; edit(); });
      // Clicking the untouched midpoint still explicitly chooses a score of 50.
      slider.addEventListener("click", () => {
        if (input.value !== "" || input.validity.badInput) return;
        input.value = slider.value;
        edit();
      });
      remove.addEventListener("click", () => { input.value = ""; edit(); });
      fields.append(card);
    }
    const actions = node("div", undefined, "voting-actions");
    const progress = node("p", undefined, "voting-progress");
    const actionButtons = node("div", undefined, "voting-action-buttons");
    const reset = node("button", "Discard changes", "vote-reset"); reset.type = "button";
    const save = node("button", "Save changes", "vote-save"); save.type = "submit";
    const feedback = node("p", "", "voting-feedback");
    feedback.setAttribute("role", "status"); feedback.setAttribute("aria-live", "polite");
    actionButtons.append(reset, save);
    actions.append(progress, actionButtons, feedback);
    if (signedIn) form.append(actions);
    host.append(form);
    const help = node("details", undefined, "voting-explanation");
    help.append(node("summary", "How your vote shapes the profile"), node("p", "Each unlocked score averages the saved default and one vote per reader. You can update or clear your vote at any time. Changes take effect when you save. Locked profiles collect votes without changing their scores."));
    host.append(help);

    const valueOf = row => row.input.value === "" && !row.input.validity.badInput ? undefined : Number(row.input.value);
    const changed = row => row.input.validity.badInput || valueOf(row) !== data.my_votes[row.key];
    function edit() {
      feedback.textContent = "";
      update();
    }
    function update() {
      let pending = 0;
      let rated = 0;
      for (const row of rows) {
        const value = valueOf(row);
        const dirty = changed(row);
        const valid = row.input.validity.valid;
        if (dirty) pending++;
        if (value !== undefined) rated++;
        row.slider.value = valid && value !== undefined ? value : 50;
        row.slider.style.setProperty("--score", `${row.slider.value}%`);
        row.slider.setAttribute("aria-valuetext", value === undefined ? "Not rated. Move to choose a score." : `${row.slider.value} out of 100`);
        row.card.classList.toggle("is-unrated", value === undefined);
        row.card.classList.toggle("is-dirty", dirty);
        row.state.textContent = !valid ? "Choose a whole number from 0 to 100" : dirty
          ? value === undefined ? "Vote will be removed" : "Unsaved"
          : value === undefined ? "Not rated" : "Saved";
        row.current.textContent = data.profile[row.key] ?? "—";
        row.remove.disabled = saving || value === undefined;
      }
      hasPendingVotes = pending > 0;
      readerCount.textContent = `${data.voter_count} reader${data.voter_count === 1 ? "" : "s"} voted`;
      locked.hidden = !data.scores_locked;
      progress.textContent = pending ? `${pending} unsaved change${pending === 1 ? "" : "s"}` : `${rated} of ${rows.length} traits rated`;
      save.disabled = saving || !pending;
      reset.disabled = saving || !pending;
    }
    reset.addEventListener("click", () => {
      for (const row of rows) row.input.value = data.my_votes[row.key] ?? "";
      feedback.textContent = "Changes discarded.";
      update();
    });
    form.addEventListener("submit", async event => {
      event.preventDefault();
      if (saving || !hasPendingVotes || !form.reportValidity()) return;
      const pending = rows.filter(changed);
      const revision = data.revision;
      saving = true;
      fields.disabled = true;
      form.setAttribute("aria-busy", "true");
      feedback.textContent = "Saving changes…";
      save.textContent = "Saving…";
      update();
      let saved = 0;
      try {
        // Keep successful responses so a partial failure retries only remaining changes.
        for (const row of pending) {
          const value = valueOf(row);
          data = await call(row.key, value === undefined ? "DELETE" : "PUT", value, revision);
          saved++;
        }
        feedback.textContent = `Changes saved. ${data.scores_locked ? "Locked scores unchanged." : "Profile recalculated."}`;
      } catch (error) {
        feedback.textContent = `${saved ? `${saved} change${saved === 1 ? "" : "s"} saved. ` : ""}${error.message} Your remaining changes are still here.`;
      } finally {
        saving = false;
        fields.disabled = !signedIn;
        form.removeAttribute("aria-busy");
        save.textContent = "Save changes";
        update();
      }
    });
    update();
  } catch (error) {
    host.replaceChildren(node("p", error.message));
    const retry = node("button", "Retry voting"); retry.type = "button";
    retry.addEventListener("click", () => loadProtagonistVotes(novelId)); host.append(retry);
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  const novelId = new URLSearchParams(location.search).get("id");
  const host = document.getElementById("protagonist-votes");
  if (!novelId || !/^\d+$/.test(novelId)) {
    document.getElementById("voting-title").textContent = "No novel selected";
    host.textContent = "Open a novel and choose Vote on traits to get started.";
    return;
  }
  document.getElementById("vote-back").href = `/novel.html?id=${encodeURIComponent(novelId)}`;
  try {
    const response = await fetch(`${API_BASE}/api/novels/${novelId}`);
    if (!response.ok) throw new Error("This novel could not be loaded. Go back to the novel and try again.");
    const novel = await response.json();
    document.getElementById("voting-title").textContent = novel.title;
    document.getElementById("voting-author").textContent = novel.author ? `by ${novel.author}` : "";
    document.title = `Vote on ${novel.title} | Axiom`;
    await loadProtagonistVotes(novelId);
  } catch (error) {
    document.getElementById("voting-title").textContent = "Voting unavailable";
    host.textContent = error.message;
  }
});
