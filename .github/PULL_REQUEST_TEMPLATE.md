## What this changes

<!-- One or two sentences. Link the issue if there is one. -->

## Why

<!-- The behaviour this fixes or adds, and who it is for. -->

## Area

- [ ] Detection (pattern / validator / heuristic / context)
- [ ] Indian PII pack
- [ ] Processor (PDF / image / DOCX / spreadsheet / text)
- [ ] Verification
- [ ] Metadata or hidden content
- [ ] Policies / pseudonymization
- [ ] CLI / API / SDK / UI
- [ ] Plugins / custom rules
- [ ] Docs / CI / packaging

## Checks

- [ ] `python -m ruff check src tests` passes
- [ ] `python -m pytest -q` passes
- [ ] New behaviour has a test (or a documented reason it cannot)
- [ ] If redaction changed: a synthetic document was redacted, re-opened and verified
- [ ] If detection changed: false-positive impact was considered and described below

Commands run and their output:

```text
# paste the summary lines, not the whole log
```

## Privacy checklist

- [ ] No real personal data, credentials or customer documents in the diff, tests, fixtures or screenshots
- [ ] New fixtures use synthetic identifiers (`example.com`, checksum-valid invented numbers)
- [ ] No detected values are logged, stored in reports, or included in error messages
- [ ] Any new claim in docs is accurate (no unsupported accuracy or speed numbers)

## Breaking changes

<!-- Public API, policy schema, CLI flags, JSON fields. Write "none" if none. -->

## Notes for reviewers

<!-- Trade-offs, follow-ups, things intentionally left out of scope. -->
