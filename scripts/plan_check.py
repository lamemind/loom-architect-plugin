"""The check of the plan of an epic, which a program of the plugin of the tasks makes (installed_program.py).

The program runs as `<python> -I <program> verify <epic>` from the root of the project, and changes nothing. Its exit code
is 0 for a plan that is committed and valid. Otherwise its output says why: `ERRORE|<text>`, with a text that begins with
«piano assente» when there is no plan, `DIFF|<text>`, and `PLAN_COMMIT=? (<text>)` for a plan that is not committed.
"""

import re
import subprocess
import sys
from pathlib import Path

from installed_program import InstalledProgram, MissingProgram

CHECK_TIMEOUT_SECONDS = 20
MISSING_PLAN = "piano assente"
REASON_LINE = re.compile(r"^(?:ERRORE\||DIFF\||ERROR: *|PLAN_COMMIT=\? \()(.+?)\)?$", re.MULTILINE)


def plan_fault(program_address: str, project_root: Path, epic_id: str) -> str:
    """Why the plan of the epic is not ready, in the words that the human reads; empty when it is."""
    try:
        program_path = InstalledProgram(program_address).program_path()
        completed = subprocess.run([sys.executable, "-I", str(program_path), "verify", epic_id], cwd=project_root,
                                   capture_output=True, text=True, timeout=CHECK_TIMEOUT_SECONDS)
    except (MissingProgram, OSError, subprocess.TimeoutExpired) as error:
        return f"il controllo del piano di {epic_id} non si può eseguire: {error}"
    if completed.returncode == 0:
        return ""
    reasons = REASON_LINE.findall(f"{completed.stdout}\n{completed.stderr}")
    if any(reason.startswith(MISSING_PLAN) for reason in reasons):
        return f"manca il piano di {epic_id}"
    reason_text = "; ".join(reasons) or f"exit code {completed.returncode}, senza un motivo"
    return f"il piano di {epic_id} non supera il controllo: {reason_text}"
