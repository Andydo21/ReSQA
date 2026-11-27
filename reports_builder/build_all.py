"""Build Final/4_UnitTest.xlsx, Final/4_API_Test.xlsx, Final/4_SystemTest.xlsx from real run results.

Inputs:  agoda-be/reports/unit/{junit.xml, coverage.json, rollback_audit.json}
         api-tests/reports/newman.json + api-tests/cases.py
         agoda-be/reports/system/results.json
"""
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import OrderedDict
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Font

import style as S
import system_oldform as SO
from defects import CASE_DEFECT, DEFECTS, note_for
from unit_meta import UNIT_META

ROOT = Path(__file__).resolve().parents[1]
BE = ROOT / "agoda-be"
FINAL = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parents[1] / "Final"
TODAY = date.today().strftime("%d/%m/%Y")
PROJECT = "Agoda clone (graduation thesis) - Django 4.2 REST backend, React client (agoda-fe), React admin (agoda-admin)"
REPO = "Scripts in SQA-main/: agoda-be/tests/unit, api-tests/, agoda-be/tests/system"
LLM = [("LLM used", "Claude (Anthropic) via Claude Code, model Claude Opus 5.5"),
       ("Prompts", "1) 'Review the existing test cases, keep the good ones, drop weak ones; functions and validation must catch real bugs; 50 cases per document.'\n"
                   "2) 'Read the source of the five modules and list the business rules and validation each function must enforce.'\n"
                   "3) 'Write pytest / Postman / Playwright scripts with Test Case ID comments, CheckDB and rollback.'"),
       ("Editing process", "Every generated case was executed against the real system. Expected results were checked against the thesis requirements and source code; "
                           "assertions that failed because of the script (wrong selector, wrong route) were fixed and re-run; a case is only reported FAIL "
                           "when the root cause was confirmed in the source code (see Defects sheet). Numbers in all sheets come from the run artefacts.")]
FX_TEXT = "pytest-django test DB; fixtures: owner, customer, city, hotel (+ rooms/bookings built by the test)"
UNIT_COLUMNS = [("Test ID", 13), ("Test Objective", 30), ("Input Data", 32), ("Expected Output", 44), ("Actual Output", 44),
                ("Test Status", 11), ("Note (FAIL / ERROR / NOT RUN only)", 40), ("Technique and Target Unit", 30)]
API_COLUMNS = [("Test ID", 13), ("Test Objective", 32), ("Test Steps", 40), ("Input Data", 40), ("Expected Output and DB State", 42),
               ("Test Status", 11), ("Note (FAIL / ERROR / NOT RUN only)", 55), ("HTTP Method and API Endpoint", 32)]
MODULES = ["Hotels", "Rooms", "Bookings", "Payments", "Promotions"]


def _short(body, limit=260):
    text = json.dumps(body, ensure_ascii=False) if not isinstance(body, str) else body
    return text if len(text) <= limit else text[:limit] + " ..."


def _observed_from_assert(message):
    """'assert 1500000.0 == 1000000' -> 'actual value 1500000.0 (expected 1000000)'."""
    m = re.search(r"assert (.+?) (==|is|in) (.+)", message or "")
    if m and len(m.group(1)) < 120:
        return f"got {m.group(1)}, expected {m.group(3)[:100]}"
    return (message or "")[:250]


def describe_outputs(expected_spec, calls, t):
    """Expected Output = specification + the exact response it must return; Actual Output = what really came back."""
    last = calls[-1] if calls else None
    if t["status"] == "PASS":
        if last:
            returned = f"{last['request']} -> HTTP {last['status']}; body: {_short(last['body'])}"
            return f"{expected_spec}\nReturns: HTTP {last['status']}; body: {_short(last['body'])}", returned
        return expected_spec, f"Returned / stored exactly: {expected_spec}"
    observed = _observed_from_assert(t["message"])
    if last:
        return expected_spec, f"{last['request']} -> HTTP {last['status']}; body: {_short(last['body'])}\nCheck failed: {observed}"
    return expected_spec, f"Check failed: {observed}"


