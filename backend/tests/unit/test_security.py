import jwt
import pytest

from app.core.config import Settings
from app.core.security import (
    ProfileCipher,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_password_hashing_does_not_store_plaintext():
    encoded = hash_password("StrongPass123")
    assert encoded != "StrongPass123"
    assert verify_password("StrongPass123", encoded)
    assert not verify_password("WrongPass123", encoded)


def test_access_token_round_trip_and_rejects_wrong_secret():
    settings = Settings(
        jwt_secret_key="correct-test-secret-that-is-at-least-32-bytes",
        profile_encryption_secret="profile-secret-that-is-also-at-least-32-bytes",
    )
    token = create_access_token(42, settings)
    assert decode_access_token(token, settings) == 42
    with pytest.raises(jwt.PyJWTError):
        decode_access_token(
            token,
            Settings(
                jwt_secret_key="wrong-test-secret-that-is-also-at-least-32-bytes",
                profile_encryption_secret="profile-secret-that-is-also-at-least-32-bytes",
            ),
        )


def test_profile_cipher_round_trip():
    cipher = ProfileCipher("profile-secret")
    encrypted = cipher.encrypt("青霉素")
    assert encrypted != "青霉素"
    assert cipher.decrypt(encrypted) == "青霉素"
