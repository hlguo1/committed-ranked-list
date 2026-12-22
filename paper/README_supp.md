# Supplementary Material — Committing the Ranked List

Anonymous supplementary code, data, prompts, and reproduction instructions for
*Committing the Ranked List: A Protocol and an Audit for Model-Guided Materials Discovery*.

## Quick Verification (Offline, Pure Python 3 Stdlib)

No network access, API keys, third-party packages, or raw cached full texts are required:

```bash
python3 code/analyze.py
python3 -W error -m unittest discover -s code/tests -v
```

See `REPRODUCTION.md` for full details on every script, random seed, dataset identifier, and commitment receipt.
