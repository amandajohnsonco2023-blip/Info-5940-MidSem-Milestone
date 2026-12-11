# Security Test Instructions

Margins follows the NFR-2 security essentials (the full Security Baseline extension is not enforced, Q21: B).

## 1. Automated Security Tests (in the regular suite)
| Area (NFR-2, NFR-7) | Where it is tested |
|---|---|
| Passwords hashed with bcrypt; login and sessions | `tests/services/test_accounts.py`, `tests/web/test_accounts_web.py`, `tests/unit/test_account_rules.py` |
| Role checks: members only, course instructors only, owners only (403 / 404) | `tests/web/` (every page), `tests/unit/test_web_rules.py`, CP1-CP5 |
| Private chat threads: another user, even an instructor, gets 404 | `tests/services/test_chat.py`, `tests/web/test_chat_web.py`, CP5 |
| Anonymity: student pages never receive an anonymous uploader's name | `tests/services/test_sources.py`, `tests/services/test_agent_tools.py`, CP4 |
| Input limits and validation (422) | `tests/unit/*_rules.py`, `tests/web/` |
| Upload allowlist (`.md`, `.txt`, `.pdf`) and 5 MB cap | `tests/web/test_sources_web.py`, `tests/unit/test_ingestion_rules.py` |
| Safe fetching: public http/https only, no private or loopback addresses, timeouts and size caps | `tests/services/test_safe_fetch.py`, `tests/unit/test_site_rules.py` |
| Prompt injection: note text is quoted as content, never instructions | `tests/services/test_agent_tools.py`, `tests/services/test_chat.py`, CP4 |
| Escaping: no `|safe` on user or model text; Markdown with raw HTML disabled | `tests/web/test_guides_web.py`, `tests/web/test_chat_web.py` |
| Secrets: settings validation, `.env` git-ignored, key never logged | `tests/web/test_settings_env.py` |
| No network in tests: any real connection fails the test | `tests/conftest.py` |

## 2. Dependency Vulnerability Scan
```bash
uv export --format requirements-txt --no-hashes --no-dev > /tmp/margins-req.txt
uvx pip-audit -r /tmp/margins-req.txt --disable-pip --no-deps
```
Expected: "No known vulnerabilities found" (the editable project itself is skipped).

## 3. Static Security Scan
```bash
uvx bandit -r app -q -ll
```
Expected: no High findings. Two Medium findings (B704, `Markup` in `app/web/markdown.py` and `app/chat/render.py`) are reviewed and accepted: both wrap Markdown output that was rendered with raw HTML disabled, so user and model text is already escaped; `render.py` only inserts `<a>` links around `[n]` markers with integer values. Both are covered by the escaping tests above.

## 4. Manual Checks (browser)
- Log in as a student and open a Coverage URL: 403. Open another student's chat thread URL: 404.
- Upload a note containing `<script>alert(1)</script>` and a line telling the assistant to ignore its rules; check that the guide and chat show the text as text and follow neither.
