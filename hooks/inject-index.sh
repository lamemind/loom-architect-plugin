#!/usr/bin/env bash
# SessionStart hook: prints the index of architecture/, and stdout becomes context of the session.
#
# The plugin is active only in a project with architecture/INDEX.md at its root: the file declares that the project has
# an architecture function, and without it the hook prints nothing.
#
# No set -e and always exit 0: an index that does not arrive must not break the session. Without python3 the session
# receives only the line of architecture/INDEX.md, through the import of CLAUDE.md.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

project_root="${CLAUDE_PROJECT_DIR:-}"
[[ -n "$project_root" ]] || project_root="$(git rev-parse --show-toplevel 2>/dev/null)"
[[ -n "$project_root" ]] || project_root="$PWD"

[[ -f "${project_root}/architecture/INDEX.md" ]] && python3 -IB "${here}/../scripts/framework.py" index 2>/dev/null
exit 0
