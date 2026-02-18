#!/usr/bin/env python3
from __future__ import annotations

import argparse
import getpass
import hashlib


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate SHA-256 hash for RealityOS ADMIN_PASSWORD_HASH")
    parser.add_argument("--password", help="Plain-text admin password. If omitted, prompt securely.")
    args = parser.parse_args()

    password = args.password
    if not password:
        password = getpass.getpass("Admin password: ")
        confirm = getpass.getpass("Confirm password: ")
        if password != confirm:
            raise SystemExit("Passwords do not match")

    digest = hashlib.sha256(password.encode("utf-8")).hexdigest()
    print(digest)


if __name__ == "__main__":
    main()