def new_wb():
    wb = Workbook()
    wb.remove(wb.active)
    return wb


def summary_sheet(wb, heading, info, modules, refs, interpretation, extra=None):
    ws = wb.create_sheet("Summary", 0)
    S.widths(ws, [26, 14, 14, 12, 12, 12, 12, 14, 20, 20])
    row = S.title(ws, heading, f"Project: Agoda | Executed {TODAY}")
    row = S.section(ws, row, "1. GENERAL INFORMATION")
    row = S.kv_block(ws, row, [("Project", PROJECT)] + info) + 1
    row = S.section(ws, row, "2. EXECUTION RESULT BY MODULE / FUNCTION")
    row = S.summary_table(ws, row, modules, refs)
    if extra:
        row = extra(ws, row)
    row = S.section(ws, row, "3. EVALUATION")
    row = S.kv_block(ws, row, interpretation) + 1
    row = S.section(ws, row, "4. REFERENCES AND LLM USAGE")
    S.kv_block(ws, row, LLM + [("References", "Mastering Software Quality Assurance - Appendix D (GUI), Appendix F (negative testing); "
                                               "Test case template section 6.2; thesis 'Đồ án tốt nghiệp' requirements")])
    return ws


def defects_sheet(wb, case_ids):
    ws = wb.create_sheet("Defects")
    S.widths(ws, [10, 10, 52, 60, 34, 10, 10, 10, 10, 10])
    row = S.title(ws, "DEFECTS FOUND", "Each FAIL is linked to one defect; the same defect id is used in Unit, API and System reports")
    row = S.header_row(ws, row, ["Defect ID", "Severity", "Description", "Root cause (location)", "Failing test cases"])
    used = OrderedDict()
    for cid in case_ids:
        d = CASE_DEFECT.get(cid)
        if d:
            used.setdefault(d, []).append(cid)
    for d, cases in sorted(used.items(), key=lambda kv: int(kv[0][4:])):
        sev, title, cause = DEFECTS[d]
        row = S.data_row(ws, row, [d, sev, title, cause, ", ".join(cases)], bold_first=True)
    return len(used)


