from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from katctl.auditor import audit_repository
from katctl.coffee import (
    CoffeeValidationError,
    LiveStripeTransport,
    MockStripeTransport,
    StripeTransport,
    render_funding_yml,
    render_readme_coffee_block,
    validate_paypal_url,
    validate_stripe_url,
)
from katctl.config import (
    KatConfig,
    load_config,
    mask_secret,
    resolve_github_token,
    resolve_stripe_api_key,
    save_config,
)
from katctl.drafts import DraftEngine, DraftStateError
from katctl.github_client import GitHubError, build_github_transport
from katctl.store import KatStore


def _build_stripe_transport(mode: str, config: KatConfig) -> StripeTransport:
    if mode == "mock":
        return MockStripeTransport()
    api_key = resolve_stripe_api_key(config)
    if mode == "live":
        return LiveStripeTransport(api_key=api_key)
    if api_key:
        return LiveStripeTransport(api_key=api_key)
    return MockStripeTransport()


def _emit(payload: Any, as_json: bool, compact: bool) -> None:
    if as_json:
        if compact:
            print(json.dumps(payload, separators=(",", ":"), default=str))
        else:
            print(json.dumps(payload, indent=2, default=str))
        return
    if isinstance(payload, dict):
        for key, val in payload.items():
            print(f"{key}: {val}")
    else:
        print(payload)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="katctl",
        description="Kat — GitHub Repository Auditor, Polisher, and Sponsorship CLI",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    parser.add_argument("--compact", action="store_true", help="Compact JSON output")
    parser.add_argument(
        "--data-dir",
        default=str(Path.home() / ".katctl"),
        help="Directory for katctl config and SQLite store",
    )
    parser.add_argument(
        "--transport",
        choices=["auto", "live", "mock"],
        default="auto",
        help="Transport mode (auto, live, mock)",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    # auth
    auth_p = sub.add_parser("auth", help="Inspect authentication status")
    auth_sub = auth_p.add_subparsers(dest="auth_cmd", required=True)
    auth_sub.add_parser("status", help="Show GitHub & Stripe auth status")

    # repos
    repos_p = sub.add_parser("repos", help="Manage tracked repositories")
    repos_sub = repos_p.add_subparsers(dest="repos_cmd", required=True)
    repos_sub.add_parser("sync", help="Sync repositories from GitHub")
    repos_sub.add_parser("list", help="List synced repositories")

    # audit
    audit_p = sub.add_parser("audit", help="Run repository readiness audits")
    audit_sub = audit_p.add_subparsers(dest="audit_cmd", required=True)
    audit_run = audit_sub.add_parser("run", help="Audit one or all repositories")
    audit_run.add_argument("--repo", default="", help="Optional owner/name filter")

    # polish
    polish_p = sub.add_parser("polish", help="Draft repository polish PRs")
    polish_sub = polish_p.add_subparsers(dest="polish_cmd", required=True)
    polish_draft = polish_sub.add_parser("draft", help="Create a polish PR draft")
    polish_draft.add_argument("--repo", required=True, help="Target owner/name")
    polish_draft.add_argument(
        "--include-coffee", action="store_true", help="Include Buy Me a Coffee block"
    )
    polish_draft.add_argument(
        "--include-metadata", action="store_true", help="Include metadata updates"
    )

    # coffee
    coffee_p = sub.add_parser("coffee", help="Configure and render sponsorship links")
    coffee_sub = coffee_p.add_subparsers(dest="coffee_cmd", required=True)
    coffee_cfg = coffee_sub.add_parser("configure", help="Configure Stripe/PayPal URLs")
    coffee_cfg.add_argument("--stripe-url", default="", help="Stripe Payment Link URL")
    coffee_cfg.add_argument("--paypal-url", default="", help="PayPal.me URL")
    coffee_cfg.add_argument("--label", default="", help="Button/section label")
    coffee_sub.add_parser("render", help="Render FUNDING.yml and README block")
    coffee_link = coffee_sub.add_parser(
        "draft-stripe-link", help="Draft a new Stripe Payment Link"
    )
    coffee_link.add_argument("--name", required=True, help="Payment link name")
    coffee_link.add_argument("--amount", type=int, required=True, help="Amount in cents")
    coffee_link.add_argument("--currency", default="usd", help="Currency code")

    # drafts
    drafts_p = sub.add_parser("drafts", help="Review, approve, reject, and execute drafts")
    drafts_sub = drafts_p.add_subparsers(dest="drafts_cmd", required=True)
    drafts_list = drafts_sub.add_parser("list", help="List drafts")
    drafts_list.add_argument("--status", default="", help="Filter by status")
    drafts_app = drafts_sub.add_parser("approve", help="Approve a pending draft")
    drafts_app.add_argument("draft_id", type=int, help="Draft ID")
    drafts_rej = drafts_sub.add_parser("reject", help="Reject a draft")
    drafts_rej.add_argument("draft_id", type=int, help="Draft ID")
    drafts_rej.add_argument("--reason", default="", help="Rejection reason")
    drafts_exec = drafts_sub.add_parser("execute", help="Execute an approved draft")
    drafts_exec.add_argument("draft_id", type=int, help="Draft ID")

    # audit-log
    log_p = sub.add_parser("audit-log", help="Show local audit log")
    log_p.add_argument("--limit", type=int, default=50, help="Max entries")

    # briefing
    brief_p = sub.add_parser("briefing", help="Generate status briefings")
    brief_sub = brief_p.add_subparsers(dest="briefing_cmd", required=True)
    brief_sub.add_parser("weekly", help="Generate weekly portfolio briefing")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    data_dir = Path(args.data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    config = load_config(data_dir)
    store = KatStore(data_dir / "kat.db")
    gh_token, gh_source = resolve_github_token(config)
    github, _ = build_github_transport(config, transport_override=args.transport)
    stripe = _build_stripe_transport(mode=args.transport, config=config)
    engine = DraftEngine(
        store=store,
        github=github,
        stripe=stripe,
        config=config,
        data_dir=data_dir,
    )

    try:
        if args.command == "auth" and args.auth_cmd == "status":
            stripe_key = resolve_stripe_api_key(config)
            _emit(
                {
                    "github_authenticated": bool(gh_token),
                    "github_source": gh_source,
                    "github_token_masked": mask_secret(gh_token) if gh_token else "",
                    "stripe_configured": bool(stripe_key),
                    "transport": args.transport,
                },
                args.json,
                args.compact,
            )
            return 0

        if args.command == "repos":
            if args.repos_cmd == "sync":
                repos = github.list_repos(getattr(config, "github_owner", ""))
                for repo in repos:
                    full_name = repo["full_name"]
                    owner = (
                        repo.get("owner", {}).get("login", "")
                        if isinstance(repo.get("owner"), dict)
                        else str(repo.get("owner", ""))
                    ) or full_name.split("/")[0]
                    name = repo.get("name") or full_name.split("/")[-1]
                    store.upsert_repository(
                        full_name=full_name,
                        owner=owner,
                        name=name,
                        metadata=repo,
                    )
                _emit({"synced": len(repos), "repos": [r["full_name"] for r in repos]}, args.json, args.compact)
                return 0
            if args.repos_cmd == "list":
                repos = store.list_repositories()
                _emit({"count": len(repos), "repos": repos}, args.json, args.compact)
                return 0

        if args.command == "audit" and args.audit_cmd == "run":
            targets = (
                [github.get_repo(args.repo)]
                if args.repo
                else (store.list_repositories() or github.list_repos(getattr(config, "github_owner", "")))
            )
            results = []
            for repo in targets:
                full_name = repo["full_name"]
                tree = github.get_repo_tree(full_name)
                readme = github.get_file_content(full_name, "README.md")
                res = audit_repository(repo, tree, readme)
                results.append(res)
            _emit({"count": len(results), "results": results}, args.json, args.compact)
            return 0

        if args.command == "polish" and args.polish_cmd == "draft":
            draft = engine.create_polish_pr_draft(
                repo_full_name=args.repo,
                include_coffee=bool(args.include_coffee),
                include_metadata=bool(args.include_metadata),
            )
            _emit(draft, args.json, args.compact)
            return 0

        if args.command == "coffee":
            if args.coffee_cmd == "configure":
                if args.stripe_url:
                    config.coffee.stripe_payment_link = validate_stripe_url(args.stripe_url)
                if args.paypal_url:
                    config.coffee.paypal_me_url = validate_paypal_url(args.paypal_url)
                if args.label:
                    config.coffee.coffee_label = args.label
                save_config(data_dir, config)
                _emit(
                    {
                        "coffee": {
                            "stripe_payment_link": config.coffee.stripe_payment_link,
                            "paypal_me_url": config.coffee.paypal_me_url,
                            "coffee_label": config.coffee.coffee_label,
                        }
                    },
                    args.json,
                    args.compact,
                )
                return 0
            if args.coffee_cmd == "render":
                s_url = config.coffee.stripe_payment_link
                p_url = config.coffee.paypal_me_url
                label = config.coffee.coffee_label
                _emit(
                    {
                        "funding_yml": render_funding_yml(s_url, p_url),
                        "readme_block": render_readme_coffee_block(s_url, p_url, label),
                    },
                    args.json,
                    args.compact,
                )
                return 0
            if args.coffee_cmd == "draft-stripe-link":
                draft = engine.create_stripe_link_draft(
                    name=args.name, amount_cents=args.amount, currency=args.currency
                )
                _emit(draft, args.json, args.compact)
                return 0

        if args.command == "drafts":
            if args.drafts_cmd == "list":
                drafts = store.list_drafts(status=args.status or None)
                _emit({"count": len(drafts), "drafts": drafts}, args.json, args.compact)
                return 0
            if args.drafts_cmd == "approve":
                _emit(engine.approve(args.draft_id), args.json, args.compact)
                return 0
            if args.drafts_cmd == "reject":
                _emit(engine.reject(args.draft_id, reason=args.reason), args.json, args.compact)
                return 0
            if args.drafts_cmd == "execute":
                _emit(engine.execute(args.draft_id), args.json, args.compact)
                return 0

        if args.command == "audit-log":
            entries = store.list_audit_log(limit=args.limit)
            _emit({"count": len(entries), "entries": entries}, args.json, args.compact)
            return 0

        if args.command == "briefing" and args.briefing_cmd == "weekly":
            repos = store.list_repositories()
            drafts = store.list_drafts()
            pending = [d for d in drafts if d["status"] == "pending"]
            executed = [d for d in drafts if d["status"] == "executed"]
            _emit(
                {
                    "repos_count": len(repos),
                    "drafts_total": len(drafts),
                    "drafts_pending": len(pending),
                    "drafts_executed": len(executed),
                },
                args.json,
                args.compact,
            )
            return 0

    except (CoffeeValidationError, DraftStateError, GitHubError) as exc:
        _emit({"error": str(exc)}, args.json, args.compact)
        return 1

    return 1


if __name__ == "__main__":
    sys.exit(main())
