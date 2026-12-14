---
schema_version: '1.3'
metadata:
  author_name: Yueqian Lin
  author_email: yl768@duke.edu
  difficulty: medium
  category: office-white-collar
  subcategory: document-editing
  category_confidence: high
  secondary_category: media-content-production
  task_type:
  - transformation
  - detection
  modality:
  - pdf
  interface:
  - terminal
  - python
  skill_type:
  - file-format-knowledge
  - domain-procedure
  tags:
  - pdf
  - redaction
  - anonymization
  - blind-review
verifier:
  type: test-script
  timeout_sec: 300.0
  service: verifier
  hardening:
    cleanup_conftests: true
agent:
  timeout_sec: 1000.0
environment:
  network_mode: public
  build_timeout_sec: 1800.0
  os: linux
  cpus: 1
  memory_mb: 4096
  storage_mb: 10240
  gpus: 0
---

# Prepare these three papers for a strict double-blind review

Edit /root/paper{1-3}.pdf and save the three PDFs in /root/redacted/ with their original filenames, page counts, sizes and layout. Clear document metadata. Remove the underlying content with plain black or white redactions. Leave no text over a redaction, including placeholders or pseudonyms.

Remove identifying names, team or consortium names, affiliations, correspondence, author project URLs, acknowledgments, funding statements and the submission's own publication details (including dates, stamps, venues and identifiers). Apply this throughout the paper, including body text and supplementary materials. Remove identifying hyperlinks even on ordinary words, keeping those words.

In contribution statements remove the author names and initials while keeping each work description. In a phrase that explicitly identifies a cited study as our own, remove the first-person attribution only. Apply the following review policy to author names in citations and references, separately for each submission. Redact every occurrence of a byline author's name there, including abbreviated forms. Match surname and first given-name initial; ignore variations in middle names, punctuation and hyphenation. Resolve surname-only citations by the cited entry. Keep all other people's names, numbers, years, reference titles and publication details. Leave the content of reproduced example papers in appendices untouched.

Preserve scientific and technical content, titles, figures, tables and the remainder of each line. Verify the saved files open correctly before using finish. Execute the work with tools.
