# AEO Audit Toolkit

[繁體中文](README.zh-TW.md)

A local, dependency-free pre-release audit for answer-engine discoverability. Inspect the initial HTML output of a static or server-rendered website, catch missing important text, and check source metadata and crawler directives. The included tiny library site is fictional; no private website source or analytics are included.

## Quick start

Python 3.11+. No API key or installation needed.

```sh
python -m aeo_audit --root example --base-url https://example.org --expect "Books can be borrowed for 14 days."
python -m unittest discover -s tests -v
```

For your own site, build or export its **initial response HTML** (not a post-JavaScript DOM), with root robots.txt, llms.txt and sitemap.xml when available. Point the tool at that directory:

```sh
python -m aeo_audit --root dist --base-url https://example.org --expect "Your key product description" > audit-report.json
python -m aeo_audit --root dist --base-url https://example.org --page products/index.html --expect "Your second product"
```

The default recursively audits HTML; expected phrases apply to index.html unless --page selects a specific file. The URL is used only as site context and is never fetched. Reports are JSON, with exit code 1 for errors, 2 for usage errors, and 0 otherwise. Unknown observations and warnings are not fabricated as successes.

## Checks

- Static source text; excludes script, style, template, markup-hidden and aria-hidden content. Checks expected text in initial HTML, not image pixels or hydrated JavaScript.
- Title, language, headings, canonical link, description, image alt presence (empty alt may be intentional), meta robots.
- Parse JSON-LD and list declared types, including nested graphs. This is not schema validation or rich-result eligibility.
- Summarize sitemap XML and detect llms.txt Markdown heading; no recursive sitemap or link fetch. llms.txt is an optional proposal, not a guaranteed indexing mechanism.
- Evaluate common robots directives against each page path for search vs training tokens. Explicit missing/unreadable files or unsupported encoded paths yield unknown. Exact agent token + wildcard fallback, repeated groups, path wildcards, terminal anchor, longest literal match with Allow tie-break; intentionally not a full browser/provider-specific RFC implementation. No WAF, HTTP headers, redirects, robots caching, CSS rendering, or DNS checks.

## Interpret results correctly

Search crawl permission, training consent, actual crawling, citation and recommendations are separate. A disallowed training token is not an error by itself. An allowed search token is not evidence of indexing or recommendation. Google-Extended is separate from Google Search crawling. The report is a local engineering preflight, not an AEO score or a guarantee.

References (provider policies may change):
- [OpenAI crawler roles](https://developers.openai.com/api/docs/bots)
- [Anthropic crawler roles](https://support.claude.com/en/articles/8896518-does-anthropic-crawl-data-from-the-web-and-how-can-site-owners-block-the-crawler)
- [Perplexity crawlers](https://docs.perplexity.ai/docs/resources/perplexity-crawlers)
- [Google-Extended](https://developers.google.com/crawling/docs/google-extended)
- [Robots protocol](https://www.rfc-editor.org/rfc/rfc9309.html)
- [llms.txt proposal](https://llmstxt.org/)

## Privacy

No network requests or telemetry. Run only on directories you are authorized to audit. Avoid sharing reports containing confidential filenames or expected phrases. The tool does not change any website settings. MIT license.
