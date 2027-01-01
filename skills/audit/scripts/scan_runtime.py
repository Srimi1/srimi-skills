"""Step 4 scanner: continuous polling loops (with req/user/hour math) and duplicate v2/v3/v4 version chaos."""

from collections import Counter, defaultdict
from pathlib import Path
import re

from audit_common import CODE_EXTENSIONS, is_binary_name, iter_files, line_of, read_text, relpath, severity_key

# Constant definitions inside a file so setInterval(fn, POLL_MS) resolves its interval
CONST_NUM_RE = re.compile(
    r"\b(?:const|let|var|final)?\s*([A-Z][A-Z0-9_]{2,})\s*=\s*(\d[\d_]*(?:\s*\*\s*\d[\d_]*)*)\b"
)

# Polling constructs
SET_INTERVAL_RE = re.compile(r"\bsetInterval\s*\(", re.M)
REFETCH_INTERVAL_RE = re.compile(r"\b(refetchInterval|refreshInterval|pollInterval|pollingInterval)\s*:\s*([^,\n}]+)")
TIMER_PERIODIC_RE = re.compile(
    r"\bTimer\.periodic\s*\(\s*(?:const\s+)?Duration\s*\(\s*(milliseconds|seconds|minutes)\s*:\s*(\d+)\s*\)"
)
PY_LOOP_SLEEP_RE = re.compile(
    r"while\s+True\s*:(?:[^\n]*\n){1,25}?[^\n]*\b(?:time\.sleep|asyncio\.sleep)\s*\(\s*([\d.]+)\s*\)"
)
GO_TICKER_RE = re.compile(r"\btime\.(?:NewTicker|Tick)\s*\(\s*(\d+)\s*\*\s*time\.(Millisecond|Second|Minute)\b")
RECURSIVE_TIMEOUT_RE = re.compile(r"\bsetTimeout\s*\(\s*([A-Za-z_$][A-Za-z0-9_$]*)\s*,\s*([^,\n)]+)\)")

VISIBILITY_GUARD_RE = re.compile(
    r"\b(?:visibilityState|visibilitychange|AppState|didChangeAppLifecycleState|"
    r"refetchIntervalInBackground\s*:\s*false|refreshWhenHidden\s*:\s*false)\b"
)
REALTIME_RE = re.compile(r"\b(?:WebSocket|EventSource|onSnapshot|supabase\.channel|io\(|Socket)\b")

# Version chaos filenames: CheckoutV2.tsx, checkout_v3.ts, billing-old.py, api_copy.js, etc.
VERSION_SUFFIX_RE = re.compile(
    r"(?i)(?:[._\-\s]*(?:v\d+|old|new|copy|backup|bak|final\d*|temp|tmp|legacy|deprecated|unused|orig|draft|archive)\d*"
    r"|[._\-]\d+)$"
)
CAMEL_VERSION_RE = re.compile(r"([a-z0-9])(V\d+|Old|New|Copy|Backup|Final\d*|Legacy|Deprecated)$")

IMPORT_REF_RE = re.compile(
    r"""(?:from\s+['"]([^'"]+)['"]|require\s*\(\s*['"]([^'"]+)['"]\s*\)|import\s*\(\s*['"]([^'"]+)['"]\s*\)|"""
    r"""import\s+['"]([^'"]+)['"]|^\s*from\s+([A-Za-z0-9_.]+)\s+import\b|^\s*import\s+([A-Za-z0-9_.]+))""",
    re.M,
)


def _eval_simple_product(expr):
    """Evaluate safe integer/float expressions like '5 * 1000' or '2_000'."""
    cleaned = expr.strip().replace("_", "")
    if not re.fullmatch(r"[\d.\s*]+", cleaned):
        return None
    result = 1.0
    for part in cleaned.split("*"):
        try:
            result *= float(part.strip())
        except ValueError:
            return None
    return result if result > 0 else None


