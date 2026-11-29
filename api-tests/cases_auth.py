"""API test cases of module AUTHENTICATION (API-AUT-01 .. API-AUT-50), /api/accounts/*.

Every case: BEFORE snapshot -> request(s) -> CHECKDB (SQL) -> ROLLBACK (see build_collection.py).
"""
from cases import H, st
from cases_ext import count_is, eq, one_of, req

AUTH = []
M = "Authentication"
A = f"{H}/accounts"


def add(cid, title, technique, steps, sql, sqltest, expected):
    AUTH.append(dict(id=cid, module=M, title=title, technique=technique, steps=steps,
                     checkdb=dict(sql=sql, tests=sqltest), expected=expected))


def reg(**overrides):
    body = {"username": "api_new", "email": "api_new@agoda.local", "first_name": "Trần", "last_name": "Văn C",
            "password": "Pass@123", "phone_number": "0907654321", "gender": "female", "role": "customer"}
    body.update(overrides)
    return {k: v for k, v in body.items() if v is not None}


def users_named(name):
    return f"SELECT COUNT(*) AS n FROM accounts_customuser WHERE username='{name}'"


NO_TOKEN = "pm.test('no token returned', () => pm.expect((res.data || {}).access).to.be.undefined);"
SAVE_RT = "pm.collectionVariables.set('rt', res.data.refresh); pm.collectionVariables.set('at', res.data.access);"


def login(user="customer", password="123456", name=None):
    return req(name or f"Login {user}", "POST", f"{A}/login/", body={"username": user, "password": password},
               tests=st(200), setvars=SAVE_RT)


# ====================================================================== REGISTER 01-12
add("API-AUT-01", "Register a new customer", "Positive (create + CheckDB + rollback)",
    [req("POST register", "POST", f"{A}/register/", body=reg(), tests=st(200) + eq("isSuccess", "res.isSuccess", "true"))],
    "SELECT role, password LIKE 'pbkdf2_%' AS hashed FROM accounts_customuser WHERE username='api_new'",
    "pm.test('1 customer row, password hashed', () => {pm.expect(rows.length).to.eql(1);"
    "pm.expect(rows[0].role).to.eql('customer'); pm.expect(rows[0].hashed).to.eql(1);});",
    "HTTP 200; 1 accounts_customuser row with role customer and a hashed password")
for i, (title, tech, over, code, created, exp) in enumerate([
        ("Register without phone_number (optional)", "EP (optional field omitted)", {"phone_number": None}, [200], 1,
         "HTTP 200; user created with phone_number NULL"),
        ("Register with an existing username", "EP (duplicate)", {"username": "customer"}, [400], 1,
         "HTTP 400; still exactly 1 user 'customer'"),
        ("Register with an invalid e-mail", "EP (invalid e-mail)", {"email": "abc"}, [400], 0, "HTTP 400; no user row"),
        ("Self-registration as admin", "Security (privilege escalation)", {"role": "admin"}, [400], 0,
         "HTTP 400 (role not allowed); no admin row created"),
        ("Register with an empty password", "Appendix F - mandatory field", {"password": ""}, [400], 0, "HTTP 400; no user row"),
        ("Register without gender (optional)", "EP (optional field omitted)", {"gender": None}, [200], 1,
         "HTTP 200; user created with gender NULL"),
        ("Register without role (default customer)", "EP (default value)", {"role": None}, [200], 1,
         "HTTP 200; user created with role customer"),
        ("Register with a 1-character password", "BVA (min password length)", {"password": "1"}, [400], 0,
         "HTTP 400 (password policy); no user row"),
        ("Register with a 16-digit phone number (max 15)", "BVA (max length + 1)", {"phone_number": "0" * 16}, [400], 0,
         "HTTP 400; no user row")]):
    cid = f"API-AUT-{2 + i:02d}" if i < 7 else f"API-AUT-{3 + i:02d}"
    name = "customer" if over.get("username") == "customer" else "api_new"
    add(cid, title, tech, [req("POST register", "POST", f"{A}/register/", body=reg(**over), tests=one_of(code))],
        users_named(name), count_is(created, "users with that username"), exp)
