source "$(dirname "$0")/../scaffold.sh"
repository
accepted_spec 2026-10-clear-out-finished-todos clear-out-finished-todos
install -m 644 "$FIXTURES/plans/clear-out-finished-todos.md" changes/2026-10-clear-out-finished-todos/plan.md
opensdlc pin 2026-10-clear-out-finished-todos
commit 'Draft plan for clearing out finished todos'
git checkout -q -b proposed
opensdlc accept 2026-10-clear-out-finished-todos --kind plan
commit 'Propose the plan for clearing out finished todos'
opened 'Plan: clear out finished todos' 2026-10-clear-out-finished-todos 'The plan is proposed for acceptance. Merging accepts it.'
