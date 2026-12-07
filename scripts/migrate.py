import os
import urllib.request
import json
from pathlib import Path

PROJECT_REF = os.getenv("SUPABASE_PROJECT_REF", "").strip()
TOKEN = os.getenv("SUPABASE_ACCESS_TOKEN", "").strip()

if not PROJECT_REF or not TOKEN:
    raise RuntimeError(
        "SUPABASE_PROJECT_REF and SUPABASE_ACCESS_TOKEN environment variables are required."
    )

API_URL = f"https://api.supabase.com/v1/projects/{PROJECT_REF}/database/query"


def run_query(sql: str, name: str = ""):
    print(f"Applying: {name}...")
    payload = json.dumps({"query": sql}).encode("utf-8")
    req = urllib.request.Request(
        API_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req) as resp:
            result = resp.read().decode("utf-8")
            print(f"Success applying {name}!")
            return result
    except urllib.error.HTTPError as e:
        err_msg = e.read().decode("utf-8")
        print(f"Error applying {name}: HTTP {e.code}: {err_msg}")
        raise e


def main():
    migrations_dir = Path("supabase/migrations")
    for migration_file in sorted(migrations_dir.glob("*.sql")):
        with open(migration_file, "r", encoding="utf-8") as f:
            sql = f.read()
        run_query(sql, migration_file.name)


if __name__ == "__main__":
    main()
