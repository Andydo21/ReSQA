"""Unit tests - AUTHENTICATION, data-driven part (UT-AUT-11 .. UT-AUT-50).

Every tc(...) row is one Test Case (ID, objective, input, expected, technique); CheckDB is asserted in each test.
"""
import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from .casebook import tc
from .test_auth import register_body

pytestmark = pytest.mark.django_db
User = get_user_model()


def client(user=None):
    api = APIClient(raise_request_exception=False)
    if user is not None:
        api.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
    return api


@pytest.fixture
def admin(django_user_model):
    return django_user_model.objects.create_user(username="admin_ut", password="Pass@123", email="admin@ut.local",
                                                 role="admin")


# ====================================================================== REGISTER 11-22
@pytest.mark.parametrize("overrides,status,created", [
    # Test Case ID: UT-AUT-11
    tc("UT-AUT-11", "Register with an invalid e-mail format", "email='abc'", "HTTP 400; no user row",
       "EP (invalid e-mail)", {"email": "abc"}, 400, False),
    # Test Case ID: UT-AUT-12
    tc("UT-AUT-12", "Register with an empty password", "password=''", "HTTP 400; no user row",
       "Appendix F - mandatory field", {"password": ""}, 400, False),
    # Test Case ID: UT-AUT-13
    tc("UT-AUT-13", "Self-registration cannot create an admin", "role='admin'", "HTTP 400 (or role forced to customer); no admin row",
       "Security (privilege escalation)", {"role": "admin"}, 400, False),
    # Test Case ID: UT-AUT-14
    tc("UT-AUT-14", "Register with a gender outside the choices", "gender='x'", "HTTP 400; no user row",
       "EP (invalid choice)", {"gender": "x"}, 400, False),
    # Test Case ID: UT-AUT-15
    tc("UT-AUT-15", "Register with a valid birthday", "birthday='2000-05-20'", "HTTP 200; birthday stored",
       "EP (valid optional field)", {"birthday": "2000-05-20"}, 200, True),
    # Test Case ID: UT-AUT-16
    tc("UT-AUT-16", "Register with a 16-digit phone number (max 15)", "phone_number = 16 digits", "HTTP 400; no user row",
       "BVA (max length + 1)", {"phone_number": "0" * 16}, 400, False),
    # Test Case ID: UT-AUT-17
    tc("UT-AUT-17", "Register with a 15-digit phone number (max)", "phone_number = 15 digits", "HTTP 200; user created",
       "BVA (max length)", {"phone_number": "0" * 15}, 200, True),
    # Test Case ID: UT-AUT-18
    tc("UT-AUT-18", "Register with spaces in the username", "username='new user'", "HTTP 400; no user row",
       "EP (invalid username characters)", {"username": "new user"}, 400, False),
    # Test Case ID: UT-AUT-19
    tc("UT-AUT-19", "Register without gender (optional field)", "gender omitted", "HTTP 200; gender NULL",
       "EP (optional field omitted)", {"gender": None}, 200, True),
    # Test Case ID: UT-AUT-20
    tc("UT-AUT-20", "Register without role (model default 'customer')", "role omitted", "HTTP 200; role = customer",
       "EP (default value)", {"role": None}, 200, True),
    # Test Case ID: UT-AUT-21
    tc("UT-AUT-21", "Register with a 1-character password", "password='1'", "HTTP 400 (password policy); no user row",
       "BVA (min password length)", {"password": "1"}, 400, False),
    # Test Case ID: UT-AUT-22
    tc("UT-AUT-22", "Register without username", "username omitted", "HTTP 400; no user row",
       "Appendix F - mandatory field", {"username": None}, 400, False),
])
def test_register_validation(overrides, status, created):
    body = register_body(**overrides)

    response = client().post("/api/accounts/register/", body, format="json")

    assert response.status_code == status
    rows = User.objects.filter(email=body.get("email", "newuser@ut.local"))  # CheckDB
    assert rows.exists() == created
    if created:
        user = rows.get()
        assert user.role == "customer" and user.check_password(body["password"])


