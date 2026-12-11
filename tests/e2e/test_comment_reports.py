"""Isolated report UI checks; no live database writes."""
import json
from test_protagonist_voting import frontend
from playwright.sync_api import expect


def test_report_dialog_submits_reason_and_comment_identity(page, frontend):
    page.route("**/runtime-config.js", lambda route: route.fulfill(content_type="application/javascript", body='window.AXIOM_RUNTIME_CONFIG={apiBase:"http://localhost:8000",analyticsEnabled:false};'))
    page.route("**/api/**", lambda route: route.fulfill(status=404, json={"detail":"Not found"}))
    writes=[]
    def submit(route):
        writes.append(route.request.post_data_json)
        route.fulfill(json={"message": "Report submitted."}, status=201)
    page.route("**/api/comment-reports", submit)
    page.goto(frontend+"/admin-report.html")
    page.evaluate("""() => { const menu=document.createElement('details'); menu.open=true; menu.append(createCommentReportButton('novel','reply',42)); document.body.append(menu); }""")
    page.get_by_role("button", name="Report", exact=True).click()
    page.get_by_label("Reason", exact=True).select_option("harassment")
    page.get_by_label("Additional details").fill("Repeated insults")
    page.get_by_role("button", name="Submit report").click()
    expect(page.get_by_role("dialog").get_by_role("status")).to_have_text("Report submitted.")
    assert writes==[{"target_type":"novel_reply","target_id":42,"reason":"harassment","details":"Repeated insults"}]
    page.get_by_role("button", name="Close", exact=True).click()
    expect(page.get_by_role("dialog")).to_have_count(0)


def test_admin_details_show_snapshot_and_save_review(page, frontend):
    page.route("**/runtime-config.js", lambda route: route.fulfill(content_type="application/javascript", body='window.AXIOM_RUNTIME_CONFIG={apiBase:"http://localhost:8000",analyticsEnabled:false};'))
    report={"id":7,"reporter_id":"reader","reporter_name":"Reader","created_at":"2026-12-01T12:00:00Z","reason":"spam","details":"Repeated ads","status":"open","notes":"","reviewed_at":None,"reviewed_by":None,
            "snapshot":{"context":{"id":8,"title":"Book"},"author":{"id":"author","username":"Writer"},"comment":{"id":4,"comment":"Saved offending comment","created_at":"2026-12-01T10:00:00Z"}}}
    writes=[]
    def api(route):
        if route.request.method=="PATCH":
            writes.append(route.request.post_data_json)
            report.update(writes[-1])
            route.fulfill(json={"message":"Report updated."})
        else:
            route.fulfill(json={"items":[report],"has_more":False,"current_comment":None})
    page.route("**/api/**", api)
    page.goto(frontend+"/admin-report.html?type=novel_review&id=4")
    expect(page.get_by_text("Saved offending comment",exact=True)).to_be_visible()
    expect(page.get_by_text("Comment has been deleted.",exact=True)).to_be_visible()
    page.get_by_label("Review status").select_option("dismissed")
    page.get_by_label("Admin notes").fill("Reviewed evidence")
    page.get_by_role("button",name="Save review").click()
    expect(page.locator("#report-status")).to_have_text("Review saved.")
    assert writes==[{"status":"dismissed","notes":"Reviewed evidence"}]
