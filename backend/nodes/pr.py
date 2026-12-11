from __future__ import annotations

import ast
import asyncio
import difflib
import html as html_module
import json
import os
import re
import shlex
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import httpx

from engine.registry import register as register_node
from engine.types import Item, NodeContext, NodeDefinition, NodeProperty

from .ai import _provider_properties
from .ai_backend import ask_json, ask_text, resolve_ai_settings
from .analysis import analyze

GITHUB_API = "https://api.github.com"

CONTEXT_PROFILES: dict[str, dict[str, Any]] = {
    "custom": {
        "contextFiles": "",
        "testGlobs": ["tests/**/test_*.py"],
        "outputDirs": [],
    },
    "pytest-api": {
        "contextFiles": (
            "AGENTS.md,CLAUDE.md,README.md,pyproject.toml,pytest.ini,setup.cfg,"
            "conftest.py,api/**/*.py,clients/**/*.py,factories/**/*.py,"
            "schemas/**/*.py,services/**/*.py,utils/**/*.py"
        ),
        "testGlobs": ["tests/**/test_*.py"],
        "outputDirs": [
            "tests/generated",
            "api/generated",
            "clients/generated",
            "factories/generated",
        ],
    },
    "pytest-pom": {
        "contextFiles": (
            "AGENTS.md,CLAUDE.md,README.md,pyproject.toml,pytest.ini,setup.cfg,"
            "conftest.py,pages/**/*.py,components/**/*.py,fixtures/**/*.py,"
            "utils/**/*.py"
        ),
        "testGlobs": ["tests/**/test_*.py"],
        "outputDirs": [
            "tests/generated",
            "pages/generated",
            "components/generated",
            "fixtures/generated",
        ],
    },
    "playwright-pom": {
        "contextFiles": (
            "AGENTS.md,CLAUDE.md,README.md,playwright.config.ts,playwright.config.js,"
            "tsconfig.json,package.json,pages/**/*.ts,components/**/*.ts,"
            "fixtures/**/*.ts,utils/**/*.ts"
        ),
        "testGlobs": [
            "tests/**/*.spec.ts",
            "tests/**/*.spec.js",
            "tests/**/test_*.ts",
            "tests/**/test_*.js",
        ],
        "outputDirs": ["tests/generated", "pages/generated", "fixtures/generated"],
    },
    "postman": {
        "contextFiles": (
            "AGENTS.md,README.md,postman/**/*.json,collections/**/*.json,"
            "environments/**/*.json"
        ),
        "testGlobs": [],
        "outputDirs": ["postman/generated"],
    },
}

_CONVENTION_NAMES = {
    "agents.md",
    "claude.md",
    "readme.md",
    "pyproject.toml",
    "pytest.ini",
    "setup.cfg",
    "tox.ini",
    "tsconfig.json",
    "package.json",
    "conftest.py",
    "playwright.config.ts",
    "playwright.config.js",
    "jest.config.js",
    "jest.config.ts",
}


def _profile_config(name: str) -> dict[str, Any]:
    return CONTEXT_PROFILES.get(name, CONTEXT_PROFILES["custom"])


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None or value == "":
        return default
    return str(value).lower() in ("1", "true", "yes", "on")


def _merged_input(context: NodeContext) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    for item in context.input or []:
        if isinstance(item.json, dict):
            merged.update(item.json)
    return merged


def _project_root(context: NodeContext, params: dict[str, Any]) -> Path:
    configured = str(params.get("projectRoot") or "").strip()
    if configured:
        return Path(configured).expanduser().resolve()
    env_root = str(context.env.get("PROJECT_ROOT") or "").strip()
    if env_root:
        return Path(env_root).expanduser().resolve()
    return Path.cwd().resolve()


def _emit_event(context: NodeContext, stage: str, kind: str, text: str, **extra: Any) -> None:
    if not context.emit:
        return
    context.emit(
        {
            "type": "ai",
            "stage": stage,
            "kind": kind,
            "text": text,
            "ts": extra.pop("ts", datetime.now(timezone.utc).isoformat()),
            **extra,
        }
    )


def _ai_bridge(context: NodeContext, stage: str) -> Callable[[dict[str, Any]], None]:
    def on_event(event: dict[str, Any]) -> None:
        if not context.emit:
            return
        context.emit(
            {
                "type": "ai",
                "stage": event.get("stage") or stage,
                "kind": event.get("kind") or "status",
                "text": event.get("text") or "",
                "ts": event.get("ts"),
                "elapsedMs": event.get("elapsedMs"),
            }
        )

    return on_event


def _ai_available(settings: Any) -> bool:
    if settings.provider == "opencode":
        return True
    return bool(getattr(settings, "api_key", ""))