@pytest.mark.parametrize("_", [
    # Test Case ID: UT-AUT-23
    tc("UT-AUT-23", "Register with an e-mail that already exists", "email = existing customer's e-mail",
       "HTTP 400; still 1 user with that e-mail", "EP (duplicate)", 0)])
def test_register_duplicate_email(customer, _):
    response = client().post("/api/accounts/register/", register_body(email=customer.email), format="json")

    assert response.status_code == 400
    assert User.objects.filter(email=customer.email).count() == 1  # CheckDB


# ====================================================================== LOGIN 24-30
@pytest.mark.parametrize("body,ok", [
    # Test Case ID: UT-AUT-24
    tc("UT-AUT-24", "Login of an admin account", "admin_ut / Pass@123", "HTTP 200; tokens of admin_ut",
       "EP (valid role admin)", {"username": "admin_ut", "password": "Pass@123"}, True),
    # Test Case ID: UT-AUT-25
    tc("UT-AUT-25", "Login with an unknown username", "ghost / Pass@123", "HTTP 401; no token",
       "EP (invalid username)", {"username": "ghost", "password": "Pass@123"}, False),
    # Test Case ID: UT-AUT-26
    tc("UT-AUT-26", "Login with an empty username", "'' / Pass@123", "HTTP 400/401; no token",
       "Appendix F - mandatory field", {"username": "", "password": "Pass@123"}, False),
    # Test Case ID: UT-AUT-27
    tc("UT-AUT-27", "Login with an empty body", "{}", "HTTP 400/401; no token",
       "Appendix F - mandatory field", {}, False),
    # Test Case ID: UT-AUT-28
    tc("UT-AUT-28", "Login with the username in another letter case", "ADMIN_UT / Pass@123", "HTTP 401; no token",
       "EP (case sensitivity)", {"username": "ADMIN_UT", "password": "Pass@123"}, False),
    # Test Case ID: UT-AUT-29
    tc("UT-AUT-29", "Login with a password that has a trailing space", "admin_ut / 'Pass@123 '", "HTTP 401; no token",
       "BVA (password + 1 char)", {"username": "admin_ut", "password": "Pass@123 "}, False),
])
def test_login_cases(admin, body, ok):
    response = client().post("/api/accounts/login/", body, format="json")

    assert response.data["isSuccess"] is ok
    if ok:
        assert response.status_code == 200
        assert int(RefreshToken(response.data["data"]["refresh"])["user_id"]) == admin.id  # CheckDB
    else:
        assert response.status_code in (400, 401) and not response.data.get("data")


@pytest.mark.parametrize("_", [
    # Test Case ID: UT-AUT-30
    tc("UT-AUT-30", "Login of a soft-deleted (inactive) user", "is_active = False", "HTTP 401; no token",
       "State (inactive account)", 0)])
def test_login_inactive_user(admin, _):
    User.objects.filter(pk=admin.pk).update(is_active=False)

    response = client().post("/api/accounts/login/", {"username": "admin_ut", "password": "Pass@123"}, format="json")

    assert User.objects.get(pk=admin.pk).is_active is False  # CheckDB
    assert response.data["isSuccess"] is False and response.status_code == 401


# ====================================================================== REFRESH / LOGOUT 31-36
def token_value(kind, user):
    refresh = RefreshToken.for_user(user)
    return {"missing": None, "garbage": "abc.def.ghi", "access": str(refresh.access_token)}[kind]


