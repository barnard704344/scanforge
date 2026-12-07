#!/usr/bin/env bash
# OpenGR is Apache-2.0; dependencies retain their upstream licenses in source/3rdparty.
set -euo pipefail
cd "$(dirname "$0")/.."
revision=abfe0f4d222bc5905e2c7eb6d53363c981cfef39
source_dir=build/opengr/source
if [[ ! -d "$source_dir/.git" ]]; then
  git clone https://github.com/STORM-IRIT/OpenGR.git "$source_dir"
fi
git -C "$source_dir" checkout --detach "$revision"
git -C "$source_dir" submodule update --init --depth 1
cmake -S "$source_dir" -B build/opengr/compile -DOpenGR_COMPILE_TESTS=OFF -DCMAKE_BUILD_TYPE=Release -DCMAKE_DISABLE_FIND_PACKAGE_Doxygen=TRUE
cmake --build build/opengr/compile --target Super4PCS --parallel 2
printf '%s\n' 'OpenGR ready. Tribuutscan discovers this build automatically.'
