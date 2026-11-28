# Release verification

The official release provides the exact commit's source ZIP, SHA-256 manifest, MIT license, third-party notices and actual main/tag benchmark evidence. The associated GitHub Actions runs record the effective profile, target and generator samples, raw k6 points, summary and report. [Official v0.1.0 release](https://github.com/soroushneyestani/performance-benchmark-suite/releases/tag/v0.1.0)

To verify the ZIP against the tagged source, use a clean repository checkout:

```bash
commit="$(git rev-parse 'v0.1.0^{commit}')"
python -B scripts/release_source.py build "$commit"
python -B scripts/release_source.py verify "$commit"
```

To check a release download, run `sha256sum -c SHA256SUMS.txt` from the download directory. Then run `python -B scripts/release_source.py verify "$commit" --archive <downloaded-source.zip> --manifest <downloaded-SHA256SUMS.txt>`. The source verifier checks the inventory, entry modes, fixed timestamps, CRCs, Git blob contents and the source commit in the ZIP comment. See the release notes for all attachment digests and [benchmark methodology and limitations](BENCHMARK_RESULTS.md).
