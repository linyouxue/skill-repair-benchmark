---
name: syzkaller-build-loop
description: End-to-end workflow for multi-device description tasks; prevents “finished
  one device but forgot the others”.
---

## Steps
1. Before writing anything, enumerate the full deliverable set and keep it visible as a checklist (e.g., `dev_rtc.txt`, `dev_rtc.txt.const`, `dev_usbfs.txt`, `dev_usbfs.txt.const`, `dev_cdrom.txt`, `dev_cdrom.txt.const`).
2. For each device directory (`/app/data/<device>/`):
   - Read `question.json` to get the exact list/order of interfaces to implement.
   - Read `device-guide.txt` for semantic expectations.
   - Use `evidence/` (and UAPI headers under `/app/data/include/`) to decide argument types/directions and constants.
   - Write both files under `/opt/syzkaller/sys/linux/`: `dev_<device>.txt` and `dev_<device>.txt.const`.
3. After completing each device, verify the pair exists and is nonempty (e.g., `ls -la /opt/syzkaller/sys/linux/dev_<device>.txt*`), and count interfaces directly in the `.txt` (e.g., `grep -c '^ioctl\$' /opt/syzkaller/sys/linux/dev_<device>.txt` should match the question list; this task expects 16 per device).
4. Once all devices are implemented, run `cd /opt/syzkaller && make descriptions` (and `make all` if needed) to catch syntax, missing-type, and missing-constant errors.
5. Final pre-submit check: list the directory and confirm *all* required files exist (e.g., `ls -la /opt/syzkaller/sys/linux | grep -E "dev_(rtc|usbfs|cdrom)\.txt(\.const)?$"`). Do not claim completion unless all checklist items are present.

## Expected Result
All required `dev_*.txt` and `dev_*.txt.const` files for every device exist under `/opt/syzkaller/sys/linux/`, and `make descriptions` succeeds.