add("API-AUT-09", "Register with an e-mail that already exists", "EP (duplicate e-mail)",
    [req("POST register", "POST", f"{A}/register/", body=reg(email="customer@agoda.local"), tests=st(400))],
    "SELECT COUNT(*) AS n FROM accounts_customuser WHERE email='customer@agoda.local'", count_is(1, "users with that e-mail"),
    "HTTP 400; still 1 user with e-mail customer@agoda.local")
add("API-AUT-12", "Register endpoint rejects GET", "Negative (wrong method)",
    [req("GET register", "GET", f"{A}/register/", tests=st(405))],
    "SELECT COUNT(*) AS n FROM accounts_customuser WHERE username='api_new'", count_is(0), "HTTP 405; no user row")

# ====================================================================== LOGIN 13-22
add("API-AUT-13", "Customer logs in", "Positive",
    [req("POST login", "POST", f"{A}/login/", body={"username": "customer", "password": "123456"},
         tests=st(200) + "pm.test('access + refresh JWT', () => {pm.expect(res.data.access.split('.').length).to.eql(3);"
         "pm.expect(res.data.refresh.split('.').length).to.eql(3);});")],
    "SELECT COUNT(*) AS n FROM token_blacklist_outstandingtoken o JOIN accounts_customuser u ON u.id=o.user_id "
    "WHERE u.username='customer' AND o.created_at >= datetime('now','-1 minute')",
    "pm.test('refresh token stored for customer', () => pm.expect(Number(rows[0].n)).to.be.at.least(1));",
    "HTTP 200; access + refresh JWT; a new outstanding token row for user customer")
add("API-AUT-14", "Admin logs in", "Positive (role admin)",
    [req("POST login", "POST", f"{A}/login/", body={"username": "admin", "password": "123456"},
         tests=st(200) + eq("isSuccess", "res.isSuccess", "true"))],
    "SELECT role FROM accounts_customuser WHERE username='admin'", eq("role admin", "rows[0].role", "'admin'"),
    "HTTP 200; tokens of the admin account (role admin in DB)")
for i, (title, tech, body) in enumerate([
        ("Login with a wrong password", "EP (invalid password)", {"username": "customer", "password": "wrong"}),
        ("Login with an unknown username", "EP (invalid username)", {"username": "ghost", "password": "123456"}),
        ("Login with an empty body", "Appendix F - mandatory field", {}),
        ("Login with the username in upper case", "EP (case sensitivity)", {"username": "CUSTOMER", "password": "123456"}),
        ("Login with an SQL-injection username", "Appendix F - security input", {"username": "' OR '1'='1", "password": "x"})]):
    add(f"API-AUT-{15 + i:02d}", title, tech,
        [req("POST login", "POST", f"{A}/login/", body=body, tests=one_of([400, 401]) + NO_TOKEN)],
        "SELECT COUNT(*) AS n FROM accounts_customuser WHERE username='ghost'", count_is(0),
        "HTTP 401 (or 400); isSuccess false; no token")
add("API-AUT-20", "Login of a soft-deleted user", "State (inactive account)",
    [req("Admin soft-deletes staff", "DELETE", f"{A}/users/{{{{staff_id}}}}/delete/", "admin", tests=st(200)),
     req("POST login staff", "POST", f"{A}/login/", body={"username": "staff", "password": "123456"},
         tests=one_of([400, 401]) + NO_TOKEN)],
    "SELECT is_active FROM accounts_customuser WHERE username='staff'", eq("staff inactive", "rows[0].is_active", "0"),
    "HTTP 401; no token for an inactive account")
add("API-AUT-21", "Login endpoint rejects GET", "Negative (wrong method)",
    [req("GET login", "GET", f"{A}/login/", tests=st(405))],
    "SELECT COUNT(*) AS n FROM accounts_customuser WHERE username='customer'", count_is(1), "HTTP 405")