async def _run_command_stream(
    command: list[str],
    *,
    cwd: Path | None,
    timeout: float,
    on_line: Callable[[str, str], None] | None = None,
) -> tuple[int, str, str]:
    process = await asyncio.create_subprocess_exec(
        *command,
        cwd=str(cwd) if cwd else None,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout_lines: list[str] = []
    stderr_lines: list[str] = []

    async def reader(stream: Any, sink: list[str], channel: str) -> None:
        if stream is None:
            return
        while True:
            raw = await stream.readline()
            if not raw:
                break
            text = raw.decode("utf-8", "replace").rstrip("\r\n")
            if not text:
                continue
            sink.append(text)
            if on_line:
                try:
                    on_line(channel, text)
                except Exception:  # noqa: BLE001
                    pass

    tasks = [asyncio.create_task(reader(process.stdout, stdout_lines, "stdout"))]
    if process.stderr is not None:
        tasks.append(asyncio.create_task(reader(process.stderr, stderr_lines, "stderr")))
    try:
        if timeout and timeout > 0:
            await asyncio.wait_for(asyncio.gather(*tasks), timeout=timeout)
        else:
            await asyncio.gather(*tasks)
        code = await process.wait()
    except asyncio.TimeoutError:
        process.kill()
        await process.wait()
        raise ValueError(f"command timed out after {timeout} seconds") from None
    except asyncio.CancelledError:
        process.kill()
        await process.wait()
        raise
    return code, "\n".join(stdout_lines), "\n".join(stderr_lines)


def _parse_junit(xml_text: str) -> list[dict[str, Any]]:
    root = ET.fromstring(xml_text)
    tests: list[dict[str, Any]] = []
    for case in root.iter("testcase"):
        name = case.get("name") or "test"
        classname = case.get("classname")
        full_name = f"{classname}::{name}" if classname else name
        failure = case.find("failure")
        error = case.find("error")
        skipped = case.find("skipped")
        passed = failure is None and error is None and skipped is None
        message = None
        for node in (failure, error):
            if node is not None:
                message = node.get("message") or (node.text or "").strip()
                break
        duration = case.get("time")
        try:
            duration_value = float(duration) if duration is not None else None
        except (TypeError, ValueError):
            duration_value = None
        tests.append(
            {
                "name": full_name,
                "method": None,
                "url": "",
                "status": None,
                "passed": passed,
                "skipped": skipped is not None,
                "error": message,
                "assertions": [],
                "duration": duration_value,
            }
        )
    return tests


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# --------------------------------------------------------------------------- #
# pr.context
# --------------------------------------------------------------------------- #


async def _git(
    repo: Path, args: list[str], timeout: float = 0
) -> tuple[int, str, str]:
    return await _run_command_stream(
        ["git", "-C", str(repo), *args], cwd=None, timeout=timeout
    )


def _files_from_diff(diff_text: str) -> list[dict[str, Any]]:
    files: list[dict[str, Any]] = []
    seen: set[str] = set()
    current: dict[str, Any] | None = None
    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            parts = line.split()
            path = parts[3] if len(parts) >= 4 else ""
            if path.startswith("b/"):
                path = path[2:]
            current = {"status": "M", "path": path} if path else None
            if current is not None and path not in seen:
                seen.add(path)
                files.append(current)
            continue
        if current is None:
            continue
        if line.startswith("new file mode"):
            current["status"] = "A"
        elif line.startswith("deleted file mode"):
            current["status"] = "D"
    return files


def _title_from_description(description: str, base_ref: str, head_ref: str) -> str:
    for line in description.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
    return f"Local diff {base_ref}...{head_ref or 'working tree'}"


async def _local_pr_context(
    repo: Path,
    base_ref: str,
    head_ref: str,
    description_file: str,
    diff_file: str,
    max_diff_chars: int,
) -> dict[str, Any]:
    if not repo.exists():
        raise ValueError(f"Local repository path does not exist: {repo}")

    if description_file:
        description = Path(description_file).read_text(encoding="utf-8", errors="replace")
    elif diff_file:
        description = ""
    else:
        code, out, _ = await _git(repo, ["log", "-1", "--format=%B", head_ref or "HEAD"])
        description = out.strip() if code == 0 else ""

    if diff_file:
        diff_text = Path(diff_file).read_text(encoding="utf-8", errors="replace")
        files = _files_from_diff(diff_text)
        stat_out = ""
        current_ref = ""
    else:
        diff_args = ["diff", f"{base_ref}...{head_ref}"] if head_ref else ["diff", base_ref]
        code, out, err = await _git(repo, diff_args)
        if code != 0:
            raise ValueError(f"git diff failed: {err or out}")
        diff_text = out

        stat_code, stat_out, _ = await _git(repo, ["diff", "--stat", base_ref])
        name_code, name_out, _ = await _git(
            repo,
            ["diff", "--name-status", f"{base_ref}...{head_ref}"]
            if head_ref
            else ["diff", "--name-status", base_ref],
        )

        files = []
        if name_code == 0:
            for line in name_out.splitlines():
                parts = line.split("\t")
                if len(parts) >= 2:
                    files.append({"status": parts[0], "path": parts[-1]})

        if not head_ref:
            code, others, _ = await _git(repo, ["ls-files", "--others", "--exclude-standard"])
            if code == 0 and others.strip():
                blocks = [diff_text] if diff_text else []
                known = {entry.get("path") for entry in files}
                for relative in others.splitlines():
                    relative = relative.strip()
                    if not relative or relative in known:
                        continue
                    candidate = repo / relative
                    if not candidate.is_file():
                        continue
                    try:
                        content = candidate.read_text(encoding="utf-8", errors="replace")
                    except OSError:
                        continue
                    if "\x00" in content:
                        continue
                    body = "\n".join(f"+{line}" for line in content.splitlines())
                    blocks.append(
                        f"diff --git a/{relative} b/{relative}\n"
                        "new file mode 100644\n--- /dev/null\n"
                        f"+++ b/{relative}\n{body}"
                    )
                    files.append({"status": "A", "path": relative})
                diff_text = "\n".join(blocks)

        _, current_ref, _ = await _git(repo, ["rev-parse", "--abbrev-ref", "HEAD"])

    if max_diff_chars and max_diff_chars > 0:
        truncated = len(diff_text) > max_diff_chars
        diff_text = diff_text[:max_diff_chars]
    else:
        truncated = False

    return {
        "source": "local",
        "repo": str(repo),
        "title": _title_from_description(
            description, base_ref, head_ref or current_ref.strip()
        ),
        "description": description,
        "baseRef": base_ref,
        "headRef": head_ref or current_ref.strip(),
        "files": files,
        "diff": diff_text,
        "diffTruncated": truncated,
        "stat": stat_out.strip(),
        "diffChars": len(diff_text),
    }


async def _github_headers(token: str) -> dict[str, str]:
    return {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "testops-n8n",
    }


async def _github_pr_context(
    repo: str, number: int, token: str, max_diff_chars: int
) -> dict[str, Any]:
    if not repo or not number:
        raise ValueError("GitHub PR source requires 'repo' (owner/name) and 'prNumber'")
    if not token:
        raise ValueError("GitHub PR source requires a token (credential, GITHUB_TOKEN or token field)")

    headers = await _github_headers(token)
    timeout = None
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        listing = await client.get(f"{GITHUB_API}/repos/{repo}/pulls/{number}", headers=headers)
        if listing.status_code >= 400:
            raise ValueError(
                f"GitHub PR request failed ({listing.status_code}): {listing.text[:500]}"
            )
        pr = listing.json()

        files: list[dict[str, Any]] = []
        page = 1
        while True:
            response = await client.get(
                f"{GITHUB_API}/repos/{repo}/pulls/{number}/files",
                headers=headers,
                params={"per_page": 100, "page": page},
            )
            if response.status_code >= 400:
                raise ValueError(
                    f"GitHub files request failed ({response.status_code}): {response.text[:500]}"
                )
            batch = response.json()
            for entry in batch:
                files.append(
                    {
                        "status": entry.get("status"),
                        "path": entry.get("filename"),
                        "additions": entry.get("additions"),
                        "deletions": entry.get("deletions"),
                        "patch": entry.get("patch") or "",
                    }
                )
            if len(batch) < 100:
                break
            page += 1

        diff_response = await client.get(
            f"{GITHUB_API}/repos/{repo}/pulls/{number}",
            headers={**headers, "Accept": "application/vnd.github.v3.diff"},
        )
        diff_text = diff_response.text if diff_response.status_code < 400 else ""
        if not diff_text:
            diff_text = "\n".join(entry.get("patch") or "" for entry in files)

    if max_diff_chars and max_diff_chars > 0:
        truncated = len(diff_text) > max_diff_chars
        diff_text = diff_text[:max_diff_chars]
    else:
        truncated = False

    return {
        "source": "github",
        "repo": repo,
        "prNumber": number,
        "title": pr.get("title") or f"PR #{number}",
        "description": pr.get("body") or "",
        "baseRef": (pr.get("base") or {}).get("ref"),
        "headRef": (pr.get("head") or {}).get("ref"),
        "files": files,
        "diff": diff_text,
        "diffTruncated": truncated,
        "additions": pr.get("additions"),
        "deletions": pr.get("deletions"),
        "changedFiles": pr.get("changed_files"),
        "url": pr.get("html_url"),
        "diffChars": len(diff_text),
    }


def _register_pr_context() -> None:
    async def execute(context: NodeContext) -> dict[str, list[Item]]:
        params = context.params
        upstream = _merged_input(context)
        source = str(params.get("source") or "local").lower()
        max_diff_chars = _as_int(params.get("maxDiffChars"), 0)

        token = str(params.get("token") or "").strip()
        credential_id = params.get("credentialId")
        if credential_id:
            credential = context.credentials.get(str(credential_id))
            token = token or str(
                credential.get("token")
                or credential.get("apiToken")
                or credential.get("apiKey")
                or ""
            )
        token = token or str(context.env.get("GITHUB_TOKEN") or "")

        pr_number = _as_int(params.get("prNumber"), 0)
        if not pr_number:
            body = upstream.get("body") if isinstance(upstream.get("body"), dict) else upstream
            pull = body.get("pull_request") if isinstance(body, dict) else None
            pr_number = _as_int(
                (pull or {}).get("number") if isinstance(pull, dict) else body.get("number")
            )

        if source == "github":
            data = await _github_pr_context(
                str(params.get("repo") or ""),
                pr_number,
                token,
                max_diff_chars,
            )
        else:
            repo = Path(
                str(params.get("localPath") or context.env.get("PROJECT_ROOT") or Path.cwd())
            ).expanduser().resolve()
            data = await _local_pr_context(
                repo,
                str(params.get("baseRef") or "master"),
                str(params.get("headRef") or ""),
                str(params.get("descriptionFile") or ""),
                str(params.get("diffFile") or ""),
                max_diff_chars,
            )

        context.log(
            f"PR context: {data.get('title')} · files={len(data.get('files') or [])} · "
            f"diff={data.get('diffChars', 0)} chars"
        )
        _emit_event(
            context,
            "pr",
            "status",
            f"Loaded PR context: {data.get('title')} ({len(data.get('files') or [])} files)",
        )
        return {"main": [Item(json={**upstream, **data})]}

    register_node(
        NodeDefinition(
            type="pr.context",
            display_name="Read PR / diff",
            description=(
                "Load a pull request (GitHub API) or a local git diff as the feature context "
                "that drives test generation."
            ),
            group="trigger",
            is_trigger=True,
            properties=[
                NodeProperty(
                    name="source",
                    display_name="Source",
                    type="options",
                    default="local",
                    options=[
                        {"label": "Local git diff", "value": "local"},
                        {"label": "GitHub PR (API)", "value": "github"},
                    ],
                    description="local — локальный git-дифф; github — PR через API. Пример: local",
                ),
                NodeProperty(
                    name="repo",
                    display_name="GitHub repo (owner/name)",
                    type="string",
                    default="",
                    description="Только для source=github. Пример: octocat/hello-world",
                ),
                NodeProperty(
                    name="prNumber",
                    display_name="PR number",
                    type="number",
                    default=0,
                    description="Номер PR. Пример: 42",
                ),
                NodeProperty(
                    name="credentialId",
                    display_name="GitHub credential",
                    type="credential",
                    credential_type="http",
                    default="",
                    description="Credential with a token/apiToken field. Falls back to GITHUB_TOKEN.",
                ),
                NodeProperty(
                    name="token",
                    display_name="Token (optional)",
                    type="string",
                    default="",
                    description="Токен GitHub (лучше через credential). Пример: ghp_xxx",
                ),
                NodeProperty(
                    name="localPath",
                    display_name="Local repository path",
                    type="string",
                    default="",
                    description="Defaults to PROJECT_ROOT or the current working directory.",
                ),
                NodeProperty(
                    name="baseRef",
                    display_name="Base ref",
                    type="string",
                    default="master",
                    description="Базовая ветка/коммит для сравнения. Пример: master или origin/main",
                ),
                NodeProperty(
                    name="headRef",
                    display_name="Head ref (optional)",
                    type="string",
                    default="",
                    description="Empty = current working tree / HEAD.",
                ),
                NodeProperty(
                    name="descriptionFile",
                    display_name="Description file (optional)",
                    type="string",
                    default="",
                    description="Read the PR description from this file instead of git/API.",
                ),
                NodeProperty(
                    name="diffFile",
                    display_name="Diff file (optional)",
                    type="string",
                    default="",
                    description="Read the diff from this file instead of git/API.",
                ),
                NodeProperty(
                    name="maxDiffChars",
                    display_name="Max diff chars",
                    type="number",
                    default=0,
                    description="0 = no limit. Send the full diff to the AI.",
                ),
            ],
            execute=execute,
        )
    )


# --------------------------------------------------------------------------- #
# qa.generateTestCases
# --------------------------------------------------------------------------- #


def _timeout_property() -> NodeProperty:
    return NodeProperty(
        name="timeoutSeconds",
        display_name="Timeout (sec)",
        type="number",
        default=0,
        description="0 = no limit. The AI may work as long as needed.",
    )


def _register_generate_test_cases() -> None:
    async def execute(context: NodeContext) -> dict[str, list[Item]]:
        upstream = _merged_input(context)
        settings = resolve_ai_settings(context)
        if not _ai_available(settings):
            raise ValueError("generateTestCases needs an AI provider or an API key")

        language = str(context.params.get("language") or "ru")
        max_cases = _as_int(context.params.get("maxTestCases"), 0)
        extra = str(context.params.get("extraInstructions") or "")
        max_diff_chars = _as_int(context.params.get("maxDiffChars"), 0)
        diff_text = str(upstream.get("diff") or "")
        if max_diff_chars and max_diff_chars > 0:
            diff_text = diff_text[:max_diff_chars]

        system = (
            "You are a senior QA engineer. Given a pull request description and its diff, "
            "produce executable test cases for the new or changed functionality. "
            "Return ONLY valid JSON with this shape: "
            '{"summary": string, "risks": [string], '
            '"testCases": [{"id": string, "title": string, '
            '"priority": "high|medium|low", "type": "api|ui|unit|integration", '
            '"preconditions": string, '
            '"steps": [{"action": string, "data": any, "expected": string}], '
            '"expected": string}]}. '
            f"Write human-facing text in language '{language}'. "
            "Base cases on the actual diff, not on guesses. Cover happy paths, validation, "
            "error handling and edge cases introduced by the change."
        )
        if max_cases > 0:
            system += f" Return at most {max_cases} test cases."
        if extra:
            system += f" Additional instructions: {extra}"

        user = json.dumps(
            {
                "pr": {
                    "title": upstream.get("title"),
                    "description": upstream.get("description"),
                    "baseRef": upstream.get("baseRef"),
                    "headRef": upstream.get("headRef"),
                    "files": [entry.get("path") for entry in upstream.get("files") or []],
                },
                "diff": diff_text,
            },
            ensure_ascii=False,
        )

        context.log(
            f"AI test cases: provider={settings.provider}, model={settings.model or 'default'}, "
            f"diff={len(diff_text)} chars, "
            f"description={len(str(upstream.get('description') or ''))} chars"
        )
        payload = await ask_json(
            settings,
            [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            on_event=_ai_bridge(context, "test-cases"),
        )

        if isinstance(payload, list):
            test_cases = payload
            summary = ""
            risks: list[Any] = []
        elif isinstance(payload, dict):
            test_cases = payload.get("testCases") or payload.get("test_cases") or payload.get("cases") or []
            summary = str(payload.get("summary") or "")
            risks = payload.get("risks") or []
        else:
            raise ValueError(f"AI returned an unexpected test case payload: {str(payload)[:400]}")

        if not isinstance(test_cases, list) or not test_cases:
            raise ValueError("AI returned no test cases")

        context.log(f"Сгенерировано тест-кейсов: {len(test_cases)}")
        _emit_event(context, "test-cases", "done", f"Generated {len(test_cases)} test case(s)")
        compact = {key: value for key, value in upstream.items() if key not in ("diff", "patch")}
        return {
            "main": [
                Item(
                    json={
                        **compact,
                        "testCases": test_cases,
                        "testCaseSummary": summary,
                        "testCaseRisks": risks,
                        "testCasesProvider": settings.provider,
                        "testCasesModel": settings.model,
                    }
                )
            ]
        }

    register_node(
        NodeDefinition(
            type="qa.generateTestCases",
            display_name="AI: generate test cases",
            description="Ask the AI to write test cases for the PR/feature described by upstream data.",
            group="qa",
            properties=[
                *_provider_properties(),
                NodeProperty(
                    name="language",
                    display_name="Language",
                    type="options",
                    default="ru",
                    options=[
                        {"label": "Russian", "value": "ru"},
                        {"label": "English", "value": "en"},
                    ],
                    description="Язык тест-кейсов. Пример: ru",
                ),
                NodeProperty(
                    name="maxTestCases",
                    display_name="Max test cases (0 = all)",
                    type="number",
                    default=0,
                    description="0 — без лимита. Пример: 20",
                ),
                NodeProperty(
                    name="maxDiffChars",
                    display_name="Max diff chars (0 = all)",
                    type="number",
                    default=0,
                    description="0 — отправить весь дифф. Пример: 200000",
                ),
                NodeProperty(
                    name="extraInstructions",
                    display_name="Extra instructions",
                    type="text",
                    default="",
                    rows=4,
                    description=(
                        "Доп. указания модели. Пример: Сфокусируйся на валидации полей."
                    ),
                ),
                _timeout_property(),
            ],
            execute=execute,
        )
    )


# --------------------------------------------------------------------------- #
# qa.generateAutotests
# --------------------------------------------------------------------------- #


def _safe_target(base: Path, relative: str) -> Path:
    candidate = (base / relative).resolve()
    if base.resolve() != candidate and base.resolve() not in candidate.parents:
        raise ValueError(f"Autotest path escapes testsDir: {relative}")
    return candidate


IGNORED_CONTEXT_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "dist",
    "build",
    "data",
    "reports",
    "generated",
    ".tmp",
    ".playwright-mcp",
}


def _is_secret_file(name: str) -> bool:
    lowered = name.lower()
    return (
        lowered == "credentials.json"
        or lowered.startswith(".env")
        or lowered.endswith((".pem", ".key", ".p12", ".pfx"))
    )


def _project_tree(root: Path, depth: int, max_entries: int) -> list[str]:
    entries: list[str] = []

    def walk(directory: Path, level: int) -> None:
        if level > depth or len(entries) >= max_entries:
            return
        try:
            children = sorted(
                directory.iterdir(), key=lambda item: (not item.is_dir(), item.name.lower())
            )
        except OSError:
            return
        for child in children:
            if len(entries) >= max_entries:
                return
            name = child.name
            if _is_secret_file(name):
                continue
            if child.is_dir():
                if name in IGNORED_CONTEXT_DIRS or name.startswith("."):
                    continue
                entries.append(f"{child.relative_to(root).as_posix()}/")
                walk(child, level + 1)
            else:
                entries.append(child.relative_to(root).as_posix())

    walk(root, 1)
    return entries


def _project_context(
    root: Path,
    patterns: str,
    test_globs: list[str],
    include_existing_tests: bool,
    max_files: int,
    per_file_chars: int,
    total_chars: int,
) -> list[dict[str, str]]:
    files: list[dict[str, str]] = []
    seen: set[str] = set()

    def add(path: Path, kind: str) -> None:
        if len(files) >= max_files:
            return
        try:
            relative = path.relative_to(root)
        except ValueError:
            return
        key = relative.as_posix()
        parts = relative.parts
        if key in seen or _is_secret_file(path.name):
            return
        if any(part in IGNORED_CONTEXT_DIRS for part in parts) or "generated" in parts:
            return
        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return
        if "\x00" in content:
            return
        if per_file_chars and len(content) > per_file_chars:
            content = content[:per_file_chars] + "\n... [truncated]"
        seen.add(key)
        files.append({"path": key, "kind": kind, "content": content})

    for raw_pattern in patterns.split(","):
        pattern = raw_pattern.strip()
        if not pattern:
            continue
        for path in sorted(root.glob(pattern)):
            if path.is_file():
                kind = (
                    "convention"
                    if path.name.lower() in _CONVENTION_NAMES
                    else "support_code"
                )
                add(path, kind)
    if include_existing_tests:
        for pattern in test_globs or ["tests/**/test_*.py"]:
            for path in sorted(root.glob(pattern)):
                if path.is_file():
                    add(path, "existing_test")

    if total_chars and total_chars > 0:
        total = 0
        capped: list[dict[str, str]] = []
        for entry in files:
            if total >= total_chars:
                break
            remaining = total_chars - total
            content = entry["content"]
            if len(content) > remaining:
                content = content[:remaining] + "\n... [truncated]"
            capped.append({**entry, "content": content})
            total += len(content)
        files = capped
    return files


def _extract_rules(context_files: list[dict[str, str]]) -> list[str]:
    rules: list[str] = []
    for entry in context_files:
        if entry.get("kind") != "convention":
            continue
        if Path(entry["path"]).name.lower() not in ("agents.md", "claude.md"):
            continue
        for line in entry["content"].splitlines():
            stripped = line.strip()
            if stripped.startswith(("- ", "* ")):
                rules.append(stripped[2:].strip())
            elif re.match(r"^\d+\.\s+", stripped):
                rules.append(re.sub(r"^\d+\.\s+", "", stripped).strip())
    return list(dict.fromkeys(rule for rule in rules if rule))[:100]


def _resolve_output_dirs(
    project_root: Path,
    primary_tests_dir: str,
    output_dirs_raw: str,
    profile: dict[str, Any],
) -> list[Path]:
    if output_dirs_raw.strip():
        items = [item.strip() for item in output_dirs_raw.split(",") if item.strip()]
    elif profile.get("outputDirs"):
        items = list(profile["outputDirs"])
    else:
        items = [primary_tests_dir]

    resolved: list[Path] = []
    for item in items:
        path = Path(item)
        if not path.is_absolute():
            path = project_root / path
        path = path.resolve()
        if path == project_root or project_root not in path.parents:
            raise ValueError(f"Output dir must be inside projectRoot: {item}")
        if path not in resolved:
            resolved.append(path)

    primary = Path(primary_tests_dir)
    if not primary.is_absolute():
        primary = project_root / primary
    primary = primary.resolve()
    if primary != project_root and project_root in primary.parents and primary not in resolved:
        resolved.insert(0, primary)
    return resolved


def _safe_output(
    project_root: Path,
    relative: str,
    output_dirs: list[Path],
    primary_dir: Path,
) -> Path:
    raw = Path(str(relative or "").strip())
    if str(raw) in ("", "."):
        raise ValueError("Autotest path is empty")
    dirs = [directory.resolve() for directory in output_dirs]

    def inside(candidate: Path) -> bool:
        return any(
            candidate == directory or directory in candidate.parents for directory in dirs
        )

    if raw.is_absolute():
        candidate = raw.resolve()
        if not inside(candidate):
            raise ValueError(f"Autotest path escapes allowed output dirs: {relative}")
        return candidate

    project_candidate = (project_root / raw).resolve()
    if inside(project_candidate):
        return project_candidate

    first = raw.parts[0] if raw.parts else ""
    if first and (project_root / first).exists():
        raise ValueError(
            f"Path '{relative}' points to an existing project path outside allowed output "
            f"dirs: {[str(d.relative_to(project_root)) for d in dirs]}"
        )

    legacy_candidate = (primary_dir / raw).resolve()
    if inside(legacy_candidate):
        return legacy_candidate

    raise ValueError(f"Autotest path escapes allowed output dirs: {relative}")


def _unified_diff(old: str, new: str, path: str, max_chars: int = 4000) -> str:
    diff = list(
        difflib.unified_diff(
            old.splitlines(),
            new.splitlines(),
            fromfile=f"a/{path}",
            tofile=f"b/{path}",
            lineterm="",
        )
    )
    text = "\n".join(diff)
    if len(text) > max_chars:
        text = text[:max_chars] + "\n... [truncated]"
    return text


def _plan_changes(
    files: list[dict[str, Any]],
    project_root: Path,
    output_dirs: list[Path],
    primary_dir: Path,
) -> list[dict[str, Any]]:
    changes: list[dict[str, Any]] = []
    for entry in files:
        if not isinstance(entry, dict):
            continue
        relative = str(entry.get("path") or "").strip()
        content = entry.get("content")
        if not relative or not isinstance(content, str):
            continue
        target = _safe_output(project_root, relative, output_dirs, primary_dir)
        try:
            display_path = target.relative_to(project_root).as_posix()
        except ValueError:
            display_path = target.as_posix()
        exists = target.exists()
        old = target.read_text(encoding="utf-8", errors="replace") if exists else ""
        if exists and old == content:
            status = "unchanged"
        elif exists:
            status = "update"
        else:
            status = "create"
        changes.append(
            {
                "path": display_path,
                "status": status,
                "diff": _unified_diff(old, content, display_path)
                if exists and old != content
                else "",
                "content": content,
                "target": target,
            }
        )
    return changes


def _validate_generated(
    changes: list[dict[str, Any]], params: dict[str, Any]
) -> dict[str, Any]:
    syntax_errors: list[str] = []
    rule_violations: list[str] = []
    forbid_classes = _as_bool(params.get("forbidClasses"), False)
    require_parametrize = _as_bool(params.get("requireParametrize"), False)
    forbid_network = _as_bool(params.get("forbidNetwork"), False)

    for change in changes:
        path = change["path"]
        content = change["content"]
        if path.endswith(".py"):
            try:
                ast.parse(content)
            except SyntaxError as error:
                syntax_errors.append(f"{path}: {error.msg} (line {error.lineno})")
            if forbid_classes and re.search(r"^\s*class\s+\w+", content, re.MULTILINE):
                rule_violations.append(f"{path}: classes are not allowed")
            if (
                require_parametrize
                and re.search(r"^\s*def test_", content, re.MULTILINE)
                and "@pytest.mark.parametrize" not in content
            ):
                rule_violations.append(f"{path}: @pytest.mark.parametrize is required")
            if forbid_network and re.search(
                r"\b(requests|httpx|urllib|subprocess|socket)\.", content
            ):
                rule_violations.append(f"{path}: network/subprocess usage is forbidden")
    return {
        "ok": not syntax_errors and not rule_violations,
        "syntaxErrors": syntax_errors,
        "ruleViolations": rule_violations,
    }


def _ensure_packages(
    target: Path, project_root: Path, output_dirs: list[Path]
) -> list[str]:
    created: list[str] = []
    if target.suffix != ".py":
        return created
    for directory in output_dirs:
        if target == directory or directory in target.parents:
            if "tests" in directory.parts:
                continue
            current = target.parent
            while True:
                init = current / "__init__.py"
                if not init.exists():
                    init.write_text("", encoding="utf-8")
                    created.append(init.relative_to(project_root).as_posix())
                if current == directory or current == project_root:
                    break
                current = current.parent
    return created


def _register_generate_autotests() -> None:
    async def execute(context: NodeContext) -> dict[str, list[Item]]:
        upstream = _merged_input(context)
        settings = resolve_ai_settings(context)
        if not _ai_available(settings):
            raise ValueError("generateAutotests needs an AI provider or an API key")

        test_cases = upstream.get("testCases") or []
        if not isinstance(test_cases, list) or not test_cases:
            raise ValueError("generateAutotests requires 'testCases' from the previous node")

        framework = str(context.params.get("framework") or "pytest")
        language = str(context.params.get("language") or "python")
        tests_dir_raw = str(context.params.get("testsDir") or "tests/generated")
        project_root = _project_root(context, context.params)
        base = Path(tests_dir_raw)
        if not base.is_absolute():
            base = project_root / base
        base = base.resolve()
        extra = str(context.params.get("extraInstructions") or "")

        profile_name = str(context.params.get("contextProfile") or "custom")
        profile = _profile_config(profile_name)
        output_dirs = _resolve_output_dirs(
            project_root,
            tests_dir_raw,
            str(context.params.get("outputDirs") or ""),
            profile,
        )
        output_dirs_rel = [
            directory.relative_to(project_root).as_posix()
            if directory != project_root and project_root in directory.parents
            else str(directory)
            for directory in output_dirs
        ]
        primary_dir = output_dirs[0] if output_dirs else base

        read_context = _as_bool(context.params.get("readProjectContext"), True)
        tree: list[str] = []
        context_files: list[dict[str, str]] = []
        rules: list[str] = []
        if read_context:
            user_patterns = str(context.params.get("contextFiles") or "").strip()
            profile_patterns = str(profile.get("contextFiles") or "").strip()
            patterns = ",".join(item for item in (profile_patterns, user_patterns) if item)
            if not patterns:
                patterns = (
                    "AGENTS.md,CLAUDE.md,README.md,pyproject.toml,pytest.ini,"
                    "setup.cfg,conftest.py"
                )
            context_files = _project_context(
                project_root,
                patterns,
                list(profile.get("testGlobs") or []),
                _as_bool(context.params.get("includeExistingTests"), True),
                _as_int(context.params.get("contextMaxFiles"), 20),
                _as_int(context.params.get("contextFileChars"), 6000),
                _as_int(context.params.get("contextMaxChars"), 20000),
            )
            tree = _project_tree(
                project_root,
                _as_int(context.params.get("contextTreeDepth"), 3),
                _as_int(context.params.get("contextTreeEntries"), 200),
            )
            rules = _extract_rules(context_files)

        system = (
            "You are a senior test automation engineer. Write runnable autotests that implement "
            "the provided test cases. Return ONLY valid JSON with this shape: "
            '{"files": [{"path": string, "content": string}], "notes": [string]}. '
            f"Framework: {framework}. Language: {language}. "
            f"Allowed output directories (relative to projectRoot): {output_dirs_rel}. "
            "For each file, 'path' MUST be relative to projectRoot and MUST start with one of "
            "the allowed output directories. Never return absolute paths and never use '..'. "
            "Put test files under the primary tests output directory; when you need new page "
            "objects, endpoint clients, factories, fixtures or schemas, put them in the matching "
            "allowed output directory and import them using the project's package style. "
            "Write complete files including imports and package __init__ files when creating "
            "new Python packages. Tests must be self-contained and runnable. "
            "IMPORTANT: follow the project's existing architecture and conventions EXACTLY — "
            "file layout, naming, imports, POM/endpoint-factory patterns, fixtures and assertion "
            "style. Reuse existing helpers from architecture.supportCode and "
            "architecture.existingTests. Do not invent a new test structure. "
            "Do not include explanations outside the JSON."
        )
        if rules:
            system += " MANDATORY PROJECT RULES:\n- " + "\n- ".join(rules[:60])
        if extra:
            system += f" Additional instructions: {extra}"

        user = json.dumps(
            {
                "framework": framework,
                "language": language,
                "outputDirectories": output_dirs_rel,
                "projectRoot": str(project_root),
                "feature": {
                    "title": upstream.get("title"),
                    "description": upstream.get("description"),
                    "files": [entry.get("path") for entry in upstream.get("files") or []],
                },
                "architecture": {
                    "tree": tree,
                    "rules": rules,
                    "conventions": [
                        {"path": entry["path"], "content": entry["content"]}
                        for entry in context_files
                        if entry["kind"] == "convention"
                    ],
                    "supportCode": [
                        {"path": entry["path"], "content": entry["content"]}
                        for entry in context_files
                        if entry["kind"] == "support_code"
                    ],
                    "existingTests": [
                        {"path": entry["path"], "content": entry["content"]}
                        for entry in context_files
                        if entry["kind"] == "existing_test"
                    ],
                },
                "testCases": test_cases,
            },
            ensure_ascii=False,
        )

        if read_context:
            names = ", ".join(entry["path"] for entry in context_files[:8])
            if len(context_files) > 8:
                names += f", … (+{len(context_files) - 8})"
            context.log(
                f"AI autotests: read project context (profile={profile_name}): "
                f"{len(context_files)} files, {len(tree)} tree entries, {len(rules)} rules "
                f"({names or 'none'})"
            )
            _emit_event(
                context,
                "autotests",
                "status",
                f"read project context: {len(context_files)} files, {len(tree)} tree entries, "
                f"{len(rules)} rules",
            )

        context.log(
            f"AI autotests: provider={settings.provider}, model={settings.model or 'default'}, "
            f"framework={framework}, testCases={len(test_cases)}, outputs={output_dirs_rel}"
        )
        payload = await ask_json(
            settings,
            [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            on_event=_ai_bridge(context, "autotests"),
        )

        files = payload.get("files") if isinstance(payload, dict) else None
        notes = payload.get("notes") if isinstance(payload, dict) else None
        if not isinstance(files, list) or not files:
            raise ValueError(f"AI returned no autotest files: {str(payload)[:400]}")

        dry_run = _as_bool(context.params.get("dryRun"), False)
        changes = _plan_changes(files, project_root, output_dirs, primary_dir)
        if not changes:
            raise ValueError("AI response contained no valid files to write")

        if _as_bool(context.params.get("cleanFirst"), False) and not dry_run:
            for directory in output_dirs:
                if not directory.exists():
                    continue
                for existing in directory.rglob("*"):
                    if existing.is_file() and existing.suffix in (
                        ".py",
                        ".js",
                        ".ts",
                        ".tsx",
                        ".jsx",
                        ".json",
                    ):
                        existing.unlink()

        written: list[str] = []
        created_packages: list[str] = []
        if not dry_run:
            for change in changes:
                if change["status"] == "unchanged":
                    written.append(change["path"])
                    continue
                target: Path = change["target"]
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(change["content"], encoding="utf-8")
                written.append(change["path"])
                created_packages.extend(_ensure_packages(target, project_root, output_dirs))
                _emit_event(
                    context,
                    "autotests",
                    "status",
                    f"wrote {change['path']} ({len(change['content'])} chars)",
                )

        validator: dict[str, Any] = {"ok": True, "syntaxErrors": [], "ruleViolations": []}
        if _as_bool(context.params.get("validateGenerated"), True):
            validator = _validate_generated(changes, context.params)
            if not validator["ok"]:
                problems = validator["syntaxErrors"] + validator["ruleViolations"]
                context.log(
                    f"AI autotests validation issues: syntax={len(validator['syntaxErrors'])}, "
                    f"rules={len(validator['ruleViolations'])}"
                )
                _emit_event(context, "autotests", "error", "validation: " + "; ".join(problems[:6]))
                if _as_bool(context.params.get("failOnValidationError"), False):
                    raise ValueError(
                        "Generated autotests failed validation: " + "; ".join(problems)
                    )

        statuses: dict[str, int] = {}
        for change in changes:
            statuses[change["status"]] = statuses.get(change["status"], 0) + 1
        if dry_run:
            planned = ", ".join(
                f"{change['path']} ({change['status']})" for change in changes[:10]
            )
            if len(changes) > 10:
                planned += f", … (+{len(changes) - 10})"
            context.log(f"Dry-run planned files: {planned}")
            _emit_event(context, "autotests", "status", f"dry-run: {planned}")
        context.log(
            f"Автотесты ({'dry-run' if dry_run else 'записаны'}): "
            f"{len(changes)} файлов {statuses}, validation={'ok' if validator['ok'] else 'issues'}"
        )
        _emit_event(
            context,
            "autotests",
            "done",
            f"{'planned' if dry_run else 'written'} {len(changes)} file(s), "
            f"validation={'ok' if validator['ok'] else 'issues'}",
        )
        return {
            "main": [
                Item(
                    json={
                        **upstream,
                        "autotestFiles": written,
                        "plannedFiles": [change["path"] for change in changes],
                        "changes": [
                            {
                                "path": change["path"],
                                "status": change["status"],
                                "diff": change["diff"],
                            }
                            for change in changes
                        ],
                        "autotestNotes": notes or [],
                        "createdPackages": created_packages,
                        "validation": validator,
                        "dryRun": dry_run,
                        "contextProfile": profile_name,
                        "outputDirs": output_dirs_rel,
                        "testsDir": str(primary_dir),
                        "framework": framework,
                        "autotestsProvider": settings.provider,
                    }
                )
            ]
        }

    register_node(
        NodeDefinition(
            type="qa.generateAutotests",
            display_name="AI: write autotests",
            description=(
                "Ask the AI to implement the test cases as autotests and write them into the "
                "configured framework folder."
            ),
            group="qa",
            properties=[
                *_provider_properties(),
                NodeProperty(
                    name="framework",
                    display_name="Framework",
                    type="options",
                    default="pytest",
                    options=[
                        {"label": "pytest (Python)", "value": "pytest"},
                        {"label": "Jest (JS/TS)", "value": "jest"},
                        {"label": "Playwright", "value": "playwright"},
                        {"label": "Postman/Newman", "value": "postman"},
                    ],
                    description="Фреймворк автотестов. Пример: pytest",
                ),
                NodeProperty(
                    name="language",
                    display_name="Language",
                    type="string",
                    default="python",
                    description="Язык кода автотестов. Пример: python",
                ),
                NodeProperty(
                    name="testsDir",
                    display_name="Autotests folder",
                    type="string",
                    default="tests/generated",
                    description="Absolute, or relative to projectRoot.",
                ),
                NodeProperty(
                    name="projectRoot",
                    display_name="Project root",
                    type="string",
                    default="",
                    description="Defaults to PROJECT_ROOT or cwd.",
                ),
                NodeProperty(
                    name="cleanFirst",
                    display_name="Clean folder before writing",
                    type="boolean",
                    default=False,
                    description="true — удалить старые файлы в папке перед записью. Пример: false",
                ),
                NodeProperty(
                    name="extraInstructions",
                    display_name="Extra instructions",
                    type="text",
                    default="",
                    rows=4,
                    description=(
                        "Доп. указания модели. Пример: Импортируй backend как from nodes.pr import ..."
                    ),
                ),
                NodeProperty(
                    name="readProjectContext",
                    display_name="Read project structure",
                    type="boolean",
                    default=True,
                    description=(
                        "Читать структуру проекта, конвенции и существующие тесты. "
                        "Пример: true"
                    ),
                ),
                NodeProperty(
                    name="contextFiles",
                    display_name="Convention files",
                    type="string",
                    default=(
                        "AGENTS.md,CLAUDE.md,README.md,pyproject.toml,pytest.ini,"
                        "setup.cfg,conftest.py"
                    ),
                    description=(
                        "Файлы/ glob-маски с конвенциями (через запятую). "
                        "Пример: AGENTS.md,tests/conftest.py,pyproject.toml"
                    ),
                ),
                NodeProperty(
                    name="includeExistingTests",
                    display_name="Include existing tests",
                    type="boolean",
                    default=True,
                    description=(
                        "Добавлять в контекст существующие tests/**/test_*.py "
                        "(кроме tests/generated). Пример: true"
                    ),
                ),
                NodeProperty(
                    name="contextMaxFiles",
                    display_name="Max context files",
                    type="number",
                    default=20,
                    description="Максимум файлов контекста. Пример: 20",
                ),
                NodeProperty(
                    name="contextMaxChars",
                    display_name="Max context chars (0 = all)",
                    type="number",
                    default=20000,
                    description="0 — без лимита. Пример: 20000",
                ),
                NodeProperty(
                    name="contextFileChars",
                    display_name="Max chars per file",
                    type="number",
                    default=6000,
                    description="Обрезка каждого файла контекста. Пример: 6000",
                ),
                NodeProperty(
                    name="contextTreeDepth",
                    display_name="Tree depth",
                    type="number",
                    default=3,
                    description="Глубина дерева проекта. Пример: 3",
                ),
                NodeProperty(
                    name="contextTreeEntries",
                    display_name="Max tree entries",
                    type="number",
                    default=200,
                    description="Максимум строк дерева. Пример: 200",
                ),
                NodeProperty(
                    name="contextProfile",
                    display_name="Architecture profile",
                    type="options",
                    default="custom",
                    options=[
                        {"label": "Custom", "value": "custom"},
                        {"label": "Python API (clients/factories)", "value": "pytest-api"},
                        {"label": "Python POM (pages/components)", "value": "pytest-pom"},
                        {"label": "Playwright POM", "value": "playwright-pom"},
                        {"label": "Postman", "value": "postman"},
                    ],
                    description=(
                        "Профиль архитектуры: задаёт контекст и разрешённые папки вывода. "
                        "Пример: pytest-api"
                    ),
                ),
                NodeProperty(
                    name="outputDirs",
                    display_name="Output dirs (comma-separated)",
                    type="string",
                    default="",
                    description=(
                        "Разрешённые папки для записи (от projectRoot). Пусто = из профиля. "
                        "Пример: tests/generated,pages/generated,api/generated"
                    ),
                ),
                NodeProperty(
                    name="dryRun",
                    display_name="Dry run (no writes)",
                    type="boolean",
                    default=False,
                    description=(
                        "Только сгенерировать и показать изменения (diff), без записи. "
                        "Пример: true"
                    ),
                ),
                NodeProperty(
                    name="validateGenerated",
                    display_name="Validate generated files",
                    type="boolean",
                    default=True,
                    description="Проверять синтаксис и правила после генерации. Пример: true",
                ),
                NodeProperty(
                    name="failOnValidationError",
                    display_name="Fail on validation error",
                    type="boolean",
                    default=False,
                    description="Падать, если валидация нашла ошибки. Пример: false",
                ),
                NodeProperty(
                    name="requireParametrize",
                    display_name="Require parametrize",
                    type="boolean",
                    default=False,
                    description=(
                        "Требовать @pytest.mark.parametrize для табличных тестов. "
                        "Пример: true"
                    ),
                ),
                NodeProperty(
                    name="forbidClasses",
                    display_name="Forbid test classes",
                    type="boolean",
                    default=False,
                    description="Запретить классы в сгенерированных тестах. Пример: true",
                ),
                NodeProperty(
                    name="forbidNetwork",
                    display_name="Forbid network/subprocess",
                    type="boolean",
                    default=False,
                    description=(
                        "Запретить requests/httpx/subprocess/socket в сгенерированном коде. "
                        "Пример: true"
                    ),
                ),
                _timeout_property(),
            ],
            execute=execute,
        )
    )


# --------------------------------------------------------------------------- #
# qa.runTests
# --------------------------------------------------------------------------- #


def _default_pytest_command(
    tests_dir: Path, project_root: Path, report_path: Path, extra_args: str
) -> list[str]:
    command = [
        sys.executable,
        "-m",
        "pytest",
        str(tests_dir),
        "-q",
        f"--junitxml={report_path}",
    ]
    if extra_args:
        command.extend(shlex.split(extra_args, posix=os.name != "nt"))
    return command


def _register_run_tests() -> None:
    async def execute(context: NodeContext) -> dict[str, list[Item]]:
        upstream = _merged_input(context)
        framework = str(context.params.get("framework") or upstream.get("framework") or "pytest")
        project_root = _project_root(context, context.params)
        tests_dir_raw = str(
            context.params.get("testsDir") or upstream.get("testsDir") or "tests/generated"
        )
        tests_dir = Path(tests_dir_raw)
        if not tests_dir.is_absolute():
            tests_dir = (project_root / tests_dir).resolve()

        timeout = float(context.params.get("timeoutSeconds") or 0)
        extra_args = str(context.params.get("extraArgs") or "")
        command_param = str(context.params.get("command") or "").strip()

        data_dir = Path(context.env.get("DATA_DIR") or (project_root / "data")).resolve()
        report_dir = data_dir / "reports"
        report_dir.mkdir(parents=True, exist_ok=True)
        report_path = report_dir / f"junit-{context.run_id[:12]}.xml"

        if command_param:
            if os.name == "nt":
                command = [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/s", "/c", command_param]
            else:
                command = ["bash", "-lc", command_param]
        else:
            if framework not in ("pytest", "python"):
                raise ValueError(
                    f"No auto command for framework '{framework}'. Set the 'command' parameter."
                )
            command = _default_pytest_command(tests_dir, project_root, report_path, extra_args)

        context.log(f"Запуск автотестов: {' '.join(command)}")
        _emit_event(context, "run", "status", f"Running: {' '.join(command)}")

        def on_line(channel: str, line: str) -> None:
            _emit_event(context, "run", "output", f"[{channel}] {line}")

        code, stdout, stderr = await _run_command_stream(
            command, cwd=project_root, timeout=timeout, on_line=on_line
        )

        tests: list[dict[str, Any]] = []
        if report_path.exists():
            try:
                tests = _parse_junit(report_path.read_text(encoding="utf-8", errors="replace"))
            except ET.ParseError as error:
                context.log(f"Не удалось разобрать JUnit отчёт: {error}", "warn")

        if not tests:
            tests = [
                {
                    "name": f"{framework} suite",
                    "method": None,
                    "url": "",
                    "status": None,
                    "passed": code == 0,
                    "skipped": False,
                    "error": None if code == 0 else (stderr[-800:] or stdout[-800:] or f"exit {code}"),
                    "assertions": [],
                    "duration": None,
                }
            ]

        analysis = analyze(tests)
        context.log(
            f"Автотесты завершились с кодом {code}; провалено "
            f"{analysis['summary']['failed']} из {analysis['summary']['total']}"
        )
        _emit_event(
            context,
            "run",
            "done",
            f"exit={code} passed={analysis['summary']['passed']} "
            f"failed={analysis['summary']['failed']}",
        )

        return {
            "main": [
                Item(
                    json={
                        **upstream,
                        "tests": tests,
                        "summary": analysis["summary"],
                        "analysis": analysis,
                        "exitCode": code,
                        "command": command,
                        "reportPath": str(report_path),
                        "stdoutTail": stdout[-8000:],
                        "stderrTail": stderr[-8000:],
                        "ranAt": _now(),
                    }
                )
            ]
        }

    register_node(
        NodeDefinition(
            type="qa.runTests",
            display_name="Run autotests",
            description=(
                "Execute the generated autotests (pytest auto-detect or a custom command), stream "
                "live output and parse JUnit results. No timeout when timeoutSeconds=0."
            ),
            group="qa",
            properties=[
                NodeProperty(
                    name="framework",
                    display_name="Framework",
                    type="options",
                    default="pytest",
                    options=[
                        {"label": "pytest (Python)", "value": "pytest"},
                        {"label": "Custom command", "value": "custom"},
                        {"label": "Jest", "value": "jest"},
                        {"label": "Playwright", "value": "playwright"},
                    ],
                    description="pytest запускается авто; для остальных задайте command. Пример: pytest",
                ),
                NodeProperty(
                    name="command",
                    display_name="Custom command",
                    type="string",
                    default="",
                    description="Overrides auto command. Run through cmd/bash.",
                ),
                NodeProperty(
                    name="testsDir",
                    display_name="Autotests folder",
                    type="string",
                    default="tests/generated",
                    description="Папка автотестов (абс. или от projectRoot). Пример: tests/generated",
                ),
                NodeProperty(
                    name="projectRoot",
                    display_name="Project root",
                    type="string",
                    default="",
                    description="Корень проекта. Пример: C:\\projects\\my-api",
                ),
                NodeProperty(
                    name="extraArgs",
                    display_name="Extra args",
                    type="string",
                    default="",
                    description="Доп. аргументы pytest. Пример: -p no:cacheprovider",
                ),
                _timeout_property(),
            ],
            execute=execute,
        )
    )


# --------------------------------------------------------------------------- #
# qa.fullReport
# --------------------------------------------------------------------------- #


def _deterministic_report(upstream: dict[str, Any], title: str) -> str:
    summary = upstream.get("summary") or {}
    analysis = upstream.get("analysis") or {}
    tests = upstream.get("tests") or []
    test_cases = upstream.get("testCases") or []
    files = upstream.get("autotestFiles") or []
    lines = [f"# {title}", ""]
    if upstream.get("description"):
        lines.extend(["## Feature", "", str(upstream.get("description")).strip(), ""])
    lines.extend(
        [
            "## Summary",
            "",
            f"- Test cases generated: {len(test_cases)}",
            f"- Autotest files: {len(files)}",
            f"- Tests run: {summary.get('total', len(tests))}",
            f"- Passed: {summary.get('passed', 0)}",
            f"- Failed: {summary.get('failed', 0)}",
            f"- Exit code: {upstream.get('exitCode')}",
            "",
        ]
    )
    if test_cases:
        lines.extend(["## Test cases", "", "| ID | Title | Priority |", "| --- | --- | --- |"])
        for case in test_cases:
            lines.append(
                f"| {case.get('id') or '—'} | {str(case.get('title') or '—').replace('|', '\\|')} | "
                f"{case.get('priority') or '—'} |"
            )
        lines.append("")
    if files:
        lines.extend(["## Autotest files", ""])
        lines.extend(f"- `{entry}`" for entry in files)
        lines.append("")
    failed = [test for test in tests if not test.get("passed")]
    if failed:
        lines.extend(["## Failed tests", "", "| Test | Error |", "| --- | --- |"])
        for test in failed:
            error = str(test.get("error") or "").replace("|", "\\|")[:200]
            lines.append(f"| {test.get('name')} | {error} |")
        lines.append("")
    recommendations = analysis.get("recommendations") or []
    if recommendations:
        lines.extend(["## Recommendations", ""])
        lines.extend(f"- {entry}" for entry in recommendations)
        lines.append("")
    return "\n".join(lines)


def _to_html(markdown: str, title: str) -> str:
    escaped = html_module.escape(markdown)
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html_module.escape(title)}</title>"
        "<style>body{font-family:system-ui,sans-serif;max-width:960px;margin:40px auto;"
        "padding:0 16px;line-height:1.5}pre{white-space:pre-wrap;background:#f6f8fa;"
        "padding:16px;border-radius:8px}</style></head><body>"
        f"<pre>{escaped}</pre></body></html>"
    )


def _register_full_report() -> None:
    async def execute(context: NodeContext) -> dict[str, list[Item]]:
        upstream = _merged_input(context)
        title = str(
            context.params.get("title")
            or f"QA report: {upstream.get('title') or context.workflow.name}"
        )
        language = str(context.params.get("language") or "ru")
        settings = resolve_ai_settings(context)

        markdown: str
        ai_used = False
        if _ai_available(settings):
            test_cases = upstream.get("testCases") or []
            tests = upstream.get("tests") or []
            digest = {
                "feature": {
                    "title": upstream.get("title"),
                    "description": upstream.get("description"),
                    "baseRef": upstream.get("baseRef"),
                    "headRef": upstream.get("headRef"),
                    "files": [entry.get("path") for entry in upstream.get("files") or []],
                },
                "testCases": test_cases,
                "autotestFiles": upstream.get("autotestFiles") or [],
                "generation": {
                    "contextProfile": upstream.get("contextProfile"),
                    "outputDirs": upstream.get("outputDirs"),
                    "dryRun": upstream.get("dryRun"),
                    "changes": upstream.get("changes"),
                    "createdPackages": upstream.get("createdPackages"),
                    "validation": upstream.get("validation"),
                },
                "runSummary": upstream.get("summary"),
                "analysis": {
                    "shortSummary": (upstream.get("analysis") or {}).get("shortSummary"),
                    "likelyProblems": (upstream.get("analysis") or {}).get("likelyProblems"),
                    "recommendations": (upstream.get("analysis") or {}).get("recommendations"),
                },
                "exitCode": upstream.get("exitCode"),
                "command": upstream.get("command"),
                "tests": [
                    {"name": test.get("name"), "passed": test.get("passed"), "error": test.get("error")}
                    for test in tests
                ],
                "failedTests": [
                    {"name": test.get("name"), "error": test.get("error")}
                    for test in tests
                    if not test.get("passed")
                ],
            }
            system = (
                "You are a QA lead. Write a complete Markdown report that explains what was "
                "implemented in this change, which test cases were generated, which autotests "
                "were written and how they performed. Include sections: What changed, Test "
                "case coverage, Autotests, Results, Problems and risks, Recommendations. "
                "Use ONLY facts from the provided JSON. The fields runSummary, tests, "
                "failedTests, exitCode and generation.validation are authoritative. Never claim "
                "a test passed if it is in failedTests. List every failed test and its error. "
                "Describe how the generated autotests follow the project's architecture and "
                "conventions, list generation.changes (create/update/unchanged) and any "
                "syntaxErrors or ruleViolations. Never claim full architecture compliance if "
                "generation.validation is not ok. Do not invent results. If all tests passed, "
                "say so explicitly with the counts. "
                f"Write in language '{language}'. Return only the Markdown, no code fences."
            )
            failed_count = sum(1 for test in tests if not test.get("passed"))
            context.log(
                f"AI report: provider={settings.provider}, model={settings.model or 'default'}, "
                f"tests={len(tests)}, failed={failed_count}"
            )
            try:
                markdown = await ask_text(
                    settings,
                    [
                        {"role": "system", "content": system},
                        {"role": "user", "content": json.dumps(digest, ensure_ascii=False)},
                    ],
                    on_event=_ai_bridge(context, "report"),
                )
                ai_used = True
            except Exception as error:  # noqa: BLE001
                context.log(f"AI report failed, falling back: {error}", "warn")
                markdown = _deterministic_report(upstream, title)
        else:
            markdown = _deterministic_report(upstream, title)

        if not markdown.lstrip().startswith("#"):
            markdown = f"# {title}\n\n{markdown}"

        result = {
            "title": title,
            "markdown": markdown,
            "html": _to_html(markdown, title),
            "analysis": upstream.get("analysis") or {},
            "summary": upstream.get("summary") or {},
            "generatedAt": _now(),
            "aiUsed": ai_used,
            "exitCode": upstream.get("exitCode"),
            "testCases": upstream.get("testCases") or [],
            "autotestFiles": upstream.get("autotestFiles") or [],
            "feature": {
                "title": upstream.get("title"),
                "description": upstream.get("description"),
                "baseRef": upstream.get("baseRef"),
                "headRef": upstream.get("headRef"),
                "files": [entry.get("path") for entry in upstream.get("files") or []],
            },
        }
        context.log(f"Итоговый отчёт готов ({len(markdown)} символов)")
        _emit_event(context, "report", "done", f"Report ready ({len(markdown)} chars)")
        return {"main": [Item(json=result)]}

    register_node(
        NodeDefinition(
            type="qa.fullReport",
            display_name="Full QA report",
            description=(
                "Build the final report: what was implemented, test cases, autotests, run "
                "results, problems and recommendations."
            ),
            group="qa",
            properties=[
                *_provider_properties(),
                NodeProperty(
                    name="title",
                    display_name="Title",
                    type="string",
                    default="",
                    description="Заголовок отчёта. Пример: Release 0.1 QA report",
                ),
                NodeProperty(
                    name="language",
                    display_name="Language",
                    type="options",
                    default="ru",
                    options=[
                        {"label": "Russian", "value": "ru"},
                        {"label": "English", "value": "en"},
                    ],
                    description="Язык отчёта. Пример: ru",
                ),
                _timeout_property(),
            ],
            execute=execute,
        )
    )


def register_nodes() -> None:
    _register_pr_context()
    _register_generate_test_cases()
    _register_generate_autotests()
    _register_run_tests()
    _register_full_report()
