# Known limitations

- The Track 2 app activates Warehouse & Logistics, Kitchen & Household, and Board Games & Patterns. Kitchen and Board are Fast-only; shared labs currently operate on warehouse datasets. Traffic, Wildlife, Industrial, advanced interventions, and cloud 3D appear in Future Scope.
- Local use is single-process with SQLite. The provided hosted demo configuration uses a shared private HTTPS workspace and a single access password. Multi-tenant isolation, hosted scaling and automatic job replay remain future work.
- OpenAI, Gemini and Anthropic adapters have fixed-host image payload, authorization and session tests. The live verification used the free local SmolVLM 256M and 500M models. Cloud behavior on specific model IDs remains unverified without an authorized credential and budget.
- Docker, TLS certificate issuance and the target VM were unavailable here. CPU Fast Mode and hosted-mode HTTPS/password checks passed locally.
- Dataset versions are immutable. Hosted retention, form-based job cancellation, and destructive dataset removal remain future work.
- Local warehouse Blender was previously verified on CPU and RTX 3050 OptiX. CUDA remains untested. Kitchen and Board use procedural illustrations. Exact Blender RGB bytes may depend on hardware and renderer builds.
- Visibility and perturbation checks are structural. Human annotation agreement and accuracy on real photos remain unmeasured. The two-image crate experiment demonstrates this failure mode on the saved pair.
- Reports use JSON and CSV. PDF, historical time-series charts and a persisted report library remain future work.
- Browser verification ran in Chrome. The Python suite reports one Starlette TestClient HTTPX deprecation warning.