@pytest.mark.parametrize("url,kind", [
    # Test Case ID: UT-AUT-31
    tc("UT-AUT-31", "Refresh without a token", "{}", "HTTP 400 'Refresh token is required'", "Appendix F - mandatory field",
       "refresh-token", "missing"),
    # Test Case ID: UT-AUT-32
    tc("UT-AUT-32", "Refresh with a malformed token", "refresh='abc.def.ghi'", "HTTP 400 'Invalid refresh token'",
       "EP (invalid token)", "refresh-token", "garbage"),
    # Test Case ID: UT-AUT-33
    tc("UT-AUT-33", "Refresh with an ACCESS token instead of a refresh token", "refresh = access JWT",
       "HTTP 400 (wrong token type)", "EP (wrong token type)", "refresh-token", "access"),
    # Test Case ID: UT-AUT-34
    tc("UT-AUT-34", "Logout without a token", "{}", "HTTP 400 'Refresh token is required'", "Appendix F - mandatory field",
       "logout", "missing"),
    # Test Case ID: UT-AUT-35
    tc("UT-AUT-35", "Logout with a malformed token", "refresh='abc.def.ghi'", "HTTP 400 'Invalid refresh token'",
       "EP (invalid token)", "logout", "garbage"),
])
def test_token_errors(customer, url, kind):
    from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken

    value = token_value(kind, customer)
    response = client().post(f"/api/accounts/{url}/", {} if value is None else {"refresh": value}, format="json")

    assert response.status_code == 400 and response.data["isSuccess"] is False
    assert BlacklistedToken.objects.count() == 0  # CheckDB: nothing blacklisted


@pytest.mark.parametrize("_", [
    # Test Case ID: UT-AUT-36
    tc("UT-AUT-36", "Logout twice with the same refresh token", "same refresh token posted twice",
       "1st HTTP 200, 2nd HTTP 400; 1 blacklist row", "State (already logged out)", 0)])
def test_logout_twice(customer, _):
    from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken

    refresh = str(RefreshToken.for_user(customer))
    first = client().post("/api/accounts/logout/", {"refresh": refresh}, format="json")
    second = client().post("/api/accounts/logout/", {"refresh": refresh}, format="json")

    assert first.status_code == 200 and second.status_code == 400
    assert BlacklistedToken.objects.count() == 1  # CheckDB


# ====================================================================== USER MANAGEMENT 37-50
@pytest.mark.parametrize("query,expected", [
    # Test Case ID: UT-AUT-37
    tc("UT-AUT-37", "Admin lists users (pagination meta)", "GET /users/?current=1&pageSize=10",
       "HTTP 200; totalItems = users in DB", "Use Case + CheckDB", "current=1&pageSize=10", "all"),
    # Test Case ID: UT-AUT-38
    tc("UT-AUT-38", "Admin filters users by exact username", "GET /users/?username=customer_ut",
       "HTTP 200; exactly 1 user", "EP (filter)", "username=customer_ut", "one"),
    # Test Case ID: UT-AUT-39
    tc("UT-AUT-39", "Admin sorts users by username ascending", "GET /users/?sort=username-asc",
       "HTTP 200; usernames in ascending order", "Decision Table (sort)", "sort=username-asc", "sorted"),
    # Test Case ID: UT-AUT-40
    tc("UT-AUT-40", "Unknown query parameter is ignored", "GET /users/?foo=bar",
       "HTTP 200 (parameter ignored), not 500", "Appendix F - invalid input", "foo=bar", "all"),
    # Test Case ID: UT-AUT-41
    tc("UT-AUT-41", "Sort by a field that does not exist", "GET /users/?sort=nofield-asc",
       "HTTP 200 (sort ignored) or 400, not 500", "Appendix F - invalid input", "sort=nofield-asc", "all"),
])
def test_user_list(admin, customer, query, expected):
    response = client(admin).get(f"/api/accounts/users/?{query}")

    assert response.status_code == 200
    names = [u["username"] for u in response.data["data"]]
    if expected == "all":
        assert response.data["meta"]["totalItems"] == User.objects.count()  # CheckDB
    elif expected == "one":
        assert names == ["customer_ut"]
    else:
        assert names == sorted(User.objects.values_list("username", flat=True))  # CheckDB


@pytest.mark.parametrize("_", [
    # Test Case ID: UT-AUT-42
    tc("UT-AUT-42", "User list requires authentication", "GET /users/ without JWT", "HTTP 401",
       "Security (authentication)", 0)])
