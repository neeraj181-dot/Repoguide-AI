"""RepoGuide AI: deterministic, read-only repository explorer."""
import argparse
import base64
import json
import re
import time
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlsplit, parse_qs
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parent
API = "https://api.github.com"
NAME = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
SHA = re.compile(r"^[a-f0-9]{40}$")
MAX_BYTES = 8_000_000
class GuideError(Exception):
    pass

def parse_repo(text):
    if not isinstance(text, str) or len(text) > 300:
        raise GuideError("Enter a public GitHub repository URL or owner/repository.")
    text = text.strip()
    if "://" not in text:
        text = "https://github.com/" + text
    parts = urlsplit(text)
    if parts.scheme != "https" or parts.netloc.lower() != "github.com" or parts.query or parts.fragment:
        raise GuideError("Use a plain https://github.com/owner/repository URL.")
    names = parts.path.strip("/").split("/")
    if len(names) != 2:
        raise GuideError("Use the repository homepage, not a file or branch URL.")
    owner, repo = names
    if repo.endswith(".git"):
        repo = repo[:-4]
    if not all(NAME.fullmatch(n) and n not in (".", "..") for n in (owner, repo)):
        raise GuideError("Invalid repository name.")
    return owner, repo

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

@lru_cache(maxsize=64)
def _fetch(path, time_bucket):
    request = Request(API + path, headers={"Accept":"application/vnd.github+json","User-Agent":"RepoGuide-local/1.0","X-GitHub-Api-Version":"2022-11-28"})
    try:
        with build_opener(NoRedirect()).open(request, timeout=15) as response:
            raw = response.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise GuideError("GitHub returned too much data for this request.")
            return json.loads(raw)
    except HTTPError as err:
        if err.code in (403,429):
            raise GuideError("GitHub blocked or rate-limited this request. Wait and try again.") from None
        if err.code == 404:
            raise GuideError("Repository or requested resource not found (private repositories are not supported).") from None
        raise GuideError("GitHub returned HTTP " + str(err.code) + ".") from None
    except (URLError, TimeoutError, OSError, ValueError):
        raise GuideError("Could not read GitHub. Check the connection and try again.") from None

