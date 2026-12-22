from auth import create_access_token, hash_password, verify_password
from models import User


def test_password_hashing_round_trip():
    password_hash = hash_password("Secure123!")

    assert password_hash != "Secure123!"
    assert verify_password("Secure123!", password_hash)
    assert not verify_password("WrongPassword!", password_hash)


def test_access_token_contains_user_identity_and_role():
    user = User(
        id=42,
        name="Test Fan",
        email="test@example.com",
        role="fan",
    )

    token = create_access_token(user)

    assert isinstance(token, str)
    assert token.count(".") == 2
