import os
import re

TESTS_DIR = os.path.abspath("tests")

# Generic regexes to normalize non-test 98xxx/99xxx numbers in test files to +91 99999 000xx
patterns = [
    (r'\+91\s+9[0-8]\d{3}\s+\d{5}', '+91 99999 00001'),
    (r'\+919[0-8]\d{8}', '+919999900001'),
    (r'(?<!\d)9[0-8]\d{8}(?!\d)', '9999900003'),
    (r'f"\+9198\{uuid\.uuid4\(\)\.int % 1000000:06d\}', 'f"+9199999{uuid.uuid4().int % 1000:03d}'),
    (r'f"\+9198\{phone_seed:06d\}', 'f"+9199999{phone_seed % 1000:03d}'),
]

for fname in os.listdir(TESTS_DIR):
    if not fname.endswith(".py"):
        continue
    fpath = os.path.join(TESTS_DIR, fname)
    with open(fpath, "r", encoding="utf-8") as f:
        content = f.read()

    orig = content
    for pattern, repl in patterns:
        content = re.sub(pattern, repl, content)

    if content != orig:
        with open(fpath, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"Updated {fname}")

print("Sanitization script complete.")
