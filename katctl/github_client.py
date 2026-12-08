from __future__ import annotations

import base64
import json
import urllib.error
import urllib.request
from typing import Any, Protocol, runtime_checkable

from katctl.config import KatConfig, resolve_github_token


class GitHubError(RuntimeError):
    """Raised when a GitHub API or transport operation fails."""


@runtime_checkable
class GitHubTransport(Protocol):
    def list_repos(
        self,
        owner: str,
        include_private: bool = False,
        include_forks: bool = False,
        include_archived: bool = False,
    ) -> list[dict[str, Any]]: ...

    def get_repo(self, full_name: str) -> dict[str, Any]: ...

    def get_repo_tree(self, full_name: str, ref: str = "HEAD") -> list[str]: ...

    def get_file_content(
        self, full_name: str, path: str, ref: str | None = None
    ) -> str | None: ...

    def update_repo_metadata(
        self,
        full_name: str,
        description: str | None = None,
        topics: list[str] | None = None,
        homepage: str | None = None,
    ) -> dict[str, Any]: ...

    def create_polish_pr(
        self,
        full_name: str,
        branch: str,
        title: str,
        body: str,
        files: dict[str, str],
        base_branch: str | None = None,
    ) -> dict[str, Any]: ...


class LiveGitHubTransport:
    """GitHub REST API v3 transport using stdlib urllib.request."""

    def __init__(
        self, token: str, base_url: str = "https://api.github.com"
    ) -> None:
        self.token = token
        self.base_url = base_url.rstrip("/")

    def _request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
    ) -> Any:
        url = f"{self.base_url}{path}"
        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {self.token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "katctl/0.1.0",
        }
        data: bytes | None = None
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"

        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise GitHubError(f"GitHub API {method} {path} failed ({exc.code}): {detail}") from exc
        except urllib.error.URLError as exc:
            raise GitHubError(f"GitHub API {method} {path} network error: {exc.reason}") from exc

    def list_repos(
        self,
        owner: str,
        include_private: bool = False,
        include_forks: bool = False,
        include_archived: bool = False,
    ) -> list[dict[str, Any]]:
        repos: list[dict[str, Any]] = []
        page = 1
        while True:
            batch = self._request(
                "GET", f"/users/{owner}/repos?per_page=100&page={page}"
            )
            if not batch:
                break
            for r in batch:
                if not include_private and r.get("private"):
                    continue
                if not include_forks and r.get("fork"):
                    continue
                if not include_archived and r.get("archived"):
                    continue
                repos.append(r)
            if len(batch) < 100:
                break
            page += 1
        return repos

    def get_repo(self, full_name: str) -> dict[str, Any]:
        return self._request("GET", f"/repos/{full_name}")

    def get_repo_tree(self, full_name: str, ref: str = "HEAD") -> list[str]:
        data = self._request(
            "GET", f"/repos/{full_name}/git/trees/{ref}?recursive=1"
        )
        return [
            item["path"]
            for item in data.get("tree", [])
            if item.get("type") == "blob"
        ]

    def get_file_content(
        self, full_name: str, path: str, ref: str | None = None
    ) -> str | None:
        query = f"?ref={ref}" if ref else ""
        try:
            data = self._request("GET", f"/repos/{full_name}/contents/{path}{query}")
        except GitHubError as exc:
            if "(404)" in str(exc):
                return None
            raise
        content_b64 = data.get("content", "")
        if not content_b64:
            return None
        return base64.b64decode(content_b64).decode("utf-8", errors="replace")

    def update_repo_metadata(
        self,
        full_name: str,
        description: str | None = None,
        topics: list[str] | None = None,
        homepage: str | None = None,
    ) -> dict[str, Any]:
        patch_body: dict[str, Any] = {}
        if description is not None:
            patch_body["description"] = description
        if homepage is not None:
            patch_body["homepage"] = homepage
        repo_data = (
            self._request("PATCH", f"/repos/{full_name}", patch_body)
            if patch_body
            else self.get_repo(full_name)
        )
        if topics is not None:
            self._request("PUT", f"/repos/{full_name}/topics", {"names": topics})
            repo_data["topics"] = topics
        return repo_data

    def create_polish_pr(
        self,
        full_name: str,
        branch: str,
        title: str,
        body: str,
        files: dict[str, str],
        base_branch: str | None = None,
    ) -> dict[str, Any]:
        repo = self.get_repo(full_name)
        base = base_branch or repo.get("default_branch", "main")
        ref_data = self._request("GET", f"/repos/{full_name}/git/ref/heads/{base}")
        base_sha = ref_data["object"]["sha"]

        self._request(
            "POST",
            f"/repos/{full_name}/git/refs",
            {"ref": f"refs/heads/{branch}", "sha": base_sha},
        )

        for file_path, content in files.items():
            existing_sha: str | None = None
            try:
                existing = self._request(
                    "GET", f"/repos/{full_name}/contents/{file_path}?ref={branch}"
                )
                existing_sha = existing.get("sha")
            except GitHubError:
                existing_sha = None

            put_payload: dict[str, Any] = {
                "message": f"polish: update {file_path}",
                "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
                "branch": branch,
            }
            if existing_sha:
                put_payload["sha"] = existing_sha
            self._request(
                "PUT", f"/repos/{full_name}/contents/{file_path}", put_payload
            )

        return self._request(
            "POST",
            f"/repos/{full_name}/pulls",
            {"title": title, "body": body, "head": branch, "base": base},
        )


