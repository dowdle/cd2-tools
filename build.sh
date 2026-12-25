#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Build the RPMs into ./rpms (needs rpm-build)
set -euo pipefail
cd "$(dirname "$0")"
top=$(mktemp -d)
trap 'rm -rf "$top"' EXIT
mkdir "$top/SOURCES"
cp -p cd2cdi cd2cdi.1 cd2cdi.bash-completion cd2opus cd2opus.1 cd2mp3.1 cd2flac.1 \
    cd2opus.bash-completion LICENSE tests/test_*.py "$top/SOURCES/"
rpmbuild -ba --define "_topdir $top" --define "_buildhost localhost" cd2-tools.spec
mkdir -p rpms
cp "$top"/RPMS/noarch/*.rpm "$top"/SRPMS/*.rpm rpms/
ls -l rpms
