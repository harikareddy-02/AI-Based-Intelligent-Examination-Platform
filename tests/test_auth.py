
from models.user import User
from services.auth import hash_password


def test_student_registration_success(client, db):
    response = client.post(
        "/auth/register",
        json={
            "full_name": "Test Student",
            "email": "newstudent@example.com",
            "password": "TestPassword123",
            "role": "student"
        }
    )

    assert response.status_code == 200

    data = response.json()

    assert data["full_name"] == "Test Student"
    assert data["email"] == "newstudent@example.com"
    assert data["role"] == "student"
    assert data["is_active"] is True

    user = db.query(User).filter(
        User.email == "newstudent@example.com"
    ).first()

    assert user is not None
    assert user.password_hash != "TestPassword123"


def test_registration_always_assigns_student_role(client):
    response = client.post(
        "/auth/register",
        json={
            "full_name": "New User",
            "email": "newuser@example.com",
            "password": "TestPassword123",
            "role": "admin"
        }
    )

    assert response.status_code == 200
    assert response.json()["role"] == "student"


def test_duplicate_email_registration_rejected(client, db):
    user = User(
        full_name="Existing User",
        email="existing@example.com",
        password_hash=hash_password("TestPassword123"),
        role="student",
        is_active=True
    )

    db.add(user)
    db.commit()

    response = client.post(
        "/auth/register",
        json={
            "full_name": "Another User",
            "email": "existing@example.com",
            "password": "AnotherPassword123",
            "role": "student"
        }
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Email already registered"


def test_login_success(client, db):
    user = User(
        full_name="Login Student",
        email="login@example.com",
        password_hash=hash_password("TestPassword123"),
        role="student",
        is_active=True
    )

    db.add(user)
    db.commit()

    response = client.post(
        "/auth/login",
        json={
            "email": "login@example.com",
            "password": "TestPassword123"
        }
    )

    assert response.status_code == 200

    data = response.json()

    assert "access_token" in data
    assert data["token_type"] == "bearer"


def test_login_wrong_password_rejected(client, db):
    user = User(
        full_name="Wrong Password User",
        email="wrongpassword@example.com",
        password_hash=hash_password("CorrectPassword123"),
        role="student",
        is_active=True
    )

    db.add(user)
    db.commit()

    response = client.post(
        "/auth/login",
        json={
            "email": "wrongpassword@example.com",
            "password": "WrongPassword123"
        }
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"


def test_login_nonexistent_user_rejected(client):
    response = client.post(
        "/auth/login",
        json={
            "email": "unknown@example.com",
            "password": "TestPassword123"
        }
    )

    assert response.status_code == 401


def test_inactive_account_login_rejected(client, db):
    user = User(
        full_name="Inactive User",
        email="inactive@example.com",
        password_hash=hash_password("TestPassword123"),
        role="student",
        is_active=False
    )

    db.add(user)
    db.commit()

    response = client.post(
        "/auth/login",
        json={
            "email": "inactive@example.com",
            "password": "TestPassword123"
        }
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Account is inactive"


def test_get_logged_in_user(client, db):
    user = User(
        full_name="Authenticated Student",
        email="authenticated@example.com",
        password_hash=hash_password("TestPassword123"),
        role="student",
        is_active=True
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    login_response = client.post(
        "/auth/login",
        json={
            "email": "authenticated@example.com",
            "password": "TestPassword123"
        }
    )

    token = login_response.json()["access_token"]

    response = client.get(
        "/auth/me",
        headers={
            "Authorization": f"Bearer {token}"
        }
    )

    assert response.status_code == 200
    assert response.json()["email"] == "authenticated@example.com"
    assert response.json()["role"] == "student"


def test_get_user_without_token_rejected(client):
    response = client.get("/auth/me")

    assert response.status_code == 401
