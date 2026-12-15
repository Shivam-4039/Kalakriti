"""Refresh the saree pricing data, train its estimator, and optionally launch the demo."""

import argparse
import os
import subprocess
import sys
from pathlib import Path


AI_MODEL_DIR = Path(__file__).resolve().parent
PIPELINE_STEPS = [
    ("Scraping configured categories", "pricing/scraper/indiamart_scraper.py"),
    ("Extracting listing attributes", "pricing/scraper/llm_attribute_extractor.py"),
    ("Cleaning the dataset", "pricing/cleaning.py"),
    ("Training the median estimator", "pricing/train.py"),
]


def run_command(label: str, command: list[str], environment: dict[str, str]) -> int:
    print(f"\n=== {label} ===", flush=True)
    result = subprocess.run(
        command,
        cwd=AI_MODEL_DIR,
        env=environment,
        check=False,
    )
    if result.returncode:
        print(f"[error] {label} failed with exit code {result.returncode}")
    return result.returncode


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Refresh saree pricing data and rebuild the prototype estimate."
    )
    parser.add_argument(
        "--launch",
        action="store_true",
        help="Launch the Streamlit demo after the pipeline succeeds.",
    )
    args = parser.parse_args()

    environment = os.environ.copy()
    environment.setdefault("EXTRACT_USE_LLM", "0")

    for label, script in PIPELINE_STEPS:
        exit_code = run_command(label, [sys.executable, "-u", script], environment)
        if exit_code:
            return exit_code

    if args.launch:
        app_path = AI_MODEL_DIR / "demo" / "app.py"
        return run_command(
            "Launching the Streamlit demo",
            [
                sys.executable,
                "-m",
                "streamlit",
                "run",
                str(app_path),
                "--server.headless",
                "true",
                "--browser.gatherUsageStats",
                "false",
            ],
            environment,
        )

    print("\n[done] Pipeline completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
