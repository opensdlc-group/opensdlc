source "$(dirname "$0")/../scaffold.sh"
repository
accepted_plan 2026-10-clear-out-finished-todos clear-out-finished-todos clear-out-finished-todos
git checkout -q -b proposed
python3 -c 'import pathlib, sys; p = pathlib.Path(sys.argv[1]); rule = "4. **Document it.** A change that adds to the contract also updates `knowledge/architecture/interface.md` in the same pull request.\n"; lines = p.read_text().splitlines(keepends=True); i = next(n for n, l in enumerate(lines) if l.startswith("3. **Say so.**")); p.write_text("".join(lines[:i + 1] + [rule] + lines[i + 1:]))' knowledge/policies/public-contract.md
opensdlc skills
opensdlc reopen 2026-10-clear-out-finished-todos --from spec
commit 'Require interface.md to change with the contract'
opened 'Require interface.md to change with the contract' 2026-10-clear-out-finished-todos
