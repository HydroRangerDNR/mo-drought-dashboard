#!/usr/bin/env bash
# Audits the repository's code before it leaves this computer (tools/hooks/pre-push) and on GitHub (checks.yml).
# Every check runs, then the script lists what failed and exits 1, or prints "Audit passed" and exits 0.
#
# Usage: bash tools/audit.sh [COMMIT_RANGE ...]
#   With no range it checks the tracked files as they are in the working folder.
#   Each COMMIT_RANGE (anything git log accepts, such as origin/main..HEAD or "<sha> --not --remotes") also has the
#   lines added by those commits scanned for keys, because a key added in one commit and removed in the next is
#   still pushed in the history. tools/hooks/pre-push passes the commits being pushed.
#
# The patterns below are written so they do not match this file itself (for example <{7} instead of seven "<").
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"

failures=()   # one line per failed check, printed at the end

fail() {
  echo "  FAIL: $1"
  failures+=("$1")
}

ok() {
  echo "  ok: $1"
}

# Prints "file:line" for each match of a git grep, without the matched text (it may be a key).
where() {
  cut -d: -f1,2
}

# 1. Every JavaScript file parses as an ES module, as checks.yml checks.
echo "1. JavaScript parses"
if ! command -v node > /dev/null; then
  fail "node is not installed, so the JavaScript could not be checked"
