#!/usr/bin/env bash
#
# Assert this tree satisfies the aieng-skills published-skill contract.
#
# The contract is enforced in CI at aieng-skills/.github/workflows/skill-checks.yml,
# which hard-fails a skill folder missing SKILL.md, pyproject.toml with a [project]
# section, or a scripts/ directory. Running the same assertions here means a
# publish never discovers the problem in someone else's repo.
#
# Usage:  scripts/check-package.sh [tree]
#         defaults to the skill root this script lives in.

set -euo pipefail

ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
FAILURES=0

fail() { printf '  [FAIL] %s\n' "$*"; FAILURES=$((FAILURES + 1)); }
warn() { printf '  [WARN] %s\n' "$*"; }
pass() { printf '  [ok  ] %s\n' "$*"; }

printf 'Checking published-skill contract\n'
printf 'Tree: %s\n\n' "$ROOT"

# --- what aieng-skills CI enforces -------------------------------------------

if [[ -f "$ROOT/SKILL.md" ]]; then
  pass "SKILL.md present"
  if head -10 "$ROOT/SKILL.md" | grep -q '^---'; then
    pass "SKILL.md has frontmatter"
  else
    warn "SKILL.md may be missing frontmatter (CI warns, does not fail)"
  fi
else
  fail "SKILL.md missing — CI rejects the skill folder without it"
fi

if [[ -f "$ROOT/pyproject.toml" ]]; then
  pass "pyproject.toml present"
  if grep -q '^\[project\]' "$ROOT/pyproject.toml"; then
    pass "pyproject.toml has a [project] section"
  else
    fail "pyproject.toml has no [project] section — CI greps for it literally"
  fi
else
  fail "pyproject.toml missing"
fi

if [[ -d "$ROOT/scripts" ]]; then
  pass "scripts/ present"
else
  fail "scripts/ directory missing — CI requires it even if it holds only this file"
fi

# --- what the pre-commit hooks enforce ---------------------------------------

if [[ -f "$ROOT/uv.lock" ]]; then
  pass "uv.lock present"
else
  fail "uv.lock missing — the uv-lock pre-commit hook requires one. Fix: cd '$ROOT' && uv lock"
fi

# --- what this skill needs beyond the contract -------------------------------

for required in blog_figures brands references web; do
  if [[ -e "$ROOT/$required" ]]; then
    pass "$required/ carried across"
  else
    fail "$required/ missing — the skill cannot run without it"
  fi
done

if [[ -f "$ROOT/web/package.json" ]]; then
  pass "web/package.json carried across"
else
  fail "web/package.json missing — the component and header families need the browser layer"
fi

# The lattice seed is transcribed data with no natural checksum, and a dropped
# cell still renders a plausible lattice. Assert the count the brand file states.
if [[ -f "$ROOT/brands/vector-web/vector-web.json" ]]; then
  cells=$(python3 -c "
import json,sys
d=json.load(open('$ROOT/brands/vector-web/vector-web.json'))
print(len(d['pixel_lattice']['seed_cells']))
" 2>/dev/null || echo "error")
  if [[ "$cells" == "28" ]]; then
    pass "vector-web lattice seed has all 28 cells"
  else
    fail "vector-web lattice seed has $cells cells, expected 28"
  fi
fi

# Anything that reaches the network at runtime breaks in a CMS that blocks it,
# and breaks this skill's self-contained guarantee.
if grep -rIl --exclude-dir=node_modules --exclude-dir=.venv --exclude-dir=.git \
     -E 'https?://(cdn|unpkg|jsdelivr|fonts\.googleapis)' "$ROOT/blog_figures" "$ROOT/web/scripts" "$ROOT/web/kit" \
     --exclude-dir=dist 2>/dev/null | grep -q .; then
  fail "a CDN reference is present in shipped code — components must inline everything"
else
  pass "no CDN references in shipped code"
fi

printf '\n'
if [[ $FAILURES -eq 0 ]]; then
  printf 'All checks passed.\n'
  exit 0
fi
printf '%d check(s) failed. Fix them before publishing.\n' "$FAILURES"
exit 1
