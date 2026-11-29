"""Run the API suite: build collection -> start db_helper -> Newman -> stop helper.

Usage (backend must be running on http://localhost:8000):
    ..\\agoda-be\\.venv\\Scripts\\python run_api_tests.py [--coverage] [--folder <module> ...]
    --coverage: also start a backend on COV_PORT (8001) under coverage.py and print API code coverage per module
Reports: reports/newman.json, reports/newman.xml (JUnit), reports/newman.html
"""
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB = HERE.parent / "agoda-be" / "db.sqlite3"
REPORTS = HERE / "reports"
HELPER = f"http://localhost:{os.environ.get('HELPER_PORT', 8765)}"
COV_PORT = os.environ.get("COV_PORT", "8001")
COV_DATA = REPORTS / "api.coverage"


def wait_for(url, proc, tries=100):
    for _ in range(tries):
        try:
            urllib.request.urlopen(url, timeout=1)
            return True
        except urllib.error.HTTPError:
            return True  # server answers (even 404/401)
        except OSError:
            if proc.poll() is not None:
                return False
            time.sleep(0.3)
    return False


def main():
    args = sys.argv[1:]
    with_cov = "--coverage" in args
    args = [a for a in args if a != "--coverage"]
    REPORTS.mkdir(exist_ok=True)
    subprocess.run([sys.executable, "build_collection.py"], cwd=HERE, check=True)
    shutil.copy(DB, REPORTS / "db_before_run.sqlite3")  # safety copy of the whole DB

    base_args, server = [], None
    if with_cov:  # second backend on COV_PORT, measured by coverage.py; the normal server on 8000 is not touched
        COV_DATA.unlink(missing_ok=True)
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
        server = subprocess.Popen([sys.executable, "cov_server.py", COV_PORT, str(COV_DATA)], cwd=HERE, creationflags=flags)
        if not wait_for(f"http://localhost:{COV_PORT}/api/hotels/hotels/", server):
            sys.exit(f"coverage server did not start on port {COV_PORT}; set COV_PORT to a free port")
        base_args = ["--env-var", f"base=http://localhost:{COV_PORT}"]

    helper = subprocess.Popen([sys.executable, "db_helper.py", str(DB)], cwd=HERE)
    try:
        if not wait_for(f"{HELPER}/query?sql=SELECT%201", helper, 50):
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
            *base_args,
            *args,  # extra Newman options, e.g. --folder Authentication
        ], cwd=HERE)
    finally:
        helper.terminate()
        if server:
            server.send_signal(signal.CTRL_BREAK_EVENT if sys.platform == "win32" else signal.SIGTERM)
            server.wait(timeout=60)
    print_case_summary()
    if with_cov:
        print_coverage()
    return result.returncode


def print_coverage():
    """Statement coverage of models/serializers/views per module, same scope as the unit report (.coveragerc)."""
    import coverage
    cov = coverage.Coverage(data_file=str(COV_DATA), config_file=str(HERE.parent / "agoda-be" / ".coveragerc"))
    cov.load()
    files = ("models.py", "serializers.py", "views.py")
    groups = {"Authentication": ["accounts"], "Hotel": ["hotels", "rooms"], "Booking": ["bookings"], "Promotion": ["promotions", "reviews"]}
    print(f"\n{'API coverage':16}{'Stmts':>7}{'Miss':>7}{'Cover':>9}")
    tot_n = tot_m = 0
    paths = []
    for name, apps in groups.items():
        n = m = 0
        for app in apps:
            for f in files:
                path = str(HERE.parent / "agoda-be" / app / f)
                paths.append(path)
                _, stmts, _, missing, _ = cov.analysis2(path)
                n, m = n + len(stmts), m + len(missing)
        tot_n, tot_m = tot_n + n, tot_m + m
        print(f"{name:16}{n:>7}{m:>7}{100 * (n - m) / n:>8.1f}%")
    print(f"{'TOTAL':16}{tot_n:>7}{tot_m:>7}{100 * (tot_n - tot_m) / tot_n:>8.1f}%")
    cov.html_report(morfs=paths, directory=str(REPORTS / "api_htmlcov"))
    print(f"HTML: {REPORTS / 'api_htmlcov' / 'index.html'}")


def print_case_summary():
    """Newman counts requests/assertions; this counts TEST CASES (a case fails if any of its assertions fails)."""
    import json
    import re
    names = {"AUT": "Authentication", "HTL": "Hotels", "ROM": "Rooms", "BKG": "Bookings", "PRM": "Promotions", "REV": "Reviews"}
    run = json.loads((REPORTS / "newman.json").read_text(encoding="utf-8"))["run"]
    failed, seen, rollback = set(), set(), {}
    for ex in run["executions"]:
        m = re.match(r"\[(API-([A-Z]+)-\d+)\] (.*)", ex["item"]["name"])
        if not m:
            continue
        cid, step = m.group(1), m.group(3)
        seen.add(cid)
        bad = any(a.get("error") for a in ex.get("assertions", []))
        if bad:
            failed.add(cid)
        if step.startswith("ROLLBACK"):
            rollback[cid] = not bad
    print(f"\n{'Module':16}{'Total':>7}{'PASS':>7}{'FAIL':>7}{'Pass %':>9}")
    for code, name in names.items():
        ids = [c for c in seen if c.split("-")[1] == code]
        if ids:
            f = sum(c in failed for c in ids)
            print(f"{name:16}{len(ids):>7}{len(ids) - f:>7}{f:>7}{100 * (len(ids) - f) / len(ids):>8.1f}%")
    t, f = len(seen), len(failed)
    if t:
        print(f"{'TOTAL':16}{t:>7}{t - f:>7}{f:>7}{100 * (t - f) / t:>8.1f}%")
        print(f"Rollback verified: {sum(rollback.values())}/{len(rollback)}")


if __name__ == "__main__":
    sys.exit(main())
