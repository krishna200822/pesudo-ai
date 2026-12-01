# Private CPU demo deployment

The Dockerfile builds the monochrome frontend and a CPU-only Python application. All three Fast Mode families work without a GPU, Blender or model server. You can load the verified workspace to browse an existing demonstration. New inference needs an operator-configured model or an authorized cloud connection.

For an isolated Docker smoke run after building the image:

```sh
docker build -t pesduo-track2 .
docker run --rm -p 127.0.0.1:8010:8010 pesduo-track2
```

For a private hosted demo on a CPU VM with Docker Compose, point the intended hostname at the VM. Set PESDUO_PUBLIC_HOST and a private PESDUO_DEMO_PASSWORD of at least 16 characters in the deployment environment. Then run:

```sh
docker compose -f compose.demo.yaml up --build -d
```

Caddy serves TLS for that hostname and keeps the application port on the internal network. Sign in with username demo and the operator password. The app accepts HTTPS and the configured host when hosted mode is set. Keep the app port private because the container trusts forwarded protocol headers from its dedicated proxy network. Preserve the application workspace volume across restarts.

Provider calls are disabled by default. Set PESDUO_REMOTE_MAX_REQUESTS to an operator-approved ceiling only when a provider account and spending limit have been explicitly authorized. The browser applies a per-connection authorized request allowance. The private hosted workspace is shared by its invited viewers, and cloud keys are restricted to the owning browser session. Hosted tenant isolation remains future scope.

The Python/Fast Mode workflow, HTTPS/password logic and provider authorization rules were verified locally. This Windows environment had no Docker or Linux subsystem, and no cloud host was supplied. Container build, certificate issuance and a public or invited-host deployment remain unverified.

The authenticated demo also passed a real Chrome HTTPS smoke test using a temporary local certificate. The test generated the crate pair on CPU and confirmed the remote-provider gate. This verifies the application HTTPS path. The Compose and Caddy deployment remains pending.