def _resolve_ms(expr, constants):
    expr = expr.strip()
    if expr in constants:
        return constants[expr]
    val = _eval_simple_product(expr)
    if val is not None:
        return val
    # e.g. POLL_SECONDS * 1000
    for name, num in constants.items():
        if re.search(rf"\b{re.escape(name)}\b", expr):
            sub = re.sub(rf"\b{re.escape(name)}\b", str(num), expr)
            val = _eval_simple_product(sub)
            if val is not None:
                return val
    return None


def _extract_set_interval_delay(text, open_paren_pos, constants):
    """Walk balanced parentheses from setInterval( to find the second argument (delay)."""
    depth = 0
    in_str = None
    escaped = False
    comma_pos = None
    end_pos = min(len(text), open_paren_pos + 2000)
    for i in range(open_paren_pos, end_pos):
        ch = text[i]
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == in_str:
                in_str = None
            continue
        if ch in ("'", '"', "`"):
            in_str = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
            if depth == 0:
                if comma_pos is not None:
                    arg = text[comma_pos + 1 : i].strip()
                    arg = arg.split(",")[0].strip()
                    return _resolve_ms(arg, constants), arg[:60]
                return None, None
        elif ch == "," and depth == 1 and comma_pos is None:
            comma_pos = i
    return None, None


def _req_per_hour(interval_seconds):
    if not interval_seconds or interval_seconds <= 0:
        return None
    return round(3600.0 / interval_seconds, 1)


JS_WEB_EXTS = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte", ".astro"}


