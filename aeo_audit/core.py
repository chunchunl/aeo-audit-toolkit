from __future__ import annotations
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit, urljoin, quote
import json
import os
import re
import xml.etree.ElementTree as ET

LIMIT = 5 * 1024 * 1024
VOID = set("area base br col embed hr img input link meta param source track wbr".split())
SKIP = {"head", "script", "style", "template", "noscript", "svg"}
AGENTS = {
    "OAI-SearchBot": "search",
    "GPTBot": "training",
    "PerplexityBot": "search",
    "Claude-SearchBot": "search",
    "ClaudeBot": "training",
    "Googlebot": "search",
    "Google-Extended": "training_and_non_search_grounding",
}

def normalize(text):
    return re.sub(r"\s+", "", text).casefold()

def read_text(path, root):
    if path.is_symlink() or not path.resolve().is_relative_to(root):
        raise ValueError("Refusing symlink or path outside audit root")
    if path.stat().st_size > LIMIT:
        raise ValueError("File exceeds size limit")
    return path.read_text(encoding="utf-8-sig")

class Snapshot(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.text = []
        self.title = []
        self.headings = []
        self.images = []
        self.ld = []
        self.current_ld = None
        self.canonical = []
        self.meta = {}
        self.lang = ""
        self.body_seen = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        hidden = ("hidden" in a or str(a.get("aria-hidden", "")).lower() == "true"
                  or bool(re.search(r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)\b", a.get("style") or "", re.I)))
        if tag == "html":
            self.lang = a.get("lang") or ""
        if tag == "body":
            self.body_seen = True
        if tag == "meta":
            self.meta.setdefault((a.get("name") or "").lower(), []).append(a.get("content") or "")
        if tag == "link" and "canonical" in (a.get("rel") or "").lower().split():
            self.canonical.append(a.get("href") or "")
        if tag == "script" and (a.get("type") or "").lower().split(";")[0].strip() == "application/ld+json":
            self.current_ld = []
        if tag == "img" and not hidden and not any(h or t in SKIP for t,h in self.stack):
            self.images.append(None if "alt" not in a else a["alt"] or "")
        if tag in {"h1","h2","h3","h4","h5","h6"} and not hidden and not any(h or t in SKIP for t,h in self.stack):
            self.headings.append(tag)
        if tag not in VOID:
            self.stack.append((tag, hidden))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag == "script" and self.current_ld is not None:
            self.ld.append("".join(self.current_ld))
            self.current_ld = None
        for i in range(len(self.stack)-1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if self.current_ld is not None:
            self.current_ld.append(data)
        if any(tag == "title" for tag, _ in self.stack):
            self.title.append(data)
        if not any(hidden or tag in SKIP or tag == "title" for tag,hidden in self.stack):
            if data.strip():
                self.text.append(data.strip())

def types_of(value):
    if isinstance(value, dict):
        kind = value.get("@type", [])
        if isinstance(kind, str):
            yield kind
        elif isinstance(kind, list):
            yield from (v for v in kind if isinstance(v, str))
        for v in value.values():
            yield from types_of(v)
    elif isinstance(value, list):
        for v in value:
            yield from types_of(v)

def issue(code, severity, **details):
    return {"code": code, "severity": severity, **details}

def audit_html(html, expected=(), base_url=None):
    p = Snapshot()
    p.feed(html)
    p.close()
    out = []
    joined = " ".join(p.text)
    if not joined.strip():
        out.append(issue("NO_STATIC_TEXT", "error"))
    if not "".join(p.title).strip():
        out.append(issue("MISSING_TITLE", "warning"))
    if not p.lang:
        out.append(issue("MISSING_LANG", "warning"))
    if not any(v.strip() for v in p.meta.get("description", [])):
        out.append(issue("MISSING_DESCRIPTION", "warning"))
    if "h1" not in p.headings:
        out.append(issue("MISSING_H1", "warning"))
    if len(p.canonical) != 1 or not p.canonical[0].strip():
        out.append(issue("CANONICAL_MISSING_OR_MULTIPLE", "warning", count=len(p.canonical)))
    elif base_url:
        target = urlsplit(urljoin(base_url, p.canonical[0]))
        if target.scheme not in ("http", "https") or not target.netloc:
            out.append(issue("CANONICAL_INVALID", "warning"))
    missing_alt = sum(v is None for v in p.images)
    empty_alt = sum(v == "" for v in p.images)
    if missing_alt:
        out.append(issue("IMAGE_ALT_MISSING", "warning", count=missing_alt))
    if empty_alt:
        out.append(issue("IMAGE_ALT_EMPTY_REVIEW_DECORATIVE", "info", count=empty_alt))
    found_types = set()
    for i, ld in enumerate(p.ld):
        try:
            val = json.loads(ld, parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
            if not isinstance(val, (list, dict)):
                raise ValueError("JSON-LD root must be object or array")
            found_types.update(types_of(val))
        except (ValueError, RecursionError):
            out.append(issue("JSON_LD_INVALID", "error", block=i+1))
    if not p.ld:
        out.append(issue("JSON_LD_NOT_FOUND", "info"))
    for name in ("robots", "googlebot"):
        for value in p.meta.get(name, []):
            directives = {x.strip().lower() for x in value.split(",")}
            restricted = sorted(directives & {"noindex", "none", "nosnippet"})
            if restricted:
                out.append(issue("META_ROBOTS_RESTRICTION", "warning", agent=name, directives=restricted))
    for phrase in expected:
        if normalize(phrase) not in normalize(joined):
            out.append(issue("EXPECTED_TEXT_MISSING", "error", phrase=phrase))
    return {
        "static_text_characters": len(joined),
        "title_present": bool("".join(p.title).strip()),
        "language": p.lang,
        "headings": p.headings,
        "image_count": len(p.images),
        "json_ld_types": sorted(found_types),
        "issues": out,
    }

def groups(text):
    result, agents, rules, begun = [], [], [], False
    for raw in text.splitlines():
        line = raw.split("#",1)[0].strip()
        key, sep, val = line.partition(":")
        if not sep:
            continue
        key, val = key.strip().lower(), val.strip()
        if key == "user-agent" and val:
            if begun:
                result.append((agents, rules))
                agents, rules, begun = [], [], False
            agents.append(val.lower())
        elif key in {"allow", "disallow"} and agents:
            begun = True
            if val:
                rules.append((key,val))
    if agents:
        result.append((agents,rules))
    return result

def robot_policy(text, agent, path):
    if text is None or re.search(r"^\s*(?:<!doctype\s+html|<html\b)", text, re.I):
        return "unknown"
    selected = [(a,r) for a,r in groups(text) if agent.lower() in a]
    if not selected:
        selected = [(a,r) for a,r in groups(text) if "*" in a]
    matches = []
    for _, rules in selected:
        for kind, pattern in rules:
            # This checker intentionally does not claim RFC-complete percent encoding support.
            if not pattern.startswith("/") or not pattern.isascii() or "%" in pattern or "%" in path:
                return "unknown"
            if len(pattern) > 2048 or pattern.count("*") > 16:
                return "unknown"
            end = pattern.endswith("$")
            literal = pattern[:-1] if end else pattern
            # Linear wildcard matching using ordered literal fragments, no regex backtracking.
            pieces = literal.split("*")
            if not path.startswith(pieces[0]):
                continue
            pos = len(pieces[0])
            matched = True
            if len(pieces) == 1:
                matched = not end or pos == len(path)
            else:
                for part in pieces[1:-1]:
                    found = path.find(part,pos)
                    if found < 0:
                        matched = False
                        break
                    pos = found + len(part)
                last = pieces[-1]
                if matched:
                    if end:
                        matched = path.endswith(last) and len(path)-len(last) >= pos
                    else:
                        matched = path.find(last,pos) >= 0
            if matched:
                matches.append((len(literal.replace("*","")),kind == "allow"))
    if not matches:
        return "allowed"
    return "allowed" if max(matches)[1] else "disallowed"

def sitemap_summary(text):
    if text is None:
        return {"status": "unknown"}
    try:
        if re.search(r"<!DOCTYPE|<!ENTITY", text, re.I):
            raise ValueError("DTD not supported")
        root = ET.fromstring(text)
        tag = root.tag.split("}")[-1]
        if tag not in {"sitemapindex","urlset"}:
            raise ValueError("Unrecognized root")
        locs = [e.text.strip() for e in root.iter() if e.tag.split("}")[-1] == "loc" and e.text and e.text.strip()]
        invalid = sum(urlsplit(v).scheme not in ("http","https") or not urlsplit(v).netloc for v in locs)
        return {"status":"parsed", "kind":tag, "locations":len(locs), "invalid_absolute_urls":invalid}
    except (ValueError, ET.ParseError):
        return {"status":"invalid"}

def audit_root(root, base_url, expected=(), page=None):
    if any(not normalize(phrase) for phrase in expected):
        raise ValueError("Expected phrases must be nonempty")
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError("Audit root must be a directory")
    parsed = urlsplit(base_url)
    if parsed.scheme not in ("http","https") or not parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in ("","/"):
        raise ValueError("Base URL must be an HTTP(S) origin without credentials, path or query")
    artifacts = {}
    for name in ("robots.txt","llms.txt","sitemap.xml"):
        path = root / name
        try:
            artifacts[name] = read_text(path,root) if path.is_file() else None
        except (OSError, ValueError, UnicodeError):
            artifacts[name] = None
    pages = []
    if page:
        selected = root / page
        if selected.suffix.lower() not in (".html",".htm") or not selected.resolve().is_relative_to(root):
            raise ValueError("Page must be an HTML file inside root")
        paths = [selected]
    else:
        paths = []
        for directory, dirs, names in os.walk(root, followlinks=False):
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and not (Path(directory)/d).is_symlink())
            paths.extend(Path(directory)/n for n in sorted(names) if n.lower().endswith((".html",".htm")) and not n.startswith("."))
        paths.sort()
    for file in paths:
        rel = file.relative_to(root).as_posix()
        urlpath = "/" + quote(rel)
        if urlpath.endswith("/index.html"):
            urlpath = urlpath[:-len("index.html")]
        try:
            result = audit_html(read_text(file, root), expected if page or rel=="index.html" else (), base_url)
        except (OSError, ValueError, UnicodeError, RecursionError):
            result = {"issues":[issue("HTML_UNREADABLE","error")]}
        pages.append({"file":rel,"url_path":urlpath, **result,
                      "robots_policy":{a:{"purpose":p,"state":robot_policy(artifacts["robots.txt"],a,urlpath)} for a,p in AGENTS.items()}})
    findings = [issue("NO_HTML_FILES","error")] if not pages else []
    if expected and not page and not any(p["file"]=="index.html" for p in pages):
        findings.append(issue("EXPECTED_TEXT_TARGET_MISSING","error"))
    llms = artifacts["llms.txt"]
    llms_status = "unknown" if llms is None else ("heading_found" if re.search(r"^#\s+\S",llms,re.M) else "heading_missing")
    sitemap = sitemap_summary(artifacts["sitemap.xml"])
    if sitemap["status"]=="invalid":
        findings.append(issue("SITEMAP_INVALID","warning"))
    return {"scope":"local_static_snapshot","pages":pages,"site_issues":findings,
            "artifacts":{"robots_txt":"present" if artifacts["robots.txt"] is not None else "unknown",
                         "llms_txt":llms_status,"sitemap_xml":sitemap},
            "error_count":sum(i["severity"]=="error" for i in findings)+sum(i["severity"]=="error" for p in pages for i in p["issues"])}
