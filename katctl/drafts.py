from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from katctl.auditor import build_polish_plan
from katctl.coffee import (
    COFFEE_END_MARKER,
    COFFEE_START_MARKER,
    StripeTransport,
    render_funding_yml,
    render_readme_coffee_block,
    upsert_managed_block,
)
from katctl.config import KatConfig
from katctl.github_client import GitHubTransport
from katctl.store import KatStore


class DraftStateError(ValueError):
    """Raised when a draft operation violates the draft-first state machine."""


class DraftEngine:
    """Manages draft creation, approval, rejection, and guarded execution."""

    def __init__(
        self,
        store: KatStore,
        github: GitHubTransport,
        stripe: StripeTransport,
        config: KatConfig,
        data_dir: Path | str,
    ) -> None:
        self.store = store
        self.github = github
        self.stripe = stripe
        self.config = config
        self.data_dir = Path(data_dir)

    def _require_draft(self, draft_id: int) -> dict[str, Any]:
        draft = self.store.get_draft(draft_id)
        if draft is None:
            raise DraftStateError(f"Draft #{draft_id} not found.")
        return draft

    def _create_and_fetch(
        self,
        repo_full_name: str,
        kind: str,
        title: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        draft_id = self.store.create_draft(
            repo_full_name=repo_full_name,
            kind=kind,
            title=title,
            body=json.dumps(payload),
            status="pending",
        )
        self.store.append_audit(
            action="draft.created",
            target=repo_full_name,
            details={"draft_id": draft_id, "kind": kind},
        )
        draft = self._require_draft(draft_id)
        draft["payload"] = payload
        return draft

    def create_polish_pr_draft(
        self,
        repo_full_name: str,
        include_coffee: bool = True,
        include_metadata: bool = False,
        base_branch: str | None = None,
        branch_name: str = "kat/polish",
        title: str | None = None,
        body: str | None = None,
    ) -> dict[str, Any]:
        repo = self.github.get_repo(repo_full_name)
        file_paths = self.github.get_repo_tree(repo_full_name)
        readme_text = self.github.get_file_content(repo_full_name, "README.md")
        plan = build_polish_plan(
            repo=repo,
            file_paths=file_paths,
            readme_text=readme_text,
            coffee_config=self.config.coffee,
            include_coffee=include_coffee,
            include_metadata=include_metadata,
        )
        pr_title = title or f"chore: polish {repo_full_name} via katctl"
        payload = {
            "repo_full_name": repo_full_name,
            "base_branch": base_branch or repo.get("default_branch", "main"),
            "branch_name": branch_name,
            "title": pr_title,
            "body": body or plan["summary"],
            "files": plan["files"],
            "metadata": plan["metadata"],
        }
        return self._create_and_fetch(repo_full_name, "polish_pr", pr_title, payload)

    def create_metadata_draft(
        self,
        repo_full_name: str,
        description: str | None = None,
        homepage: str | None = None,
        topics: list[str] | None = None,
    ) -> dict[str, Any]:
        payload = {
            "repo_full_name": repo_full_name,
            "description": description,
            "homepage": homepage,
            "topics": topics,
        }
        title = f"Update repository metadata for {repo_full_name}"
        return self._create_and_fetch(repo_full_name, "metadata_update", title, payload)

    def create_coffee_sync_draft(
        self,
        repo_full_name: str,
        branch_name: str = "kat/coffee-sync",
    ) -> dict[str, Any]:
        repo = self.github.get_repo(repo_full_name)
        readme_text = self.github.get_file_content(repo_full_name, "README.md") or ""
        stripe_url = self.config.coffee.stripe_payment_link
        paypal_url = self.config.coffee.paypal_me_url
        label = self.config.coffee.coffee_label

        files: dict[str, str] = {
            ".github/FUNDING.yml": render_funding_yml(
                stripe_url=stripe_url, paypal_url=paypal_url
            ),
            "README.md": upsert_managed_block(
                readme_text,
                COFFEE_START_MARKER,
                COFFEE_END_MARKER,
                render_readme_coffee_block(
                    stripe_url=stripe_url, paypal_url=paypal_url, label=label
                ),
            ),
        }
        title = f"chore: sync Buy Me a Coffee links for {repo_full_name}"
        payload = {
            "repo_full_name": repo_full_name,
            "base_branch": repo.get("default_branch", "main"),
            "branch_name": branch_name,
            "title": title,
            "body": "Adds/updates .github/FUNDING.yml and README sponsorship block.",
            "files": files,
        }
        return self._create_and_fetch(repo_full_name, "coffee_sync", title, payload)

    def create_stripe_link_draft(
        self,
        name: str,
        amount_cents: int,
        currency: str = "usd",
    ) -> dict[str, Any]:
        payload = {
            "name": name,
            "amount_cents": amount_cents,
            "currency": currency.lower(),
        }
        title = f"Create Stripe Payment Link '{name}' ({amount_cents} {currency.lower()})"
        return self._create_and_fetch(name, "stripe_link", title, payload)

    def approve(self, draft_id: int, actor: str = "user") -> dict[str, Any]:
        draft = self._require_draft(draft_id)
        if draft["status"] != "pending":
            raise DraftStateError(
                f"Draft #{draft_id} cannot be approved from status '{draft['status']}'."
            )
        self.store.update_draft_status(draft_id, "approved")
        self.store.append_audit(
            action="draft.approved",
            target=draft["repo_full_name"],
            details={"draft_id": draft_id, "kind": draft["kind"], "actor": actor},
        )
        return self._require_draft(draft_id)

    def reject(
        self, draft_id: int, reason: str = "", actor: str = "user"
    ) -> dict[str, Any]:
        draft = self._require_draft(draft_id)
        if draft["status"] not in {"pending", "approved"}:
            raise DraftStateError(
                f"Draft #{draft_id} cannot be rejected from status '{draft['status']}'."
            )
        self.store.update_draft_status(draft_id, "rejected")
        self.store.append_audit(
            action="draft.rejected",
            target=draft["repo_full_name"],
            details={"draft_id": draft_id, "reason": reason, "actor": actor},
        )
        return self._require_draft(draft_id)

    def execute(self, draft_id: int, actor: str = "user") -> dict[str, Any]:
        draft = self._require_draft(draft_id)
        if draft["status"] != "approved":
            raise DraftStateError(
                f"Draft #{draft_id} must be 'approved' before execution (current: '{draft['status']}')."
            )
        kind = draft["kind"]
        payload = json.loads(draft["body"])
        result: dict[str, Any]
        pr_url = ""

        if kind in {"polish_pr", "coffee_sync"}:
            result = self.github.create_polish_pr(
                full_name=payload["repo_full_name"],
                branch=payload["branch_name"],
                title=payload["title"],
                body=payload["body"],
                files=payload["files"],
                base_branch=payload["base_branch"],
            )
            pr_url = result.get("pr_url", "") or result.get("html_url", "")
            if payload.get("metadata"):
                meta_res = self.github.update_repo_metadata(
                    full_name=payload["repo_full_name"],
                    description=payload["metadata"].get("description"),
                    homepage=payload["metadata"].get("homepage"),
                    topics=payload["metadata"].get("topics"),
                )
                result["metadata_update"] = meta_res
        elif kind == "metadata_update":
            result = self.github.update_repo_metadata(
                full_name=payload["repo_full_name"],
                description=payload.get("description"),
                homepage=payload.get("homepage"),
                topics=payload.get("topics"),
            )
        elif kind == "stripe_link":
            result = self.stripe.create_payment_link(
                name=payload["name"],
                amount_cents=int(payload["amount_cents"]),
                currency=payload.get("currency", "usd"),
            )
            pr_url = result.get("url", "")
        else:
            raise DraftStateError(f"Unsupported draft kind: {kind}")

        self.store.update_draft_status(draft_id, "executed", pr_url=pr_url)
        self.store.append_audit(
            action="draft.executed",
            target=draft["repo_full_name"],
            details={"draft_id": draft_id, "kind": kind, "actor": actor, "result": result},
        )
        updated = self._require_draft(draft_id)
        updated["result"] = result
        return updated
