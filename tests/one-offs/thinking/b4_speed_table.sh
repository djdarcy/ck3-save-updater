#!/usr/bin/env bash
# The director's speed table (2026-11-23 15:0x, from djdarcy's question "Are we making sure we have kept all those
# speed improvements we implemented?"): `status` and `update` on the founding route, v0.6.60 (ac6f5b7, before the
# arc), 0.6.75 (2d1b26d) and B4's working tree, with per-rule times (-vv). One after another, so the timings do not
# share the machine. Old commits run through tests/one-offs/baseline_run.py, which refuses unless the export's own
# package is imported; B4 is the live tree, the code under test. Writes only under private/data/b4/speed/.
# Usage: bash tests/one-offs/thinking/b4_speed_table.sh
set -u
cd /c/code/ck3-save-migrator
A="C:/code/ck3-save-migrator/private/data/b4/speed"; mkdir -p "$A"
O="C:/code/ck3-save-migrator/private/data/originals/save games/Arch-Abbot_Beidh_of_Omni_Church_Council_987_10_27_husband_died.ck3"
R="C:/code/ck3-save-migrator/private/data/originals/reference-1.21/ref_1_21_987_10_27.ck3"
old() {  # label, commit, verb args...
  local label=$1 commit=$2; shift 2
  python -I tests/one-offs/baseline_run.py "$commit" --keep -- -vv "$@" > "$A/$label.log" 2> "$A/$label.timing"
  grep "^commit" "$A/$label.log" | tail -1
}
live() {  # label, verb args...
  local label=$1; shift
  local s=$(date +%s)
  python -I -c "import ck3_save_migrator as m; print('live imports', m.__file__)"
  python -I -m ck3_save_migrator -vv "$@" > "$A/$label.log" 2> "$A/$label.timing"
  echo "$label exit $? wall $(( $(date +%s) - s )) s"
}
live status_b4 status "$O" --reference "$R" --custom-faith-as faith
old status_v0660 ac6f5b7 status "$O" --reference "$R" --custom-faith-as faith
old update_v0660 ac6f5b7 update "$O" --reference "$R" --custom-faith-as faith --auto all --force -o "$A/update_v0660.ck3" --report "$A/update_v0660.report.json"
old update_v0675 2d1b26d update "$O" --reference "$R" --custom-faith-as faith --auto all --force -o "$A/update_v0675.ck3" --report "$A/update_v0675.report.json"
live update_b4 update "$O" --reference "$R" --custom-faith-as faith --auto all --force -o "$A/update_b4.ck3" --report "$A/update_b4.report.json"
python -I -c "
import hashlib
for f in ('update_v0660','update_v0675','update_b4'):
    print(f, hashlib.sha256(open('private/data/b4/speed/'+f+'.ck3','rb').read()).hexdigest()[:16])"
