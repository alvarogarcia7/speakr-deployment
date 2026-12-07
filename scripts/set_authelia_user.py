"""Add or replace one user in authelia/users_database.yml, keeping the other users.

Usage: set_authelia_user.py FILE USERNAME DISPLAYNAME PASSWORD_HASH [--admin]

The file is written by this script and the Makefile only, in this fixed layout:

    users:
      admin:
        displayname: "admin"
        password: "$argon2id$..."
        groups:
          - admin

Only the block of USERNAME is replaced (or appended). Other users are left as they are.
Standard library only, so it runs wherever make password runs.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

USER_LINE = re.compile(r"^  ([A-Za-z0-9_.-]+):\s*$")


def user_block(name: str, displayname: str, password_hash: str, admin: bool) -> list[str]:
    lines = [
        f"  {name}:",
        f'    displayname: "{displayname}"',
        f'    password: "{password_hash}"',
    ]
    if admin:
        lines += ["    groups:", "      - admin"]
    return lines


def upsert(text: str, name: str, displayname: str, password_hash: str, admin: bool) -> str:
    if '"' in displayname or '"' in password_hash or "\n" in displayname or "\n" in password_hash:
        raise ValueError("display name and hash must not contain quotes or newlines")
    lines = text.splitlines() if text.strip() else ["users:"]
    if not lines or lines[0] != "users:":
        raise ValueError("the users file must start with 'users:'")

    kept: list[str] = []
    skipping = False
    replaced_admin = False
    for line in lines:
        match = USER_LINE.match(line)
        if match:
            skipping = match.group(1) == name
            if skipping:
                replaced_admin = False
                continue
        elif skipping and (line.startswith("    ") or line.strip() == ""):
            if line.strip() == "- admin":
                replaced_admin = True
            continue  # the other lines of the user being replaced
        elif skipping:
            skipping = False
        if not skipping:
            kept.append(line)

    if replaced_admin and not admin:
        raise ValueError(f"'{name}' is the admin login: choose another USER_EMAIL")
    while kept and kept[-1].strip() == "":
        kept.pop()
    kept += user_block(name, displayname, password_hash, admin)
    return "\n".join(kept) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) not in (5, 6) or (len(argv) == 6 and argv[5] != "--admin"):
        print(__doc__, file=sys.stderr)
        return 2
    path = Path(argv[1])
    name, displayname, password_hash = argv[2], argv[3], argv[4]
    admin = len(argv) == 6
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
        print("username may only contain letters, digits, _ . and -", file=sys.stderr)
        return 1
    current = path.read_text(encoding="utf-8") if path.exists() else ""
    try:
        updated = upsert(current, name, displayname, password_hash, admin)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(updated, encoding="utf-8")
    tmp.chmod(0o600)
    tmp.replace(path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
