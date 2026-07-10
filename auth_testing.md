# Auth Testing Playbook

## Create test user + session (for testing agent)
```
mongosh filings_scanner --eval "
var userId = 'test-user-' + Date.now();
var sessionToken = 'test_session_' + Date.now();
db.users.insertOne({
  user_id: userId,
  email: 'test.user.' + Date.now() + '@example.com',
  name: 'Test User',
  picture: 'https://via.placeholder.com/150',
  created_at: new Date()
});
db.user_sessions.insertOne({
  user_id: userId,
  session_token: sessionToken,
  expires_at: new Date(Date.now() + 7*24*60*60*1000),
  created_at: new Date()
});
print('Session token: ' + sessionToken);
print('User ID: ' + userId);
"
```

## Test backend
```
curl -X GET "https://<frontend>/api/auth/me" -H "Authorization: Bearer <session_token>"
curl -X GET "https://<frontend>/api/scans" -H "Authorization: Bearer <session_token>"
```

## Browser test
```python
await page.context.add_cookies([{
    "name": "session_token",
    "value": "<SESSION_TOKEN>",
    "domain": "fa0585ee-21de-41fd-afa7-a821c33fc59e.preview.emergentagent.com",
    "path": "/",
    "httpOnly": True,
    "secure": True,
    "sameSite": "None"
}])
await page.goto("https://fa0585ee-21de-41fd-afa7-a821c33fc59e.preview.emergentagent.com/dashboard")
```

## Clean test data
```
mongosh filings_scanner --eval "
db.users.deleteMany({email: /test\\.user\\./});
db.user_sessions.deleteMany({session_token: /test_session/});
"
```
