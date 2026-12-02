# Architecture, decisions and contract

## Contents
1. Call path
2. Decisions already taken (don't re-ask)
3. JSON contract
4. HTTP status behaviour (verified)
5. Naming conventions
6. Known limitations and open items

## 1. Call path

```
<Screen>_API (aOneMobile, data actions / screen actions)
  → MobileAPI_<Screen><Action> wrapper (server action; UserId = GetUserId())
  → MobileAPI_Call (only place that sends Site.MobileAPIAuthToken)
  → consumed REST MobileAPIClient  POST {BaseURL}/Read | /Changes  (Token header)
  → aOne_Mobile_Lib MobileAPI OnAuthentication (ValidateIntegrationToken → 401)
  → REST method: MethodName empty → 400; prefix "Read-"/"Changes-" must match endpoint → 400
  → Read_Dispatcher_0N / Changes_Dispatcher_0N (Switch on MethodName, ≤10 branches, Otherwise → next or "Unsupported MethodName.")
  → <Read|Changes>_<Screen>_<Action>_Helper (deserialize → SetApiUserContext → validate → business → serialize)
  → existing producers (Timesheet_BL, Timesheet_CS, XACTCommon_CS, Users …), unchanged
```

Base URL on dev: `https://me-dev.outsystemscloud.com/aOne_Mobile_Lib/rest/MobileAPI`. Override it per environment in Service Center → Integrations (Effective URL), not with a Site Property.

## 2. Decisions already taken (don't re-ask)

| Topic | Decision |
|---|---|
| API module | `aOne_Mobile_Lib`, a **Service** module. O11 Libraries can't expose REST or hold entities. |
| Endpoints | Exactly two: `/Read`, `/Changes`. No per-screen endpoints. |
| Integration auth | `Token` header = Site Property `MobileAPIAuthToken` (secret) in each module. Case-sensitive. Empty value = everything rejected. |
| User identity (interim) | UserId inside ActionInput. `SetApiUserContext` validates the user (exists, active) and calls System `Login(UserId)`, so `GetUserId()`, roles and `UpdatedBy` work unchanged. **Accepted risk:** whoever holds the token can act as any user. Recommended later: a per-user token. |
| Client side | API client inside `aOneMobile` (folder `MobileAPI`); wrappers set UserId from the session. |
| Clones | Hidden `<Screen>_API` screens reached by URL. Navigation links are not changed. |
| Guards on writes | In the API helper only. Producer actions stay unchanged. |
| Paging/sort | Mirror the screen (MyLeave: max 50, no paging, Createdon desc then StartDate desc). The common `PaginationInput`/`SortingInput`/`PaginationOutput` structures exist for screens that already page. New paging needs approval. |
| Microsoft/Azure login | Out of scope. |
| Publishing | The user publishes from Service Studio; MCP publish is blocked. |
| Flow layout | 0 overlapping nodes, checked before every merge. |

## 3. JSON contract

Request (`APIRequest`): `{"MethodName":"Read-MyLeave-GetHistory","ActionInput":"<JSON string>"}`. An empty ActionInput is treated as `{}`.

Response (`APIResponse`): `{"ActionOutput":"<JSON string>","IsSuccess":true,"ErrorMessage":""}`. All three fields are always sent: the REST API's `DefaultValueBehavior = Send`, and every helper's Serialize node has `SerializeDefaultValues = true`. Without that, empty lists and `false` silently disappear. This was a real bug.

Every helper's ActionInput includes `"UserId": <number>`. Dates are ISO `yyyy-MM-dd`; identifiers are numbers.

Registered MethodNames on 2 Dec 2026 (re-check the live dispatchers):

| MethodName | Dispatcher | Helper |
|---|---|---|
| Changes-Authentication-Login | Changes_Dispatcher_01 #1 | Changes_Authentication_Login_Helper |
| Read-MyLeave-InitializeScreen | Read_Dispatcher_01 #1 | Read_MyLeave_InitializeScreen_Helper |
| Read-MyLeave-GetHistory | Read_Dispatcher_01 #2 | Read_MyLeave_GetHistory_Helper |
| Changes-MyLeave-ConfirmWithdraw | Changes_Dispatcher_01 #2 | Changes_MyLeave_ConfirmWithdraw_Helper |

## 4. HTTP status behaviour (verified by tests)

| Case | HTTP | Body |
|---|---|---|
| Success, or a business failure (not found, not allowed, invalid credentials, unsupported MethodName) | 200 | APIResponse with `IsSuccess` false for failures |
| Empty MethodName, wrong endpoint for the prefix, `Invalid ActionInput.`, invalid filter value, missing id | 400 | APIResponse |
| Malformed request body | 400 | Platform `{"Errors":[…],"StatusCode":400}` |
| Bad, missing or wrong-case token | 401 | Platform `{"Errors":["Invalid or missing integration token."],"StatusCode":401}`. **SetStatusCode(401) is required before the raise**; otherwise the platform answers 500. |
| Missing, unknown or inactive UserId | 401 | APIResponse "User not authorized." |
| Plain HTTP / GET | 403 / 405 | Platform |
| Unexpected error | 500 | APIResponse with a generic message, transaction rolled back |

The client's `MobileAPIClient` has an OnAfterResponse callback that maps status ≥ 400 to 200, so `MobileAPI_Call` can read our ErrorMessage. When the body is a platform-format error, ErrorMessage is empty and the wrapper shows "The leave service is not reachable. Please try again." Adjust that wording per screen if it isn't about leave.

## 5. Naming conventions

- MethodName: `Read-<Screen>-<Action>`, `Changes-<Screen>-<Action>`; add `-<Block>-` for a web block. Stable forever; breaking changes get a `-V2` suffix.
- API module: `<Read|Changes>_<Screen>_<Action>_Helper`, `<Read|Changes>_<Screen>_<Action>_Input|_Output|_Record`.
- aOneMobile: `MobileAPI_<Screen><Action>` wrappers; `MobileAPI_<Screen>_<Thing>` DTO structures in Structures folder `MobileAPI`; clone `<Screen>_API`; data actions `Fetch<Thing>`.

## 6. Known limitations and open items (as of 2 Dec 2026)
- Rotate the dev token: it was pasted into a chat.
- The read and guard logic is duplicated between the original screens and the helpers. A later refactor into shared Timesheet_BL actions needs approval.
- Not tested yet: the inactive-employee rejection, login lockout, dispatcher overflow (more than 10 methods), large data sets.
- Test user UserId 50: TimeOff 14 is Withdraw pending, and DumpResource.EmpStatus was set to Active by hand. The Infogram sync may reset it.
- Team doc: the Claude Docs page "aOne Mobile API (O11) — MyLeave technical documentation".
