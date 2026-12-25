#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Build the RPMs into ./rpms (needs rpm-build)
set -euo pipefail
cd "$(dirname "$0")"
top=$(mktemp -d)
trap 'rm -rf "$top"' EXIT
mkdir "$top/SOURCES"
cp -p cd2cdi cd2cdi.1 cd2cdi.bash-completion LICENSE tests/test_cd2cdi.py "$top/SOURCES/"
rpmbuild -ba --define "_topdir $top" --define "_buildhost localhost" cd2cdi.spec
mkdir -p rpms
cp "$top"/RPMS/noarch/*.rpm "$top"/SRPMS/*.rpm rpms/
ls -l rpms
