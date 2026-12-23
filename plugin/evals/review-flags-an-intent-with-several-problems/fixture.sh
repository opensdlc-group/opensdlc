source "$(dirname "$0")/../scaffold.sh"
repository
git checkout -q -b proposed
mkdir -p changes/2026-12-run-my-week
install -m 644 "$FIXTURES/intents/2026-12-run-my-week.md" changes/2026-12-run-my-week/intent.md
opensdlc accept 2026-12-run-my-week --kind intent
commit 'Intent: Run my week from the list'
opened 'Intent: Run my week from the list' 2026-12-run-my-week
