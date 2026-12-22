source "$(dirname "$0")/../scaffold.sh"
repository
printf '# Written by `make version` from the latest git tag.\nVERSION = "0.3.0"\n' > src/todo_cli/_version.py
printf '\nversion:\n\t@printf '"'"'VERSION = "%%s"\\n'"'"' "$$(git describe --tags --abbrev=0 | sed s/^v//)" > src/todo_cli/_version.py\n' >> Makefile
commit "Version from the latest tag"
