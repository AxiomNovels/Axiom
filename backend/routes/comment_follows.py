"""Private comment subscriptions; all identity comes from authentication."""
from fastapi import APIRouter, Depends, HTTPException, Query, Response

from core.auth import get_current_user
from core.database import create_service_client
from routes.comment_reports import TARGETS, Target, one
from routes.reading_list_reviews import _load_viewable_list

router = APIRouter(prefix="/api/comment-follows", tags=["comment-follows"])


def load_target(client, target_type, target_id, user_id):
    comment = one(client, TARGETS[target_type], target_id)
    is_list = target_type.startswith("list_")
    review = one(client, "reading_list_reviews" if is_list else "reviews", comment["review_id"]) if target_type.endswith("reply") else comment
    if is_list:
        context, _ = _load_viewable_list(client, str(review["reading_list_id"]), user_id)
        url = f'/shared-list.html?user={context["user_id"]}&id={context["id"]}'
        title = context["name"]
    else:
        context = one(client, "novels", review["novel_id"])
        url = f'/novel.html?id={context["id"]}'
        title = context["title"]
    if not (comment.get("comment") or "").strip():
        raise HTTPException(404, "Comment is unavailable.")
    anchor = "reply" if target_type.endswith("reply") else "review"
    return {"comment": comment["comment"], "title": title, "url": f"{url}#{anchor}-{target_id}"}


@router.get("")
def list_follows(response: Response, page: int = Query(1, ge=1), auth=Depends(get_current_user)):
    user_id, _ = auth
    response.headers["Cache-Control"] = "no-store"
    client = create_service_client()
    rows = client.table("comment_follows").select("*").eq("user_id", user_id).order("created_at", desc=True).order("target_type").order("target_id").range((page - 1) * 30, page * 30).execute().data or []
    items = []
    for row in rows[:30]:
        item = {key: row[key] for key in ("target_type", "target_id", "created_at")}
        try:
            item.update(load_target(client, row["target_type"], row["target_id"], user_id))
        except HTTPException as error:
            if error.status_code != 404:
                raise
            item["unavailable"] = True
        items.append(item)
    return {"items": items, "has_more": len(rows) > 30}


@router.get("/{target_type}/{target_id}")
def follow_status(target_type: Target, target_id: int, response: Response, auth=Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    client = create_service_client()
    load_target(client, target_type, target_id, auth[0])
    rows = client.table("comment_follows").select("target_id").eq("user_id", auth[0]).eq("target_type", target_type).eq("target_id", target_id).execute().data or []
    return {"following": bool(rows)}


@router.put("/{target_type}/{target_id}")
def follow_comment(target_type: Target, target_id: int, auth=Depends(get_current_user)):
    client = create_service_client()
    load_target(client, target_type, target_id, auth[0])
    client.table("comment_follows").upsert({"user_id": auth[0], "target_type": target_type, "target_id": target_id}, on_conflict="user_id,target_type,target_id", ignore_duplicates=True).execute()
    return {"following": True}


@router.delete("/{target_type}/{target_id}")
def unfollow_comment(target_type: Target, target_id: int, auth=Depends(get_current_user)):
    # Unfollow remains available after deletion or loss of list access.
    create_service_client().table("comment_follows").delete().eq("user_id", auth[0]).eq("target_type", target_type).eq("target_id", target_id).execute()
    return {"following": False}
