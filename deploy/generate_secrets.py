"""Create new, private, local-only Compose credentials without revealing values."""
from pathlib import Path
import os
import secrets


def generate(directory: Path) -> None:
    # Fail if a previous installation exists; replacing credentials would break its DB.
    directory.mkdir(mode=0o700, exist_ok=False)
    directory.chmod(0o700)
    # A private parent directory protects host-side files. Read-only file permissions
    # let non-root containers read only the explicitly mounted secret (Compose's
    # file-backed secrets may ignore uid/gid/mode settings).
    admin, runtime = secrets.token_hex(32), secrets.token_hex(32)
    values = {
        "db_admin_password": admin,
        "db_runtime_password": runtime,
        "runtime_dsn": f"postgresql://proof_fit_runtime:{runtime}@db:5432/proof_fit",
        "admin_dsn": f"postgresql://postgres:{admin}@db:5432/proof_fit",
    }
    for filename, value in values.items():
        fd = os.open(directory / filename, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="ascii") as handle:
            handle.write(value)
            handle.flush()
            os.fchmod(handle.fileno(), 0o444)


if __name__ == "__main__":
    generate(Path(".docker-secrets"))
    print("Local secret files created; values were not displayed.")
