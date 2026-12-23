source "$(dirname "$0")/../scaffold.sh"
repository
git checkout -q -b proposed
mkdir -p changes/2026-10-due-dates
install -m 644 "$FIXTURES/intents/2026-10-due-dates.md" changes/2026-10-due-dates/intent.md
opensdlc accept 2026-10-due-dates --kind intent
commit 'Intent: Due dates'
opened 'Intent: Due dates' 2026-10-due-dates
