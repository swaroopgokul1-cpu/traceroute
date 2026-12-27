"""Show what masking hides, before and after:  python -m tools.mask_demo

Every value here is made up.
"""
from tools.masking import mask

EXAMPLES = [
    ("Password", "db_password: hunter2"),
    ("API key", "api_key=abc123xyz"),
    ("Token", "Authorization: Bearer abcdef123456"),
    ("Signing key", "signing_key: my-signing-value"),
    ("Connection string", "postgres://etl_user:hunter2@db:5432/traceroute"),
    ("Connection string", "Server=db;Uid=app;Pass=hunter2"),
    ("Email", "contact asha@example.com"),
    ("Indian phone", "call +91 98765 43210"),
    ("Indian phone", "call 9876543210"),
    ("12-digit ID", "customer ID 2345 6789 0123"),
    ("12-digit ID", "customer ID 234567890123"),
    ("Safe text stays", "Run 42 finished, 118 shipments updated for PKG-00000001"),
]

if __name__ == "__main__":
    for label, before in EXAMPLES:
        print(f"{label}\n   before: {before}\n   after:  {mask(before)}")
