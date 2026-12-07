#!/bin/zsh
# Fill RELEASE/ with the built app and the source of the UI, from the COMMITTED code (HEAD).
#   RELEASE/GameMaster-<version>.zip             the app (ad-hoc signed, not notarized)
#   RELEASE/GameMaster-ui-source-<version>.zip   what is needed to build it: window/, the Python package, license
#   RELEASE/SHA256SUMS.txt                       checksums of both
set -e
cd "${0:A:h}/.."

if [[ -n "$(git status --porcelain -- gamemaster window pyproject.toml LICENSE README.md)" ]]; then
  echo "error: uncommitted changes: the release is built from the last commit, so commit first" >&2
  exit 1
fi

./window/build.sh                                  # refuses to produce an app that carries this machine's paths
VERSION=$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml)

mkdir -p RELEASE
rm -f RELEASE/GameMaster-*.zip RELEASE/SHA256SUMS.txt     # RELEASE/ holds the current version only (older ones live on their GitHub releases)
cp "build/GameMaster-$VERSION.zip" RELEASE/

SRC="RELEASE/GameMaster-ui-source-$VERSION.zip"
rm -f "$SRC"
git archive --format=zip --prefix="GameMaster-ui-source-$VERSION/" -o "$SRC" HEAD \
  window gamemaster pyproject.toml LICENSE README.md

# Nothing in a published file may carry this machine's home folder or user name.
for z in RELEASE/GameMaster-*.zip; do
  if unzip -p "$z" | grep -qa -e "$HOME" -e "/Users/$USER"; then
    echo "error: $z contains this machine's home folder or user name; not publishing it" >&2
    exit 1
  fi
done

( cd RELEASE && shasum -a 256 GameMaster-*.zip > SHA256SUMS.txt )
echo "RELEASE/ is ready:"
ls -lh RELEASE
