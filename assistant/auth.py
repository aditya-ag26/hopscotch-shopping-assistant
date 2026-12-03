import secrets

from assistant.config import TOKEN_TTL_SECONDS, redis_client
from assistant.data import USERS


def token_key(token: str) -> str:
    return f"hopscotch:token:{token}"


def login(email: str) -> str | None:
    """Sign a customer in. Returns a new token, or None if no account has this email.
    Demo only: a real sign-in also checks a password or an OTP."""
    user = USERS.get(email.strip().lower())
    if user is None:
        return None

    token = secrets.token_urlsafe(24)  # long and random, so nobody can guess it
    # Stored in Redis, not in this process, so every copy can check it.
    # ex= makes Redis delete the key by itself when the sign-in expires.
    redis_client.set(token_key(token), user["user_id"], ex=TOKEN_TTL_SECONDS)
    return token


def resolve_token(token: str) -> str | None:
    """Return the user ID this token belongs to, or None if it is unknown or expired."""
    return redis_client.get(token_key(token))


if __name__ == "__main__":
    token = login("asha@example.com")
    print("token:", token)
    print("user:", resolve_token(token))
    print("expires in seconds:", redis_client.ttl(token_key(token)))
    print("unknown token:", resolve_token("made-up-token"))
    print("unknown email:", login("nobody@example.com"))
