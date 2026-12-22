import assert from 'node:assert/strict';

export async function checkCommentFollows(db, apply, owner, reader) {
  const follower = '00000000-0000-0000-0000-000000000003';
  // Existing production list-like tables are prerequisites, like list replies.
  await db.exec(`create table public.reading_list_review_likes (
    review_id bigint references public.reading_list_reviews(id), user_id uuid references auth.users(id),
    unique(review_id,user_id));
    create table public.reading_list_review_reply_likes (
    reply_id bigint references public.reading_list_review_replies(id), user_id uuid references auth.users(id),
    unique(reply_id,user_id));`);
  await apply('comment_follows.sql');
  await apply('comment_follows.sql');
  await db.exec('begin; delete from public.notifications; delete from public.notification_email_queue');
  await db.query("insert into public.profiles(id,username) values ($1,'Follower') on conflict do nothing",[follower]);
  const notices = async () => (await db.query('select * from public.notifications order by user_id')).rows;
  const clear = () => db.exec('delete from public.notifications; delete from public.notification_email_queue');
  const follow = (type, id, user = follower) => db.query(
    'insert into public.comment_follows(user_id,target_type,target_id) values ($1,$2,$3) on conflict do nothing', [user,type,id]);
  const reply = async (id, parent = null, actor = reader) => db.query(
    "insert into public.review_replies(id,review_id,parent_reply_id,user_id,comment) values ($1,2,$2,$3,'Reply')", [id,parent,actor]);
  await follow('novel_review', 2);
  await follow('novel_review', 2);
  await reply(100);
  assert.deepEqual((await notices()).map(n => n.user_id), [owner,follower]);
  assert.equal((await notices())[1].type, 'followed_comment_reply');
  assert.match((await notices())[1].body, /Reader replied to a comment you followed, posted by .* on "Another novel" novel\./);
  assert.equal((await db.query('select body from public.notification_email_queue where user_id=$1',[follower])).rows[0].body,(await notices())[1].body);
  assert.equal((await db.query('select count(*)::int n from public.notification_email_queue')).rows[0].n, 2);
  await clear();
  await follow('novel_reply',100);
  await follow('novel_review',2,owner);
  await reply(101,100,owner);
  assert.deepEqual((await notices()).map(n => n.user_id), [reader,follower], 'overlapping follows deduplicate and self notices are suppressed');
  await clear();
  await reply(102,101);
  assert.deepEqual((await notices()).map(n => n.user_id), [owner,follower], 'nested descendants notify ancestor followers');
  await clear();
  await db.query('delete from public.comment_follows where user_id=$1', [follower]);
  await reply(103);
  assert.deepEqual((await notices()).map(n => n.user_id), [owner]);
  await clear();
  await follow('novel_review',2);
  await db.query("update auth.users set raw_app_meta_data='{" + '"axiom_banned":true' + "}' where id=$1", [follower]);
  await reply(104);
  assert.deepEqual((await notices()).map(n => n.user_id), [owner]);
  await db.query("update auth.users set raw_app_meta_data='{}' where id=$1", [follower]);
  await clear();

  // All four like tables write an inbox notice and queue an email atomically.
  const listId = (await db.query('select id from public.reading_lists where user_id=$1', [owner])).rows[0].id;
  await db.query("update public.reading_lists set visibility='public' where id=$1",[listId]);
  await db.query("insert into public.reading_list_reviews(id,reading_list_id,user_id,rating,comment) values (100,$1,$2,4,'List comment')",[listId,reader]);
  await db.query("insert into public.reading_list_review_replies(id,review_id,user_id,comment) values (100,100,$1,'List reply')",[reader]);
  await clear();
  for (const [table,column,id,recipient] of [
    ['review_likes','review_id',2,owner], ['review_reply_likes','reply_id',100,reader],
    ['reading_list_review_likes','review_id',100,reader], ['reading_list_review_reply_likes','reply_id',100,reader],
  ]) {
    await db.query(`insert into public.${table}(${column},user_id) values ($1,$2) on conflict do nothing`,[id,follower]);
    await db.query(`insert into public.${table}(${column},user_id) values ($1,$2) on conflict do nothing`,[id,follower]);
    assert.equal((await notices()).length,1,table);
    assert.equal((await notices())[0].user_id,recipient);
    assert.equal((await notices())[0].type,'comment_like');
    assert.equal((await db.query('select count(*)::int n from public.notification_email_queue')).rows[0].n,1);
    await clear();
  }
  await db.query('insert into public.review_reply_likes(reply_id,user_id) values (101,$1)',[owner]);
  assert.equal((await notices()).length,0,'self likes cannot generate notices even through service writes');
  await db.query("update auth.users set raw_app_meta_data=$1::jsonb where id=$2",[JSON.stringify({axiom_banned:true}),follower]);
  await db.query('insert into public.review_reply_likes(reply_id,user_id) values (101,$1)',[follower]);
  assert.equal((await notices()).length,0,'banned senders cannot notify with likes');
  await db.query("update auth.users set raw_app_meta_data='{}' where id=$1",[follower]);
  await db.exec('savepoint like_rollback');
  await db.query('insert into public.review_reply_likes(reply_id,user_id) values (102,$1)',[follower]);
  assert.equal((await notices()).length,1);
  await db.exec('rollback to savepoint like_rollback');
  assert.equal((await notices()).length,0,'rolling back a like rolls back its notice and email');
  assert.equal((await db.query('select count(*)::int n from public.notification_email_queue')).rows[0].n,0);
  await follow('list_review',100);
  await follow('list_reply',100);
  await db.query("insert into public.reading_list_review_replies(id,review_id,parent_reply_id,user_id,comment) values (101,100,100,$1,'Nested')",[owner]);
  assert.deepEqual((await notices()).map(n=>n.user_id),[reader,follower]);
  assert.equal((await db.query('select body from public.notification_email_queue')).rows.every(n=>n.body==='You have new activity on a reading list.'),true);
  await clear();
  await db.query("update public.reading_lists set visibility='private' where id=$1",[listId]);
  await db.query("insert into public.reading_list_review_replies(id,review_id,parent_reply_id,user_id,comment) values (102,100,101,$1,'Private')",[owner]);
  assert.equal((await notices()).length,0,'former viewers receive no private reply disclosure');
  await db.query("insert into public.reading_list_review_likes(review_id,user_id) values (100,$1)",[owner]);
  assert.equal((await notices()).length,0,'likes do not disclose a list to an excluded author');
  await db.query("select set_config('request.jwt.claim.sub',$1,false)",[reader]);
  await db.exec('set local role authenticated');
  await assert.rejects(db.query('select * from public.comment_follows'), /permission denied/);
  await db.exec('rollback; reset role');
}
