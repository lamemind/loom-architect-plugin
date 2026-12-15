#!/usr/bin/env bash
# Usage: install-index.sh <project-root> [--shared <project>] [--dry-run]
#
# Installs architecture/INDEX.md in a project, from templates/INDEX.md of this plugin, and imports it in CLAUDE.md.
#
# The installed file has two parts. What precedes the heading `## Questo progetto` belongs to the template, and every
# run of the script rewrites it. The heading and what follows belong to the project, and the script never changes them.
# An INDEX.md without the heading was written by hand: the script exits 1 and changes nothing, and whoever installs the
# index first moves the lines of the project under the heading.
#
# CLAUDE.md receives the import of architecture/INDEX.md when it does not have it: after the last list item that
# imports a file, or at the end. A missing CLAUDE.md is created. A CLAUDE.md that already has the import is not changed.
#
#   --shared <project>   the project that contains the objects concerning several projects, named in the index. Without
#                        the argument the index has no such line, also when the installed one had it
#   --dry-run            prints the same report and the diff, and writes nothing
#
# Output: one line per file, `<created|updated|unchanged>  <path>`, with the diff of an updated file under it, and a
# `warning:` line when git ignores a written file. The script does not commit.
# Exit: 0 installed or already up to date · 1 the project is not ready, nothing changed · 2 wrong usage.

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TEMPLATE="${HERE}/../templates/INDEX.md"
INDEX="architecture/INDEX.md"
IMPORT="- @${INDEX} [Architecture](${INDEX})"
# A carriage return is accepted at the end of the line, for a file with CRLF endings.
HEADING='^## Questo progetto[[:space:]]*$'

usage() { echo "usage: install-index.sh <project-root> [--shared <project>] [--dry-run]" >&2; exit 2; }
refuse() { echo "install-index: $*; nothing changed" >&2; exit 1; }

root="" shared="" dry_run=0
while (( $# )); do
    case "$1" in
        --dry-run) dry_run=1 ;;
        --shared)
            shared="${2:-}"
            [[ "$shared" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || usage
            shift ;;
        -*) usage ;;
        *) [[ -z "$root" && -n "$1" ]] || usage; root="$1" ;;
    esac
    shift
done
[[ -n "$root" ]] || usage
[[ -d "$root" ]] || refuse "no such folder: ${root}"
root="$(cd "$root" && pwd)"

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

# --- the new content of both files, computed before any write --------------------------------------------------------

# The template part, without the heading. The line of the shared project is the only one with a placeholder, and
# without --shared it goes away together with the blank line that follows it.
awk -v heading="$HEADING" -v shared="$shared" '
    $0 ~ heading { exit }
    /\{\{SHARED_PROJECT\}\}/ {
        if (shared == "") { skip_blank = 1; next }
        gsub(/\{\{SHARED_PROJECT\}\}/, shared)
    }
    skip_blank && $0 == "" { skip_blank = 0; next }
    { skip_blank = 0; print }
' "$TEMPLATE" > "${tmp}/index"

if [[ -e "${root}/${INDEX}" ]]; then
    line="$(grep -nE -m1 "$HEADING" "${root}/${INDEX}" | cut -d: -f1 || true)"
    [[ -n "$line" ]] || refuse "${INDEX} has no section \"## Questo progetto\""
    tail -n "+${line}" "${root}/${INDEX}" >> "${tmp}/index"
else
    echo "## Questo progetto" >> "${tmp}/index"
fi

# An import is an @path preceded by a space or at the start of the line: between backticks Claude Code does not read it.
if [[ ! -e "${root}/CLAUDE.md" ]]; then
    printf '# %s\n\n%s\n' "$(basename "$root")" "$IMPORT" > "${tmp}/claude"
elif grep -qE "(^|[[:space:]])@(\./)?${INDEX//./\\.}([[:space:]]|\$)" "${root}/CLAUDE.md"; then
    cp "${root}/CLAUDE.md" "${tmp}/claude"
else
    awk -v import="$IMPORT" '
        { lines[NR] = $0; if ($0 ~ /^[-*] @/) last = NR }
        END {
            for (i = 1; i <= NR; i++) {
                print lines[i]
                if (i == last) print import (lines[i] ~ /\r$/ ? "\r" : "")
            }
            if (!last) { if (NR && lines[NR] != "") print ""; print import }
        }
    ' "${root}/CLAUDE.md" > "${tmp}/claude"
fi

# --- the writes ------------------------------------------------------------------------------------------------------

install_file() {  # <new content> <path relative to the root>
    local new="$1" path="$2" dest="${root}/$2"
    if [[ ! -e "$dest" ]]; then
        echo "created    ${path}"
    elif cmp -s "$new" "$dest"; then
        echo "unchanged  ${path}"
        return
    else
        echo "updated    ${path}"
        diff -u --label "a/${path}" --label "b/${path}" "$dest" "$new" || true
    fi
    if git -C "$root" check-ignore -q "$path" 2>/dev/null; then
        echo "warning: git ignores ${path}, and a commit leaves it out"
    fi
    (( dry_run )) && return
    mkdir -p "$(dirname "$dest")"
    cat "$new" > "$dest"  # not mv: a symlink and the mode of an existing file are kept
}

(( dry_run )) && echo "dry run: nothing is written"
install_file "${tmp}/index" "$INDEX"
install_file "${tmp}/claude" "CLAUDE.md"
