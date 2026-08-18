# Fate Reader — NEW framework route authority wiring

**Verdict: ROUTE_AUTHORITY_WIRING_COMPLETE** · production flag **OFF (unset)**

## What changed

`FATE_READER_NEW_FRAMEWORK` used to change one thing: the `newFrameworkAuthoritative`
field of `/fate_reader/config`. `composition.build_report` had no production caller, so the
served reading was identical with the flag on and off — the flag described an intention
rather than selecting a pipeline, and a cutover taken on it could not have been verified.

- **`webapp/fate_reader/authority.py`** is new and owns the single routing decision
  (`active_pipeline`) and the single entry point (`build_authoritative_report`).
- **`POST /fate_reader/api/report`** is new: the server-owned answer to *which report is
  authoritative*, carrying the composed Sections 1–8 under `NEW_FRAMEWORK_V1`.
- **`POST /fate_reader/api/export-pdf`** now routes through the same router and, under NEW,
  recomposes the document from the chart instead of rendering the rows the browser posted.
  It answers with an `X-Fate-Reader-Framework` header so the pipeline of a served file is
  observable without opening it.
- **The cache** folds the active pipeline into its key, so no report can cross the boundary.
- **The page** reads `reportComposition.activePipeline` and renders what it is told; it does
  not compute the routing decision.

## Evidence

- report routes using the router: /fate_reader/api/report, /fate_reader/api/export-pdf
- report routes not using it: none
- smoke matrix: 7 charts × 2 flag states, 0 build errors, 0 PDF errors
- flag OFF is byte-identical to the pre-wiring path: True
- flag ON equals the frozen NEW build: True

## Final state

The switch is wired and **off**. Production behaviour is unchanged: `FATE_READER_NEW_FRAMEWORK`
is unset on the App Service, so every reader is served `OLD_REPORT`. No cutover was performed
in this task.

**Recommended next action:** Rerun the existing CONTROLLED NEW FRAMEWORK CUTOVER prompt unchanged.

