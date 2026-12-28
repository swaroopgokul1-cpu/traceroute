"""Settings. Real environment variables win over the .env file."""
import os
from pathlib import Path

from dotenv import dotenv_values

REPO_ROOT = Path(__file__).resolve().parent.parent

MAX_ROWS = 200              # most rows / log lines returned by one call
STATEMENT_TIMEOUT_MS = 5000
BUCKET_MINUTES = 5          # get_metric bucket size
MAX_METRIC_DAYS = 7
SERVICES = ("generator", "ingestion", "etl", "carrier_api")


def setting(name, default=None):
    # dotenv_values reads the file without exporting it, so the
    # platform's other passwords never land in this process's environment.
    value = os.environ.get(name) or dotenv_values(REPO_ROOT / ".env").get(name)
    return value or default


def _resolve(path):
    path = Path(path)
    return path if path.is_absolute() else REPO_ROOT / path


def logs_dir():
    return _resolve(setting("LOGS_DIR", "logs"))


def platform_dir():
    return _resolve(setting("PLATFORM_DIR", "platform"))


def deploys_path():
    return _resolve(setting("DEPLOYS_PATH", "platform/deploys.json"))