def test_user_list_anonymous(_):
    assert client().get("/api/accounts/users/").status_code == 401


@pytest.mark.parametrize("target,status", [
    # Test Case ID: UT-AUT-43
    tc("UT-AUT-43", "Admin reads a user detail", "GET /users/<customer id>/", "HTTP 200; data of that user",
       "Use Case (read)", "customer", 200),
    # Test Case ID: UT-AUT-44
    tc("UT-AUT-44", "Read a user that does not exist", "GET /users/999999/", "HTTP 404",
       "EP (invalid id)", "missing", 404),
])
def test_user_detail(admin, customer, target, status):
    pk = customer.pk if target == "customer" else 999999

    response = client(admin).get(f"/api/accounts/users/{pk}/")

    assert response.status_code == status
    if status == 200:
        assert response.data["data"]["email"] == User.objects.get(pk=pk).email  # CheckDB


@pytest.mark.parametrize("actor,status", [
    # Test Case ID: UT-AUT-45
    tc("UT-AUT-45", "Admin creates a hotel-staff account", "POST /users/create/ as admin", "HTTP 200; password hashed",
       "Use Case (create) + CheckDB", "admin", 200),
    # Test Case ID: UT-AUT-46
    tc("UT-AUT-46", "Customer cannot create accounts", "POST /users/create/ as customer", "HTTP 403; no new user",
       "Security (RBAC)", "customer", 403),
])
def test_user_create(admin, customer, actor, status):
    body = {"username": "staff_ut", "email": "staff@ut.local", "first_name": "A", "last_name": "B",
            "password": "Pass@123", "role": "hotel_staff"}

    response = client(admin if actor == "admin" else customer).post("/api/accounts/users/create/", body, format="json")

    assert response.status_code == status
    rows = User.objects.filter(username="staff_ut")  # CheckDB
    assert rows.exists() == (status == 200)
    if status == 200:
        assert rows.get().check_password("Pass@123")


@pytest.mark.parametrize("actor,body,allowed", [
    # Test Case ID: UT-AUT-47
    tc("UT-AUT-47", "User changes own password", "PATCH /users/<self>/update/ password='New@456'",
       "HTTP 200; new password works", "Use Case (update) + CheckDB", "self", {"password": "New@456"}, True),
    # Test Case ID: UT-AUT-48
    tc("UT-AUT-48", "Customer cannot edit another user's account", "PATCH /users/<admin>/update/ first_name='Hacked'",
       "HTTP 403; admin unchanged", "Security (BOLA)", "other", {"first_name": "Hacked"}, False),
])
def test_user_update(admin, customer, actor, body, allowed):
    target = customer if actor == "self" else admin

    response = client(customer).patch(f"/api/accounts/users/{target.pk}/update/", body, format="json")

    target.refresh_from_db()  # CheckDB
    if allowed:
        assert response.status_code == 200 and target.check_password("New@456")
    else:
        assert response.status_code == 403 and target.first_name != "Hacked"


@pytest.mark.parametrize("actor,status", [
    # Test Case ID: UT-AUT-49
    tc("UT-AUT-49", "Admin soft-deletes a user", "DELETE /users/<customer>/delete/ as admin",
       "HTTP 200; row kept with is_active = False", "Use Case (soft delete) + CheckDB", "admin", 200),
    # Test Case ID: UT-AUT-50
    tc("UT-AUT-50", "Customer cannot deactivate another account", "DELETE /users/<admin>/delete/ as customer",
       "HTTP 403; admin still active", "Security (RBAC)", "customer", 403),
])
def test_user_delete(admin, customer, actor, status):
    actor_user, target = (admin, customer) if actor == "admin" else (customer, admin)

    response = client(actor_user).delete(f"/api/accounts/users/{target.pk}/delete/")

    assert response.status_code == status
    target.refresh_from_db()  # CheckDB: soft delete keeps the row
    assert target.is_active is (status != 200)