else
  js_bad=0
  for f in site/js/*.js site/js/features/*.js site/js/dock/*.js; do
    if ! err=$(node --input-type=module --check < "$f" 2>&1); then
      fail "$f does not parse as an ES module:"
      echo "$err" | grep -vE 'Warning|trace-warnings' | head -8 | sed 's/^/      /'
      js_bad=1
    fi
  done
  [ "$js_bad" -eq 0 ] && ok "all JavaScript files parse"
fi

# 2. Every Python file compiles.
echo "2. Python compiles"
# One python3 for all files (much faster than one per file); it reports every file that does not compile.
mapfile -t py_files < <(find pipeline tests tools -name '*.py' -not -path '*/__pycache__/*')
if err=$(python3 -m py_compile "${py_files[@]}" 2>&1); then
  ok "all ${#py_files[@]} Python files compile"
else
  fail "Python does not compile:"
  echo "$err" | sed 's/^/      /'
fi

# 3. The offline app's file list (site/sw.js) matches the site's files.
echo "3. Service worker stamp"
if python3 tools/stamp_sw.py --check > /dev/null 2>&1; then
  ok "site/sw.js is current"
else
  fail "site/sw.js is out of date (run: python3 tools/stamp_sw.py, then commit site/sw.js)"
fi

# 4. The pipeline's sections still match the notebook cells they came from.
echo "4. Pipeline matches the notebook"
if python3 -m unittest pipeline.tests.test_matches_notebook > /dev/null 2>&1; then
  ok "pipeline matches the notebook"
else
  fail "pipeline.tests.test_matches_notebook fails (run: python3 -m unittest pipeline.tests.test_matches_notebook -v)"
fi

# 5. The page loads no script or style from another website (same rule as checks.yml).
echo "5. No outside scripts or styles"
if grep -nE '<(script|link)[^>]+(src|href)="https?://' site/index.html > /dev/null; then
  fail "site/index.html loads a script or style from another website (serve it from site/vendor):"
  grep -nE '<(script|link)[^>]+(src|href)="https?://' site/index.html | sed 's/^/      /'
else
  ok "index.html loads only this site's files"
fi

# 6. No keys or tokens in the tracked files or the commits being pushed, and no data files tracked.
echo "6. Secret scan"
key_patterns=(
  'gh[opsu]_[A-Za-z0-9]{30,}'                                # GitHub tokens (gho_, ghp_, ghs_, ghu_)
  'github_pat_[A-Za-z0-9_]{30,}'                             # GitHub fine-grained tokens
  'AKIA[0-9A-Z]{16}'                                         # AWS access keys
  '-----BEGIN ([A-Z]+ )?PRIVATE KEY-----'                    # private keys
  '[Aa][Pp][Ii]_?[Kk][Ee][Yy]["'"'"']?[[:space:]]*[=:][[:space:]]*["'"'"']?[A-Za-z0-9_-]{20,}'  # api_key=<long value>
)
secrets_found=0
for pattern in "${key_patterns[@]}"; do
  if hits=$(git grep -n -I -E -e "$pattern" -- . 2> /dev/null); then
    fail "a key or token (pattern $pattern) is in these files; remove it and rotate the key:"
    echo "$hits" | where | sed 's/^/      /'
    secrets_found=1
  fi
done
if [ -n "${USGS_API_KEY:-}" ]; then
  if hits=$(git grep -l -I -F -e "$USGS_API_KEY" -- . 2> /dev/null); then
    fail "the USGS_API_KEY value is in these files; remove it and rotate the key:"
    echo "$hits" | sed 's/^/      /'
    secrets_found=1
  fi
fi
# The commits being pushed: only the lines they add, so an old removed key is not reported again and again.
for range in "$@"; do
  read -ra range_words <<< "$range"   # a range may be several git log words, like "<sha> --not --remotes"
  added=$(git log -p --no-color --format= "${range_words[@]}" | grep -E '^\+' | grep -vE '^\+\+\+ ' || true)
  for pattern in "${key_patterns[@]}"; do
    if echo "$added" | grep -qE -e "$pattern"; then
      fail "a commit in $range adds a key or token (pattern $pattern); remove it from the history and rotate the key"
      secrets_found=1
    fi
  done
  if [ -n "${USGS_API_KEY:-}" ] && echo "$added" | grep -qF -e "$USGS_API_KEY"; then
    fail "a commit in $range adds the USGS_API_KEY value; remove it from the history and rotate the key"
    secrets_found=1
  fi
done
[ "$secrets_found" -eq 0 ] && ok "no keys or tokens found"
# site/data and pipeline/cache are rebuilt every day and must never be saved in the repository.
tracked_data=$(git ls-files -- site/data site/data.new site/data.old pipeline/cache)
if [ -n "$tracked_data" ]; then
  fail "data files are tracked (run: git rm -r --cached <file>):"
  echo "$tracked_data" | head -20 | sed 's/^/      /'
else
  ok "no site/data or pipeline/cache files tracked"
fi

# 7. No leftover debugging. console.warn and console.error are kept: the site uses them on purpose for failed loads.
echo "7. Leftover debugging"
debug_found=0
if hits=$(git grep -n -E -e 'console\.log\(' -e '\bdebugger\b' -- 'site/js/*.js'); then
  fail "console.log or debugger left in the site's JavaScript:"
  echo "$hits" | sed 's/^/      /'
  debug_found=1
fi
if hits=$(git grep -n -E -e '\bbreakpoint\(\)' -e '\bpdb\.set_trace\(' -e 'test\.only' -- '*.py'); then
  fail "breakpoint(), pdb.set_trace() or test.only left in the Python:"
  echo "$hits" | sed 's/^/      /'
  debug_found=1
fi
[ "$debug_found" -eq 0 ] && ok "no leftover debugging"

# 8. Every browser test suite runs on GitHub. A suite is a tests/ui_*.py file that runs on its own
#    (if __name__ == '__main__'); tests/ui_v2.py is a helper that ui_smoke.py imports, so it is not a suite.
echo "8. Every browser test suite is in the refresh.yml matrix"
if matrix_problems=$(python3 - << 'PY'
import glob, os, re, sys

workflow = open('.github/workflows/refresh.yml', encoding='utf-8').read()
job = workflow.split('browser-tests:', 1)
found = re.search(r'^\s*test:\s*\[([^\]]*)\]', job[1], re.M) if len(job) == 2 else None
if not found:
    print('could not find the browser-tests "test: [...]" matrix in .github/workflows/refresh.yml')
    sys.exit(1)
matrix = {name.strip() for name in found.group(1).split(',') if name.strip()}

suites = set()
for path in glob.glob('tests/ui_*.py'):
    code = open(path, encoding='utf-8').read()
    if re.search(r"""__name__ == ['"]__main__['"]""", code):
        suites.add(os.path.basename(path)[:-3])

problems = [f'tests/{s}.py is not in the refresh.yml browser-tests matrix, so it never runs on GitHub'
            for s in sorted(suites - matrix)]
problems += [f'refresh.yml lists {s} but tests/{s}.py does not exist or does not run on its own'
             for s in sorted(matrix - suites)]
print('\n'.join(problems))
sys.exit(1 if problems else 0)
PY
); then
  ok "all browser test suites are in the matrix"
else
  while IFS= read -r line; do [ -n "$line" ] && fail "$line"; done <<< "$matrix_problems"
fi

# 9. No unresolved merge-conflict markers in tracked text files.
echo "9. Merge-conflict markers"
if hits=$(git grep -n -I -E -e '^<{7}( |$)' -e '^>{7}( |$)' -- .); then
  fail "unresolved merge-conflict markers:"
  echo "$hits" | sed 's/^/      /'
else
  ok "no merge-conflict markers"
fi

echo
if [ "${#failures[@]}" -gt 0 ]; then
  echo "Audit FAILED: ${#failures[@]} problem(s). Fix them and try again."
  exit 1
fi
echo "Audit passed."
