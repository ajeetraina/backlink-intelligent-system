#!/usr/bin/env node
// Generates a small, deterministic DEMO fixture matching docs/data-contract.ts.
// Output: tests/fixtures/data/{demo,live}/*.json  (live = empty dataset, to test empty states)
// Usage: node scripts/make-fixture.mjs [--to-public]   (also copies into public/data when absent)
import { cpSync, existsSync, mkdirSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const out = join(root, "tests", "fixtures", "data");

let seed = 42;
const rnd = () => ((seed = (seed * 1103515245 + 12345) % 2 ** 31) / 2 ** 31);
const pick = (a) => a[Math.floor(rnd() * a.length)];
const iso = (d) => d.toISOString();
const day = (offset) => {
  const d = new Date(Date.UTC(2026, 11, 19));
  d.setUTCDate(d.getUTCDate() + offset);
  return d;
};
const ymd = (offset) => iso(day(offset)).slice(0, 10);

const sites = [
  { id: "healthanswerhub", domain: "healthanswerhub.com", name: "HealthAnswerHub", category: "Health information",
    competitors: ["healthline.com", "webmd.com", "medicalnewstoday.com"], keywords: ["symptoms", "health answers"] },
  { id: "indiahealthinfo", domain: "indiahealthinfo.com", name: "IndiaHealthInfo", category: "Medical travel",
    competitors: ["medicaltourism.com", "placidway.com"], keywords: ["medical tourism india"] },
  { id: "wayhours", domain: "wayhours.com", name: "WayHours", category: "Travel discovery",
    competitors: ["atlasobscura.com", "lonelyplanet.com"], keywords: ["opening hours", "travel guide"] },
  { id: "collabnix", domain: "collabnix.com", name: "Collabnix", category: "Developer education",
    competitors: ["kodekloud.com", "devopscube.com", "thenewstack.io"], keywords: ["docker", "kubernetes"] },
];

const rels = ["follow", "follow", "follow", "nofollow", "ugc", "sponsored"];
const statuses = ["active", "active", "active", "active", "potentially_lost", "lost", "unverified"];
const classes = ["high", "moderate", "moderate", "low", "suspicious", "insufficient_evidence"];
const srcDomains = ["example-blog.org", "devnotes.example", "travelers-forum.example", "uni-library.example.edu",
  "health-portal.example", "cloudnative.example.io", "linkfarm-01.example", "linkfarm-02.example", "news.example.com",
  "opensource-docs.example.dev", "community.example.net", "directory.example.org"];

const backlinks = [];
let n = 0;
for (const s of sites) {
  for (let i = 0; i < 30; i++) {
    const src = pick(srcDomains);
    const cls = src.startsWith("linkfarm") ? "suspicious" : pick(classes);
    const score = cls === "insufficient_evidence" ? null : cls === "high" ? 80 + Math.floor(rnd() * 20)
      : cls === "moderate" ? 55 + Math.floor(rnd() * 20) : cls === "low" ? 25 + Math.floor(rnd() * 20) : 5 + Math.floor(rnd() * 20);
    const rel = pick(rels);
    backlinks.push({
      id: `bl-${++n}`, website_id: s.id, source_domain: src,
      source_url: `https://${src}/post-${i}`, target_url: `https://${s.domain}/${pick(["", "guide/", "tools/", "about/"])}`,
      anchor: pick([s.name, "click here", s.keywords[0], `https://${s.domain}`, ""]), rel, rel_raw: rel === "follow" ? "" : rel,
      first_seen: ymd(-Math.floor(rnd() * 120)), last_seen: ymd(-Math.floor(rnd() * 5)),
      last_verified: rnd() > 0.2 ? iso(day(-1)) : null, status: pick(statuses),
      quality_score: score, quality_class: cls,
      quality_reasons: cls === "suspicious" ? ["Source shares template fingerprint with 4 other referring domains", "Over 200 outbound links on page"]
        : ["Topically related source", "Editorial in-content placement"],
      evidence_source: pick(["gsc_import", "common_crawl", "html"]), provenance: pick(["observed", "imported"]), is_demo: true,
    });
  }
}

const count = (arr, f) => arr.filter(f).length;
const websites = sites.map((s, idx) => {
  const bl = backlinks.filter((b) => b.website_id === s.id);
  const dist = Object.fromEntries(["high", "moderate", "low", "suspicious", "insufficient_evidence"].map((c) => [c, count(bl, (b) => b.quality_class === c)]));
  const comp = (score, w, observed, note) => ({ score, weight: w, observed, note });
  return {
    ...s, description: `${s.name} (demo)`,
    stats: {
      backlinks: bl.length, referring_domains: new Set(bl.map((b) => b.source_domain)).size,
      new_7d: 3 + idx, lost_7d: idx, potentially_lost: count(bl, (b) => b.status === "potentially_lost"),
      follow: count(bl, (b) => b.rel === "follow"), nofollow: count(bl, (b) => b.rel === "nofollow"),
      sponsored: count(bl, (b) => b.rel === "sponsored"), ugc: count(bl, (b) => b.rel === "ugc"),
    },
    bis: {
      score: 48 + idx * 6, confidence: 62 - idx * 5,
      components: {
        topical_relevance: comp(61, 0.25, true, "Keyword/category overlap of source pages"),
        editorial_quality: comp(55, 0.25, true, "In-content, editorial placements"),
        domain_diversity: comp(70, 0.15, true, "Unique referring domains vs links"),
        placement_attributes: comp(52, 0.15, true, "Follow ratio and placement"),
        domain_history: comp(null, 0.1, false, "RDAP/Wayback not yet collected"),
        link_stability: comp(66, 0.1, true, "Share of links verified over time"),
      },
      label: "Backlink Intelligence Score (internal, not Moz DA / Ahrefs DR / Google)",
    },
    authority: {
      moz_da: idx === 3 ? { value: 41, as_of: ymd(-10), source: "Moz CSV import (demo)", provenance: "imported" } : null,
      ahrefs_dr: idx === 3 ? { value: 52, as_of: ymd(-12), source: "Ahrefs CSV import (demo)", provenance: "imported" } : null,
      semrush_as: null,
    },
    quality_distribution: dist, suspicious_indicators: dist.suspicious,
    freshness: { last_discovery: iso(day(-1)), last_verification: iso(day(-1)), stale: idx === 2 },
    is_demo: true,
  };
});

const referring = [];
for (const s of sites) {
  const bl = backlinks.filter((b) => b.website_id === s.id);
  for (const d of new Set(bl.map((b) => b.source_domain))) {
    const items = bl.filter((b) => b.source_domain === d);
    const scored = items.filter((b) => b.quality_score != null);
    referring.push({
      website_id: s.id, domain: d, backlinks: items.length, follow: count(items, (b) => b.rel === "follow"),
      first_seen: items.map((b) => b.first_seen).sort()[0], last_seen: items.map((b) => b.last_seen).sort().at(-1),
      avg_quality: scored.length ? Math.round(scored.reduce((a, b) => a + b.quality_score, 0) / scored.length) : null,
      registered: d.startsWith("linkfarm") ? "2025-11-02" : "2012-04-11", first_archived: d.startsWith("linkfarm") ? "2014-01-05" : "2012-06-01",
      topical_relevance: Math.floor(rnd() * 100), is_demo: true,
    });
  }
}

const history = Object.fromEntries(sites.map((s, idx) => [s.id, Array.from({ length: 30 }, (_, i) => ({
  date: ymd(i - 29), backlinks: 10 + i + idx * 3, referring_domains: 5 + Math.floor(i / 3) + idx,
  new: i % 4 === 0 ? 2 : 1, lost: i % 7 === 0 ? 1 : 0, bis: 40 + Math.floor(i / 3) + idx * 5,
}))]));

const authority = {
  snapshots: [
    ...[0, 30, 60, 90].map((o, i) => ({ domain: "collabnix.com", website_id: "collabnix", metric: "moz_da", value: 38 + i, as_of: ymd(o - 90), source: "Moz CSV import (demo)", provenance: "imported", is_demo: true })),
    ...[0, 30, 60, 90].map((o, i) => ({ domain: "collabnix.com", website_id: "collabnix", metric: "ahrefs_dr", value: 49 + i, as_of: ymd(o - 92), source: "Ahrefs CSV import (demo)", provenance: "imported", is_demo: true })),
    ...[0, 30, 60, 90].map((o, i) => ({ domain: "suspicious-growth.example", website_id: null, metric: "ahrefs_dr", value: [8, 12, 45, 61][i], as_of: ymd(o - 90), source: "Ahrefs CSV import (demo)", provenance: "imported", is_demo: true })),
    ...sites.flatMap((s, idx) => [0, 15, 29].map((o) => ({ domain: s.domain, website_id: s.id, metric: "bis", value: 40 + idx * 5 + o / 3, as_of: ymd(o - 29), source: "BIS engine", provenance: "inferred", is_demo: true }))),
  ],
  alerts: [{ domain: "suspicious-growth.example", metric: "ahrefs_dr", from_value: 12, to_value: 45, from_date: ymd(-60), to_date: ymd(-30),
    referring_domain_change: 4, explanation: "DR rose 33 points while only 4 new referring domains were observed in available data.", confidence: "medium" }],
};

const gapRow = (d, map, n, rel, eq, pr) => ({ referring_domain: d, links_to: map, competitor_count: n, relevance: rel, evidence_quality: eq, priority: pr, evidence_urls: [`https://${d}/resources`] });
const competitors = { websites: Object.fromEntries(sites.map((s) => [s.id, {
  competitors: s.competitors.map((c, i) => ({ domain: c, source: i === 0 ? "configured" : "suggested", known_referring_domains: 20 + i * 7, overlap_with_site: 3 + i })),
  gap: [
    gapRow(`resources.${s.id}.example.edu`, Object.fromEntries([[s.domain, false], ...s.competitors.map((c) => [c, true])]), s.competitors.length, 88, "high", "high"),
    gapRow(`blog.partner-${s.id}.example`, Object.fromEntries([[s.domain, false], ...s.competitors.map((c, i) => [c, i === 0])]), 1, 61, "medium", "medium"),
    gapRow(`weekly-roundup.example`, Object.fromEntries([[s.domain, false], ...s.competitors.map((c, i) => [c, i < 2])]), Math.min(2, s.competitors.length), 40, "low", "low"),
  ],
  top_assets: s.competitors.map((c, i) => ({ url: `https://${c}/${["guide", "report", "calculator"][i % 3]}`, competitor: c, referring_domains: 40 - i * 8, asset_type: ["guide", "statistical_report", "calculator"][i % 3] })),
  matrix_domains: [s.domain, ...s.competitors],
}])) };

const investigation = (id, subject, websiteId, assessment) => ({
  id, subject_domain: subject, website_id: websiteId, generated_at: iso(day(-2)), assessment, overall_confidence: "medium",
  summary: `Demo investigation of ${subject}. Several corroborating indicators were observed in available data; none is conclusive on its own.`,
  findings: [
    { id: `${id}-f1`, signal: "sudden_referring_domain_growth", title: "Sudden referring-domain growth", description: "Referring domains grew 4x within 30 days.",
      confidence: "medium", severity: "medium", provenance: "observed",
      evidence: [{ description: "Referring domain counts from imported CSV snapshots", url: null, observed_at: iso(day(-30)) }],
      alternative_explanations: ["Viral content or press coverage", "Data-source crawl coverage change"], limitations: ["Counts derive from partial public data"] },
    { id: `${id}-f2`, signal: "shared_hosting_cluster", title: "Referring domains share IP and nameservers", description: "3 referring domains resolve to the same IP.",
      confidence: "low", severity: "low", provenance: "inferred",
      evidence: [{ description: "DNS A record lookup", url: "https://linkfarm-01.example/", observed_at: iso(day(-2)) }],
      alternative_explanations: ["Shared hosting providers host many unrelated sites"], limitations: ["Single DNS observation"] },
  ],
  graph: {
    nodes: [
      { id: subject, label: subject, kind: "subject", flagged: false },
      { id: "linkfarm-01.example", label: "linkfarm-01.example", kind: "referring_domain", flagged: true },
      { id: "linkfarm-02.example", label: "linkfarm-02.example", kind: "referring_domain", flagged: true },
      { id: "news.example.com", label: "news.example.com", kind: "referring_domain", flagged: false },
      { id: "ip:203.0.113.7", label: "203.0.113.7", kind: "ip", flagged: false },
      { id: "ns:ns1.cheaphost.example", label: "ns1.cheaphost.example", kind: "nameserver", flagged: false },
      { id: "competitor.example", label: "competitor.example", kind: "competitor", flagged: false },
    ],
    edges: [
      { source: "linkfarm-01.example", target: subject, kind: "links_to", verified: true },
      { source: "linkfarm-02.example", target: subject, kind: "links_to", verified: true },
      { source: "news.example.com", target: subject, kind: "links_to", verified: true },
      { source: "linkfarm-01.example", target: "ip:203.0.113.7", kind: "hosted_on", verified: true },
      { source: "linkfarm-02.example", target: "ip:203.0.113.7", kind: "hosted_on", verified: true },
      { source: "linkfarm-02.example", target: "ns:ns1.cheaphost.example", kind: "uses_ns", verified: true },
      { source: "linkfarm-01.example", target: "competitor.example", kind: "links_to", verified: false },
    ],
  },
  timelines: {
    authority: [8, 12, 45, 61].map((v, i) => ({ date: ymd(i * 30 - 90), metric: "ahrefs_dr", value: v })),
    referring_domains: [5, 6, 22, 31].map((v, i) => ({ date: ymd(i * 30 - 90), value: v })),
  },
  anchor_distribution: [{ category: "branded", count: 4 }, { category: "exact_match", count: 14 }, { category: "partial_match", count: 3 }, { category: "generic", count: 2 }, { category: "url", count: 1 }, { category: "empty", count: 0 }],
  redirects: [{ from_url: "http://old-brand.example/", to_url: `https://${subject}/`, status: 301, observed_at: iso(day(-2)) }],
  domain_history: { registered: "2025-11-02", registrar: "Example Registrar", first_archived: "2014-01-05", archive_captures: 212,
    archive_gaps: [{ from: "2019-03-01", to: "2025-10-15" }], notes: ["Archive gap followed by new registration may indicate a re-registered expired domain."] },
  common_referring_domains: [{ domain: "linkfarm-01.example", links_to: [subject, "competitor.example"] }],
  limitations: ["Public datasets cover only a fraction of the web.", "Proprietary metrics are from user-imported CSVs."],
  is_demo: true,
});
const forensics = { investigations: [
  investigation("inv-1", "suspicious-growth.example", null, "multiple_corroborating_indicators"),
  { ...investigation("inv-2", "collabnix.com", "collabnix", "no_significant_indicators"), findings: [], overall_confidence: "low",
    summary: "No significant manipulation indicators were found in available data." },
] };

const cats = ["broken_link", "unlinked_mention", "resource_page", "guest_article", "education", "open_source_docs", "community", "research_citation", "competitor_gap"];
const opportunities = sites.flatMap((s, si) => Array.from({ length: 6 }, (_, i) => ({
  id: `opp-${si}-${i}`, website_id: s.id, site_name: `Example Site ${i + 1}`, source_url: `https://site${i}.example/resources`,
  contact_url: i % 3 === 0 ? null : `https://site${i}.example/contact`, category: cats[(si + i) % cats.length],
  destination_url: `https://${s.domain}/guide/`, relevance: 90 - i * 9, effort: ["low", "medium", "high"][i % 3],
  priority: ["high", "medium", "low"][Math.floor(i / 2)], evidence: [{ description: "Page links to a now-404 resource", url: `https://site${i}.example/resources` }],
  next_action: "Verify the page manually and prepare a personalised suggestion.", status: "new", discovered_at: iso(day(-i)),
  provenance: i % 2 ? "observed" : "inferred", validated: i % 4 !== 3, validation_notes: i % 4 === 3 ? ["Evidence URL returned 403; re-check manually"] : [], is_demo: true,
})));

const content = Object.fromEntries(sites.map((s) => [s.id, [
  { id: `${s.id}-c1`, title: `${s.name} annual statistics report`, asset_type: "statistical_report", rationale: "Competitor reports attract editorial citations.",
    evidence: [{ description: "Competitor report with 40 referring domains (demo)", url: `https://${s.competitors[0]}/report` }], priority: "high", effort: "high",
    safeguards: s.category.includes("ealth") || s.category.includes("edical") ? ["Cite peer-reviewed sources only", "Review by a named, credentialed clinician before publishing", "Do not fabricate studies or endorsements"] : [],
    provenance: "ai_generated" },
  { id: `${s.id}-c2`, title: `Interactive ${s.keywords[0]} calculator`, asset_type: "calculator", rationale: "Tools are linked from resource pages.", evidence: [], priority: "medium", effort: "medium",
    safeguards: [], provenance: "inferred" },
]]));

const agentNames = [["backlink_discovery", "Backlink Discovery"], ["competitor_intelligence", "Competitor Intelligence"], ["domain_authority", "Domain Authority Intelligence"],
  ["backlink_forensics", "Backlink Forensics"], ["link_quality", "Link Quality & Spam Detection"], ["opportunity", "Backlink Opportunity"],
  ["content_gap", "Content Gap"], ["outreach", "Outreach"], ["reporting_validation", "Reporting & Validation"]];
const agents = agentNames.map(([agent, label], i) => ({
  agent, label, status: i === 3 ? "partial" : i === 7 ? "skipped" : "success", last_run: iso(day(-1)), duration_s: 12.5 + i * 3,
  data_sources: ["sitemap", "html", "wayback"].slice(0, 1 + (i % 3)), findings: 5 + i, errors: i === 3 ? ["RDAP rate limited for 2 domains (will retry)"] : [],
  model: i === 7 ? "openai/gpt-5-mini" : null, tokens: i === 7 ? { input: 1200, output: 800 } : null, estimated_cost_usd: i === 7 ? 0.002 : null,
  history: [0, 1, 2].map((d) => ({ started_at: iso(day(-1 - d)), status: "success", duration_s: 10 + d, findings: 4 + d })),
}));

const reports = [
  { id: "daily-2026-12-18", kind: "daily", period: "2026-12-18", generated_at: iso(day(-1)), markdown_path: "daily/2026-12-18.md", json_path: "daily/2026-12-18.json",
    headline: "12 new backlinks, 2 potentially lost (demo)", highlights: ["3 new referring domains", "1 suspicious indicator"] },
];

const meta = (mode) => ({
  schema_version: 1, data_mode: mode, generated_at: iso(day(0)), app_version: "0.1.0",
  disclaimer: "Backlink counts are a lower bound from available public and imported data.",
  coverage: { note: "Public datasets are incomplete; counts are a lower bound.", sources_used: mode === "demo" ? ["demo"] : [] },
  sources: [
    { name: "gsc_import", label: "Google Search Console export", last_run: mode === "demo" ? iso(day(-1)) : null, status: mode === "demo" ? "ok" : "never_run", records: mode === "demo" ? 60 : 0, limitations: "Only the sample of links GSC chooses to export." },
    { name: "common_crawl", label: "Common Crawl Index", last_run: mode === "demo" ? iso(day(-1)) : null, status: mode === "demo" ? "partial" : "never_run", records: mode === "demo" ? 22 : 0, limitations: "Monthly crawl samples a fraction of the web." },
    { name: "moz_csv", label: "Moz CSV import", last_run: null, status: "not_configured", records: 0, limitations: "Manual export required." },
  ],
});

function write(mode, files) {
  const dir = join(out, mode);
  mkdirSync(dir, { recursive: true });
  for (const [name, data] of Object.entries(files)) writeFileSync(join(dir, `${name}.json`), JSON.stringify(data, null, 2));
}
write("demo", {
  meta: meta("demo"), websites, backlinks, referring_domains: referring, history, authority, competitors, forensics, opportunities, content,
  outreach: { drafts: 4, approved: 1, rejected: 0, sent_manually: 0, note: "Drafts require administrator approval; nothing is sent automatically." },
  reports, agents,
});
write("live", {
  meta: meta("live"),
  websites: websites.map((w) => ({ ...w, is_demo: false, stats: Object.fromEntries(Object.keys(w.stats).map((k) => [k, 0])),
    bis: { ...w.bis, score: null, confidence: 0 }, authority: { moz_da: null, ahrefs_dr: null, semrush_as: null },
    quality_distribution: { high: 0, moderate: 0, low: 0, suspicious: 0, insufficient_evidence: 0 }, suspicious_indicators: 0,
    freshness: { last_discovery: null, last_verification: null, stale: true } })),
  backlinks: [], referring_domains: [], history: {}, authority: { snapshots: [], alerts: [] }, competitors: { websites: {} },
  forensics: { investigations: [] }, opportunities: [], content: {},
  outreach: { drafts: 0, approved: 0, rejected: 0, sent_manually: 0, note: "Drafts require administrator approval; nothing is sent automatically." },
  reports: [], agents: agents.map((a) => ({ ...a, status: "idle", last_run: null, duration_s: null, findings: 0, errors: [], model: null, tokens: null, estimated_cost_usd: null, history: [] })),
});
// private drafts + report markdown
mkdirSync(join(out, "private", "demo"), { recursive: true });
writeFileSync(join(out, "private", "demo", "outreach_drafts.json"), JSON.stringify([
  { id: "d1", opportunity_id: "opp-0-0", website_id: "healthanswerhub", template: "broken_link", subject: "A replacement for a broken link on your resources page",
    body: "Hi,\n\nWhile reading your resources page I noticed a link that now returns 404...\n\nBest,\n[Your name]", status: "draft", provenance: "ai_generated", created_at: iso(day(-1)) },
], null, 2));
mkdirSync(join(root, "tests", "fixtures", "reports", "daily"), { recursive: true });
writeFileSync(join(root, "tests", "fixtures", "reports", "daily", "2026-12-18.md"),
  "# Daily report — 2026-12-18 (DEMO)\n\n## New backlinks\n\n- **12** new backlinks\n- 2 potentially lost\n\n## Recommended actions\n\n1. Review suspicious links\n2. Follow up on `broken_link` opportunities\n\n> Data coverage: public datasets are incomplete.\n");

if (process.argv.includes("--to-public")) {
  const pub = join(root, "public", "data");
  for (const mode of ["demo", "live"]) if (!existsSync(join(pub, mode))) cpSync(join(out, mode), join(pub, mode), { recursive: true });
  if (!existsSync(join(root, "public", "reports"))) cpSync(join(root, "tests", "fixtures", "reports"), join(root, "public", "reports"), { recursive: true });
}
console.log(`fixture written to ${out}`);
