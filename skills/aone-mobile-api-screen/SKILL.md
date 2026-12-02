---
name: aone-mobile-api-screen
description: Moves one aOneMobile (OutSystems 11) screen onto the generic MobileAPI. It adds the screen's Read/Changes operations to aOne_Mobile_Lib (helpers, dispatcher branches, tests), then clones the screen in aOneMobile as <Screen>_API with all data and writes going through the API via the MobileAPI_* client. Use this skill whenever someone on the aOne team wants to "API-enable", "move to the API", "clone with API" or "make ODC-ready" any aOneMobile screen (Home, Timesheet, ApplyLeave, Approvals, LeaveDetail, CompOff, Holidays, Profile…), add a MethodName to MobileAPI, register a helper in Read_Dispatcher/Changes_Dispatcher, or continue the MyLeave → MyLeave_API pattern, even if they don't name the skill. O11 + Service Studio MCP only; not for building the ODC app itself.
---

# aOne mobile screen → MobileAPI

This skill turns one `aOneMobile` screen into an API-driven copy, the way `MyLeave` became `MyLeave_API` (2 Dec 2026). The O11 app stays the single source of truth. A future ODC mobile app will call the same two endpoints, and the `_API` clone proves each screen's API works end to end before anyone builds ODC.

Read this file fully before starting. Open the reference files when a phase points to them:
- `references/architecture-and-decisions.md`: what already exists, project decisions you must not re-ask, the JSON contract.
- `references/model-api-recipes.md`: verified C# lambdas (helper, dispatcher branch, client wrapper, screen clone, layout pass) and the Model API traps that cost hours the first time.
- `references/testing.md`: test harness usage, what to test, how to test the clone in the browser pane.

## What already exists (don't rebuild it)

| Where | Element | Purpose |
|---|---|---|
| `aOne_Mobile_Lib` (Service module) | REST `MobileAPI`: POST `/Read`, `/Changes`, Custom auth via the `Token` header | The two endpoints |
| | `ValidateIntegrationToken`, `BuildErrorResponse`, `BuildSuccessResponse`, `SetApiUserContext` | Shared framework |
| | `Read_Dispatcher_01`, `Changes_Dispatcher_01` | Switch routing, 10 branches each |
| | Helpers `Read_MyLeave_*`, `Changes_Authentication_Login`, `Changes_MyLeave_ConfirmWithdraw` | Examples to copy |
| `aOneMobile` (Mobile) | Consumed REST `MobileAPIClient`, Site Property `MobileAPIAuthToken`, server action `MobileAPI_Call` | Server-side client; the token never reaches the device |
| | `MobileAPI_MyLeaveInit/History/Withdraw`, DTOs under the Structures folder `MobileAPI` | Per-operation wrappers to copy |
| | Screen `MyLeave_API` | The reference clone |

Always read the live module before assuming any of this. Other team members add methods too, so **count the dispatcher branches yourself**; never trust a number in a doc.

## Ground rules (and why)

1. **One screen per run, in small chunks.** Each chunk ends with: dry-run probe → apply → layout pass → merge → 0 validation errors → **the user publishes**. `omlPublish` is blocked because the MCP Server has no publish permission; don't retry it, ask the user. Small chunks keep merges reviewable and failures cheap.
2. **Never change existing screens, actions or producer modules** (Timesheet_BL, *_CS, the original screen). The clone is a hidden `_API` screen reached by URL. Other people work in `aOneMobile`, so ask the user to open the **latest version** before you edit it, and restrict layout passes to flows you created. A layout pass over the whole module would move a colleague's nodes.
3. **Reuse business logic; don't re-implement it.**
   - **Writes:** call the existing public server action unchanged, and add only guards it lacks: ownership, active employee, status. The original screen often enforces these only in a client action, so the API must enforce them server-side.
   - **Reads:** screen aggregates can't be called from another module, so replicate them exactly (same sources, joins, filters, sort direction, Max Records) and record the duplication in the Refactoring log.
4. **Identity:** every helper calls `SetApiUserContext(UserId)` first, then filters with `GetUserId()`. The UserId comes from ActionInput, which is an accepted interim risk (see the decisions reference). In the aOneMobile wrappers, **always set `Input.UserId = GetUserId()` server-side.** Never take it from the screen.
5. **Match the screen exactly.** No new paging, sorting or filters unless the user approves: mirror Max Records and the sort direction. Read sort direction from `getSerializedObjectByNameAndType`; `getScreen` hides it.
6. **No overlapping nodes, ever.** The user rejected a merge for this. Run the layout pass (recipe in `references/model-api-recipes.md`) over every flow you created or changed, and abort the apply if any overlap remains.
7. **Secrets:** the token and passwords live in `tests/.mobileapi_token` and `tests/.mobileapi_login`. Never print them, never put them in docs or chat, and mask user names in test output.
8. **Destructive Changes tests** (withdraw, approve, submit…) change real dev data and usually can't be undone. Run every rejection test first, which writes nothing. Then name the exact record and the state change, and wait for an explicit yes before running the real write.

