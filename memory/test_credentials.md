# Test Credentials

## Auth
The app uses Emergent-managed Google auth (`/auth.emergentagent.com`). For automated testing use a manually-seeded session token in MongoDB (no real Google sign-in required).

### Create a test session

```bash
mongosh filings_scanner --quiet --eval "
const now = Date.now();
const userId = 'user_demo_' + now;
const token = 'demo_session_' + now;
db.users.insertOne({user_id: userId, email: 'demo@financolead.local', name: 'Demo User', picture: null, created_at: new Date()});
db.user_sessions.insertOne({user_id: userId, session_token: token, expires_at: new Date(Date.now()+7*24*60*60*1000), created_at: new Date()});
db.keyword_sets.insertOne({user_id: userId, name: 'Default', keywords: ['warrant','preferential issue','buyback','QIP','insider trading','preferential allotment','rights issue','SAST'], created_at: new Date()});
print('TOKEN=' + token);
print('USER=' + userId);
"
```

### Existing test session (may still be valid)
- `session_token`: `demo_session_1783698121408`
- `user_id`: `user_demo_1783698121408`
- `email`: `demo@financolead.local`

## Use the token
- **Bearer header** (curl / API tests):
  `Authorization: Bearer demo_session_1783698121408`
- **Browser cookie** (Playwright):
  ```python
  await page.context.add_cookies([{
      "name": "session_token",
      "value": "demo_session_1783698121408",
      "domain": "equity-lens-18.preview.emergentagent.com",
      "path": "/",
      "httpOnly": True,
      "secure": True,
      "sameSite": "None",
  }])
  ```

## Frontend URL
`https://equity-lens-18.preview.emergentagent.com`

## Clean up
```
mongosh filings_scanner --eval "
db.users.deleteMany({email: /demo@financolead|test\\.user\\./});
db.user_sessions.deleteMany({session_token: /^(demo_session|test_session)/});
db.keyword_sets.deleteMany({user_id: /^user_(demo|test)/});
db.watchlists.deleteMany({user_id: /^user_(demo|test)/});
db.scans.deleteMany({user_id: /^user_(demo|test)/});
db.schedules.deleteMany({user_id: /^user_(demo|test)/});
"
```
