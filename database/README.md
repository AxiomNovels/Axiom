
## Comment reports
Run `comment_reports.sql` after `admin_hub.sql` and all novel/reading-list review and reply migrations. Reports retain comment/author/context snapshots and reporter identifiers after source deletion for moderation. Only the backend service role can access reports; admin endpoints require SPECIAL access. One report per account per comment is allowed. The report hub groups reports by comment, paginates results, and supports individual review status and admin notes.
