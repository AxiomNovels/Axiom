"""Comment reports: authenticated submission and SPECIAL-only moderation."""
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from core.auth import get_current_user
from core.database import create_service_client
from routes.admin import require_special
from routes.reading_list_reviews import _load_viewable_list

router = APIRouter(prefix="/api", tags=["comment-reports"])
TARGETS = {"novel_review": "reviews", "novel_reply": "review_replies",
           "list_review": "reading_list_reviews", "list_reply": "reading_list_review_replies"}
Target = Literal["novel_review", "novel_reply", "list_review", "list_reply"]

class ReportCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    target_type: Target
    target_id: int = Field(gt=0)
    reason: Literal["spam", "harassment", "hate", "spoilers", "other"]
    details: str = Field(default="", max_length=2000)

class ReportUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    status: Literal["open", "reviewed", "dismissed"]
    notes: str = Field(default="", max_length=4000)

def one(client, table, row_id):
    rows = client.table(table).select("*").eq("id", row_id).limit(1).execute().data or []
    if not rows:
        raise HTTPException(404, "Comment or report not found.")
    return rows[0]

def identity(client, user_id):
    rows = client.table("profiles").select("id, username").eq("id", user_id).limit(1).execute().data or []
    return rows[0] if rows else {"id": user_id, "username": "Deleted account"}

@router.post("/comment-reports", status_code=201)
def submit_report(payload: ReportCreate, auth=Depends(get_current_user)):
    user_id, _ = auth
    client = create_service_client()
    comment = one(client, TARGETS[payload.target_type], payload.target_id)
    is_list = payload.target_type.startswith("list_")
    review = one(client, "reading_list_reviews" if is_list else "reviews", comment["review_id"]) if payload.target_type.endswith("reply") else comment
    if is_list:
        _load_viewable_list(client, str(review["reading_list_id"]), user_id)
    if not (comment.get("comment") or "").strip():
        raise HTTPException(400, "This review has no comment to report.")
    snapshot = {"comment": comment, "review": review,
                "author": identity(client, comment["user_id"])}
    context = one(client, "reading_lists" if is_list else "novels", review["reading_list_id" if is_list else "novel_id"])
    snapshot["context"] = {k: context[k] for k in ("id", "name" if is_list else "title")}
    try:
        client.table("comment_reports").insert({**payload.model_dump(), "reporter_id": user_id,
            "reporter_name": identity(client, user_id)["username"], "snapshot": snapshot}).execute()
    except Exception as error:
        if "23505" in str(error) or "duplicate key" in str(error):
            return {"message": "You have already reported this comment."}
        raise HTTPException(503, "Report could not be saved. Please try again.") from error
    return {"message": "Report submitted. An admin will review it."}

@router.get("/admin/comment-reports")
def report_list(page: int = Query(1, ge=1), admin=Depends(require_special)):
    rows = admin[1].table("comment_report_summary").select("*").order("last_reported_at", desc=True).range((page-1)*30, page*30).execute().data or []
    return {"items": rows[:30], "has_more": len(rows)>30}

@router.get("/admin/comment-reports/{target_type}/{target_id}")
def report_detail(target_type: Target, target_id: int, page: int = Query(1, ge=1), admin=Depends(require_special)):
    client = admin[1]
    rows = client.table("comment_reports").select("*").eq("target_type", target_type).eq("target_id", target_id).order("created_at", desc=True).range((page-1)*30, page*30).execute().data or []
    if not rows:
        raise HTTPException(404, "Reports not found.")
    current = client.table(TARGETS[target_type]).select("*").eq("id", target_id).limit(1).execute().data or []
    return {"items": rows[:30], "has_more": len(rows)>30, "current_comment": current[0] if current else None}

@router.patch("/admin/comment-reports/{report_id}")
def update_report(report_id: int, payload: ReportUpdate, admin=Depends(require_special)):
    from datetime import datetime, timezone
    one(admin[1], "comment_reports", report_id)
    admin[1].table("comment_reports").update({**payload.model_dump(), "reviewed_by": admin[0],
        "reviewed_at": datetime.now(timezone.utc).isoformat()}).eq("id", report_id).execute()
    return {"message": "Report updated."}
