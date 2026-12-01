# Test report

## Phase 1

- Ruff check and format succeeded. Python compilation succeeded.
- pytest ran 2 passing tests for startup, database readiness, invalid input, host/origin handling and restart reconciliation. Starlette emitted one AnyIO compatibility deprecation warning.

## Phase 2

- Four pytest cases passed, including the initial foundation regression. Fast render images/masks and truth repeated with identical bytes and values at seeds 42–43. Opened the 800 × 500 warehouse preview and audited its occlusion visually. The export had six asset entries and a manifest. Broken PNGs are rejected on export and inconsistent answers are quarantined.
- Verified the Blender 4.5.10 archive SHA-256 against the published checksum. Rendered and inspected a 640 × 400 CPU scene at seed 42, with five validated questions in 45.5 seconds. Rendered seed 43 successfully with RTX 3050 OptiX in 24.3 seconds. These timings cover the local job including mask extraction and validation. Different seeds mean the timings do not establish a controlled speedup.
- Found a Fast Mode regression while separating shadows from instance masks. The projected object list was empty. Corrected it and reran the four tests successfully.

## Phase 3

- Ruff check and format passed. Six pytest tests passed. The evaluation fixture verifies arithmetic, no fake operational records at startup, request idempotency, provider error, refusal, unparseable output, export and activity counts. The fixture is isolated from runtime.
- Verified SmolVLM image interpretation with a real blue-square request. Ran the CPU GGUF model over six generated Fast scenes and 27 validated questions. The run processed 27 with zero provider errors. Scored 22, with five correct, 17 wrong and five unparseable. Accuracy was 22.7% of scored answers and coverage was 81.5%. Counting and color identification met the minimum count and observed failure threshold. Comparison, recognition and spatial reasoning had insufficient scored samples. The small run is not a claim about the model on an external dataset.
- Saved dataset ZIP, JSON and CSV directly from the application endpoints. Rendered images and segmentation masks remain independently inspectable in the ZIP.

## Phase 4

- Production TypeScript and Vite build succeeded. Chrome Playwright regression passed 3/3 tests on a fresh workspace through the loopback launcher. The workflow rendered a PNG, toggled the segmentation overlay, downloaded a ZIP, verified SmolVLM with a real image, scored model responses and downloaded a JSON report.
- Tested Overview at 375, 480, 768, 1024, 1280, 1440 and 1920 CSS pixels. Tested the mobile drawer and loaded every primary route without horizontal overflow at 375px. Visually inspected populated Overview, Dataset Studio and Blind Spot Intelligence on desktop and Overview on mobile.
- Corrected ambiguous Playwright navigation targeting and explicit accessible select labels after browser checks surfaced both issues. Reran the browser suite after those corrections.
- Upgraded FastAPI, its Starlette dependency and pytest after the version audit found advisories in the prior Starlette and pytest versions. All six Python tests passed with the upgraded dependencies. Vite dependencies reported zero vulnerabilities via npm audit.

## Phase 5 and release regression

- Ran Python Ruff checks and formatting and all eight pytest tests. The suite covers local startup, duplicate-server rejection, Fast repeatability, export integrity, ground-truth checks, idempotency, scorer denominators, four variants and compatible paired outcomes. The evaluation failure fixtures are isolated tests. Starlette emitted one TestClient deprecation warning.
- Ran the production TypeScript/Vite build and all three Chrome Playwright tests against a fresh local workspace. The live workflow also generated a brightness variant, made a second local model run, computed paired statistics and downloaded the actual comparison.
- Re-ran the actual 27-question Fast benchmark with persisted inference settings. Results repeated at 5 correct, 17 wrong, 5 unparseable and zero provider failures. Also evaluated five questions on one Realistic scene. Four scored, three were correct and one was unparseable.
- Reduced brightness at severity 2 produced 21 paired scores. Source accuracy was 5/21 and variant accuracy was 6/21. Targeted rack occlusion at severity 2 produced 13 paired scores, with three correct in each run and 10 original questions invalidated by the changed geometry. Both paired runs had zero provider errors. These are observations on one small benchmark.
- Verified Windows bootstrap with its existing checksum-verified free runtimes, installed dependencies and rebuilt the app. Package install audited 36 npm packages with zero reported vulnerabilities. Queried PyPI for all 27 installed Python dependency versions and received no active advisories for those versions.
- Recomputed every hash in both dataset ZIPs. Prepared a SQLite snapshot of four completed runs and four datasets, checked database integrity and foreign keys, verified all 57 assets and reopened the extracted snapshot through the application. Refreshed screenshots from the restored workspace.

## Track 2 release regression

- Ruff and production TypeScript/Vite build passed. Eight existing Python tests plus six Track 2 tests passed. The new tests cover Kitchen and Board deterministic hashes, mask-based recalculation and tamper quarantine, single-object crate movement and answer flip, paired statistics, provider fixed HTTPS endpoints, masked credential handling, session invalidation, spending authorization and hosted-password checks. Starlette emitted the recorded TestClient warning.
- All four Chrome tests passed on a fresh workspace. The Track 2 browser test selected both new families, generated and inspected segmentation overlays and independent questions, exported data, ran real local model evaluations, created the judging pair, checked both verified answers, evaluated both models and downloaded the comparison.
- SmolVLM 256M answered 4/8 Kitchen questions and 3/10 Board questions correctly. All were scored and all requests returned. In the warehouse counterfactual both SmolVLM 256M and 500M answered no twice, while ground truth flipped yes to no. Each scored 1/2 with zero provider failures. The two revisions and all question IDs are in the downloadable report.
- Cloud integration tests use isolated fixtures. No paid call was made. The public container and TLS deployment could not be exercised because Docker and a cloud host were unavailable. The seeded CPU Fast path ran without Blender during the browser test.

- Launched the same CPU app on loopback with a temporary TLS certificate. A direct HTTPS probe confirmed the unauthenticated 401 challenge. Authenticated Chrome generated the crate pair and confirmed the remote-provider budget was disabled. Verified both local image probes through the Windows two-model launcher, inspected the judging and comparison screens, and reran the comparison download check after removing duplicate metrics.
- Verified the RGB, instance mask and overlay checksums in all three dataset ZIPs. The Track 2 workspace snapshot contains three datasets, six scenes, 18 artifact files and four actual runs. SQLite integrity, foreign keys and ZIP integrity passed.
