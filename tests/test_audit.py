import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from aeo_audit.core import audit_html, audit_root, robot_policy, sitemap_summary

class HTMLTests(unittest.TestCase):
    def test_script_and_hidden_text_not_visible(self):
        r=audit_html('<html><body><script>Secret phrase</script><p hidden>Hidden phrase</p><p style="display:none">Masked phrase</p><p>Real <b>phrase</b></p></body></html>',["Real phrase","Secret phrase","Hidden phrase","Masked phrase"])
        self.assertEqual([i["phrase"] for i in r["issues"] if i["code"]=="EXPECTED_TEXT_MISSING"],["Secret phrase","Hidden phrase","Masked phrase"])
    def test_alt(self):
        r=audit_html('<html><body><img src="a"><img alt=""><img alt="a book"></body></html>')
        self.assertEqual(r["image_count"],3)
        self.assertIn("IMAGE_ALT_MISSING",[i["code"] for i in r["issues"]])
        self.assertIn("IMAGE_ALT_EMPTY_REVIEW_DECORATIVE",[i["code"] for i in r["issues"]])
    def test_jsonld(self):
        r=audit_html('<script type="application/ld+json">{"@graph":[{"@type":"Person"},{"@type":["SoftwareApplication","Product"]}]}</script><p>ok</p>')
        self.assertEqual(r["json_ld_types"],["Person","Product","SoftwareApplication"])
    def test_invalid_jsonld(self):
        r=audit_html('<script type="application/ld+json">{bad}</script><p>ok</p>')
        self.assertIn("JSON_LD_INVALID",[i["code"] for i in r["issues"]])
    def test_noindex(self):
        r=audit_html('<meta name="robots" content="noindex, nosnippet"><p>Hello</p>')
        self.assertIn("META_ROBOTS_RESTRICTION",[i["code"] for i in r["issues"]])
    def test_title_not_body(self):
        r=audit_html('<title>Only title</title><script>Only JS</script>')
        self.assertIn("NO_STATIC_TEXT",[i["code"] for i in r["issues"]])

class RobotsTests(unittest.TestCase):
    def test_specific_group(self):
        text="User-agent: *\nDisallow: /\nUser-agent: OAI-SearchBot\nAllow: /"
        self.assertEqual(robot_policy(text,"OAI-SearchBot","/"),"allowed")
        self.assertEqual(robot_policy(text,"GPTBot","/"),"disallowed")
    def test_longest_and_tie(self):
        text="User-agent: *\nDisallow: /x\nAllow: /x/y\nDisallow: /x/y"
        self.assertEqual(robot_policy(text,"GPTBot","/x/y"),"allowed")
        self.assertEqual(robot_policy(text,"GPTBot","/x/z"),"disallowed")
    def test_wildcard_end(self):
        text="User-agent: *\nDisallow: /*.pdf$"
        self.assertEqual(robot_policy(text,"Googlebot","/a/b.pdf"),"disallowed")
        self.assertEqual(robot_policy(text,"Googlebot","/a.pdf.html"),"allowed")
    def test_merge(self):
        text="User-agent: Googlebot\nDisallow: /a\nUser-agent: Googlebot\nDisallow: /b"
        self.assertEqual(robot_policy(text,"googlebot","/b"),"disallowed")
    def test_unknown_and_empty(self):
        self.assertEqual(robot_policy(None,"GPTBot","/"),"unknown")
        self.assertEqual(robot_policy("<!doctype html><html>404</html>","GPTBot","/"),"unknown")
        self.assertEqual(robot_policy("User-agent: *\nDisallow: /%2f","GPTBot","/"),"unknown")
        self.assertEqual(robot_policy("User-agent: *\nDisallow:","GPTBot","/"),"allowed")

class RootTests(unittest.TestCase):
    def test_fixture(self):
        r=audit_root("example","https://example.org",["Books can be borrowed for 14 days."])
        self.assertEqual(r["error_count"],0)
        self.assertEqual(r["pages"][0]["robots_policy"]["GPTBot"]["state"],"disallowed")
        self.assertEqual(r["pages"][0]["robots_policy"]["OAI-SearchBot"]["state"],"allowed")
        self.assertEqual(r["artifacts"]["sitemap_xml"]["locations"],1)
    def test_index_expected_applies_only_home(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/"index.html").write_text("<p>hello</p>",encoding="utf8")
            (p/"other.html").write_text("<p>bye</p>",encoding="utf8")
            self.assertEqual(audit_root(p,"https://example.org",["hello"])["error_count"],0)
    def test_scope(self):
        with self.assertRaises(ValueError):
            audit_root("example","https://example.org",page="../README.md")
    def test_sitemap_bad(self):
        self.assertEqual(sitemap_summary("<html/>")["status"],"invalid")
        self.assertEqual(sitemap_summary("<!DOCTYPE x><urlset/>")["status"],"invalid")
    def test_cli(self):
        args=[sys.executable,"-m","aeo_audit","--root","example","--base-url","https://example.org","--expect"]
        good=subprocess.run(args+["Harbor Library"],capture_output=True,text=True)
        self.assertEqual(good.returncode,0)
        self.assertEqual(json.loads(good.stdout)["error_count"],0)
        bad=subprocess.run(args+["Not existing text"],capture_output=True,text=True)
        self.assertEqual(bad.returncode,1)
