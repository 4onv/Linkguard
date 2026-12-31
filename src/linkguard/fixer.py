"""Rewrite permanently redirected URLs in Markdown files."""

import re
from collections import defaultdict
from pathlib import Path

from linkguard.models import CheckResult, LinkStatus


def apply_redirect_fixes(results: list[CheckResult]) -> int:
    """Replace redirected link targets with their final URLs. Returns count fixed."""
    return len(apply_redirect_fixes_with_results(results))


def apply_redirect_fixes_with_results(results: list[CheckResult]) -> list[CheckResult]:
    """Rewrite redirected links and return only the results actually rewritten."""
    by_file: dict[Path, list[CheckResult]] = defaultdict(list)
    for result in results:
        if (
            (
                result.status == LinkStatus.REDIRECT
                or (
                    result.status == LinkStatus.REVIEW
                    and result.permanent_redirect_code is not None
                )
            )
            and result.final_url
            and result.link.line_number > 0
        ):
            by_file[result.link.source_file].append(result)

    fixed: list[CheckResult] = []
    for file_path, file_results in by_file.items():
        raw = file_path.read_text(encoding="utf-8")
        newline = "\r\n" if "\r\n" in raw else "\n"
        lines = raw.splitlines()
        trailing_newline = raw.endswith(("\n", "\r\n"))

        file_changed = False
        for res in file_results:
            idx = (res.link.target_line or res.link.line_number) - 1
            if not (0 <= idx < len(lines)):
                continue
            old_target = res.link.raw_target or res.link.target
            new_target = res.final_url
            # A wrapped destination starts its own line after the link opener.
            wrapped = (
                res.link.target_line and idx > 0 and lines[idx - 1].rstrip(" \t").endswith("](")
            )
            prefix = r"^" if wrapped else r"\]\("
            match = re.search(rf"{prefix}[ \t]*<?({re.escape(old_target)})(?=[\s>)]|$)", lines[idx])
            if new_target and match:
                start, end = match.span(1)
                lines[idx] = lines[idx][:start] + new_target + lines[idx][end:]
                fixed.append(res)
                file_changed = True

        if file_changed:
            updated = newline.join(lines) + (newline if trailing_newline else "")
            file_path.write_text(updated, encoding="utf-8")

    return fixed
