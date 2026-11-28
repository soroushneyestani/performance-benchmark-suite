# Safety and trust boundaries

Run the benchmark through the launcher against a target built from this checkout. It starts a fresh fixture process or starts a fresh service using the included Compose file and an owned local Docker engine. Use synthetic fixture names, seeds, labels and reports.

## Target identity and address

- The launcher accepts only the canonical destination form `http://127.0.0.1:<port>`. A URL is never a profile field. Routing stays within `POST /work` and `GET /failure`.
- Each run creates an ephemeral token and verifies the target's `/health` response before k6 starts. Health and request stats require the same token as the workload routes. The launcher passes the token to the child processes. Evidence records contain workload and process data.
- The launcher removes inherited k6 and benchmark environment overrides and common proxy settings. It starts k6 with an explicit empty k6 config, turns off usage reports and uses local output files. The k6 script checks destination syntax again and turns off redirects. Dependencies and portable tool archives are acquired separately during setup.
- The default target binds an ephemeral loopback listener. The container uses a fixed internal port and publishes an ephemeral port on host loopback. It runs as UID/GID 65532 with a read-only filesystem, dropped capabilities, `no-new-privileges`, and CPU, memory and PID limits.
- Compose requires Docker Engine 28 or later. Older versions had a documented exception where hosts on the same layer-2 network could reach localhost-published ports. [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/)

## Schedule and cleanup

- The validation caps each schedule at 20 active VUs, 100 scheduled iterations/s and five minutes including grace. Each iteration issues one workload request. The request timeout and graceful stop are capped at five seconds. The suite does not retry failed benchmark runs.
- The target limits request size, connection timeouts, and concurrent work. The launcher stops the benchmark process and native target or brings down its uniquely named Compose project. The Go target also has a 15-minute standalone lifetime.
- Compose builds leave a reusable local image. Normal cleanup runs `down` for only the benchmark's invocation. If the launcher is force-stopped, use `docker compose ls` to identify its exact `benchmark-…` project before cleaning up that project.

## Trusted inputs

The launcher assumes the executable supplied in `--target-binary` and the local Docker engine are trusted. Build the target from this checkout and obtain `--k6` from `scripts/install_k6.py`, which pins both the official version and the portable archive SHA-256. The loopback contract restricts supported benchmark paths. It cannot constrain callers who change the benchmark program, supply arbitrary binaries or run k6 directly with other options.

GitHub Actions checks out the selected source with read-only repository permissions and without persisted credentials. It verifies the license and notice files and scans reachable history with Gitleaks. Keep benchmark reports limited to synthetic fixture data even when sharing evidence outside the checkout.

See [Configuration](CONFIGURATION.md) and [Testing](TESTING.md).
