"""Generic MobileAPI test runner for the aone-mobile-api-screen skill.

Usage:
    python -I api_test.py <plan.json> [--secrets <dir>] [--base <url>] [--allow-writes]

Secrets (never printed): <dir>/.mobileapi_token (one line) and <dir>/.mobileapi_login (username, password
on two lines). Default <dir> = the folder holding the plan.

Plan format (JSON list). "$UserId" anywhere in an input is replaced by the UserId from a login:
[
  {"name": "History all", "endpoint": "Read", "method": "Read-MyLeave-GetHistory",
   "input": {"UserId": "$UserId", "HistFilter": 0, "TypeSearch": ""},
   "expect_http": 200, "expect_success": true, "expect_output_keys": ["Records"]},
  {"name": "Bad filter", "endpoint": "Read", "method": "Read-MyLeave-GetHistory",
   "input": {"UserId": "$UserId", "HistFilter": 5}, "expect_http": 400, "expect_error_contains": "HistFilter"},
  {"name": "Not JSON", "endpoint": "Read", "method": "Read-MyLeave-GetHistory", "raw_input": "{oops", "expect_http": 400},
  {"name": "No token", "endpoint": "Read", "method": "Read-X", "input": {}, "token": "none", "expect_http": 401},
  {"name": "Real withdraw", "endpoint": "Changes", "method": "Changes-MyLeave-ConfirmWithdraw",
   "input": {"UserId": "$UserId", "TimeOffId": 14}, "writes": true, "expect_success": true}
]
Cases with "writes": true are SKIPPED unless --allow-writes is given (run them only after the user
named the record and agreed). "token": "none" | "wrong" overrides the header for auth tests.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

DEFAULT_BASE = "https://me-dev.outsystemscloud.com/aOne_Mobile_Lib/rest/MobileAPI"


def post(base, endpoint, body, token):
    headers = {"Content-Type": "application/json"}
    if token is not None:
        headers["Token"] = token
    req = urllib.request.Request(f"{base}/{endpoint}", data=json.dumps(body).encode(), method="POST", headers=headers)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            code, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        code, raw = e.code, e.read()
    ms = (time.perf_counter() - t0) * 1000
    try:
        return code, json.loads(raw or b"{}"), ms
    except ValueError:
        return code, {"raw": raw[:200].decode(errors="replace")}, ms


def subst(value, uid):
    if isinstance(value, dict):
        return {k: subst(v, uid) for k, v in value.items()}
    if isinstance(value, list):
        return [subst(v, uid) for v in value]
    return uid if value == "$UserId" else value


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--secrets")
    ap.add_argument("--base", default=DEFAULT_BASE)
    ap.add_argument("--allow-writes", action="store_true")
    a = ap.parse_args()
    secrets = a.secrets or os.path.dirname(os.path.abspath(a.plan))
    token = open(os.path.join(secrets, ".mobileapi_token"), encoding="utf-8").read().strip()
    plan = json.load(open(a.plan, encoding="utf-8"))

    uid = None
    if any("$UserId" in json.dumps(c) for c in plan):
        user, pwd = open(os.path.join(secrets, ".mobileapi_login"), encoding="utf-8").read().splitlines()[:2]
        code, resp, _ = post(a.base, "Changes", {"MethodName": "Changes-Authentication-Login",
                                                 "ActionInput": json.dumps({"Username": user, "Password": pwd})}, token)
        if code == 200 and resp.get("IsSuccess"):
            uid = json.loads(resp["ActionOutput"])["UserId"]
        print(f"{'PASS' if uid else 'FAIL'} | {'Login for UserId':<50} | HTTP {code}, UserId={uid}")
        if not uid:
            sys.exit(1)

    passed = failed = skipped = 0
    for c in plan:
        name = c["name"]
        if c.get("writes") and not a.allow_writes:
            print(f"SKIP | {name:<50} | writes data; rerun with --allow-writes after the user approves")
            skipped += 1
            continue
        ai = c["raw_input"] if "raw_input" in c else json.dumps(subst(c.get("input", {}), uid))
        tok = {"none": None, "wrong": "wrong-token-123"}.get(c.get("token"), token)
        code, resp, ms = post(a.base, c["endpoint"], {"MethodName": c["method"], "ActionInput": ai}, tok)
        ok = True
        if "expect_http" in c:
            ok &= code == c["expect_http"]
        if "expect_success" in c:
            ok &= resp.get("IsSuccess") is c["expect_success"]
        if "expect_error_contains" in c:
            ok &= c["expect_error_contains"] in (resp.get("ErrorMessage") or json.dumps(resp.get("Errors", "")))
        out = None
        if resp.get("IsSuccess") and resp.get("ActionOutput"):
            try:
                out = json.loads(resp["ActionOutput"])
            except ValueError:
                ok = False
        for k in c.get("expect_output_keys", []):
            ok &= out is not None and k in out
        summary = json.dumps(out)[:160] if out is not None else (resp.get("ErrorMessage") or json.dumps(resp)[:120])
        summary = summary.replace(token, "<token>")
        print(f"{'PASS' if ok else 'FAIL'} | {name:<50} | HTTP {code} {ms:5.0f} ms | {summary}")
        passed += ok
        failed += not ok
    print(f"\n{passed} passed, {failed} failed, {skipped} skipped")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
