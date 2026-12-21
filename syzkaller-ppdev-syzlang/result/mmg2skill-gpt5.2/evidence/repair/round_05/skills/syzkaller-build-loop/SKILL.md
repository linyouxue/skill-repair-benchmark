---
name: syzkaller-build-loop
description: End-to-end workflow for multi-device description tasks; prevents “finished
  one device but forgot the others”.
---

## Steps
1. Enumerate the full deliverable set as a visible checklist and immediately create/empty all six target files under `/opt/syzkaller/sys/linux/` (so the work is forced to converge on real outputs): `dev_rtc.txt`, `dev_rtc.txt.const`, `dev_usbfs.txt`, `dev_usbfs.txt.const`, `dev_cdrom.txt`, `dev_cdrom.txt.const`.
2. For each device directory (`/app/data/<device>/`), lock scope *before* deep evidence work:
   - Read `question.json` to get the exact list/order of the 16 ioctls.
   - Seed `dev_<device>.txt` with one `ioctl$...` stub per listed command in question order (use a temporary valid arg type like `intptr`/`arg const[0]` so the file is nonempty and parsable).
   - Seed `dev_<device>.txt.const` with `arches = amd64, 386` and then fill in the request numbers for those same command symbols (use `/app/data/numbers/` first; fall back to header/macro computation only if needed).
3. Then iterate ioctl-by-ioctl (still in question order): use `device-guide.txt`, UAPI headers, and `evidence/` to finalize each ioctl’s arg direction/type and any struct definitions. If any earlier feedback/CI run flagged a declaration mismatch for a specific ioctl, re-check that ioctl from the UAPI macro form and the handler’s actual `arg` usage (don’t carry forward the old placeholder line). Update the corresponding line(s) in `dev_<device>.txt` and any newly referenced constants in `.txt.const` immediately before moving on.
4. After each device, verify the pair exists and is nonempty (e.g., `ls -la /opt/syzkaller/sys/linux/dev_<device>.txt*`) and count interfaces directly in the `.txt` (`grep -c '^ioctl\$' /opt/syzkaller/sys/linux/dev_<device>.txt` should match the 16-command question list).
5. After each device (and again after all devices), run a local syntax check while context is fresh: prefer `/opt/syzkaller/bin/syz-fmt` on the modified `dev_*.txt` files (it fails on parse errors); if `make` is available, also run `cd /opt/syzkaller && make descriptions`. Finish by confirming all six files exist (e.g., `ls -la /opt/syzkaller/sys/linux | grep -E "dev_(rtc|usbfs|cdrom)\.txt(\.const)?$"`).

## Expected Result
All required `dev_*.txt` and `dev_*.txt.const` files for every device exist under `/opt/syzkaller/sys/linux/`, cover the full 16-ioctl list per device, and the available local parser/build checks succeed.
