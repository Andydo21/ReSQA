"""Run the API suite: build collection -> start db_helper -> Newman -> stop helper.

Usage (backend must be running on http://localhost:8000):
    ..\\agoda-be\\.venv\\Scripts\\python run_api_tests.py
Reports: reports/newman.json, reports/newman.xml (JUnit), reports/newman.html
"""
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB = HERE.parent / "agoda-be" / "db.sqlite3"
REPORTS = HERE / "reports"
HELPER = f"http://localhost:{os.environ.get('HELPER_PORT', 8765)}"


def main():
    REPORTS.mkdir(exist_ok=True)
    subprocess.run([sys.executable, "build_collection.py"], cwd=HERE, check=True)
    shutil.copy(DB, REPORTS / "db_before_run.sqlite3")  # safety copy of the whole DB

    helper = subprocess.Popen([sys.executable, "db_helper.py", str(DB)], cwd=HERE)
    try:
        for _ in range(50):
            try:
                urllib.request.urlopen(f"{HELPER}/query?sql=SELECT%201", timeout=1)
                break
            except OSError:
                time.sleep(0.2)
        if helper.poll() is not None:  # another program owns the port: never run Newman without snapshot/rollback
            sys.exit(f"db_helper did not start on {HELPER}; set HELPER_PORT to a free port")
        newman = HERE / "node_modules" / ".bin" / ("newman.cmd" if sys.platform == "win32" else "newman")
        result = subprocess.run([
            str(newman), "run", "Agoda_API_Tests.postman_collection.json",
            "--reporters", "cli,json,junit,htmlextra",
            "--reporter-json-export", "reports/newman.json",
            "--reporter-junit-export", "reports/newman.xml",
            "--reporter-htmlextra-export", "reports/newman.html",
            "--reporter-htmlextra-title", "Agoda API Test Report",
            "--env-var", f"helper={HELPER}",
        ], cwd=HERE)
    finally:
        helper.terminate()
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
