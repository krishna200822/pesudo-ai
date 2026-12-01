# Pesduo AI

**An image-based benchmark for testing what vision models can see and reason about.**

Our Innodata Track 2 project generates controlled visual scenes, calculates answers from scene geometry and instance masks, and checks how vision models respond. Each evaluation records the question, expected answer, raw model response, score, and latency. The judging demo shows how moving a single crate can change the correct answer while a model keeps giving the same response.

## Meet the team

We built Pesduo AI to make visual model failures easy to reproduce, inspect, and explain. Our team members are **Krishna Sahu** (team leader), **Mansi Sharma**, **Ramraj Dangi**, and **Shivraj Dangi**.

## What you can do

| Feature | What it does |
| --- | --- |
| Dataset Studio | Generate seeded datasets, inspect ground truth and segmentation overlays, and export images and their manifest as a ZIP. |
| Model Laboratory | Verify local SmolVLM models or connect an authorized OpenAI, Google Gemini, or Anthropic model from an HTTPS workspace. |
| Evaluation Center | Run a verified model on a frozen dataset and inspect its raw and scored responses. |
| Performance Arena and Blind Spot Intelligence | Compare models on the same questions and inspect recurring errors, coverage, and latency. |
| Warehouse research labs | Test brightness, noise, blur, and occlusion against the original scene. |
| Research Reports | Download JSON and CSV reports with run settings, scores, and question-level evidence. |

**Fast Mode runs on CPU** for all three families. Warehouse & Logistics covers inventory and spatial relationships. Kitchen & Household adds object containment on a tray. Board Games & Patterns checks positions, neighbors, and consecutive tokens on a labeled grid. Warehouse also supports optional Realistic mode with Blender.

## Set up on Windows

Use Windows x64, **Python 3.12**, and **Node.js 24** with npm. Chrome is used for the browser tests. Open PowerShell in the `PesduoAI` source directory. The source code, dependency manifests, and tests are in the [PesduoAI directory](PesduoAI/).

### First launch with both local models

```powershell
.\Start-Pesduo.ps1 -Bootstrap -ComparisonModel
```

