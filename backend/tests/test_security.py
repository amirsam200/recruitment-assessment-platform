from uuid import uuid4

from app.security import (
    create_signed_session,
    decrypt_candidate_link_token,
    encrypt_candidate_link_token,
    hash_password,
    verify_password,
    verify_signed_session,
)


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


def test_malformed_signed_sessions_are_rejected():
    assert verify_signed_session("é.invalid") is None
    assert verify_signed_session("x" * 4097) is None
    assert verify_signed_session("not-a-session") is None



def test_candidate_link_token_encryption_round_trip():
    token = "a-long-random-candidate-invitation-token"
    encrypted = encrypt_candidate_link_token(token)

    assert encrypted != token
    assert decrypt_candidate_link_token(encrypted) == token
