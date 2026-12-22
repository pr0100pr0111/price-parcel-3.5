from pathlib import Path
import sys
from streamlit.web import cli

if __name__ == "__main__":
    sys.argv = [
        "streamlit",
        "run",
        str(Path(__file__).resolve().parent / "dashboard/app.py"),
        "--browser.gatherUsageStats=false",
        "--server.headless=true",
    ]
    raise SystemExit(cli.main())
