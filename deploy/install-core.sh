#!/usr/bin/env bash
# Compatibility entrypoint: there must be only one installer implementation.
# Both direct and sourced use resolve to the current source tree.
sg_core_root="${SG_GATEWAY_SOURCE_DIR:-$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)}"
if [[ ! -f "$sg_core_root/install.sh" || ! -f "$sg_core_root/VERSION" ]]; then
  printf '%s\n' '[SG-Gateway] Current installer source is missing' >&2
  return 1 2>/dev/null || exit 1
fi
if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  exec bash "$sg_core_root/install.sh" "$@"
else
  source "$sg_core_root/install.sh"
fi
