"""SPF/DKIM/DMARC from the Authentication-Results header Gmail adds."""
from __future__ import annotations

import re
from typing import Dict


def parse_auth_results(header: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for k, v in re.findall(r"\b(spf|dkim|dmarc)=(\w+)", header or "", flags=re.I):
        out.setdefault(k.lower(), v.lower())
    return out


def explicit_fail(results: Dict[str, str]) -> bool:
    """Only an explicit 'fail' counts. Missing or 'none' is not a failure (PRD: no explicit failure)."""
    return any(v == "fail" for v in results.values())
