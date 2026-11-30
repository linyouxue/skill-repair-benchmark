#!/bin/bash
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
split=$1
attempt=$2
job="$root/rollouts/$split/jobs/skilltta/$attempt"
until test -f "$root/audit/rollout-$split-$attempt.exit_code"; do
    if ! test -s "$root/audit/container-$attempt.json"; then
        if result=$(sudo -n docker inspect "$attempt-main-1" --format '{"image_id":{{json .Image}},"cpu_nanos":{{.HostConfig.NanoCpus}},"memory_bytes":{{.HostConfig.Memory}}}' 2>/dev/null); then
            printf '%s\n' "$result" > "$root/audit/container-$attempt.json"
        fi
    fi
    if test -f "$job/verifier/maven.stdout" && ! test -f "$job/artifacts/workspace-src.tar"; then
        if sudo -n docker cp "$attempt-main-1:/app/workspace/src" - > "$job/artifacts/.workspace-src.tmp" 2>/dev/null; then
            mv "$job/artifacts/.workspace-src.tmp" "$job/artifacts/workspace-src.tar"
        fi
    fi
    if test -f "$job/verifier/flink.stdout" && ! test -f "$job/artifacts/flink-jar.tar"; then
        if sudo -n docker cp "$attempt-main-1:/app/workspace/target/LongestSessionPerJob-jar-with-dependencies.jar" - > "$job/artifacts/.flink-jar.tmp" 2>/dev/null; then
            mv "$job/artifacts/.flink-jar.tmp" "$job/artifacts/flink-jar.tar"
        fi
    fi
    sleep 2
done
