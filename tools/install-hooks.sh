#!/usr/bin/env bash
# Makes git use the hooks in tools/hooks (the pre-push audit) for this copy of the repository. Run it once after
# cloning: bash tools/install-hooks.sh
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"
chmod +x tools/hooks/* tools/audit.sh
git config core.hooksPath tools/hooks
echo "Git hooks installed: every git push now runs tools/audit.sh first."
