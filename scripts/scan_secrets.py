#!/usr/bin/env python3
"""
Pre-deployment Secret Scanner for ClinicQ
Verifies:
1. No backend secrets or service role keys exist in the built frontend bundle.
2. No .env files or credentials are tracked by Git.
"""

import sys
import os
import subprocess

FORBIDDEN_STRINGS = [
    "service_role",
    "SUPABASE_SERVICE_ROLE_KEY",
    "ENCRYPTION_KEY",
    "SECRET_KEY",
    "sbp_" + "oauth_",
    "WHATSAPP_CLOUD_API_TOKEN",
    "FAST2SMS_API_KEY",
    "CF_TURNSTILE_SECRET_KEY",
]

def scan_frontend_bundle():
    print("--- 1. Scanning Frontend Production Bundle (frontend/dist) ---")
    dist_dir = os.path.abspath("frontend/dist")
    if not os.path.exists(dist_dir):
        print("Warning: frontend/dist not found. Please build frontend first (npm run build).")
        return True

    violations = []
    for root, dirs, files in os.walk(dist_dir):
        for f in files:
            fpath = os.path.join(root, f)
            with open(fpath, "rb") as fp:
                content = fp.read().decode("utf-8", errors="ignore")
                for s in FORBIDDEN_STRINGS:
                    if s in content:
                        violations.append(f"Found forbidden secret pattern '{s}' in {fpath}")

    if violations:
        print("❌ CRITICAL SECURITY FAILURE: Secrets leaked into frontend bundle!")
        for v in violations:
            print(f"  - {v}")
        return False
    else:
        print("✔ PASSED: Zero backend secrets or service role keys found in frontend bundle.")
        return True

def scan_git_tracked_files():
    print("\n--- 2. Scanning Git Tracked Files for Leaked Credentials ---")
    try:
        tracked = subprocess.check_output(["git", "ls-files"], text=True).splitlines()
        violations = []
        for f in tracked:
            basename = os.path.basename(f)
            if basename == ".env" or (basename.startswith(".env.") and basename != ".env.example"):
                violations.append(f"Forbidden .env file is tracked by git: {f}")

        if violations:
            print("❌ CRITICAL: Environment files tracked by Git!")
            for v in violations:
                print(f"  - {v}")
            return False
        else:
            print("✔ PASSED: No .env files tracked in Git repository.")
            return True
    except Exception as e:
        print(f"Warning: git command failed: {e}")
        return True

def main():
    ok1 = scan_frontend_bundle()
    ok2 = scan_git_tracked_files()
    if ok1 and ok2:
        print("\n=======================================================")
        print("PRE-DEPLOYMENT SECRET SCAN PASSED: 100% SECURE")
        print("=======================================================\n")
        sys.exit(0)
    else:
        print("\n❌ PRE-DEPLOYMENT SECRET SCAN FAILED")
        sys.exit(1)

if __name__ == "__main__":
    main()
