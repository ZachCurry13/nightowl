"""Shared test helpers: sign in with a session cookie."""
WRITE = {"X-NightOwl": "1"}


async def sign_in(client, user="u", password="p"):
    r = await client.post("/api/login", json={"username": user, "password": password}, headers=WRITE)
    assert r.status == 200, r.status
    return r