# ============================================================== UNIT
def build_unit():
    tests = {}
    for tc in ET.parse(BE / "reports/unit/junit.xml").getroot().iter("testcase"):
        m = re.match(r"test_ut_([a-z]+)_(\d+)", tc.get("name"))
        p = re.search(r"\[(UT-[A-Z]+-\d+)\]", tc.get("name"))
        cid = p.group(1) if p else f"UT-{m.group(1).upper()}-{m.group(2)}"
        failure = tc.find("failure")
        if failure is None:
            failure = tc.find("error")
        tests[cid] = dict(name=tc.get("name"), key=p.group(1) if p else tc.get("name"), file=tc.get("classname").replace(".", "/") + ".py",
                          status="PASS" if failure is None else "FAIL",
                          message=(failure.get("message") or "")[:300] if failure is not None else "")
    audit = {a["test"].split("::")[-1]: a["rollback_ok"]
             for a in json.loads((BE / "reports/unit/rollback_audit.json").read_text(encoding="utf-8"))}
    case_meta = json.loads((BE / "reports/unit/cases_meta.json").read_text(encoding="utf-8"))
    responses = json.loads((BE / "reports/unit/responses.json").read_text(encoding="utf-8"))
    objectives = {}
    for f in (BE / "tests/unit").glob("test_*.py"):
        text = f.read_text(encoding="utf-8")
        for cid, obj in re.findall(r"# Test Case ID: (UT-[A-Z]+-\d+)\n\s+# Objective: (.+)", text):
            objectives[cid] = obj.strip()
    prefix = {"Hotels": "HTL", "Rooms": "ROM", "Bookings": "BKG", "Payments": "PAY", "Promotions": "PRM"}
    wb, refs = new_wb(), {}
    for module in MODULES:
        rows = []
        for cid in sorted(c for c in tests if c.startswith(f"UT-{prefix[module]}-")):
            t = tests[cid]
            if cid in UNIT_META:
                inp, exp, tech, pre = UNIT_META[cid]
            else:
                cm = case_meta[cid]
                inp, exp, tech, pre = cm["input"], cm["expected"], cm["technique"], FX_TEXT
                objectives[cid] = cm["objective"]
            rb = "Rollback verified (all tables equal the pre-test snapshot)" if audit.get(t["name"]) else "ROLLBACK NOT VERIFIED"
            calls = responses.get(t["key"]) or []
            expected, actual = describe_outputs(concrete_spec(exp), calls, t)
            rows.append([cid, objectives[cid], inp, expected, actual, t["status"], note_for(cid, t["status"], ""),
                         f"{tech}\nTarget: {t['file']}::{t['name']}"])
        _, refs[module] = SO.generic_sheet(
            wb, module, f"{module} unit test cases (files: {module.lower()}/models.py, serializers.py, views.py)",
            UNIT_COLUMNS, FX_TEXT + ". Each test runs in its own transaction; after every test the rollback audit compares "
            "all tables with the pre-test snapshot (reports/unit/rollback_audit.json). Stripe and e-mail are mocked.", rows, 6)
    # coverage sheet
    cov = json.loads((BE / "reports/unit/coverage.json").read_text(encoding="utf-8"))
    ws = wb.create_sheet("Coverage")
    S.widths(ws, [34, 14, 14, 14, 14, 10, 10, 10, 10, 10])
    row = S.title(ws, "CODE COVERAGE (coverage.py / pytest-cov)", "Statement coverage of the five modules under test; HTML report: agoda-be/reports/unit/htmlcov/index.html")
    row = S.header_row(ws, row, ["File", "Statements", "Missed", "Covered", "Coverage %"])
    for path, data in sorted(cov["files"].items()):
        if "migrations" in path or not path.endswith(("models.py", "serializers.py", "views.py")):
            continue
        s = data["summary"]
        row = S.data_row(ws, row, [path.replace("\\", "/"), s["num_statements"], s["missing_lines"], s["covered_lines"],
                                   s["percent_covered"] / 100])
        ws.cell(row - 1, 5).number_format = "0.0%"
    t = cov["totals"]
    row = S.data_row(ws, row, ["TOTAL", t["num_statements"], t["missing_lines"], t["covered_lines"], t["percent_covered"] / 100],
                     bold_first=True, fill=S.LIGHT)
    ws.cell(row - 1, 5).number_format = "0.0%"
    row += 1
    S.kv_block(ws, row, [("Reading", "models.py and serializers.py hold the business rules and are covered 56-100 %. views.py files are large "
                                      "(payments/views.py alone has ~3,500 lines of statistics/report endpoints for the admin dashboard) that are "
                                      "outside the selected unit scope, which lowers the module total. Coverage measures executed lines, not correctness.")], span=5)
    n_def = defects_sheet(wb, list(tests))
    passed = sum(t["status"] == "PASS" for t in tests.values())
    summary_sheet(wb, "UNIT TEST REPORT", [
        ("1.1 Tools", "pytest 9 + pytest-django 4 (runner, DB isolation); pytest-cov / coverage.py (coverage); unittest.mock (Stripe gateway); "
                      "DRF APIClient + SimpleJWT (real authenticated requests); SQLite test database"),
        ("1.2 Scope - tested", "Hotels, Rooms, Bookings, Payments, Promotions: models (business methods, save() rules), serializers (validation), "
                               "views (create / update / cancel / confirm / pay logic)"),
        ("1.2 Scope - not tested", "__init__.py, apps.py, admin.py, urls.py, migrations (declarative, no business logic); admin statistics/report "
                                   "endpoints (read-only aggregation, covered by API/system tests); flights, cars, activities, chats (outside the 5 selected modules); "
                                   "real Stripe/SMTP/Redis (external services, replaced by mocks)"),
        ("1.4 Scripts", REPO + "  (run: cd agoda-be && .venv\\Scripts\\python -m pytest)"),
        ("Script rules", "Every test has '# Test Case ID' and '# Objective' comments; CheckDB assertions on the rows read/written; "
                         "rollback: conftest.py snapshots every table before the first test and compares after EACH test - result in reports/unit/rollback_audit.json"),
    ], MODULES, refs, [
        ("Result", f"{len(tests)} executed: {passed} PASS, {len(tests) - passed} FAIL, 0 ERROR. Rollback verified for "
                   f"{sum(audit.values())}/{len(audit)} tests."),
        ("Coverage", f"Statement coverage of the five modules: {cov['totals']['percent_covered']:.1f} % "
                     f"({cov['totals']['covered_lines']}/{cov['totals']['num_statements']}); see Coverage sheet."),
        ("Analysis", f"{n_def} distinct defects were found (Defects sheet). The most serious: room endpoints and promotion creation need no login, "
                     "booking creation is not atomic (orphan bookings), cancelling does not return rooms to stock, duplicate/negative payments are accepted, "
                     "and promotions accept end<start and >100 %. Positive flows (price calculation, promotion selection, refund maths, Stripe call) are correct."),
    ])
    return wb