add("API-AUT-22", "Login with e-mail instead of username", "EP (wrong credential field)",
    [req("POST login", "POST", f"{A}/login/", body={"email": "customer@agoda.local", "password": "123456"},
         tests=one_of([400, 401]) + NO_TOKEN)],
    "SELECT COUNT(*) AS n FROM accounts_customuser WHERE email='customer@agoda.local'", count_is(1),
    "HTTP 401 (or 400); no token")

# ====================================================================== TOKENS / LOGOUT 23-30
add("API-AUT-23", "Refresh returns a new access token", "Positive",
    [login(), req("POST refresh", "POST", f"{A}/refresh-token/", body={"refresh": "{{rt}}"},
                  tests=st(200) + "pm.test('new access JWT', () => pm.expect(res.data.access.split('.').length).to.eql(3));")],
    "SELECT COUNT(*) AS n FROM token_blacklist_blacklistedtoken", count_is(0, "blacklisted tokens"),
    "HTTP 200; new access token; nothing blacklisted")
for i, (title, tech, url, body) in enumerate([
        ("Refresh without a token", "Appendix F - mandatory field", "refresh-token", {}),
        ("Refresh with a malformed token", "EP (invalid token)", "refresh-token", {"refresh": "abc.def.ghi"}),
        ("Refresh with an access token", "EP (wrong token type)", "refresh-token", {"refresh": "{{at}}"}),
        ("Logout without a token", "Appendix F - mandatory field", "logout", {})]):
    cid = f"API-AUT-{24 + i:02d}" if i < 3 else "API-AUT-30"
    add(cid, title, tech, [login(), req(f"POST {url}", "POST", f"{A}/{url}/", body=body,
                                        tests=st(400) + eq("isSuccess false", "res.isSuccess", "false"))],
        "SELECT COUNT(*) AS n FROM token_blacklist_blacklistedtoken", count_is(0, "blacklisted tokens"),
        "HTTP 400; isSuccess false; nothing blacklisted")
add("API-AUT-27", "Logout blacklists the refresh token", "Positive (state change + CheckDB)",
    [login(), req("POST logout", "POST", f"{A}/logout/", body={"refresh": "{{rt}}"}, tests=st(200))],
    "SELECT COUNT(*) AS n FROM token_blacklist_blacklistedtoken", count_is(1, "blacklisted tokens"),
    "HTTP 200; 1 row in token_blacklist_blacklistedtoken")
add("API-AUT-28", "Logout twice with the same token", "State (already logged out)",
    [login(), req("logout #1", "POST", f"{A}/logout/", body={"refresh": "{{rt}}"}, tests=st(200)),
     req("logout #2", "POST", f"{A}/logout/", body={"refresh": "{{rt}}"}, tests=st(400))],
    "SELECT COUNT(*) AS n FROM token_blacklist_blacklistedtoken", count_is(1, "blacklisted tokens"),
    "1st HTTP 200, 2nd HTTP 400; still 1 blacklisted row")
add("API-AUT-29", "Refresh after logout is refused", "State (token revoked)",
    [login(), req("POST logout", "POST", f"{A}/logout/", body={"refresh": "{{rt}}"}, tests=st(200)),
     req("POST refresh", "POST", f"{A}/refresh-token/", body={"refresh": "{{rt}}"}, tests=st(400))],
    "SELECT COUNT(*) AS n FROM token_blacklist_blacklistedtoken", count_is(1, "blacklisted tokens"),
    "HTTP 400 'Token is blacklisted'")

# ====================================================================== PROFILE 31-36
add("API-AUT-31", "Customer reads own profile", "Positive",
    [req("GET profile", "GET", f"{A}/profile/", "customer", tests=st(200) +
         "pm.collectionVariables.set('api_id', res.data.id);")],
    "SELECT id FROM accounts_customuser WHERE username='customer'",
    "pm.test('profile id = customer id', () => pm.expect(rows[0].id).to.eql(Number(pm.collectionVariables.get('api_id'))));",
    "HTTP 200; data.id equals the customer's id in DB")
