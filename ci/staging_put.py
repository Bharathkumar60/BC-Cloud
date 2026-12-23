"""Write staging/<job>.json on the "staging" branch (status for the admin page), with retries.
Usage: staging_put.py <job> <json file>   or   staging_put.py <job> --status <status>  (keeps the other fields)
       staging_put.py <job> --get   (prints the file, or nothing)"""
import json, os, subprocess, sys, tempfile, time

job, arg = sys.argv[1], sys.argv[2]
AUTH = []
def git(*a, cwd=None, check=True):
    r = subprocess.run(["git", *AUTH, *a], cwd=cwd, check=False, capture_output=True, text=True)
    if r.returncode and check:
        sys.exit(f"git {a[0]} failed: {r.stderr.strip()[:300]}")
    return r

url = git("remote", "get-url", "origin").stdout.strip()
# actions/checkout keeps its token in this repository's config only; the fresh clones below need it too.
hdr = git("config", "--get", "http.https://github.com/.extraheader", check=False).stdout.strip()
if hdr:
    AUTH = ["-c", "http.https://github.com/.extraheader=" + hdr]
for attempt in range(6):
    d = tempfile.mkdtemp()
    r = git("clone", "-q", "--depth", "1", "--branch", "staging", url, d, check=False)
    if r.returncode != 0:
        git("init", "-q", d); git("checkout", "-q", "--orphan", "staging", cwd=d); git("remote", "add", "origin", url, cwd=d)
    path = os.path.join(d, "staging", f"{job}.json")
    if arg == "--get":
        print(open(path).read() if os.path.exists(path) else ""); sys.exit(0)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if arg == "--status":
        cur = json.load(open(path)) if os.path.exists(path) else {"job": job}
        cur["status"] = sys.argv[3]
        if len(sys.argv) > 4:
            cur["note"] = sys.argv[4]
        data = cur
    else:
        data = json.load(open(arg))
    json.dump(data, open(path, "w"), indent=1, ensure_ascii=False)
    git("config", "user.name", "BC Cloud admin upload", cwd=d); git("config", "user.email", "actions@users.noreply.github.com", cwd=d)
    git("add", "-A", cwd=d)
    git("commit", "-qm", f"upload {job}: {data.get('status')}", cwd=d, check=False)
    p = git("push", "-q", "origin", "HEAD:staging", cwd=d, check=False)
    if p.returncode == 0:
        print("saved", job, data.get("status")); sys.exit(0)
    print("push failed:", p.stderr.strip()[:300])
    time.sleep(3 + attempt * 2)
sys.exit("could not save the status")
