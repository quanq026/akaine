import argparse
import getpass
import json
import sqlite3
import sys
from pathlib import Path


SERVER_ROOT = Path(__file__).resolve().parents[1]
if str(SERVER_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVER_ROOT))
from core.account_provisioning import (
    FALLBACK_DEFAULT_MEMORIES, FALLBACK_BOOTSTRAP_MISSIONS,
    configured_default_memories, bootstrap_mission_ids, grant_current_entitlements,
    verify_created_account, initialize_default_characters, initialize_bootstrap_missions,
    provision_account, validate_password, validate_username,
    grant_missing_content, grant_missing_full_characters, missing_content_count,
)


def resolve_database_path(value=None):
    path = Path(value).expanduser() if value else SERVER_ROOT / "database" / "arcaea_database.db"
    path = path.resolve()
    if not path.is_file():
        raise FileNotFoundError("database file was not found")
    return path


def create_account(database, username, password, email=None, dry_run=False):
    database = resolve_database_path(database)
    conn = sqlite3.connect(database)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("BEGIN IMMEDIATE")
        result = provision_account(conn.cursor(), username, password, email=email, dry_run=dry_run)
        if dry_run:
            conn.rollback()
        else:
            conn.commit()
        return result
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def repair_existing_users(cur, target):
    if target == "all":
        cur.execute("SELECT user_id, name FROM user ORDER BY user_id")
    else:
        cur.execute("SELECT user_id, name FROM user WHERE user_id = ?", (int(target),))

    users = cur.fetchall()
    results = {}
    for user in users:
        results[str(user["user_id"])] = {
            "username": user["name"],
            "entitlements": grant_current_entitlements(cur, user["user_id"]),
        }
    return results


def main():
    parser = argparse.ArgumentParser(
        description="Create an independent Arcaea Private Server account from explicit defaults.",
        allow_abbrev=False,
    )
    parser.add_argument("username", nargs="?", help="The username for the new account")
    parser.add_argument("password", nargs="?", help=argparse.SUPPRESS)
    parser.add_argument("--password-stdin", action="store_true", help="Read the password from bounded stdin instead of process arguments")
    parser.add_argument("--email", help="Optional email (defaults to username@example.local)")
    parser.add_argument("--database", help="Explicit database path for isolated staging tests")
    parser.add_argument("--dry-run", action="store_true", help="Run all DB work and then roll it back")
    parser.add_argument("--repair-existing", help="Repair entitlements for an existing user_id or 'all'")
    args = parser.parse_args()

    try:
        database = resolve_database_path(args.database)
        if args.repair_existing:
            conn = sqlite3.connect(database)
            conn.row_factory = sqlite3.Row
            try:
                cur = conn.cursor()
                cur.execute("BEGIN IMMEDIATE")
                repair_results = repair_existing_users(cur, args.repair_existing)
                if args.dry_run:
                    conn.rollback()
                else:
                    conn.commit()
            finally:
                conn.close()
            print(
                json.dumps(
                    {
                        "status": "success",
                        "mode": "repair_existing",
                        "dry_run": args.dry_run,
                        "target": args.repair_existing,
                        "users": repair_results,
                    },
                    indent=2,
                )
            )
            return

        if args.password is not None:
            raise ValueError("Password arguments are disabled; use --password-stdin or an interactive prompt")
        if not args.username:
            raise ValueError("username is required unless --repair-existing is used")
        if args.password_stdin:
            raw = sys.stdin.buffer.read(131)
            if len(raw) > 130:
                raise ValueError("password input is too long")
            password = raw.decode("utf-8").removesuffix("\n").removesuffix("\r")
        elif sys.stdin.isatty():
            password = getpass.getpass("Password: ")
        else:
            raise ValueError("Use --password-stdin or an interactive prompt")
        print(
            json.dumps(
                create_account(
                    database,
                    args.username,
                    password,
                    email=args.email,
                    dry_run=args.dry_run,
                ),
                indent=2,
            )
        )
    except Exception:
        print(json.dumps({"status": "error", "message": "account creation failed"}))
        sys.exit(1)


if __name__ == "__main__":
    main()