## Workflow for one screen

### Phase 0: Discovery (read-only)
1. `createSessionToken` once; `listOpenModules`. Make sure `aOneMobile` and `aOne_Mobile_Lib` are open (latest versions).
2. `getScreen <Screen>`. The output is large; slice the saved file in a subagent or with Python. List:
   - every aggregate and data action: sources, joins, filters, sort, Max Records;
   - locals and inputs;
   - each screen action and what it calls;
   - each widget binding to data (list source, dropdown list and fields, visibility and style expressions, navigation arguments).
3. For every server action the screen calls, read it with `getServerAction` in its producer module, and note any missing ownership, status or active checks.
4. Classify each operation as Read / Changes / UI-only. Propose MethodNames `Read-<Screen>-<Action>` / `Changes-<Screen>-<Action>`. One Read per independently refreshed dataset is usually right; an `InitializeScreen` Read bundles the reference lists.
5. Present the operation table and any open questions (missing guards, paging, roles), then wait for the user's go-ahead. Questions already answered in the decisions reference are **not** asked again.

### Phase 1: API operations in aOne_Mobile_Lib
1. Check that the dependencies you need are referenced (`runQuery Root { References { Name ServerActions { Name } Entities { Name } } }`). New references must be added **by the user** in Manage Dependencies; the Model API can't add them. Ask for all of them in one list.
2. `startOmlEditSession`, then build with the **helper template**: per operation, `_Input`/`_Output` (+ `_Record`) structures and a `<Read|Changes>_<Screen>_<Action>_Helper` with the Step=parse/run pattern, `SetApiUserContext`, validation, business call, and `SerializeDefaultValues = true`.
3. Register each helper in the dispatcher with a free branch. If the current dispatcher is full, create `*_Dispatcher_0N` and route the previous one's Otherwise into it (recipe in the reference).
4. Dry run with a `PROBE` throw → apply → layout pass → `omlMerge` → `getValidationMessages` (errors) = 0 → `endOmlEditSession` → ask the user to publish.
5. Test the published API with `scripts/api_test.py` (reads first, then rejections, then the approved write). Start from the worked example `assets/myleave-plan.json`. Cases marked `"writes": true` only run with `--allow-writes`. Compare with the original screen's data for the same test user.

### Phase 2: Client wrappers in aOneMobile
Per operation, add DTO structures (`MobileAPI_<Screen>_*`, Structures folder `MobileAPI`) and a wrapper `MobileAPI_<Screen><Action>` using the **wrapper template**. It reuses `MobileAPI_Call`, sets UserId from the session, serializes and deserializes, and returns `Data/IsSuccess/ErrorMessage`. Use entity identifier types for ids, so the existing navigation arguments keep working.

### Phase 3: Clone the screen
Use the **clone recipe**:
1. `MainFlow.Duplicate(screen)` → rename `<Screen>_API`, with a description saying it's an API test copy.
2. Create data actions (delete their default `Out1` output), with Fetch At start.
3. Re-point Refresh Data nodes from the old aggregates to the new data actions, comparing objects by reference.
4. Rewrite every expression in the clone through `IExpression.Text` with an explicit mapping table.
5. Replace server calls in screen actions with the wrappers, and show `Data.Message` / `ErrorMessage`.
6. Delete the clone's aggregates.

The run **aborts itself** if any old reference remains or if the original screen's expression snapshot changed. Then: layout pass (clone flows only), merge, 0 errors, user publishes.

### Phase 4: Test the clone in the browser pane
Follow `references/testing.md`: open `https://<env>/aOneMobile/<Screen>_API`. The user signs in themselves; don't type passwords. Compare it with the original screen field by field, exercise every filter and chip, and check the console for errors. Report what was not testable (for example no withdrawable record) instead of forcing it.

### Phase 5: Documentation
Update the team doc "aOne Mobile API (O11) — MyLeave technical documentation", or its successor, through the Claude Docs connector, if the user wants. Add the new MethodNames to the Method registry, dispatcher capacity, test results and refactoring-log rows. Keep secrets out of it.

## Report after each chunk
State plainly:
- what was created or changed, and in which module;
- the dispatcher branch counts;
- validation results;
- merged yes/no, published yes/no (the user publishes);
- tests run with PASS/FAIL, and tests not run with the reason;
- the next step, with one question if a decision is needed.

Separate verified facts from proposals.
