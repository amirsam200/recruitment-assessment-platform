from uuid import uuid4

from app.security import create_signed_session, hash_password, verify_password, verify_signed_session


def test_password_hashing():
    password = "Strong-Password-123!"
    encoded = hash_password(password)
    assert verify_password(password, encoded)
    assert not verify_password("wrong", encoded)


def test_signed_session():
    user_id = uuid4()
    token = create_signed_session(user_id, 60)
    assert verify_signed_session(token) == user_id
    assert verify_signed_session(token + "x") is None
