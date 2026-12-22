# Followed comments and like notifications

Apply `database/comment_follows.sql` after `database/comment_notifications.sql`,
`database/notification_email.sql`, `database/admin_hub.sql`, and the existing
novel/list review, reply, like, visibility, friendship, and inbox schemas.
All four like tables must exist: `review_likes`, `review_reply_likes`,
`reading_list_review_likes`, and `reading_list_review_reply_likes`.
Then deploy the backend and frontend together. The migration is transactional
and repeatable, with no historical notification backfill. Reapply this migration
last if rerunning the older notification migrations, since it extends their functions.

Use **Follow comment** in a comment's actions menu, including your own comments.
Following covers replies anywhere beneath that comment. Following a reply covers
that reply's descendants. The profile hover menu links to **Followed comments**,
a private, paginated list with discussion links and Unfollow controls.
Deleted comments and inaccessible lists display only an unavailable message and
remain removable. Subscriptions contain identifiers only, never comment snapshots.
Only authenticated, server-authorized requests can access subscriptions; no public
profile endpoint exposes them and direct browser table access is revoked.

New replies notify existing recipients and followers once per recipient, even
when they follow multiple ancestors or authored the parent. Self-notifications
and banned senders/recipients are suppressed. Current list visibility and accepted
friendships are checked before writing notices. Edits and deletions are silent.
New likes on all four comment types notify their author. Duplicate inserts and
request retries are silent; unliking is silent. Unliking and liking again creates
a new like and a new notification. Notifications use the existing inbox and email
outbox, with transaction rollback and retry behavior preserved.

Email requires the existing worker configuration: `RESEND_API_KEY`, a verified
sender via `SMTP_FROM_ADDRESS`, and `FRONTEND_ORIGIN`. The worker also supports
the existing Resend SMTP settings. No new email provider is introduced. Recipients
must have a verified email address; the worker resolves their current address.
Reading-list email copies use generic text so private list titles stay in Axiom.
Messages already queued remain deliverable if visibility changes later, matching
existing reply notices; opening the discussion still requires current access.

Verify with `npm.cmd run test:sql --prefix tests` and
`backend\.venv\Scripts\python.exe -m pytest -c tests\pytest.ini tests\unit\test_comment_follows.py`.
