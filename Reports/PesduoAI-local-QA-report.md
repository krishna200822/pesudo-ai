# Pesduo AI local QA report

**Date** 1 December 2026  
**Application revision** `48d793a`  
**Result** Core local regression checks passed. A fresh native HTTPS launcher run could not be completed from the test environment.

## Backend and build

| Check | Result | Coverage |
| --- | --- | --- |
| Python regression suite | 14 passed in 15.62 seconds | Startup and request validation, workspace ownership, interrupted job recovery, deterministic dataset generation, image masks and ground truth, quarantine and exports, evaluation error handling, paired variants, model comparison, hosted connection credentials, request budgets, session scope, and HTTPS/password rules. |
| Python lint and format | Passed | Ruff 0.17.3 checked the application, tests, and scripts. All 26 files met formatting rules. |
| Frontend type check and production build | Passed | TypeScript and Vite 8.4.0. The production build was written to an isolated directory. |

Python tests ran with pytest 8.4.2 on Python 3.12.14. The available pytest and Ruff versions differ from the development pins. Socket restrictions required a test-only in-process event loop. The application repository was clean after testing.

## Chrome and model selection

All five Chrome scenarios passed. The four application scenarios used the repository tests with their browser requests routed to the real FastAPI application in an isolated process. A fifth scenario exercised the reported model selection issue. This arrangement covered the browser and API behavior while loopback connections were blocked.

1. **Model verification and evaluation.** A simulated Gemini response verified the connection. The password field cleared, and one of two authorized requests remained. The model appeared in Evaluation Center in the same session, one response was scored, and the model left the selector when the available requests reached zero. The strengthened scoring assertion also passed on a separate rerun.
2. **Track 2 judging workflow.** Warehouse, Kitchen, and Board Games appeared. Kitchen and Board datasets generated successfully, showed segmentation and ground truth, exported as ZIP files, and ran evaluation. The Warehouse crate pair displayed the answer changing from **yes** to **no**. Both local models ran on the same pair and the comparison JSON downloaded.
3. **Service recovery.** An interrupted dashboard request displayed a retry control. The dashboard recovered when the request was restored.
4. **Responsive layout.** The dashboard passed seven viewport widths from 375 to 1920 pixels. The mobile menu opened and closed, all primary routes loaded at 375 pixels, and the scenario recorded no uncaught browser errors.
5. **Image-to-report workflow.** Generated and exported a Warehouse dataset, inspected its mask, verified a local model, ran evaluation, opened Blind Spot Intelligence, downloaded a JSON report, generated a brightness variant, and downloaded its paired comparison.

## Real local inference and render checks

Real responses came from the local Q8_0 SmolVLM weights through the llama.cpp command-line runtime. Both models correctly answered **blue** on the image probe. These results are small test samples.

| Dataset or variant | Local model | Correct / scored | Provider errors |
| --- | --- | --- | --- |
| Kitchen & Household | SmolVLM 256M | 2 / 4 | 0 |
| Board Games & Patterns | SmolVLM 256M | 2 / 5 | 0 |
| Warehouse crate pair | SmolVLM 256M | 1 / 2 | 0 |
| Warehouse crate pair | SmolVLM 500M | 1 / 2 | 0 |
| Warehouse baseline | SmolVLM 256M | 2 / 3 | 0 |
| Warehouse brightness variant | SmolVLM 256M | 2 / 3 | 0 |

A separate run against the frozen crate-pair export reproduced the same result. Both models answered **no** twice, correctly answering the second image only.

Blender 4.5.10 rendered one 640 × 400 Warehouse scene on CPU and one on OptiX with the same seed. Each produced four verified questions. Both datasets exported successfully, and every exported PNG decoded at the expected dimensions. The complete checks took 32.2 seconds on CPU and 23.1 seconds on OptiX in this session.

## Archives and restored workspaces

- Verified the CRC of all 10 ZIP archives. Recalculated SHA-256 and decoded 39 images across the five dataset archives with image manifests.
- Extracted both saved workspace archives into isolated directories. Both passed SQLite integrity and foreign-key checks. The original demo reopened with four datasets and four completed runs. The Track 2 demo reopened with three datasets and four completed runs. Every dataset exported again through the application.

## Remaining verification

- The native Windows HTTPS launcher check stopped during Git OpenSSL initialization in this environment. Direct loopback sockets were also blocked with Windows error 10013. The browser/API model-selection check used in-process request routing. The Windows launcher and socket-based local model server were outside that fresh end-to-end run.
- Google Gemini, OpenAI, and Anthropic were covered through local provider fixtures. Live hosted inference, Docker, and public deployment were outside this local QA run. The user reported their connection working in their Windows session.
- Starlette emitted its existing TestClient deprecation warning. The README’s local setup paragraph still describes browser key entry as unavailable. Hosted HTTPS key entry is supported and covered by the tests above.
