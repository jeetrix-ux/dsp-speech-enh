#!/bin/sh
# Headless CCS check: import a projectspec into a throwaway workspace and build the given configs.
# usage: sh tools/ccs_build.sh ccs/se_offline/se_offline.projectspec se_offline Debug Literal
SPEC=$1; NAME=$2; shift 2
E=/c/ti/ccs1281/ccs/eclipse/eclipsec.exe
WS="$(cygpath -w "$TEMP")\se_ws_check"
rm -rf "$TEMP/se_ws_check"
timeout 600 "$E" -noSplash -data "$WS" -application com.ti.ccstudio.apps.projectImport \
    -ccs.location "$(cygpath -w "$PWD/$SPEC")" -ccs.overwrite > /dev/null 2>&1
for cfg in "$@"; do
    echo "== $NAME / $cfg"
    timeout 600 "$E" -noSplash -data "$WS" -application com.ti.ccstudio.apps.projectBuild \
        -ccs.projects "$NAME" -ccs.configuration "$cfg" 2>&1 \
        | grep -E 'error #|warning #|Finished building target|projects have errors' | sort -u
    MAP="$TEMP/se_ws_check/$NAME/$cfg/$NAME.map"
    [ -f "$MAP" ] && grep -E '^  DSPL2RAM|^  SHRAM' "$MAP"
done
