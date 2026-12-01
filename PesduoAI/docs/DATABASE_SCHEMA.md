# Local data store

SQLite uses WAL, foreign keys, transactional writes and schema version 1. Each API process holds an exclusive operating-system lock for its workspace. A process restart, after obtaining ownership, marks previously incomplete jobs interrupted.

| Table | Purpose |
| --- | --- |
| jobs | Job kind, stage, reported count, target ID and UTC times. |
| datasets | Frozen config and provenance. A parent foreign key links variants to original datasets. |
| scenes | Dataset/index keys with scene geometry, instance visibility, image and mask checksums, and question programs. |
| runs | Dataset foreign key, UTC time, scorer and serialized model and inference provenance. |
| responses | Unique question and response ordinal per run. Raw reply, score, outcome, usage, latency and sample references. |

Image files live outside SQLite at artifacts/dataset-id/scene-index. The API checks membership before serving them. Dataset metadata and scene membership commit in the same transaction. Evaluation verifies RGB integrity before inference. Archive export verifies all included assets. The demo ZIP contains an integrity-checked, checkpointed SQLite backup and only the artifacts referenced by its four benchmark datasets.
