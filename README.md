# aOne team skills for Claude Code

Shared Claude Code skills for the aOne OutSystems 11 → ODC mobile work.

| Skill | What it does |
|---|---|
| [`aone-mobile-api-screen`](skills/aone-mobile-api-screen/SKILL.md) | Moves one aOneMobile screen onto the generic MobileAPI (`aOne_Mobile_Lib`, POST /Read and /Changes). It adds the screen's operations (helpers, dispatcher branches, tests), then clones the screen as `<Screen>_API`, with all data and writes going through the API. MyLeave → MyLeave_API is the reference example. |

## Install

Copy the skill folder into your personal Claude Code skills folder:

```powershell
git clone https://github.com/Pratham-Polekar/aone-team-skills.git
Copy-Item -Recurse .\aone-team-skills\skills\aone-mobile-api-screen "$HOME\.claude\skills\"
```

To update later, run `git pull` and copy the folder again. Claude Code picks the skill up in new sessions; ask it, for example, "API-enable the LeaveDetail screen".

## Prerequisites

- Service Studio 11 with its MCP Server enabled, and the `servicestudio-mcp-oml` skill installed.
- Access to the `aOneMobile` and `aOne_Mobile_Lib` modules on me-dev.
- For API tests: your own `.mobileapi_token` and `.mobileapi_login` files in your tests folder. How to create them without typing the secret into a chat is in [`references/testing.md`](skills/aone-mobile-api-screen/references/testing.md).

## Never commit secrets

`.gitignore` blocks `.mobileapi_token`, `.mobileapi_login`, logs and `.skill` packages. Don't add tokens, passwords or personal data to skill files: the token for me-dev lives only in Service Center Site Properties and in your local test files.
