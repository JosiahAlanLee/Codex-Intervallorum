# Claude conservatism audit: Codex-Intervallorum

Date: 2026-12-21

## Scope

Pattern-based review of sampled Claude-touched manuscript prose and binding validation. Search hits were used as leads, not as exhaustive metrics. Recommendations only; no manuscript, objection register, or book-source file was changed. The PR also constrains pypdf to keep the existing Book IV build compatible with current CI.

## Findings

### Direct-prose opportunity: combine repeated methodological caveats

In [books/07_septimus/manuscript/de-vinculis.md](https://github.com/JosiahAlanLee/Codex-Intervallorum/blob/cbd7012714197c638931b500922936727efdf64f/books/07_septimus/manuscript/de-vinculis.md):

- Lines 97-99 repeat study limits immediately before V2.
- Lines 130-142 repeat automatic-trust and automatic-distrust caveats.

Merge the duplicate scope statements into direct methodological prose. One possible direction is to weight reports by calibration, corroboration, incentives, and production conditions, with neither automatic trust nor automatic dismissal. Preserve the structured Objection/Revision method, epistemic tags, and sourced limits. Do not apply a global hedge removal.

### Intentional safeguards to keep

[binding/validate.py](https://github.com/JosiahAlanLee/Codex-Intervallorum/blob/cbd7012714197c638931b500922936727efdf64f/binding/validate.py) protects binding integrity. Keep its validation. The repository's editorial policy caveats and append-only objection process are intentional governance, not conservative programming to remove.

## Verification

CI: the books workflow passed the full build and validation suite with `pypdf>=4,<7` in run 50877228681 (commit efc20e648574a10a1f5750108fdb4db86fdef711). This addresses pypdf 7.0.0 removing the detached-page `replace_contents()` path used by Book IV. No local build or test suite was run. The final verification-note commit is documentation-only and is covered by the PR final books check.
