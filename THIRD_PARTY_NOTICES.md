# Third-party notices

The release candidate is a source archive. Its original Go, Python, k6 scripts, profiles, fixture and documentation use the root MIT license. It does not bundle k6, the Go/Python runtimes, runner tools, Docker images or GitHub Actions implementations. Source and build dependencies are obtained separately from their maintainers.

| Component | Use | Upstream license |
| --- | --- | --- |
| [Grafana k6 2.4.0](https://github.com/grafana/k6/tree/v2.4.0) | External benchmark CLI | [AGPL-3.0](https://github.com/grafana/k6/blob/v2.4.0/LICENSE.md) |
| [Go 1.27.4](https://go.dev/dl/) | Go compiler and standard library | [BSD 3-Clause](https://go.dev/LICENSE) |
| [CPython 3.13](https://www.python.org/) | Standard-library orchestration and analysis | [PSF and bundled notices](https://docs.python.org/3/license.html) |
| [Docker Official Go image](https://hub.docker.com/_/golang) | Build stage only | See the image and included Debian package licenses |
| [Docker Compose](https://github.com/docker/compose) | Optional local lab or CI | [Apache-2.0](https://github.com/docker/compose/blob/main/LICENSE) |
| [Gitleaks](https://github.com/gitleaks/gitleaks) | Development secret scan | [MIT](https://github.com/gitleaks/gitleaks/blob/master/LICENSE) |
| [GitHub-maintained Actions](https://github.com/actions) | Checkout, tool setup and evidence upload | See the upstream action repositories and licenses |

The repository does not distribute prebuilt application binaries or a container image. A separate redistribution review would be needed before expanding the release contents.
