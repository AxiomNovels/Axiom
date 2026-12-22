
## Comment reports
Run `comment_reports.sql` after `admin_hub.sql` and all novel/reading-list review and reply migrations. Reports retain comment/author/context snapshots and reporter identifiers after source deletion for moderation. Only the backend service role can access reports; admin endpoints require SPECIAL access. One report per account per comment is allowed. The report hub groups reports by comment, paginates results, and supports individual review status and admin notes.

## Comment following

Apply `comment_follows.sql` after `comment_notifications.sql`,
`notification_email.sql`, and all review/reply like tables. It adds private
subscriptions and inbox/email notifications for followed replies and comment
likes. See [deployment and behavior](../docs/COMMENT_FOLLOWS.md).
