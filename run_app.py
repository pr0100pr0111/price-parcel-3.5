import os
import sys
from pathlib import Path
from streamlit.web import cli as streamlit_cli

app_path = Path(__file__).parent / "dashboard" / "app.py"

# python run_app.py --data-dir reports/final-evaluation-v1
args = sys.argv[1:]
if "--data-dir" in args:
    index = args.index("--data-dir")
    if index + 1 < len(args):
        os.environ["PP_DATA_DIR"] = args[index + 1]
    else:
        raise SystemExit("После --data-dir нужен путь")

sys.argv = [
    "streamlit", "run", str(app_path),
    "--browser.gatherUsageStats", "false",
    "--server.showEmailPrompt", "false",
]
sys.exit(streamlit_cli.main())