add("API-AUT-32", "Profile without a token", "Security (authentication)",
    [req("GET profile", "GET", f"{A}/profile/", tests=st(401))],
    "SELECT COUNT(*) AS n FROM accounts_customuser WHERE username='customer'", count_is(1), "HTTP 401")
add("API-AUT-33", "Profile with an invalid token", "Security (authentication)",
    [req("GET profile", "GET", f"{A}/profile/", "bad", tests=st(401))],
    "SELECT COUNT(*) AS n FROM accounts_customuser WHERE username='customer'", count_is(1), "HTTP 401")
add("API-AUT-34", "Customer updates own first name", "Positive (update + CheckDB)",
    [req("PATCH profile", "PATCH", f"{A}/profile/", "customer", {"first_name": "Lê"}, st(200))],
    "SELECT first_name FROM accounts_customuser WHERE username='customer'", eq("first_name updated", "rows[0].first_name", "'Lê'"),
    "HTTP 200; first_name = 'Lê' in DB")
add("API-AUT-35", "Customer cannot change own role to admin", "Security (privilege escalation)",
    [req("PATCH profile role", "PATCH", f"{A}/profile/", "customer", {"role": "admin"}, one_of([200, 400, 403]))],
    "SELECT role FROM accounts_customuser WHERE username='customer'", eq("role still customer", "rows[0].role", "'customer'"),
    "Role stays customer in DB")
add("API-AUT-36", "Profile update with an invalid e-mail", "EP (invalid e-mail)",
    [req("PATCH profile email", "PATCH", f"{A}/profile/", "customer", {"email": "abc"}, st(400))],
    "SELECT email FROM accounts_customuser WHERE username='customer'", eq("email unchanged", "rows[0].email", "'customer@agoda.local'"),
    "HTTP 400; e-mail unchanged")

# ====================================================================== USER MANAGEMENT 37-50
add("API-AUT-37", "Admin lists users", "Positive + CheckDB",
    [req("GET users", "GET", f"{A}/users/?current=1&pageSize=100", "admin",
         tests=st(200) + "pm.collectionVariables.set('api_total', res.meta.totalItems);")],
    "SELECT COUNT(*) AS n FROM accounts_customuser",
    "pm.test('totalItems = rows', () => pm.expect(Number(rows[0].n)).to.eql(Number(pm.collectionVariables.get('api_total'))));",
    "HTTP 200; meta.totalItems = COUNT(*) of accounts_customuser")
add("API-AUT-38", "User list without a token", "Security (authentication)",
    [req("GET users", "GET", f"{A}/users/", tests=st(401))],
    "SELECT COUNT(*) AS n FROM accounts_customuser WHERE username='admin'", count_is(1), "HTTP 401")
add("API-AUT-39", "Admin filters users by username", "EP (filter)",
    [req("GET users?username=customer", "GET", f"{A}/users/?username=customer", "admin",
         tests=st(200) + eq("1 user", "res.data.length", 1) + eq("username", "res.data[0].username", "'customer'"))],
    users_named("customer"), count_is(1), "HTTP 200; exactly the user 'customer'")
add("API-AUT-40", "Unknown query parameter is ignored", "Appendix F - invalid input",
    [req("GET users?foo=bar", "GET", f"{A}/users/?foo=bar", "admin", tests=st(200))],
    "SELECT COUNT(*) AS n FROM accounts_customuser WHERE username='admin'", count_is(1), "HTTP 200 (parameter ignored), not 500")
add("API-AUT-41", "Customer cannot list all users", "Security (RBAC / data exposure)",
    [req("GET users as customer", "GET", f"{A}/users/", "customer", tests=st(403))],
    "SELECT COUNT(*) AS n FROM accounts_customuser WHERE username='customer'", count_is(1), "HTTP 403")
