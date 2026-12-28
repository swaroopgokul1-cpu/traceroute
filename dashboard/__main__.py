"""Starts the dashboard: python -m dashboard   (Ctrl + C stops it)"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OPTIONS = {
    "server.address": "localhost",            # only this computer can open it
    "server.port": "8501",
    "server.showEmailPrompt": "false",
    "browser.gatherUsageStats": "false",
    "client.toolbarMode": "minimal",
    "theme.base": "light",
    "theme.primaryColor": "#1f4e8c",
}

if __name__ == "__main__":
    command = [sys.executable, "-m", "streamlit", "run", str(HERE / "app.py")]
    command += [f"--{name}={value}" for name, value in OPTIONS.items()]
    try:
        sys.exit(subprocess.run(command, cwd=HERE.parent).returncode)
    except KeyboardInterrupt:
        print("\nDashboard stopped.")
