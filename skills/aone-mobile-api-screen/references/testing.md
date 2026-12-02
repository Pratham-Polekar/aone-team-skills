# Testing a screen's API and its _API clone

## 1. Secrets setup (once per machine)
The test runner reads two files that must never be committed or pasted into chat:
- `<tests>/.mobileapi_token`: the dev integration token (the same value as `MobileAPIAuthToken` in Service Center).
- `<tests>/.mobileapi_login`: a dev test user's username on line 1 and password on line 2. Pick a user who has data for the screen.

Let the user create them so the values never pass through you. From the tests folder in PowerShell:
```powershell
$t = Read-Host "MobileAPIAuthToken" -AsSecureString; [IO.File]::WriteAllText("$PWD\.mobileapi_token", [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($t)))
$u = Read-Host "Username"; $p = Read-Host "Password" -AsSecureString; [IO.File]::WriteAllText("$PWD\.mobileapi_login", $u + "`n" + [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($p)))
```
If a file isn't where you expect, look for it by name only (for example in the user's home folder, if the terminal ran there) and move it. Don't open it.

## 2. API tests with `scripts/api_test.py`
Write a plan JSON per screen (format in the script's docstring), then run `python -I <skill>/scripts/api_test.py plan.json`. Cover, per operation:

| Group | Cases |
|---|---|
| Happy path | Each Read with typical inputs; every filter value the screen offers; an empty result (expect `[]`, not a missing field) |
| Validation | Invalid ActionInput (`raw_input`), out-of-range filters, missing required ids → 400 with the helper's message |
| Identity | Missing UserId, unknown UserId (999999999) → 401 "User not authorized." |
| Ownership | Another user's record id → the same "not found" message as an unknown id |
| Endpoint guard | The method sent to the wrong endpoint → 400 |
| Writes (Changes) | Every rejection first, then confirm nothing changed (read again); the real write only with `--allow-writes` after the user approves a named record; then a repeat submit → rejected |

Also compare the API output with what the original screen shows for the same user. The user can send a screenshot, or check it in the browser pane (below).

Framework regression (only if the framework itself changed): missing, wrong and wrong-case token → 401; GET → 405; plain HTTP → 403; unsupported MethodName → 200 with IsSuccess false; malformed body → 400.

## 3. The clone in the browser pane
1. Load the built-in browser skill. `preview_start` with `https://<env>/aOneMobile/<Screen>_API` (attestation `user_has_access_rights` when the user owns the env).
2. If it redirects to Login: open `/aOneMobile/InternalOSLogin`, check `tabs_context` (if the pane is hidden, ask the user to press Ctrl+Shift+B), and **ask the user to sign in**. Don't type passwords.
3. Wait about 4 s for the data actions, then `get_page_text` and take a screenshot. Click every chip or tab and set every dropdown (`form_input`), reading the text after each change.
4. `read_console_messages` with `onlyErrors: true`.
5. Open the original `/aOneMobile/<Screen>` in the same tab and compare text and screenshot. A table "Check | _API | original" is the clearest report.
6. Writes from the screen: only on a record the user names. If none exists (for example everything is already processed), report it as not tested, and offer to test after the user creates one.
7. Optional error path: the user blanks `MobileAPIAuthToken` in Service Center for a minute → the screen should show the generic "not reachable" text instead of failing. Remind them to restore it.

## 4. Performance (optional)
Time 10 calls per operation after a warm-up. On dev, about 650 ms per call is network floor (a 401 with no logic takes the same), and the MyLeave operations added 20–70 ms. Report the median and p90 against that floor, not raw numbers alone.
