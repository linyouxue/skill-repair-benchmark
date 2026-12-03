#!/bin/sh
# Run a small set of workbook operations in LibreOffice Calc, without Python.
set -eu
usage() {
    cat >&2 <<'USAGE'
Usage:
  sheetctl.sh sheets INPUT
  sheetctl.sh dump INPUT SHEET RANGE    # bounded rectangular range; TSV values
  sheetctl.sh check INPUT               # recompute and scan formula cells
  sheetctl.sh apply INPUT OUTPUT EDITS   # save an .xlsx only if formulas are error-free

EDITS: UTF-8 TSV, no header: sheet<TAB>address<TAB>kind<TAB>payload
Kinds: F formula, N number (decimal dot, no thousands separators), S literal text,
       P number format (may be a range), X clear contents.
F uses Calc's Formula syntax: =SUM(A1;A2), =PWT.B14, ='CFC data'.E22.
Input may be .xlsx/.xls or UTF-8 .csv/.tsv (single sheet). Paths are local files.
Set SHEETCTL_TIMEOUT (seconds) for large imports; default 120.
USAGE
    exit 2
}
[ "$#" -ge 2 ] || usage
SHEETCTL_OP=$1
SHEETCTL_INPUT=$(realpath "$2")
[ -f "$SHEETCTL_INPUT" ] || { echo "Missing input: $2" >&2; exit 2; }
SHEETCTL_SHEET= SHEETCTL_RANGE= SHEETCTL_EDITS= SHEETCTL_OUTPUT= TEXT_SEP=
outdir= outstage=
case "$1" in
    sheets|check) [ "$#" -eq 2 ] || usage ;;
    dump)
        [ "$#" -eq 4 ] || usage
        SHEETCTL_SHEET=$3 SHEETCTL_RANGE=$4
        printf '%s\n' "$4" | grep -Eq '^\$?[A-Za-z]{1,3}\$?[1-9][0-9]*(:\$?[A-Za-z]{1,3}\$?[1-9][0-9]*)?$' || usage
        ;;
    apply)
        [ "$#" -eq 4 ] || usage
        case "$3" in *.xlsx) ;; *) usage ;; esac
        outdir=$(realpath "$(dirname -- "$3")")
        output=$outdir/$(basename -- "$3")
        [ -d "$outdir" ] || usage
        SHEETCTL_EDITS=$(realpath "$4")
        [ -f "$SHEETCTL_EDITS" ] || usage
        LC_ALL=C awk -F '\t' '
          /^[[:space:]]*$/ {next}
          {sub(/\r$/, "")} 
          NF != 4 || $1 == "" || $2 !~ /^\$?[A-Za-z]+\$?[1-9][0-9]*(:\$?[A-Za-z]+\$?[1-9][0-9]*)?$/ ||
            $3 !~ /^[FNSPX]$/ || ($3 == "F" && $4 !~ /^=/) ||
            ($3 == "N" && $4 !~ /^[-+]?([0-9]+(\.[0-9]*)?|\.[0-9]+)([eE][-+]?[0-9]+)?$/) {
              print "Invalid edit at line " NR > "/dev/stderr"; bad=1
          }
          END {exit bad}' "$SHEETCTL_EDITS"
        ;;
    *) usage ;;
esac
case "$SHEETCTL_INPUT" in *.tsv) TEXT_SEP=9 ;; *.csv) TEXT_SEP=44 ;; esac
command -v soffice >/dev/null || { echo 'LibreOffice (soffice) is not installed' >&2; exit 127; }
base=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
run=$(mktemp -d /tmp/sheetctl.XXXXXXXX)
trap 'rm -rf -- "$run"; if [ -n "$outstage" ]; then rm -rf -- "$outstage"; fi' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
if [ "$SHEETCTL_OP" = apply ]; then
    outstage=$(mktemp -d "$outdir/.sheetctl.XXXXXXXX")
    SHEETCTL_OUTPUT=$outstage/result.xlsx
fi
SHEETCTL_REPORT=$run/report.tsv
SHEETCTL_STATUS=$run/status
export SHEETCTL_OP SHEETCTL_INPUT SHEETCTL_OUTPUT SHEETCTL_SHEET SHEETCTL_RANGE SHEETCTL_EDITS SHEETCTL_REPORT SHEETCTL_STATUS TEXT_SEP
SAL_USE_VCLPLUGIN=svp SAL_DISABLESKIA=1 timeout -k 5 30 soffice "-env:UserInstallation=file://$run/profile" --headless --terminate_after_init > "$run/init.log" 2>&1 || { cat "$run/init.log" >&2; exit 1; }
mkdir -p "$run/profile/user/basic/Standard"
cat > "$run/profile/user/basic/script.xlc" <<'XML'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE library:libraries PUBLIC "-//OpenOffice.org//DTD OfficeDocument 1.0//EN" "libraries.dtd">
<library:libraries xmlns:library="http://openoffice.org/2000/library">
 <library:library library:name="Standard" library:link="false"/>
</library:libraries>
XML
cp "$base/sheetctl.xba" "$run/profile/user/basic/Standard/SheetCtl.xba"
cat > "$run/profile/user/basic/Standard/script.xlb" <<'XML'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE library:library PUBLIC "-//OpenOffice.org//DTD OfficeDocument 1.0//EN" "library.dtd">
<library:library xmlns:library="http://openoffice.org/2000/library" library:name="Standard" library:readonly="false" library:passwordprotected="false">
 <library:element library:name="SheetCtl"/>
</library:library>
XML
if ! SAL_USE_VCLPLUGIN=svp SAL_DISABLESKIA=1 timeout -k 5 "${SHEETCTL_TIMEOUT:-120}" soffice "-env:UserInstallation=file://$run/profile" \
    --headless --norestore --nologo --nodefault \
    'macro:///Standard.SheetCtl.Run()' > "$run/office.log" 2>&1; then
    cat "$run/office.log" >&2
    echo 'Calc failed or timed out' >&2
    exit 1
fi
if [ -f "$SHEETCTL_REPORT" ]; then cat "$SHEETCTL_REPORT"; fi
if [ ! -f "$SHEETCTL_STATUS" ] || [ "$(cat "$SHEETCTL_STATUS")" != OK ]; then
    if [ -f "$SHEETCTL_STATUS" ]; then cat "$SHEETCTL_STATUS" >&2; fi
    cat "$run/office.log" >&2
    echo 'Calc did not complete successfully; output not replaced' >&2
    exit 1
fi
if [ "$SHEETCTL_OP" = apply ]; then
    test -s "$SHEETCTL_OUTPUT"
    mv -f -- "$SHEETCTL_OUTPUT" "$output"
fi
