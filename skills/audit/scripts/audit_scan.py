#!/usr/bin/env python3
"""Run read-only pre-launch security & launch-readiness scans without ever printing secret values."""

import argparse
import json
from pathlib import Path
import sys

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import scan_packages
import scan_runtime
import scan_secrets


def scrub_output(text, guard_values):
    """Second-line defense: replace any captured secret string that somehow appeared in output."""
    if not guard_values:
        return text
    # Scrub longest values first so substrings don't partially break longer matches
    for secret in sorted(guard_values, key=len, reverse=True):
        if len(secret) >= 6 and secret in text:
            text = text.replace(secret, scan_secrets.REDACTED)
    return text


def render_markdown(results):
    """Render a concise, strictly redacted Markdown summary of automated scan findings."""
    lines = ["# Pre-Launch Audit Automated Scan (Redacted)", ""]
    lines.append(f"- **Target**: `{results['root']}`")
    lines.append(f"- **Steps**: `{results['step']}`")
    lines.append("- **Redaction**: Secret values are never printed (`<REDACTED>` only).")
    lines.append("")

    if "secrets" in results:
        sec = results["secrets"]
        lines.append("## Step 1: Secrets")
        lines.append(
            f"Scanned {sec['files_scanned']} files"
            + (f" and {sec['git_history'].get('commits_scanned', 0)} Git commits." if sec["git_history"].get("scanned") else ".")
        )
        lines.append("")
        if sec["findings"]:
            lines.append("| ID | Severity | Surface | Provider | Key | Location | Rotation |")
            lines.append("| --- | --- | --- | --- | --- | --- | --- |")
            for f in sec["findings"]:
                loc = f["file"] + (f":{f['line']}" if f.get("line") else "")
                if f.get("commit"):
                    loc += f" (commit `{f['commit']}`)"
                lines.append(
                    f"| {f['id']} | {f['severity']} | {f['surface']} | {f['provider']} | "
                    f"`{f.get('key_name') or f['kind']}` | `{loc}` | {f['rotation']} |"
                )
        else:
            lines.append("No exposed secrets detected by static scan.")
        lines.append("")

    if "packages" in results:
        pkg = results["packages"]
        lines.append("## Step 3: Packages and Hidden Instructions")
        if pkg["findings"]:
            lines.append("| ID | Severity | Category | File | Detail |")
            lines.append("| --- | --- | --- | --- | --- |")
            for f in pkg["findings"]:
                loc = f["file"] + (f":{f['line']}" if f.get("line") else "")
                lines.append(f"| {f['id']} | {f['severity']} | {f['category']} | `{loc}` | {f['detail']} |")
        else:
            lines.append("No package or hidden-instruction issues flagged.")
        if pkg["outbound_network_hosts"]:
            lines.append("")
            lines.append("### Outbound Network Hosts Detected")
            for h in pkg["outbound_network_hosts"]:
                lines.append(f"- `{h['host']}` ({len(h['locations'])} site(s): {', '.join(h['locations'][:3])})")
        lines.append("")

    if "runtime" in results:
        rt = results["runtime"]
        lines.append("## Step 4: Polling and Version Chaos")
        if rt["polling_findings"]:
            lines.append(
                f"Estimated combined polling load: **{rt['estimated_total_polling_requests_per_user_per_hour']} req/user/hour**."
            )
            lines.append("")
            lines.append("| ID | Severity | Kind | Location | Interval (s) | Est. req/user/hr | Visibility Pause |")
            lines.append("| --- | --- | --- | --- | --- | --- | --- |")
            for f in rt["polling_findings"]:
                lines.append(
                    f"| {f['id']} | {f['severity']} | {f['kind']} | `{f['file']}:{f['line']}` | "
                    f"{f['interval_seconds']} | {f['estimated_requests_per_user_per_hour']} | {f['has_visibility_pause']} |"
                )
        else:
            lines.append("No continuous polling loops detected.")
        lines.append("")
        if rt["version_chaos_groups"]:
            lines.append("### Duplicate / Versioned File Groups")
            for g in rt["version_chaos_groups"]:
                lines.append(f"- **{g['id']}** (`{g['directory']}` / `{g['feature_stem']}`):")
                for item in g["files"]:
                    lines.append(
                        f"  - `{item['file']}` — status: `{item['likely_status']}` "
                        f"(static refs: {item['referenced_by_count']})"
                    )
        else:
            lines.append("No duplicate v2/v3/v4 versioned files detected.")
        lines.append("")

    return "\n".join(lines)


def run_scan(root, step="all", git_history=True, max_history_mb=200):
    root = Path(root).resolve()
    results = {"root": str(root), "step": step}
    guard_values = set()

    if step in ("all", "secrets"):
        sec_report, guard_values = scan_secrets.scan(root, git_history=git_history, max_history_mb=max_history_mb)
        results["secrets"] = sec_report
    if step in ("all", "packages"):
        results["packages"] = scan_packages.scan(root)
    if step in ("all", "runtime"):
        results["runtime"] = scan_runtime.scan(root)

    return results, guard_values


def build_parser():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."), help="Path to the application repository to scan")
    cli.add_argument(
        "--step",
        choices=("all", "secrets", "packages", "runtime"),
        default="all",
        help="Which automated scan step(s) to run",
    )
    cli.add_argument(
        "--format",
        choices=("json", "markdown"),
        default="json",
        help="Output format (json for agents, markdown for human summaries)",
    )
    cli.add_argument("--no-git-history", action="store_true", help="Skip scanning Git commit history in Step 1")
    cli.add_argument("--max-history-mb", type=int, default=200, help="Max megabytes of git history diff to scan")
    return cli


def main(argv=None):
    args = build_parser().parse_args(argv)
    if not args.root.exists() or not args.root.is_dir():
        print(json.dumps({"error": f"Root directory does not exist: {args.root}"}), file=sys.stderr)
        return 2
    results, guard_values = run_scan(
        args.root, step=args.step, git_history=not args.no_git_history, max_history_mb=args.max_history_mb
    )
    rendered = render_markdown(results) if args.format == "markdown" else json.dumps(results, indent=2)
    print(scrub_output(rendered, guard_values))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