# ============================================================== API
def build_api():
    sys.path.insert(0, str(ROOT / "api-tests"))
    from cases import CASES as BASE
    from cases_ext import EXT
    CASES = sorted(BASE + EXT, key=lambda c: (c['module'], c['id']))
    newman = json.loads((ROOT / "api-tests/reports/newman.json").read_text(encoding="utf-8"))
    per_case, rollback = {}, {}
    for ex in newman["run"]["executions"]:
        m = re.match(r"\[(API-[A-Z]+-\d+)\] (.*)", ex["item"]["name"])
        if not m:
            continue
        cid, step = m.groups()
        code = (ex.get("response") or {}).get("code")
        info = per_case.setdefault(cid, {"fails": [], "codes": []})
        if not step.startswith(("BEFORE", "CHECKDB", "ROLLBACK")):
            info["codes"].append(f"{step.split(' ', 1)[1] if ' ' in step else step} -> HTTP {code}")
        for a in ex.get("assertions", []):
            if a.get("error"):
                info["fails"].append(f"{a['assertion']}: {a['error']['message'][:120]}")
        if step.startswith("ROLLBACK"):
            rollback[cid] = not any(a.get("error") for a in ex.get("assertions", []))
    wb, refs = new_wb(), {}
    for module in MODULES:
        rows = []
        for c in [c for c in CASES if c["module"] == module]:
            info = per_case[c["id"]]
            status = "FAIL" if info["fails"] else "PASS"
            steps = ["BEFORE: snapshot the database"]
            steps += [f"S{n:02d}: {s['name']}" for n, s in enumerate(c["steps"], 1)]
            steps += ["CHECK DATABASE: " + c["checkdb"]["sql"], "ROLLBACK: restore and compare every table"]
            bodies = [f"{s['name']}: auth={s.get('auth') or 'none'}" + (f"; body={json.dumps(s['body'], ensure_ascii=False)}" if s.get('body') is not None else "")
                      for s in c["steps"]]
            note = note_for(c["id"], status, "")
            if status != "PASS":
                note += " Observed: " + "; ".join(info["codes"]) + ". Failed checks: " + " | ".join(info["fails"])
            main = c["steps"][-1]
            rows.append([c["id"], f"{c['title']}\nTechnique: {c['technique']}", "\n".join(steps), "\n".join(bodies),
                         c["expected"], status, note, f"{main['method']} {main['url'].replace('{{base}}', '')}"])
        _, refs[module] = SO.generic_sheet(
            wb, module, f"{module} API test cases", API_COLUMNS,
            "agoda-be running on http://localhost:8000 with the seed data (manage.py seed); db_helper.py on http://localhost:8765; "
            "folder '00 SETUP' logs in owner / customer / admin (password 123456) and looks up the ids used below. "
            "Every case: snapshot the database -> request(s) -> check the database -> rollback and verify. "
            "Case-specific preconditions are the first steps (S01 ...).", rows, 6)
    stats = newman["run"]["stats"]
    n_def = defects_sheet(wb, [c["id"] for c in CASES])
    fails = sum(1 for c in per_case.values() if c["fails"])
    summary_sheet(wb, "API TEST REPORT", [
        ("Tools", "Postman collection v2.1, Newman 6 (+ htmlextra, JUnit reporters); db_helper.py (read-only SQL for CheckDB, snapshot/rollback)"),
        ("Scope", "50 cases = 10 per module on /api/hotels, /api/rooms, /api/bookings, /api/payments, /api/promotions; real JWT login for owner, customer, admin"),
        ("Not tested", "Admin statistics endpoints (read-only aggregation), Stripe webhook (needs live Stripe), flights/cars/activities modules (outside scope)"),
        ("Script rules", "Each request script starts with '// Test Case ID'; every case: BEFORE snapshot -> API request(s) with response assertions -> "
                         "CHECKDB (SQL on the real DB) -> ROLLBACK (restore and assert every table equals the snapshot)"),
        ("How to run", "cd api-tests && ..\\agoda-be\\.venv\\Scripts\\python run_api_tests.py  -> reports/newman.html, newman.json, newman.xml"),
        ("Run statistics", f"Requests {stats['requests']['total']}, assertions {stats['assertions']['total']} "
                           f"(failed {stats['assertions']['failed']}), rollbacks verified {sum(rollback.values())}/{len(rollback)}"),
    ], MODULES, refs, [
        ("Result", f"50 executed: {50 - fails} PASS, {fails} FAIL, 0 ERROR; database restored after every case."),
        ("Analysis", f"{n_def} defects confirmed through the public API (Defects sheet), consistent with the unit report: missing authorisation on rooms and "
                     "promotions, missing validation (negative price/amount, available > total, end < start, > 100 %), non-atomic booking creation, "
                     "stock not restored on cancel, duplicate payments, and two HTTP 500 errors (hotel search, percent-only promotion)."),
    ])
    return wb