def fetch(path):
    return _fetch(path, int(time.time() // 300))

def blob_link(base, sha, path):
    return base + "/blob/" + sha + "/" + quote(path, safe="/")

def setup_sections(markdown, link):
    """Return exact documentation excerpts. Never infer installation commands."""
    headings = []
    fenced = False
    lines = markdown.splitlines()
    seen = {}
    for i, line in enumerate(lines):
        if line.lstrip().startswith((chr(96)*3, "~~~")):
            fenced = not fenced
        if fenced:
            continue
        hit = re.match(r"^(#{1,6})\s+(.+?)\s*#*\s*$", line)
        if hit:
            title = hit.group(2)
            slug = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
            count = seen.get(slug, 0)
            seen[slug] = count + 1
            headings.append((i, len(hit.group(1)), title, slug + ("-" + str(count) if count else "")))
    result = []
    for n, (start, level, title, slug) in enumerate(headings):
        if not re.search(r"\b(setup|install(?:ation|ing)?|getting started|quick ?start|run(?:ning)? locally|local development|prerequisites)\b", title, re.I):
            continue
        end = next((pos for pos, lev, _, _ in headings[n+1:] if lev <= level), len(lines))
        excerpt = "\n".join(lines[start+1:end]).strip()
        if excerpt:
            result.append({"title":title, "text":excerpt[:5000], "truncated":len(excerpt)>5000, "url":link + "#" + quote(slug)})
        if len(result) >= 4:
            break
    return result

def beginner_issues(items, base):
    out = []
    for item in items:
        if "pull_request" in item or item.get("state") != "open":
            continue
        labels = [label.get("name","") for label in item.get("labels",[]) if isinstance(label,dict)]
        if not any(label.lower() in ("good first issue","good-first-issue","beginner","first-timers-only","help wanted") for label in labels):
            continue
        number = item.get("number")
        if not isinstance(number, int) or number < 1:
            continue
        out.append({"title":item.get("title",""),"number":number,"labels":labels,"url":base+"/issues/"+str(number)})
    return out[:20]

def inspect_repo(text, get=fetch, revision=None):
    owner, repo = parse_repo(text)
    api = "/repos/" + owner + "/" + repo
    base = "https://github.com/" + owner + "/" + repo
    metadata = get(api)
    if metadata.get("private"):
        raise GuideError("Only public repositories are supported.")
    branch = metadata.get("default_branch")
    if not isinstance(branch,str) or not branch:
        raise GuideError("Repository has no default branch.")
    commit = get(api + "/commits/" + quote(revision or branch, safe=""))
    sha = commit.get("sha","")
    if not SHA.fullmatch(sha):
        raise GuideError("Could not resolve a commit.")
    tree = get(api + "/git/trees/" + sha + "?recursive=1")
    paths = [entry["path"] for entry in tree.get("tree",[]) if entry.get("type")=="blob" and isinstance(entry.get("path"),str)]
    partial = bool(tree.get("truncated")) or len(paths)>10000
    paths = sorted(paths)[:10000]
    docs = [p for p in paths if "/" not in p and re.match(r"^(readme|getting.started|install|setup|contributing|.*-local)(\..*)?$",p,re.I)]
    docs.sort(key=lambda p: (not p.lower().startswith("readme"),p.lower()))
    setup, warnings = [], []
    for p in docs[:3]:
        link = blob_link(base,sha,p)
        try:
            data = get(api + "/contents/" + quote(p,safe="/") + "?ref=" + sha)
            if data.get("encoding") != "base64" or data.get("size",0)>200000:
                warnings.append("Skipped large or unsupported documentation: " + p)
                continue
            markdown = base64.b64decode(data["content"]).decode("utf-8",errors="replace")
            setup.extend(setup_sections(markdown,link))
        except (GuideError,KeyError,ValueError):
            warnings.append("Could not read documentation: " + p)
    issues = []
    issue_error = None
    try:
        # GitHub labels are OR-searched here via separate requests, so a labeled issue
        # need not be among the first 100 generic open issues.
        for label in ("good first issue","help wanted"):
            issues.extend(beginner_issues(get(api+"/issues?state=open&per_page=50&labels="+quote(label)),base))
        issues = list({i["number"]:i for i in issues}.values())[:20]
    except GuideError as e:
        issue_error = str(e)
    return {"name":owner+"/"+repo,"url":base,"description":metadata.get("description") or "",
            "language":metadata.get("language") or "Not specified","stars":metadata.get("stargazers_count",0),
            "forks":metadata.get("forks_count",0),"license":(metadata.get("license") or {}).get("spdx_id","Not specified"),
            "branch":branch,"sha":sha,"paths":paths,"partial":partial,"docs":[{"path":p,"url":blob_link(base,sha,p)} for p in docs[:10]],
            "setup":setup[:8],"issues":issues,"issue_error":issue_error,"warnings":warnings}

class Handler(BaseHTTPRequestHandler):
    def reply(self, body, kind, status=200):
        self.send_response(status)
        self.send_header("Content-Type",kind)
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(body)
    def send_json(self, data, status=200):
        self.reply(json.dumps(data, ensure_ascii=False).encode("utf-8"),"application/json; charset=utf-8",status)
    def do_GET(self):
        # Only accept loopback Host headers; prevent DNS rebinding to local service.
        if self.headers.get("Host","") not in (f"127.0.0.1:{self.server.server_port}",f"localhost:{self.server.server_port}"):
            return self.send_json({"error":"Invalid host."},403)
        url = urlsplit(self.path)
        if url.path == "/":
            return self.reply((ROOT/"guide.html").read_bytes(),"text/html; charset=utf-8")
        if url.path != "/api/inspect":
            return self.send_json({"error":"Not found."},404)
        try:
            return self.send_json(inspect_repo(parse_qs(url.query).get("repo",[""])[0]))
        except GuideError as e:
            return self.send_json({"error":str(e)},400)
        except (KeyError, TypeError, ValueError):
            return self.send_json({"error":"GitHub response could not be understood."},502)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port",type=int,default=8765)
    args=parser.parse_args()
    server=ThreadingHTTPServer(("127.0.0.1",args.port),Handler)
    print(f"RepoGuide running at http://127.0.0.1:{server.server_port}/ (Ctrl+C to stop)",flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

if __name__=="__main__":
    main()
