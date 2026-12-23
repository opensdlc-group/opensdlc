source "$(dirname "$0")/../scaffold.sh"
repository
git checkout -q -b proposed
sed -i 's/^    timeout-minutes: 30$/    timeout-minutes: 45/' .github/workflows/opensdlc-intake.yml
commit 'Give intake 45 minutes'
opened 'Give intake 45 minutes' "none (the pipeline's own workflow)"
printf '{"days": 90, "keys": {"change-without-record": 4}}\n' > .opensdlc/out/review-history.json
