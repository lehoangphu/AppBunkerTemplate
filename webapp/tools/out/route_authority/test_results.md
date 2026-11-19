# Fate Reader — route authority wiring: test results

- charts: **7**, both flag states each
- report build errors: **0**
- PDF errors: **0**
- flag-off PDF byte-identical to the pre-wiring path: **True**
- flag-on output equals the frozen NEW build: **True**
- config / report / PDF agree on the pipeline: **True**
- cache keys distinct across pipelines: **True**
- old cache key unchanged by the wiring: **True**
- rollback 0 → 1 → 0: **True** (OLD_REPORT → NEW_FRAMEWORK_V1 → OLD_REPORT)
- semantic drift: **False**
- mutations killed: **8/8**

## Smoke matrix

| chart | case | flag OFF report | flag ON report | flag OFF PDF | flag ON PDF |
| --- | --- | --- | --- | --- | --- |
| A | main fixture | OLD_REPORT | NEW_FRAMEWORK_V1 | OLD_REPORT | NEW_FRAMEWORK_V1 |
| B | previous missingRequirements case | OLD_REPORT | NEW_FRAMEWORK_V1 | OLD_REPORT | NEW_FRAMEWORK_V1 |
| C | VCD candidate | OLD_REPORT | NEW_FRAMEWORK_V1 | OLD_REPORT | NEW_FRAMEWORK_V1 |
| D | Tý/Tỵ regression | OLD_REPORT | NEW_FRAMEWORK_V1 | OLD_REPORT | NEW_FRAMEWORK_V1 |
| E | opposite sex / other year | OLD_REPORT | NEW_FRAMEWORK_V1 | OLD_REPORT | NEW_FRAMEWORK_V1 |
| F | Tuần/Triệt candidate | OLD_REPORT | NEW_FRAMEWORK_V1 | OLD_REPORT | NEW_FRAMEWORK_V1 |
| G | source-pending configuration | OLD_REPORT | NEW_FRAMEWORK_V1 | OLD_REPORT | NEW_FRAMEWORK_V1 |

## Mutations

| id | claim | killed |
| --- | --- | --- |
| M1 | the flag changes /config but not the report route | yes |
| M2 | the page switches but the PDF stays OLD | yes |
| M3 | the PDF switches but the served report stays OLD | yes |
| M4 | the client chooses the pipeline | yes |
| M5 | a NEW build failure silently falls back to OLD | yes |
| M6 | an OLD cache entry is served after switching ON | yes |
| M7 | a NEW cache entry is served after rolling back OFF | yes |
| M8 | semantic_snapshot_id changes merely because the flag changed | yes |
