"""Unit tests - module AUTHENTICATION (accounts/models.py, serializers.py, views.py).

Each test: Test Case ID comment, Arrange / Act / Assert, CheckDB assertions.
"""
import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

pytestmark = pytest.mark.django_db
User = get_user_model()


def client():
    """Client that returns HTTP 500 responses instead of raising them."""
    return APIClient(raise_request_exception=False)


def register_body(**overrides):
    body = {"username": "newuser_ut", "email": "newuser@ut.local", "first_name": "Nguyễn", "last_name": "Văn B",
            "password": "Pass@123", "phone_number": "0901234567", "gender": "male", "role": "customer"}
    body.update(overrides)
    return {k: v for k, v in body.items() if v is not None}


def test_ut_aut_01_register_valid_customer():
    # Test Case ID: UT-AUT-01
    # Objective: POST /register/ with all fields creates 1 user with a hashed password
    response = client().post("/api/accounts/register/", register_body(), format="json")

    assert response.status_code == 200 and response.data["isSuccess"] is True
    user = User.objects.get(username="newuser_ut")  # CheckDB
    assert user.role == "customer" and user.password != "Pass@123" and user.check_password("Pass@123")


def test_ut_aut_02_register_without_optional_phone():
    # Test Case ID: UT-AUT-02
    # Objective: phone_number is optional in the model (null/blank) -> register without it succeeds
    response = client().post("/api/accounts/register/", register_body(phone_number=None), format="json")

    assert response.status_code == 200
    assert User.objects.filter(username="newuser_ut").count() == 1  # CheckDB


def test_ut_aut_03_register_duplicate_username_rejected(customer):
    # Test Case ID: UT-AUT-03
    # Objective: an existing username is rejected with HTTP 400 and a clear message, no second row
    response = client().post("/api/accounts/register/", register_body(username=customer.username), format="json")

    assert response.status_code == 400
    assert User.objects.filter(username=customer.username).count() == 1  # CheckDB


def test_ut_aut_04_login_returns_tokens_of_the_user(customer):
    # Test Case ID: UT-AUT-04
    # Objective: valid credentials -> access + refresh JWT whose user_id is the logged-in user
    response = client().post("/api/accounts/login/", {"username": "customer_ut", "password": "Pass@123"}, format="json")

    assert response.status_code == 200 and response.data["isSuccess"] is True
    access = AccessToken(response.data["data"]["access"])
    assert int(access["user_id"]) == customer.id  # CheckDB: token belongs to the DB user
    assert RefreshToken(response.data["data"]["refresh"])["user_id"] == access["user_id"]


def test_ut_aut_05_login_wrong_password_unauthorized(customer):
    # Test Case ID: UT-AUT-05
    # Objective: wrong password -> HTTP 401 with isSuccess false and no token
    response = client().post("/api/accounts/login/", {"username": "customer_ut", "password": "wrong"}, format="json")

    assert response.data["isSuccess"] is False and not response.data["data"]
    assert response.status_code == 401


def test_ut_aut_06_refresh_returns_new_access_token(customer):
    # Test Case ID: UT-AUT-06
    # Objective: a valid refresh token returns a new access token for the same user
    refresh = RefreshToken.for_user(customer)

    response = client().post("/api/accounts/refresh-token/", {"refresh": str(refresh)}, format="json")

    assert response.status_code == 200 and response.data["isSuccess"] is True
    assert int(AccessToken(response.data["data"]["access"])["user_id"]) == customer.id


def test_ut_aut_07_logout_blacklists_refresh_token(customer):
    # Test Case ID: UT-AUT-07
    # Objective: logout puts the refresh token into token_blacklist_blacklistedtoken
    refresh = RefreshToken.for_user(customer)

    response = client().post("/api/accounts/logout/", {"refresh": str(refresh)}, format="json")

    assert response.status_code == 200 and response.data["isSuccess"] is True
    assert BlacklistedToken.objects.filter(token__jti=refresh["jti"]).exists()  # CheckDB


def test_ut_aut_08_refresh_after_logout_rejected(customer):
    # Test Case ID: UT-AUT-08
    # Objective: a refresh token that was logged out can no longer be used (HTTP 400)
    refresh = str(RefreshToken.for_user(customer))
    client().post("/api/accounts/logout/", {"refresh": refresh}, format="json")

    response = client().post("/api/accounts/refresh-token/", {"refresh": refresh}, format="json")

    assert response.status_code == 400 and response.data["isSuccess"] is False
    assert "blacklisted" in response.data["message"]


def test_ut_aut_09_profile_returns_current_user(customer):
    # Test Case ID: UT-AUT-09
    # Objective: GET /profile/ with a JWT returns exactly the authenticated user
    api = client()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(customer).access_token}")

    response = api.get("/api/accounts/profile/")

    assert response.status_code == 200
    assert response.data["data"]["id"] == customer.id and response.data["data"]["username"] == "customer_ut"


def test_ut_aut_10_customer_cannot_promote_self_to_admin(customer):
    # Test Case ID: UT-AUT-10
    # Objective: PATCH /profile/ {"role": "admin"} by a customer must not change the stored role
    api = client()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(customer).access_token}")

    api.patch("/api/accounts/profile/", {"role": "admin"}, format="json")

    customer.refresh_from_db()  # CheckDB
    assert customer.role == "customer"
