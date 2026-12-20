# Scoring methodology

## Backlink Intelligence Score (BIS)

BIS is an **internal**, transparent 0–100 summary of what this platform has actually observed about a
site's backlink profile. **It is not Moz DA, not Ahrefs DR, not Semrush AS and not a Google ranking signal.**
It is always shown with a separate **confidence** value. Implementation: `backend/scoring/bis.py`.

| Component | Default weight | Computation (over non-lost links) |
|---|---|---|
| Topical relevance | 25% | Mean, per referring domain, of the best observed source-page relevance (lexical overlap with the site's `topics` and `keywords`) |
| Editorial link quality | 25% | Share of scored links classed high/moderate, minus 50 × share classed potentially suspicious |
| Referring-domain diversity | 15% | 60% × min(1, log10(1+RD)/3) + 40% × RD/links |
| Link placement & attributes | 15% | Mean of placement factor (content 1.0 … comment 0.2) × attribute factor (follow 1.0, nofollow 0.55, ugc 0.45, sponsored 0.35) |
| Domain history | 10% | Per referring domain: age from RDAP or first Wayback capture (≥5y 100, ≥2y 75, else 45), −35 for archive gaps over 12 months |
| Link stability | 10% | Verified links still present ÷ verified links |

Weights live in `config/settings.yaml` (`bis_weights`) and must sum to 1.0, which is enforced at load.
**Missing data is excluded, not guessed.** A component without observations is left out and the remaining
weights are renormalised. **Confidence** = 100 × (sum of observed weights) × (0.5 + 0.5 × share of links
verified) × sample factor. The sample factor is min(1, 0.4 + 0.6 × log10(1+RD)/2): 1 referring domain gives
×0.49, 10 give ×0.71, and 100 or more give ×1.0, so a score built on a handful of domains is never
presented as confident. With no known backlinks, BIS is `null` ("not enough data").

## Link quality score (0–100)

Implementation: `backend/scoring/link_quality.py`. There are 11 factors. Each reports whether it was
observed and gives a human-readable reason, which the dashboard shows.

| Factor | Weight | Red-flag family |
|---|---|---|
| Topical relevance of source page | 0.20 | `irrelevance` (relevance < 10) |
| Editorial context (placement and surrounding text) | 0.15 | |
| Source accessibility (public, link confirmed) | 0.05 | |
| Content originality indicators (page length) | 0.10 | |
| Outbound-link pattern | 0.10 | `link_farm` (more than 150 external links) |
| Anchor-text relevance (branded/URL/partial/generic/exact/empty) | 0.10 | `anchor_manipulation` (exact match) |
| Link placement (content/sidebar/navigation/footer/comment) | 0.10 | `sitewide_placement` |
| Domain history (RDAP/Wayback) | 0.08 | `expired_domain` (archive gaps) |
| Link attributes | 0.04 | |
| Traffic indicators (only if imported) | 0.03 | |
| Network footprint (forensic flags, medium or high confidence) | 0.05 | `network` |

**Classes**
- **Insufficient evidence**: observed weight coverage below 0.40. This applies regardless of score.
- **Potentially suspicious**: at least two independent red-flag families, *including at least one strong
  family* (`network` or `expired_domain`). Weak flags alone (placement, anchor, link volume) only lower
  the score, because curated resource lists legitimately carry thousands of links.
- **High** ≥ 70, **Moderate** ≥ 45, otherwise **Low**.

Lexical relevance is not computed for non-English text. It is reported as *not observed*, never as 0.

Classifications are advisory. The platform never submits disavow files or removes links. Google generally
ignores low-quality links, and disavowing is rarely necessary.
