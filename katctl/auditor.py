from __future__ import annotations

from typing import Any

from katctl.coffee import (
    COFFEE_END_MARKER,
    COFFEE_START_MARKER,
    render_funding_yml,
    render_readme_coffee_block,
    upsert_managed_block,
)


def _score_to_grade(score: int) -> str:
    if score >= 90:
        return "A"
    if score >= 80:
        return "B"
    if score >= 70:
        return "C"
    if score >= 60:
        return "D"
    return "F"


def _get_coffee_field(coffee_config: Any, key: str, default: str = "") -> str:
    if coffee_config is None:
        return default
    if isinstance(coffee_config, dict):
        return str(coffee_config.get(key, default) or default)
    return str(getattr(coffee_config, key, default) or default)


def audit_repository(
    repo: dict,
    file_paths: list[str],
    readme_text: str | None = None,
) -> dict:
    """Audit a repository against the 100-point 5-pillar readiness rubric."""
    normalized = {p.lower(): p for p in file_paths}
    readme_lower = (readme_text or "").lower()
    findings: list[dict] = []

    # 1. Documentation (30 pts)
    doc_score = 0
    has_readme = any(p.startswith("readme") for p in normalized)
    if has_readme and readme_text is not None:
        doc_score += 15
    else:
        findings.append({"pillar": "documentation", "message": "Missing README.md"})
    if "## install" in readme_lower or "# install" in readme_lower:
        doc_score += 8
    else:
        findings.append(
            {"pillar": "documentation", "message": "README missing Installation section"}
        )
    if "## usage" in readme_lower or "# usage" in readme_lower:
        doc_score += 7
    else:
        findings.append(
            {"pillar": "documentation", "message": "README missing Usage section"}
        )

    # 2. Community Health (25 pts)
    comm_score = 0
    if "license" in normalized or "license.md" in normalized or repo.get("license"):
        comm_score += 10
    else:
        findings.append({"pillar": "community_health", "message": "Missing LICENSE"})
    if "contributing.md" in normalized:
        comm_score += 8
    else:
        findings.append(
            {"pillar": "community_health", "message": "Missing CONTRIBUTING.md"}
        )
    if "security.md" in normalized:
        comm_score += 7
    else:
        findings.append(
            {"pillar": "community_health", "message": "Missing SECURITY.md"}
        )

    # 3. Metadata Hygiene (15 pts)
    meta_score = 0
    if (repo.get("description") or "").strip():
        meta_score += 5
    else:
        findings.append(
            {"pillar": "metadata_hygiene", "message": "Missing repository description"}
        )
    if repo.get("topics"):
        meta_score += 5
    else:
        findings.append(
            {"pillar": "metadata_hygiene", "message": "Missing repository topics"}
        )
    if (repo.get("homepage") or "").strip():
        meta_score += 5
    else:
        findings.append(
            {"pillar": "metadata_hygiene", "message": "Missing repository homepage"}
        )

    # 4. Engineering Signals (15 pts)
    eng_score = 0
    has_ci = any(p.startswith(".github/workflows/") for p in normalized)
    if has_ci:
        eng_score += 8
    else:
        findings.append(
            {"pillar": "engineering_signals", "message": "Missing CI workflow"}
        )
    has_tests = any(
        p.startswith("tests/") or p.startswith("test/") or "test_" in p
        for p in normalized
    )
    if has_tests:
        eng_score += 7
    else:
        findings.append(
            {"pillar": "engineering_signals", "message": "Missing test suite"}
        )

    # 5. Sponsorship / Coffee (15 pts)
    coffee_score = 0
    if ".github/funding.yml" in normalized:
        coffee_score += 8
    else:
        findings.append(
            {"pillar": "sponsorship_coffee", "message": "Missing .github/FUNDING.yml"}
        )
    if COFFEE_START_MARKER in (readme_text or "") and COFFEE_END_MARKER in (
        readme_text or ""
    ):
        coffee_score += 7
    else:
        findings.append(
            {
                "pillar": "sponsorship_coffee",
                "message": "README missing managed coffee block",
            }
        )

    total = doc_score + comm_score + meta_score + eng_score + coffee_score
    return {
        "repo": repo.get("full_name") or repo.get("name") or "",
        "score": total,
        "grade": _score_to_grade(total),
        "pillars": {
            "documentation": doc_score,
            "community_health": comm_score,
            "metadata_hygiene": meta_score,
            "engineering_signals": eng_score,
            "sponsorship_coffee": coffee_score,
        },
        "findings": findings,
        "passed": total >= 70,
    }


def build_polish_plan(
    repo: dict,
    file_paths: list[str],
    readme_text: str | None,
    coffee_config: Any,
    include_coffee: bool = True,
    include_metadata: bool = False,
) -> dict:
    """Build an idempotent polish plan for missing community files, coffee, and metadata."""
    normalized = {p.lower() for p in file_paths}
    files: dict[str, str] = {}
    metadata: dict[str, Any] = {}
    repo_name = repo.get("name") or repo.get("full_name") or "this project"

    if "contributing.md" not in normalized:
        files["CONTRIBUTING.md"] = (
            f"# Contributing to {repo_name}\n\n"
            "1. Fork the repository and create a feature branch.\n"
            "2. Run the test suite before opening a pull request.\n"
        )

    if "security.md" not in normalized:
        files["SECURITY.md"] = (
            f"# Security Policy for {repo_name}\n\n"
            "Please report vulnerabilities privately to the maintainers.\n"
        )

    if include_coffee:
        stripe_url = _get_coffee_field(coffee_config, "stripe_payment_link")
        paypal_url = _get_coffee_field(coffee_config, "paypal_me_url")
        label = _get_coffee_field(coffee_config, "coffee_label", "Buy Me a Coffee")
        if stripe_url or paypal_url:
            if ".github/funding.yml" not in normalized:
                files[".github/FUNDING.yml"] = render_funding_yml(
                    stripe_url=stripe_url, paypal_url=paypal_url
                )
            block = render_readme_coffee_block(
                stripe_url=stripe_url, paypal_url=paypal_url, label=label
            )
            current_readme = readme_text if readme_text is not None else f"# {repo_name}\n"
            updated_readme = upsert_managed_block(
                current_readme, COFFEE_START_MARKER, COFFEE_END_MARKER, block
            )
            if updated_readme != current_readme:
                files["README.md"] = updated_readme

    if include_metadata:
        if not (repo.get("description") or "").strip():
            metadata["description"] = f"{repo_name} — maintained with katctl."
        if not repo.get("topics"):
            metadata["topics"] = ["python", "cli"]

    summary = (
        f"Planned {len(files)} file change(s) and {len(metadata)} metadata update(s) "
        f"for {repo.get('full_name') or repo_name}."
    )
    return {
        "files": files,
        "metadata": metadata,
        "summary": summary,
    }
