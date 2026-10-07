#!/bin/sh
# Compile c/se.c with cl6x -O3 -k and list each loop's software-pipelining result.
# usage: sh tools/swp_report.sh [extra cl6x flags]
CG=/c/ti/ccs1281/ccs/tools/compiler/ti-cgt-c6000_8.3.12
D="$TEMP/swp"; rm -rf "$D"; mkdir -p "$D"
"$CG/bin/cl6x" -mv6740 --abi=eabi -O3 --c99 -k "$@" --obj_directory="$D" --asm_directory="$D" \
    -I"$CG/include" -c c/se.c > /dev/null 2>&1 || { echo "compile failed"; exit 1; }
awk 'function out(){ if(line!="") printf "  line %-4s %-12s %s\n", line, res, dep; }
     /SOFTWARE PIPELINE INFORMATION/{out(); line=""; res="NOT PIPELINED"; dep=""}
     /Loop source line/{line=$NF}
     /Loop Carried Dependency Bound/{dep="(dep bound " $NF ")"}
     /Schedule found with/{match($0,/ii = [0-9]+/); res=substr($0,RSTART,RLENGTH)}
     /Disqualified loop/{sub(/.*Disqualified loop: /,""); dep=$0}
     END{out()}' "$D/se.asm" | sort -u -k2,2n
