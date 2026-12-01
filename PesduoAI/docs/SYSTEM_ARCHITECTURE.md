# System architecture

FastAPI provides the versioned local API and serves the built React frontend from the same origin. The app binds to 127.0.0.1 with trusted-host and mutation-origin checks, an offline API schema, a browser content security policy and explicit resource paths. The app assumes one user. An operating-system lock prevents two worker pools from scheduling against the same workspace.

Dataset configuration feeds seeded scene generation. The selected renderer returns the visible instance raster and isolated footprints. Question programs query that metadata. Validation independently checks files, semantics and expected answers before publishing a frozen dataset. A local adapter sends only question text and RGB bytes over loopback. Scoring and analysis read separate persisted responses. Variants preserve their parent lineage and pair with the same original question programs.

Jobs executes one bounded operation at a time and records actual progress in SQLite. Six operations can be queued or running together. Read-only UI requests remain available while rendering and inference run on the worker. The SQLite database and filesystem artifacts are wrapped by Store. Git excludes local results, binaries, caches and provider credentials.