def _scan_polling_file(rel, text, findings):
    ext = Path(rel).suffix.lower()
    constants = {}
    for m in CONST_NUM_RE.finditer(text):
        val = _eval_simple_product(m.group(2))
        if val is not None:
            constants[m.group(1)] = val

    has_vis = bool(VISIBILITY_GUARD_RE.search(text))
    has_rt = bool(REALTIME_RE.search(text))

    # 1. JS/TS setInterval(...)
    if ext in JS_WEB_EXTS:
        for m in SET_INTERVAL_RE.finditer(text):
            ms, raw_expr = _extract_set_interval_delay(text, m.end() - 1, constants)
            sec = (ms / 1000.0) if ms is not None else None
            rph = _req_per_hour(sec)
            severity = "high" if (rph and rph >= 360 and not has_vis) else ("medium" if not has_vis else "low")
            findings.append({
                "kind": "setInterval",
                "severity": severity,
                "file": rel,
                "line": line_of(text, m.start()),
                "interval_seconds": round(sec, 3) if sec is not None else None,
                "interval_expression": raw_expr,
                "estimated_requests_per_user_per_hour": rph,
                "has_visibility_pause": has_vis,
                "file_uses_realtime": has_rt,
                "note": "Continuous setInterval loop"
                        + ("" if has_vis else " without page/app visibility pause detected."),
            })

        # 2. Query library refetchInterval / refreshInterval / pollInterval
        for m in REFETCH_INTERVAL_RE.finditer(text):
            raw_expr = m.group(2).strip()
            if raw_expr in ("false", "0", "null", "undefined"):
                continue
            ms = _resolve_ms(raw_expr, constants)
            sec = (ms / 1000.0) if ms is not None else None
            rph = _req_per_hour(sec)
            severity = "high" if (rph and rph >= 360 and not has_vis) else ("medium" if not has_vis else "low")
            findings.append({
                "kind": m.group(1),
                "severity": severity,
                "file": rel,
                "line": line_of(text, m.start()),
                "interval_seconds": round(sec, 3) if sec is not None else None,
                "interval_expression": raw_expr[:60],
                "estimated_requests_per_user_per_hour": rph,
                "has_visibility_pause": has_vis,
                "file_uses_realtime": has_rt,
                "note": f"Configured {m.group(1)}"
                        + ("" if has_vis else " without explicit background/hidden pause detected."),
            })

        # 6. Recursive setTimeout(fn, delay) inside function fn
        for m in RECURSIVE_TIMEOUT_RE.finditer(text):
            fn_name, raw_expr = m.group(1), m.group(2).strip()
            if re.search(rf"\b(?:function\s+{re.escape(fn_name)}|(?:const|let|var)\s+{re.escape(fn_name)}\s*=)", text):
                ms = _resolve_ms(raw_expr, constants)
                sec = (ms / 1000.0) if ms is not None else None
                rph = _req_per_hour(sec)
                findings.append({
                    "kind": "recursive_setTimeout",
                    "severity": "medium" if not has_vis else "low",
                    "file": rel,
                    "line": line_of(text, m.start()),
                    "interval_seconds": round(sec, 3) if sec is not None else None,
                    "interval_expression": raw_expr[:60],
                    "estimated_requests_per_user_per_hour": rph,
                    "has_visibility_pause": has_vis,
                    "file_uses_realtime": has_rt,
                    "note": f"Self-scheduling setTimeout('{fn_name}') loop.",
                })

    # 3. Dart Timer.periodic
    if ext == ".dart":
        for m in TIMER_PERIODIC_RE.finditer(text):
            unit, amount = m.group(1), float(m.group(2))
            sec = amount / 1000.0 if unit == "milliseconds" else (amount * 60.0 if unit == "minutes" else amount)
            rph = _req_per_hour(sec)
            findings.append({
                "kind": "Timer.periodic",
                "severity": "high" if (rph and rph >= 360 and not has_vis) else "medium",
                "file": rel,
                "line": line_of(text, m.start()),
                "interval_seconds": round(sec, 3),
                "interval_expression": f"{int(amount)} {unit}",
                "estimated_requests_per_user_per_hour": rph,
                "has_visibility_pause": has_vis,
                "file_uses_realtime": has_rt,
                "note": "Periodic Dart timer loop; verify lifecycle pause or push/stream alternative.",
            })

    # 4. Python while True + sleep
    if ext == ".py":
        for m in PY_LOOP_SLEEP_RE.finditer(text):
            sec = float(m.group(1))
            rph = _req_per_hour(sec)
            findings.append({
                "kind": "python_while_sleep",
                "severity": "high" if (rph and rph >= 360) else "medium",
                "file": rel,
                "line": line_of(text, m.start()),
                "interval_seconds": round(sec, 3),
                "interval_expression": f"{sec}s",
                "estimated_requests_per_user_per_hour": rph,
                "has_visibility_pause": False,
                "file_uses_realtime": has_rt,
                "note": "Unbounded while True sleep loop; check for backoff, jitter, or event-driven trigger.",
            })

    # 5. Go time.NewTicker / time.Tick
    if ext == ".go":
        for m in GO_TICKER_RE.finditer(text):
            amount, unit = float(m.group(1)), m.group(2)
            sec = amount / 1000.0 if unit == "Millisecond" else (amount * 60.0 if unit == "Minute" else amount)
            rph = _req_per_hour(sec)
            findings.append({
                "kind": "go_ticker",
                "severity": "high" if (rph and rph >= 360) else "medium",
                "file": rel,
                "line": line_of(text, m.start()),
                "interval_seconds": round(sec, 3),
                "interval_expression": f"{int(amount)} * time.{unit}",
                "estimated_requests_per_user_per_hour": rph,
                "has_visibility_pause": False,
                "file_uses_realtime": has_rt,
                "note": "Continuous Go ticker loop.",
            })


def _normalize_stem(stem):
    """Strip v2/v3/old/new/copy/backup suffixes to group duplicate versions of the same feature."""
    base = stem
    changed = False
    while True:
        m = VERSION_SUFFIX_RE.search(base)
        if m and m.start() > 0:
            base = base[: m.start()]
            changed = True
            continue
        m2 = CAMEL_VERSION_RE.search(base)
        if m2:
            base = base[: m2.start(2)]
            changed = True
            continue
        break
    cleaned = re.sub(r"[^a-z0-9]", "", base.lower())
    return cleaned, changed


