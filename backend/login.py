"""Local helper for obtaining a Swagger access token."""
from getpass import getpass

import httpx

from main import Settings

if __name__ == "__main__":
    cfg = Settings()
    response = httpx.post(
        cfg.supabase_url.rstrip("/") + "/auth/v1/token?grant_type=password",
        headers={"apikey": cfg.supabase_publishable_key},
        json={"email": input("Email: "), "password": getpass()},
    )
    response.raise_for_status()
    print(response.json()["access_token"])
