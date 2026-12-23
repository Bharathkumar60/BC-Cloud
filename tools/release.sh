#!/bin/bash
# usage: release.sh VERSION   (build already finished for HEAD)
set -e
V=$1
cd /home/user/bc-cloud
curl -sL -o /tmp/r.exe "https://github.com/Bharathkumar60/BC-Cloud/releases/download/app-v$V/BC.Cloud.exe"
ls -l /tmp/r.exe
H=$(sha256sum /tmp/r.exe | cut -d' ' -f1)
rm -rf /tmp/appdl && mkdir /tmp/appdl && cd /tmp/appdl && git init -q -b app-download && cp /tmp/r.exe BC.Cloud.exe
cp /tmp/r.exe "BC.Cloud-$V.exe"
# keep the two builds before this one at their own address: a PC holding an older update list still gets
# the exact file that list names (one fixed address that changes on every release breaks its SHA-256 check)
for P in $(git -C /home/user/bc-cloud log --format=%h -12 -- config/manifest-v2.json); do
  PV=$(git -C /home/user/bc-cloud show $P:config/manifest-v2.json | python3 -c "import json,sys;print(json.load(sys.stdin)['app']['version'])")
  [ "$PV" = "$V" ] && continue; [ -f "BC.Cloud-$PV.exe" ] && continue
  ls BC.Cloud-*.exe | wc -l | grep -q '^3$' && break
  curl -sfL -o "BC.Cloud-$PV.exe" "https://github.com/Bharathkumar60/BC-Cloud/releases/download/app-v$PV/BC.Cloud.exe" || rm -f "BC.Cloud-$PV.exe"
done
ls -l
printf "BC Cloud exe for in-app updates (served from raw.githubusercontent.com).\nBC.Cloud-<build>.exe = that build (the newest three are kept). BC.Cloud.exe = the newest.\n" > README.md
git add . && git -c user.name="BC Cloud" -c user.email="noreply@anthropic.com" commit -qm "BC Cloud $V download

Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_014jLuGWHM6bPPCCp4c9TfsP"
git push -q -f https://github.com/Bharathkumar60/BC-Cloud.git app-download:app-download 2>&1 | grep -v "^remote:\|negotiation\|acknowledg" || true
for try in 1 2 3 4 5 6 7 8; do             # GitHub sometimes needs a minute before it serves the new file
  sleep 8
  G=$(curl -sL "https://raw.githubusercontent.com/Bharathkumar60/BC-Cloud/app-download/BC.Cloud-$V.exe?x=$RANDOM" | sha256sum | cut -d' ' -f1)
  [ "$G" = "$H" ] && break
done
[ "$G" = "$H" ] || { echo "raw mismatch"; exit 1; }
cd /home/user/bc-cloud
python3 - "$V" "$H" <<'PY'
import json,sys
p='config/manifest-v2.json'; d=json.load(open(p))
import re
d['app'].update(display=re.search(r'DISPLAY_VERSION = "([^"]+)"',open('updater.py').read()).group(1), version=sys.argv[1], sha256=sys.argv[2], url='https://raw.githubusercontent.com/Bharathkumar60/BC-Cloud/app-download/BC.Cloud-%s.exe' % sys.argv[1])
import subprocess
n=subprocess.run(['gh','api','repos/Bharathkumar60/BC-Cloud/releases?per_page=100','--jq','[.[]|select(.tag_name|startswith("app-v"))]|length'],capture_output=True,text=True).stdout.strip()
if n.isdigit(): d.setdefault('about',{})['updates']=int(n)      # "Updates so far" on the About page
json.dump(d,open(p,'w'),indent=2,ensure_ascii=False); open(p,'a').write('\n')
PY
git commit -qam "Release BC Cloud $V

Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_014jLuGWHM6bPPCCp4c9TfsP"
git push -q https://github.com/Bharathkumar60/BC-Cloud.git HEAD:main HEAD:bc-cloud-v25
rm -f /mnt/project-files/bc-cloud-v25/BC\ Cloud\ [0-9]*.exe
D=$(grep -oP "DISPLAY_VERSION = \"\K[^\"]+" updater.py); cp /tmp/r.exe "/mnt/project-files/bc-cloud-v25/BC Cloud $D.exe"
echo "released $V $H"
