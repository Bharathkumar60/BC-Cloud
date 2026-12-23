"""Write staging/<job>.json on the "staging" branch (status for the admin page), with retries.
Usage: staging_put.py <job> <json file>   or   staging_put.py <job> --status <status>  (keeps the other fields)
       staging_put.py <job> --get   (prints the file, or nothing)"""
import json, os, subprocess, sys, tempfile, time

job, arg = sys.argv[1], sys.argv[2]
def git(*a, cwd=None, check=True):
    return subprocess.run(["git", *a], cwd=cwd, check=check, capture_output=True, text=True)

repo = os.getcwd()
url = git("remote", "get-url", "origin").stdout.strip()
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
    if git("push", "-q", "origin", "HEAD:staging", cwd=d, check=False).returncode == 0:
        print("saved", job, data.get("status")); sys.exit(0)
    time.sleep(3 + attempt * 2)
sys.exit("could not save the status")
