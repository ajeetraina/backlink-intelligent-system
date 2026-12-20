/**
 * Dashboard snapshot data contract (schema_version 1).
 *
 * The Python engine (`backend/export.py`) writes these JSON files to
 *   data/public/<mode>/            mode = "live" | "demo"
 * and the Next.js dashboard reads them from /data/<mode>/<file>.json
 * (copied into frontend/public/data by `npm run sync-data`).
 *
 * Private data (Search Console-derived source URLs, outreach drafts, audit logs)
 * is written to data/private/<mode>/ which is git-ignored and is only served
 * behind the Cloudflare Pages auth middleware (/data/private/...).
 *
 * Rules:
 *  - Proprietary metrics (Moz DA, Ahrefs DR, Semrush AS) are `null` when not
 *    legitimately imported. The UI must render null as "Not available".
 *  - Every record carries `is_demo`. Demo snapshots set meta.data_mode = "demo".
 *  - `provenance` distinguishes directly observed facts from inferences and
 *    AI-generated text.
 */

export type DataMode = "live" | "demo";
export type Provenance = "observed" | "imported" | "inferred" | "ai_generated";
export type Confidence = "low" | "medium" | "high";
export type LinkRel = "follow" | "nofollow" | "sponsored" | "ugc";
export type LinkStatus = "active" | "potentially_lost" | "lost" | "unverified";
export type QualityClass =
  | "high"
  | "moderate"
  | "low"
  | "suspicious"
  | "insufficient_evidence";

/** meta.json */
export interface Meta {
  schema_version: 1;
  data_mode: DataMode;
  generated_at: string; // ISO-8601 UTC
  app_version: string;
  disclaimer: string;
  coverage: {
    note: string; // e.g. "Public datasets are incomplete; counts are a lower bound."
    sources_used: string[];
  };
  sources: SourceStatus[];
}
export interface SourceStatus {
  name: string; // "gsc_import", "common_crawl", "wayback", "rdap", "dns", "html", "sitemap", "rss", "github", "ahrefs_csv", "moz_csv", "semrush_csv"
  label: string;
  last_run: string | null;
  status: "ok" | "partial" | "error" | "not_configured" | "never_run";
  records: number;
  limitations: string;
}

/** websites.json */
export interface Website {
  id: string; // slug, e.g. "collabnix"
  domain: string;
  name: string;
  category: string;
  description: string;
  competitors: string[];
  keywords: string[];
  stats: {
    backlinks: number;
    referring_domains: number;
    new_7d: number;
    lost_7d: number;
    potentially_lost: number;
    follow: number;
    nofollow: number;
    sponsored: number;
    ugc: number;
  };
  bis: BisScore;
  authority: {
    moz_da: MetricValue | null;
    ahrefs_dr: MetricValue | null;
    semrush_as: MetricValue | null;
  };
  quality_distribution: Record<QualityClass, number>;
  suspicious_indicators: number;
  freshness: {
    last_discovery: string | null;
    last_verification: string | null;
    stale: boolean;
  };
  is_demo: boolean;
}
export interface MetricValue {
  value: number;
  as_of: string; // date of the metric in the source export
  source: string; // e.g. "Ahrefs CSV import (file: ahrefs_overview_2026-12.csv)"
  provenance: "imported";
}
export interface BisScore {
  score: number | null; // 0-100, null if insufficient data
  confidence: number; // 0-100: share of weighted inputs actually observed
  components: Record<
    | "topical_relevance"
    | "editorial_quality"
    | "domain_diversity"
    | "placement_attributes"
    | "domain_history"
    | "link_stability",
    { score: number | null; weight: number; observed: boolean; note: string }
  >;
  label: "Backlink Intelligence Score (internal, not Moz DA / Ahrefs DR / Google)";
}

/** backlinks.json */
export interface Backlink {
  id: string;
  website_id: string;
  source_domain: string;
  source_url: string;
  target_url: string;
  anchor: string;
  rel: LinkRel;
  rel_raw: string;
  first_seen: string;
  last_seen: string;
  last_verified: string | null;
  status: LinkStatus;
  quality_score: number | null;
  quality_class: QualityClass;
  quality_reasons: string[];
  evidence_source: string; // provider name
  provenance: Provenance;
  is_demo: boolean;
}

/** referring_domains.json */
export interface ReferringDomain {
  website_id: string;
  domain: string;
  backlinks: number;
  follow: number;
  first_seen: string;
  last_seen: string;
  avg_quality: number | null;
  registered: string | null; // from RDAP
  first_archived: string | null; // from Wayback
  topical_relevance: number | null;
  is_demo: boolean;
}

/** history.json: website_id -> daily points */
export type History = Record<string, HistoryPoint[]>;
export interface HistoryPoint {
  date: string; // YYYY-MM-DD
  backlinks: number;
  referring_domains: number;
  new: number;
  lost: number;
  bis: number | null;
}

/** authority.json */
export interface AuthorityData {
  snapshots: AuthoritySnapshot[];
  alerts: AuthorityAlert[];
}
export interface AuthoritySnapshot {
  domain: string;
  website_id: string | null; // null for competitor / investigated domain
  metric: "moz_da" | "ahrefs_dr" | "semrush_as" | "bis";
  value: number;
  as_of: string;
  source: string;
  provenance: Provenance;
  is_demo: boolean;
}
export interface AuthorityAlert {
  domain: string;
  metric: string;
  from_value: number;
  to_value: number;
  from_date: string;
  to_date: string;
  referring_domain_change: number | null;
  explanation: string;
  confidence: Confidence;
}

