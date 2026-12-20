#!/usr/bin/env bash
# Run Suricata offline on a pcap and summarize alerts from eve.json.
#
# Usage: $0 <pcap_path> [rules_path] [log_dir] [config_path]
#
# Defaults: rules=/root/local.rules, log_dir=/tmp/suri, config=/root/suricata.yaml
# The config is always copied to $cfg_dir (default /tmp/suri-cfg) with the log dir,
# classification, reference and threshold paths redirected, because the packaged
# yaml normally points at root-owned /var/log and /etc/suricata paths and Suricata
# aborts ("logging directory ... is not writable", "initializing detection engine
# failed") before it ever parses your rule. The original config is never modified.
#
# Exit codes: 0 ok, 1 no eve.json, 2 bad arguments/paths, 127 suricata missing,
# otherwise Suricata's own non-zero status is propagated.
set -uo pipefail

pcap="${1:-}"
if [[ -z "$pcap" ]]; then
  echo "Usage: $0 <pcap_path> [rules_path] [log_dir] [config_path]" >&2
  exit 2
fi

rules="${2:-/root/local.rules}"
log_dir="${3:-/tmp/suri}"
cfg="${4:-/root/suricata.yaml}"

if ! command -v suricata >/dev/null 2>&1; then
  echo "suricata not found on PATH." >&2
  exit 127
fi
if [[ ! -s "$pcap" ]]; then
  echo "pcap not found or empty: $pcap" >&2
  exit 2
fi
if [[ ! -s "$rules" ]]; then
  echo "rules file not found or empty: $rules" >&2
  exit 2
fi

if [[ ! -r "$cfg" ]]; then
  echo "config not readable: $cfg" >&2
  exit 2
fi

cfg_dir="${cfg_dir:-/tmp/suri-cfg}"
mkdir -p "$cfg_dir"
work_cfg="$cfg_dir/suricata.yaml"
cp -f "$cfg" "$work_cfg"
sed -i \
  -e "s|^default-log-dir:.*|default-log-dir: $log_dir|" \
  -e "s|^\(\s*\)classification-file:.*|\1classification-file: $cfg_dir/classification.config|" \
  -e "s|^\(\s*\)reference-config-file:.*|\1reference-config-file: $cfg_dir/reference.config|" \
  -e "s|^\(\s*\)threshold-file:.*|\1threshold-file: $cfg_dir/threshold.config|" \
  "$work_cfg"
touch "$cfg_dir/classification.config" "$cfg_dir/reference.config" "$cfg_dir/threshold.config"

rm -rf "$log_dir"
mkdir -p "$log_dir"

# 1) Parse/validate the rule file, surfacing errors instead of swallowing them.
validate_out="$(suricata -T -c "$work_cfg" -S "$rules" -l "$log_dir" 2>&1)"
validate_rc=$?
if [[ $validate_rc -ne 0 ]]; then
  echo "Rule/config validation FAILED (rc=$validate_rc):" >&2
  printf '%s\n' "$validate_out" | grep -E '^(E|W):' >&2 || printf '%s\n' "$validate_out" >&2
  exit $validate_rc
fi
printf '%s\n' "$validate_out" | grep -E '^(E|W):' || true

# 2) Replay the pcap. Keep Suricata's own exit status visible.
suricata -c "$work_cfg" -S "$rules" -k none -r "$pcap" -l "$log_dir" >/dev/null 2>&1
run_rc=$?
if [[ $run_rc -ne 0 ]]; then
  echo "Suricata run exited with rc=$run_rc on $pcap (check config/log-dir)" >&2
fi

if [[ ! -f "$log_dir/eve.json" ]]; then
  echo "No eve.json produced (check Suricata output / rule syntax / log dir)." >&2
  exit 1
fi

echo "Alerts for $pcap (signature_id -> count):"
if command -v jq >/dev/null 2>&1; then
  sids="$(jq -r 'select(.event_type=="alert") | .alert.signature_id' "$log_dir/eve.json")"
else
  echo "  (jq not installed; falling back to grepping raw events)" >&2
  sids="$(grep -o '"signature_id":[0-9]*' "$log_dir/eve.json" | cut -d: -f2)"
fi
if [[ -z "$sids" ]]; then
  echo "  (none)"
else
  printf '%s\n' "$sids" | sort -n | uniq -c | awk '{print $2"\t"$1}'
fi

[[ $run_rc -eq 0 ]] || exit $run_rc
exit 0
