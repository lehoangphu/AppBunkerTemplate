"""Report prerequisites without provisioning cloud resources."""
import os
from dotenv import load_dotenv

load_dotenv()


def report():
    checks = {
        "DATABASE_URL or Azure PostgreSQL setting": bool(os.getenv("DATABASE_URL") or os.getenv("AZURE_POSTGRESQL_CONNECTIONSTRING") or os.getenv("CUSTOMCONNSTR_AZURE_POSTGRESQL_CONNECTIONSTRING")),
        "blob storage configured": bool(os.getenv("SECONDBRAIN_BLOB_CONTAINER")),
        "embedding model configured": bool(os.getenv("SECONDBRAIN_EMBEDDING_MODEL")),
        "OCR endpoint configured": bool(os.getenv("SECONDBRAIN_OCR_ENDPOINT")),
    }
    for name, ok in checks.items(): print(f"{'OK' if ok else 'MISSING':8} {name}")
    return all(checks.values())

if __name__ == "__main__":
    raise SystemExit(0 if report() else 1)