/** competitors.json */
export interface CompetitorData {
  websites: Record<string, CompetitorView>; // key: website_id
}
export interface CompetitorView {
  competitors: {
    domain: string;
    source: "configured" | "suggested";
    known_referring_domains: number;
    overlap_with_site: number;
  }[];
  /** Backlink gap: domains linking to >=1 competitor but not to the website */
  gap: GapRow[];
  top_assets: {
    url: string;
    competitor: string;
    referring_domains: number;
    asset_type: string;
  }[];
  matrix_domains: string[]; // column order: [website domain, ...competitors]
}
export interface GapRow {
  referring_domain: string;
  links_to: Record<string, boolean>; // domain -> links?
  competitor_count: number;
  relevance: number; // 0-100
  evidence_quality: Confidence;
  priority: "high" | "medium" | "low";
  evidence_urls: string[];
}

/** forensics.json */
export interface ForensicsData {
  investigations: Investigation[];
}
export interface Investigation {
  id: string;
  subject_domain: string;
  website_id: string | null;
  generated_at: string;
  assessment:
    | "no_significant_indicators"
    | "some_indicators_review_recommended"
    | "multiple_corroborating_indicators"
    | "insufficient_evidence";
  overall_confidence: Confidence;
  summary: string;
  findings: ForensicFinding[];
  graph: { nodes: GraphNode[]; edges: GraphEdge[] };
  timelines: {
    authority: { date: string; metric: string; value: number }[];
    referring_domains: { date: string; value: number }[];
  };
  anchor_distribution: { category: "branded" | "exact_match" | "partial_match" | "generic" | "url" | "empty"; count: number }[];
  redirects: { from_url: string; to_url: string; status: number; observed_at: string }[];
  domain_history: {
    registered: string | null;
    registrar: string | null;
    first_archived: string | null;
    archive_captures: number | null;
    archive_gaps: { from: string; to: string }[];
    notes: string[];
  };
  common_referring_domains: { domain: string; links_to: string[] }[];
  limitations: string[];
  is_demo: boolean;
}
export interface ForensicFinding {
  id: string;
  signal: string; // e.g. "sudden_referring_domain_growth"
  title: string;
  description: string;
  confidence: Confidence;
  severity: "info" | "low" | "medium" | "high";
  provenance: Provenance;
  evidence: { description: string; url: string | null; observed_at: string | null }[];
  alternative_explanations: string[];
  limitations: string[];
}
export interface GraphNode {
  id: string;
  label: string;
  kind: "subject" | "referring_domain" | "ip" | "nameserver" | "competitor";
  flagged: boolean;
}
export interface GraphEdge {
  source: string;
  target: string;
  kind: "links_to" | "hosted_on" | "uses_ns" | "redirects_to";
  verified: boolean; // true = directly observed, false = inferred
}

/** opportunities.json */
export interface Opportunity {
  id: string;
  website_id: string;
  site_name: string;
  source_url: string;
  contact_url: string | null;
  category:
    | "broken_link"
    | "unlinked_mention"
    | "resource_page"
    | "guest_article"
    | "education"
    | "open_source_docs"
    | "community"
    | "directory"
    | "research_citation"
    | "digital_pr"
    | "podcast_interview"
    | "competitor_gap";
  destination_url: string;
  relevance: number; // 0-100
  effort: "low" | "medium" | "high";
  priority: "high" | "medium" | "low";
  evidence: { description: string; url: string | null }[];
  next_action: string;
  status: "new" | "in_review" | "contacted" | "won" | "dismissed";
  discovered_at: string;
  provenance: Provenance;
  validated: boolean;
  validation_notes: string[];
  is_demo: boolean;
}

/** content.json: website_id -> roadmap */
export type ContentRoadmap = Record<string, ContentRecommendation[]>;
export interface ContentRecommendation {
  id: string;
  title: string;
  asset_type:
    | "original_research"
    | "statistical_report"
    | "calculator"
    | "guide"
    | "dataset"
    | "comparison_tool"
    | "open_source_utility"
    | "infographic"
    | "educational_resource";
  rationale: string;
  evidence: { description: string; url: string | null }[];
  priority: "high" | "medium" | "low";
  effort: "low" | "medium" | "high";
  safeguards: string[]; // e.g. medical review requirements
  provenance: Provenance;
}

/** outreach.json (public = counts only; private = full drafts) */
export interface OutreachSummary {
  drafts: number;
  approved: number;
  rejected: number;
  sent_manually: number;
  note: string;
}
export interface OutreachDraft {
  id: string;
  opportunity_id: string;
  website_id: string;
  template: string;
  subject: string;
  body: string;
  status: "draft" | "approved" | "rejected" | "sent_manually";
  provenance: Provenance;
  created_at: string;
}

/** reports.json */
export interface ReportIndexEntry {
  id: string;
  kind: "daily" | "weekly" | "monthly";
  period: string;
  generated_at: string;
  markdown_path: string; // relative to /reports/
  json_path: string;
  headline: string;
  highlights: string[];
}

/** agents.json */
export interface AgentRun {
  agent: string; // e.g. "backlink_discovery"
  label: string;
  status: "idle" | "running" | "success" | "partial" | "error" | "skipped";
  last_run: string | null;
  duration_s: number | null;
  data_sources: string[];
  findings: number;
  errors: string[];
  model: string | null; // null = deterministic engine (no LLM)
  tokens: { input: number; output: number } | null;
  estimated_cost_usd: number | null;
  history: { started_at: string; status: string; duration_s: number | null; findings: number }[];
}