class MockGitHubTransport:
    """In-memory mock GitHub transport seeded with demo repositories."""

    def __init__(self) -> None:
        self._repos: dict[str, dict[str, Any]] = {
            "demo/bare-repo": {
                "full_name": "demo/bare-repo",
                "name": "bare-repo",
                "owner": {"login": "demo"},
                "description": "",
                "homepage": "",
                "topics": [],
                "private": False,
                "fork": False,
                "archived": False,
                "default_branch": "main",
                "language": "Python",
                "stargazers_count": 1,
                "html_url": "https://github.com/demo/bare-repo",
            },
            "demo/polished-repo": {
                "full_name": "demo/polished-repo",
                "name": "polished-repo",
                "owner": {"login": "demo"},
                "description": "A well-documented Python CLI tool.",
                "homepage": "https://example.com/polished-repo",
                "topics": ["python", "cli", "automation"],
                "private": False,
                "fork": False,
                "archived": False,
                "default_branch": "main",
                "language": "Python",
                "stargazers_count": 42,
                "html_url": "https://github.com/demo/polished-repo",
            },
        }
        self._files: dict[str, dict[str, str]] = {
            "demo/bare-repo": {
                "main.py": "def main():\n    print('hello')\n",
            },
            "demo/polished-repo": {
                "README.md": "# polished-repo\n\nA well-documented Python CLI tool.\n",
                "LICENSE": "MIT License\n",
                "pyproject.toml": "[project]\nname = 'polished-repo'\n",
                ".github/workflows/ci.yml": "name: CI\n",
            },
        }
        self._prs: list[dict[str, Any]] = []

    def list_repos(
        self,
        owner: str,
        include_private: bool = False,
        include_forks: bool = False,
        include_archived: bool = False,
    ) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for full_name, repo in self._repos.items():
            if owner and not full_name.startswith(f"{owner}/"):
                continue
            if not include_private and repo.get("private"):
                continue
            if not include_forks and repo.get("fork"):
                continue
            if not include_archived and repo.get("archived"):
                continue
            results.append(dict(repo))
        return results

    def get_repo(self, full_name: str) -> dict[str, Any]:
        if full_name not in self._repos:
            raise GitHubError(f"Repository not found: {full_name}")
        return dict(self._repos[full_name])

    def get_repo_tree(self, full_name: str, ref: str = "HEAD") -> list[str]:
        if full_name not in self._files:
            raise GitHubError(f"Repository not found: {full_name}")
        return sorted(self._files[full_name].keys())

    def get_file_content(
        self, full_name: str, path: str, ref: str | None = None
    ) -> str | None:
        if full_name not in self._files:
            raise GitHubError(f"Repository not found: {full_name}")
        return self._files[full_name].get(path)

    def update_repo_metadata(
        self,
        full_name: str,
        description: str | None = None,
        topics: list[str] | None = None,
        homepage: str | None = None,
    ) -> dict[str, Any]:
        if full_name not in self._repos:
            raise GitHubError(f"Repository not found: {full_name}")
        repo = self._repos[full_name]
        if description is not None:
            repo["description"] = description
        if topics is not None:
            repo["topics"] = list(topics)
        if homepage is not None:
            repo["homepage"] = homepage
        return dict(repo)

    def create_polish_pr(
        self,
        full_name: str,
        branch: str,
        title: str,
        body: str,
        files: dict[str, str],
        base_branch: str | None = None,
    ) -> dict[str, Any]:
        if full_name not in self._repos:
            raise GitHubError(f"Repository not found: {full_name}")
        self._files[full_name].update(files)
        pr_num = len(self._prs) + 1
        pr = {
            "number": pr_num,
            "title": title,
            "body": body,
            "head": branch,
            "base": base_branch or self._repos[full_name]["default_branch"],
            "html_url": f"https://github.com/{full_name}/pull/{pr_num}",
        }
        self._prs.append(pr)
        return pr


def build_github_transport(
    config: KatConfig, transport_override: str | None = None
) -> tuple[GitHubTransport, str]:
    """Select and construct a GitHubTransport ('live' or 'mock')."""
    choice = (transport_override or config.transport or "auto").lower()
    token, _ = resolve_github_token(config)

    if choice == "mock":
        return MockGitHubTransport(), "mock"
    if choice == "live":
        if not token:
            raise GitHubError(
                "Live GitHub transport requested but no token is configured."
            )
        return LiveGitHubTransport(token), "live"
    if choice == "auto":
        if token:
            return LiveGitHubTransport(token), "live"
        return MockGitHubTransport(), "mock"
    raise GitHubError(f"Unknown transport mode: {choice}")
