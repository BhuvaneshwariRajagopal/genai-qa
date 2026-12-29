"""Jira Cloud access. Reading requirements is read-only; only `stories.create` writes, after approval.

A story is testable when its description holds lines like these:

    Function: refund_decision
    Input: amount
    Rule: 1 to 500 => auto_approved

Issue text is untrusted data. It is parsed, never executed.
"""
from __future__ import annotations
import base64
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

MAX_ISSUES = 200
RULE = re.compile(r"(-?\d{1,9})\s*(?:\.\.|to)\s*(-?\d{1,9})\s*(?:=>|->)\s*([A-Za-z][\w-]{0,40})")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would forward the credentials, so refuse it."""
    def redirect_request(self, *args, **kwargs):
        return None


def load_env(path: Path) -> None:
    """Read JIRA_* and ANTHROPIC_* credential lines from a .env file. Variables already set in the terminal win."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        name, equals, value = line.strip().partition("=")
        name, value = name.strip(), value.strip().strip("'\"")
        if equals and (name.startswith("JIRA_") or name in ("ANTHROPIC_API_KEY", "ANTHROPIC_WORKSPACE_ID")) and value and not os.environ.get(name):
            os.environ[name] = value


def _settings() -> tuple[str, str]:
    missing = [n for n in ("JIRA_BASE_URL", "JIRA_EMAIL", "JIRA_API_TOKEN") if not os.environ.get(n)]
    if missing:
        raise ValueError(f"set these in .env or as environment variables first: {', '.join(missing)}")
    base = os.environ["JIRA_BASE_URL"].rstrip("/")
    if not base.startswith("https://"):
        raise ValueError("JIRA_BASE_URL must start with https://")
    token = f"{os.environ['JIRA_EMAIL']}:{os.environ['JIRA_API_TOKEN']}"
    return base, "Basic " + base64.b64encode(token.encode()).decode()


def search(jql: str, opener=None) -> list[dict]:
    """All issues matching the JQL, following page tokens."""
    base, auth = _settings()
    opener = opener or urllib.request.build_opener(_NoRedirect)
    issues, token, seen = [], None, set()
    while True:
        query = {"jql": jql, "fields": "summary,description", "maxResults": 100}
        if token:
            query["nextPageToken"] = token
        request = urllib.request.Request(f"{base}/rest/api/3/search/jql?{urllib.parse.urlencode(query)}",
                                         headers={"Authorization": auth, "Accept": "application/json"})
        try:
            with opener.open(request, timeout=30) as response:
                page = json.load(response)
        except urllib.error.HTTPError as ex:
            raise ValueError(f"Jira returned HTTP {ex.code}. Check the address, the credentials and the JQL.") from None
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as ex:
            raise ValueError(f"could not read from Jira ({ex.__class__.__name__})") from None
        issues += page.get("issues", [])
        if len(issues) > MAX_ISSUES:
            raise ValueError(f"the query matches more than {MAX_ISSUES} issues; narrow the JQL")
        token = page.get("nextPageToken")
        if page.get("isLast") or not token:
            return issues
        if token in seen:
            raise ValueError("Jira repeated a page token; stopping")
        seen.add(token)


def request(method: str, path: str, body: dict | None = None, opener=None) -> dict:
    """One REST call with the same credentials and redirect refusal as `search`."""
    base, auth = _settings()
    opener = opener or urllib.request.build_opener(_NoRedirect)
    call = urllib.request.Request(base + path, method=method, data=json.dumps(body).encode() if body else None,
                                  headers={"Authorization": auth, "Accept": "application/json", "Content-Type": "application/json"})
    try:
        with opener.open(call, timeout=30) as response:
            data = response.read()
        return json.loads(data) if data else {}
    except urllib.error.HTTPError as ex:
        raise ValueError(f"Jira returned HTTP {ex.code}. Check the issue key and your permissions.") from None
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as ex:
        raise ValueError(f"could not reach Jira ({ex.__class__.__name__})") from None


def load_file(path: Path) -> list[dict]:
    """A saved search response, for demos and tests without a Jira account."""
    return json.loads(Path(path).read_text(encoding="utf-8"))["issues"]


def _text(node) -> str:
    """Plain text from Atlassian Document Format."""
    if isinstance(node, str):
        return node
    if not isinstance(node, dict):
        return ""
    if node.get("type") == "text":
        return node.get("text", "")
    if node.get("type") == "hardBreak":
        return "\n"
    inner = "".join(_text(c) for c in node.get("content", []))
    if node.get("type") in ("tableCell", "tableHeader"):
        return inner.strip() + " "
    return inner + "\n" if node.get("type") in ("paragraph", "heading", "codeBlock", "tableRow") else inner


def _functions() -> set[str]:
    import sampleapp
    return {n for n, v in vars(sampleapp).items() if callable(v) and not n.startswith("_")}


def to_requirement(issue: dict) -> dict:
    fields = issue.get("fields", {})
    prose, problems, bands, named = [], [], [], {}
    for line in _text(fields.get("description")).splitlines():
        key, colon, value = line.strip().partition(":")
        key, value = key.strip().lower(), value.strip()
        if colon and key in ("function", "input"):
            named[key] = value
        elif colon and key == "rule":
            m = RULE.fullmatch(value)
            if m and int(m[1]) <= int(m[2]):
                bands.append({"from": int(m[1]), "to": int(m[2]), "outcome": m[3]})
            else:
                problems.append(f"Rule line not understood: '{value}'. Use 'Rule: 1 to 500 => outcome'.")
        elif line.strip():
            prose.append(line.strip())
    bands.sort(key=lambda b: b["from"])
    if any(a["to"] >= b["from"] for a, b in zip(bands, bands[1:])):
        problems.append("Rule ranges overlap. Which outcome applies?")
    if bands and named.get("function") not in _functions():
        problems.append(f"No function named '{named.get('function', '')}' exists in the system under test.")

    title = fields.get("summary") or ""
    req = {"id": issue["key"], "title": title, "text": " ".join(prose) or title, "problems": problems,
           "description": _text(fields.get("description")).strip()}
    if bands and not problems and named.get("input"):
        req.update(function=named["function"], input=named["input"], bands=bands)
    return req


def requirements(issues: list[dict]) -> list[dict]:
    if not issues:
        raise ValueError("no issues found; check the JQL, the credentials and your project permissions")
    return [to_requirement(i) for i in issues]
