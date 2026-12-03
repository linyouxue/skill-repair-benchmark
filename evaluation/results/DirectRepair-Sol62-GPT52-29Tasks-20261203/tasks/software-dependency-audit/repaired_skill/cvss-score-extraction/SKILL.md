---
name: cvss-score-extraction
description: Extract published CVSS base scores from vulnerability reports using deterministic source and version fallbacks, while preserving the scanner's severity labels.
---

# Extract CVSS scores

For Trivy JSON, the numeric base score is nested under `CVSS`, keyed by source. For example, `CVSS.nvd.V3Score` is an NVD CVSS v3/v3.1 base score. The labels in `Severity` and `SeveritySource` are separate from the numeric CVSS fields.

1. Use the **reported `Severity`** for filtering and reporting. Don't use CVSS thresholds to decide which records to export or recalculate the label: the selected score and the scanner label may come from different sources or CVSS versions. For example, LOW in the npm advisory can coexist with an NVD score above 7.0; that alone doesn't make it a HIGH finding in that scan.
2. For `CVSS_Score`, prefer v3/v3.1 in the order **NVD → GHSA → Red Hat**. If no valid v3 score exists, look for a published v4 score (`V40Score` in Trivy), then a legacy v2 score, in the same source order. Skip missing, null, boolean, nonnumeric, non-finite, or out-of-range values. Don't use a vector string as a score, infer a score from a label, or choose the largest score to match the label.
3. If no score is present, use `N/A` unless the task requires separately looking up a published score. Keep the lookup tied to the same CVE and do not let enrichment change the pinned scan's finding set. Note discrepancies or score provenance outside the CSV if needed; don't add unrequested columns.

```python
def extract_cvss_score(vuln):
    cvss = vuln.get('CVSS') or {}
    if isinstance(cvss, dict):
        for key in ('V3Score', 'V40Score', 'V2Score'):
            for source in ('nvd', 'ghsa', 'redhat'):
                entry = cvss.get(source)
                score = entry.get(key) if isinstance(entry, dict) else None
                if type(score) in (int, float) and 0 <= score <= 10:
                    return score
    return 'N/A'
```

The runnable npm audit exporter is in `trivy-offline-vulnerability-scanning/scripts/audit_npm_lock.py`. See [FIRST's CVSS specification](https://www.first.org/cvss/v3.1/specification-document) for the CVSS v3.1 scale.
