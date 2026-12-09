# Contributing to MaskMyDocs

Thanks for helping build a document privacy toolkit people can trust. Good
contributions are small, tested, honest about limits, and never contain real
personal data.

## Ways to contribute

- **Detectors and validators** — new regional identifiers, better context
  rules, false-positive fixes.
- **Processors** — format support (PPTX, ZIP, legacy formats), structural
  sanitization, hidden-content handling.
- **Verification** — stronger post-export checks and regression fixtures.
- **Docs and examples** — tutorials, translations, SDK samples.
- **Benchmarks** — reproducible measurements on documented hardware.

## Development setup

```bash
git clone <your-fork>
cd MaskMyDocs
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev,api,ui]"
python -m pytest -q
python -m ruff check src tests
```

Optional: `pip install -e ".[ocr,ner,vault]"` and install Tesseract locally.

## Before you open a pull request

1. **Tests**: add or update tests for the behaviour you changed; `pytest` must be
   green.
2. **Lint**: `ruff check src tests` must be clean.
3. **No real PII**: fixtures must be synthetic. Generate valid-looking Indian
   identifiers with the validators (Verhoeff/GSTIN helpers) rather than using
   real ones.
4. **Docs**: update README/docs when behaviour or interfaces change.
5. **Security**: if your change touches redaction, verification, metadata or
   temp-file handling, describe the threat you considered.
6. **Honesty**: do not claim accuracy, completeness or speedups without a
   reproducible measurement.

## Adding an Indian identifier

1. Add the format regex and validator in
   `src/maskmydocs/detectors/india/validators.py`.
2. Add the recognizer in `recognizers.py`, with boundaries that avoid matching
   inside longer alphanumeric runs.
3. Choose a confidence that reflects evidence: checksum-verified values can be
   `high`; format-only candidates must be `medium` with `review_required=True`.
4. Add positive and negative cases (including "looks valid but checksum fails")
   to `tests/unit/test_india_validators.py` and
   `tests/regression/test_detection_regression.py`.
5. Document the entity and its caveats in `docs/detection.md`.

## Adding a processor

1. Subclass `DocumentProcessor` in `src/maskmydocs/processors/`.
2. Implement `extract`, `redact`, `read_metadata`, `inspect_hidden` and
   `validate`. Locators must let `redact` find the same text again.
3. Register it in `processors/__init__.py`.
4. Add integration tests that prove the value is gone after export and that the
   output still opens in its native reader.
5. Add a row to the format table in README and docs.

## Pull request style

- Keep changes focused; one concern per PR.
- Write commit messages that explain *why*.
- Describe verification: tests run, manual checks, limitations.
- Expect review questions about false positives, false negatives and
  irreversible behaviour.

## Code of conduct

Participation is covered by [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## License

By contributing you agree that your contributions are licensed under the MIT
License, the same as the project.
