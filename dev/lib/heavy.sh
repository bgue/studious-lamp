# Sourced by dev/gate.sh and dev/gate-changed.sh: the two heavy-run slots of the box (at most 2 heavy runs).
# Slots are fd locks on tl-heavy.lock and tl-heavy.2.lock in TL_HEAVY_LOCK_DIR (default /tmp/claude-0).
# There is no third lock file.

# run_heavy <command...>: runs the command in the first free heavy slot, else waits on the first. The
# slot is held on fd 9 of this shell; the command runs with fd 9 closed (9>&-), so it cannot keep the
# slot or misread a busy slot.
run_heavy() {
  local heavy_dir="${TL_HEAVY_LOCK_DIR:-/tmp/claude-0}" slot rc=0
  mkdir -p "$heavy_dir"
  for slot in tl-heavy.lock tl-heavy.2.lock; do
    exec 9>"$heavy_dir/$slot"
    if flock -n 9; then
      "$@" 9>&- || rc=$?
      exec 9>&-
      return "$rc"
    fi
  done
  exec 9>"$heavy_dir/tl-heavy.lock"
  flock 9
  "$@" 9>&- || rc=$?
  exec 9>&-
  return "$rc"
}
