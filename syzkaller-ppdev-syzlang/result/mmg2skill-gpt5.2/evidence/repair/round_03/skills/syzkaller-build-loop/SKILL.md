---
name: syzkaller-build-loop
description: End-to-end workflow for multi-device description tasks; prevents “finished
  one device but forgot the others”.
---

## Steps
1. Before writing anything, enumerate the full deliverable set and keep it visible as a checklist (e.g., `dev_rtc.txt`, `dev_rtc.txt.const`, `dev_usbfs.txt`, `dev_usbfs.txt.const`, `dev_cdrom.txt`, `dev_cdrom.txt.const`).
2. For each device directory (`/app/data/<device>/`), work in “draft → confirm → finalize” order:
   - Read `question.json` to get the exact list/order of interfaces to implement.
   - Immediately create both output files for that device under `/opt/syzkaller/sys/linux/` and seed them with the full set of ioctl stubs in question order (plus an `arches = amd64, 386` header in the `.const` file).
   - Then iterate ioctl-by-ioctl: use `device-guide.txt`, UAPI headers, and `evidence/` to finalize the arg direction/type and fill in the request numbers in the `.const` file. As soon as you resolve one ioctl, encode it in the `.txt`/`.const` before moving on to the next.
3. After completing each device, verify the pair exists and is nonempty (e.g., `ls -la /opt/syzkaller/sys/linux/dev_<device>.txt*`), and count interfaces directly in the `.txt` (e.g., `grep -c '^ioctl\$' /opt/syzkaller/sys/linux/dev_<device>.txt` should match the question list; this task expects 16 per device).
4. After each device (and again after all devices), run `cd /opt/syzkaller && make descriptions` to catch syntax, missing-type, and missing-constant errors while the context is still fresh.
5. Final pre-submit check: list the directory and confirm *all* required files exist (e.g., `ls -la /opt/syzkaller/sys/linux | grep -E "dev_(rtc|usbfs|cdrom)\.txt(\.const)?$"`). Completion means this check shows all six files.

## Expected Result
All required `dev_*.txt` and `dev_*.txt.const` files for every device exist under `/opt/syzkaller/sys/linux/`, and `make descriptions` succeeds.
