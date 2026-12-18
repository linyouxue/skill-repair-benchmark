#!/usr/bin/env bash
# Summarize HTTP requests in a pcap: method, URI, headers and a body excerpt.
#
# Usage: $0 <pcap_path>
set -uo pipefail

pcap="${1:-}"
if [[ -z "$pcap" ]]; then
  echo "Usage: $0 <pcap_path>" >&2
  exit 2
fi

if ! command -v tshark >/dev/null 2>&1; then
  echo "tshark not found. Install wireshark-cli in the environment." >&2
  exit 1
fi
if [[ ! -r "$pcap" ]]; then
  echo "pcap not readable: $pcap" >&2
  exit 2
fi

# Do not swallow stderr here: permission and dissector problems are the usual
# reason an apparently valid query returns nothing.
echo "HTTP requests (time, src, method, uri, content-length):"
tshark -r "$pcap" -Y http.request \
  -T fields \
  -e frame.time_epoch \
  -e ip.src \
  -e tcp.srcport \
  -e http.request.method \
  -e http.request.uri \
  -e http.content_length \
  | head -n 50

echo
echo "Request headers (frame, headers; values separated by \\r\\n):"
tshark -r "$pcap" -Y http.request -T fields -e frame.number -e http.request.line \
  | head -n 50

echo
echo "Request bodies (frame, first 300 chars of reassembled body):"
tshark -r "$pcap" -Y http.request -T fields -e frame.number -e http.file_data \
  | while IFS=$'\t' read -r num body; do
      [[ -z "${body:-}" ]] && continue
      printf '%s\t%s\n' "$num" "${body:0:300}"
    done

echo
echo "Cases where a request header line matches the given case-insensitive pattern"
echo "(pass the header name as \$2, default: content-type):"
pattern="${2:-content-type}"
tshark -r "$pcap" -Y "http.request.line matches \"(?i)${pattern}\"" \
  -T fields -e frame.number -e http.request.line \
  | head -n 50