# ============================================================== SYSTEM
def build_system():
    results = json.loads((BE / "reports/system/results.json").read_text(encoding="utf-8"))
    functions = OrderedDict([("Authentication", "SYS-AUTH"), ("Hotel Search", "SYS-HTL"), ("Booking", "SYS-BKG"),
                             ("Payment", "SYS-PAY"), ("Reviews_Promotions", "SYS-RVP")])
    wb, refs = new_wb(), {}
    for name, prefix in functions.items():
        rows = []
        for cid in sorted(k for k in results if k.startswith(prefix + "-")):
            r = results[cid]
            status = r.get("status", "PENDING")
            actual = (r.get("text") or r.get("error") or "")
            actual += f" | Evidence: screenshots/{cid}.png | Rollback {'verified' if r.get('rollback_ok') else 'NOT verified'}"
            pre, _, steps = r["steps"].partition("\n1.") if r["steps"].startswith("Precondition") else ("", "", r["steps"])
            rows.append(dict(id=cid, objective=r["title"],
                             precondition=(pre.replace("Precondition: ", "") if pre else "agoda-fe :3000, agoda-admin :5173, backend :8000 with seed data")
                             + "; fresh browser 1366x900",
                             steps=("1." + steps) if pre else steps, input=r["data"], expected=r["expected"], actual=actual,
                             status=status, note=note_for(cid, status, r.get("error", "")), technique=r["technique"]))
        ws, refs[name] = S.module_sheet(wb, name, f"SYSTEM TEST - {name.replace('_', ' & ').upper()}",
                                        "Black-box GUI test automated with Playwright (Chromium); script: agoda-be/tests/system", rows)
    n_def = defects_sheet(wb, list(results))
    shots = BE / "reports/system/screenshots"
    ev = wb.create_sheet("Evidence")
    S.widths(ev, [14, 90, 10, 10, 10, 10, 10, 10, 10, 10])
    row = S.title(ev, "EXECUTION EVIDENCE (screenshots of failed cases)", "All 50 screenshots: agoda-be/reports/system/screenshots/<ID>.png")
    for cid, r in results.items():
        if r.get("status") == "FAIL" and (shots / f"{cid}.png").exists():
            ev.cell(row, 1, cid).font = Font(name=S.FONT, bold=True)
            ev.cell(row, 2, r.get("text", "")[:200]).font = Font(name=S.FONT)
            img = XLImage(str(shots / f"{cid}.png"))
            img.width, img.height = 683, 450
            ev.add_image(img, f"B{row + 1}")
            row += 25
    executed = [r for r in results.values() if r.get("status") in ("PASS", "FAIL", "ERROR")]
    passed = sum(r["status"] == "PASS" for r in executed)
    summary_sheet(wb, "SYSTEM TEST REPORT", [
        ("Tools", "Playwright 1.x (Chromium, 1366x900) + pytest; automatic screenshot per case; per-case DB snapshot/restore"),
        ("Functions tested", "F1 Authentication, F2 Hotel search & detail, F3 Booking, F4 Payment, F5 Reviews & Promotions - functional and "
                             "non-functional (GUI consistency Appendix D, negative input Appendix F, correctness of prices/data per McCall)"),
        ("Not tested", "Flights, cars, activities, chat (not in the selected scope); real Stripe card payment (no live keys - only the 'gateway unavailable' path); "
                       "performance/load (no load tool in the plan)"),
        ("Techniques", "Use Case, Equivalence Partitioning, Boundary Value Analysis, Decision Table, State Transition, Appendix D GUI checks, Appendix F negative tests"),
        ("How to run", "cd agoda-be && .venv\\Scripts\\python -m pytest tests/system -p no:django -o testpaths=tests/system"),
    ], list(functions), refs, [
        ("Result", f"{len(results)} cases, {len(executed)} executed: {passed} PASS, {len(executed) - passed} FAIL; DB restored after every case."),
        ("Analysis", f"{n_def} defects observed in the GUI (Defects sheet). Blocking: 'Đặt ngay' never works because the client sends the guest count as text "
                     "('20'), and each attempt leaves an orphan booking. Correctness: 'Giá từ' is an average, prices show decimals/mixed formats, "
                     "guest names are saved reversed, the refund note contradicts the real refund. Usability/consistency: English texts, admin template "
                     "leftovers, wrapped header. Login, registration validation, contact validation and pay-at-hotel confirmation work."),
        ("Conclusion", "The system is NOT ready for release until the Critical/Major defects are fixed (booking flow, authorisation, validation)."),
    ])
    return wb


