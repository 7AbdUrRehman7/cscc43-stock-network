-- Put the demo users back the way demo_data.py created them.
-- Run:  psql -U postgres -h localhost -d stocknet -f db/reset_demo.sql
BEGIN;

-- remove the test list from the lists test
DELETE FROM StockList WHERE name = 'Quirk';

-- alice and bob are friends again
INSERT INTO Friends (user_id1, user_id2)
SELECT LEAST(a.user_id, b.user_id), GREATEST(a.user_id, b.user_id)
FROM Account a, Account b
WHERE a.username = 'alice' AND b.username = 'bob'
ON CONFLICT DO NOTHING;

UPDATE FriendRequest SET status = 'accepted', updated_at = now()
WHERE sender_id   = (SELECT user_id FROM Account WHERE username = 'alice')
  AND receiver_id = (SELECT user_id FROM Account WHERE username = 'bob');

-- dave is not alice's friend, his request is pending again
DELETE FROM Friends
WHERE (user_id1, user_id2) = (
    SELECT LEAST(a.user_id, d.user_id), GREATEST(a.user_id, d.user_id)
    FROM Account a, Account d
    WHERE a.username = 'alice' AND d.username = 'dave');

UPDATE FriendRequest SET status = 'pending', updated_at = now()
WHERE sender_id   = (SELECT user_id FROM Account WHERE username = 'dave')
  AND receiver_id = (SELECT user_id FROM Account WHERE username = 'alice');

-- bob's request to carol is pending again
UPDATE FriendRequest SET status = 'pending', updated_at = now()
WHERE sender_id   = (SELECT user_id FROM Account WHERE username = 'bob')
  AND receiver_id = (SELECT user_id FROM Account WHERE username = 'carol');

COMMIT;