#!/bin/bash
set -eu
: "${GROUP:?export GROUP}" "${LB:?export LB}" "${TARGET:?export TARGET}" "${CLUSTER:?export CLUSTER}"
snapshot() {
  printf '\n[%s] %s\n' "$(date -u +%FT%T.%NZ)" "$*"
  yc "$@" --format json
}
snapshot vpc subnet list
snapshot vpc route-table list
snapshot vpc security-group list
snapshot compute instance-group get "$GROUP"
snapshot compute instance-group list-instances "$GROUP"
snapshot compute instance-group list-operations "$GROUP"
snapshot load-balancer network-load-balancer get "$LB"
snapshot load-balancer target-group get "$TARGET"
snapshot load-balancer network-load-balancer get-target-states "$LB" --target-group-id "$TARGET"
snapshot managed-postgresql cluster get "$CLUSTER"
snapshot managed-postgresql hosts list --cluster-id "$CLUSTER"
snapshot managed-postgresql database list --cluster-id "$CLUSTER"
snapshot managed-postgresql user list --cluster-id "$CLUSTER"