The first launch installs the Python and frontend dependencies, builds the web app, and downloads the local model runtime and weights. Open the workspace when the server is ready and keep the PowerShell window open. [Local workspace at port 8010](http://127.0.0.1:8010/)

### Other launch options

```powershell
# Run both local models using the files downloaded during setup.
.\Start-Pesduo.ps1 -ComparisonModel

# Install and run Fast Mode without setting up a model runtime.
.\Start-Pesduo.ps1 -Bootstrap

# Install and run the optional Blender renderer on CPU.
.\Start-Pesduo.ps1 -Bootstrap -Blender -RenderDevice CPU
```

The launcher defaults to `var/workspace` for datasets and evaluation results. Use `-DataDir` for a separate workspace, `-Port` if 8010 is in use, or `-Python` with the path to Python 3.12 if the launcher cannot find it. Stop the server with **Ctrl+C**.

### Open the saved judging workspace

Extract the workspace archive into a separate folder. After completing installation, pass the extracted **`workspace`** folder to the launcher. Omit `-ComparisonModel` to browse the saved results without launching the models. [Saved Track 2 workspace](Demo/pesduo-track2-workspace.zip)

```powershell
.\Start-Pesduo.ps1 -DataDir 'C:\path\to\extracted-demo\workspace' -ComparisonModel
```

## Run the judging demo

1. Open **Judging Demo** and click **Generate judging pair**. Inspect the two warehouse images and their verified answers.
2. In **Model Laboratory**, click **Verify image input** for `smolvlm-256m` and `smolvlm-500m`.
3. Return to the judging pair, click **Evaluate this pair**, and run the two-question dataset once with each model.
4. Open **Compare both models** to inspect the paired scores and raw replies. Download the comparison as JSON.

In the recorded example, the crate moves from left of the cone to right of it, so the expected answer changes from **yes** to **no**. Both local models answered **“No.”** for both images and scored **1 out of 2** on that pair. [Recorded comparison](Reports/pesduo-crate-comparison.json) · [Crate-pair dataset](Datasets/pesduo-crate-move.zip)

## Connect a hosted model

For the Windows HTTPS preview, complete the app setup first. Open the launcher from the same folder as the `PesduoAI` directory. It uses Git for Windows and Chrome. Keep the launcher window open and use the Chrome window it starts. [Start the HTTPS Model Lab](Start-Pesduo-Model-Lab.cmd)

1. In **Model Laboratory**, select the provider and enter its exact vision model ID and API key.
2. Set **Authorized requests** to cover the connection test and the evaluation questions. For example, **2** authorizes one image probe and one question. This preview allows up to **6** requests per connection.
3. Check the authorization box and click **Test Connection**. The app sends a small image question to the selected model.
4. Once the card shows **Verified** and at least one request remains, click **Open evaluations** in the same browser session. Select a dataset and the model, then set the maximum question count and run the evaluation.

Provider credentials are held in memory for that browser session. [Provider configuration and private deployment](PesduoAI/docs/CLOUD_DEMO.md)

## How the code works

1. **Generate.** A seed and scene configuration determine objects, positions, and question programs. Fast Mode renders RGB images and per-object masks from the same geometry.
2. **Validate.** The validator reads the masks, checks visible areas and spatial relations, and re-executes each question program to calculate its expected answer. Samples that fail validation are quarantined.
3. **Freeze.** The app stores the dataset configuration, questions, expected answers, and artifact checksums. A new build or linked variant receives its own dataset ID.
4. **Evaluate.** The inference adapter sends the image and question to the verified model. The backend records the raw response, latency, and any request or parsing failure.
5. **Score and compare.** The scorer checks supported exact answers and aliases. Run reports state how many questions were eligible and scored. Head-to-head comparisons use the common scored questions from compatible runs.

The frontend uses **React, TypeScript, and Vite**. **FastAPI** serves the API and the production frontend. **SQLite** stores workspace metadata and job results, with image artifacts on disk. The local models run through **llama.cpp**. [Architecture](PesduoAI/docs/SYSTEM_ARCHITECTURE.md) · [API contract](PesduoAI/docs/API_CONTRACT.md)

| Code entry point | Responsibility |
| --- | --- |
| [`frontend/src/main.tsx`](PesduoAI/frontend/src/main.tsx) | App shell and page routes. |
| [`frontend/src/models.tsx`](PesduoAI/frontend/src/models.tsx) and [`evaluations.tsx`](PesduoAI/frontend/src/evaluations.tsx) | Model connection, verification, run setup, and response inspection. |
| [`pesduo/api.py`](PesduoAI/pesduo/api.py) | App lifecycle, routes, workspace setup, and request handling. |
| [`warehouse.py`](PesduoAI/pesduo/warehouse.py), [`new_families.py`](PesduoAI/pesduo/new_families.py), and [`rendering.py`](PesduoAI/pesduo/rendering.py) | Seeded scene generation and renderer selection. |
| [`truth.py`](PesduoAI/pesduo/truth.py) and [`datasets.py`](PesduoAI/pesduo/datasets.py) | Answer calculation, validation, artifact storage, and dataset ZIPs. |
| [`model.py`](PesduoAI/pesduo/model.py) and [`connections.py`](PesduoAI/pesduo/connections.py) | Local inference and hosted model connections. |
| [`evaluations.py`](PesduoAI/pesduo/evaluations.py), [`scoring.py`](PesduoAI/pesduo/scoring.py), and [`analysis.py`](PesduoAI/pesduo/analysis.py) | Evaluation jobs, scoring, comparisons, and reports. |
| [`labs.py`](PesduoAI/pesduo/labs.py) and [`perturbations.py`](PesduoAI/pesduo/perturbations.py) | Controlled warehouse variants and paired analysis. |

## Run the checks

From the `PesduoAI` directory after setup, install the development dependencies and run the backend checks and frontend build.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m ruff check pesduo tests scripts
.\.venv\Scripts\python.exe -m ruff format --check pesduo tests scripts
.\.venv\Scripts\python.exe -m pytest -q
Push-Location frontend
npm run build
Pop-Location
```

For the browser suite, start the app with both local models and a separate test workspace in one PowerShell window.

```powershell
.\Start-Pesduo.ps1 -ComparisonModel -Port 8015 -ModelPort 8095 -ComparisonPort 8096 -DataDir .\var\browser-test
```

In a second PowerShell window, from the source directory, run the tests against the local service.

```powershell
cd frontend
$env:PESDUO_TEST_URL = 'http://127.0.0.1:8015'
$env:PESDUO_LIVE_MODEL = '1'
$env:PESDUO_TRACK2 = '1'
npm run test
```

The automated hosted-provider checks use test fixtures. The recorded judging comparison uses real local inference. See the project reports for the detailed test coverage and remaining deployment limits. [Local QA report](Reports/PesduoAI-local-QA-report.md) · [Detailed test report](Reports/TEST_REPORT.md) · [Known limitations](Reports/KNOWN_LIMITATIONS.md)

## Submission files

| Directory | Contents |
| --- | --- |
| [PesduoAI](PesduoAI/) | Backend, frontend, tests, dependency manifests, and deployment configuration. |
| [Reports](Reports/) | Recorded evaluations, comparisons, QA, and known limitations. |
| [Datasets](Datasets/) | Dataset ZIPs with RGB images, masks, and question manifests. |
| [Demo](Demo/) | Saved workspaces, screenshots, and sample Warehouse renders. |

The procedural warehouse asset kit is available under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). Blender and the local model weights retain their respective upstream licenses. [Blender license](https://www.blender.org/about/license/) · [SmolVLM 256M model card](https://huggingface.co/ggml-org/SmolVLM-256M-Instruct-GGUF) · [SmolVLM 500M model card](https://huggingface.co/ggml-org/SmolVLM-500M-Instruct-GGUF)
