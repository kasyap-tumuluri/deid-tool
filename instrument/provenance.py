"""Detection provenance: the commit the vendored pipeline is pinned to.

Recorded in the audit trail so every event names the detector version that
produced (or reviewed/redacted against) the candidates — an IRB requirement.
Error-tolerant by design: if the pin cannot be read (not a git checkout, git
absent), it returns ``None`` and the audit event simply records an unknown pin
rather than failing the run.
"""
from __future__ import annotations

import subprocess
from typing import Callable, Optional

VENDOR_PIPELINE_DIR = "vendor/pipeline"
_GIT_TIMEOUT_SECONDS = 5


def _git_head(vendor_dir: str) -> str:
    """The checked-out commit of ``vendor_dir`` via git; may raise."""
    result = subprocess.run(
        ["git", "-C", vendor_dir, "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        timeout=_GIT_TIMEOUT_SECONDS,
        check=True,
    )
    return result.stdout


def pipeline_pin(
    vendor_dir: str = VENDOR_PIPELINE_DIR,
    *,
    runner: Optional[Callable[[str], str]] = None,
) -> Optional[str]:
    """The vendored pipeline's pinned commit, or ``None`` if it cannot be read.

    ``runner`` reads the commit for a directory; it defaults to a real
    ``git rev-parse`` and is injectable for testing."""
    read = runner or _git_head
    try:
        pin = read(vendor_dir)
    except Exception:
        return None
    pin = (pin or "").strip()
    return pin or None
