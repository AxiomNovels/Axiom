"""Isolated browser checks for private follow management and shared controls."""
import json
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest
from playwright.sync_api import expect


@pytest.fixture(scope="module")
def frontend():
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(Path(__file__).resolve().parents[2] / "frontend/public")))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()
    thread.join()


def setup_api(page):
    state = {"following": True, "methods": [], "fail": False}
    page.add_init_script("localStorage.setItem('axiomSession', JSON.stringify({access_token:'test'})); localStorage.setItem('axiomUser', JSON.stringify({id:'reader',user_metadata:{username:'Reader'}}));")
    page.route("**/runtime-config.js", lambda r: r.fulfill(content_type="application/javascript", body='window.AXIOM_RUNTIME_CONFIG={apiBase:"http://localhost:8000",analyticsEnabled:false};'))
    def handle(route):
        path = route.request.url.split("/api/", 1)[-1]
        data = {}
        status = 200
        if path.startswith("comment-follows/"):
            state["methods"].append(route.request.method)
            if route.request.method == "DELETE":
                if state["fail"]:
                    status = 503
                    data = {"detail": "Try again"}
                else:
                    state["following"] = False
            elif route.request.method == "PUT":
                state["following"] = True
            if status == 200:
                data = {"following": state["following"]}
        elif path.startswith("comment-follows"):
            data = {"items": [{"target_type": "novel_review", "target_id": 1, "created_at": "today", "title": "Test Novel", "comment": "<script>unsafe()</script>", "url": "/novel.html?id=1#review-1"}, {"target_type": "list_reply", "target_id": 2, "created_at": "today", "unavailable": True}] if state["following"] else [], "has_more": False}
        elif path == "admin/me":
            data = {"special": False}
        elif path.startswith("inbox"):
            data = {"items": [], "unread_count": 0}
        elif path.startswith("friendships"):
            data = {"items": [], "incoming": [], "outgoing": [], "friends": []}
        route.fulfill(status=status, content_type="application/json", body=json.dumps(data))
    page.route("**/api/**", handle)
    return state


def test_private_management_and_failed_unfollow(page, frontend):
    state = setup_api(page)
    page.goto(frontend + "/followed-comments.html")
    expect(page.get_by_role("heading", name="Test Novel")).to_be_visible()
    expect(page.get_by_text("<script>unsafe()</script>", exact=True)).to_be_visible()
    expect(page.get_by_role("heading", name="Comment unavailable")).to_be_visible()
    assert page.locator(".followed-comment-card script").count() == 0
    state["fail"] = True
    page.get_by_role("button", name="Unfollow", exact=True).first.click()
    expect(page.get_by_role("status")).to_contain_text("Couldn't unfollow")
    expect(page.get_by_role("button", name="Unfollow", exact=True).first).to_be_enabled()
    state["fail"] = False
    page.get_by_role("button", name="Unfollow", exact=True).first.click()
    expect(page.get_by_role("status")).to_contain_text("aren't following")
    expect(page.locator('.account-popover a[href="/followed-comments.html"]')).to_have_text("Followed comments")


def test_shared_follow_control_reads_and_toggles_state(page, frontend):
    state = setup_api(page)
    page.goto(frontend + "/followed-comments.html")
    page.evaluate("""() => {
      const menu = document.createElement('details');
      const summary = document.createElement('summary');
      summary.textContent = 'Test comment menu';
      menu.append(summary, createCommentFollowButton('novel','review',1));
      document.querySelector('main').append(menu);
    }""")
    page.get_by_text("Test comment menu", exact=True).click()
    button = page.get_by_role("button", name="Unfollow comment", exact=True)
    expect(button).to_be_enabled()
    button.click()
    expect(page.get_by_role("button", name="Follow comment", exact=True)).to_have_attribute("aria-pressed", "false")
    page.get_by_role("button", name="Follow comment", exact=True).click()
    expect(page.get_by_role("button", name="Unfollow comment", exact=True)).to_have_attribute("aria-pressed", "true")
    assert state["methods"] == ["GET", "DELETE", "PUT"]


def test_comment_menu_closes_only_on_outside_click(page, frontend):
    setup_api(page)
    page.goto(frontend + "/followed-comments.html")
    page.evaluate("""() => {
      const menu = document.createElement('details');
      menu.className = 'review-more-actions';
      const summary = document.createElement('summary');
      summary.textContent = 'Comment options';
      const panel = document.createElement('div');
      panel.className = 'review-more-menu';
      panel.append(createCommentFollowButton('list', 'reply', 2), createCommentReportButton('list', 'reply', 2));
      menu.append(summary, panel);
      document.querySelector('main').append(menu);
    }""")
    menu = page.locator('.review-more-actions')
    page.get_by_text('Comment options', exact=True).click()
    follow = page.get_by_role('button', name='Unfollow comment', exact=True)
    expect(follow).to_be_enabled()
    follow.click()
    expect(page.get_by_role('button', name='Follow comment', exact=True)).to_be_visible()
    expect(menu).to_have_attribute('open', '')
    page.get_by_role('heading', name='Followed comments', exact=True).click()
    expect(menu).not_to_have_attribute('open', '')
    page.get_by_text('Comment options', exact=True).click()
    expect(page.get_by_role('button', name='Report', exact=True)).to_be_visible()
    page.get_by_role('button', name='Report', exact=True).click()
    expect(page.get_by_role('dialog')).to_be_visible()
    expect(menu).not_to_have_attribute('open', '')
