# Backlink forensics

`bis forensics investigate DOMAIN` (or the Forensics page, the admin API, or the `forensics` Docker Agent)
collects public evidence and runs 13 detectors (`backend/forensics/signals.py`). Each finding includes
**evidence**, **confidence**, **alternative explanations** and **limitations**. The validator removes any
finding that lacks one of these.

| Detector | Family | Evidence | Typical benign explanation |
|---|---|---|---|
| Sudden referring-domain growth (more than 100% in a month, at least 10 new) | growth | First-seen dates | Viral content, import of older links |
| Authority change without link growth | authority | Imported DA/DR/AS and RD snapshots | Vendor algorithm update |
| High authority with weak visibility | authority | Imported metric and traffic estimate | New site, non-search traffic |
| Shared hosting cluster (/24, CDN ranges excluded) | network | DNS | Shared hosting |
| Shared private nameservers | network | DNS (mainstream DNS hosts excluded) | Same agency |
| Repeated site template | network | HTML skeleton fingerprint | Popular theme |
| Possible repurposed expired domains | history | Wayback gaps, RDAP vs first archive | Offline period, registry reset |
| Referring domains redirect / redirect consolidation | redirects | Redirect chains | Rebrands, defensive domains |
| Excessive outbound links | link_farm | Outbound counts | Curated lists, directories |
| Unnatural anchor distribution | anchors | Anchor categories | Brand name is a keyword |
| Irrelevant niche links | relevance | Lexical relevance | Aggregators and news |
| Suspicious subdomain pattern | subdomains | Host names | Blog platforms |
| Interlinked referring domains (tiered structures) | tiered | Observed outlinks between referring domains | Niche sites citing each other |
| Shared backlink network across unrelated targets | network | Dataset-wide link targets | Large publishers |

**Assessment rule**
- `insufficient_evidence` when there are fewer than 5 referring domains and no metrics.
- `multiple_corroborating_indicators` only when at least 2 (configurable) **independent families** have
  medium or high confidence findings.
- `some_indicators_review_recommended` when there are indicators but no corroboration. The confidence is
  then always low.
- Otherwise `no_significant_indicators`.

The platform never labels a site malicious. These are indicators that support a human review.

**Network graph.** Solid edges are *verified*: directly observed in fetched HTML or Common Crawl, or via
DNS. Dashed edges are *inferred*, for example links known only from an imported vendor export. Flagged
nodes are red.

**Investigating a non-monitored domain.** Import its backlink export first
(`bis import backlinks FILE --vendor ahrefs --subject example.com`) and metric history
(`bis import metrics FILE --vendor ahrefs --domain example.com`). Then run `bis forensics investigate
example.com` (add `--redirect-candidate other.com` to test redirects into it). Investigations based on
Search Console data (`--include-private`) are exported only to private storage.