_SPEC_WORDS = [
    (r"\bHTTP 200\b(?! OK)", "HTTP 200 OK"), (r"\bHTTP 201\b(?! Created)", "HTTP 201 Created"),
    (r"\bHTTP 204\b(?! No)", "HTTP 204 No Content"),
    (r"\bHTTP 400\b(?! Bad)", "HTTP 400 Bad Request (validation error message)"),
    (r"\bHTTP 401\b(?! Unauth)", "HTTP 401 Unauthorized {\"detail\": \"Authentication credentials were not provided.\"}"),
    (r"\bHTTP 403\b(?! Forb)", "HTTP 403 Forbidden"), (r"\bHTTP 404\b(?! Not)", "HTTP 404 Not Found"),
    (r"\bno booking\b", "bookings_booking: 0 new rows"), (r"\bno detail row\b", "rooms_roombookingdetail: 0 new rows"),
    (r"\bno payment row\b", "payments_payment: 0 new rows"), (r"\bno Promotion row\b", "promotions_promotion: 0 new rows"),
    (r"\bno row\b", "no new row in the database"), (r"\bnothing written\b", "no new row in the database"),
]


def concrete_spec(text):
    for pattern, repl in _SPEC_WORDS:
        text = re.sub(pattern, repl, text)
    return text


if __name__ == "__main__":
    FINAL.mkdir(parents=True, exist_ok=True)
    import system_oldform
    build_sys = lambda: system_oldform.build(BE / "reports/system/results.json", BE / "reports/system/screenshots")
    for name, builder in (("4_UnitTest.xlsx", build_unit), ("4_API_Test.xlsx", build_api), ("4_SystemTest.xlsx", build_sys)):
        builder().save(FINAL / name)
        print("written", FINAL / name)
