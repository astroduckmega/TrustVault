#!/usr/bin/env python3
"""Create a named TrustVault admin account with TOTP 2FA."""
import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import psycopg
import pyotp
from psycopg.rows import dict_row

from app.auth import hash_password
from app.config import get_settings


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a TrustVault admin user")
    parser.add_argument("--email", required=True, help="Admin email address")
    parser.add_argument("--password", help="Admin password (min 12 chars); prompted if omitted")
    args = parser.parse_args()

    email = args.email.strip().lower()
    password = args.password or getpass.getpass("Admin password (min 12 chars): ")
    if len(password) < 12:
        print("Error: password must be at least 12 characters.", file=sys.stderr)
        return 1

    settings = get_settings()
    totp_secret = pyotp.random_base32()
    pw_hash = hash_password(password)

    with psycopg.connect(settings.migrator_database_url, row_factory=dict_row) as conn:
        existing = conn.execute("SELECT id FROM users WHERE email = %s", (email,)).fetchone()
        if existing:
            conn.execute(
                "UPDATE users SET is_admin = true, password_hash = %s, totp_secret = %s WHERE email = %s",
                (pw_hash, totp_secret, email),
            )
            print(f"Updated existing user {email} as admin.")
        else:
            conn.execute(
                "INSERT INTO users (email, password_hash, is_admin, totp_secret) VALUES (%s, %s, true, %s)",
                (email, pw_hash, totp_secret),
            )
            print(f"Created admin user {email}.")
        conn.commit()

    uri = pyotp.TOTP(totp_secret).provisioning_uri(name=email, issuer_name="TrustVault")
    print(f"TOTP Secret: {totp_secret}")
    print(f"Provisioning URI: {uri}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