def _collect_references(file_texts):
    """Map target file relpath -> list of files statically referencing its import stem or filename."""
    all_files = list(file_texts.keys())
    # Build lookup index by (parent_dir, stem) and basename
    refs = defaultdict(set)
    for src_rel, text in file_texts.items():
        src_dir = Path(src_rel).parent
        found_tokens = set()
        for m in IMPORT_REF_RE.finditer(text):
            token = next((g for g in m.groups() if g), "")
            if token:
                found_tokens.add(token)
        # Resolve tokens against candidate files
        for token in found_tokens:
            if token.startswith("."):
                resolved = (src_dir / token).as_posix()
                # Normalize .. segments via Path
                norm = _norm_posix(resolved)
                for cand in all_files:
                    if cand == src_rel:
                        continue
                    cand_no_ext = cand.rsplit(".", 1)[0]
                    if cand == norm or cand_no_ext == norm or cand_no_ext == f"{norm}/index":
                        refs[cand].add(src_rel)
            else:
                tail = token.replace(".", "/").split("/")[-1]
                for cand in all_files:
                    if cand == src_rel:
                        continue
                    if Path(cand).stem == tail:
                        # Avoid cross-matching unrelated index files
                        if tail != "index" or token.replace(".", "/") in cand:
                            refs[cand].add(src_rel)
    return {k: sorted(v) for k, v in refs.items()}


def _norm_posix(path_str):
    parts = []
    for part in path_str.split("/"):
        if not part or part == ".":
            continue
        if part == ".." and parts:
            parts.pop()
        else:
            parts.append(part)
    return "/".join(parts)


def _scan_version_chaos(file_texts):
    groups = defaultdict(list)
    versioned_files = set()
    for rel in sorted(file_texts.keys()):
        p = Path(rel)
        if p.suffix.lower() not in CODE_EXTENSIONS:
            continue
        norm, is_versioned = _normalize_stem(p.stem)
        if not norm or norm in ("index", "main", "app", "init", "test", "spec"):
            continue
        if is_versioned:
            versioned_files.add(rel)
        group_key = (p.parent.as_posix(), norm)
        groups[group_key].append(rel)

    refs = _collect_references(file_texts)
    chaos_groups = []
    for (directory, base_stem), files in sorted(groups.items()):
        has_versioned = any(f in versioned_files for f in files)
        if len(files) < 2 and not has_versioned:
            continue
        entries = []
        for f in files:
            referrers = refs.get(f, [])
            entries.append({
                "file": f,
                "is_versioned_name": f in versioned_files,
                "referenced_by_count": len(referrers),
                "referenced_by": referrers[:15],
            })
        any_referenced = any(e["referenced_by_count"] > 0 for e in entries)
        for e in entries:
            if e["referenced_by_count"] > 0:
                e["likely_status"] = "live_candidate"
            elif any_referenced:
                e["likely_status"] = "dead_candidate"
            else:
                e["likely_status"] = "verify_entrypoint"
        chaos_groups.append({
            "directory": directory,
            "feature_stem": base_stem,
            "files": entries,
            "severity": "medium" if len(files) >= 2 else "low",
        })

    for idx, grp in enumerate(chaos_groups, 1):
        grp["id"] = f"VER-{idx:03d}"
    return chaos_groups


def scan(root):
    """Find polling loops (with req/user/hour estimates) and duplicate/versioned files."""
    root = Path(root).resolve()
    polling_findings = []
    file_texts = {}

    for path in iter_files(root, include_generated=False, include_node_modules=False):
        if is_binary_name(path.name):
            continue
        if path.suffix.lower() not in CODE_EXTENSIONS:
            continue
        text = read_text(path)
        if text is None:
            continue
        rel = relpath(path, root)
        file_texts[rel] = text
        _scan_polling_file(rel, text, polling_findings)

    polling_findings.sort(key=severity_key)
    for idx, item in enumerate(polling_findings, 1):
        item["id"] = f"POLL-{idx:03d}"

    version_groups = _scan_version_chaos(file_texts)
    total_rph = round(
        sum(item["estimated_requests_per_user_per_hour"] or 0.0 for item in polling_findings), 1
    )

    return {
        "polling_findings": polling_findings,
        "estimated_total_polling_requests_per_user_per_hour": total_rph,
        "version_chaos_groups": version_groups,
        "summary": {
            "polling_by_severity": dict(Counter(item["severity"] for item in polling_findings)),
            "version_chaos_groups": len(version_groups),
        },
    }