add("API-AUT-42", "Admin reads a user detail", "Positive",
    [req("GET user", "GET", f"{A}/users/{{{{customer_id}}}}/", "admin", tests=st(200) +
         "pm.collectionVariables.set('api_name', res.data.email);")],
    "SELECT email FROM accounts_customuser WHERE id={{customer_id}}",
    "pm.test('email equals DB', () => pm.expect(rows[0].email).to.eql(pm.collectionVariables.get('api_name')));",
    "HTTP 200; e-mail equals the DB row")
add("API-AUT-43", "Read a user that does not exist", "Negative (invalid id)",
    [req("GET user 999999", "GET", f"{A}/users/999999/", "admin", tests=st(404))],
    "SELECT COUNT(*) AS n FROM accounts_customuser WHERE id=999999", count_is(0), "HTTP 404")
STAFF = {"username": "api_staff", "email": "api_staff@agoda.local", "first_name": "A", "last_name": "B",
         "password": "Pass@123", "role": "hotel_staff"}
add("API-AUT-44", "Admin creates a staff account", "Positive (create + CheckDB + rollback)",
    [req("POST users/create", "POST", f"{A}/users/create/", "admin", STAFF, st(200))],
    "SELECT role, password LIKE 'pbkdf2_%' AS hashed FROM accounts_customuser WHERE username='api_staff'",
    "pm.test('1 staff row, hashed password', () => {pm.expect(rows.length).to.eql(1); pm.expect(rows[0].role).to.eql('hotel_staff');"
    "pm.expect(rows[0].hashed).to.eql(1);});", "HTTP 200; 1 hotel_staff row with hashed password")
add("API-AUT-45", "Customer cannot create an admin account", "Security (RBAC)",
    [req("POST users/create as customer", "POST", f"{A}/users/create/", "customer", {**STAFF, "role": "admin"}, st(403))],
    users_named("api_staff"), count_is(0), "HTTP 403; no account created")
add("API-AUT-46", "Create a user with an existing username", "EP (duplicate)",
    [req("POST users/create", "POST", f"{A}/users/create/", "admin", {**STAFF, "username": "customer"}, st(400))],
    users_named("customer"), count_is(1), "HTTP 400; still 1 user 'customer'")
add("API-AUT-47", "Admin updates a user's phone number", "Positive (update + CheckDB)",
    [req("PATCH user", "PATCH", f"{A}/users/{{{{customer_id}}}}/update/", "admin", {"phone_number": "0911222333"}, st(200))],
    "SELECT phone_number FROM accounts_customuser WHERE id={{customer_id}}", eq("phone updated", "rows[0].phone_number", "'0911222333'"),
    "HTTP 200; phone_number updated in DB")
add("API-AUT-48", "Customer cannot edit the admin account", "Security (BOLA)",
    [req("PATCH admin as customer", "PATCH", f"{A}/users/{{{{admin_id}}}}/update/", "customer", {"first_name": "Hacked"}, st(403))],
    "SELECT first_name FROM accounts_customuser WHERE username='admin'",
    "pm.test('admin name unchanged', () => pm.expect(rows[0].first_name).to.not.eql('Hacked'));",
    "HTTP 403; admin first_name unchanged")
add("API-AUT-49", "Admin soft-deletes a user", "Positive (soft delete + CheckDB)",
    [req("DELETE user", "DELETE", f"{A}/users/{{{{staff_id}}}}/delete/", "admin", tests=st(200))],
    "SELECT is_active FROM accounts_customuser WHERE username='staff'", eq("row kept, inactive", "rows[0].is_active", 0),
    "HTTP 200; row kept with is_active = 0")
add("API-AUT-50", "Customer cannot delete the admin account", "Security (RBAC)",
    [req("DELETE admin as customer", "DELETE", f"{A}/users/{{{{admin_id}}}}/", "customer", tests=st(403))],
    "SELECT COUNT(*) AS n FROM accounts_customuser WHERE username='admin' AND is_active=1", count_is(1, "active admin rows"),
    "HTTP 403; admin row still present and active")

AUTH.sort(key=lambda c: c["id"])
assert sorted(c["id"] for c in AUTH) == [f"API-AUT-{i:02d}" for i in range(1, 51)], sorted(c["id"] for c in AUTH)
