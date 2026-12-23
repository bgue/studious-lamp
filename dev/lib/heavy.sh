# Sourced by dev/gate.sh and dev/gate-changed.sh: the two heavy-run slots of the box (at most 2 heavy runs).
# Slots are fd locks on tl-heavy.lock and tl-heavy.2.lock in TL_HEAVY_LOCK_DIR (default /tmp/claude-0).
# There is no third lock file.

# run_heavy <command...>: runs the command in the first free heavy slot, else in the first to free. The
# slot is held on fd 9 of this shell; the command runs with fd 9 closed (9>&-), so it cannot keep the
# slot or misread a busy slot.
run_heavy() {
  local heavy_dir="${TL_HEAVY_LOCK_DIR:-/tmp/claude-0}" slot other rc=0
  mkdir -p "$heavy_dir"
  for slot in tl-heavy.lock tl-heavy.2.lock; do
    exec 9>"$heavy_dir/$slot"
    if flock -n 9; then
      # P2-TOOLS-T3: two slots x 2 xdist workers = four processes on four cores; with the other slot in use
      # this run takes one worker (an explicit TL_GATE_XDIST wins)
      other=tl-heavy.2.lock; [ "$slot" = tl-heavy.lock ] || other=tl-heavy.lock
      if [ -z "${TL_GATE_XDIST:-}" ] && ! ( exec 8>"$heavy_dir/$other"; flock -n 8 ); then
        export TL_GATE_XDIST=1
      fi
      "$@" 9>&- || rc=$?
      exec 9>&-
      return "$rc"
    fi
  done
  # both busy: short timed tries on the two in turn (flock sleeps in each), so the first to free is taken
  while :; do
    for slot in tl-heavy.lock tl-heavy.2.lock; do
      exec 9>"$heavy_dir/$slot"
      ! flock -w 2 9 || break 2
    done
  done
  [ -n "${TL_GATE_XDIST:-}" ] || export TL_GATE_XDIST=1 # both slots were busy: the other one probably still is
  "$@" 9>&- || rc=$?
  exec 9>&-
  return "$rc"
}
