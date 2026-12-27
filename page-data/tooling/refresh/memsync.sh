set -e
cd /tmp/mem2 2>/dev/null || { T=$(cat /home/sandbox/.vault/github-token-mersad-command-v2-6db2ac/password); git clone -q https://x-access-token:$T@github.com/elsayedabosama3/mirsad-news.git /tmp/mem2; cd /tmp/mem2; }
git checkout -q -- archive/scripts 2>/dev/null; git pull -q --rebase
python3 archive/scripts/ingest.py && python3 archive/scripts/link.py && python3 archive/scripts/verify.py
git add archive/memory
if git diff --cached --quiet; then echo nochange; else git -c user.name=mersad-memory -c user.email=memory@users.noreply.github.com commit -qm "Memory update [skip ci]" && git push -q origin HEAD:main && echo pushed; fi
