# Fate Reader — rebuild spec

An interactive Vietnamese **tử vi** (Tử Vi Đẩu Số / Zi Wei Dou Shu) reader. A user enters their birth
date, time (hour **and** minute) and gender — by typing or by voice — confirms or edits it, then gets
a computed twelve-
palace chart with a plain-language summary to verify it is theirs, an AI reading that summarises six
life aspects and expands each to a deep detailed interpretation, a reading of every đại vận, and an
"Đối thoại với AI" panel to ask questions about the chart.

The whole interface is **bilingual — Vietnamese by default, English optional** — via a two-button
language selector (Tiếng Việt / English) at the top-left of the hero; the choice persists in
`localStorage` and is sent to the server on every AI call so the readings come back in the chosen
language. The same selector is present on the V2 reading page and limits its new shared dictation
controls to the selected recognition language, avoiding an English/Vietnamese auto-detection result
that disagrees with the reader's chosen display language. Voice input gives **immediate on-screen feedback**
(listening / the heard text / a clear error) so a mic press is never silent.

This document describes the app in enough detail to rebuild it from scratch. It is mirrored to
`%OneDrive%\Phu\g\copilot\docs\fate_reader.md`; keep both identical when behaviour changes.

## File map

```
webapp/fate_reader/
  __init__.py                       # blueprint (/fate_reader), index route, registers the API
  api.py                            # JSON API: /config, /speech/token, /api/chart, /api/translate, /api/interpret, /api/interpret/group, /api/dai-van, /api/dai-van/periods, /api/dai-van/part, /api/dai-van/detail, /api/synthesis, /api/validate, /api/chat, /api/voice, /api/share-email, /api/report, /api/export-pdf, /api/saved (incl. .../<id>/progress), /api/compare-targets, /api/compare, /api/compare/detail
  authority.py                      # ROUTE AUTHORITY — the ONE place that decides which report pipeline is served. active_pipeline() is the single reader of FATE_READER_NEW_FRAMEWORK for routing purposes (api.py re-exports the two names as aliases, never a second decision), and build_authoritative_report() is the single entry point every user-facing report path goes through: /api/report for the page and /api/export-pdf for the file, so the two can never end up on different pipelines. The OLD pipeline is passed IN as old_document rather than reimplemented, which is what makes flag-off output provably the pre-wiring code path. Fails CLOSED under flag ON — AuthorityError, never a silent fall back to OLD_REPORT, because a hidden fallback makes authority unverifiable and rollback is a visible flag instead. Carries no astrology: semantic_snapshot_id and provenance_hash are untouched and the flag is deliberately not folded into them
  mailer.py                         # Azure Communication Services email (ACS_EMAIL_*) for the "share by email" panel; separate ACS resource from MeetingApp's chat/calling
  pdf.py                            # the PDF renderer behind /api/export-pdf (fpdf2 + the embedded DejaVu font). Rows are prefixed with marks it draws as styling: ▸ card title, ▹ block sub-heading, ★ card headline, ¶ prose paragraph, ◆/◈/◇/◊ the tinted Nói gọn panel, anything else a bullet. `stamp: False` moves the ruleset stamp off the cover (the reader's export carries it under Phương pháp & nguồn instead)
  board.py                          # 0.3 as a LÁ SỐ rather than a list of twelve boxes: the conventional 4x4 form, palaces placed by BRANCH (never by palace order) with the thiên bàn in the middle four cells. Positions and labels only — it computes no astrology. ĐV. is read straight out of chart.daiVan[current].hanPalaces, LN. rotates this chart's OWN ring onto luuNien.menhBranch (read off the chart, so it cannot disagree with the engine about palace order), and every star's ngũ hành colour and its cát/hung column come from star_traits (a stored table), never from anything this module works out. Guarded by tools/check_fate_reader_board.py
  user_pdf.py                       # THE EXPORT IS THE PAGE: composes the PDF document from UserReading.user_payload() — the same object the browser renders — in the same order fate_reader_user.js paints it. Cards are written opened (the deep body, not the collapsed face, because on screen the two are alternatives), nothing the page does not render is added, and prose stays prose. Guarded by tools/check_fate_reader_pdf_matches_page.py. build_document_v2() is the same rule under READING_STRUCTURE_V2, where the page holds only what the reader has opened: it walks the overview payload and splices in ONLY the nodes named by openNodeIds/openTopicIds, so an unopened (or re-collapsed) node is absent from the file. Guarded by tools/check_fate_reader_pdf_v2_matches_page.py and tools/check_fate_reader_v2_export_ui.py
  lunar.py                          # solar -> lunar conversion (Hồ Ngọc Đức), year/day can-chi, solar longitude (by date, and by Julian date for solving term instants)  tuvi.py                           # the chart engine: palaces, stars, cục, đại vận, tứ trụ, ngũ hành. Owns TWO độ sáng tables, kept apart on purpose: VI_THAI_THU_LANG_v1.0 for the 14 chính tinh (14×12, no empty cell, pinned to an author and a work) and, for phụ tinh, FR_AUX_POSITIONAL_STRENGTH_v1.0 for four sát tinh (product-chosen, SOURCE_PENDING, never LOCKED) plus VI_THAI_THU_LANG_AUX_v1.0 for six more (PARTIALLY_VERIFIED, two bands, same work as the chính tinh table). Each has a comparison column that is shown and never read
  aux_stars.py                      # the interpretation registry for all 90 auxiliary stars: one atomic core meaning per star projected into twelve palaces, a functional role (SUPPORT/PRESSURE/MODIFIER/CONTEXT) that is deliberately not the cát/hung column, both expression halves always, declared boundaries, per-axis overrides, and — since the positional-strength work — by_state, which conditions those two halves on the độ sáng band while leaving core untouched
  aux_star_positional.py            # the positional-strength classification of all 90 auxiliary stars, and nothing else: ADOPTED (4) / CONTESTED (8) / NOT_APPLICABLE (78), five structural reasons, and a selftest proving the table in tuvi.py grades exactly the adopted set at exactly the branches each of those stars can actually reach
  relations.py                      # CANONICAL EARTHLY BRANCH RELATIONS: the one table for quan hệ địa chi — lục hợp / lục xung / tam hợp / lục hại / tương hình (tam hình, vô lễ, tự hình) / tương phá — with a declared precedence, a participants[] group model (1–3 branches, so tự hình and tam hình are expressible), directed edges where the doctrine has them, MEMBERSHIP / PARTIAL / COMPLETE formations evaluated against named occurrences, a versioned + content-hashed registry contract (35 groups, counts asserted), and the two questions kept apart: resolve_pair_relations (membership) vs resolve_group_status → RelationGroupMatch (completion on DISTINCT members, delegating to formation_for so there is one completion algorithm). Consumers read view()/relation_codes(), never the headline alone. Imports nothing but the branch names, so every layer can read it
  periods.py                        # the CANONICAL PERIOD: PeriodRef, the one source of every age→year span. TUVI_DECADE runs on tuổi mụ (birth_year + age − 1) and is refused at construction unless it covers exactly 10 ages and 10 years; BAZI_LUCK_PILLAR runs on decimal solar-term age and is a different type, so the two clocks can never be printed into one range
  canon.py                          # the CANONICAL FACT LAYER: locked, structured facts with stable fact_ids — star_position, flanked_branch (geometry only, refuses a palace name at construction), palace_mapping (the only family that names a palace, one per layer, via the one resolver), branch_relation (re-exports relations.py as the canonical API; every fact carries its layerSignature/mixedLayer and its groups' completion status), void_position, transformation — plus pillar_relations (what a chi is to the tứ trụ, the answer that did not exist), transformation_label (the only thing allowed to join a hóa to a star) and report_snapshot (one immutable, content-addressed ReportCalculationSnapshot per report)
  snapshot.py                       # PHASE 3C — the UNIFIED SEMANTIC SNAPSHOT and the three identities: UnifiedSemanticSnapshot composes all eleven deterministic components (input identity, chart facts, foundation, palace contexts, palace states, Pattern V2 results, star families, descriptive configurations, qualification observations, Bát Tự, periods) and derives semantic_snapshot_id from their hashes — so a layer that used to merely REFERENCE the snapshot now helps decide it. Keeps three identities apart: semantic_snapshot_id (what the chart MEANS), provenance_hash (what evidence supports it — source ids, status, edition, page) and report_build_id (semantics + provenance + composition/narrative/renderer versions). Canonical serialisation strips identity keys at any depth and neutralises snapshot-scoped addresses, so the id is provably not an input to itself; build(verify_binding=True) asserts it. Also owns bazi_snapshot() — Bát Tự had no snapshot object at all before this — plus identity_policy() and migration_map()
  relevance.py                      # PHASE 3D — the DETERMINISTIC RELEVANCE ENGINE, a SELECTION layer and nothing else: 24 canonical section ids, a versioned SectionDependencyDefinition registry (primary/supporting cung, required foundation facets, allowed ontology types, allowed layers, period scope, Bát Tự domains, rules, authority) so dependencies are data rather than prose scattered through prompts, RelevanceRecord (five categorical rungs PRIMARY → DIRECT → STRUCTURAL_SUPPORT → CONTEXTUAL → DIAGNOSTIC and NO score field at all), SectionRelevanceSet with every exclusion carrying one of six reasons, and a four-state completeness so a missing required cung is ERROR rather than a thin COMPLETE. Selects from UnifiedSemanticSnapshot only — it places no star, rotates no palace, derives no tam hợp, computes no tứ hóa and never touches Bát Tự. Ranking reads ONLY which facet of which cung a fact came from; interpretation_lint() walks this module's own AST and fails if it ever reads brightness, tứ hóa polarity, cát/sát, Tuần–Triệt, qualification status or Bát Tự strength. Emits relevance_debug.json / .md and nothing user-facing
  foundation.py                     # PHASE 1 — the foundation facts SECTION 2 rests on: YinYangProfile (âm/dương × giới tính → chiều đại vận), MenhCucRelationFact (the 25-pair ngũ hành matrix), TuViTrangSinhFact (the cục-keyed twelve-stage ring, kept a *different type* from the Bát Tự one), the ContextFacet status vocabulary (PRESENT / ABSENT / NOT_APPLICABLE / NOT_EVALUATED / SOURCE_PENDING) and NatalFoundationContext. References canonical facts; copies none. Also the single source of the Cục → Trường Sinh start table that tuvi.py imports
  section2.py                       # PHASE 1 — "Nền tảng tổng thể" as a four-part section built from those facts, each clause carrying a claim
  palace_context.py                 # PHASE 2 — the READ MODEL for reading one cung: PalaceRef, LayerScope, PalaceFacet, BorrowedStarFact, PalaceReadingContext (bản cung / tam hợp / xung chiếu / giáp cung / tứ hóa / Tuần–Triệt / mượn sao / cách cục), PalaceContextCompleteness and NatalPalaceContextSet (exactly twelve). Cites canonical fact ids, recomputes nothing, and keeps the Tử Vi palace trine a different type from the Bát Tự branch tam hợp
  patterns.py                       # PHASE 3A — the PATTERN ENGINE: PatternDefinition (a versioned, hashed registry of cách cục with source_id/authority/source_status), PatternMatch (required vs actual stars, typed palace geometry, layer, resident vs borrowed, affected palaces, COMPLETE/PARTIAL/ABSENT and a qualification_status that may only ever be NOT_EVALUATED), NatalPatternSet (one match per cách per chart) and PatternRegistryManifest (what is scanned, what is SOURCE_PENDING, what is out of scope). Detects existence only: a brightness, a Tuần/Triệt or a tứ hóa fact cannot enter a match at all — that is Phase 3B. Reuses Phase 2's flank and vô-chính-diệu facts rather than writing a second resolver
  pattern_registry_v2.py            # SOURCE LOCKING S2.6 — FR_PATTERN_REGISTRY@2.0, the corrected ontology IN PRODUCTION: ConceptV2 (concept_id, ontology_type, variant, school, geometry, target/branch constraints, source status, migration_from_v1, status) across NAMED_PATTERN / FLANK_PATTERN / STAR_FAMILY / DESCRIPTIVE_CONFIGURATION / PALACE_STATE / TRANSFORMATION_PATTERN / PATTERN_FAMILY, the TRANSFORMATION_PATTERN_MUST_USE_ACTIVE_TU_HOA_SCHOOL policy enforced at construction, and LEGACY_MIGRATION covering all 17 V1 ids with production_reachable=False. V1 is NOT mutated — patterns.py keeps @1.0 for migration and regression comparison
  pattern_engine_v2.py              # SOURCE LOCKING S2.6 — the V2 evaluator: four record types where V1 had one. PatternMatch (reused unchanged, named patterns only, so Phase 3B.1 needs no change), StarFamilyMatch, DescriptiveConfiguration and PalaceStateRecord. Subclasses PatternEngine for its READER, never its registry: one place turns a fact id into a star code, and geometry still comes from Phase 2's flank / vô-chính-diệu facts and relations.py. The one thing V2 adds to detection is an ANCHOR — every named concept is tied to cung Mệnh, and a board whose Mệnh cannot be located returns ABSENT rather than falling back to V1's unanchored scan
  qualification.py                  # PHASE 3B.1 — the QUALIFICATION SOCKET, with no doctrine in it: ObservedPatternIngredient (a canonical fact re-presented as an ingredient of exactly one PatternMatch — brightness, tứ hóa, Tuần/Triệt, thế giáp, sao mượn, sao đồng cung), UnresolvedQualificationIngredient (kept, never dropped: a dropped ingredient is indistinguishable from one that was never there), PatternQualificationRule (executable only when source_status=VERIFIED, and the shipped registry is EMPTY — Phase 3B0 found 0 sourced rules), QualificationEffect (impossible to build without a rule, its inputs and its sources) and PatternQualification (SOURCE_PENDING or NOT_APPLICABLE only). Refuses NO_DOCUMENTED_EFFECT by name, any number or tally, and any cross-layer ingredient; cannot change a PatternMatch completeness
  pattern_sources.py                # SOURCE LOCKING S2 — the PROVENANCE LEDGER for pattern definitions, and the mechanism that makes the S1 category error unrepresentable: adds the PATTERN_DEFINITION scope to sources.py (rather than a second scope system), PatternDefinitionEvidence (a record cannot even be constructed against a placement source), SourcedDefinition (UNKNOWN wherever a source is silent), the field-by-field comparison against the shipped registry and a status that is DERIVED — there is no field to write VERIFIED into. Reads patterns.py; nothing in the detection path reads it
  pattern_source_records.py         # SOURCE LOCKING S2 — the findings: one audit record per registry entry with its exact quoted propositions and sections, the edition candidates, and the school interactions. Data only; changing a finding never touches the mechanism
  pattern_ontology.py               # SOURCE LOCKING S2.5 — the ONTOLOGY and the decision layer: the seven categories one PatternDefinition was doing the work of (NAMED_PATTERN / STAR_FAMILY / PALACE_STATE / DESCRIPTIVE_CONFIGURATION / FLANK_PATTERN / TRANSFORMATION_PATTERN / PATTERN_FAMILY) with a contract each, ConceptDecision, the PatternDefinitionVariant schema (one definition = one doctrinal variant, never a union of schools), the V1→V2 migration record, ProductDecision (a question with a recommendation attached), and shadow_evaluate — which reads production PatternMatches and can never write one. Design only: a lint forbids any production module from importing it
  pattern_ontology_records.py       # SOURCE LOCKING S2.5 — the design: one decision per V1 concept, the FR_PATTERN_REGISTRY@2.0-DRAFT entries, the migration map, nine product decisions with recommendations, the edition decision and the tứ hóa school policy. Data only
  claims.py                         # APPROVED + REJECTED CLAIMS and the [[CLAIM:id]] token layer: a technical clause is engine-authored and substituted by a deterministic renderer, so it is never parsed back out of prose. Every clause traces to exactly one claim_id with its fact_ids, rule_id, layer_signature and snapshot_id; every refusal carries violation_code, reason, section and (where one exists) the approved replacement that must appear instead. Since Phase 3A.5 it also owns the PATTERN claim kind — the only licence to name a cách cục — plus the document audit that removes an unlicensed one from an export
  synthesis.py                      # the ruleset layer: module source table, cycles and palace maps (a palace name is DERIVED, never stored), machine-readable propositions, the whitelist of named interaction rules (each with output_type, allowed_conclusions and exceptions), the canonical state of every contested combination, the synthesis licence that enforces "two facts need a rule" in code, transformation records keyed by source_cycle_id, the provenance trace, the three palace tokens, the reader-facing basis appendix, and the narrative validator
  layers.py                         # the two ten-year objects as two TYPES: ZiWeiPalaceStem (ziwei_palace_stem) and BaziLuckPillar (bazi_luck_pillar), plus the guard that refuses the first wherever the second belongs
  bazi.py                           # the Bát Tự luck run: pillars from the month pillar, khởi vận from the solar terms, the prompt block, and the asserts (continuity in the 60 cycle, no repeated pillar, no "repeat" claim at this layer)
  ten_gods.py                       # BAZI_TEN_GODS_CANONICAL_v1.0 (LOCKED): all 100 (nhật can, thiên can) combinations materialised, keyed on a language-independent id, re-derived and verified at import, with no fallback — the only source of a thập thần label
  strength.py                       # BAZI_STRENGTH_CANONICAL_v1.0 (LOCKED): the 25-cell seasonal table (vượng/tướng/hưu/tù/tử) plus the three gates that grade a day master and a thập thần — the only source of the words vượng/nhược, and it refuses to hand one out without a strength_rule_id
  provenance.py                     # ANNUAL_PROVENANCE_CANONICAL_v1.0 (LOCKED): which data layer a conclusion about a YEAR was built from — FULL_ANNUAL_TUVI / PARTIAL_ANNUAL / DECADE_CONTEXT / BAZI_YEAR — as traceable claim records, and the refusal to promote one level to another
  render.py                         # the render gate: a document AST (blocks and clauses, each clause a premise, a conclusion or neither) plus the four structural faults a reading may not ship with — a conclusion with no premise, a dangling "nhưng", a heading with no body, a "cả bốn" with no antecedent. validate() is BUILD_FAIL; repair() is the deterministic runtime removal, and never writes a premise it does not have
  llm.py                            # Azure OpenAI gpt-5.6-luna: aspect summaries (whole-panel and per SUMMARY_GROUPS) + per-aspect deep detail + đại vận readings (whole-section, and per dai_van_overview_parts), chat, chart comparison (overview + đại-vận detail), voice-dictation cleanup; retries a busy model (429/5xx)
  cache.py                          # server-side cache (fate_reader_readings) + background pre-generation of the AI readings (which stands aside for a reader who is waiting) + "refresh" invalidation
  translate.py                      # English translation of a chart's Vietnamese strings (glossary + luna), for the English board
  speech.py                         # Azure AI Speech token minting for the chat's server-token voice dictation (key stays server-side)
  compare.py                        # deterministic tương hợp / xung khắc between two charts (pure maths)
  schema.py                         # the fate_reader_charts table (lazy, concurrency-tolerant; carries per-chart reading progress) and fate_reader_star_traits, the stored star catalogue behind 0.3's colours and its cát/hung columns
  star_traits.py                    # the AGREED ngũ hành + cát/hung of all 110 stars 0.3 can print. Fixed values, seeded into fate_reader_star_traits and read from there — never derived per render. Chính tinh elements are read from tuvi._STAR_ELEMENT so the board and the balance tally cannot disagree; a chính tinh and the vòng Tràng Sinh are deliberately trung tính. Degrades to the same values in code when the DB is down
  store.py                          # save/list/get/delete a user's charts, scoped by Google sub; list/read own+others' for comparison
  composition_registry.py           # PHASE 4A §2 / PHASE 4B §3 — the report's SHAPE as data, owned by the server: SectionSlot (REQUIRED / OPTIONAL / FUTURE, each migrated slot naming the relevance sections it composes from) and TopicSlot (stable topic_id, report number, display heading, and a REFERENCE to a Phase 3D relevance section — never its own palace list, because §4 forbids a second dependency registry). assert_client_selection / assert_client_topics let a client ask and never decide. A leaf module: it imports nothing from fate_reader, so snapshot.py reads it without a cycle, and its registry_hash() reaches report_build_id
  composition.py                    # PHASE 4A §3–§6, §22, §24, §25, §31, §32 — the composition records (ReportSection, Subsection, BaziCrossCheck, PlainSummary, CoreProfileSynthesis, ReportCompositionStatus), semantic_claim_id + SemanticClaimCatalogue (claim ids re-issued from the semantic snapshot by DUAL publication, both directions kept so audit history survives), a renderer that RAISES on an unknown token rather than deleting the clause, compose_narrative (reject → retry once → deterministic), and build_report
  section1.py                       # PHASE 4A §7 — "Dữ liệu lá số & cấu trúc"; echoes the snapshot and recalculates nothing
  section2_adapter.py               # PHASE 4A §8–§9 — brings Phase 1's section2.py into the composition without rewriting it
  section3.py                       # PHASE 4A §10–§15 — Mệnh, Thân, Phúc Đức, and a synthesis that is allowed to conclude nothing
  section4.py                       # PHASE 4A §16–§21 — cách cục & điểm nổi bật, with no qualification word anywhere
  topics.py                         # PHASE 4B §5–§30 — the ten TOPIC readings (tính cách, sự nghiệp, tài chính, tình cảm, gia đình, con cái, giao tế, điền trạch, sức khỏe, nội tâm) composed of claims: TopicReadingContext (a read model of ids only — there is nowhere in it to put a star), TopicConclusion (refuses any content that does not name its claims), TopicSectionStatus (COMPLETE / COMPLETE_FACT_ONLY / COMPLETE_WITH_SOURCE_PENDING / ERROR, where a missing PRIMARY palace is the only unusable state) and the TOPICS section builder. Calls NO model at all; reads every cung through the one PalaceReadingContext and every dependency through Phase 3D. Migrates no đại vận, no lưu niên and no PeriodRef — that is Phase 4C
  user_reading.py                   # USER_READING_MODE — the server-owned read model behind the progressive-disclosure UI: TopicDef/TOPICS (the card catalogue), TopicCard, UserReading, and the composers that turn one composed report into levels 1 and 2. Selects, groups, orders, summarises and re-words; decides nothing. Imports no LLM and makes no network call. Since USER_READING_V2 it also routes methodology out of levels 1–2 through user_copy and into the level-3 evidence block, and exposes level_entries()/level_1_2() so the lint and the audits share one definition of which level a string is on
  user_copy.py                      # USER_READING_V2 — the level 1–2 copy POLICY: eleven METHODOLOGY_MARKERS naming implementation concepts (fact counts, the dependency frame, layer mechanics, ruleset status, engine words), DOMAIN_TERMS as the §18 guarantee that Tử Vi vocabulary is not engineering vocabulary, CENTRAL_NOTICES for the one sentence §9 allows to name the ruleset, and partition() which splits approved prose a SENTENCE at a time so a good opening line and the ruleset caveat that follows it can go to different levels. A detector, never a sanitiser: lint() reports and classifies (USER_RELEVANT / MOVE_TO_LEVEL_3 / FALSE_POSITIVE), it never edits a string
  cards.py                          # the three-level CARD projection: collapse() builds the level-1 face (headline, 2 sentences, one strength, one watch-out, one CTA) by SELECTING whole approved sentences and dropping them from the end until the card fits COLLAPSED_TARGET_WORDS; deep() builds level 2 whole (never level 1 subtracted, or a card whose reading is one paragraph expands to nothing); REPORT_LANGUAGE keeps the pointer, the central notice and any ruleset/version wording off a collapsed face. Writes no prose and truncates no sentence
  vocabulary.py                     # the presentation vocabulary, one table read in both directions: humanise() rewrites an engine token for a reader, scan() reports any token still present. Tables are taken from the engine's own canonical maps (synthesis, relevance, period_context, ten_gods), never a UI-local copy. Owns PRESENTATION_VERSION, which is presentation identity and deliberately NOT folded into semantic_snapshot_id
  structure_gloss.py                # one explanatory sentence per notable structure in 1.4 — what "tạo thế giáp tại cung Thiên Di", "đồng cung" or "vô chính diệu" DESCRIBES, plus what that palace is about (borrowed verbatim from product_synthesis.PALACE_FRAME). Keyed on the claim's KIND and its humanised text, never on the chart, so the same geometry always gets the same sentence. Says nothing about good/bad/strong/weak and attaches no meaning to a star — those need a named rule and a source, and this ruleset has neither. GLOSS_TEMPLATES declares every sentence it can produce. palace_flank_index()/restates_palace_flank() also identify §23's duplicate: the SAME flank approved twice, once by palace and once by the branch under it — keyed on the star pair as well as the branch, so two different pairs flanking one branch are never collapsed — and level 2 renders it once while the claim trace keeps both spellings
  reading_v2.py                     # READING_STRUCTURE_V2 — the life-axis reading composed on the server and loaded lazily: Khối 0, six overview cards, five axis cards, the timeline, and every deeper unit (axis, palace, Bát Tự dive, decade, year) as a NODE fetched on demand and bound to this reading's semanticSnapshotId. STRUCTURAL_SENTENCES declares every sentence it composes itself, so checks 48/59 can assert the complement — everything else is approved text
  deep_interpretation.py            # the DEEP INTERPRETATION layer over reading_v2: mechanism (why a tendency arises), the closed six-member interaction vocabulary (REINFORCES / LIMITS / CHANGES_EXPRESSION / CONDITIONS / TENSION / REDIRECTS), InterpretationTension (both sides, how it shows, when each side dominates, how they work together), expression conditions, the two sides of ONE structure, the development path and short technical anchors. Introduces no meaning — only a RELATIONSHIP between two meanings the chart already declared, and only when the chart declared both sides, so a frame rule can never hold up a tension and a firing missing its risk half yields no development. Every record carries supporting_rule_ids / supporting_claim_ids / affected_dimension / scope. DEEP_TEMPLATES is published through reading_v2.structural_patterns() so the no-invented-prose guard covers it unchanged; the narrative ships as body.chieuSau, a separate block, so the two-paragraph cap on a thesis stays exactly where it was. Also owns rhythm_arc() — §24's longitudinal synthesis for 1.5, comparing the current phase and the one either side by DOMAIN and theme — and maturation_licensed()/MATURATION_LICENSED_RULE_IDS, the §31 gate that stops a structure's two approved halves being relabelled "early" and "mature" when no rule and no temporal layer says they are. Part 3's period projection lives here for the same reason: period_projection() (what a đại vận brings forward out of the natal chart, what recedes, and the domain it now expresses through), period_move()/period_trajectory() (3.0's own reading — the presented span as one movement and where the reader stands in it), period_step() (how the current period differs from the one before and the one after) and year_in_period() (which part of the đại vận's emphasis the lưu niên continues, and what it adds). All five intersect with the chart's own dimensions, so a period can name only what the natal chart already declared
  fate_reader.md                    # this file
  causal_guard.py                   # the line between COMPOSING two meanings and claiming one ACTS ON the other. Two factors on one domain may be described as coexisting, reinforcing, parallel, in tension or conditioning each other's expression with NO per-pair rule; but "A giải / cứu / chế / phá / làm mạnh / làm yếu / triệt tiêu / thay đổi bản chất của B" is a third proposition neither approved meaning entails, and needs a named interaction rule. The idea was already in synthesis._SYNTHESIS_VERB_RE — what was missing is SUBJECTS: that guard's mention pattern is the four Tứ Hóa, so "Triệt giải Hóa Kỵ" and "Dưỡng kìm Địa Không" were both allowed. Takes its 110 subjects from star_traits.CATALOG (lục sát, Tuần/Triệt, Lộc Tồn, all twelve vòng Trường Sinh stages) plus the four hóa. Keeps diacritics rather than folding them, because giải folds onto giai and "giai đoạn" means phase — the folded matcher reported 62 causal claims on 32,433 correct strings and every one was a false positive. Masks factor names before the negation test, because "Địa Không" contains "không". Runs in product_safety and in synthesis's own §3 checks; licensed_pairs() reads the licence from fired named rules, so no chart means nothing is licensed
  templates/fate_reader/index.html  # the single-page UI (three steps)
  templates/fate_reader/user_reading.html  # the USER_READING_MODE shell (behind FATE_READER_USER_READING_UI, default off; carries the doorway, the reading, the save block and — at the foot — the #fru-export PDF/email block)
  static/css/fate_reader.css        # all styling, prefixed .fr-
  static/css/fate_reader_user.css   # styling for the user reading, prefixed .fru-
  static/js/fate_reader_user.js     # the user reading client (incl. the named loading checklist: makeSteps + the server's userReading.sectionPlan, one entry per feed section, ticked as each renders): renders what the server decided, fetches level 3 lazily with readingId binding, renders the level-3 method notes, and (at the foot of the reading) the PDF export + email block — the email attaches the same PDF the download produces
  static/js/fate_reader.js          # client logic: voice, flow, chart render, scheduled AI calls (progressive reading panels with a named loading-steps list), export, save, share-by-email and PDF export (one section picker + canvas-drawn chart PNG, shared as a File via Web Share)
  static/vendor/speech.sdk.bundle-min.js  # vendored Azure Speech SDK (classic browser bundle), loaded on demand for chat dictation
  static/fonts/DejaVuSans.ttf, DejaVuSans-Bold.ttf, LICENSE  # embedded in every exported PDF so Vietnamese renders (DejaVu Fonts License)

webapp/tools/
  check_fate_reader.py              # dev-only invariant checks for the engine (cung hạn direction, xung vs tam hợp, one hóa per layer, stem gating, Đẩu Quân, the pinned 14×12 độ sáng table, the Bát Tự luck run's continuity, the Tử Vi/Bát Tự type separation, the six cases every named rule owes, Rule 0, the five golden ruleset fixtures, the locked thập thần table, §3 over every i18n string the app ships, the locked strength ruleset — counts separated from verdicts, and no vượng/nhược without a strength_rule_id — the render gate (no block may conclude without a premise), the canonical fact layer's geometry/naming separation, the rule contract + combination states + synthesis licence, and §26 the zyzy audit: branch id uniqueness (Tỵ ≠ Tý), pillar-context relations, distinct-member group completion, layer signatures + mixed-layer DENY, PeriodRef spans, the appendix's definition/matches split, snapshot determinism, the ten filed sentences, ten mutations and a synthetic anti-overfit corpus); exits non-zero on failure
  fate_reader_dependency_report.py  # dev-only: the §1 provenance trace (--trace), what the ruleset refactor removed, what replaced it, every synthesis record for a chart, and every combination still returning NO_SYNTHESIS_RULE (--json for the machine-readable form)
  fate_reader_audit_artifacts.py    # dev-only: writes canonical_facts.json / approved_claims.json / execution_trace.json / snapshot.json for the audit fixture, so two builds are diffed as facts rather than as PDFs
  fate_reader_phase2_package.py     # dev-only: the Phase 2 review package — summary, schema, the fixture's twelve contexts, facet coverage, test + mutation results, the semantic diff against a baseline fingerprint (--fingerprint writes one), the open findings and the snapshot reference
  fate_reader_phase3a_package.py    # dev-only: the Phase 3A review package — the pattern registry and its manifest hash, every definition with its source status, the fixture's chart-level matches, the per-cung references, the twelve mutation results, corpus coverage (Mệnh on all twelve cells), the semantic diff against a baseline fingerprint, the findings and the snapshot reference; exits non-zero unless every acceptance criterion holds
  fate_reader_phase3a5_package.py   # dev-only: the Phase 3A.5 cut-over package — the pattern producer audit (every legacy detector, what it produced, and whether it still reaches production), the fixture's PatternClaims traced to their matches, the legacy/engine disagreements, the narrative diff split into expected corrections and unexpected changes, ten mutation results, and a REGENERATED FIXTURE PDF checked for unlicensed cách cục assertions
  fate_reader_phase3b0_audit.py     # dev-only: the Phase 3B0 doctrine audit — reads the ruleset and reports what a qualification rule could actually cite. Source inventory (0 of 6 modules page-locked), star classification (no cát/sát exists), brightness / tứ hóa / Tuần-Triệt / modifier audits, the four SOURCE_PENDING patterns, a legacy-prose inventory that separates prohibitions from assertions, the proposed PatternQualification schema and effect vocabulary, the Phase 3B test and mutation plan, the decision matrix and the GO/NO_GO. Changes no production logic and invents no page numbers
  fate_reader_phase4a_freeze.py     # dev-only: the pre/post migration FREEZE — semantic_snapshot_id, provenance_hash, report_build_id, component hashes, approved/rejected claim ids, the relevance registry hash and per-section completeness for three fixtures. Run before and after a composition phase; the diff IS the evidence that the astrology did not move (Phase 4A §1/§26, Phase 4B §2)
  fate_reader_phase4a_package.py    # dev-only: the Phase 4A cut-over package — OLD_REPORT vs NEW_FRAMEWORK_V1 over a corpus, the three identities, every technical line and whether a claim carries it, and what was withheld
  fate_reader_phase4b_package.py    # dev-only: the Phase 4B cut-over package — the same comparison for the ten topics, with per-topic completeness, resolved dependencies, Bát Tự slot state (SELECTED vs the eight correctly EMPTY_DOMAIN), the named conclusions each topic refused, and the frozen semantic identities PINNED rather than printed, so astrology drift exits non-zero as PHASE4B_BLOCKED
  fate_reader_final_cutover_audit.py # dev-only: the final NEW_FRAMEWORK cutover audit — every technical assertion read back out of the RENDERED PDF and traced to its claim, facts, rule and layer; fact accuracy, palace formula, ontology V2, qualification, interpretation, synthesis, Bát Tự cross-check, decade/annual, claim adoption, summaries, health safety, event prediction, provenance, identity, usability and repetition; a 600-chart build-robustness sweep, the deterministic-fallback rebuild, and a COMPUTED verdict. --selftest is the detector negative control (16 cases); --package DIR writes the 31-file review package. Never enables the flag
  fate_reader_hotfix_package.py     # dev-only: the cutover hotfix and its proof — --freeze captures every sweep chart's semantic_snapshot_id / provenance_hash / component hashes BEFORE a change, --package re-captures and diffs them (only "could not build" → "builds" is allowed to move), --sort-regression is §3's missing-requirement ordering cases including their behaviour against the pre-hotfix expression, and --assemble combines the regenerated audit and the hotfix package into one delivery with a DERIVED rerun verdict
  fate_reader_route_authority.py    # dev-only: the ROUTE AUTHORITY evidence package — serves the seven smoke charts through the real Flask app with FATE_READER_NEW_FRAMEWORK off and then on, and compares what came back: the report route and the PDF route both switch, /config agrees with both, flag-off PDFs are identical to the pre-wiring code path over every byte except the render timestamp, flag-on output equals the frozen NEW build (ids, section set, 8 sections, 10 topics, decade + annual), cache keys cannot cross the pipeline boundary, rollback runs 0 → 1 → 0 in one process, and routing mutations M1–M8 are killed. Writes the 14-file package and a COMPUTED verdict. Never leaves the flag on
  check_fate_reader_user_reading.py # dev-only: the PRESENTATION regression — that the user reading is a presentation layer. Binds the audit snapshot/provenance/framework, proves the presentation flag changes no semantics AND no content, zero engine tokens in reader text, no report internals in the payload, the §6 card set, evidence present but never open by default, the current period prioritised, and (since USER_READING_V2) zero unexplained methodology hits in levels 1–2, zero fact counts, Tử Vi vocabulary intact, no takeaway without claims, and every moved sentence landing in level 3. --grid N runs the build+lint sweep
  check_fate_reader_pdf_matches_page.py # dev-only: the EXPORT-FIDELITY regression — that the exported PDF *is* the reading on the page. Asserts the bands are identity + the feed's sections in the page's order + the closing note + the method sheet; that every string the page can render is in the file (661 on the fixture, by substring, since a collapsed card's short reading is one sentence of a deep paragraph); that no report section id or composition version leaks into the reading body (the method sheet is exempt, it is where they belong); and that the composed document renders and matches the route's bytes. The page-side extractor is written from the JS, not from user_pdf, so the check cannot pass by agreeing with itself
  check_fate_reader_export.py       # dev-only: the EXPORT regression on the routes — /api/export-pdf still renders after the builder was extracted, /api/share-email with attachPdf attaches THAT SAME document (asserted by size ratio, not byte equality: the report embeds a build timestamp), a missing renderer still sends the mail with pdfAttached:false, and a bad address is refused before anything is composed. Replaces mailer.send, so nothing is delivered and no ACS resource is touched. Verified under both OLD_REPORT and NEW_FRAMEWORK_V1, and under both presentations
  check_fate_reader_export_ui.py    # dev-only (Playwright, not in requirements.txt): the EXPORT regression on the PAGE, which is the half that actually broke — the block is absent on the doorway, present once a reading renders, and compareDocumentPosition proves it sits AFTER the card feed; clicking "Tạo file PDF" catches a real %PDF download; every input is >= 16px (the iOS focus-zoom floor); a bad address is refused in the page. Deliberately never clicks "Gửi email" — a check that mails somebody every run is a check people stop running
  check_fate_reader_pdf_v2_matches_page.py # dev-only: the same fidelity property for READING_STRUCTURE_V2, in BOTH directions. Asserts the bands are Khối 0 + the three parts + Khám phá Bát Tự + the method sheet in page order; that with nothing opened every collapsed face is present and the lines exclusive to a lazy node are NOT; that opening that node brings them in and swaps (not stacks) the collapsed face — asserted on the ★ row marker, since an axis's headline is drawn from its core theme and the words legitimately reappear in Luận giải; that a nested palace is in and its sibling is out; and that an invented node id composes nothing. Selectivity is stated per node relative to the file already composed, because two axes reading one chart legitimately share sentences
  check_fate_reader_v2_export_ui.py # dev-only (Playwright): the V2 export on the PAGE. Needs a server with FATE_READER_READING_STRUCTURE_V2=1. Proves the control is at the foot of the reading and hidden before one exists, the note field clears the 16px iOS floor, and — the instruction itself — that the posted openNodeIds goes [] -> ['axis:SELF'] -> [] as the reader opens and re-collapses one axis, with the downloaded file's size following it exactly (50,423 -> 55,842 -> 50,423 bytes on the fixture). A cached node that is off screen is out of the file
  check_fate_reader_board.py        # dev-only: 0.3 is a lá số and every label on it is the ENGINE's. Asserts the form (12 branches, one per cell, middle four free for the thiên bàn) and then the two geometries the board exists for, against the engine's own answers: the cell opposite Mệnh is its xungPalace and the cells at 120° are its tamHopPalaces. Then palace / Th.n / đại vận age / ĐV. / vòng Tràng Sinh are each compared with the chart they came from, every star is checked to belong to its palace, and every element and cát/hung is compared against star_traits.lookup() so the board can neither invent a colour nor drift from the stored catalogue (a star with no element FAILS). Then the columns: cát left / hung right with nothing misfiled, lưu tinh after the natal ones, the vòng Tràng Sinh only in the foot strip. With a base URL it also drives the page (needs FATE_READER_READING_STRUCTURE_V2=1 on that server): 12 cells, 12 two-column blocks, no star name without a frv2-el-* class, 12 coloured cung elements, no cell overflowing its track, 12 ages, the board scrolling rather than fitting 390px, the legend present, no page errors
  check_fate_reader_loading.py      # dev-only (Playwright, not in requirements.txt): the LOADING regression — that a reading load is a named, moving checklist rather than a spinner. STRUCTURE-AWARE: reads readingStructure.structure from /config and drives whichever page is actually served (V1 or V2), because asserting V1's selectors while V2 was authoritative made this file green against a page no reader was given. Drives a real load at 390x844 and asserts the whole plan is named while the first call is still in flight, no label names an internal stage (57), chart runs before reading, NEVER more than one entry is in progress at once, the box reaches the reading still carrying its ticks, every entry settles, the count climbs, the box goes only after the last entry moves, a level-2 detail click and a đại vận tick each produce a named step that settles (V2), the level-3 step is named after its card and reaches ready, the saved-profile route still builds one in BOTH clients (V2 has that doorway too, since READING_STRUCTURE_V2 shipped without it), and neither client assigns a bare "Đang tải…" anywhere. Records transitions with a MutationObserver, because the section entries settle in milliseconds and any sampler catches the list mid-cascade and calls a perfect load broken
  check_fate_reader_user_profiles.py # dev-only: the SAVED-PROFILE guard — that a signed-in reader can still keep a chart and get it back. Runs control by control over EVERY layout /fate_reader/ can serve (LAYOUTS), on the HTML the app actually serves for each, first asserting the page really is that layout; then the client is checked to drive the /api/saved endpoints that already existed rather than a second API of its own, and a live round trip proves the ownership rule — 401 signed out, 404 for a second account on open/rename/delete. Written because a presentation cutover removed this capability without removing any code, twice; made layout-agnostic after a third cutover removed it while this very guard passed, because it had pinned its own flag
    check_fate_reader_birth_minute.py # dev-only: the BIRTH-MINUTE guard — that the birth time can still be entered to the minute, and that the minute survives the round trip. Runs over EVERY layout /fate_reader/ can serve: the control exists, all 60 minutes are offered, it is grouped into the Giờ sinh field, the hour input keeps its id (every Playwright guard here fills #fru-hour), and its row is two fields wide rather than three — measured, because at a third of a 390px row the minute rendered with no digits visible. Then the server: accepted, echoed, defaulted to 0 when absent or "", 400 outside 0–59 and on nonsense, never a 500. The last check is the invariant the whole design rests on — two casts differing only by minute must be byte-identical, because a giờ boundary falls on a whole hour; if that ever fails the minute has become an astrology input and every cached reading and provenance stamp keyed on a chart is wrong rather than stale  fate_reader_user_content_pass.py  # dev-only: the USER_READING_V2 audit package — the interpretation coverage matrix DERIVED from claims.claim_class / interpretation_publishable (never from prose), the level 1 and level 2 content audits, the methodology move map (moved-from AND landed-in, because only the pair means it was moved rather than deleted), the Nói gọn and Bát Tự copy audits, the semantic diff, the N-chart sweep, and a COMPUTED verdict answering §22's bottleneck question. --baseline reads the V1 measurement so the before/after table is two measurements rather than one and a memory
  fate_reader_user_content_baseline.py # dev-only: measures USER_READING_V1's levels 1–2 with the V2 detector, run inside a detached worktree at the commit that shipped V1. Holds the detector constant and varies only the content, which is the only way the before/after table means anything
  fate_reader_user_content_screenshots.py # dev-only: the six §20 review screenshots and the browser-side acceptance counts. Not redundant with the server-side pass — the model is what the lint reads, the page is what a reader's eyes land on — and it asserts its own marker list is a SUBSET of user_copy.METHODOLOGY_MARKERS so the two cannot drift
  fate_reader_ux_screenshots.py     # dev-only: the seventeen-screenshot UX review package and the first-load visual metrics (visible lines, technical panels expanded, interactions to each destination)
  fate_reader_card_ui_screenshots.py # dev-only: the seventeen §30 card-UI review images and the BROWSER-side acceptance measurement — collapsed words and card height per card, panels open by default, and §32 read the way a reader meets it (scroll to the first card, is it whole and is the next one visible). The obvious version of that last check — is the first card on screen at scroll 0 — measures the header height instead, and failed for exactly that reason
  fate_reader_card_ui_package.py    # dev-only: the §36 card-UI review package — the information architecture, per-card metrics, the technical move map, the semantic diff (approved sentences vs rendered sentences, classifying anything missing as MOVED TO LEVEL 3 or LOST, because §4 allows the first and forbids the second), the mobile/desktop visual reviews, findings and a COMPUTED verdict
  check_fate_reader_deep_interpretation.py # dev-only: the DEEP INTERPRETATION guard. Word counts are what this pass must NOT be judged by, so it checks the two properties a padded reading cannot have — that every deepened section is RELATIONAL (a mechanism, an interaction or a tension, varying across a twelve-chart canary rather than one template with different nouns) and TRACEABLE (every tension, relation and development step names approved rule ids, and cites no rule the chart never fired). Also guards the four defects the pass itself introduced: a tension held up by a domain frame every chart shares, one factor named on both sides of a tension, the same structure read twice as "two sides" and as "development", and a template slot landing lower-case after a full stop — none of which any existing check could see. Asserts the two-paragraph thesis cap is still respected, so the depth block and that guard cannot be traded against each other
  fate_reader_deep_interpretation_package.py # dev-only: the §44 BEFORE/AFTER package for the review fixture. BEFORE is the same reading with the deep block removed, built in the same process — not a stored snapshot, which would drift silently and then show a "before" that never existed. Prints each §38 section's thesis, its synthesis block, and the machinery behind it (mechanism, every relation with its rule ids, every tension with the factors naming each side, development steps, technical anchors)
```

The app is **stateless for casting a chart** — the client holds the chart and posts it back on every
AI call, so any worker can serve any request. It gains **one optional stateful feature**: a signed-in
user can **save** a cast chart to their account (see [Accounts & saved charts](#accounts--saved-charts)),
which uses the shared PostgreSQL database via its own `fate_reader_charts` table. Everything else — and
the whole app when signed out or when the database is down — is unaffected. (The home launcher still
records opens in its own `home_` tables, as for every app.)

There is a second table, `fate_reader_star_traits`, and it holds something different in kind: not a
user's data but the app's own settled answer to "what is this star's ngũ hành, and is it cát or
hung?" (§0.3.1). It is seeded from `star_traits.CATALOG` and falls back to exactly those values when
the database is unreachable, so 0.3 keeps its colours and its two columns either way.

## Architecture

Two layers, deliberately separated:

1. **The chart is pure maths and always available.** `lunar.py` turns the Gregorian birth date into a
   lunar date; `tuvi.py` casts the whole chart from it with the classical "an sao" rules. Neither
   touches the network, so `/api/chart` never fails for want of a service. `canon.py` and
   `synthesis.py` sit on top of it and are pure maths too: the canonical fact layer freezes every
   technical datum, and the rule layer decides which of them may be joined into a conclusion — all
   before a model is asked for a single sentence (see
   [The rule layer redesign](#the-rule-layer-redesign-21)).
2. **The reading is an optional AI layer on top.** `llm.py` asks gpt-5.6-luna to interpret the
   *computed* chart in Vietnamese, and only ever to *say* conclusions the rule layer already
   approved. Per the platform degradation rule, when luna is unconfigured the
   whole reading capability disables itself: `/config` reports `ai: false`, the client hides the
   reading buttons and the chat box, and the raw chart still renders in full.

luna is chosen because its credentials (`AZURE_OPENAI_LUNA_*`) are among the few set on the App
Service, so the reading works in production with no extra configuration. The key never leaves the
server.

#### The reading layer fails over to a second Luna resource

`AZURE_OPENAI_LUNA_*` is not one point of failure but *four sharing one*: main Luna lives on
`phucredituscentral-resource` alongside the two realtime deployments and FLUX.2-pro, on **one
endpoint and one key**. So a rotated key, an exhausted quota or a regional problem there does not
degrade the reading — it removes it entirely, for every reader, with the chart still rendering
underneath and every button gone. That is not hypothetical: when this was written, main Luna was
answering `401` to every request and Fate Reader's whole reading layer was dark.

`llm.py` therefore takes a second target, `AZURE_OPENAI_LUNA_BACKUP_*` — the same `gpt-5.6-luna`
deployment on `phu150uscentral-resource`, a different resource in a **different subscription** with
its own key. That independence is the entire value: a backup on the same resource would only be a
second name for the same outage. The two are byte compatible (same v1 Responses body, same
deployment name), so a failover is a swap of endpoint and key and nothing else.

Everything in the module goes through one transport function, so this is a property of the transport
rather than something twenty call sites have to remember:

| Situation | What happens |
| --------- | ------------ |
| Main answers | The backup is never contacted. A failover on the happy path is just a second bill. |
| Main is unusable — dead socket, `401`/`403`/`404`, or `429`/`5xx` after the existing retries | The backup is asked and the reader gets a reading. Logged at **warning**. |
| Main returns `400`/`413`/`422` | **No failover.** Our request is malformed; the backup rejects it identically, so trying it only doubles the wait and hides our own bug behind a second failure. |
| The reply is empty or `incomplete` | **No failover.** That is a token-budget fault — the backup would burn the same ceiling on the same reasoning. |
| Both are unusable | `LLMError`, reporting **main's** error, because that is the endpoint an operator has to act on. |
| Only the backup is configured | A working reader. `is_enabled()` is true and the backup serves. |

**After a failover, main goes into a 120-second cooldown** and the order is reversed. Without it an
unresponsive main costs its full wire timeout on every single call — 180 s for a detail reading — so
one broken resource would turn every section of the page into a three-minute stall before the backup
was even asked. The cooldown is a **preference, never an exclusion**: main is still tried second, so
the breaker can never be the reason a reading fails, and one success on main clears it immediately.

**Every failover is logged at warning level, on every call it happens.** A backup that answers
silently is worse than no backup: the reader sees a normal reading and a main-resource outage that
should be fixed within the hour stays invisible for as long as the backup holds. `/config` reports
`aiBackup` so the presence of a failover copy is visible from outside too.

`check_fate_reader.py`'s `check_llm_failover()` pins all of the above, including the two ways the
feature could exist and still be useless — firing when main is healthy, and failing over a request
fault that will fail identically.

3. **Saving is an optional account layer on top of both.** A user signed in with the platform Google
   OAuth (`webapp/auth.py`) can save a cast chart under a name and load it back later. This is the only
   part that touches a database (`store.py` / `schema.py`), scoped strictly by the owner's Google
   `sub`. Per the platform degradation rule, when the database or auth is unconfigured the feature
   disables itself — `/config` reports `save`/`auth` `false`, the client hides the save panel and
   saved-charts list — and casting, reading and export all keep working.

### Why the chart maths is worth trusting

The engine implements the standard algorithm, verified against published "an sao" tables:

- **Lunar conversion** — the well-known Hồ Ngọc Đức astronomical algorithm (new-moon + sun-longitude),
  timezone UTC+7. Pure Python, no dependency.
- **Palaces (cung)** — Mệnh = `(month + 1 − hourBranch) mod 12`, Thân = `(month + 1 + hourBranch) mod
  12`. The twelve palaces are named going **nghịch** (counter-clockwise, *decreasing* branch) from
  Mệnh: `Mệnh, Huynh Đệ, Phu Thê, Tử Tức, Tài Bạch, Tật Ách, Thiên Di, Nô Bộc, Quan Lộc, Điền Trạch,
  Phúc Đức, Phụ Mẫu`. This direction is fixed — it does **not** depend on gender or âm/dương. (A
  reversed list here previously mislabeled 10 of the 12 palaces, sparing only Mệnh and its opposite
  Thiên Di; e.g. a chart with Mệnh at Tý put Quan Lộc at Thìn, Tài Bạch at Thân and Phu Thê thủ Thân
  at Tuất — matching tuvi.vn.) Each palace's can comes from Ngũ Hổ Độn off the birth-year stem.
- **Ngũ Hành Cục** — the nạp âm element of the Mệnh palace's can-chi (Thủy→2, Mộc→3, Kim→4, Thổ→5,
  Hỏa→6).
- **Fourteen major stars** — Tử Vi is placed from the cục and lunar day by the classic deficit method
  (verified against the Thủy Nhị Cục table); Thiên Phủ mirrors it across the Dần–Thân axis
  (`(4 − TửVi) mod 12`); the two series then fan out at their fixed offsets. Each chính tinh carries a
  **độ sáng (brightness)** — `bright` on the star: one of Miếu / Vượng / Đắc / Bình / Hãm (`_BRIGHTNESS`
  is a 14-star × 12-branch table, rendered as a superscript in the board). No other star kind has a
  brightness. **The table is pinned to one named source and is never blended**: it is the Vietnamese
  column of **Vân Đằng Thái Thứ Lang**, *Tử Vi Đẩu Số Tân Biên*, declared as
  `RULESET.brightnessTable = "VI_THAI_THU_LANG_v1.0"` with `brightnessFallback: "none"`. Under its
  old label — "bảng độ sáng phổ thông Việt Nam", which names no author and no book — three
  Trung Châu cells had drifted in beside genuinely Vietnamese ones (**Thái Dương Sửu** Hãm, **Thái
  Âm Sửu** Miếu, **Thái Âm Tý** Miếu, against Thiên Cơ Mão = Miếu and Thiên Đồng Hợi = Đắc), so a
  chart declared one table and used two. Thái Thứ Lang gives Nhật and Nguyệt **both Đắc on the
  Sửu/Mùi axis** (they sit together there), Thái Âm **Vượng at Tý** and **Miếu at Hợi**; those are
  the values now, and `BRIGHTNESS_ANCHORS` + `check_fate_reader.py` assert them so the drift cannot
  recur silently. The Trung Châu column (`ZHONGZHOU_WANG_TINGZHI_v1.0`) is a **comparison column
  only** — disclosed per chart as `brightnessVariance`, never read from. Do not "correct" a cell
  against another tradition; build that tradition as a complete second preset instead.
- **Auxiliary stars** — Lộc Tồn / Kình Dương / Đà La and Thiên Khôi / Thiên Việt from the year stem,
  Văn Xương / Văn Khúc from the hour, Tả Phụ / Hữu Bật from the month, and the Tứ Hóa (Lộc/Quyền/Khoa/
  Kỵ) attached to whichever palace holds their target star. **The Tứ Hóa table is a school choice for
  three stems out of ten** (Mậu, Canh, Nhâm) — this engine casts under Trung Châu / Vương Đình Chi
  throughout and discloses the other column per chart; see
  [The Tứ Hóa table is a school choice](#the-tứ-hóa-table-is-a-school-choice-and-it-is-now-disclosed).
- **Lục sát & Thiên Mã** (`kind: "phụ"`) — Địa Kiếp = `(Hợi + hour)` thuận, Địa Không = `(Hợi − hour)`
  nghịch; Hỏa Tinh / Linh Tinh from the year-branch tam hợp, counted by the hour **in the life
  direction**: Dương Nam / Âm Nữ → Hỏa thuận and Linh nghịch, Âm Nam / Dương Nữ → both reverse. Thiên
  Mã fixed on a tứ-Sinh branch by the year-branch tam hợp. All verified against the reference chart
  Đinh Mão / giờ Tỵ, nữ (Kiếp Thìn, Không Ngọ, Hỏa Dần, Linh Tỵ, Mã Tỵ).

  The Hỏa/Linh direction used to be hard-coded "Hỏa thuận, Linh nghịch" for everybody. That is right
  for Dương Nam / Âm Nữ and wrong for the other half of all charts, and the reference chart could
  never catch it because Đinh Mão nữ *is* an Âm Nữ — so the bug was invisible to the one test that
  covered the line. The starting branches were already correct (Dần–Ngọ–Tuất → Hỏa Sửu / Linh Mão;
  Thân–Tý–Thìn → Hỏa Dần / Linh Tuất; Tỵ–Dậu–Sửu → Hỏa Mão / Linh Tuất; Hợi–Mão–Mùi → Hỏa Dậu / Linh
  Tuất). Note that the **Trung Châu** school counts *both* stars thuận for everyone, so a reading
  checked against a Chinese source will disagree about Linh Tinh; that is a school difference, and
  which one this engine follows is declared as `RULESET.hoaLinhMethod = "tam_hop_life_direction"`.
- **Three twelve-star cycles** (`kind: "vòng"`) — vòng Tràng Sinh (12 life stages from a Cục-fixed
  branch, running in the life direction), vòng Thái Tuế (from the year branch, always thuận) and vòng
  Bác Sĩ / Lộc Tồn (from Lộc Tồn, running in the **life direction** — Dương Nam / Âm Nữ thuận, Âm Nam
  / Dương Nữ nghịch — the *same* rule as Tràng Sinh, **not** the year stem's âm/dương alone. Keying it
  off the stem previously put it out of step with Tràng Sinh: an âm-year female, e.g. Đinh Mão nữ, got
  Bác Sĩ running nghịch while her Tràng Sinh ran thuận — an internal contradiction. For Đinh Mão / giờ
  Tỵ, nữ it runs thuận: Bác Sĩ Ngọ, Lực Sĩ Mùi, Thanh Long Thân, Tiểu Hao Dậu).
- **Tuần & Triệt** (`kind: "tuần"` / `"triệt"`) — Tuần Không is the two-branch gap of the year's giáp
  decade (`start = (yearChi − yearCan + 10) mod 12`, that branch and the next); Triệt Lộ is the
  two-branch pair fixed by the year stem. Verified: Đinh Mão → Tuần Tuất–Hợi, Triệt Dần–Mão.
- **Đại vận** — ten-year periods starting at the Mệnh palace at age = cục, moving forward for dương
  nam / âm nữ and backward for âm nam / dương nữ (yang = even year stem). The same periods are also
  surfaced **per palace** as `daiHan` (`{index, startAge, endAge}`) so the board can badge each cung
  with the ages it governs.
- **Tứ hóa của đại vận — rooted in the period palace's own stem, never the calendar year.** Each
  period carries `can` (its palace's Ngũ Hổ Độn stem) and `tuHoa` (the four transformations resolved
  onto the palaces holding their target stars), so a reading never has to infer them. This is the
  single most error-prone thing in an interpretation and it was previously left entirely to the
  model, which invented one fixed set and reused it for every period — for a Nhâm-year chart it
  applied the Ất set (Lộc Thiên Cơ / Quyền Thiên Lương / Khoa Tử Vi / Kỵ Thái Âm) to all ten decades,
  so nine of them were wrong and the tenth was right by coincidence. The correct root is the stem of
  the **đại vận palace**: for a Nhâm year, Dần khởi Nhâm and runs thuận, so Sửu = Quý (Lộc Phá Quân,
  Quyền Cự Môn, Khoa Thái Âm, Kỵ Tham Lang), Dần = Nhâm, Mão = Quý, Thìn = Giáp, Tỵ = Ất — a different
  set almost every decade. `tuHoaNotes` states the coincidences a reader would otherwise miss: the
  period stem equalling the birth stem, **song Lộc / song Quyền / song Khoa / song Kỵ** where a natal
  and a period hóa land on the same star, a natal **Lộc met by a period Kỵ** on one star — reported
  as a `CROSS_LAYER_SAME_STAR` relation with `benefit_theme_present` + `constraint_theme_activated` +
  `interaction_unresolved`, never as the old "chiết Lộc — được rồi lại mất" verdict — and
  Triệt/Tuần sitting on the period's own palace. `RULESET.daiVanTuHoaRoot` records the rule as
  `cung_dai_van_ngu_ho_don`.
- **Two periods always share a tứ hóa set — `sameTuHoaAs`.** Ngũ Hổ Độn hands **twelve** palaces only
  **ten** stems, so exactly **two pairs** of palaces repeat a stem, and the two đại vận on those
  palaces have *identical* transformations. For a Nhâm year: Dần and Tý are both Nhâm, Mão and Sửu
  are both Quý. Each period therefore carries `sameTuHoaAs` (the index of its twin), and the brief
  says so in words. This corrects an over-correction: the persona used to assert that "each period
  has its own stem and therefore its own set", which is true of ten periods and false of the other
  two, and a reading that believed it presented one repeated set as four unrelated phases.
- **When the period stem *is* the birth stem, all four hóa double — not just the Kỵ.** The note now
  says so explicitly, because the failure mode was specific and repeatable: a reading would spot the
  doubled Hóa Kỵ ("song Kỵ on Vũ Khúc"), then discuss the period's Lộc, Quyền and Khoa as if they
  were fresh influences of the decade — when they are exactly as doubled as the Kỵ. Such a decade
  **amplifies** what the chart already says; it introduces nothing new.
- **Every đại vận hóa is reported in two palace layers — `tuHoa[].palaceByVan`.** A đại vận
  re-anchors the twelve palaces on its own palace as Mệnh vận (`tuvi._layer_palace_name`), so each
  transformation has a natal palace *and* a period palace, and they say different things. The brief
  prints both as `Lộc Thiên Lương (Thiên Di nguyên cục → Điền Trạch vận)`. The natal layer says which
  lifelong area is touched; the period layer says what the ten years actually revolve around — a Hóa
  Kỵ in natal Phụ Mẫu that lands on Phu Thê vận is a marriage-finance decade, and nothing in the
  natal layer alone reveals that.
- **Structural facts the reading kept missing — `highlights` (`llm._structure_lines`).** All four are
  derivable from the palace list, and all four were being got wrong or skipped:
  - `cachCuc` — which of Sát Phá Tham / Cơ Nguyệt Đồng Lương / Tử Phủ Vũ Tướng / Cự Nhật the Mệnh
    trine (branch, ±4) plus the facing palace assemble, each with `found`, `borrowedOnly`, `missing`,
    `complete` and `completeWithBorrowed`.
    **Career direction is grounded here and in Quan Lộc, not in the bát tự element tally**, which the
    brief now labels as background only. Reporting `missing` matters: a three-of-four grouping must
    be called partial, never "đầy đủ".
    **`borrowedOnly` is the fix for a self-contradiction the reading could produce inside one chart.**
    A vô-chính-diệu palace in the trine is read through the chính tinh it *borrows* from the palace
    facing it — the money section duly borrowed Thái Âm to read a vô-chính-diệu Tài Bạch — while the
    cách cục list, counting only stars actually placed, reported that same Thái Âm as flatly
    "missing". Present in one paragraph, absent in the next. The engine now separates the two: `found`
    is placed, `borrowedOnly` is on loan (each entry `{star, viaPalace, viaBranch, fromPalace,
    fromBranch}`), `missing` is nowhere at all. `complete` stays **placed-only**, which is the common
    school's rule — a borrowed star reads its palace's affairs but does not assemble a cách, because a
    cách wants stars genuinely an there rather than light shining across from the opposite palace —
    and `completeWithBorrowed` records the other reading. The brief prints both and adds a mandatory
    rule: a star that arrives only on loan may never be written as a bare "thiếu <sao>"; it must be
    stated as "có <sao> qua đường mượn tại <cung>, nhưng sao mượn không tính vào cách nên cách chỉ
    bán phần". A grouping is listed once at least two members are present in either form, so a cách
    that only exists *if* borrowing counts is visible rather than silently dropped.
  - `outwardHoa` — natal Hóa Lộc / Hóa Quyền sitting in **Thiên Di or Nô Bộc**, the outward-facing
    palaces. A cách cục answers "what kind of work suits this chart"; this answers "through whom the
    results arrive". Read straight, Cơ Nguyệt Đồng Lương says *thrive inside a system* — advice that
    argues against its own chart when the benefits sit outside the org chart, in partners,
    counterparties and deals. When present, the brief requires the career conclusion to be
    re-weighted towards the outward axis and to say that it was, instead of reciting the cách's stock
    advice; and where Thân sits in Phu Thê / Nô Bộc / Thiên Di, it requires "hợp tác" to be pinned
    down as *partnership* or *colleague*, since the two carry very different risk.
  - `thanSatTinh` — the risk stars sitting in the Thân palace, `_SAT_TINH` plus **Thiên Không** and
    **Phá Toái**: the "it evaporated" / "it broke apart" stars, mild noise in a salaried,
    colleague-shaped second half of life and a real hazard once the same palace is describing
    partners and deals. Widened only for Thân — `menhSatTinh` and `facingSatTinh` are unchanged.
  - `thanPalace` — Thân's palace, flagged as governing the second half of life and mandatory to
    interpret. A vô-chính-diệu Thân is reported with the palace lending its stars, because that
    lending ties the two life areas together.
  - `facingPalace` / `facingStars` / `facingSatTinh` — Thiên Di shines on Mệnh for life, so the
    personality description has to weigh it; `menhSatTinh` does the same for malefics sitting *in*
    Mệnh. An outwardly easy-going Mệnh can be very different inside.
  - `giapCach` — giáp cách as **geometry on a chi**, one entry per flanked branch, for all twelve
    branches and all six pairs (giáp Kình Đà, giáp Không Kiếp, giáp Hỏa Linh, giáp Tả Hữu, giáp
    Xương Khúc, giáp Khôi Việt): the two stars, the two branches they sit in, the branch they flank,
    and `mechanical` for the Kình–Đà case, which flanks Lộc Tồn in **every** chart and therefore says
    nothing about this person. **It deliberately contains no palace name** — naming the flanked chi
    is `synthesis.branch_frames`' job, per layer, at the point of writing. It replaces `giapMenh`,
    which stored the conclusion instead of the fact; see
    [A flanking structure is geometry](#a-flanking-structure-is-geometry-and-its-palace-name-comes-from-the-resolver).
- **Vô chính diệu & mượn sao** — a palace with no chính tinh is flagged `voChinhDieu`, with
  `borrowedStars` (the facing palace's chính tinh, with their brightness) and `borrowedFrom` (that
  branch). Phụ tinh do **not** make a palace "có chính diệu", so this cannot be inferred from a star
  list — the reading previously described such a palace by its minor stars alone and never said the
  major stars were borrowed. The same flags are carried on each đại vận. Borrowing reads the palace
  but does **not** build a cách cục — see `cachCuc.borrowedOnly` above for the rule and the wording
  the brief enforces.
- **Lưu niên layer** — `luuNien` `{can, menhBranch, menhPalace, focus, cachCucSatTinh, tuHoa, notes}` identifies
  the viewing year's Lưu Mệnh at the year branch and the natal palace it overlays. Each `tuHoa` item
  retains its natal `palace` and also exposes `palaceByYear`, the palace name after rotating the
  twelve labels to that year's Lưu Mệnh. The reader prompt must use `palaceByYear` for annual
  conclusions and may show the natal palace only for verification.
- **Lưu Mệnh focus — the year's centre of gravity** — `luuNien.focus`
  `{branch, branchName, natalPalace, chinhTinh, voChinhDieu, borrowedFrom, borrowedStars,
  natalSatTinh, luuSatTinh, luuStars, blockedBy, cachCucSatTinh, notes}` describes the Lưu Mệnh palace in
  full. Naming the palace was not enough: the year's tensest cluster can sit on a palace whose
  *natal* label is Tật Ách, and the reading kept filing it as one line under Sức khỏe instead of
  leading the year with it. `focus.notes` states outright that this palace is the year's headline and
  must not be demoted because of its natal label, counts the sát tinh gathered there across both
  layers, and repeats any formation landing on it. `_luu_focus` builds it; `llm._luu_focus_lines`
  renders it into the brief under the heading `TRỌNG TÂM NĂM XEM`.
- **Cách cục sát tinh — named malefic formations** (`chart.cachCucSatTinh`) — formations decided by **position
  alone**, so the engine states them as facts rather than hoping the model spots the coincidence (it
  never did). Named apart from the chính-tinh `highlights.cachCuc` (Sát Phá Tham and friends, which drive career direction) because they answer a different question: not what the chart is built for, but where the pressure lands. `_sat_cach_cuc` detects **Mã đầu đới kiếm** (Kình Dương on Ngọ), **Kình Đà giáp** (a palace
  with Kình one side and Đà the other — always the Lộc Tồn palace, since Kình is Lộc Tồn +1 and Đà is
  −1), **Không Kiếp đồng cung** and **Hỏa Linh đồng cung**. Each entry carries `layer` (`bản mệnh` or
  `lưu niên`), `basis` (the exact rule that fired), `weight` — a lưu formation is built from the
  year's flowing stars, so it applies only within the viewing year and is explicitly read *lighter*
  than the natal one — and `atMenh`, true when it lands on that layer's own Mệnh, which is where all
  of these are strongest. The natal-layer entries for a period's own palace are also copied onto that
  đại vận as `cachCucSatTinh` and summarised into its `tuHoaNotes`.
- **Lưu niên coincidences** — `luuNien` resolves the viewing year's four
  transformations onto their palaces and states what changes their meaning: a lưu Hóa Lộc landing on
  Lộc Tồn (**song Lộc thủ** that palace), a lưu hóa repeating or opposing a natal hóa on the same
  star, and a lưu hóa falling into a palace under **Triệt/Tuần** (which must be read as a pair, not
  as a plain boost).
- **~40 minor stars** (`kind: "phụ"`) — the classical phụ tinh / sao lẻ that bring the chart to parity
  with tuvi.vn, each from its own an-sao rule and all verified against the Đinh Mão / giờ Tỵ reference:
  Đào Hoa, Hồng Loan, Thiên Hỷ, Thiên Khốc, Thiên Hư, Long Trì, Phượng Các, Hoa Cái, Kiếp Sát,
  Cô Thần, Quả Tú, Thiên Hình, Thiên Diêu (Thiên Y), Tam Thai, Bát Tọa, Ân Quang, Thiên Quý,
  Thiên Tài, Thiên Thọ, Thiên La, Địa Võng, Thiên Không, Đẩu Quân, Thai Phụ, Phong Cáo, Thiên Thương,
  Thiên Sứ, Quốc Ấn, Đường Phù, Thiên Đức, Nguyệt Đức, Thiên Giải, Địa Giải, Giải Thần, Phá Toái,
  Thiên Trù, Thiên Quan, Thiên Phúc, Lưu Hà, Cô Thần/Quả Tú by season. The formulas live in
  `_place_minor_stars`.
- **Lưu tinh — annual stars for a viewing year** (`kind: "lưu"`, names prefixed `L.`) — placed with the
  *viewing year's* can/chi through the same rules as the natal auxiliaries (Lộc Tồn / Kình / Đà, Khôi /
  Việt, Xương / Khúc, Thiên Mã, Hồng Loan, Thiên Hỷ, Khốc / Hư, Kiếp Sát, the Tứ Hóa of the view stem,
  and the full Lưu Thái Tuế 12-star cycle from the view branch). The viewing year defaults to the
  current civil year and is overridable per request (`viewYear`). `_place_luu_stars` owns these.
- **Cân lượng (bone weight)** — `canLuong` `{grams, text}`: the sum of year/month/day/hour weights
  (`_WEIGHT_*` tables) in *lượng/chỉ*, e.g. Đinh Mão / tháng 4 / ngày 9 / giờ Tỵ → 4 lượng.
- **Sao chủ Mệnh / Thân** — `menhChu` / `thanChu`. **Sao chủ Mệnh** is keyed off the **Mệnh palace
  branch** (命宮地支), while **sao chủ Thân** is keyed off the **birth-year branch** (生年地支): e.g. a
  Mệnh palace at Mão → Văn Khúc (chủ Mệnh); birth year Mão → Thiên Đồng (chủ Thân). The chủ-Thân table
  (`_THAN_CHU`) is symmetric across the six branch pairs: Tý → Linh Tinh · Ngọ → Hỏa Tinh, then
  Sửu/Mùi → Thiên Tướng · Dần/Thân → Thiên Lương · Mão/Dậu → Thiên Đồng · Thìn/Tuất → Văn Xương ·
  Tỵ/Hợi → Thiên Cơ — so a birth year of Thân gives **Thiên Lương** (an earlier table scrambled the
  Mùi/Thân/Tuất/Hợi half and wrongly returned Văn Xương).
- **Lai nhân cung** — `laiNhanCung`: the palace whose Ngũ Hổ Độn stem equals the birth-year stem
  (preferring a non-Mệnh match). Đinh year → Tật Ách.
- **Tứ Trụ / Bát Tự (four pillars)** — the can-chi of year, month, day and hour. A *solar*
  construction, separate from the lunar date the chart is cast from: the day pillar runs on the
  unbroken sexagenary cycle keyed to the Julian day number, the hour pillar comes from the day stem by
  Ngũ Thử Độn, and the **month pillar is decided by the solar term (tiết khí) at the birth instant** —
  read off the Sun's ecliptic longitude, so a birth right on a term boundary lands in the correct
  month (6/5/1987 10:30 sits just past Lập Hạ at 45°, so tháng Ất Tỵ, not Giáp Thìn). Verified:
  6/5/1987 giờ Tỵ → Đinh Mão / Ất Tỵ / Ất Mão / Tân Tỵ. `banMenh` is the year's nạp âm (Đinh Mão →
  Lư Trung Hỏa, hành Hỏa).
- **Ngũ hành balance & highlights** — tallies the five elements across the **bát tự**: each of the
  four pillars' stems plus every hidden stem (tàng can) inside its branch. This is the person's real
  ngũ hành — Đinh Mão / Ất Tỵ / Ất Mão / Tân Tỵ comes out Mộc 4, Kim 3, Hỏa 3, Thổ 2, **Thủy 0**,
  matching a hand reading. It replaces the old tally of the fourteen chính tinh's fixed natures, which
  was **the same on every chart** (Thủy 5, Thổ 3, Kim/Mộc/Hỏa 2 — the fourteen stars always appear
  once each), so it wrongly reported "nhiều Thủy" for everyone. The engine names the strongest/weakest
  element and seeds a one-line personality note from the Mệnh stars. This is the "does this chart feel
  like me?" check that most often exposes a **wrong birth hour**. The Cục element is reported alongside
  (`cucElement`) but deliberately kept out of the tally, which is pure Tứ Trụ. `highlights` also
  carries the structural facts described above — `cachCuc`, `thanPalace`, `facingPalace` /
  `facingStars` / `facingSatTinh`, `menhSatTinh` and `giapCach` — and the element tally is explicitly
  labelled *background* in the brief so a career reading is never derived from it.
- **Thập thần & day-master state** — the interpretive column over that tally: each element as its
  relation to the day master, the day master's standing in the nguyệt lệnh, its thông căn, and the
  reading locks those imply. Parameter-free and therefore reproducible, unlike weighting tàng can.
  See [The element tally is an inventory](#the-element-tally-is-an-inventory-the-thập-thần-layer-is-the-status).

### The reading reads the chart; it never re-derives it

The engine's placements are correct and checked, but a reading is written by a model, and a model
asked "are you sure Tả Phụ is there?" will happily *recompute* the placement instead of looking it
up. That is the failure mode behind the worst bug this app has had, and it is worth stating exactly
because nothing about it looks like a bug from the inside:

- Challenged on a chart cast for **tháng 3 âm**, the model recomputed the month-counted stars from
  **tháng 9** — a month that appears nowhere in the data — and reported Tả Phụ at Tý and Thiên Hình
  at Tỵ. The chart itself said Ngọ and Hợi, and so did every cross-check derived from them: Tam Thai
  = Tả Phụ + (ngày − 1) and Bát Tọa = Hữu Bật − (ngày − 1) both land on Mùi only if Tả Phụ is at Ngọ
  and Hữu Bật at Thân, and the chart's own Hóa Khoa mark sits on Tả Phụ at Ngọ. (That last
  cross-check is historical: it was a Nhâm chart, and under ruleset `1.2` Nhâm's Hóa Khoa is on Thiên
  Phủ, not Tả Phụ — the Tam Thai / Bát Tọa arithmetic is unaffected and still pins Tả Phụ to Ngọ.)
- It then *defended* the recomputed answer by restating the arithmetic, and cited Hữu Bật at Dần — a
  placement that exists on no palace of that chart — as its evidence.
- Two of the four complaints a careful reader raised about that reading were therefore **one** fault:
  a single wrong input, recomputed, not two independent errors.

Three things now make that hard to do again, all in `llm.py`:

1. **`_GROUNDING_VI` / `_GROUNDING_EN`**, appended to both personas, so every path (aspects, đại vận,
   chat, comparison) carries it: the chart is the only source of truth for positions, brightness
   grades and period ages; look them up, never re-derive them from an an sao rule or from memory;
   quote the palace + branch you found; a star absent from the data is absent from the chart; and if
   the reader says a placement is wrong, look it up again and concede immediately rather than
   restating the calculation.
2. **The birth month is spelled out** in `_chart_brief` as its own line, naming the eight stars that
   are counted from it, because the month is the input that was silently wrong.
3. **A `BẢNG TRA SAO → CUNG` index** (`_star_index_lines`) — every star on the chart keyed by name,
   with its palace, branch and brightness. The palace list alone is keyed the wrong way round for the
   question a reader actually asks ("where is X?"), and scanning twelve lines is exactly the work the
   model shortcut by recomputing. Keyed by star it is one hop.

`/api/chat` adds one more rule of its own: when a question **checks or disputes** a placement, a
grade or an age span, quote the line found in the data *before* concluding, and if the data shows
the reader is right, say so in the first sentence.

Because the cache key is a hash of the brief (see [Pre-generation](#post-apiinterpret--apiaspect-detail--apidai-van--apidai-vanmedetail--apichat)),
adding these lines retires every stored reading on its own — no `cache._KIND_VERSION` bump needed.

### Naming a palace, a relationship and a transformation — one source each

The reading is written by a model, so anything it has to *work out* it will eventually work out
wrongly, and the four faults below were all found by a reader in one shipped reading. None of them
was a placement error — the chart was right every time — so none of them could be fixed by checking
the engine. Each is fixed the same way: the engine computes the answer once and the brief hands it
over finished, with the wrong phrasing forbidden by name.

- **One function names a palace, in every layer — `tuvi.layer_palace_name(branch, menhBranch)`.**
  The twelve labels always run **nghịch** from that layer's Mệnh (Huynh Đệ = Mệnh branch − 1), for
  the natal chart, for a đại vận's cung hạn and for a lưu niên alike. The direction does **not**
  depend on âm/dương or gender; only the *progression* of the đại vận themselves does. The reported
  failure was a single section whose heading was labelled nghịch and whose year lines were labelled
  thuận — ten of that decade's twelve palaces under the wrong name, inside one page — because the
  heading came from the engine and the year lines were left to the model. Each period now carries
  its finished `hanPalaces` table (all twelve branches → cung hạn + natal palace) and every year
  line arrives pre-labelled from it (`llm._period_years`).
- **`palaceRelations` — xung is six branches away, tam hợp is four, and the words are pinned.** The
  Health section called Điền Trạch at Dần "the facing palace" of Tật Ách at Ngọ; Dần·Ngọ·Tuất is a
  trine and the palace facing Ngọ is Tý. That is not a wording slip but a different claim, and every
  conclusion drawn from it was unsupported. `tuvi.opposite_branch` / `tuvi.tam_hop_branches` /
  `tuvi.branch_relation` are the only definitions this board uses, and all three now *project*
  `fate_reader.relations` rather than doing their own arithmetic (see
  [The canonical relation layer](#the-canonical-relation-layer)); each palace carries `xungPalace`
  and `tamHopPalaces`, and `llm._relation_lines` prints the whole twelve-row table with a rule that
  every "đối cung / xung chiếu / facing" must come from the xung column.
- **`tuHoa` is one object per layer, and every sentence renders from it.** Natal, đại vận and lưu
  niên each resolve to `{label, star, palace, branchName, palaceByVan|palaceByYear, relMenh,
  relQuan, shapesCore}` and `llm._hoa_object_line` is the only renderer. The reading this replaces
  put the annual Hóa Khoa and Hóa Kỵ in one palace on page 9 and in two different palaces (correctly)
  on page 10, because the two pages were written from prose rather than from one object.
- **`relMenh` / `relQuan` / `shapesCore` gate what a hóa is allowed to be called.** A transformation
  landing in a palace that neither holds, trines nor faces Mệnh (or Quan Lộc, for career) reaches
  them through nothing, so the brief forbids "định hình tính cách / định hình sự nghiệp" for it and
  requires "ảnh hưởng gián tiếp qua cung X". The reading criticised for this built a central thesis
  half on a Hóa Quyền in Nô Bộc at Thìn while Mệnh sat at Hợi and Quan Lộc at Mão — Thìn relates to
  neither. `highlights.outwardHoa` carries the same two relations, so the "results arrive from
  outside" axis now names which of its legs actually stands up.
- **`sameTuHoaAsDetail` and `sameStemAsNatal` — the amplification claim is gated on the stem.** A
  reading listed a Giáp period's four transformations correctly and then wrote that they were "the
  same Nhâm set as the 14–23 period": a stem that period does not have, and a decade it is not
  twinned with. The twin link now carries the twin's **stem and age span**, not a bare index, and
  every period states in words whether its stem equals the birth stem — with the false direction
  forbidden outright (`llm._twin_note`, used by both the overview and the per-period detail).
- **`tuHoaCaveats` — Thiên Lương hóa Lộc is not read as plain good fortune.** Thiên Lương is an *ấm
  tinh* (shelter, oversight, responsibility), not a tài tinh, and Trung Châu / Vương Đình Chi — the
  very table this engine declares — reads its Hóa Lộc as favour that arrives attached to duty,
  scrutiny and thị phi. The caveat fires on every layer the hóa appears in and carries the chart's
  own context (its brightness there, the sát tinh sharing the palace). It **states** the school's
  position rather than flipping the interpretation, because the polarity is contested enough to want
  a human's confirmation first.
- **`brightnessVariance` — the độ sáng table is disclosed exactly like the Nhâm Khoa choice.** The
  engine is a declared hybrid of **two pinned rulesets**: `ZHONGZHOU_WANG_TINGZHI_v1.0` for tứ hóa
  and `VI_THAI_THU_LANG_v1.0` for độ sáng. A hybrid of two whole tables is legitimate; a *cell-level*
  blend is not, and that is what this list exists to prevent. A grade decides a reading ("Đắc under
  Tuần" and "Miếu under Tuần" are different charts), so the cells where the two tables disagree are
  named per chart, in the brief and as its own summary card in the UI — **with the engine's own grade
  first and the other school's second, marked as comparison only**. `_BRIGHTNESS_ALT_CELLS` holds
  Thiên Cơ at Mão/Dậu, Thiên Đồng at Hợi, and the three Nhật–Nguyệt cells that had actually leaked
  into the table (Thái Dương Sửu, Thái Âm Sửu, Thái Âm Tý); it is still **not exhaustive**, and
  `RULESET.brightnessVarianceCoverage` says so, so no one reads its silence as agreement.
  `check_fate_reader.py` asserts that every entry genuinely differs from the grade this engine
  uses — an "alternative" equal to our own cell means a foreign cell has been copied in.
- **`highlights.chinhTinhFamilies` — where each chính-tinh family sits on the whole chart.** Distinct
  from `cachCuc`, which asks only what the Mệnh trine assembles. A complete family occupying one tam
  hợp, and whether Tuần/Triệt cuts any of its palaces, is a far stronger statement about where a
  life's results form than any single hóa: one chart had Sát Phá Tham complete with two of its three
  palaces cut and Tử Phủ Vũ Tướng Liêm complete and entirely clear, and no section joined either
  fact up.
- **Lai nhân cung must be used, not just declared.** It was printed on page 1 and never referred to
  again, though Trung Châu treats it as the starting point of a reading; the brief now requires at
  least one use.
- **Terminology is canonical, and mechanical rules are stated once.** One name per star and per
  transformation (layer prefixes, never renames), because a reading that calls one hóa five things
  is a reading in which nobody can notice it was placed in two palaces. Tuần/Triệt has **one**
  quantified rule — a cut palace still shines into its trine and opposite at roughly half strength,
  later and needing a second attempt — applied identically everywhere instead of "blocked" in one
  section and "shining" in the next. The borrowed-star rule is stated once and referred to
  thereafter.

**`webapp/tools/check_fate_reader.py` is the regression net for all of this.** There is no test
framework in this repo, so the invariants live in one dev-only script (`python
tools\check_fate_reader.py`, exits non-zero on failure) run over eight charts spanning both genders,
yang and yin years, every cục and two viewing years:

1. the palace **opposite Mệnh hạn is always Thiên Di hạn**, in every layer, for every period and
   every year — one comparison that catches a reversed ring instantly, since a thuận ring puts Huynh
   Đệ there;
2. a palace label is **identical wherever it is produced** — the period's `hanPalaces` table, the
   hóa lines and the year lines must agree;
3. xung is six away and tam hợp four, and no palace is ever both;
4. each transformation resolves to **exactly one palace per layer**;
5. `sameStemAsNatal` matches a stem comparison, twins share a stem, and the note carries the right
   direction;
6. Đẩu Quân matches the declared rule (nghịch by month from Thái Tuế, then thuận by hour —
   `RULESET.dauQuanMethod`);
7. the **độ sáng table is one pinned school, complete and unmixed** — all 14 × 12 cells filled with a
   valid grade, every `BRIGHTNESS_ANCHORS` cell matching `VI_THAI_THU_LANG_v1.0`, every `bright` a
   chart publishes equal to that table, `brightnessFallback` declared `none`, and no entry in the
   Trung Châu comparison column equal to the grade actually in use (which is what a leaked cell looks
   like). This is the only check that is chart-*independent*, because a wrong grade produces a
   perfectly well-formed chart that simply reads differently — nothing else in the app can notice it.

## Routes

All under the `fate_reader` blueprint, prefix `/fate_reader`.

| Method | Path | Purpose | Success | Failure |
| ------ | ---- | ------- | ------- | ------- |
| GET  | `/fate_reader/` | The single-page app | 200 HTML | — |
| GET  | `/fate_reader/config` | Capability probe | 200 `{ai, aiBackup, aspects[], aspectGroups[][], voice, voiceBirth, voiceResources[], speechSdk, ruleset{}, auth, save, email, pdf, reportComposition{version, registryHash, sections[], futureSections[], newFrameworkAuthoritative, frameworks[], activePipeline}}` | — |
| POST | `/fate_reader/speech/token` | Mint a short-lived Azure Speech token for in-browser dictation (both the chat box and the birth form) | 200 `{token, region}` | 502 · 503 `unavailable` |
| POST | `/fate_reader/api/chart` | Cast a chart | 200 `{birth, chart}` | 400 `invalid_request` |
| POST | `/fate_reader/api/translate` | English translation of a chart's Vietnamese strings | 200 `{translations{}}` (empty for `lang:vi`) | 400 · 502 `llm` |
| POST | `/fate_reader/api/interpret` | All eleven aspect **summaries** in one call. `refresh: true` regenerates them and the deep readings behind them. Kept for batch callers and as the client's fallback | 200 `{aspects{}}` | 400 · 502 `llm` · 503 `unavailable` |
| POST | `/fate_reader/api/interpret/group` | **One group** of aspect summaries, so the panel fills in progressively. Body adds `group` (0-based). `refresh: true` regenerates that group (group 0 also drops the batch reading and every deep reading) | 200 `{group, groups, keys[], last, aspects{}}` | 400 `invalid_request` · 502 `llm` · 503 `unavailable` |
| POST | `/fate_reader/api/aspect-detail` | Deep, structured reading of **one** aspect (fetched on expand). `refresh: true` regenerates just that one | 200 `{aspect, detail}` | 400 · 502 `llm` · 503 `unavailable` |
| POST | `/fate_reader/api/dai-van/periods` | The readable đại vận periods alone — **pure chart maths, no model call**, so the panel can draw them instantly | 200 `{periods[]}` | 400 `invalid_request` |
| POST | `/fate_reader/api/dai-van` | Đại vận **overview** + readable periods (those beginning at or before age 80, each with its full ten-year span). `refresh: true` regenerates the overview and every period detail | 200 `{summary, periods[]}` | 400 · 502 · 503 |
| POST | `/fate_reader/api/dai-van/detail` | One đại vận's year-by-year detail. `refresh: true` regenerates just that one | 200 `{text}` | 400 · 502 · 503 |
| POST | `/fate_reader/api/chat` | Answer a question | 200 `{answer}` | 400 · 502 · 503 |
| POST | `/fate_reader/api/voice` | Tidy a dictated chat transcript into one clear question with luna | 200 `{text}` | 400 · 502 `llm` · 503 `unavailable` |
| POST | `/fate_reader/api/voice/birth` | **Read a dictated sentence into the birth form.** Body `{transcript, lang}`. Deterministic parse first (`birth_speech.parse_rules`), luna asked only for the fields the rules could not see — so it answers with **no model configured at all**, which is why it is gated on `voiceBirth` (Speech alone) rather than `voice`. A sentence nothing could be read from is a `200` with empty `fields`, never an error | 200 `{fields{day?,month?,year?,hour?,minute?,gender?}, source: "rules"\|"rules+llm"\|"llm"\|"none", complete, transcript}` | 400 `invalid_request` (empty transcript) |
| POST | `/fate_reader/api/share-email` | Email a reading to someone. Body: `{to, subject?, html, text?, chart?, lang}` plus, since `USER_READING_MODE` got its export block back, `{attachPdf?, chartData?, pdfName?, title?, subtitle?, note?}` — with `attachPdf` **the authoritative report is composed and attached as a PDF**, by the same builder `/api/export-pdf` uses. An attachment that cannot be built never fails the send | 200 `{ok, id, pdfAttached, pdfError}` | 400 `invalid_request` · 502 `mail` · 503 `unavailable` |
| POST | `/fate_reader/api/report` | **The authoritative report document**, from whichever pipeline the server routes to. Under `NEW_FRAMEWORK_V1` it carries the composed Sections 1–8 with their deterministic lines; under `OLD_REPORT` it carries the marker and no sections, because the old report has no server-side document | 200 `{framework, newFrameworkAuthoritative, sections[], …}` | 400 `invalid_request` · 502 `report` |
| POST | `/fate_reader/api/export-pdf` | **The reading the reader is looking at, as a file.** The posted rows are always discarded and the document is composed from `chartData` + `year` by the same router the page uses: under `READING_STRUCTURE_V2` it is the V2 reading as the reader currently has it open — `openNodeIds`/`openTopicIds` name which lazily-loaded nodes are on screen, and an id that does not resolve is skipped (`user_pdf.build_document_v2`); with the structure flag off it is the V1 user reading, section for section (`user_pdf.build_document`); with both flags off it is the authoritative report, as before. Answers an `X-Fate-Reader-Framework` header naming the pipeline | 200 `application/pdf` (attachment) | 400 `invalid_request` · 502 `pdf`/`report` · 503 `unavailable` |
| GET  | `/fate_reader/api/saved` | List the signed-in user's saved charts | 200 `{charts[]}` | 401 · 503 |
| POST | `/fate_reader/api/saved` | Save the current chart under a name | 200 `{chart}` | 400 · 401 · 503 |
| GET  | `/fate_reader/api/saved/<id>` | Load one saved chart in full (incl. saved reading `progress`) | 200 `{chart}` | 401 · 404 · 503 |
| PATCH | `/fate_reader/api/saved/<id>` | Rename one saved chart (`{name, lang}`) | 200 `{id, name, createdAt}` | 400 · 401 · 404 · 503 |
| DELETE | `/fate_reader/api/saved/<id>` | Delete one saved chart | 200 `{ok:true}` | 401 · 404 · 503 |
| PUT | `/fate_reader/api/saved/<id>/progress` | Save which interpretation sections the reader has opened | 200 `{ok:true}` | 400 · 401 · 404 · 503 |
| GET  | `/fate_reader/api/compare-targets` | List the caller's **own** saved charts to compare against | 200 `{charts[]}` | 401 · 503 |
| POST | `/fate_reader/api/compare` | Compare the current chart with one of the caller's **own** saved charts. `analysis: false` returns the fast deterministic breakdown alone (the page's first step). `refresh: true` regenerates the AI narrative and the deep reading behind it | 200 `{comparison, analysis, analysisAvailable, other}` | 400 · 401 · 404 · 503 |
| POST | `/fate_reader/api/compare/analysis` | The AI narrative for that comparison on its own — the page's second step, so the breakdown need not wait for luna | 200 `{analysis}` | 400 · 401 · 404 · 503 |
| POST | `/fate_reader/api/compare/detail` | Deep đại-vận-based interpretation of a comparison (click-to-expand). `refresh: true` regenerates just that one | 200 `{detail}` | 400 · 401 · 404 · 503 |

### `POST /api/chart`

Body: `{ "day": int, "month": int, "year": int, "hour": 0–23, "minute"?: 0–59, "gender": "nam"|"nữ", "viewYear"?: int }`.
Validates ranges (year 1900–2100) and normalises gender. `minute` is **optional and defaults to 0**
(see [The birth minute](#the-birth-minute--captured-carried-and-deliberately-not-cast-from)); it is
echoed back in `birth` and never reaches the cast. `viewYear` (optional) selects the year whose
lưu tinh are placed and defaults to the current civil year. Returns the full chart object: `lunar`,
`cuc`/`cucName`, `menh`, `than`, `palaces[]` (each with `name`, `branchName`, `can`, `daiHan`
`{index, startAge, endAge}`, `stars[]` of `{name, kind, bright?}` where `kind` ∈
`chính`/`phụ`/`hóa`/`vòng`/`tuần`/`triệt`/`lưu` and `bright` is present only on chính tinh, and
`isThan`), `daiVan[]` (each period also declaring `stemLayer: "ziwei_palace_stem"`, because its `can`
is a **Tử Vi palace stem** and not a Bát Tự luck pillar), `baziLuck` (the Bát Tự luck run:
`direction`, `startAge`, `startDays`, `termName`, `termDate`, `monthPillar`, `daysPerYear` and
`pillars[]` of `{layer, index, can, chi, name, canIndex, chiIndex, cell, startAge, endAge, startYear,
endYear}` — see
[Two "đại vận", two systems](#two-đại-vận-two-systems--the-tử-vi-palace-stem-and-the-bát-tự-luck-pillar)),
`pillars[]` (the four
Tứ Trụ, each `{label, can, chi, name, canIndex, chiIndex}`), `banMenh` (`{name, element}`),
`canLuong` (`{grams, text}`), `menhChu`, `thanChu`, `laiNhanCung`, `viewYear`
(`{year, yearName, age}`), `elementBalance` (the element tally, the thập thần layer over it **and**
the strength verdicts, which are a separate quantity — `counts` / `elementOccurrenceCount`,
`tenGods`, `tenGodCounts` / `tenGodOccurrenceCount`, `dayMaster`, `dayMasterStrength`,
`tenGodStrength`, `strengthRuleset`, `locks`; see
[The element tally is an inventory](#the-element-tally-is-an-inventory-the-thập-thần-layer-is-the-status)
and [Counts are not strengths](#counts-are-not-strengths--the-strength-ruleset))
and `highlights`. It also carries `ruleset` — the versioned
casting configuration and disclosures the chart was produced under (see
[Ruleset & disclosures](#ruleset--disclosures)) — and `tuHoaVariance`, the Mậu/Canh/Nhâm school choice
behind the natal tứ hóa, empty on the other seven stems (`daiVan[]` and `luuNien` each carry their own
`tuHoaVariance` for the same reason).

### The birth minute — captured, carried, and deliberately not cast from

The intake form asks for the birth time as **hour and minute** (`#fru-hour` + `#fru-minute`, a
`<select>` of 00–59), on both layouts the route can serve. It used to ask for the hour alone, so a
reader born at 10:30 could only say "10": the half hour was not rounded or warned about, it was
never asked for, and the reading then printed the time back as `Giờ Tỵ` with nothing in it the
reader could check against a birth certificate.

**The minute is not an astrology input, and must not become one.** A giờ is a two-hour branch whose
boundaries fall on whole hours (`timeBasis: civil`, `dayBoundary: 00:00` above), so no minute inside
an hour can move it. It is therefore validated and carried, but **never passed to
`tuvi.build_chart`**:

| Where | What happens to it |
| ----- | ------------------ |
| `POST /api/chart` | `_read_birth` accepts `minute`, defaults it to `0` when absent or `""`, rejects outside 0–59 with a 400 (`Phút sinh phải từ 0 đến 59.`), and echoes it in `birth` |
| `tuvi.build_chart` | Not passed. The cast is **byte-identical** with any minute — `check_fate_reader_birth_minute.py` asserts exactly that |
| `POST /api/saved` | Stored, because the whole `birth` object is the JSON that a saved profile is re-cast from |
| The page | `clockLabel()` / `hourText()` in both clients print `10:30 · Giờ Tỵ` in the identity line and in Khối 0's *Giờ sinh* row |

Feeding it to the cast would change nothing in the chart while changing every provenance stamp and
cache key computed from one — an invalidation with no astrology behind it. That is also why
`overviewId()` (the client's reading-cache key) deliberately does **not** include the minute, while
`exportKey()` — the identity of what is *on screen* — does.

Two compatibility properties are load-bearing, and both are checked:

- **A request with no `minute` still casts.** The legacy `index.html` intake, a cached page still
  running yesterday's script and every profile saved before this shipped all post none.
- **Opening a saved profile sets the select explicitly**, including to `00`. Skipping a falsy value —
  which is what the surrounding `fillForm` loop does — would leave the previous chart's minute in the
  control and silently change the birth time of a profile the reader only opened.

Guard: `python webapp\tools\check_fate_reader_birth_minute.py` (33 checks, no database, no browser).

### Ruleset & disclosures

Tử Vi Đẩu Số has **no single universal "an sao"**: schools disagree over the Tứ Hóa table, the
day boundary, the time basis and the leap-month method, and the civil timezone of a historical birth
is itself uncertain. So a chart is only reproducible and honest if it records *which* rules produced
it. `tuvi.py` holds one `RULESET` descriptor (exposed by `tuvi.ruleset()`), stamps it onto every
chart as `chart.ruleset`, and returns it from `/config` so a client can show it without casting. It
is also fed to the model in `llm._chart_brief`, so the AI interprets *this* chart's rules rather than
silently reconciling a conflicting tradition. The current values — describing the engine's **real**
behaviour, so **do not change a formula without bumping `RULESET["version"]`** — are:

| Field | Value | Meaning |
| ----- | ----- | ------- |
| `id` / `version` | `FR_VI_HYBRID_VDC_TTL_2.1` / `2.1` | The ruleset a saved chart was cast under — **casting and interpretation carry one id**, because "which rules produced this sentence?" has to have a single answer. Renamed from `FR_VI_CORE_*` → `FR_VI_HYBRID_1.3` → this: the engine is a **declared hybrid preset**, not a pure Vietnamese ruleset |
| `modules` | 6 modules, each `{id, name, status, note}` | §1 of the ruleset refactor: `star_placement_source`, `brightness_source`, `transformation_mapping_source`, `void_rule_source`, `palace_rotation_source`, `synthesis_policy`. `status` is one of the authority levels below; an unverified module says `SOURCE_PENDING` rather than borrowing another school's answer |
| `synthesisPolicy` | `FR_CROSS_SOURCE_SYNTHESIS_2.1` | Which policy combined the modules. A combination is a **product decision**, never doctrine |
| `processingOrder` / `processingOrderAuthority` | star → brightness → transformation → layer relation → co-star → void → synthesis / `PRODUCT_POLICY` | The pipeline order is declared as policy. It is *not* presented as a classical rule, because no source gives it |
| `scalarPolicy` | `RULE_0_NO_TU_VI_SCALARS` | No coefficient, total, percentage or probability may stand for cát–hung, intensity, resolution or event likelihood |
| `noRuleBehaviour` | `NO_SYNTHESIS_RULE` | What the engine returns when a combination has no named rule: the layers are read apart and the gap is stated |
| `school` / `sourceFamily` | Lai ghép có chủ đích (Thái Thứ Lang độ sáng + Vương Đình Chi tứ hóa) / `hybrid (vi_thai_thu_lang + zhongzhou_wang_tingzhi)` | Both halves named, so a school disagreement can be settled without reading the source |
| `primaryEdition` / `editionStatus` | `null` / *độ sáng pinned to author + work; rest unpinned* | The brightness table is pinned to Vân Đằng Thái Thứ Lang, *Tử Vi Đẩu Số Tân Biên*; page-level citation and the rest of the placements are still cross-checked against tuvi.vn only |
| `timeBasis` | `civil` | Historical civil clock time; **no** true-solar correction, no birthplace/longitude collected |
| `dayBoundary` | `00:00` | Day rolls at civil midnight; a 23:00–23:59 birth is giờ Tý but stays on the ending civil day (dạ/vãn Tý). The 23:00 alternative is **not** applied |
| `leapMonthMethod` | astronomical (Hồ Ngọc Đức) | Input is solar, so the lunar month/leap flag is derived, not chosen |
| `tuHoaTable` / `tuHoaTableName` | `ZHONGZHOU_WANG_TINGZHI_v1.0` / Trung Châu — Vương Đình Chi | Mậu → Thái Dương Khoa · Canh → Thiên Phủ Khoa · Nhâm → **Thiên Phủ** Khoa. Quan Thư / Quan Ký variants are **not** offered |
| `tuHoaContestedStems` | `["Mậu","Canh","Nhâm"]` | The only three stems any table disagrees on; the other seven are identical everywhere |
| `tuHoaAltTable` / `tuHoaAltTableName` | `TOAN_TAP_BAC_PHAI_v1.0` / Tử Vi Đẩu Số Toàn Tập / Bắc phái | The rejected column, disclosed per chart as `tuHoaVariance` rather than hidden |
| `hoaLinhMethod` | `tam_hop_life_direction` | Hỏa/Linh counted by the hour in the life direction (Dương Nam–Âm Nữ → Hỏa thuận, Linh nghịch; the other pair reverses). The Trung Châu "both thuận" variant is **not** what this engine does |
| `brightnessTable` / `brightnessTableName` | `VI_THAI_THU_LANG_v1.0` / Độ sáng Việt Nam — Vân Đằng Thái Thứ Lang (Tử Vi Đẩu Số Tân Biên) | All 14 × 12 = 168 cells come from this one column. A table named by nationality alone is not reproducible, and that vagueness is what let three Trung Châu cells drift in |
| `brightnessSource` | `{rulesetId, work, author, family, edition, editionStatus, fallback, coverage}` | The provenance block a rebuilder needs: author + work pinned, printed edition declared as *not yet* verified rather than invented |
| `brightnessFallback` | `none` | The engine **never** reads a grade from another school's table. There is no fallback path to get wrong |
| `brightnessAltTable` / `brightnessAltTableName` | `ZHONGZHOU_WANG_TINGZHI_v1.0` / Trung Châu — Vương Đình Chi | The comparison column, disclosed per chart as `brightnessVariance` on the cells this chart actually lands on. **Shown, never used** |
| `brightnessVarianceCoverage` | *một phần* | The divergence list is **not exhaustive** — silence about a cell is not agreement |
| `tableMix` | tứ hóa `ZHONGZHOU_WANG_TINGZHI_v1.0` + độ sáng `VI_THAI_THU_LANG_v1.0` | The hybrid, declared — two whole tables side by side, **never** a cell borrowed from one into the other |
| `palaceOrder` | `nghich_tu_menh_moi_lop` | The twelve labels run nghịch from Mệnh in **every** layer (natal, cung hạn, lưu niên); only the đại vận *progression* is direction-dependent |
| `dauQuanMethod` | `nghich_thang_thuan_gio` | Đẩu Quân = year branch counted nghịch to the birth month, then thuận to the birth hour |
| `timezone` | UTC+7, `source: fixed_assumption` | Reliable for modern VN births; **does not** model historical civil-time changes or DST |
| `disclaimer` | — | Cultural/reference, not scientifically proven |
| `notes` | `{vi, en}` | Short human-readable strings the UI summary card and export text show verbatim |

**Version history.** `1.1` changed two declared things and one formula: `hoaLinhMethod` now counts
Hỏa/Linh in the life direction rather than always "Hỏa thuận, Linh nghịch" (which moved both stars on
Âm Nam / Dương Nữ charts and left every other chart untouched), and `brightnessTable` now *states*
the school the độ sáng table already followed, so a disagreement over a grade can be settled as a
school question instead of relitigated as a bug.

`1.2` fixed the Tứ Hóa table and stopped the remaining school choice from being silent — see
[The Tứ Hóa table is a school choice, and it is now disclosed](#the-tứ-hóa-table-is-a-school-choice-and-it-is-now-disclosed).
Because the ruleset id and note are part of `llm._chart_brief`, and `cache._key` hashes that brief,
the bump invalidates every stored reading by itself; nothing has to be purged by hand.

`1.3` did the same thing to the **độ sáng** table, and renamed the ruleset to admit what it is — see
[The độ sáng table is pinned to one source](#the-độ-sáng-table-is-pinned-to-one-source). Three cells
had leaked in from the Trung Châu column, so the engine declared one brightness table and used two;
they are corrected, the table is pinned to `VI_THAI_THU_LANG_v1.0` with `brightnessFallback: "none"`,
and `check_fate_reader.py` now asserts all 168 cells plus the anchors. The `_KIND_VERSION` bump in
`cache.py` is belt-and-braces on top of the automatic brief-hash invalidation, because a stored
reading that argued from a wrong grade must never be served again.

**Known gaps deliberately not closed here** (they change formulas or need new input, so they are
future, versioned work — the source guidance itself calls the full rule registry a large artifact to
build *after* this versioning): a birthplace + IANA-timezone input with true-solar-time; a
**user-selectable** Tứ Hóa / Miếu-Vượng / day-boundary table (1.3 discloses the alternative but does
not let a reader switch to it, and a complete `ZHONGZHOU_WANG_TINGZHI_v1.0` brightness preset is the
natural next step); per-star provenance ("vì sao an sao ở đây?" at star granularity); and a pinned
printed edition with page-level citations for the độ sáng table and everything else. The ruleset
descriptor is the foundation those build on.

`2.0` is the **interpretation** half of the same work and is described in full in
[The synthesis layer](#the-synthesis-layer-facts-named-rules-records-validator). In one line: the
tables were pinned, and then the *reasoning over* them was still an untraceable prose template, so
`synthesis.py` replaces it with propositions, a whitelist of named rules, traceable records and a
validator — and the casting id and the interpretation id become one id.

### The synthesis layer: facts, named rules, records, validator

`synthesis.py` exists because pinning the tables was only half the problem. A reading still combined
độ sáng, tứ hóa, Tuần/Triệt and three palace layers inside a prose template, so its conclusions could
not be traced, tested or reproduced — and several of them had no source at all. The layer separates
**data**, **school rules**, **synthesis rules** and **output text**, and makes the seams checkable.

**1 — The preset declares itself, module by module.** `MODULES` names a source and an authority level
for star placement, độ sáng, tứ hóa, Tuần/Triệt, palace rotation and the synthesis policy itself. A
module with no verified source is `SOURCE_PENDING`; it is never filled in from another table, and
never by the model. The engine is `FR_VI_HYBRID_VDC_TTL_2.1` — a **hybrid preset with a policy**, not
a school. Statements like "Vương Đình Chi decides where a hóa flies and Thái Thứ Lang decides how far
a star can carry it" are module boundaries chosen by this product, and are labelled as such.

**2 — Facts before prose.** `palace_facts(chart, layer, period)` emits machine-readable
[`Facts`](#) per palace and `Proposition` per star: `star`, `branch`, `natal_palace`,
`decade_palace` (+ `decade_index`), `annual_palace`, `active_palace`, `active_layer`, `brightness`
with its source, `transformation` with its layer and source, `co_stars`, `other_transformations` and
`void_modifiers`. **Four palace fields, never one `palace_name`** — see
[the palace-per-layer bug](#the-regression-that-named-the-refactor) below.

**3 — Rule 0: no Tử Vi scalars.** Nothing emits a coefficient, total, percentage or probability for
cát–hung, intensity, resolution or event likelihood. Results are a finite semantic vocabulary
(`RESULT_TAGS`: `initiative`, `visibility`, `authority`, `friction`, `obstruction`, `delay`, `rework`,
`instability`, `retention`, `loss_risk`, `resolution_path`, `non_linear_manifestation`,
`undetermined`, plus rule-specific tags). Dates, ages, versions and ids stay numbers. `compare.py`
was refactored under the same rule: its hidden 5–98 tally is gone and the verdict band is chosen by a
declared precedence over **named signals** (`ELEMENT_GENERATING`, `BRANCH_LUC_XUNG`, …), returned as
`signals` so the headline is checkable against the reasons.

**4 — Named rules are a whitelist, and a miss is an answer.** Each `NamedRule` carries `rule_id`,
`rule_version`, `trigger_conditions`, `excluded_conditions`, `input_facts`, `result_tags`,
`forbidden_claims`, `authority_type`, `source_id`, `source_location` — and, since 2.1, `output_type`,
`allowed_conclusions`, `exceptions`, `combination_status`, `input_families` and `school_choice` (see
[The rule layer redesign](#the-rule-layer-redesign-21)). There is **no generic
"4 Hóa × 4 độ sáng" matrix**, and no assumption that only Hóa Kỵ interacts with độ sáng. A
combination with no rule returns `NO_SYNTHESIS_RULE` with a fallback narrative that reads each layer
apart and says so outright — deliberately preferred to a smooth sentence nobody can check.

The whitelist holds six rules: `CO_CU_MAO_NATAL_KHOA_KY_TRIET_DIEN` (Thiên Cơ Miếu Hóa
Khoa + Cự Môn Miếu Hóa Kỵ at Mão, Điền Trạch, natal layer, with Triệt and without Tuần), the three
geometry rules `RULE_KINH_DA_FLANK_PALACE_v1`, `RULE_PALACE_LAYER_RESOLUTION_v1` and
`RULE_BRANCH_LIU_HE_v1`, and the two separate-read directives
`RULE_HUA_KE_HUA_JI_SAME_PALACE_v1` and `RULE_PHU_QUAN_TUAN_SEPARATE_READ_v1`. The first rule's
authority is `CROSS_SOURCE_PRODUCT_SYNTHESIS`, **not** `TEXTUAL_DOCTRINE`, because combining a
Vietnamese brightness table with a Trung Châu tứ hóa is this product's decision — and since the
cutover that rule is **retired**, see the next paragraph.

**4a — A rule has a declared lifecycle state, and retirement is a state rather than a deletion.**
`NamedRule.rule_status` is one of `RULE_STATUSES` — `ACTIVE`, `RETIRED` or
`DISABLED_PENDING_DOCTRINE` — with `retirement_reason` and `retired_at` beside it, and
`RULE_STATUSES_UNPUBLISHABLE` names the two states in which a rule may never license a published
conclusion. This exists because one rule ended up in a state the registry could not express.
`CO_CU_MAO_NATAL_KHOA_KY_TRIET_DIEN` is refused on every chart by the §7 claim contract
(`INTERPRETATION_ASSERTED_ON_PENDING_SOURCE`: its `FR_CROSS_SOURCE_SYNTHESIS_2.1` is declared in no
registry and its `source_location` is `SOURCE_PENDING`), yet it sat in `RULES` described exactly like
a rule that publishes daily. Permanently-unpublishable-but-`ACTIVE` is not a state anyone can read
correctly, so it is now `DISABLED_PENDING_DOCTRINE`, reason *"No edition-locked doctrinal support for
the effect/synthesis proposition."*, dated `2026-08-18`.

Three things about retirement are deliberate:

- **The rule stays in `RULES`.** Deleting it would take its id, provenance and regression fixture with
  it, and an id that no longer resolves cannot be audited — every historical claim, record and
  refusal naming it would point at nothing. `RULE_RETIREMENTS` carries the migration record (from/to
  state, reason, prior authority and source, combination key, fixture, and an explicit list of what
  was *not* touched), readable through `retired_rules()`, `rule_status()`, `rule_is_retired()` and
  `retirement_record()`.
- **Matching is unchanged.** `match_rule` still matches it, so canonical facts, records,
  `PatternMatches` and every hash stay exactly as they were. Retirement is enforced at *publication*:
  `claims._synthesis_claims` refuses a retired rule's conclusion with `SYNTHESIS_RULE_RETIRED`.
- **It cannot reword an existing refusal.** That gate fires **only when the type contract found
  nothing**, so a rule that is both retired and contract-refused keeps the refusal code and reason it
  already had. That is what makes the retirement provably non-semantic: measured across seven charts
  (the cutover smoke matrix), `semantic_snapshot_id`, `provenance_hash`, `report_build_id`, every
  component hash, the technical assertion set, the rendered body and the exported PDF text were all
  **byte-identical** before and after. The refused sentence was absent before and is absent after.

**5 — Tuần/Triệt are modifiers, not owners.** No module "owns" a palace, so the old rule "a palace
with Tuần or Triệt is read the Vietnamese way" is gone, and so is the default that they only ever
mean "slow". They emit an independent record whose effect must come from `VOID_EFFECTS` (`delay`,
`obstruction`, `attenuation`, `reversal`, `non_linear_manifestation`, `pattern_invalidation`) and
only via a named rule. The pipeline order is `PROCESSING_ORDER`, declared `PRODUCT_POLICY`.

**6 — No automatic "Khoa giải Kỵ", and the decision is recorded.** A Khoa sharing a palace with a Kỵ
is a *fact* that is stated. Since 2.1 the pair is not merely ruleless — it has a **canonical state**:
`HOA_KHOA+HOA_KY@SAME_CELL` is `SCHOOL_DEPENDENT`, and this preset's recorded decision is
`SEPARATE_READ`, carried by `RULE_HUA_KE_HUA_JI_SAME_PALACE_v1` with its source and version. The two
hóa are read as independent layers everywhere, the phrase is rejected in prose, and "giải" never
means erased, reversed, or a guarantee of no loss. What changed is that the refusal is now a
*decision with a name* rather than a gap, so it cannot be filled differently in the next section.

**7 — Cross-layer interaction is typed, not vetoed.** `relation_between()` /
`cross_layer_records()` classify contact as `SAME_LAYER_SAME_STAR`, `SAME_LAYER_SAME_PALACE`,
`CROSS_LAYER_SAME_STAR`, `CROSS_LAYER_SAME_PALACE`, `CROSS_LAYER_OPPOSITION`, `CROSS_LAYER_TRINE` or
`NO_CONTACT`. A natal Hóa Lộc meeting a đại vận Hóa Kỵ on one star emits
`benefit_theme_present` + `constraint_theme_activated` + `interaction_unresolved` — **not** the old
"chiết Lộc — được rồi lại mất", which was a verdict with no rule behind it.

**8 — Every synthesised sentence is traceable.** `SynthesisRecord` carries the whole chain:
`ruleId`, `ruleVersion`, `rulesetId`, stars and star systems, branch, all three palace names plus
`decadeIndex`, brightness values + source, transformations + layer + source, co-stars, void
modifiers, relation type, input facts, result tags, forbidden claims, unresolved conflicts, authority
type, source id, source location and a deterministic `narrativeSpanId`. Same chart, same span ids —
so changing a rule finds every span that depended on it.

**9 — Authority levels are declared, never implied.** `TEXTUAL_DOCTRINE`,
`SOURCE_SPECIFIC_INFERENCE`, `CROSS_SOURCE_SYNTHESIS`, `CROSS_SOURCE_PRODUCT_SYNTHESIS`,
`PRODUCT_POLICY`, `NARRATIVE_TEMPLATE`, `SOURCE_PENDING`, `UNSUPPORTED`. No edition, page or doctrine
label is invented to fill a gap.

### The rule layer redesign (2.1)

`FR_VI_HYBRID_VDC_TTL_2.1` closes the gap the 2.0 layer left open. 2.0 stopped the *engine* from
inventing conclusions; it did not stop the **narrative model** from doing the same work informally.
The brief described facts in prose, so the model re-derived them: it named branch relations the
engine never asserted, decided for itself which layer's palace a configuration "hit", and joined two
facts into a conclusion no rule licensed. Each of those is a pipeline stage happening in the wrong
place, and the fix is to make the pipeline one-directional and enforce it in code:

```
Raw birth data → Canonical calculations → Canonical facts → Rule matching
               → Approved synthesis → Narrative
```

`synthesis.PIPELINE` states it as data. Each stage may read only what the stage before produced, and
the narrative stage may read only approved synthesis.

**1 — The canonical fact layer (`canon.py`).** Every technical datum is computed once, frozen, and
given a stable `fact_id` (`family:subject[@layer]=value`). Six families:

| Family | Example `fact_id` | Carries |
| ------ | ----------------- | ------- |
| `star_position` | `star_position:KINH_DUONG=MUI` | which branch a star occupies; lưu stars are separate facts (`LUU_` prefix) |
| `flanked_branch` | `flanked_branch:KINH_DA=NGO` | a branch pinched by a known pair, **branch only** |
| `palace_mapping` | `palace_mapping:NGO@DECADE#3=Nô Bộc` | what one layer calls one branch |
| `branch_relation` | `branch_relation:TI_THAN=LIU_HE` | `LIU_HE` / `LUC_XUNG` / `TAM_HOP` / `LUC_HAI` / `TUONG_HINH` / `TUONG_PHA` / `SAME_BRANCH` / `NO_RELATION`, with `participants` (1–3 branches), the full `codes[]` + `alsoCodes[]`, and `formationStatus` (`MEMBERSHIP` / `PARTIAL` / `COMPLETE`) with `occurrenceIds` and `directedEdges` |
| `void_position` | `void_position:TRIET=MAO` | where Tuần/Triệt sit; meaning still needs a rule |
| `transformation` | `transformation:HOA_KY@CU_MON@NATAL=MAO` | one tứ hóa with its source cycle |

`canon.fact_lines()` puts the load-bearing ones into the brief as a table to **say**, not inputs to
reason from, and `POST /api/synthesis {"facts": 1}` returns the whole layer.

**2 — Geometry and naming are separated, and the fusion is unrepresentable.** A
`star_position`, `flanked_branch` or `branch_relation` fact that carries a palace name — in its
subject, its value, or anywhere in its nested detail — raises `canon.GeometryLeak` **at
construction**. Geometry says `KINH_DA flank branch NGO`; what Ngọ is *called* is a separate
`palace_mapping` fact per layer, resolved through the single `synthesis.palace_map` resolver. This
is not pedantry: "Kình Đà giáp bản mệnh" stored as one fact is a geometry fact welded to a natal
label — true on the natal board, wrong the moment the same cell is read in a đại vận or a lưu niên,
and invisible in prose because the sentence never says which board it means. The guard earned its
keep immediately: the first draft of `_anchor_branches` labelled its anchors "Mệnh nguyên cục" and
was refused, which is why they are now layer-scoped **anchor-branch codes** (`NATAL_ANCHOR`,
`DECADE_ANCHOR#3`) rendered for display by `canon.anchor_label()`.

### The canonical relation layer

**`relations.py` is the only place a quan hệ địa chi is decided.** Before it there were three
tables — `canon`'s codes, `tuvi`'s Vietnamese display words and `compare`'s con giáp frozensets —
and **none of them knew tương hình or tương phá existed at all**, so a reading that wanted to
mention a hình had no engine answer to quote.

| Code | Vietnamese | Members |
| ---- | ---------- | ------- |
| `LIU_HE` | lục hợp | 6 pairs: Tý–Sửu, Dần–Hợi, Mão–Tuất, Thìn–Dậu, Tỵ–Thân, Ngọ–Mùi |
| `LUC_XUNG` | lục xung | 6 pairs, the facing cell (six away) |
| `TAM_HOP` | tam hợp | 4 **triads**: Thân–Tý–Thìn, Dần–Ngọ–Tuất, Tỵ–Dậu–Sửu, Hợi–Mão–Mùi |
| `LUC_HAI` | lục hại | 6 pairs: Tý–Mùi, Sửu–Ngọ, Dần–Tỵ, Mão–Thìn, Thân–Hợi, Dậu–Tuất |
| `TUONG_HINH` | tương hình | 2 triads (Dần–Tỵ–Thân *vô ân*, Sửu–Tuất–Mùi *trì thế*), the Tý–Mão *vô lễ* pair, and 4 **tự hình** singletons (Thìn, Ngọ, Dậu, Hợi) |
| `TUONG_PHA` | tương phá | 6 pairs: Tý–Dậu, Mão–Ngọ, Tỵ–Thân, Dần–Hợi, Sửu–Thìn, Mùi–Tuất |
| `SAME_BRANCH` / `NO_RELATION` | — | the same cell; and a real answer, not an invitation to find something |

**A relation is not a pair.** Every group is a `BranchRelation` with a sorted `participants` tuple of
one, two or three branches plus a `kind` (`SELF` / `PAIR` / `TRIAD`), a `variant` (`VO_AN`,
`TU_HINH`, `KIM_CUC`…), a stable `group_id` such as `TUONG_HINH:DAN_TI_THAN`, and `directed_edges`
where the doctrine gives the relation a direction — vô ân runs Dần → Tỵ → Thân → Dần rather than as
three symmetric pairs, trì thế runs Sửu → Tuất → Mùi → Sửu, and vô lễ is the mutual Tý ↔ Mão.
Modelling a relation as a symmetric pair is precisely what kept tương hình out of the engine — tam
hình has three members and tự hình has one — so a school that later reads a four-branch cục needs a
row in `GROUPS`, not a refactor.

**Membership, partial and complete are three different claims.** "Hợi and Mão are both in the Mộc
trine" and "this chart forms the Mộc trine" are not the same statement, and collapsing them is how a
two-of-three becomes a full tam hợp in prose:

| Status | Question | Answered by |
| ------ | -------- | ----------- |
| `MEMBERSHIP` | do these two branches belong to this group? | `relations_between` / `view` |
| `PARTIAL` | some but not all of the group is on the board | `formations` |
| `COMPLETE` | every member is (for tự hình: two independent occurrences) | `formations` |

`RelationFormation.token` is the name the pinned tests use — `TAM_HOP_PARTIAL`, `TAM_HOP_COMPLETE`,
`TAM_HINH_COMPLETE`, `TU_HINH_COMPLETE`. Because `PARTIAL` needs at least two present members it can
only ever describe a triad; a two-branch group is all or nothing.

**Formations are evaluated against occurrences, not branches.** An `Occurrence` is a branch plus an
`occurrence_id` saying which pillar or anchor put it there, so a formation reports what it was formed
from (`occurrenceIds`) and how many times it forms (`count`). That is the whole of the tự hình rule:
one Thìn is not a tự hình, two Thìn in two pillars is. It caught a real defect immediately — `canon`
first passed each anchor's *reason set* as occurrences, so a Ngọ that was both the natal anchor and a
flanked branch "occurred twice" and published a tự hình no classic would recognise. An anchor is
**one cell however many things make it interesting**; the repeat has to come from a second real
place, which on this engine means the bát tự pillars.

**One dominant code, by declared precedence.** Several groups can cover the same two branches (Tỵ–
Thân is lục hợp **and** tương hình **and** tương phá), so `relation(a, b)` resolves through one
declared order: `SAME_BRANCH → LUC_XUNG → LIU_HE → TAM_HOP → LUC_HAI → TUONG_HINH → TUONG_PHA →
NO_RELATION`. Binding beats breaking.

**But a consumer must never calculate from that headline.** `relation()` answers "what is this pair
called"; for an overlapping pair it discards two thirds of the truth. Consumers call `view()` or
`relation_codes()` and act on **every** applicable code, and `check_fate_reader` lints for the narrow
call outside `relations.py` and `canon.py` (which uses it only to choose the headline it publishes,
with the full `codes[]` beside it). Not hypothetical: reading only the headline had `compare.py`
publishing Tỵ–Thân as a plain compatible pairing and dropping both the hình and the phá in silence.

| Question | Function |
| -------- | -------- |
| the headline code — a label, never a calculation input | `relation(a, b)` |
| the whole pairwise answer: headline + `codes[]` + `alsoCodes[]` + groups | `view(a, b)` |
| every code covering two branches | `relation_codes(a, b)` |
| every group covering two branches | `relations_between(a, b)` |
| what a board **forms**, whole or in part, from named occurrences | `formations(occurrences)` |
| the completed formations only | `relations_among(branches)` |
| the facing branch / the two trine partners / the lục hợp partner | `opposite`, `trine_partners`, `liu_he_partner` |

**Consumers project, they do not compute.** `tuvi.branch_relation` maps the codes onto its four
display words through a declared table (`_REL_FROM_CANONICAL`), scanning the whole code list in
precedence order — deliberately lossy, because a palace only *reaches* another by holding, trining or
facing it, so lục hợp / lục hại / hình / phá read as "không liên hệ" **there** and nowhere else.
`compare.py` maps them onto its con giáp signals the same way and returns a **list**, because an
overlapping pair really is more than one thing: Tỵ–Thân now yields one harmony line and two friction
lines (tương hình, tương phá as soft conflicts) instead of one harmony line and silence.

> **A bug this removed.** `compare.py` tested `frozenset({ba, bb}) in _TAM_HOP` against a list of
> *three*-branch triads. A two-element set can never equal a three-element one, so
> `SIGNAL_BRANCH_TAM_HOP` — the first member of `_STRONG_HARMONY` — was **unreachable on every chart
> ever compared**, and a trine pairing read as no branch relation at all. Nothing failed; the verdict
> was simply one band low. Reading the answer from the canonical layer deleted the copy and the bug
> together.

**The audit is five-part** (`tools/check_fate_reader.py` §25 and §26), because a behavioural check can
only prove the copies currently agree, not that a fourth is never added:

1. **The table** — coverage, group counts, `participants` shape, totality and symmetry over all 144
   ordered pairs, and the pinned regressions **Tỵ–Thân = `LIU_HE`**, **Mão–Tuất = `LIU_HE`**,
   **Tý–Mão = `TUONG_HINH`**, **Mão–Ngọ = `TUONG_PHA`** — plus the precedence cases that make two of
   them non-obvious (Dần–Hợi lục hợp over phá, Dần–Tỵ lục hại over hình, Mùi–Tuất hình over phá).
2. **A source lint** over every `fate_reader/*.py` except `relations.py`, failing on branch-relation
   arithmetic itself — `(x ± 6) % 12`, `% 12 == 6`, `abs(...) == 6`, `% 12 in (4, 8)`, a
   `(x+4, x+8) % 12` trine generator, or a `frozenset` pair table. It found ten live sites, all now
   calling the layer.
3. **A timeline sweep** over all nine fixture charts that walks the finished chart and re-derives
   every published relation — `relMenh`, `relQuan`, `relLuuMenh`, `shapesCore`, and the
   `xungPalace` / `tamHopPalaces` table on the natal board and every đại vận. It immediately caught
   `highlights.outwardHoa`, which published a relation with only a `branchName` and no `branch`, so
   its claim could not be re-derived at all; the rows now carry the chi.
4. **The formation pins** — Tỵ–Thân → all three codes; Hợi–Mão → `TAM_HOP_PARTIAL` and *not*
   `COMPLETE`; Hợi–Mão–Mùi → `TAM_HOP_COMPLETE`; Dần–Tỵ–Thân → `TAM_HINH_COMPLETE`; one Thìn → no tự
   hình; two Thìn in two pillars → `TU_HINH_COMPLETE` with both `occurrenceIds` and `count == 1`;
   four Thìn → `count == 2`; every tương hình group carries its directed cycle and no symmetric code
   carries one. It also pins the fix to `relations_between(4, 4)`, which used to answer with the pair
   groups Thìn merely belongs to (lục xung with Tuất, and four more).
5. **A consumer-contract lint** forbidding `relation()` / `canon.branch_relation()` outside the
   canonical layer, plus a per-chart sweep asserting every pair fact's `codes[]` equals the canonical
   answer and every formation fact's `token`, `present`/`missing` and status are consistent with its
   group.

**3 — A rule declares its contract.** Beyond conditions and prose, every `NamedRule` states
`output_type` (`PALACE_GEOMETRY_EFFECT`, `TRANSFORMATION_EFFECT`, `BRANCH_RELATION_EFFECT`,
`PALACE_LAYER_RESOLUTION`, `SEPARATE_READ_DIRECTIVE`), `allowed_conclusions` (a finite whitelist from
`CONCLUSIONS`) and `exceptions` (from `EXCEPTIONS`). Without them a reader of the code cannot tell an
authorised conclusion from an elaboration the model added. `input_families` names the canonical fact
families the rule consumes.

Geometry rules live in the **same** registry — there is one registry — and are kept out of
`match_rule()` by `output_type`. `_conditions_hold()` additionally **fails closed** on a condition
key it does not understand, so a geometry rule's `factFamily` can never be silently ignored and fire
on every palace in the chart.

**4 — A combination has exactly one canonical state.** `COMBINATIONS` maps a combination key to one
of `SUPPORTED_SYNTHESIS`, `SEPARATE_READ`, `SCHOOL_DEPENDENT` or `NO_RULE`, plus the rule that
carries the decision. A `SCHOOL_DEPENDENT` entry records **which school this ruleset follows and
why** (`school_choice`) — the point being that both readings exist in the literature, and what must
not exist is a product that picks one per paragraph. Khoa với Kỵ was exactly that; it is now
`SCHOOL_DEPENDENT → SEPARATE_READ`, recorded with a source and a version. An unknown combination
returns `NO_RULE` from `UNKNOWN_COMBINATION` rather than being guessed at.

**5 — Merging is enforced in application code, not by the prompt.**
`synthesis.synthesis_licence(fact_ids, combination, rule_id)` returns a `SynthesisLicence`:

- fewer than two facts → granted (`SINGLE_FACT`) — nothing was joined;
- two or more → granted **only** when a named rule governs the combination *and* its
  `combination_status` is `SUPPORTED_SYNTHESIS`;
- otherwise refused, with the reason and the deciding rule attached.

`synthesize()` runs it on every record, and a refused record carries `separateReadings` — one
sentence per fact — which the narrative renders **instead of** a merged conclusion. So the refusal is
something the reading *does*, not something the prompt asks for. `audit_synthesis(records)` catches a
record that claims a licence it was not given and runs from the invariant checks and the basis
appendix.

**6 — The narrative model is told it is the last stage.** `_PIPELINE_RULE_VI` / `_EN` (appended to
both personas) forbid the four earlier-stage acts by name: re-deriving a placement, naming a branch
relation, choosing which layer's palace is affected, and joining two facts. It also fixes the tone
rule the display section below depends on — keep the prose readable, and put no rule ids in it.

**7 — The reader gets a basis appendix, not footnotes in the prose.** `synthesis.reading_basis()`
computes, on the server and from the same records the reading was rendered from: every named rule
applied and what it was applied to, its `allowed_conclusions` and `exceptions` in words, its source
and authority, the school choice for a contested combination, the ruleset id and version, the
pipeline, each module's source, and how many combinations are still `NO_RULE`. It ships as
**“Cơ sở luận giải & quy tắc áp dụng”** in two places:

- **Web** — a `<details>` block (`.fr-basis`) appended after the aspect cards, collapsed by default
  and lazily fetched from `POST /api/synthesis {"basis": 1}` on first open.
- **PDF** — `api._basis_section()` renders it as a final document section, so `/api/export-pdf`
  carries the appendix with the machinery it already had.

This is the resolution of a real tension: provenance must be *available*, because a reading nobody
can audit is a reading nobody can correct — but a rule id inside a sentence is noise to every reader
who is not auditing. The narrative body therefore stays free of engine vocabulary, and the trail is
one click away.

**Cache.** Every reading kind rotates (`aspects` 13, `dai_van` 14, …): the brief carries a new locked
fact table and the persona a new pipeline rule, and a reading written under the old one asserts
relations the engine never authorised.

#### The regression that named the refactor

On the profile this work was filed against, the 23–32 đại vận sits at Dần and its Tử Vi Hóa Quyền is
at **Thìn** — `natal_palace: Quan Lộc`, `decade_palace: Phúc Đức`. A shipped sentence read *"Khoảng
2012–2015, Hóa Quyền Tử Vi vào Mệnh vận…"*, which is a different palace of a different layer. The fix
is **not** a word swap: the facts now carry one palace per layer, and `validate_narrative()` rejects
the sentence, naming the right answer — *"Tử Vi Hóa Quyền nằm tại cung Phúc Đức của bàn đại vận ở
Thìn, chồng lên cung gốc Quan Lộc"*. The validator resolves which đại vận a sentence means from its
age span or the years it names; when that is ambiguous it rejects only a palace that is wrong for
every candidate period, so it never guesses.

#### Palace names are derived, and they are always labelled

The first pass separated the three layers into their own fields. The audit that followed asked the
harder question — *where does a palace name in a sentence actually come from?* — and closed the
remaining gaps.

**A palace name is a function, not a value.** `palace = palace_map[layer][branch]`, and
`derive_palace()` is the only sanctioned way to obtain one. There is no `report_palace` and no
free-form `active_palace` that could hold an answer from another layer. The maps come from a
**cycle**: `natal_cycle()`, `decade_cycles()` (twelve of them) and `annual_cycle()`, each carrying
its own `menh_branch` and its own stem.

**Two cycles that share a stem are still two cycles.** `source_cycle_id` (`NATAL:Đinh Mão`,
`DECADE:3:23-32:Nhâm`, `ANNUAL:2026:Bính`) is on every transformation record, and records are keyed
on it. On the reference profile the 3–12 and 23–32 đại vận are *both* Nhâm, so both send Hóa Quyền
to Tử Vi at Thìn — and the decade palace is **Quan Lộc** in the first and **Phúc Đức** in the
second. Merging them on (star, transformation, stem) makes that difference unrepresentable, which is
why `transformation_records()` never does.

**`palace_stem_at_branch` and `transformation_source_stem` are different fields.** They coincide for
a đại vận (a period's stem *is* its palace's stem), which is exactly what made one shared field look
harmless until a natal or annual transformation landed in that palace.

**§5 — three labels, and nothing else.** `palace_token()` renders `<cung> gốc`,
`<cung> của bàn đại vận` and `Lưu <cung> năm <năm>`. A bare palace name in a sentence that makes a
transformation claim is rejected (`PALACE_TOKEN_UNQUALIFIED`), and so is a fused label —
"Mệnh vận", "Phúc Đức vận", "Tài Bạch hạn". The brief hands the model the **finished token** for
every transformation rather than a name plus a layer word, because a model given the two parts will
eventually staple them together.

**§2 — the section controller picks the layer.** `interpret_dai_van_detail` reports
`focus_layer=DECADE` for one named period; the aspect readings report `focus_layer=NATAL`; the đại
vận overview spans every period (`all_periods=True`) and imposes no single focus. A transformation
claim in a focused section that names palaces without naming the focus layer's is
`FOCUS_LAYER_NOT_REPORTED` — the model is never left to choose the layer. (The JSON aspect-summary
path validates grammar and correctness but does not enforce focus: with no regeneration available
there, enforcing it would delete a sentence instead of fixing it.)

**§6 — an annual palace is only asserted for the year the chart was cast for.** A chart carries one
lưu niên. A sentence naming `Lưu <cung> năm 2012` on a chart cast for 2026 is
`ANNUAL_PALACE_UNRESOLVED`: recast the chart for that year, or do not claim it. Nothing is
hard-coded.

**§1 — the provenance trace.** `provenance_trace()` emits one row per transformation span with
`source_layer`, `source_cycle_id`, `source_stem`, `palace_stem_at_branch`, `target_star`,
`target_branch`, `natal_palace`, `decade_palace`, `annual_palace`, `focus_layer`, the emitted palace
token and a `narrative_span_id`. Read it *before* changing anything:

```powershell
cd webapp
python tools\fate_reader_dependency_report.py --trace --period 3
```

It is also `POST /api/synthesis` with `trace: true`, and it is embedded in the dependency report.



`validate_narrative(text, chart, period_index=None, focus_layer=None)` returns one record per
violation (`LAYER_PALACE_MISMATCH`, `PALACE_TOKEN_UNQUALIFIED`, `ANNUAL_PALACE_UNRESOLVED`,
`FOCUS_LAYER_NOT_REPORTED`, `TU_VI_SCALAR`, `AUTOMATIC_KHOA_GIAI_KY`, `ABSOLUTE_CLAIM`,
`AUTOMATIC_CAREER_CLAIM`, `CROSS_LAYER_CANCELLATION`), each with the sentence, its index and the
correct answer. It only inspects sentences that make a **transformation claim** — one that names a
star and its hóa — so ordinary palace prose is never touched. Every prose path in `llm.py` runs
through `_respond_checked()`: on a violation the
reading is **regenerated once** with the violations quoted back (`correction_prompt`), and if it
still violates, the offending sentences are dropped (`strip_violations`) and the drop is logged. The
aspect-summary path validates each aspect's prose inside the JSON envelope the same way. A missing
sentence is recoverable; a sentence naming the wrong palace of the wrong layer is what caused this.

Two failures it is built to catch by name: a Cự Môn Hóa Kỵ turned into "hợp nghề nói / tư vấn / pháp
lý / bán hàng" (a career conclusion may only come from the career palace with a rule behind it), and
"chắc chắn hao hụt" / "chắc chắn không hao hụt" read off độ sáng.

#### Where it surfaces

- `llm._chart_brief` prints the ruleset, module sources, Rule 0, the removed rules and **every
  synthesis record** with its rule id, tags, forbidden claims and span id. The model's job is to say
  those records in Vietnamese, not to combine facts itself.
- `POST /api/synthesis` returns `{ruleset, records, crossLayer, noSynthesisRule, counts}` for a
  chart (`periodIndex` to include one đại vận; `report: true` for the dependency report, which also
  carries the cycles, the provenance trace and every transformation record; `trace: true` for the
  trace on its own).
- `POST /api/validate` checks arbitrary reading text against a chart — paste a paragraph from an old
  PDF and be told which rule it breaks. Takes an optional `periodIndex` and `focusLayer`, and accepts
  `sections` instead of `text` to check a whole document, including whether the same fact is rendered
  the same way on every page.
- `pdf.py` stamps the ruleset id + version, the six module sources with their authority levels, and
  the synthesis policy onto the export and into the PDF metadata. On the technical export it opens
  the document; on the reader's export it is carried at the end under **Phương pháp & nguồn**
  (`stamp: False`), because that is where the page keeps ruleset ids.
- `tools/fate_reader_dependency_report.py` prints (or `--json` emits) the dependency report: removed
  rules and their replacements, every record and span, cross-layer relations, and every combination
  still answering `NO_SYNTHESIS_RULE`.

#### What was removed, and must not come back

`REMOVED_RULES` is the machine-readable list, and `check_fate_reader.py` asserts each one stays
rejected: the 4 Hóa × 4 độ sáng matrix; "only Hóa Kỵ meets độ sáng"; Tuần/Triệt owning a palace's
school; Tuần/Triệt meaning only "slow"; automatic Khoa giải Kỵ; the cross-layer "được rồi lại mất"
verdict; the Cự Môn Hóa Kỵ career conclusion; and the single shared `palace_name` field.

#### Tests

`check_fate_reader.py` gained the six cases every named rule owes — positive, near-miss, different
palace, different layer, conflict, no-rule — each also a reverse test (drop a condition, the rule
must go dark), built from **minimal synthetic fixtures** so an unrelated star on a real chart cannot
fire the rule for the wrong reason. On top of that sit the five golden fixtures (A–E) on the real
profile, the Rule 0 checks, the module-declaration checks and the palace-per-layer checks.

The audit added a provenance suite and seven **mutation tests**, each of which must fail:

| Mutation | Expected |
| -------- | -------- |
| The annual palace used for a đại vận hóa | `LAYER_PALACE_MISMATCH` |
| The natal palace used for a đại vận hóa | `LAYER_PALACE_MISMATCH` |
| The right palace with the wrong layer suffix (`Phúc Đức gốc`) | `LAYER_PALACE_MISMATCH` |
| A bare palace name in a transformation claim | `PALACE_TOKEN_UNQUALIFIED` |
| A fused label (`Mệnh vận`) | `PALACE_TOKEN_UNQUALIFIED` |
| A lưu niên palace for a year the chart was not cast for | `ANNUAL_PALACE_UNRESOLVED` |
| A focused section that never names its own layer | `FOCUS_LAYER_NOT_REPORTED` |

plus the two reverse tests (the sanctioned sentence passes; prose with no hóa is untouched), the
"two cycles sharing a stem stay two records" check, and the "one branch, three different palaces
across the three layers" check.

### The độ sáng table is pinned to one source

**The defect was the label, and the label let cells drift.** The brightness table was declared only
as `pho_thong_viet_nam` — "bảng độ sáng phổ thông Việt Nam" — which names no author, no book and no
edition, so no cell could be checked against anything. A reviewer holding an exported chart could
see that Thiên Cơ at Mão (Miếu) and Thiên Đồng at Hợi (Đắc) were Vietnamese readings, while **Thái
Dương at Sửu (Hãm) and Thái Âm at Sửu (Miếu) were the Trung Châu pair** — the file used two tables
and declared one, and no reading produced from it was reproducible.

How the wrong pair got in is worth recording, because the reasoning looked sound: an earlier revision
argued from *doctrine* — the Sun and Moon must be opposite grades on the nocturnal/diurnal Sửu/Mùi
axis, so at Sửu the Moon is Miếu and the Sun Hãm — and wrote that in, with a comment calling both-Đắc
"the one impossible combination". Vân Đằng Thái Thứ Lang gives **both Đắc at Sửu and at Mùi** (Nhật
Nguyệt đồng cung — they share the palace on that axis), Thái Âm **Vượng at Tý** and **Miếu at Hợi**.
Doctrine is not a source; deriving a cell instead of reading it off the named table is exactly how a
table stops being one table.

What `1.3` does:

1. **Pin the source.** `BRIGHTNESS_TABLE_ID = "VI_THAI_THU_LANG_v1.0"`, with `brightnessSource`
   carrying author, work, family, edition status and `fallback: "none"`. The edition and page range
   are declared **unverified** rather than invented — a fabricated citation is worse than an admitted
   gap, because it looks checkable.
2. **Fix every mixed cell**: Thái Dương Sửu → Đắc, Thái Âm Sửu → Đắc, Thái Âm Tý → Vượng.
3. **Forbid the fallback.** `_brightness()` reads the pinned table or returns `""` for a star that
   carries no grade. `_BRIGHTNESS_ALT_CELLS` is a comparison column that is displayed and never read.
4. **Assert the whole table.** `check_fate_reader.py` checks all 14 × 12 cells are present and valid,
   that every `BRIGHTNESS_ANCHORS` cell matches, that each published `bright` on a chart equals the
   table, and that no "alternative" grade equals the grade in use (which would mean a foreign cell
   had been copied in). Reverting any of the three cells fails the run twice over.
5. **Regenerate the dependent readings.** The ruleset note is inside `llm._chart_brief` and
   `cache._key` hashes the brief, so every stored reading rotates on its own; `_KIND_VERSION` is
   bumped as well so the regeneration is explicit rather than incidental.
6. **Stamp the ruleset onto every PDF.** `pdf.py` writes the ruleset id (`FR_VI_HYBRID_1.3` at the
   time, `FR_VI_HYBRID_VDC_TTL_2.1` today) with `độ sáng
   VI_THAI_THU_LANG_v1.0 · tứ hóa ZHONGZHOU_WANG_TINGZHI_v1.0` under the title *and* into the PDF's
   `/Subject` and `/Keywords` metadata — server-owned, like the confidentiality footer, so a client
   cannot strip or forge it. This is the step that makes an exported reading auditable at all: the
   reviewer who found this bug could not tell from the PDF which table its grades came from.

**The ruleset was renamed `FR_VI_HYBRID_1.3`** (and, at `2.0`, `FR_VI_HYBRID_VDC_TTL_2.0`). Keeping
`FR_VI_CORE` while the tứ hóa half is Trung
Châu would repeat the original sin at a larger scale: a reader told "Vietnamese ruleset" who then
meets a Vương Đình Chi tứ hóa cannot tell a declared choice from a bug. A hybrid of two *whole*
pinned tables is a legitimate product decision; a hybrid assembled cell by cell is not, and the name
now says which one this is.

**If a Trung Châu reading is wanted, it is a second preset, not an edit.** A complete
`ZHONGZHOU_WANG_TINGZHI_v1.0` brightness table with its own tứ hóa and interpretation family, chosen
per chart and recorded on the saved chart — the same shape as the user-selectable Tứ Hóa table listed
under known gaps. Editing single cells of the Vietnamese table toward it is precisely the failure
this section documents.

### The Tứ Hóa table is a school choice, and it is now disclosed

**Seven of the ten stems are word-for-word identical in every transmitted table. Mậu, Canh and Nhâm
are not**, and in all three the argument is about **Hóa Khoa**. (Canh's Kỵ moves in some columns too
— the Bắc phái gives it Thiên Tướng — but not in the one this engine discloses, which differs on Khoa
alone.) This is the
single most consequential unstated assumption an engine like this can carry, because a Khoa in a
different palace moves the whole "được nâng đỡ / có danh" thread of a reading — and a Khoa that lands
*with* the same stem's Kỵ changes which two hóa share one palace, which is a fact the reading must
state (and, since `2.0`, must **not** turn into "Khoa giải Kỵ" without a named rule — see
[The synthesis layer](#the-synthesis-layer-facts-named-rules-records-validator)). Two tables can
therefore describe different palaces, with nothing on the page to show a choice was made.

**The engine was a hybrid, and that was a real defect, not a preference.** Mậu (Thái Dương Khoa) and
Canh (Thiên Phủ Khoa) follow the **Trung Châu — Vương Đình Chi** column, while Nhâm carried **Tả
Phụ** Khoa from the *Tử Vi Đẩu Số Toàn Tập* / Bắc phái column — a combination no source teaches,
declared as `tuHoaTable: "trung_chau"`, contradicting the engine's own Mậu and Canh rows on one row
in ten. Nhâm now reads **Thiên Phủ**, which the Toàn Thư, the Mân phái and Vương Đình Chi all give
and which Vietnamese chart sites cast today, so the table is one school's throughout.

**What changes for a reader.** Only Nhâm-stem layers move — the natal set of a Nhâm-year chart, and
any đại vận or lưu niên whose stem is Nhâm. On such a chart Hóa Khoa leaves whichever palace holds Tả
Phụ and joins Thiên Phủ; where Thiên Phủ shares a palace with Vũ Khúc (Nhâm's Hóa Kỵ), the two hóa
now share one palace instead of sitting apart. Since `2.0` that co-location is reported as a fact and
nothing more: without a named rule it is **not** "Khoa giải Kỵ", and the two hóa are read as
independent layers.

**The rejected column is kept and stated, not discarded.** `tuvi._hoa_variance(ordered, can)` resolves
*both* tables and returns one entry per hóa that differs, naming the star, palace and branch on each
side plus `samePalace`, `resolvesKy` and `altResolvesKy` (whether that side's Khoa shares a palace
with its own Kỵ — a placement flag, not a conclusion).
It returns `[]` for the seven agreed stems, so it is silent unless there is genuinely something to
disclose. It is attached in three places — `chart.tuHoaVariance` (natal stem), `daiVan[].tuHoaVariance`
and `luuNien.tuHoaVariance` — and surfaced three ways:

- **In the brief** (`llm._variance_lines`), as a `⚠ KHÁC BIỆT PHÁI` block that tells the model to
  present the placement as a school choice rather than the only truth, and states the co-location as
  a fact while forbidding the "Khoa giải Kỵ" conclusion outright. Ngũ Hổ Độn hands the same stem to
  the natal chart and to
  two of the twelve periods, so repeats collapse to a one-line pointer instead of printing the same
  paragraph four times.
- **In the UI**, as a "Điểm các phái bất đồng / Where the schools disagree" summary card, deduplicated
  and capped at the same age the readings stop at (80) — a disclosure about the decade from 114 is
  noise, not transparency. Its stars, palaces, branches and hóa labels are added to
  `translate.collect_terms`, and the bare hóa labels are now in the glossary, so the card resolves to
  English with no extra model call. The school *names* stay in Vietnamese: they are proper nouns.
- **In the export text**, so a shared or downloaded chart carries the choice with it — and, since the
  fix below, the same co-location sentence the card shows, from the same i18n key, so the two
  surfaces cannot say different things about one placement.

#### The copy the engine ships is held to the synthesis rule too

`2.0` forbade "Khoa giải Kỵ" without a named rule, and the brief, the validator and the reading all
honoured it. The **summary card did not**, because nothing ever checked it. `validate_narrative`
guards what the *model* writes; a hard-coded i18n string is written by us, months earlier, and goes
to the reader unread by any check.

So one shipped document said both things about one pair of hóa:

| Where | What it said | Author |
| ----- | ------------ | ------ |
| Page 2 — "Điểm các phái bất đồng" card (`sum.varianceKhoa`) | "Hóa Khoa đồng cung Hóa Kỵ — **Khoa giải Kỵ, cung đó phải luận nhẹ đi**" | the app, hard-coded |
| Page 21 — the đại vận 1 reading, same Hóa Khoa Thiên Phủ + Hóa Kỵ Vũ Khúc at Tý | "đọc là hai lớp độc lập, chưa có quy tắc tổng hợp" | the model, validated |

Both sentences describe `resolvesKy` on **đại vận 1 of the 6/5/1987 nữ profile** — one flag, two
opposite verdicts, in one file. It is not a narrative defect and no prompt could have fixed it: the
stricter rule was being enforced on the layer that can be regenerated and not on the layer that
cannot.

- **`synthesis.validate_static_copy(text, chart=None)`** applies §3 to engine-authored copy, with
  **nothing licensed by default** — a string written before any chart exists cannot have had a rule
  fire for it. It runs in **both languages** (`_SYNTHESIS_VERB_EN_RE`, `_HOA_MENTION_EN_RE`), because
  the English card asserted the same thing in words the Vietnamese verb list cannot see
  ("so that palace must be read as cushioned"), and it is **stricter on word order** than the
  narrative check: there a verb must have a hóa named on each side, which protects a legitimate piece
  of advice ("Hóa Lộc ở Tài Bạch, Hóa Kỵ ở Điền Trạch — cần cân bằng chi tiêu"); static copy gets no
  such licence, because "Hóa Khoa đồng cung nên Hóa Kỵ **được làm nhẹ đi**" is the natural
  Vietnamese phrasing of the claim being refused.
- **Negation is clause-scoped** (`_clause_around`), not sentence-scoped. "Bộ quy tắc này không có
  quy tắc có tên cho 'Khoa giải Kỵ'" is the policy being stated and passes; "Hóa Khoa không đứng ở
  đó, nhưng Hóa Kỵ được làm nhẹ đi" negates the first clause and asserts the synthesis in the second,
  and is caught.
- **The four strings were rewritten** to what the engine actually holds: the co-location as a fact
  about placement, plus the no-rule status. No verdict, in either language, on the card or in the
  export.
- **Check 21 (`check_shipped_copy`) walks every i18n string in `fate_reader.js`**, not the two that
  were found, so any future UI string that joins two hóa with a conclusion verb fails before a reader
  sees it. It pins the shipped sentences and an unnamed paraphrase as regressions, pins the
  replacements as passing, and asserts the reporter's acceptance criterion directly: with
  `synthesis_rule_id == null`, none of *giải · làm nhẹ · triệt tiêu · bù lại · hóa giải · khuếch đại*
  may be produced — by the model **or** by the app.

The doctrine itself is untouched: a named `KHOA_GIAI_KY_*` rule may still be added later, and then it
applies on page 2 and page 21 alike, which was always the point.


### `POST /api/synthesis` · `POST /api/validate`

The traceability layer, and the gate over it. Neither calls the model, so both answer instantly and
work with the AI off.

`POST /api/synthesis` takes `{chart, periodIndex?, report?, basis?, facts?}` and returns
`{ruleset, records, crossLayer, noSynthesisRule, counts}` — the synthesis records for the natal and
lưu niên layers plus, when `periodIndex` is given, that đại vận. Each record carries its `ruleId`
(or `NO_SYNTHESIS_RULE`), the facts it was built from (`factIds`), the combination it answers
(`combinationKey`, `combinationStatus`), the `synthesisLicence` that decided whether those facts
could be joined, the `separateReadings` used when they could not, all three palace names, its result
tags, forbidden claims, authority type, source and `narrativeSpanId`.

Three alternative shapes, each mutually exclusive and checked in this order:

| Flag | Returns |
| ---- | ------- |
| `basis: 1` | the reader-facing appendix — `{titleVi, titleEn, rulesetId, rulesetVersion, pipeline, rules[], modules[], factSources, factCounts, combinations[], openCombinations, noRuleCount, audit, noteVi}`. Each rule carries `titleVi`, `ruleId`, `ruleVersion`, `appliedTo[]`, `allowedConclusions[]`, `exceptions[]`, `schoolChoice`, `sourceId`, `authorityType` and `combinationStatus` |
| `facts: 1` | the canonical fact layer — `{rulesetId, families{…}, index{factId → fact}, counts, sources}` |
| `report: 1` | the **dependency report**: the removed rules with their replacements, every span, the cross-layer relations and every combination still without a rule |

`400 invalid_request` for a chart that is not a chart.

`POST /api/validate` takes `{chart, text}` and returns `{ok, violations[], count}` — the same
validator the generation path runs, so a reviewer can paste a paragraph from an old reading and be
told exactly which rule it breaks and what the correct answer is. Every violation names the
sentence, its index and the fix.

It also accepts **`sections`** instead of `text` — either `{title: text}` or `[{title, text}]` — and
then checks a **whole document**: every section on its own (each violation tagged with its `section`),
plus the cross-section question no single section can answer, which is whether the same fact is
rendered the same way everywhere. That last check is what catches "Kỷ là Thiên Tài" on page 20 and
"Kỷ là Chính Tài" on page 29, two sentences that are each perfectly well-formed. See
[Every fact reaches the reader as a token](#every-fact-reaches-the-reader-as-a-token-not-as-prose-the-model-typed).

### `POST /api/interpret` · `/api/interpret/group` · `/api/aspect-detail` · `/api/dai-van` · `/api/dai-van/periods` · `/api/dai-van/part` · `/api/dai-van/detail` · `/api/chat`

Each takes `{ "chart": <the chart object from /api/chart>, "lang": "vi"|"en" }`; `/api/interpret/group`
also takes `group` (a 0-based index into `llm.SUMMARY_GROUPS`); `/api/aspect-detail`
also takes `aspect` (one of the eleven keys); `/api/dai-van/part` also takes `part` (a part id from
`llm.dai_van_overview_parts` — `"periods:<n>"` or `"story"`); `/api/dai-van/detail` also takes
`index` (the đại vận
number to read); and `/api/chat` also takes `question` and an optional `history[]` of
`{role, content}`. These reading routes and the two comparison routes also accept **`refresh`** (see
[Refreshing a stale reading](#refreshing-a-stale-reading)). `lang` (default `vi`) selects the language
the model writes in — the aspect labels,
đại vận readings and chat answers all come back in Vietnamese or English to match the UI. When luna is
unconfigured they return **503** `unavailable`; on a model/transport failure, **502** `llm`. Error
messages are localised to `lang`. The client renders the message and leaves the raw chart intact.
`/api/dai-van/periods` is the exception on both counts: it is pure chart maths, so it neither calls the
model nor has a 502/503 to report — and it returns the overview's **part plan** alongside the periods
(`{periods[], parts[]}`), so the client can name every step before the first one starts.
An unknown `part` is **400** `invalid_request`.

**The aspect reading is summary-first.** `/api/interpret` returns a *concise 2-3 sentence summary*
per aspect (`{aspects: {key: summary}}`), so the reader sees every aspect at a glance. Expanding
a card fetches `/api/aspect-detail` for that single aspect on demand, which returns a **deep, structured
reading** (`{aspect, detail}`) grounded in that chart's own data: the stars in the relevant palace and
its trine/opposition, the ngũ hành balance read through its thập thần column, the branch relationships
(xung/hình/phá/hại), and the đại vận timeline — with concrete age ranges, đại vận and calendar years.

### Nothing waits for everything — the reading arrives in pieces

All eleven summaries used to come from **one** call. Measured on this deployment that call takes
**23s**, and the client aborted its own request at 20s: the reader watched a spinner for twenty
seconds and was then told "Lỗi kết nối", having read nothing. That is the whole complaint — a long
wait, no sign of progress, and a connection error at the end of it — and it is fixed in three places
at once.

**1. The summary layer is generated in groups** (`llm.SUMMARY_GROUPS`, served by
`POST /api/interpret/group`, exposed to the client as `config.aspectGroups`):

| group | aspects | why |
| ----- | ------- | --- |
| 0 | `tong_quan`, `cong_viec`, `tai_bach` | The Mệnh–Tài–Quan trine **must** stay in one call: the deficient-trine directive requires each of the three to spend a sentence on the same structure, and split across calls they would argue it three times over. It is also what a reader looks at first, so it is the group that must arrive first. |
| 1 | `suc_khoe`, `hon_nhan`, `gia_dinh` | |
| 2 | `ban_be`, `phuc_duc`, `dien_trach` | |
| 3 | `tu_tuc`, `huynh_de` | |

Each group is its own cached reading (kind `aspect_group`, index = the group number), and the client
renders each one **the moment it lands**, into its canonical position — so a group that comes back
out of order still appears in the right place. Measured on a cold chart: **first three sections on
screen at 7.5s** instead of 23s, all eleven by 20s, with a live "Đã xong 6/11 mục — các mục còn lại
vẫn đang được luận giải…" footer in between. A group is 2-3 aspects rather than one because the
chart brief dominates the input: eleven single-aspect calls would re-send it eleven times.

A group missing from `SUMMARY_GROUPS` would simply never be summarised and nothing would say so, so
`llm.py` reconciles the groups against `_ASPECTS` at import and puts anything new in a trailing
group of its own. Adding an aspect therefore does not *require* touching the grouping — but put it
where it belongs.

**The one thing grouping costs.** The prompt tells the model that no two summaries may repeat each
other's point, and it can only enforce that within a call — across groups it is on its own. The
trine is the case where that would actually have hurt, and it is why those three are kept together;
elsewhere each aspect is read from its own palace with its own focus, so the overlap risk is small
and worth eight seconds of the reader's time. `interpret_aspects_subset` is otherwise the *identical*
prompt, restricted to the keys asked for, so a group of three is read exactly as it would have been
inside the batch of eleven.

**A group that fails costs only its own cards.** It renders its message and a "Thử lại phần này"
button in its own slot; the summaries already on screen stay, the panel counts as loaded, and the
retry re-fetches just that group at the priority of something the reader is watching. This is the
difference that matters: a failure used to wipe eleven sections, and now it wipes two or three.

**Groups are also cheap when the panel was already read.** Before generating anything, the route
peeks at the whole-panel `aspects` reading (`cache.peek`); if a batch call or a warm produced it —
and it holds **every** key of this group — each group is answered from it in ~10ms with no model
call at all. It must be every key: the model can omit one, `interpret_aspects_subset` stores `""`
for those and only raises when all of them are empty, and serving a partial batch would blank those
cards permanently (the client drops empty summaries, so nothing renders, nothing fails, and every
later request peeks the same hole).

**2. The đại vận panel is split the same way — and now decade by decade.** The period list is pure
chart maths — 8 periods, every label computable from the chart already on screen — but it used to be
withheld until the overview reading came back with it. `POST /api/dai-van/periods` returns just the
periods (measured **0.3s**), so the client draws them (each already expandable) straight away.

The overview above them was still **one** call, and by the time it carried its second, plain-image
layer it had grown to a 60-150s answer covering every decade twice. Nothing appeared until all of it
had been written — "chờ load hết từ đại vận 1 đến 7 thì mới hiện ra một thể", in the app owner's
words. It is now generated **in parts**, exactly as the summary layer is:

| part id | what it writes | why |
| ------- | -------------- | --- |
| `periods:0` | one short paragraph on the arc of the whole life, then đại vận 1 and 2 | The opening has to come with the first decades or the section starts mid-sentence. |
| `periods:1` … | đại vận 3 and 4, 5 and 6, 7 and 8 | `llm.DAI_VAN_OVERVIEW_CHUNK` = **2**. One period per call would show đại vận 1 soonest but re-sends a large brief eight times; four would barely beat the single call. |
| `story` | the closing "Nói bằng hình ảnh:" block | It **retells** the technical paragraphs, so it must come last. The route hands it the earlier parts (`cache.peek`) as its input; missing, it retells from the chart brief instead. |

Each part is its own cached reading (kind `dai_van_part`, index = the part id), rendered into its own
slot the moment it lands and always in its own position, so a part that comes back out of order still
reads in the right place. Measured on a cold chart: the first two decades on screen at **~20s**
against ~120s for the whole section, with the rest filling in behind them. Every part reads the
**same full brief** — all eight decades, every fact — and is only told which of them to write about,
so a paragraph is argued from what the whole-section call would have seen; what changed is when the
reader sees it. The `just_finished` / `running` paragraph the reader can actually check against their
own life is required on the part that covers that decade and nowhere else, because asking for it on a
part whose facts were withheld is the exact shape of an invented reading.

A part that fails costs only its own paragraphs and gets its own "Thử lại phần này", like a summary
group. `refresh` on the first part drops the whole section (`cache.invalidate_dai_van`, which now
drops the whole-section `dai_van` reading, every `dai_van_part` **and** every period detail); each
part additionally drops its own key, so the order they arrive in cannot matter.
`POST /api/dai-van` still serves the whole overview in one call — it is the client's fallback when
the part route is unavailable, and nothing else depends on it. `cache.warm_dai_van_overview` warms
the parts **in order, in one task**, because the picture part needs the technical ones to exist.

**2b. Every multi-call panel says what it is doing, by name.** A single spinner collapsed four
summary calls, or five overview parts, into "something is happening": you could not tell a section
that was nearly done from one that had not started, and a 90s wait with no visible movement reads as
a hang. Each panel now renders a **steps list** (`makeSteps` in `fate_reader.js`, `.fr-steps` in the
stylesheet) naming the calls it will make, in order, each in one of four states — waiting its turn,
being written, done, failed — plus `skipped` for the picture part when there was nothing to retell.

**Its item class is `fr-steps-item`, not `fr-step`, and that is load-bearing.** The wizard's own
three screens are `<section class="fr-step" data-step="input|confirm|chart">` (see
[The UI (three steps)](#the-ui-three-steps)), so a bare `.fr-step { display: flex }` rule for the
progress list silently applied to every screen as well: the intake card and the saved-charts card
stopped stacking and stood side by side in a row that overflowed a phone horizontally, and the chart
screen split its summary, chart and readings the same way. Nothing errored — the page simply came
back in two columns. Keep everything in this block namespaced `fr-steps-*` (`fr-steps-item`,
`fr-steps-icon`, `fr-steps-label`), which is what `makeSteps` emits, and never reuse `.fr-step` for
anything but the three screens.

**The box is pinned to the top of its panel, directly under the heading, and everything the panel
produces is written below it.** It began life as a footer — appended to the panel and used as the
insertion anchor that content was placed *before* — so it slid further down the page with every
part that landed: measured on the live build, the aspects box moved from child 5 to child 7 and the
đại vận box ended up 1711px below the top of the content it was describing. A reader working down
a section from its heading had to chase "what is happening" downwards to find it. So:

- `makeSteps(target)` inserts the box at `target.firstChild`. It takes no anchor argument; there is
  only one right place for it.
- Anything that wants to land at the **head** of a panel goes through **`contentTop(target)`**,
  which resolves to the node just after the box (or the first child once the box has gone). That is
  what `renderDaiVanSummary`, `daiVanSummaryBox` and the đại vận panel-failure note use.
- Anything that simply follows what is already there **appends** — which now lands below the box for
  free, because the box is above it. `groupSlot`, `insertAspectCard` and `renderDaiVanPeriods`
  therefore take no anchor either, and the old `childOf` helper that resolved the footer anchor is
  gone.

This applies to every panel that shows a steps list — the aspects summary, đại vận and its parts,
and the single-step detail panels — because they all go through `makeSteps`.

The titles are the **contents being generated**, never a generic phase: "Luận tổng quan · công việc ·
tài chính", "Luận đại vận 3, 4", "Kể lại bằng hình ảnh". So the list doubles as a table of contents
for what is about to appear, which is what the app owner asked for after seeing the same pattern in
another tool. The whole list is shown before the first call starts (the part plan arrives with the
periods), and the box is removed once the panel settles.

**Nothing in it is invented.** A step only moves because the request it stands for moved, which is
why `aiPost` gained an **`onStart`** callback: with `AI_CONCURRENCY` = 2 and a panel asking for five
parts, a step genuinely sits queued for a minute, and "đang chờ tới lượt" is a real state of the
client queue that a spinner would have lied about. The single-call readings (an aspect's deep
reading, a period's year-by-year detail, the compare deep-dive) use the same list with one named
step, so a reader waiting on one of those is told which of the two waits they are in.

**3. Nothing fires everything at once — client and server both queue.**

* **In the client**, no AI call is made directly: they are scheduled (`aiSchedule`/`aiPost` in
  `fate_reader.js`) and at most **`AI_CONCURRENCY` = 2** run at a time, highest priority first
  (chat 25 > a card the reader is watching open 20 > compare 15 > the panel they just asked for
  10-12 > a background progress-restore 4). Restoring a saved chart's progress re-opens the
  summaries, the đại vận overview and every section the reader had expanded — a dozen calls in one
  tick — which is exactly the "load nhiều quá rồi bị lỗi" case. They now go two at a time, in the
  order a reader would want them. `aiPost` also retries once on an aborted/dropped connection or a
  502/503/504, because a reading is idempotent and cached, so a blip costs 1.5s instead of an error
  message.
* **On the server**, warming (11 aspect details + 8 period details) is *speculative* work competing
  with a reader who is waiting. `cache.foreground()` marks every reading a request is blocked on,
  and a warm task waits (bounded, 25s) while any of them is in flight — so the reading being looked
  at always goes first and warming fills the gaps. For the same reason the aspect details are now
  warmed only once the **last** summary group has been asked for, not the first.
* **And `llm._respond` retries a busy model**: a 429 or 5xx from luna — which shares one Azure
  resource with the realtime deployments and FLUX — backs off (`Retry-After` when offered, else
  1.5s then 3s, capped, inside a bounded budget) instead of surfacing as a connection error. A
  non-429 4xx is our fault and is never retried.

Client timeouts were wrong in the same way and are now generous enough to cover the call they wait
on: a summary group 90s, the batch fallback and the đại vận overview 120s, chat 90s, the deep
readings 180s. The old 20s default on `/api/interpret` was **below** the 23s the call takes.


**Eleven aspects, one palace each.** `llm._ASPECTS` lists them and `llm._ASPECT_PALACE` binds each to
the palace it is read from, which is also handed to the model in the prompt so a section cannot drift
onto its neighbour's ground:

| key | section | palace |
| --- | ------- | ------ |
| `tong_quan` | Tính cách tổng quan | Mệnh |
| `cong_viec` | Công việc & sự nghiệp | Quan Lộc |
| `tai_bach` | Tài chính & tiền bạc | Tài Bạch |
| `suc_khoe` | Sức khỏe | Tật Ách |
| `hon_nhan` | Hôn nhân & tình duyên | Phu Thê |
| `ban_be` | Bạn bè & giao tiếp | Nô Bộc |
| `gia_dinh` | Gia đình | Phụ Mẫu |
| `phuc_duc` | Phúc đức & nội tâm | Phúc Đức |
| `dien_trach` | Nhà cửa & điền trạch | Điền Trạch |
| `tu_tuc` | Con cái | Tử Tức |
| `huynh_de` | Anh chị em | Huynh Đệ |

The last four were added after a reader pointed out that a twelve-palace chart was being reported
through seven sections: **Phúc Đức, Tử Tức, Điền Trạch and Huynh Đệ were never read at all** — and
Phúc Đức is the palace a Vietnamese reader weighs second only to Mệnh, while Điền Trạch was being
borrowed by the money section without ever being read on its own terms. Adding an aspect is
additive: `llm._ASPECTS` (+ `_ASPECT_LABELS_EN`, `_ASPECT_PALACE`, `_ASPECT_FOCUS_VI`/`_EN`), the
allow-list in `store._ASPECT_KEYS` so a saved chart can resume it, and `ASPECT_LABELS` +
`ASPECT_ORDER` in `fate_reader.js`. Put it in a `llm.SUMMARY_GROUPS` group too — it is not required
(anything ungrouped is reconciled into a trailing group at import, so it can never silently go
unread) but the grouping is what decides when the reader sees it. Everything else — warming,
caching, the share picker, the PDF — is driven from those lists.

For **health** (`suc_khoe`) the detail now **starts at the natal Tật Ách palace** — its chính tinh and
exact brightness (or what it borrows), any Tuần/Triệt covering it, the malefics there — says what
*kind* of wear the chart implies, and only then breaks the body down by the Five Elements
(Metal→lungs/skin, Water→kidneys/circulation/mood, Wood→liver/tendons, Fire→heart/blood,
Earth→spleen-stomach/joints), explaining each from the chart's imbalances and branch clashes. It used
to be told to *open with the viewing year*, which is why a reader found the Health section re-telling
the annual reading and never reading Tật Ách; the year now gets **at most one closing sentence**,
phrased as pace and routine check-ups. That instruction alone was not enough — the same reader came
back with a section that still had *not one sentence about the natal chart* and was entirely about
2026 — so the rule is now stated twice over: as a **global** persona rule (natal layer first, time
layer last, in every aspect section — see [Weight, not a list](#weight-not-a-list--how-a-section-is-allowed-to-argue)),
and in the health prompt itself, which says outright that a section ending with no sentence about
natal Tật Ách **has failed**. For **money** (`tai_bach`) it reads
Tài Bạch first (or the chính tinh it borrows when vô chính diệu), then the Mệnh–Tài–Quan trine and
Điền Trạch as the store of wealth, and must say where money comes from, whether it accumulates, and
what drains it — naming the Hóa Lộc/Lộc Tồn that feed it and the Hóa Kỵ, Không/Kiếp, Triệt/Tuần that
do not. Money is an **aspect of its own**, not a paragraph inside Công việc: the chart has a
dedicated wealth palace and a reading without it left the reader's most concrete question
unanswered.

**The summary layer is a whole-life overview, and no summary is framed on a year**
(`llm._SUMMARY_SCOPE_VI` / `_EN`). The app owner asked for exactly this: the overview part of an
aspect should speak about the chart as a whole rather than going deep on one year such as 2026 or any
single moment, and a year or a đại vận is welcome *once the reader opens the detailed reading*. The
persona pushes the viewing year hard — correctly, for the year's own section — and that pull was
reaching every summary, so the first thing a reader saw about their health or their work was a report
on one year. The scope is therefore declared per layer: summaries are natal and lifelong (no year
framing, no year lists, no `L.` stars, no annual tứ hóa, and **no mention of the viewing year at all,
not even as a trailing clause**), details may time-stamp freely. `tong_quan` keeps its stricter rule
and `suc_khoe` its explicit one (describe the baseline constitution from natal Tật Ách, never the
year's health). The scope note is also where the trine survives the summary's length budget: when the
brief carries the deficient-trine directive, `tong_quan`, `cong_viec` and `tai_bach` must each spend
a sentence on it and may run to **3–4 sentences instead of 2–3** to make room — without that licence
the requirement lost to "2-3 câu" about half the time, which is exactly how it read in production
before it was added.

For **personality** (`tong_quan`) the rule runs the other way: it is a **lifelong portrait, and the
viewing year is kept out of it** (`llm._TONG_QUAN_NOTE_VI` / `_EN`, plus an explicit exception in
both personas). The persona pushes the viewing year hard — deliberately, since a reader wants to
know about *now* and the annual layer used to be buried in a side sentence — but that pull reaches
every aspect prompt, and on this one it is simply wrong: asked who someone is, the reading came back
organised around 2026, its annual stars and its lưu tứ hóa. Character is what the natal chart says;
a year can only change how it is currently expressed. So `tong_quan` reads Mệnh, Thân, the facing
Thiên Di, the malefics in Mệnh and the giáp cách, the cách cục, the **natal** tứ hóa, sao chủ
Mệnh/Thân and the bát tự balance — no year framing, no year lists, no `L.` stars — with at most
**one** closing sentence on the annual layer, said plainly to be a passing expression. Measured on
the same chart before and after: the detail went from opening on 2026 to **zero** mentions of it,
while `suc_khoe` reads Tật Ách first and keeps the year to a closing sentence, which is what that
aspect is for. Year-by-year movement has its own đại vận and viewing-year sections.

### Weight, not a list — how a section is allowed to argue

A reading can have every placement right and still be worthless. A reader who knows the subject took
a shipped reading apart, and every fault was about *reasoning*, not data. All of it is now enforced
in `llm._WEIGHTING_VI` / `_WEIGHTING_EN` (appended to both personas, so aspects, đại vận, chat and
comparison all inherit it) and, where the engine can simply state the fact, in the chart brief:

1. **A required weighting order in every section.** (1) chính tinh at the palace with its exact
   brightness, (2) the tứ hóa touching it plus Lộc Tồn, (3) the cutting/malefic stars — Tuần, Triệt,
   Không, Kiếp, Kình, Đà, Hỏa, Linh, Hình, (4) phụ tinh, **at most three per section** and only when
   one changes the conclusion. The reading used to argue Thiên Trù, Địa Giải and Ân Quang as hard as
   a chính tinh, so nothing told the reader what decided the reading and what merely tinted it. The
   brief now prints each palace **pre-grouped** in exactly those tiers — `[CHÍNH TINH] … | [TỨ
   HÓA/LỘC TỒN] … | [CẮT/SÁT] … | [PHỤ TINH] … | [LƯU] …` (`llm._tiered_stars`) — so the model sees
   the weighting before it writes a word.
2. **Tuần/Triệt is stated as its own fact** (`llm._cut_lines`). On the reported chart Tuần covered
   Tuất–Hợi, i.e. it sat on both Thiên Đồng and Lộc Tồn thủ Mệnh, and the personality section never
   mentioned it *while still crediting Lộc Tồn with preserving resources*. That does not weaken a
   conclusion, it reverses it. Both stars were correctly listed in the palace line; being listed was
   not enough. The brief now names every palace a cutter covers, the stars underneath it, and marks
   the Mệnh/Thân case explicitly — and the rule forbids praising a covered star while omitting what
   covers it.
3. **Mechanical formations are mentioned once.** Lộc Tồn is flanked by Kình Dương and Đà La in
   *every* chart that has it; the annual Lộc Tồn always brings the annual pair; Tuần and Triệt always
   cover two adjacent palaces. Presenting a certainty as this person's private burden is a reasoning
   error however well it reads, so such a formation may be stated at most once, as mechanics, never
   as an argument and never repeated in another section. `llm._structure_lines` detects the Lộc
   Tồn + giáp Kình/Đà case and says so in the data rather than trusting the model to remember.
4. **No unfalsifiable sentences.** "Soft outside, firm inside", "thinks things over alone", "needs to
   communicate clearly" — swap the name and they still hold, so they carry no information. Every
   paragraph must be anchored to a star or palace named in *this* chart and must be specific enough
   to be disagreed with; a short section beats a complete-looking one made of generalities.
5. **No repetition between sections — but reading palaces in isolation is equally a fault.** Each
   section reads its own palace; the đại vận overview is about **movement and timing only** — it may
   not restate personality or career (it was reproducing both almost verbatim) and may not be
   organised by life aspect at all (`llm._DAI_VAN_SCOPE_VI` / `_EN`), and no section may be
   replaced by the viewing-year reading. The mirror-image fault is now forbidden in the same breath,
   because chasing rule 5 alone produced it: when a feature only exists once palaces are **joined** —
   the Mệnh–Tài–Quan trine, the facing palace, the giáp formation, Thân, a star in one palace shining
   into another — the connection must be said outright in the sections it touches. See
   [The Mệnh–Tài–Quan trine is read as one structure](#the-mệnh–tài–quan-trine-is-read-as-one-structure).
6. **Natal layer first, time layer last, in every aspect section.** An aspect is a lifelong reading of
   its palace: it opens and argues from the natal layer (the palace's chính tinh and brightness, any
   Tuần/Triệt, the **natal** tứ hóa, the facing palace, the trine), and the viewing year, the `L.`
   stars and the annual tứ hóa may appear only at the end, in at most one sentence, said to be a
   passing expression. A section written entirely about the viewing year with **not one sentence about
   its natal palace is wrong even when every placement in it is right** — reported on Health, which
   read 2026 and never read Tật Ách at all.
7. **No alarming, unverifiable warnings** — traffic accidents, blades, machinery, surgery. The same
   chart facts are expressed as pace, priorities and routine check-ups.
8. **A reading may not contradict itself about the same star.** The money section read a
   vô-chính-diệu Tài Bạch through the Thái Âm it borrows from the facing palace, and the cách cục
   verdict then called Thái Âm missing — the same star, in the same palace, present in one paragraph
   and absent in the next. Both statements follow the usual rule (a borrowed star reads its palace's
   affairs but does not assemble a cách), and the fault was purely that the reading never said so.
   The engine now separates placed from borrowed (`highlights.cachCuc.borrowedOnly`) and the brief
   forbids a bare "thiếu <sao>" for a star that is available on loan, requiring the reading to name
   the borrowing and the rule that excludes it from the cách. The verdict usually lands in the same
   place; it just stops asserting an absence it elsewhere denies.
9. **A cách cục conclusion is re-weighted by where the results actually arrive.** Cơ Nguyệt Đồng
   Lương read straight recommends a settled place inside a system, which argues against its own chart
   when the natal Hóa Lộc and Hóa Quyền sit in Thiên Di or Nô Bộc — outward-facing palaces, i.e.
   partners and counterparties rather than a promotion ladder. `highlights.outwardHoa` states that
   placement, and the brief requires the career conclusion to weigh it and to say it did. The same
   line pins down "hợp tác" at a Thân in Phu Thê / Nô Bộc / Thiên Di as *partnership* or *colleague*,
   because the risk stars there (`thanSatTinh`, which includes Thiên Không and Phá Toái) matter far
   more in a partnership than among colleagues.
10. **Every technical claim is translated into plain words, and every aspect reading ends with a
    plain-language conclusion.** See
    [The reading says it twice](#the-reading-says-it-twice-once-technically-once-in-plain-words).
11. **The element tally may not be interpreted directly — every layer reads it through the thập thần
    column and the day-master state.** See
    [The element tally is an inventory](#the-element-tally-is-an-inventory-the-thập-thần-layer-is-the-status).

### The element tally is an inventory; the thập thần layer is the status

`elementBalance.counts` answers exactly one question: **how many characters of each element the tứ
trụ holds**. It does not say which element is strong or weak, and it does not say what any of it
means for this person. The interpretation layers — above all the picture layer, the one a reader
believes because it has no terminology to argue with — were reading it as though it were a status
table, and that produced a specific, reproducible error.

On the chart that raised it (6/5/1987, giờ Tỵ → Đinh Mão · Ất Tỵ · Ất Mão · Tân Tỵ; Mộc 4, Hỏa 3,
Kim 3, Thổ 2, Thủy 0) the reading said, in several variations across the whole picture layer:

> Bạn không có sẵn mạch nước ngầm để tự hồi lại.

The number is right and the sentence is wrong twice over:

1. **Thủy 0 means no Ấn** — no source that nourishes, hands down, supports. It does **not** mean no
   capacity to recover. That day master is rooted twice at Lâm Quan (two Mão, at the year and day
   branches), so its recovery is real; it simply comes from its own root and its peers rather than
   from anything handed down.
2. **It took half of one fact.** Mộc strong is *Tỷ Kiếp* and Thổ weak is *Tài*, and abundant Tỷ Kiếp
   beside scarce Tài is a formation with its own warning — shared money, partnerships, dividing the
   take with equals. The reading kept the flattering half and dropped the half that carries the cost.

**Weighting the tàng can and the pillar positions was considered and rejected.** It needs at least
four contested parameters, and on this very chart Kim and Thổ both come out of the same two Tỵ, so
their ratio swings from **5.5× to 2.07×** on the residual-khí weight alone. The output would track
the parameter set rather than the chart.

**Thập thần needs no parameter.** Given the day stem, each element's relation to the day master is
fixed and determinate — and that relation is the thing a reader can actually use. One extra column
turns the table from meaningless-to-the-reader into readable, which is the highest value-for-cost
change available here.

| Layer | Where it lives | What it is |
| ----- | -------------- | ---------- |
| `counts` / `elementOccurrenceCount` | `tuvi._element_balance` | the inventory, unchanged. Two names for one dict: the short one because the browser, the PDF and the compare view already read it, the explicit one because a future reader must never have to guess whether a "count" is a strength. |
| `tenGods` / `tenGodCounts` / `tenGodOccurrenceCount` | `tuvi._ten_gods` | each element as its relation to the day master — `Tỷ Kiếp`, `Thực Thương`, `Tài`, `Quan Sát`, `Ấn` — and the totals per relation. Grouped rather than split into Chính/Thiên (or Tỷ Kiên/Kiếp Tài) because the tally carries no polarity, so splitting would invent precision the number does not have. **Still a count.** |
| `dayMaster` | `tuvi._day_master_state` | three parameter-free facts: the day stem; what the **nguyệt lệnh** does to it (its stage in the twelve-stage cycle, e.g. *Ất tại Tỵ → Mộc Dục*, and whether that lifts it); and its **thông căn** — every branch holding a hidden stem of its element, with the stage there, e.g. *Ất gặp Mão → Lâm Quan*. |
| `dayMasterStrength` / `tenGodStrength` / `strengthRuleset` | `strength.py` | **the verdicts** — a different quantity from every row above, each stamped with the `strengthRuleId` that produced it. See [Counts are not strengths](#counts-are-not-strengths--the-strength-ruleset). |
| `locks` | `tuvi._reading_locks` | the deterministic constraints **this** chart's reading may not break. |

The stages come from `tuvi._CAN_TRUONG_SINH`, the vòng trường sinh of the ten **thiên can** (yang
stems thuận from their Trường Sinh branch, yin stems nghịch) — deliberately distinct from
`_TRANG_SINH_START`, which is keyed on the Cục for the tử vi board and answers a different question.

**The locks are written by the engine, not left to the prompt**, because what failed was never a
missing instruction — it was the reading taking the half of a fact that sounded good. Both halves
come out of one tally, so the engine emits them joined:

| Lock | Fires when | What it forbids |
| ---- | ---------- | --------------- |
| `no_an` | `Ấn == 0` | rendering it as "no capacity to recover"; it must be read as no inherited source, with recovery attributed to the root and to Tỷ Kiếp when the day master is rooted |
| `peers_over_wealth` | the **Tỷ Kiếp verdict** is `STRONG`/`LEANING_STRONG` and outranks the **Tài verdict** by two ranks — never a count comparison; carries `strengthRuleId` and quotes both derivations | using either half without the other |
| `rooted_not_seasonal` | rooted, but the month does not lift the day master | reading "the season does not help" as "weak" |

A lock that spends the words *vượng* or *nhược* must name the rule that licensed it:
`tuvi._assert_strength_traceable` runs over every lock on the way out and raises otherwise, so a
future edit cannot reintroduce an untraceable verdict by writing one into a string.

**The reading rule is locked in three places**, because one would not hold:

- `llm._TEN_GOD_RULE_VI` / `_EN` are appended to both personas, so it applies to *every* call —
  aspects, đại vận, chat, compare.
- `llm._ten_god_lines` puts the column, the day-master state and the locks into the brief itself,
  under headings the prompt refers to by name; the tally line now says out loud that it is a
  `BẢNG KIỂM KÊ` and not a status table.
- `llm._DAI_VAN_STORY_CORE_*` (the picture layer) and `_PLAIN_CLOSE_*` (the `Nói gọn` block) each
  carry the constraint again in their own vocabulary, since they are the two layers barred from using
  terminology and therefore the two that cannot quote the data to justify themselves.

**Tone follows the correction.** Once the picture is right, the advice changes: a tree with a firm
root that loses water faster than it takes it in should be told to *open more channels*, not to keep
pruning. The old layer closed almost every stretch on a limiting verb — tỉa bớt, bỏ bớt, đừng ôm,
thu lại — including the decade the technical pass itself calls the brightest. The picture prompt now
requires **at least half** the closing verbs to be additive whenever the day master is rooted, and
bars a pruning close on a stretch the technical layer argued is favourable.

`cache._KIND_VERSION` moves to `dai_van` **v8**, `dai_van_detail` **v7** and the three aspect kinds
**v7**, so nothing written under the old reading is served again.

### Counts are not strengths — the strength ruleset

The section above fixed *what the counts mean*. It did not fix the fact that the engine was still
printing **strength** vocabulary over the output of a **count**. On the same 6/5/1987 chart the
summary card said, correctly, that the element column is a `BẢNG KIỂM KÊ` — an inventory — and then,
further down the same reading, the engine emitted:

> Tỷ Kiếp vượng (Mộc = 4) đi kèm Tài nhược (Thổ = 2)

That sentence was produced by `peers >= wealth * 2`. Nothing else. No nguyệt lệnh, no thông căn, no
tàng can, no seasonal state — two tallies compared, rendered in the vocabulary of a calculation that
was never run. The reader cannot tell the difference, and neither could anything downstream.

The complaint that produced this layer was precise about which failure that is, and the distinction
is worth keeping: it does **not** assert that "Tỷ Kiếp vượng / Tài nhược" is the wrong answer on that
chart. It asserts that **the pipeline never proved it**. Either the engine had computed seasonal
strength, rooting and hidden stems and then dropped the derivation before rendering — a
*traceability* gap — or it had never computed them at all — a *calculation* error. It was the
second. So four quantities are now four quantities:

```
element_occurrence_count      ≠     ten_god_strength
ten_god_occurrence_count      ≠     day_master_strength
        (evidence)                        (verdict)
```

**`webapp/fate_reader/strength.py` is the whole ruleset** — `BAZI_STRENGTH_CANONICAL_v1.0`, status
`LOCKED`, with two rule ids: `…/DAY_MASTER` and `…/TEN_GOD`. It is built like `ten_gods.py`, for the
same reason and with the same four properties: materialised tables, an independent re-derivation,
language-independent ids, and no fallback.

**Two layers, both parameter-free.**

1. **Seasonal state** — the classical vượng · tướng · hưu · tù · tử of every element under the month
   branch's element. Twenty-five cells written out in `SEASONAL_TABLE`, re-derived by
   `derive_seasonal_state()` from sinh/khắc alone, and checked cell-by-cell at import.

2. **Three gates**, each a boolean fact rather than a weight:

   | Subject | Gates |
   | ------- | ----- |
   | Day master | `DAC_LENH` seasonal state is vượng/tướng · `DAC_DIA` thông căn — the day stem's element is in the tàng can of some branch · `DAC_THE` another thiên can of the tứ trụ is Tỷ Kiếp or Ấn to it |
   | Ten god | `DAC_LENH` as above for that relation's element · `THAU_CAN` the element is in the thiên can, the day stem excluded (a thập thần is a relation *to* the day master, so the day master is not a Tỷ Kiên of itself) · `THONG_CAN` the element is in the tàng can |

   3 gates → `STRONG` (vượng) · 2 → `LEANING_STRONG` (thiên vượng) · 1 → `LEANING_WEAK` (thiên
   nhược) · 0 → `WEAK` (nhược). An element that never occurs is `ABSENT` (khuyết), which is a
   different statement from weak and may not be softened into one.

**Why booleans and not a score.** The weighting repair was already rejected once, above, and for a
measured reason: on this very chart Kim and Thổ come from the same two Tỵ, so their ratio swings from
5.5× to 2.07× on the residual-khí weight alone. A score would track the parameter set. Gates over
standard tables cannot: two readers of the same chart get the same three answers, and each answer is
printable as a sentence the reader can check. Four gradings rather than two, because "vượng or
nhược" forces a coin-flip on the 2-gate and 1-gate charts, which are the majority.

**No strength word without a rule id.** `strength.word()` is the only way to obtain "vượng" or
"nhược", and it refuses any object that is not a verdict this module built — one carrying a known
`strengthRuleId`, its three gates and its seasonal state. A caller holding only a count cannot get
the word at all. That is the enforcement, not the documentation of it.

**The derivation is rendered, not merely carried.** A verdict computed and then dropped before the
page is, from the reader's side, indistinguishable from one that was never computed — that is the
traceability half, and it needs its own fix in each surface:

| Surface | What it shows |
| ------- | ------------- |
| `llm._strength_lines` | a `TRẠNG THÁI MẠNH YẾU` block: every verdict, its three gates with pass/fail and exact evidence, its rule id, and the occurrence count beside it labelled *tham chiếu* so the reader can see it is not the basis. Followed by `STRENGTH_RULE_LOCK`, which forbids inferring strength from any count and requires the model to name a gate whenever it calls something strong or weak. |
| `llm._TEN_GOD_RULE_VI` / `_EN` rule (3) | rewritten from "read the month branch and the root" to "the words come only from the strength block, and you must cite a gate". |
| The summary card (`strengthCard` in `fate_reader.js`) | a row per subject: the word, three pass/fail chips, the evidence for each gate, the seasonal state, the rule id and version. Composed from **tokens**, not from the engine's Vietnamese sentence, so the English UI renders it through the same glossary as the branches and stems. |
| `tuvi._reading_locks` | the pair lock quotes both derivations and carries `strengthRuleId`; `_assert_strength_traceable` raises if any lock uses the vocabulary without one. |

**The reported chart is the regression fixture, and the fix is visible as silence.** On 6/5/1987 the
counts are Tỷ Kiếp 4 and Tài 2, so the old rule fired and printed "Tỷ Kiếp vượng … Tài nhược". Under
the ruleset both come out **thiên vượng** — Tỷ Kiếp passes `THAU_CAN` and `THONG_CAN` but not
`DAC_LENH`; Tài passes `DAC_LENH` and `THONG_CAN` but not `THAU_CAN` — so there is no two-rank gap
and the lock does not fire at all. The claim the pipeline could not prove is no longer made.
`check_lock_scope` used to hard-code `tai_bach` as a lock-owning section on this fixture and now
derives it from the data, precisely so that correct silence does not read as a failure.

**Check 21, `check_strength_traceability`**, asserts the separation in both directions: the two
quantities are separate keys; the 25 seasonal cells match an independent derivation and one mutated
cell fails; `strength.py`'s deliberate second copy of the element and tàng-can tables agrees with
`tuvi`'s; every verdict on every fixture chart carries a rule id, three gates and evidence;
`strength.word()` raises for a bare dict, a made-up rule id and `None`; no lock spends the vocabulary
without naming its rule; the brief prints the gates and both rule ids; **and** the most-counted ten
god is not always the strongest one somewhere in the fixtures — which is what would catch the
strength layer quietly collapsing back into a count comparison.

**What the ruleset does not claim**, written into `RULESET_SOURCE` rather than left unstated: the
month branch's element is taken as the season's ruler, so the four Thổ months put Thổ at vượng; the
tứ-quý school is not implemented; tàng can are not weighted by bản khí / trung khí / dư khí; pillar
position is not weighted; and branch hợp/xung/hóa are not considered. A correction ships as
`BAZI_STRENGTH_CANONICAL_v1.1`, never as an edit to the locked tables.

`cache._KIND_VERSION` moves to `dai_van` **v14**, `dai_van_part` **v2**, `dai_van_detail` **v13**,
the three aspect kinds **v13** and both compare kinds **v9**. The brief carries the strength block on
every chart, so every key rotates on its own — the bump makes the regeneration explicit, because a
stored reading that argued from an adjective the pipeline never proved must not be served again.
(The render gate below moves them all once more.)

### The render gate: a block may not conclude without a premise

Everything above guards what a sentence may *claim*. Nothing guarded whether the paragraph around it
still made an argument — and a reviewer reading a whole shipped profile found four blocks that did
not:

| Where | What shipped | What is missing |
| ----- | ------------ | --------------- |
| page 4, opening line | "cả bốn chỉ ảnh hưởng gián tiếp…" | the sentence that said what the four were |
| Bạn bè | "Trục giao tiếp: • nhưng Huynh Đệ gốc…" | the half the "nhưng" contrasts with |
| Gia đình | heading "Tứ hóa:", body only "chưa có quy tắc tổng hợp…", then on to Phụ Mẫu | anything about tứ hóa |
| Con cái | "Thế chiếu: → <kết luận>" | the premise the arrow points from |

**The reviewer was right that this is render validation, not prompt engineering — and the reason is
stronger than the one given.** In three of those four cases the model *did* write the premise, and a
later pass removed it:

- `synthesis.strip_violations` drops a rejected sentence, and the next sentence opened on "nhưng";
- `synthesis.strip_internal_ids` removes a bracketed aside that held nothing but an internal id, and
  the clause it lived in goes with it;
- a repair narrows a line until the no-rule disclaimer is all that is left under its heading.

No prompt can reach that. A check that ran *before* those passes would have seen four sound
paragraphs. So the gate runs **after the last thing that edits prose**, and the two rules are
implemented as the report wrote them:

```
section.premises.length == 0 && section.conclusions.length > 0   => BUILD_FAIL
sentence startsWith("nhưng" | "đồng thời" | "tuy vậy")
    && no previous clause in same block                          => BUILD_FAIL
```

plus the two its own examples imply: a label with no body, and a back-reference whose antecedent is
nowhere in the document.

**`webapp/fate_reader/render.py`** holds the AST and both gates. A *block* is the unit the reader
sees — the client promotes an inline `Label:` to its own row, and a bullet is its own line — so a
block is a labelled run, a bullet, or a paragraph. Each clause is classified `PREMISE`,
`CONCLUSION` or `NEITHER`; `NEITHER` exists so the no-rule disclaimer cannot be counted as support
for anything, which is precisely how the "Tứ hóa:" block passed for a block with content.

| Consumer | What it does |
| -------- | ------------ |
| `render.validate(text)` | the **BUILD_FAIL**. Check 23 in `check_fate_reader.py` runs it over all four reported shapes, over every i18n string the app ships, and over the chart brief. |
| `render.repair(text)` | the runtime, wired into `llm._clean_output`, i.e. the last pass on every path that returns prose to a person. It deletes the unsupported claim or drops a connective with nothing to connect, logs a warning, and runs to a fixed point. **It never invents a premise** — an invented premise is a fabricated fact, which is worse than the shorter section it would paper over. |

**Two false-positive classes were found by pointing the gate at the app's own words, and both are
now pinned:**

- **"song" is a false friend.** As a conjunction it means *but*; in this app it is almost always the
  numeral prefix of a Tử Vi term — *song Lộc*, *song Quyền* — and two lines of the engine's own brief
  open on exactly that. It is out of the connective list, and any opener added later must be checked
  the same way.
- **A bare `Label:` is a UI string, not a broken block.** "Đã nghe:", "So với:", "Heard:" and
  "Compared with:" have their body supplied at render time. `RENDER_LABEL_WITHOUT_BODY` therefore
  fires only when a label *has* clauses and none of them is a premise, or when an empty heading
  appears inside a document that is more than that heading.

A third trap is pinned in the check rather than the code: **Vietnamese bare "nên" is the modal
*should* far more often than *therefore***, so it is deliberately absent from the conclusion openers.
Counting it would make every advice block premise-less and the runtime repair would then delete real
advice — "Lời khuyên: nên giữ nhịp đều" is a fixture for exactly that.

`Nói gọn` and `Nói bằng hình ảnh` are conclusion-only **by design** — their premises are the whole
section above them — so they are exempt by name in `render.CONCLUSION_ONLY_LABELS`, not by a
heuristic that would have excused the real defect too.

`cache._KIND_VERSION` moves again (`dai_van` **v15**, and one each for the rest): the broken shapes
are on disk in stored readings, produced by post-processing rather than by a weaker prompt, so
nothing but regeneration clears them.

### Two "đại vận", two systems — the Tử Vi palace stem and the Bát Tự luck pillar

Vietnamese calls both ten-year runs **đại vận**, and the app stored both as a bare stem string. At
that point nothing in the code could tell them apart, and the Bát Tự reasoning layer read the Tử Vi
one for as long as the app has existed.

| | `ziwei_palace_stem` (Tử Vi) | `bazi_luck_pillar` (Bát Tự) |
| - | --------------------------- | --------------------------- |
| What a period is | a **palace** | a **full pillar**, can + chi |
| Where the stem comes from | Ngũ Hổ Độn: birth-year stem + the palace's branch | the **month pillar**, one cell along the sexagenary cycle per decade |
| What it is for | the root of that period's tứ hóa, nothing else | thập thần against the nhật chủ, and branch events (xung / hợp / hình) |
| Where the ages come from | the Ngũ Hành Cục — a whole number (3–12, 13–22, …) | counting to the bounding **tiết** and converting 3 days to 1 year — a fraction (≈10.4–20.4, …) |
| Can two periods repeat? | **yes** — ten stems for twelve palaces, so exactly two pairs share a tứ hóa set | **never** — consecutive cells of the 60-cycle cannot recur inside one lifetime |
| Type | `layers.ZiWeiPalaceStem` (a `str` subclass) | `layers.BaziLuckPillar` (frozen dataclass) |

**What it produced.** On the 1987 chart (Đinh Mão · Ất Tỵ · Ất Mão · Tân Tỵ, nữ) the reading wrote
*"Can Giáp cùng hành với nhật can Ất"* for the 43–52 decade and *"Can Ất của vận gặp nhật chủ Ất"*
for 53–62 — weighing a Ngũ Hổ Độn **palace** stem against the day master, which is a Bát Tự
operation on a Tử Vi quantity. The genuine luck pillars over that stretch are **Kỷ Dậu** (Tài + Sát)
then **Canh Tuất** (Quan + Tài): on a chart the app itself reads as Tỷ Kiếp 4 against Tài 2, the
Tài/Quan decades are the part most worth reading, and they were blank.

**Why it survived so long.** Ngũ Hổ Độn on year stem Đinh gives Tý = Nhâm and Sửu = Quý, so the first
two decades of that chart coincidentally matched a real run — Nhâm Tý, Quý Sửu. The chain only breaks
at the third element, where the app had **Nhâm Dần** and the cycle requires **Giáp Dần**. "It looks
right" was never evidence, so the continuity test is now an invariant.

**The two tests, run before anything was changed** (`tools/check_fate_reader.py` keeps both):

- **Test A — continuity in the 60-cycle.** Each period must be the next cell after the one before it.
  The substituted chain failed at element 3, exactly as predicted.
- **Test B — provenance.** `daiVan[].can` traced to `tuvi._build_dai_van → palace.can →
  _palace_can(branch, year_can)`, i.e. Ngũ Hổ Độn, and the same field was being read inside the
  thập thần layer of the prompt. The 43–52 period carried `Giáp`, the 53–62 period `Ất` — the two
  stems in the two sentences above.

**The repair, in four parts:**

1. **Two types, not two names** (`layers.py`). `ZiWeiPalaceStem` is a `str` subclass, so the chart
   JSON, the grid and the PDF are byte-identical, but `bazi.reject_ziwei_stem` raises `TypeError` on
   it at every Bát Tự entry point, and `BaziLuckPillar` refuses to be constructed from one. A naming
   convention would have been undone by the next edit; a `TypeError` cannot be. Each object also
   declares its own `layer` in the chart JSON (`daiVan[].stemLayer`, `baziLuck.pillars[].layer`).
2. **A real luck run** (`bazi.build_luck_run`). Direction is dương-năm nam / âm-năm nữ → thuận, else
   nghịch — the only rule the two systems share. The run starts on the pillar **adjacent to the month
   pillar** in that direction and walks the cycle; every element carries can **and** chi, because
   half the events on that chart are branch events (vận Dậu xung both Mão roots of the Ất day master;
   vận Canh Tuất has Canh hợp Ất in the stem and Tuất hợp Mão in the branch).
3. **Khởi vận from the solar terms** (`bazi.bounding_term`, `lunar.sun_longitude_at`). Count from the
   birth instant to the next tiết (thuận) or the previous one (nghịch) and convert 3 days to 1 year.
   Solved by bisection on the Sun's longitude rather than a table, so it holds for any birth: for
   6/5/1987 10h it is **31.1 days to Mang Chủng → khởi vận 10.37**, against a Tử Vi start of 3.
   Nothing is hard-coded; the number is recomputed per chart and published with its evidence
   (`termName`, `termDate`, `startDays`, `daysPerYear`).
4. **The prompt can no longer merge them.** `llm._LAYER_RULE_VI` / `_EN` are appended to both
   personas: Bát Tự sentences may read only the luck pillars, Tử Vi sentences only the palace stem,
   the two age grids may never be swapped, and "this vận repeats that one" is a Tử Vi statement that
   is always false at the Bát Tự layer. `bazi.luck_lines` puts the run in the brief beside the thập
   thần block it belongs to, and `llm._bazi_overlap_text` captions every Tử Vi period with the Bát Tự
   pillars covering it **in Bát Tự ages** — a Tử Vi decade normally straddles two, which is the
   clearest possible demonstration that the grids do not line up.

**The asserts.** `bazi.assert_sexagenary_run` and `assert_no_repeat` run on every chart build, so a
broken chain raises instead of shipping. `bazi.assert_no_repeat_claim` scans every Bát Tự prompt line
for the repeat vocabulary (`trùng bộ`, `trùng tứ hóa`, `lặp bộ`, `giống hệt vận`, …) and raises
`BaziLayerError`; the Tử Vi twin note keeps its wording but is now prefixed `[LỚP TỬ VI]`.

**This flips conclusions rather than nudging them.** The 43–52 stretch was read as a Tỷ Kiếp decade
(self to the fore); it is a Tài + Sát one. `cache._KIND_VERSION` therefore moves to `dai_van` **v10**,
`dai_van_detail` **v9**, the three aspect kinds **v9** and both compare kinds **v5**, so no stored
reading written under the substituted stem is ever served again.

### The reading says it twice: once technically, once in plain words

The aspect reading was correct and unreadable at the same time. It named the stars, their
brightness, the Tuần/Triệt and the tứ hóa — and stopped there, leaving the reader to work out for
themselves what *"Tử Vi (Vượng), Thiên Tướng (Vượng), Địa Kiếp tại Quan Lộc"* is supposed to mean
for a career. The app owner reported it plainly: the commentary is too technical and has no
easy-to-understand interpretation. The fix is **not** to delete the technical argument — that is
what makes a claim checkable — but to say the same thing a second time, in words the reader uses.

So an aspect reading now has two layers, and they are not interchangeable:

| Layer | Where | Rule |
| ----- | ----- | ---- |
| **Translate as you go** (`llm._PLAIN_BODY_VI` / `_EN`) | inside the technical body | every paragraph carries at least one sentence turning its evidence into ordinary life, written as `technical fact → what that means`. The arrow is required, because it is what stops the model restating jargon in longer jargon. |
| **The closing block** (`llm._PLAIN_CLOSE_VI` / `_EN`) | last thing in the reading | a line reading exactly `Nói gọn:` / `In plain words:`, then **3–5** one-line takeaways, each opening `– `, each making one concrete point about the person's life. |

**The closing block bans the vocabulary explicitly, by name.** Told only to "avoid jargon", the model
keeps every star name and merely adds adjectives — so the ban lists the words: no star names, no
palace names, and none of *Tuần, Triệt, hóa, Lộc, Quyền, Khoa, Kỵ, miếu, vượng, đắc, bình, hãm, tam
hợp, xung chiếu, cách cục, ngũ hành, đại vận, lưu niên* (and the English equivalents). It is also
barred from introducing anything the body did not argue: a plain summary that says something new is
not a summary, it is an unsourced claim in easier words. Timing is allowed as an age or a calendar
year (`"Từ 43 đến 52 tuổi…"`), never as a period's name.

**The summary layer closes the same way, in one sentence.** Each of the eleven `/api/interpret`
summaries must end with a plain-language sentence under the same ban, so the reader gets the point
of an aspect without expanding it.

**The block is rendered as a panel, not as three more paragraphs** (`renderReadingLines`,
`.fr-plain`). The whole purpose is that a reader who does not read tử vi can skip straight to it, so
the client detects the label line, lifts the takeaways out of the prose into a tinted block with an
accent rule, and strips the leading dash (the CSS supplies the marker). Everything after the label
belongs to the block, since it closes the reading by construction.

**This is why the aspect detail moved to the larger token budget.** luna is a reasoning model and
charges its thinking against the same ceiling as its prose: measured on one aspect reading, 2588 of
the 3000 tokens went on reasoning, leaving 412 for the answer, which came back `incomplete` — cut
off before its conclusion, and an empty one raises instead of rendering. The aspect detail therefore
uses `llm._MAX_DETAIL_TOKENS` (6000), the same ceiling the đại vận detail already had, and
`llm._empty_reason` now reports an exhausted budget as exactly that instead of "the model returned
nothing".

### The đại vận sections say it twice too — the second time as one picture

The plain-language layer above fixed the *aspect* readings. The đại vận sections had the same defect
and needed a different cure, because what a reader wants from a decade is not a takeaway list but a
sense of what those ten years will feel like. The app owner sent a reading of her own periods that
she wanted this section to sound like, and what made it land was that every technical fact had been
turned into **one physical picture, held for a whole life**: a tree with firm roots and no water; a
knife that arrives in some decades and not others; fire she makes herself to blunt the knife, which
works and burns her to do it. Ten sentences of that and a reader who has never opened a Tử Vi book
knows exactly what forty years felt like.

Her instruction was precise about the ratio, and it is the whole design: *keep the technical
analysis — but keep it short, because it is there for credibility and it cannot be felt — and always
follow it with the plain retelling.* So both đại vận readings are two layers in a fixed order.

| Layer | Where | Rule |
| ----- | ----- | ---- |
| **Short technical pass** | first | the overview is now **2–3** short paragraphs (it was 3–5), **one paragraph per đại vận**, each opening `Đại vận <n> · <ages> tuổi (<years>):` on its own line; the per-period detail's opening theme paragraph is explicitly "evidence, not an essay". Everything the section already had to be — an arc not a re-run of the aspects, years as spans, the just-finished decade anchored — is unchanged. |
| **The picture** (`llm._DAI_VAN_STORY_CORE_VI` / `_EN`) | last | a line reading exactly `Nói bằng hình ảnh:` / `In plain images:`, then the same argument retold with **no terminology at all**. In the overview it is now its **own call** — the `story` part (see [Nothing waits for everything](#nothing-waits-for-everything--the-reading-arrives-in-pieces)) — and it is handed the technical paragraphs that preceded it, because it is a retelling and may not introduce evidence of its own. The per-period detail still writes both layers in one call. |

Two rules are what make the picture work rather than decorate:

- **It is derived from the chart, not chosen.** The **day master** — the stem of the day pillar,
  already in the brief as `Tứ trụ (bát tự)` — is the thing in the picture, and the other four
  elements are what feeds it, cuts it, dries it and grounds it through sinh khắc. A Wood day master
  genuinely *is* a tree that needs water and fears metal, which is why the owner's sample reads as a
  translation of her chart rather than a metaphor draped over it. The prompt spells the mapping out
  for all five day masters (tree / flame / field / blade / stream) so it holds on any chart, not just
  hers. **What it may read is constrained**: an element the tally marks as missing is not simply "the
  thing you do not have" — it is the *relation* that is missing, taken from the thập thần layer, and
  the picture layer is barred from reading the raw counts at all (see
  [The element tally is an inventory](#the-element-tally-is-an-inventory-the-thập-thần-layer-is-the-status)).
- **One picture, held to the end.** Asked to be vivid, a model swaps images every paragraph — a tree,
  then a boat, then a mountain — which destroys the only thing the reader gained. The decades change
  what happens to the same object, never the object.

The ban on vocabulary is again spelled out by name (no star or palace names, no Tuần/Triệt, no
Lộc/Quyền/Khoa/Kỵ, no brightness grades, no trine/facing/cách cục, not even the element names), and
the narrative may introduce nothing the technical pass did not argue — an easier sentence is still a
claim, and an unsourced claim in plain words is the most persuasive kind of wrong. Timing is given as
an age or a calendar year.

**The two sections shape the picture differently** (`llm._DAI_VAN_STORY_OVERVIEW_*` /
`_DAI_VAN_STORY_DETAIL_*`), because they answer different questions:

| Section | The picture is |
| ------- | -------------- |
| `/api/dai-van` (overview) | (a) 3–5 very short lines setting the scene — what you are, what you have, what *relation* you lack (named from the thập thần layer, never turned into a missing general capacity), where your strength actually comes from, what presses on you, how you have coped; (b) one small block per period opening `39 đến 48 tuổi — <name of the stretch>` with 2–4 short lines; (c) a closing `Nếu chỉ nhớ ba câu:` and exactly three sentences, one of which names the single biggest turn by age or year. |
| `/api/dai-van/detail` (one period) | a fourth part after `Lưu ý:` — 5–9 short lines on that decade alone: what stands there at its start, where it turns, what is left, what it adds, what it takes, what you have to make up yourself. Its closing line must be something to **actively add** when the decade is structurally favourable. |

**It is rendered as a panel, like `Nói gọn`, and for the same reason** — a reader who bounced off the
technical pass must be able to drop straight to it. `renderReadingLines` (the detail) and
`renderDaiVanSummary` (the overview) both watch for the label line and lift everything after it into
`.fr-dv-story`; lines that title a stretch, or end in a colon, are set as headings (`isStoryHead`),
the rest as short paragraphs. Both export collectors read those rows individually rather than through
`textContent`, or the email and PDF would glue the layers into one run-on sentence.

**Both readings therefore moved to bigger budgets.** The overview now walks every decade twice, and
the detail adds a narrative under its ten year lines, so at the old ceilings luna's reasoning plus
the longer prose came back `incomplete` — and an empty answer raises rather than rendering, which
would have cost the reader the whole section instead of its last block. The overview uses
`llm._MAX_DAI_VAN_TOKENS` (7000) with a `llm._DAI_VAN_TIMEOUT_SECONDS` (150s) wire timeout and a
180s client `timeoutMs`; the detail uses `llm._MAX_DAI_VAN_DETAIL_TOKENS` (8000) on the existing 180s
budget. `cache._KIND_VERSION` moved to `dai_van` **v7** and `dai_van_detail` **v6** at the time, so no
stored reading was served in the old single-layer shape (both have since moved again — see
[The element tally is an inventory](#the-element-tally-is-an-inventory-the-thập-thần-layer-is-the-status)).

### One voice, one mention, glossed jargon — and none of the engine's vocabulary

A reader reviewed a **whole** shipped profile in one pass — the first time anyone had — and found
four defects that no check could see, because none of them is an astrology error. The synthesis
validator asks whether a claim is *licensed*; nothing asked whether the reading was *readable*.

| What she found | Why it happened | What now stops it |
| -------------- | --------------- | ----------------- |
| One warning repeated **more than fifteen times** — "Tỷ Kiếp vượng, Tài nhược, tiền chung phải ghi rõ phần chia" — in nearly every section, drowning what each palace actually had to say | Every section's brief printed the chart's reading locks under one mandatory header, and the persona's pair rule read as *raise it*, not *finish it* | Locks are **scoped** (`tuvi._reading_locks`): each carries `say` (the sections that own it) and `topic`. `llm._ten_god_lines(balance, scope)` prints a lock as content only in its own sections and everywhere else under **KHÓA ĐỌC NGẦM** — a constraint not to contradict, raisable only if that section genuinely turns to `topic`, and then once. The pair rule is explicitly conditional |
| The pronoun drifted inside a single section — "bạn", "chị", "bà", "người này" | Nothing fixed the person; the picture layer alone asked for "bạn" | `_STYLE_RULE_VI`/`_EN` fixes the second person for every layer, and `llm._clean_output` rewrites the unambiguous third persons ("người này", "đương số", "chủ lá số", "cô ấy") plus an address term **opening** a sentence. Kinship nouns are excluded by name, so "chị gái", "anh em", "bà con", "ông bà" survive — the Huynh Đệ and Phụ Mẫu sections are about them. The comparison readings pass `address=False`, since their third person is real |
| Internal ids in the prose — `NO_SYNTHESIS_RULE`, `CO_CU_MAO_NATAL_KHOA_KY_TRIET_DIEN`, and on page 26 a **mistyped** one (`TRIET_DIÊN`) | The brief hands the model those ids so a claim can be traced, and the model quoted them back | `synthesis.strip_internal_ids` — an all-caps-with-underscores token, a `span_…` id or the ruleset id is removed from prose; a bracketed aside holding nothing else is removed whole, so no empty `()` is left behind. The brief now also names the codes as internal and forbids them. **The data keeps them**: `/api/synthesis`, the records and the dependency report are unchanged, which is where a QA reader wants them |
| Terminology never translated where it was used | The plain-words block does that for the section as a whole, but a paragraph opening on "Hóa Kỵ Vũ Khúc tại Điền Trạch, Triệt án ngữ" has already lost the reader | `_STYLE_RULE_*` requires the **first** use of each term in a section to carry a short plain gloss immediately after it, in brackets or after an em dash |

Two structural fixes came with them, both about the reader being able to *find* things:

- **The đại vận overview breaks per period.** One block covering eight decades is unreadable on a
  phone. The prompt requires a new paragraph opening `Đại vận <n> · <ages> tuổi (<years>):`, and
  `renderDaiVanSummary` sets that label in the accent (`.fr-dv-lead`). The word budget replaced the
  old four-paragraph cap (400–500 words), since eight labelled paragraphs cannot fit in four.
- **A dropped sentence no longer costs the section its shape.** `synthesis.strip_violations` joined
  the kept sentences with a space, flattening the reading into one paragraph — and the client finds
  the tinted conclusion panel by its label **at the start of a line**, so one rejected sentence
  silently cost that section its paragraphs *and* its `Nói gọn` / `Nói bằng hình ảnh` box. It now
  drops the sentence and keeps the break that followed it.

`llm._clean_output` is where the last two guarantees live, and it runs on **every** path that returns
prose to a human: `_respond_checked` (all four of its exits, including the two that drop sentences),
each value of the aspect-summary JSON, and both comparison readings. A prompt is a request; this pass
is the guarantee. Checks 17 and 18 in `tools/check_fate_reader.py` pin all of it, including that
ordinary prose comes back byte-identical.

All seven `cache._KIND_VERSION` entries rotate (`dai_van` **v13**, the other readings one each):
every stored reading was written before any of this existed, and the repetition is the first thing a
reader notices.

### Every fact reaches the reader as a token, not as prose the model typed

A review of a shipped 35-page reading found three defects. None of them is an astrology error, none of
them is a placement error, and the engine held the right answer for all three. They are all the same
defect wearing three coats: **a fact that only exists as free text can be wrong, and can be wrong
differently on two pages of one document.**

| What was found | What the engine held | Why the prose could disagree |
| -------------- | -------------------- | ---------------------------- |
| Pages 20 and 33 said "Kỷ là **Thiên Tài**"; pages 29 and 31 said "Kỷ là **Chính Tài**". Page 35 said "Mậu là Chính Tài"; page 32 said "Thiên Tài". Same stems, one document | Nothing. The thập thần column was deliberately *grouped* (Tài, not Chính/Thiên Tài) because an element tally carries no polarity — so the precise label was never rendered at all | The brief printed `can Kỷ + chi Dậu` and no label, so the text layer wrote one from memory, twice, differently |
| "Cung Mùi vô chính diệu, mượn Thái Dương, Thái Âm từ **Phu Thê gốc**" — on a chart where Sửu is **Phụ Mẫu** on the natal board and **Phu Thê** on the đại vận 4 board | Both names, correctly, in `palace_map`. The borrow source and the borrowed stars were right too | The brief named the lending cell as a bare chi (`từ cung Sửu`), so the model supplied the role *and* chose the suffix — and took them from two different frames |
| Page 2: "Khoa giải Kỵ, cung đó phải luận nhẹ đi". Page 21, on the **same** Hóa Khoa Thiên Phủ + Hóa Kỵ Vũ Khúc at Tý: "đọc là hai lớp độc lập, chưa có quy tắc tổng hợp" | `NO_SYNTHESIS_RULE` — there is no named rule for that pair, which is what page 21 reports | The validator matched the literal string `khoa giai ky`. Any paraphrase — "làm nhẹ", "bù lại", "khuếch đại" — walked straight past it |

The repair is the one the review asked for, and it is structural rather than a stronger instruction.
Each family is pinned to a value the engine can produce on demand, and the prose only ever inserts it.

**1. A thập thần label comes from one locked, versioned, materialised table.**
`webapp/fate_reader/ten_gods.py` is the whole ruleset — `BAZI_TEN_GODS_CANONICAL_v1.0`, status
`LOCKED` — and it is the only place a thập thần may come from. Everything below exists because a
weaker version of this was not enough: the rule *was* already deterministic and correct, and a
shipped reading on a nhật chủ Ất chart still called Kỷ Thiên Tài in one place and Chính Tài in
another, Tân Thất Sát and Chính Quan, Mậu both ways. A correct rule that the narrative layer is in a
position to re-derive is not a source of truth; it is a suggestion.

| Property | What it is | The failure it excludes |
| -------- | ---------- | ----------------------- |
| **Materialised** | `CANONICAL[nhật can][can]` spells out all **100** combinations as data | A rule that lives only as code has never been read. Spelled out, a wrong cell shows up in a diff instead of in someone's reading |
| **Independently verified** | `derive()` re-derives every cell from ngũ hành sinh/khắc + âm dương, sharing no data with the table; `verify_table()` compares them | Pass 1 building the same mistake into both the table and its check |
| **Locked at import** | `verify_table()` runs when the module loads and raises if a single cell disagrees | A "verified" table that nobody re-verifies after editing. Serving a confidently wrong label is worse than serving none, because nothing downstream can tell |
| **Keyed on an id** | `INDIRECT_WEALTH`, never the string "Thiên Tài". `LABELS` maps each id to vi/zh/en + group | Localisation, re-spelling or tone-stripping changing what a fact *means* |
| **No fallback** | `lookup()` raises `TenGodLookupError`; there is no default and no "unknown → ask the model" | A missing lookup quietly handing the question back to the layer this module exists to keep out of it |

`tuvi.stem_ten_god` / `stem_ten_god_id` / `stem_ten_god_table` are the thin Vietnamese-label view of
that table — they *read* it, they do not re-implement the rule, because two "single sources of truth"
is how you get two answers. `stem_ten_god_table` renders all ten stems for a chart's day master into
`elementBalance.stemTenGods` as `{id, label, group, groupId}`, with the ruleset stamped beside it in
`elementBalance.stemTenGodRuleset`, so any label in a shipped reading traces to a locked version.

This is deliberately *not* the same column as the grouped `tenGods`: a **stem** has a polarity and
therefore a determinate label, an **element count** does not, and conflating them is what the
grouping avoided in the first place.

**`CANONICAL_FACT_LOCK` — what the narrative layer may do with a fact.** The brief prints the table
in full with the id beside each label (`Kỷ = Thiên Tài [INDIRECT_WEALTH] (nhóm Tài)`), and
`bazi.luck_lines` labels each luck pillar's stem the same way, so `can Kỷ (Thiên Tài
[INDIRECT_WEALTH]) + chi Dậu` arrives already resolved. The id travelling with the label is the point:
"copy this" against a Vietnamese string is an instruction a model can satisfy *while* re-deriving the
string, but an id is a value it can only have been handed. The prompt then states the boundary
outright — the model may **READ, REFERENCE, EXPLAIN** a locked fact, and may not **RECALCULATE,
RENAME, OVERRIDE or INFER an alternative** for one, explicitly including "even if your own âm dương
reasoning gives a different answer".

**Exact label versus group.** `Chính Tài` and `Thiên Tài` are two facts sharing one group, `Tài`.
Prose may say "thuộc nhóm Tài" — that is true and says less, and the validator accepts it. It may not
spend the group's licence on the other exact label, so `fact()` returns `tenGodId` and
`tenGodGroup` as separate fields and the prompt names the distinction (`Chính Tài ≠ Thiên Tài`,
`Chính Quan ≠ Thất Sát`).

**What is checked** (`check_ten_god_canonical`, check 20): the ruleset declares a version, `LOCKED`
status and its source + verification method; the table is exactly 10 × 10 with no missing or unknown
key and one id per pair; every id has a complete vi/zh/en display; **100/100** cells equal the
independent derivation, and 100/100 labels reached through `tuvi` are the table's; an unknown stem
raises rather than defaulting; **mutating one cell is caught** (the test corrupts `Ất/Kỷ`, asserts
the failure fires, and restores it — a guarantee nobody has watched fire is not a guarantee); and
**context invariance** — on a real chart every stem appearing in a tứ trụ, a tàng can, a Bát Tự đại
vận or any lưu niên from 1987 to 2070 resolves to exactly one id, all ten stems covered.

**Changing the table** means shipping `BAZI_TEN_GODS_CANONICAL_v1.1` with its own review, not editing
production data. It is `LOCKED`.

**The general pattern, of which this is one instance.** Any fact fixed by a table or a deterministic
algorithm follows: *source → canonical table → versioned ruleset → validation → locked structured
fact → narrative*. Never *birth data → the model remembers a rule → the model computes → the model
writes*. The calculation engine decides **what is in the chart**; the narrative engine decides only
**how to explain what is there**. Thiên can, địa chi, ngũ hành, âm dương, thập thần, trường sinh, tứ
hóa, star positions, cung and Tuần/Triệt are all on the engine's side of that line.

**2. A palace reference is a pair `(chi, frame)`.** `synthesis.branch_frames` returns every frame's
role for one cell, and `branch_frames_text` renders it —
`Sửu (Phụ Mẫu gốc; Phu Thê của bàn đại vận; Lưu Tật Ách năm 2026)` — which is what the brief now
prints for a vô chính diệu palace's lending cell. The model is never handed a name without its frame,
so it cannot pair one frame's role with another's suffix.

**3. A joined conclusion needs a named rule.** `_synthesis_violations` replaces the literal-phrase
check with the general one: any sentence naming two hóa and joining them with a **conclusion verb**
(giải, hóa giải, triệt tiêu, làm nhẹ, khuếch đại, bù lại, khắc chế, trung hòa, …) must be licensed by
a fired named rule, or it may say exactly one thing — `hai lớp được đọc độc lập, chưa có quy tắc tổng
hợp cho tổ hợp này`. Licensing is deliberately narrow: `SYNTHESIS_LICENCE_TAGS` are the three effect
tags that actually assert one layer acting on another, and a rule that lists
`hoa_khoa_completely_cancels_hoa_ky` among its forbidden claims can never license that pair however
else it is tagged. The one named rule in this ruleset covers Khoa **and** Kỵ and forbids exactly that
claim — it licenses a conclusion *about* the pair, not a conclusion that one resolves the other — so
`licensed_hoa_pairs` is empty today, and that is the correct answer. Negation is left alone: "Khoa
không giải được Kỵ" is the policy being stated, not broken. A named `KHOA_GIAI_KY_*` rule may be added
later — the doctrine is real — but then it applies on page 21 and page 9 too, which is the whole point.

**This fixed the sentence on page 21 and not the one on page 2.** `_synthesis_violations` runs inside
`validate_narrative`, which only ever sees model output, and the page-2 sentence was a hard-coded UI
string. The same reader reported the same contradiction again for that reason. `validate_static_copy`
closes it — see
[The copy the engine ships is held to the synthesis rule too](#the-copy-the-engine-ships-is-held-to-the-synthesis-rule-too).

**Repair before rejection.** All three defects are one wrong *token* inside a sound sentence, so
`synthesis.repair_facts` fixes the two with a single provable right answer — a thập thần label that
disagrees with the table, and a role wearing the wrong frame's suffix — and only what it cannot settle
goes to the validator. Dropping "mượn Thái Dương, Thái Âm từ Phu Thê gốc" would cost the reader the
observation to fix a suffix; the review said so outright. `llm._repair` runs it on **every** generated
reading (both `_respond_checked` attempts and each aspect summary, which has no regeneration path) and
logs every swap, because a rising repair count is the only visible sign that the brief has stopped
carrying a fact the model needs.

**What is never repaired.** A đại vận role depends on *which* period is being written about, so when
neither the caller nor the sentence resolves one, `_frame_expectations` marks the decade frame
ambiguous: every period's role for that cell is accepted, nothing is rejected and nothing is rewritten.
Guessing would turn a correct sentence about đại vận 7 into a sentence about the decade the reader
happens to be living. For the same reason the chi→palace check only fires on anchors it can trust —
a borrow clause, and a palace **apposed** to a chi ("tại cung Sửu, tức Phụ Mẫu gốc"). "Mệnh gốc tại Tý,
chiếu sang Thiên Di gốc" names one chi and two palaces, and only the first is about that cell.

### The borrow clause was checked by phrasing, not by claim

The repair above closes the defect **only in sentences that name a chi**, and that turned out to be the
smaller half. `_palace_frame_violations` reached the borrow check through `_BRANCH_ANCHOR_RE`, so it
needed the sentence to say "cung Mùi" — while the house style, and the §5 tokens the same validator
mandates, write palaces as *tokens*:

| Sentence | Same claim? | Before |
| -------- | ----------- | ------ |
| "**Cung Mùi** vô chính diệu, mượn Thái Dương và Thái Âm từ **Phu Thê gốc**" | — | caught, and repaired to `Phu Thê của bàn đại vận` |
| "**Tật Ách gốc** vô chính diệu, mượn Thái Dương (Đắc) và Thái Âm (Đắc) từ **Phu Thê gốc**" | yes | **not checked at all** |

One claim, two phrasings, and the check was keyed on the phrasing. Every borrow sentence in check 19's
corpus named a chi, which is exactly how the blind spot survived being tested. It is also why the
correct sentence could not be *believed* where it stood: a reader who wanted to know whether "Tật Ách
gốc … từ Phụ Mẫu gốc" was right had to re-derive Mùi → xung chiếu Sửu → Sửu là Phụ Mẫu by hand — and one
did, filing the result as a defect report. A reading that asks the reader to rebuild the chart to audit
a sentence has not stated a fact; it has asserted one.

**The anchor is now the claim.** `_claim_branch` runs `derive_palace` backwards — a palace token carries
its own frame, so rotate that board and read off the chi — and the borrow check resolves the *borrower*
from the nearest palace token before "mượn … từ", then proceeds exactly as before. It refuses rather
than guesses in every case where the answer is not unique: a composite token with no layer, an annual
token for another year, and a đại vận token with no period in scope, where the same role sits on a
different chi in every decade. `repair_facts` shares the function, so the one-word repair now reaches
the token phrasing too.

**A guard, because "mượn … từ" is also ordinary Vietnamese.** A chi anchor is its own evidence; a palace
token is not, and "Tật Ách gốc còn non nên phải mượn kinh nghiệm từ Phu Thê gốc" is a figure of speech
about a palace that genuinely is vô chính diệu. `_is_star_borrow` requires one of two signals before the
token anchor is used — the sentence says **vô chính diệu**, or it names a chính tinh the lending cell
actually holds — so a metaphor is left alone. The standing rule applies: deleting a correct sentence is
the worse failure.

**And the clause now carries its own proof.** The system prompt requires the self-evidencing form —
`X gốc (chi <chi>) vô chính diệu, mượn <chính tinh + độ sáng> từ chi <chi xung chiếu>, tức Y gốc` — with
the six axes spelled out (Tý–Ngọ, Sửu–Mùi, Dần–Thân, Mão–Dậu, Thìn–Tuất, Tỵ–Hợi). Two chi facing each
other is geometry a reader checks in place; two palace names side by side is a claim they can only take
on trust. `_BRANCH_ANCHOR_RE` accepts `chi` as well as `cung` as an introducer so that form anchors like
any other (`chiếu` and `chi phối` are not a whitespace-then-branch away, so neither can collide). The
engine already had every part of this: `_borrow_source_text` prints
`từ cung Sửu (Phụ Mẫu gốc; Phu Thê của bàn đại vận; Lưu Tật Ách năm 2026)` in the brief.

**One document, one answer per fact.** Every check above sees one section at a time, which is the only
question a generator can answer: *is this sentence true?* Pages 20 and 29 were each internally
well-formed — the contradiction existed only in the assembled file. `synthesis.extract_facts` reduces
prose to `(subject, value)` pairs (a stem's label, a chi's role per frame, a hóa pair's verdict) and
`validate_document` requires the same subject to carry the same value in every section, naming the
engine's answer when it has one. It needs no astrology at all and on its own catches all three
defects. It runs where a whole document first exists on the server — `POST /api/export-pdf`, which now
receives `chartData` from the client — repairing what it can and **logging** what it cannot, because an
inconsistency the engine cannot arbitrate is a finding for a human, not a reason to delete half a
reader's document. `POST /api/validate` accepts the same `sections` shape, so a reviewer can check a
whole PDF instead of a paragraph at a time. Both degrade to the old behaviour without a chart.

No `cache._KIND_VERSION` bump was needed: the cache key is a hash of the brief itself, and every brief
now carries the stem table and the frame-annotated borrow lines, so every stored reading rotates on its
own. Check 19 in `tools/check_fate_reader.py` pins all of it — the table's ten labels on every day
master, the three reported sentences, the correct forms that must **not** be flagged, the ambiguity
guard, and the document-level check with and without a repair.

### A year knows which data layer produced it

A đại vận detail writes **one line per year** — ten years a decade, eight decades of them. Exactly
**one** of those years is a real lưu niên: only the viewing year has `chart["luuNien"]`, and only it
carries the annual stem, the lưu Mệnh branch and palace, the four annual transformations and the
annual sát tinh. Every other year has precisely two things behind it: its own can chi, and the cung
hạn its branch takes on that decade's board.

Both are real data and both are worth writing. What is not defensible is writing all eighty in one
voice, so a sentence built from a year pillar and a decade board reads exactly like the one built
from a fully cast lưu niên. On the reference chart the split is **1 full year against 119 partial**,
and until this existed nothing on the page — or in the engine — said so.

`webapp/fate_reader/provenance.py` is the ruleset, `ANNUAL_PROVENANCE_CANONICAL_v1.0`, status
`LOCKED`, built like `ten_gods.py` and `strength.py`: materialised requirements, no fallback, no
"close enough".

| Type | What it means | Rank |
| ---- | ------------- | ---- |
| `FULL_ANNUAL_TUVI` | every fact in `REQUIRED_FULL_FACTS` is present — annual stem, lưu Mệnh branch and palace, annual tứ hóa | 2 |
| `PARTIAL_ANNUAL` | some genuine year data (the year pillar, and the year's branch resolved on the decade board) but not all of it | 1 |
| `DECADE_CONTEXT` | a conclusion of the đại vận board — never to be called an annual conclusion | 0 |
| `BAZI_YEAR` | the year's can chi against the four pillars, and nothing else | 0 |

`DECADE_CONTEXT` and `BAZI_YEAR` share the floor on purpose: neither is an annual conclusion, they
are simply two different things that are not one.

**Every claim is machine-readable and traceable.** `annual_claim(chart, year)` returns `claimId`
(derived, stable, `claim_…`), `year`, `provenanceType`, `factIds[]`, `ruleIds[]`, `sourceIds[]`,
plus `missingFacts` — which the report did not ask for and every reader of a partial year wants,
because *what* is missing is the difference between a caveat and an excuse.

**The refusal is a function, not a prompt line.** `assert_no_upgrade(record, claimed)` raises
`ProvenanceError` when a claim is stated above the level its facts support. The specific promotion
the report named — `BAZI_YEAR` + `DECADE_CONTEXT` → `FULL_ANNUAL_TUVI` — is exactly what a model does
when it has two rich paragraphs of evidence and no way to know a third is missing. Two rich
paragraphs are still not a lưu niên; the missing facts are missing.

**Three surfaces carry it.**

- **The brief.** Each year line ends in its type (`… cung theo vận: Phúc Đức hạn [PARTIAL_ANNUAL]`),
  and `llm._provenance_rule_vi` states what may be done with it: no upgrading, no "lưu Mệnh của năm
  đó", no annual tứ hóa, **no ranking one year against another**, and a light "xét trong bối cảnh
  đại vận và Bát Tự của năm" when a caveat is warranted. The tags are engine vocabulary, so
  `synthesis.strip_internal_ids` already scrubs them from prose — the constraint reaches the writing,
  the jargon does not reach the reader.
- **The validator.** `synthesis._annual_provenance_violations` (`ANNUAL_PROVENANCE_UPGRADE`) rejects
  a sentence that names a year and then makes a claim only a lưu niên supports — the annual Mệnh, an
  annual transformation, an annual malefic — or ranks years against each other, unless every year it
  names is `FULL_ANNUAL_TUVI`. Ranking is included deliberately: "the best year of this decade" is a
  comparative annual verdict over boards that were never cast.
- **The reader.** `chart.annualProvenance` carries the ruleset, the counts, the years per type and
  the span, and the summary renders a **"Cơ sở luận giải & phạm vi dữ liệu"** card from it —
  composed from data, so it cannot promise a coverage the engine does not have, which is the failure
  it exists to answer. Full years are named; the partial ones are shown as a range.

**What is checked** (`check_annual_provenance`, check 23): the ruleset is locked and versioned with
exactly four types in the right rank order; every claim carries all six required fields with a
traceable `claimId`; **exactly the viewing year is `FULL_ANNUAL_TUVI` and every other year reports
`annual_tu_hoa` as missing**; the upgrade is refused and stating the same-or-lower level is not; the
viewing year is *not* refused at full; the payload the card reads is correct; the brief names both
levels and forbids the upgrade; and six validator sentences, three that must be rejected (annual
Mệnh, annual Hóa Kỵ, "best year of the decade") and three that must pass (the same claim about the
viewing year, an honestly-written partial year, and a sentence with no year in it).

### A flanking structure is geometry, and its palace name comes from the resolver


`#86` derived every palace name from its cycle and made it wear its layer, and `#87` pinned a palace
reference to a pair `(chi, frame)`. **A flanking structure obeyed neither**, because it never
travelled as a chi at all: `highlights.giapMenh` was a list of labels — `["giáp Kình Đà"]` — computed
for the **natal Mệnh branch alone**. The palace was baked into the field name, so there was nothing
for a resolver to resolve.

The profile it was reported on shows what that costs, and the answer is worse than a wrong name:

| | |
| - | - |
| Kình Dương | Mùi |
| Đà La | Tỵ |
| Flanked branch | **Ngọ** |
| Ngọ, natal | Thiên Di |
| Ngọ, đại vận 7 (63-72) | **Mệnh của bàn đại vận** |
| Ngọ, lưu niên 2026 | **Lưu Mệnh** |
| Mệnh nguyên cục | Tý |

Because Mệnh nguyên cục is at Tý and the pair flanks Ngọ, `giapMenh` came back **empty**. The engine
stated *nothing at all* about the hardest structure on that chart, and the reading supplied
"Kình Đà giáp bản mệnh" on its own — the right geometry under the wrong frame. It is not a
hallucination and no grounding rule catches it: Ngọ really is a Mệnh, on two of the three boards.

**The fact is now what it is.** `tuvi._giap_facts` scans **all twelve branches** for **all six**
named pairs and stores `{pair, stars, branch, branchName, beforeStar/beforeBranchName,
afterStar/afterBranchName, mechanical}` — and **no palace name anywhere in it**. `mechanical` is true
for giáp Kình Đà, which flanks the Lộc Tồn branch in every chart that has one, so the reading can say
so once as mechanics instead of presenting it as this person's burden. (That note used to fire only
when Mệnh happened to sit there; it is now unconditional, because the geometry is.)

**The brief resolves it per layer and forbids inventing one.** `llm._highlights_lines` prints one
`THẾ GIÁP` header carrying the rule, then one line per fact:

```
- giáp Kình Đà: Đà La tại Tỵ và Kình Dương tại Mùi kẹp hai bên chi Ngọ → Ngọ (Thiên Di gốc;
  Điền Trạch của bàn đại vận; Lưu Mệnh năm 2026); chi này là MỆNH của bàn đại vận ở đại vận 7
  (63-72 tuổi) — chỉ ở (các) vận đó mới được gọi là giáp Mệnh đại vận. LƯU Ý CƠ HỌC: …
```

The names come from `synthesis.branch_frames_text`, so they cannot disagree with any other line of
the brief, and the decade list is filtered to the readable ages — a disclosure about the decade from
103 is noise, not transparency.

**And prose is held to it.** `synthesis._giap_violations` (`GIAP_PALACE_FRAME_MISMATCH`) rejects a
flanking sentence that gives the flanked chi a palace the resolver does not return **for the frames
that section is entitled to**, rejects "giáp bản mệnh" when the pair does not flank Mệnh nguyên cục,
and rejects a bare "Mệnh" that never says which board's Mệnh it is. Two details are load-bearing:
the allowed set is `branch_frames(chart, branch, period_index)` and **not** all twelve decades, since
across twelve cycles every palace name appears and the check would allow everything; and the claim
pattern is anchored on a giáp *star* (`giáp Kình Đà`, `Kình Dương … giáp`) rather than the bare word,
because **Giáp is also a heavenly stem** this app names constantly — "đại vận can Giáp Tý" must not
be read as a flanking claim.

**What is checked** (`check_giap_layers`, check 22): no `giapMenh` field survives; no value in a
`giapCach` entry is a palace name; each entry's two stars really sit either side of the flanked
branch on the board; every frame's name equals `palace_map` for that layer's own cycle; the reported
fixture is pinned exactly as reported (Mùi/Tỵ → Ngọ; Thiên Di natally, Lưu Mệnh in 2026, Mệnh đại
vận at 63-72, and **not** Mệnh nguyên cục); the brief prints one line per fact with all three names;
and the eight validator cases above, including the two `can Giáp` sentences that must pass.

### The Mệnh–Tài–Quan trine is read as one structure


Mệnh, Tài Bạch and Quan Lộc sit 120° apart and are read as **one** thing: whatever is placed in any
of the three shines into the other two, so the state of the *set* decides what effort turns into far
more than any single palace does. The app read them as three unrelated sections, and a reader who
knows the subject reported both halves of what that costs:

* On a chart whose whole trine is impaired — Mệnh vô chính diệu, Tài Bạch under Tuần, Quan Lộc under
  Triệt — the app held **all three facts, in three different sections, and not one sentence joined
  them**, though that is the single biggest structural feature of the chart.
* The same reading credited **Lộc Tồn thủ Mệnh** in the personality section and then wrote the money
  section as if it did not exist — when shining across this trine is precisely what Lộc Tồn does.

Neither is a placement error, so no amount of grounding fixes it. `llm._tam_hop_lines` therefore
computes the trine and states it in the brief, right after `_structure_lines`:

```
TAM HỢP MỆNH – TÀI – QUAN (ba cung đứng chung một thế, phải đọc như MỘT cấu trúc…):
- Mệnh (Mão): VÔ CHÍNH DIỆU — mượn Thiên Cơ (Miếu), Cự Môn (Miếu) từ cung Dậu; mang Lộc Tồn
- Tài Bạch (Hợi): chính tinh Thiên Lương (Hãm); bị Tuần đè; mang Hóa Quyền (Thiên Lương)
- Quan Lộc (Mùi): chính tinh Thái Dương (Đắc), Thái Âm (Đắc); bị Triệt đè; mang Hóa Kỵ (Thái Âm)
    • ĐẶC ĐIỂM CẤU TRÚC LỚN NHẤT CỦA LÁ SỐ NÀY: 3/3 cung của tam hợp đều khuyết — …
    • CHIẾU TRONG TAM HỢP: Lộc Tồn tại Mệnh (Mão); … — các sao này KHÔNG chỉ ứng vào cung chúng đóng…
```

Two conditional directives sit under it, and both are **computed, so they only fire where they are
true** — a chart with an intact trine gets the three lines and no lecture:

| Directive | Fires when | Requires |
| --------- | ---------- | -------- |
| `ĐẶC ĐIỂM CẤU TRÚC LỚN NHẤT` | **≥2 of the 3** are vô chính diệu or covered by Tuần/Triệt | Tính cách tổng quan, Tài chính **and** Công việc each spend at least one sentence naming the whole deficient trine and its shared consequence, before their own palace's part |
| `CHIẾU TRONG TAM HỢP` | a Lộc Tồn or a natal hóa sits in any of the three | Tài chính and Công việc must name those stars when reading where money and results come from, even though they are placed elsewhere |

Measured on a chart with 3/3 impaired: all three sections now name the trine, and the money summary
names Lộc Tồn thủ Mệnh — the exact two omissions reported.

**English readings name stars the way the chart board does** (`llm._brief_for`). The engine is
Vietnamese to the bone, so an English reading described "Thiên Đồng (Đắc)" while the board beside it
said "Heavenly Harmony (Thiên Đồng)", leaving the reader to cross-reference two vocabularies to check
a single claim. In English the brief now carries the *same* deterministic star and palace glossary
`translate.py` uses for the board, and the model is told to write `English name (Vietnamese)` on first
use — so the prose and the picture agree by construction. Vietnamese readings are untouched, and the
glossary is appended to the model input only, so it never changes a cache key.

Splitting summary from detail keeps each
model call within its token budget and means only the aspects a reader opens cost a call; details are
cached per aspect in `state.aspectDetails` for the session and cleared when a new chart is cast or the
language switches. The detail is plain text (blank-line-separated paragraphs the client renders as
structured lines, reusing `renderReadingLines`), and it **ends with the `Nói gọn:` /
`In plain words:` block** the client lifts into its own panel — see
[The reading says it twice](#the-reading-says-it-twice-once-technically-once-in-plain-words);
`/api/interpret` still returns strict JSON.

**The đại vận reading is split into an overview and per-period detail so it stays readable.** A
single running list of all twelve periods was long and shallow, and covered decades past 80 that no
comparable reader interprets. Instead:

- `POST /api/dai-van` returns `{summary, periods[]}`. `summary` is a concise 3–5 paragraph overview
  of the major-period arc **for every period that begins at or before age 80** — the trajectory,
  which decades look strongest and hardest and why — travelling the years only as spans, never one
  year at a time (see the scope rules below). `periods[]` is pure
  maths (no model call):
  `{index, startAge, endAge, startYear, endYear, palace, branchName, menhBranch, menhPalace, can, stars[], voChinhDieu, borrowedStars[], borrowedFrom, tuHoa[], cachCucSatTinh[]}` for each readable
  period. **Only periods beginning at or before age 80 are returned** (`llm._DAI_VAN_AGE_LIMIT`).
  The limit selects whole periods and **never truncates one**: every returned period shows its full
  ten-year span, identical to the `daiHan` printed in the chart cell. Age→civil-year uses âm-age 1 =
  the lunar birth year.

  **This is load-bearing, and getting it wrong is a reported bug.** The boundary period's
  `endAge`/`endYear` used to be clamped to 80, which made the reading contradict the lá số it was
  read from: a chart whose grid printed `ĐH 8 · 74–83` (with đại vận 9 plainly starting at 84) was
  labelled `Đại vận 8 · 74–80 tuổi (2065–2071)` in the text. A đại vận is ten years by construction,
  so the only self-consistent span to show is the real one.

  **The overview says where the reader stands, and anchors on the decade that just ended.** It used
  to restate 2026 and the personality section and then close with a bare list of the eight periods —
  so the one stretch a reader can hold against their own life and say *yes, that happened* was left
  blank, and a reading with nowhere to be checked can never be corrected. Each period line in the
  prompt is now tagged `[ĐÃ QUA]`, `[ĐANG ĐI — hiện N tuổi, còn M năm]` or `[SẮP TỚI]` from
  `llm._current_age` (the viewing year's âm-age, else today's), and `llm._verifiable_period_note`
  names two of them explicitly:
  * the **just-finished** period — the latest one whose `endAge` is below the current age — which
    must get a paragraph of its own carrying 2–3 concrete, checkable claims, each traceable to the
    rotated period palace, its chính tinh and that period's own tứ hóa;
  * the **running** period, which must say what carried over from the previous one and what the
    remaining years are about.

  Both are conditional: a chart too young to have finished a period is told about the running one
  only, and never invents a past decade. The overview is also forbidden from **ending on a bare
  list** — a period that is named must come with what it does.

  **The overview is an arc, not a second pass over the seven aspects** (`llm._DAI_VAN_SCOPE_VI` /
  `_EN`, appended to both language prompts). The app owner reported the overview reading like a
  compressed re-run of the aspect sections — each period broken into work, money, health, family and
  relationships, the same seven headings already read above, only shallower — and, at the same time,
  settling on one calendar year (the viewing year, 2026) and analysing it. So the scope is pinned
  from both ends:
  * **No life-aspect breakdown.** The overview may not organise a period by công việc / tài chính /
    sức khỏe / hôn nhân / gia đình / bạn bè, nor open clauses with "về công việc…". It answers only
    what stretch of the life each period is, strong or slack against the others, and where it hands
    over.
  * **Years as spans, never one at a time.** It *does* travel the timeline, naming the run of years
    inside a period where the tempo changes (`"khoảng 2031-2034"`), but never year by year, never a
    list of years, and never centred on a single year — the viewing year included, which gets a
    passing clause at most and has its own section anyway.

  The earlier prompt banned years outright, which is why the overview had nothing left to say about
  timing and drifted into aspects to fill the space; naming stretches of years is what replaces
  that. For the same reason `llm._verifiable_period_note` asks the just-finished decade for
  movement-shaped claims (what the stretch built and left behind, around which years the tempo
  lifted, where its biggest turn falls) rather than the aspect-shaped "which field was recognised".
  Changing this wording bumped `cache._KIND_VERSION["dai_van"]` to **6**, so readings written under
  the old prompt are not served forever; the plain-image layer below took it to **7**.

  **The overview closes in one sustained picture.** Its technical pass is now 2–3 paragraphs, and
  everything after a `Nói bằng hình ảnh:` line retells the same arc with no terminology in it at
  all — see [The đại vận sections say it twice too](#the-đại-vận-sections-say-it-twice-too--the-second-time-as-one-picture).
  That is why it uses `llm._MAX_DAI_VAN_TOKENS` (7000) and `llm._DAI_VAN_TIMEOUT_SECONDS` (150s)
  rather than the summary budgets.
- `POST /api/dai-van/detail` returns `{text}` — a detailed reading of the single period named by
  `index`: an opening theme paragraph, then one line per civil year (`"2026 Bính Ngọ: …"`, the
  can-chi computed with `lunar.year_can_chi_name`), then a `Lưu ý:` with 2–3 things to keep
  across the period, then the `Nói bằng hình ảnh:` retelling of that decade. All ten years of the period are read, including any past age 80 — the limit
  decides *which periods* are readable, not where one stops. It uses a larger token budget
  (`llm._MAX_DAI_VAN_DETAIL_TOKENS`, 8000) than the summary readings because ten detailed years plus the note and
  the picture would
  otherwise be truncated; the aspect detail uses `llm._MAX_DETAIL_TOKENS` (6000) for the same reason (its reasoning
  plus its closing plain-language block do not fit in 3000). An `index` for a period beginning past 80 (or unknown) returns **502**
  `llm`; a missing/non-integer
  `index` returns **400** `invalid_request`. The client only ever posts an `index` drawn from the
  `periods[]` it was given. Because this is the heaviest model call in the app (measured ~20–30s), it
  runs on a far larger wire timeout than the summary calls — `llm._DETAIL_TIMEOUT_SECONDS` (180s)
  server-side, matched by a 180s client `timeoutMs` — so it no longer trips the default 45s/20s
  timeouts and surfaces a spurious "Có lỗi kết nối"; the `/api/aspect-detail` deep reading uses the
  same 180s budget, and the đại vận overview uses 150s (180s in the client).

**Every AI reading is cached and pre-generated, so "view more" is instant.** All six reading
endpoints (`/api/interpret`, `/api/aspect-detail`, `/api/dai-van`, `/api/dai-van/detail`, and the two
comparison readings `/api/compare` + `/api/compare/detail`) go through `cache.py` before touching
luna:

- **Cache key.** A SHA-256 of `(kind + kind-version, lang, index, chart-brief)`, where the *chart brief* is the exact
  text `llm._chart_brief` hands the model. Two casts that present the model with identical facts (same
  chart, same `viewYear`) therefore share a cached reading, and the key is per-language and per period/
  aspect. The reading is stored as JSON `{"v": <reading>}` so a dict (the aspect summaries) and a string
  (the details/overview) share one code path.
- **A comparison is keyed by both charts.** `_key` hashes one chart, so `cache._pair(other_chart)` — a
  short hash of the *other* chart's brief — is folded in as the `index`, and `cache.compare_reading()`
  is the wrapper that does it. Order is preserved (A-read-against-B is not B-read-against-A), and
  changing the person compared against changes the key, so no comparison can leak another pair's text.
- **Kind version (`cache._KIND_VERSION`).** The brief does not contain the prompts, and some readings
  are fed facts the brief never carries — the đại vận age spans, for instance. So a prompt or
  fact change leaves every stored reading of that kind stale under an unchanged key, and it would be
  served forever. Bump that kind's version and the key moves, retiring the old rows without touching
  the   others. The map is the source of truth and this list is its history: `dai_van` is at **v15**
  (the age-80 truncation fix, then the shared-stem / two-layer /
  structural-facts rewrite, then the just-finished-period anchor, then the arc-not-aspects scope,
  then the plain-image narrative layer, then the thập thần layer, then the độ sáng correction, then
  the Bát Tự luck pillars, then the ruleset refactor, then the layered-palace audit, then the
  readability pass, then the strength ruleset, then the render gate);
  `dai_van_detail` is at **v14** (the same history minus the arc-not-aspects scope, which is
  overview-only, plus that same narrative layer);
  `aspects`, `aspect_group`
  and `aspect_detail` are at **v14** (the persona change reaches them too, then the lifelong-portrait
  rule for Tính cách tổng quan, then the whole-life summary scope and the natal-first rule, then the
  plain-language translation and closing block, then the thập thần layer, then the độ sáng
  correction, and the same five passes since);
  `compare` and `compare_detail` are at **v10**; `dai_van_part` is at **v3** and everything absent
  from the map is v1. The trine block
  moves every key by itself, since it is part of the brief — the bump is belt and braces for the
  prompt-only half of the same change, and the ruleset `1.3` bump is the same shape: the corrected
  độ sáng grades and the new ruleset note are both inside the brief, so the keys rotate regardless,
  and the version bump makes the retirement of every reading that argued from a wrong grade explicit.
- **Two tiers.** An in-process LRU (`cache._MEM_MAX`, ~1024 entries) for instant hits, backed by the
  `fate_reader_readings` table so a reading survives a restart and is shared across the process's
  threads. A DB miss just costs the original luna call — the cache is never load-bearing.
- **In-flight de-duplication.** A per-key lock means a background warm task and a user tap on the same
  period never both call luna: the second waits on the first and gets the cached result. luna is
  called **at most once** per `(chart, kind, index, lang)`.
- **Pre-generation (warming).** Loading the đại vận overview kicks off background generation of *every*
  eligible period's detail (`cache.warm_dai_van_details`), once its **last** part has landed; asking
  for the **last** aspect summary group
  warms *every* aspect's deep reading (`cache.warm_aspect_details`); running a comparison warms its
  **Luận giải chi tiết** (`cache.warm_compare_detail`). By the time the reader taps, it is usually
  already cached, so the panel opens instantly instead of on a fresh 6000-token call. Saving a chart
  warms the overview **parts**, all period details, every summary group and all aspect details
  (`cache.warm_saved_chart`), so
  re-opening a saved chart is immediate. The overview parts are warmed by
  `cache.warm_dai_van_overview` as **one** task walking them in order, not one task per part, because
  the closing picture is a retelling and has to be handed the technical paragraphs — warmed alongside
  them it would have nothing to retell. Warming runs on a small **bounded** pool
  (`cache._WARM_WORKERS`, 3) — luna shares one Azure key with realtime/FLUX and has real rate limits,
  so concurrency is capped rather than one-thread-per-period-per-user; a warm task that finds its key
  already cached returns at once.
- **Warming stands aside for a reader who is waiting.** The pool caps how many warms run at once;
  `cache.foreground()` decides *when* they run. Every reading a request is blocked on is marked, and
  a warm task waits on that (bounded at `_WARM_YIELD_SECONDS`, 25s) before it starts — because
  nineteen speculative calls queued ahead of the reader's own next section is precisely how a panel
  ends up reporting a connection error. It cannot deadlock: a warm waits *before* it takes a key
  lock, and a foreground call never waits on the gate at all, so the only thing it can ever wait for
  is a warm already producing the very reading it wants.
- **Language strategy.** The cache is keyed by language, and warming only warms the language the reader
  is currently viewing — switching language and re-opening generates that reading once, then caches it,
  so a switch never *re-*generates a reading it has produced before. This bounds luna cost (no eager
  double-language generation) while still making every subsequent view instant.
- **Failure handling.** An `LLMError` is propagated to the caller and **never cached**, so a transient
  luna 502/timeout is retried on the next request rather than remembered. Warm tasks swallow and log
  every failure (`fate_reader warm miss …`), so one period failing to pre-generate never affects the
  panel — the reader simply generates that one on tap.
- **Degradation.** `cache.CACHE_ERRORS = (SQLAlchemyError, OSError, RuntimeError)` — `RuntimeError`
  because `db.get_engine()` raises it when no database is configured. With the database down or
  unconfigured the cache silently falls back to the in-memory tier (still instant within a process),
  and failing that to generating on demand — exactly today's behaviour. The `fate_reader_readings`
  table is created lazily and is concurrency-tolerant, like `fate_reader_charts`.

#### Refreshing a stale reading

The cache key is a hash of what the model was *shown*, so a corrected chart already produces a new
reading by itself. What the key cannot notice is a reading going stale for a reason outside the
chart — a prompt or model change, or simply a poor answer worth re-rolling — and until now there was
no way to ask for a new one: the chart was identical, so the cache answered every time. Each reading
panel therefore carries a **"Làm mới" / "Refresh"** control, and each of the six reading routes
accepts `refresh` (JSON `true`, or the strings `"1"/"true"/"yes"`, via `api._wants_refresh`).

- **It is invalidation, not a bypass.** `cache.invalidate()` drops the key from the in-process LRU
  and the `fate_reader_readings` table, and the ordinary `cache.reading()` call that follows then
  misses and regenerates. `reading()` itself is untouched — the hot path has no refresh branch to get
  wrong — and the fresh answer is cached in the usual way, so the *next* reader pays nothing.
- **A panel refreshes whole.** `/api/interpret` with `refresh` drops the summaries **and all eleven**
  aspect deep readings (`cache.invalidate_aspects`, which also drops every `aspect_group` key so a
  refresh cannot be answered from the progressive copy of the same text); `/api/interpret/group`
  carries the same refresh — group 0 invalidates the whole panel, and every group additionally drops
  its own key, so the order the groups arrive in cannot change the outcome; `/api/dai-van` drops the overview **and every
  period's detail** (`cache.invalidate_dai_van`, which drops the whole-section `dai_van` reading and
  every `dai_van_part` key, for the same reason the aspects panel drops both of its shapes);
  `/api/dai-van/part` carries the same refresh — the first part invalidates the whole section, and
  every part additionally drops its own key; `/api/compare` drops that pair's narrative **and its
  deep reading** (`cache.invalidate_compare`). Refreshing summaries while the deep readings behind
  them stayed cached would hand back the very text the reader asked to be redone. The three detail
  routes can also be refreshed individually (`cache.invalidate_compare_detail` for the comparison),
  for re-rolling exactly one aspect, period or comparison deep-dive.
  Because the panel re-warms after it reloads, the deep readings are regenerated in the background as
  usual.
- **In the UI.** The control appears only once a panel has a reading to redo, hides again when a new
  chart is cast (nothing to refresh) or when the AI is unconfigured, disables itself while it works,
  and shows its own "Đang tạo lại luận giải…" status so a refresh is never mistaken for a cache hit.
  The client also clears `state.aspectDetails` (and `state.compareDetail`), so an already-expanded
  card cannot redisplay the text that was just discarded. The compare panel's control lives beside
  its "So sánh" button and appears only when the response actually carried an AI `analysis` — with
  luna off there is nothing to re-roll, since the tương hợp / xung khắc breakdown is pure maths and
  identical every time.
- **Cost.** A refresh is a real luna call (and a panel refresh re-warms every reading behind it), so
  it is a ghost-styled secondary control next to the panel's own primary button — deliberately not
  the obvious thing to press.


`POST /api/chart` also accepts `lang` — it only affects the language of a validation error message;
the chart itself is language-neutral data the client renders.

### `GET /api/compare-targets` · `POST /api/compare`

Both require a signed-in user (else **401**) and the database (else **503**), like `/api/saved`.

`GET /api/compare-targets` returns `{charts: [{id, name, owner, createdAt, birthYear, gender, self}]}`
— the narrow summaries of the caller's **own** saved charts (`self: true` always, newest-first,
capped at `MAX_CHARTS_PER_USER`). A user may only compare charts they created themselves, so other
accounts' charts are **never listed** here. The full chart is never listed, only ever read inside a
comparison. `owner` is the saver's own display name (or the localised “anonymous reader” string for
rows saved before `owner_name` existed).

`POST /api/compare` takes `{ "chart": <current chart>, "otherId": <id>, "lang": "vi"|"en",
"analysis": true|false }` (a missing `otherId` is **400** `no_other`). It reads the target chart's
full data server-side via
`store.get_compare_target`, which is **scoped to the caller** — only the user's **own** saved chart
resolves, so another account's id (or a deleted one) is **404** `other_not_found` and can never be
compared, even if the id is supplied directly. It runs `compare.compare()` for the deterministic
result, then asks luna for a grounded narrative. It returns `{comparison: {verdict, harmonies[],
conflicts[], neutral[], summary}, analysis: "<AI prose or ''>", analysisAvailable: <bool>,
other: {id, name, owner, self}}`. The
deterministic `comparison` is always present; **there is deliberately no numeric compatibility
percentage** (see the Compare feature below); `analysis` is `""` when luna is off or a model call
fails, so the route degrades to 200 with the qualitative breakdown rather than erroring.

`analysis: false` asks for the **breakdown alone** and defaults to `true`, so a caller that says
nothing gets exactly what it always got. It exists because the two halves cost wildly different
amounts — the breakdown is pure Python over two cast charts (**0.4s** measured) and the narrative is
a luna call of several seconds — and the V2 page now asks for them separately; see
[the two-step comparison](#the-comparison-is-two-named-steps-not-one-wait). `analysisAvailable` is
answered either way, because a client that skipped the narrative cannot otherwise tell "the model is
off" from "you did not ask" — and a checklist step named for work that will never happen is exactly
the fabricated progress the loading rule forbids.

`POST /api/compare/analysis` is the other half: the same `{ "chart", "otherId", "lang", "refresh" }`
in, `{analysis: "<AI prose>"}` out. It recomputes the deterministic breakdown for the pair rather
than trusting one posted by the browser — the narrative is grounded in those classical
relationships, and accepting them from the client would let a caller ground a model reply in
relationships this engine never derived. Recomputing is cheap, which is what makes the split worth
making. Unlike `/api/compare`, a model failure here is a **503** rather than a swallowed `""`: this
route has nothing else to return, and a checklist entry that quietly settles with no narrative is
the fabricated progress again. Same **401**/**503**/**400**/**404** gates as the rest.

Both AI halves are **cached** (`cache.compare_reading`, keyed by both charts + language), so a
comparison the reader has already loaded comes back instantly instead of costing another 2–6s call,
and `/api/compare` **warms** the deep reading in the background so expanding it is instant too. A
failed model call is never cached. `refresh: true` on `/api/compare` drops that pair's narrative and
its deep reading (`cache.invalidate_compare`) before regenerating; on `/api/compare/detail` it drops
only the deep reading (`cache.invalidate_compare_detail`). See
[Refreshing a stale reading](#refreshing-a-stale-reading).

`POST /api/compare/detail` takes the same `{ "chart", "otherId", "lang" }` and returns
`{detail: "<long AI reading>"}` — the on-demand **detailed interpretation** the reader expands under
the comparison. It recomputes the deterministic breakdown for the pair (so the prose stays grounded)
and calls `llm.compare_charts_detail`, which reads the two charts **through the đại vận each person
is in now**, separates the compatible from the incompatible, and closes with a “Tóm lại / In short”.
Requires the reading layer: **503** `ai_off_read` when luna is unconfigured, **401**/**503** for the
same auth/database reasons as `/api/compare`, **400** for a missing chart/`otherId`, **404** when the
other chart is gone.

The whole comparison — the deterministic `comparison` strings **and** the AI `analysis` — is
backend-generated in the requested `lang`, so it cannot be relabelled on the client. When the reader
switches language while a comparison is on screen, `fate_reader.js` **recomputes** it in the new
language (`refreshCompareLanguage()` re-runs `runCompare()` against the remembered `state.lastCompareId`),
which returns the deterministic points in native English and a fresh natural-English AI reading from
luna — cached per language, so switching back and forth costs luna only the first time. Casting a
new chart or loading a saved one first `clearCompareResult()`s the shown comparison so a stale result
can never be recomputed against a different chart.

## Language (bilingual UI)

The reader ships in **Vietnamese (default) and English**, switched by a two-button segmented
selector modelled on MasterBuilder's (`#fr-lang`, holding a **Tiếng Việt** and an **English**
`.fr-lang-btn`, the active one highlighted). It sits at the **top-left** of the hero so it never
overlaps the account pill fixed at the top-right. `fate_reader.js` owns a `STR` dictionary keyed
by string id with a `vi` and `en` table, and a `t(id)` lookup that falls back to Vietnamese for any
missing key. Static markup carries the id in `data-i18n` (text), `data-i18n-ph` (placeholder) or
`data-i18n-title` (title); `applyI18n()` walks those attributes on load and on every switch, and also
sets `document.title` and `<html lang>`. Dynamic views (the confirm line, the summary cards, the 4×4
board centre, aspect labels, the đại vận age markers) are rebuilt through `t()` too, so switching
language re-renders whatever is on screen. The current chart's AI readings are cleared on switch so
they can be re-fetched in the new language; the computed chart itself does not change. A **chart
comparison** on screen is likewise recomputed in the new language (its points and AI reading are
backend text, so they are re-fetched rather than relabelled — see the compare section). The choice is
stored in `localStorage["fate_reader.lang"]`. The **hour `<select>`** carries language-specific
labels (`HOURS_BY_LANG`): the twelve earthly branches in Vietnamese (`Tý (23–1h)` …) or the Vietnamese
zodiac animals in English (`Rat (23:00–01:00)`, `Cat …`, `Pig …`), repopulated on a language switch
while preserving the selected branch — so the birth hour no longer stays Vietnamese in English mode.
The **edit-step month `<select>`** (`#fr-edit-month`) works the same way (`MONTHS_BY_LANG`,
`populateMonths()`): Vietnamese shows the bare number `1`…`12`, English shows the month name
`January`…`December`, but **every option's value is always the numeric month**. So when a reader
enters or edits their birth month through the English interface, the chosen name is translated and
normalised straight into the numeric `state.birth.month` metadata field — the same field, in the same
shape, that the Vietnamese version writes — rather than leaving an English label anywhere in the data.
Like the hour dropdowns it is repopulated on a language switch, preserving the selection.
The server side is already bilingual: `api.py` reads
`lang` and passes it to `llm.py`, which carries a full English persona, role labels and instructions
alongside the Vietnamese ones.

### English translation of the computed chart (`translate.py` · `POST /api/translate`)

`t()` and `HOURS_BY_LANG` only localise the *chrome* and the *AI readings*. The **computed chart
itself** — every star, palace, earthly branch, heavenly stem, element, brightness grade, cục, the
nạp âm bản mệnh, the bone-weight text and the plain-language highlights — comes out of `tuvi.py` as
Vietnamese proper nouns and prose, so the English board historically still read Vietnamese. This is
the specific complaint the translation layer fixes: on the English UI the whole result is now
English.

`translate.py` translates a cast chart's Vietnamese display strings to English in two layers, in
keeping with the platform degradation rule:

1. **A curated anchor glossary** (`_GLOSSARY`) covers the fixed, finite vocabulary — the twelve
   palaces, ten stems, twelve branches, five elements, five brightness grades, six cục, twelve
   birth-hours **and every star name** — using the *same* English terms the rest of the app already
   uses (`compare.py`'s `_CHI_EN`/`_ELEMENT_EN`, the JS hour table; note Mão is the **Cat**).
   Deterministic, instant and always available. A compound of known tokens (a year/pillar name like
   `Canh Ngọ`) is translated token-by-token. Module-level `assert`s tie the glossary to `tuvi.py`'s
   constants so an engine vocabulary change is caught at import rather than silently leaving
   Vietnamese on the page.
2. **luna (gpt-5.6-luna)** translates only what is left — the free-text highlights (personality
   seed, element note, bone-weight text, nạp âm bản mệnh, ruleset disclaimer). It is **grounded** by
   handing it the glossary as reference so its terminology stays consistent, and asked for a plain
   JSON array in input order.

**Star names are deterministic, and their English names are unique by assertion.** `_STAR_EN` holds
all ~106 of them as `English name (Vietnamese)` — `Tử Vi → Emperor (Tử Vi)`, `Thất Sát → Seven
Killings (Thất Sát)` — and the two shapes the engine builds from them are resolved by rule rather
than looked up whole: the lưu prefix (`L.Lộc Tồn → Annual Wealth Preserver (Lộc Tồn)`) and the tứ hóa
compound (`L.Hóa Khoa (Văn Xương) → Annual Transformation of Status (Literary Eminence)`).

This used to be the model's job, and it was the wrong job to give it. A star name is a proper noun
with one right answer, and because terms are translated in independent parallel batches nothing
carried the names already used from one batch to the next — so distinct stars came back sharing one
English name: **Heavenly Noble** for both Thiên Việt and Thiên Quý, **Heavenly Void** for both Thiên
Hư and Thiên Không, **Solitary Star** for both Cô Thần and Quả Tú. On a bilingual chart that is not a
wording quibble: the two stars in each pair mean different things, and the English reader has no way
to tell which one a palace holds. `_DUPLICATE_EN` fails the import if two stars ever share a name
again, `_STAR_ELEMENT` / `_TRANG_SINH` / `_THAI_TUE` / `_BAC_SI` / `_HOA_LABEL` are asserted to be
covered so a new star cannot quietly fall back to the model, and keeping the transliteration in the
label lets a reader match the English board against the Vietnamese reading star by star.

Results are cached per Vietnamese term for the life of the process, and the pending terms of one
chart are translated in **parallel batches** (`_MAX_TERMS_PER_CALL` 40, up to `_MAX_PARALLEL_BATCHES`
4). With the ~106 star names now resolved locally, a chart typically reaches the model for a handful
of prose lines or not at all, so even the first English chart of a fresh process is fast. When luna
is unconfigured, `translate_chart` returns the glossary-only map: the English page still shows all its
structural terms **and every star** in English, and only free-text prose falls back to the Vietnamese
original — it never 500s.

`POST /api/translate` takes `{ "chart": <chart>, "lang": "vi"|"en" }` and returns
`{ "translations": { "<vi>": "<en>" } }` (an **empty** map for `lang: "vi"`, since the chart is
already Vietnamese). Client-side, `fate_reader.js` holds the map in `state.tr` and a `tx(text)` helper
returns the English for a chart string when the UI is English and a translation exists, else the
Vietnamese original. `renderChart()` first renders the board in Vietnamese, then `fetchTranslations()`
calls `/api/translate` and re-renders **only** the summary/board/export in place (the AI readings are
untouched), so the board shows immediately and fills in with English when the map arrives. Every
dynamic chart string in `renderSummary`/`renderBoard`/the board centre/`exportText` is wrapped in
`tx()`; the English brightness legend spells out the grades (`M Exalted · V Prosperous · Đ Favorable ·
B Neutral · H Fallen`).

Voice recognition follows the language too — `SpeechRecognition.lang` is `vi-VN` or `en-US`, and the
transcript parser (`parseSpeech`) understands both Vietnamese keywords (ngày/tháng/năm/giờ, nam/nữ)
and English ones (day/month/year/hour, month names, am/pm, male/female), including ordinal suffixes
like "11th". **Natural spoken English carries no field keywords**, though — a speaker says
"May 6, 1987", never "day 6 … year 1987" — so for English the keyword grab is backed by
`parseEnglishDate`, which reads the spoken forms directly: a numeric M/D/Y (`5/6/1987`), or a month
name with the day beside it in either order (`May 6`, `6 May`, `6 of May`) plus the first standalone
`19xx`/`20xx` as the year. The day is **anchored to the month name** so an unrelated number such as a
clock time (`at 10:30`) can never be mistaken for it. Without this the English day and year stayed
unset and silently fell back to today's date (only the month name was ever recognised). The **hour**
is matched from clock notation (`10.30`, `10:30`, `10h30`), number-first
(`10 giờ`, `10 giờ30`, `10 o'clock`) *and* keyword-first (`giờ 10`, `at 10`). Clock and number-first
are tried before keyword-first because in Vietnamese `10 giờ 30` / `10.30` means 10:30 — the hour is
the number *before* the separator/`giờ` and the number after it is minutes, so reading keyword-first
would wrongly take the minutes as the hour. The 1–2 digit number is anchored to a whole token (and
the minute field constrained to 00–59) so a 4-digit year (`1990 giờ`, `10.1987`) is never read as an
hour. Spelled-out hours (`mười giờ`) work too. Gender words carrying a trailing diacritic — notably
`nữ` — are matched on whitespace boundaries rather than `\b`, because JavaScript's `\b` keys off
ASCII word characters and silently failed to detect `nữ` (female).

## The UI (three steps)

`index.html` is one page with three `.fr-step` sections toggled by `hidden`; `fate_reader.js` drives
them. **They carry no layout rule of their own** — each is a plain block, so its cards stack down the
page in one column on every width. That class name belongs to these three sections alone; the
loading-progress list uses `fr-steps-item` for exactly this reason (see 2b above).

1. **Input** — a date picker, an hour `<select>` (twelve giờ với khung thời gian), a gender select, and
   a **"Nói thông tin"** voice button. Voice uses the browser `SpeechRecognition` (`vi-VN` or `en-US`
   to match the UI language); the spoken transcript is parsed for date/hour + gender and dropped into
   the fields. **Every mic press gives immediate feedback** in a status line (`#fr-voice-status`):
   "listening…", then the heard text, or a specific error (mic permission denied, no speech heard,
   network failure, no microphone). **While the mic is actively recording** the status line shows a
   blinking red dot (`.fr-recording`) and the pressed mic glyph blinks/pulses, so it is unmistakable
   that capture is live; the indicator clears on result, error or stop (respects
   `prefers-reduced-motion`). Pressing the button again while listening stops it, and a double
   start is guarded. Voice is **progressive** — when `SpeechRecognition` is missing, the mic buttons
   hide and typing still works.
2. **Confirm/Edit** — echoes the captured data for the user to confirm. "Chỉnh sửa" reveals dropdowns
   (ngày, tháng, năm, giờ, giới tính) *and* a voice re-entry button, so a correction can be spoken or
   picked. "Đúng rồi, lập lá số" casts the chart. Confirming (or applying edits) is what normalises the
   captured input into the canonical `state.birth` metadata — `{day, month, year, hour, gender}` — the
   single source of truth every later view derives from, never the raw transcript. Casting is
   **resilient**: `castChart()` disables the button and shows an animated English "Loading…" busy label while the
   POST is in flight, and because a chart is pure idempotent maths server-side it **rides out a transient
   failure** (a mobile-network stall, or a brief server restart/blip) — up to five attempts with a short
   8s per-try timeout and exponential backoff (0.6s→4s, capped) so a stalled request is abandoned and
   retried quickly instead of hanging for the full default, and a few seconds of server unavailability is
   survived. Only a real client error (`4xx`, e.g. bad birth data) stops early. The shared `postJSON`
   helper tolerates a non-JSON body (a proxy `502/504` HTML page), so a real HTTP status can never surface
   to the user as a
   bare "Có lỗi kết nối".
3. **Chart & readings** — a summary grid (dương lịch birth date, then âm lịch + năm can-chi, cục & Mệnh/Thân, ngũ hành chips with
   the strongest highlighted and each carrying its **thập thần** relation, a day-master line stating the
   nguyệt lệnh and thông căn, a personality line, and the method/version card), the
   traditional 4×4 địa bàn (each palace positioned by its branch, Mệnh outlined, Thân badged, Tứ Hóa
   in the accent colour), three reading panels: **Luận giải theo khía cạnh** (a summary of all eleven
   aspects, **arriving a few sections at a time** with a live "Đã xong 6/11 mục…" footer that says the
   rest are still coming, each card expandable to a deep detailed reading), **Tử vi theo đại vận** (the
   periods appear immediately — they are pure maths — with the whole-life
   overview slotting in above them when it is written; each period opens a detailed year-by-year reading
   of that decade on demand; the list runs to the last period beginning at or before age 80), and **Đối thoại với AI** (a chat box,
   optionally spoken), and an **"Xuất thông tin" (Export details)** panel. "Lập lá số khác" returns to
   step 1.

Nothing in these panels is all-or-nothing any more, and nothing fires at once: the reading is fetched
in pieces, each piece renders on arrival, a piece that fails offers its own retry, and every AI
request goes through a two-at-a-time priority queue. See
[Nothing waits for everything](#nothing-waits-for-everything--the-reading-arrives-in-pieces) for the
measurements and the reasoning.

All asynchronous action buttons use the shared `setButtonLoading()` helper: they become disabled,
announce `aria-busy="true"`, show a small animated spinner, and replace their label with the English
"Loading…" until the request settles. This covers chart casting, AI summaries and refreshes, expandable
deep readings, chat, comparison, saving, email sharing, and PDF export, preventing duplicate requests
while giving users a clear cross-language progress cue.

### Chat voice dictation — Azure server-token recording (the reliable path)

The **"Đối thoại với AI"** chat mic (`#fr-chat-voice`) uses the same server-token recording pattern
as MasterBuilder's "Talk to edit" and the Translator, which is markedly more reliable than the
browser's own `SpeechRecognition` (Chrome-only, and it drops Vietnamese on many devices). It is the
fix for the chat's previously poor voice input.

- **Recognition.** On first press the client mints a short-lived **Azure Speech** authorization token
  from `POST /fate_reader/speech/token` (the subscription key never leaves the server), lazily loads
  the vendored Speech SDK bundle (`static/vendor/speech.sdk.bundle-min.js`, exposed as
  `window.SpeechSDK`), and starts **continuous** recognition with automatic Vietnamese/English
  language identification (`vi-VN`, `en-US`). The token is **re-minted every ~4 minutes** and handed
  to the live recognizer so a long dictation never lapses on the 10-minute token lifetime. While
  recording, the status line (`#fr-chat-voice-status`) shows a live transcript and the blinking
  `.fr-recording` indicator; pressing the mic again stops it.
- **LM cleanup.** On stop the raw transcript (plus the dominant detected language) is posted to
  `POST /fate_reader/api/voice`, where **luna** (`llm.format_dictation`) tidies the rambling speech
  into one clear, grammatical question in the speaker's language and returns `{text}`. The client
  drops that text into the chat box for the user to review and send. If luna is down the client
  falls back to the **raw transcript** so a dictation is never lost.
- **Degradation & fallback.** `/config` reports `voice` (true only when **both** Azure Speech and
  luna are configured) and `speechSdk` (the bundle URL). When `voice` is true the mic uses the Azure
  path; when it is false the client falls back to the browser `SpeechRecognition` where present, and
  hides the mic only when neither exists. This is progressive — typing always works.

### Export — normalised birth metadata

The export panel (`.fr-export-panel`) turns the confirmed birth metadata into a plain-text block the
user can save or share. It is built entirely from the normalised `state.birth` metadata plus the
computed chart's lunar/cục fields (`birthMetadata()` → `exportText()`), **never** from the raw voice
transcript, so what is exported always matches what is displayed and only accurate date/hour/gender
values are used. The block lists gender, solar birth date, birth hour (with its two-hour giờ branch),
lunar date + năm can-chi and cục / Mệnh–Thân. Two buttons act on it:

- **Sao chép / Copy** — copies the block via `navigator.clipboard`, falling back to a hidden
  `<textarea>` + `execCommand("copy")` for older/insecure contexts, and reports success or a
  select-and-copy-manually hint in `#fr-export-status`.
- **Tải xuống / Download** — offers the block as `fate-reader-YYYY-MM-DD.txt` (the solar birth date)
  via a `Blob` object URL.

The panel is fully bilingual (its labels re-render on a language switch, since `renderChart()` calls
`renderExport()`), so a chart cast from Vietnamese or English voice input exports in the active
language. The export needs no server call — the metadata already lives on the client.

### Share by email — pick sections, attach the chart

The share panel (`.fr-share-panel`, `#fr-share-panel`) lets a reader **email selected parts of the
result** to someone. It is optional and self-disabling: it renders only when `/config` reports
`email: true`, i.e. the ACS **email** resource is configured (`ACS_EMAIL_CONNECTION_STRING` +
`ACS_EMAIL_SENDER`). This is a **different ACS resource** from the one MeetingApp uses for
chat/calling — email needs a verified sender domain — so it reads its own variables and never
`COMMUNICATION_SERVICES_CONNECTION_STRING`. `webapp/fate_reader/mailer.py` owns the send
(`EmailClient.from_connection_string(...).begin_send(message).result()`), created lazily and cached,
with `MAIL_ERRORS = (AzureError, OSError, ValueError, RuntimeError)`.

**A send falls back to a second resource.** `mailer` runs on an `acs_pool.Pool`
(`ACS_EMAIL_BACKUP_CONNECTION_STRING` + `ACS_EMAIL_BACKUP_SENDER`): when the primary refuses or
reports a non-success status the backup delivers instead, and the primary is skipped for 60 s before
being tried again — so recovery needs no deploy. Three details make it correct rather than merely
present:

- **The connection string and the sender are one unit.** ACS verifies a `From` address against *one
  resource's own domain*, so the primary's sender is rejected on the backup. `acs_pool.from_env`
  drops a resource whose sender is missing, treating a half-configured backup as no backup instead of
  a broken one. Failing over is invisible to the reader except for the `From` address, which
  necessarily changes.
- **`MailError` is an `AzureError`.** "ACS accepted the message and then reported a status that is
  not success" is a failure *of that resource*, so it belongs in `acs_pool.FAILOVER_ERRORS` and must
  let the backup have its turn; it only reaches the caller once every resource has failed, and
  `MAIL_ERRORS` still covers it either way.
- **A missing recipient is raised before entering the pool**, because no resource would do better
  with it and retrying would just reach the same rejection twice.

`/config` reports `emailResources` — one `{name, role, endpoint, healthy, cooldownSeconds}` per
resource — so a fallback that has quietly become permanent is visible rather than inferred from a
`From` address nobody reads.

- **Section picker.** `collectShareSections()` reads the live DOM and offers, as pill checkboxes
  (`refreshShareSections()`, rebuilt on every `renderChart` and when the readings load, preserving
  ticks): each summary card (`.fr-sum-card` — Cục & Mệnh–Thân, Tứ Trụ, Tính cách, Ngũ hành, Chủ sao,
  …), **the chart** (as an image), and the six-aspect and đại vận readings **if they have been
  loaded**. All are ticked by default. Section text is extracted from the DOM at send time
  (`cardBodyText` / `aspectsText` / `daiVanText`), so late-expanded aspect/period details are included.
- **The chart image.** `chartToPng()` draws the 4×4 board on a **1600×1600** `<canvas>` from
  `state.chart` (palaces via the same `GRID`, stars coloured by kind and carrying their độ sáng
  initial, the centre summary) and exports a PNG data URL. It is drawn from data, not rasterised from
  the DOM, so the canvas is never tainted and it works on every browser including iOS Safari. The PNG
  is attached to the email (`la-so.png`), capped at 8 MB. **Each palace is clipped to its own cell**
  and every star name that is wider than the cell **wraps at word boundaries onto continuation lines**
  (`wrapToken`), so a long label — common in English, e.g. "Transformation of Obstruction (Liêm
  Trinh)" — is shown in full instead of being clipped at the image edge or overlapping a neighbouring
  palace. The larger canvas also keeps the text crisp when the recipient opens the attachment.
- **A crowded palace shrinks; it never drops a star.** `drawPalace` lays the cell out with
  `layoutStars(…, draw=false)` first and steps the type down through a scale ladder (1 → 0.48) until
  everything fits, then draws once at that scale. It used to simply stop drawing when it ran out of
  vertical room, and because the engine appends the **lưu (annual) stars last**, the first casualties
  were the lưu tứ hóa — the overlay that matters most for reading the current year. On a real chart
  the Tỵ palace held fifteen stars and lost its `L.Hóa Khoa (Văn Xương)`, so the exported chart showed
  three of the year's four transformations, the reader could see Lộc, Quyền and Kỵ marked and no Khoa,
  and the reading beneath discussed all four. Nothing errored and nothing looked wrong. Any change to
  cell contents (longer English labels, more stars) must keep the measure-then-draw pass — a silent
  drop is indistinguishable from a chart that genuinely lacks the star.
- **The email.** `buildShareEmail()` composes a styled bilingual HTML body (heading, birth line, an
  optional free-text note, one titled block per selected section, a chart-attached note) plus a
  plain-text fallback; the client `POST`s `{to, subject, html, text, chart?, lang}` to
  `/api/share-email`. Each section renders as a prominent accent-bar **heading** followed by its
  paragraphs as a **bulleted list** (`renderSectionHtml` / `renderSectionText`): "▸"-prefixed
  sub-headings from the collectors become bold labels, and the copied reading below each becomes
  scannable `<li>` points rather than one dense block. Inline "Label:" lead-ins found *inside* an
  aspect's or đại vận's own detail reading (for example "Mental style:", "Outer conduct:",
  "Cautionary pattern:" within "Overall Character") are promoted one level deeper, to a `▹`
  detail sub-heading rendered smaller and indented with a left rule, so they nest **under** their
  parent "▸" section instead of reading level with the next section — keeping the overview
  (for example, "Overall Character") visually distinct from its inner detail reading.
  The **email's** footer credits "Fate Reader" **without the `appbunker.org` URL**, so nothing in the
  message auto-linkifies to the site. (The exported **PDF** carries a different, fixed footer — see
  [Export as PDF](#export-as-pdf--the-emails-twin-as-a-file).) The server validates the address, drops
  a malformed/oversize attachment silently, and relays via `mailer.send`, returning `{ok, id}`.
- **Long readings are broken into scannable paragraphs.** Readings are frequently one long run-on
  block, and copied text often glues an inline sub-heading straight onto the previous sentence
  ("…writing.Inner tension: …"). `sectionLines()` (with `splitBlock` / `splitLongParagraph`) analyses
  each block: it restores the missing space at a glued sentence seam, promotes an inline "Label:"
  heading (a Title-case phrase of ≤ 5 words ending in a colon) to its own `▹` detail sub-heading
  row nested under the section's `▸` heading, and
  splits the remaining prose at sentence boundaries so no row runs much past `MAX_PARA_CHARS` (300).
  Both the HTML (`renderSectionHtml`) and plain-text (`renderSectionText`) bodies consume those rows,
  so a wall-of-text reading emails as clear, labelled paragraphs rather than one dense block.
- **A one-letter abbreviation is not a sentence end, and no text may be dropped.** Every annual star
  is named with an `L.` prefix (`L.Hóa Lộc`, `L.Lộc Tồn` — `kind: "lưu"`), and a reading writes them
  into ordinary prose: *"In 2026, L. Hóa Lộc on Thiên Đồng supports personal confidence…"*. Treated
  as a full stop, that dot ended a bullet at a dangling **"In 2026, L."** with the rest of its own
  sentence starting the next one — and in the *unspaced* spelling it was worse: the old
  `seg.match(…)` sentence regex matched nothing across `L.Hóa`, so `match()` skipped those
  characters and **"In 2026, L." disappeared from the email altogether**. Sentence cutting is
  therefore `splitSentences()`, a scan rather than a pattern, chosen because the two properties that
  matter are invisible in a regex and easy to lose again: its pieces are **contiguous slices of the
  whole paragraph**, so text can never be dropped, and a break is taken only at a terminator that is
  followed by whitespace/end **and** is not preceded by a lone initial (`ENDS_WITH_INITIAL`). The
  same guard is applied to the two other seam detectors, so neither can manufacture the boundary the
  splitter refuses to take: the glued-seam repair (`GLUED_SENTENCE`) leaves `L.Hóa Lộc` glued instead
  of spacing it into a false sentence end, and `INLINE_HEADING` will not promote a "Label:" that sits
  behind an initial. This is prose-shaping in the **email only** — the on-screen reading
  (`renderReadingLines`) splits on newlines and was never affected.
- **A rendered reading is copied out row by row, not as one `textContent`.** The rendered rows are
  block elements, so reading the container's `textContent` glued them into a run-on
  (`"…ổn định.Nói gọn:– Bạn hợp…"`) and left the seam detectors above to guess where the line breaks
  had been — the very defect they exist to repair, manufactured on the way in. `readingText()` walks
  the rendered rows instead (`.fr-daivan-item`, `.fr-plain-title`, `.fr-plain-item`,
  `.fr-dv-story-*`) and joins them with newlines, tagging each with the marker its class implies
  (`markRow` / `ROW_MARKS`) so the closing panels survive into the email and the PDF as panels.
- **The closing summary panels stay panels — a box, not more bullets.** A reading ends with the
  `Nói gọn:` / `In plain words:` takeaways or the `Nói bằng hình ảnh:` / `In plain images:`
  retelling, and on screen each sits in a tinted box with the accent rule down its left edge
  (`.fr-plain`, `.fr-dv-story`) precisely so a reader can see it **restates the section above**
  rather than adding to it. Flattened into the same bullets as the technical argument, the emailed
  and exported reading lost exactly that, and the conclusion read as further analysis. Four markers
  carry the panel through the shared pipeline — **`◆`** opens it and carries its label, **`◈`** is a
  heading inside it, **`◇`** a prose row and **`◊`** a dashed takeaway:
  - `sectionLines()` / `splitBlock()` keep the marker on every row, and re-apply it to each piece
    when a long `◇` paragraph is split, so no tail can fall out of the box it belongs to.
  - `renderSectionHtml()` renders the run as one `<div>` on `#faf3e0` with a `3px solid #b8860b`
    left border and `border-radius:0 8px 8px 0` — the app's box, in inline styles an inbox honours —
    with the label bold in the accent colour and takeaways led by an accent `–`.
  - `renderSectionText()` marks every row of the run with a `▌` left bar, which is as close as plain
    text gets to a tinted box, and upper-cases the label.
  - `pdf._panel_row` paints the same box in the file (`PANEL_BG`, an accent bar `PANEL_BAR` wide).
  - The panel closes at the next `▸`/`▹` heading or at the end of the section, and **a panel row
    with no panel open** — a marker from an older cached page — falls through to an ordinary bullet
    rather than being dropped. **The markers are read as structure and never drawn.**
- **Status is per chart.** The “sent to …” confirmation (and any send error) is tied to the chart it
  was shown for, keyed by the loaded saved-chart id or, for a fresh cast, its birth inputs
  (`currentShareKey()` / `state.shareStatusKey`). `refreshShareSections()` — which runs on every chart
  change — drops the status the moment a *different* chart is displayed, so a chart that has never been
  emailed never shows another chart's send result. A language re-render of the same chart keeps it, and
  saving/unsaving the chart on screen migrates the status across the id change rather than clearing it.
- **Degradation.** `email` unset → panel hidden, `/api/share-email` → 503 `unavailable`; a bad
  address → 400 `invalid_request`; an ACS failure → 502 `mail`. Never a 500, and nothing else in the
  app depends on it.

### Export as PDF — the email's twin, as a file

Directly below the share panel, `.fr-pdf-panel` (`#fr-pdf-panel`) offers the **same result, as a
downloaded file**. It is deliberately the email's twin rather than a second feature: it reuses
`collectShareSections()` for the picker and `sectionLines()` for the structuring, so a PDF and an
emailed reading are one document in two skins and a change to how a reading is shaped reaches both.

- **One picker, two panels.** `fillSectionPicker(host)` builds a picker into any host and
  `pickedSections(hostId)` reads one back; `refreshShareSections()` and `refreshPdfSections()` each
  own their host, and `refreshPickers()` rebuilds both wherever the chart or the readings change.
  **The two keep their ticks independently** — the email's rebuild preserves the email's ticks and
  the PDF's its own. The PDF panel adds a **"select all"** pill (`#fr-pdf-all`) that reflects the
  list (all / none / indeterminate) and drives it, which is what makes "everything I am looking at,
  as one file" a single click.
- **Drawn on the server, not in the browser.** A Tử Vi reading is Vietnamese even in English mode
  ("Thiên Đồng (Đắc)"), and PDF's 14 standard fonts are Latin-1 only, so a PDF that is not carrying
  a Unicode font silently loses every diacritic. `webapp/fate_reader/pdf.py` therefore embeds
  **DejaVu Sans** (regular + bold, `static/fonts/`, DejaVu Fonts License — free and redistributable,
  full Latin Extended Additional coverage) in every document. Shipping a font *and* a PDF engine to
  the browser would cost far more than posting a few kilobytes of text, so the client sends the rows
  and the server draws them.
- **The request.** `POST /api/export-pdf` with `{title, subtitle, note?, noteLabel?,
  chartCaption?, sections: [{title, lines: [...]}], chart?, chartData?, year?, lang}` — `lines` are
  exactly the rows
  `sectionLines()` produces, so a `▸` row becomes a bold sub-heading, a `▹` row an indented detail
  sub-heading, a `★` row a card headline, a `¶` row a full-width prose paragraph, a `◆ ◈ ◇ ◊` run the
  tinted closing-summary box, and everything else a hanging-indent bullet. **Those markers are read as
  structure and
  never drawn**, and the response is the file itself (`application/pdf`, `Content-Disposition:
  attachment`), which is why this one call bypasses `postJSON()` — an error still arrives as JSON,
  which is what the `r.ok` check separates. The client wraps the returned bytes in a `File` named
  `fate-reader-<yyyy>-<mm>-<dd>.pdf`. A legacy **`footer`** field is still accepted and **ignored**
  (see below), so an older cached client cannot put a credit line back on the file. **Posted
  `sections` are discarded on every served pipeline** — the document is composed on the server (see
  [The exported PDF is the reading on the page](#the-exported-pdf-is-the-reading-on-the-page--user_pdfpy)),
  and `year` is the viewing year the page is showing, so the file cannot land on a different one.
- **`chartData` is the document gate.** The client also posts the chart object it already holds, and
  `api._document_gate` repairs the assembled reading's fact tokens and logs whatever the engine
  cannot arbitrate — this is the one moment a whole document exists in one place on the server, and
  therefore the only place a contradiction *between two pages* is visible at all. Omitted or
  malformed, the document is passed through exactly as before: a PDF that fails to export would be a
  worse outcome than one carrying a label this pass would have tidied. See
  [Every fact reaches the reader as a token](#every-fact-reaches-the-reader-as-a-token-not-as-prose-the-model-typed).
- **The document.** A4 with 16 mm margins and a running footer reading
  **`— confidential document, generated by zyzy — page <n> —`**, so a full
  reading paginates by itself: accent title, birth line, the optional note in a tinted box, then one
  accent band per section with its rows beneath. The chart travels as the same canvas-drawn PNG the
  email attaches and gets **a page of its own** (it is square and unreadable at half width).
- **The summary box is painted row by row, not as one rectangle.** `pdf._panel_row` measures each
  row, paints a full-width band of `PANEL_BG` with the accent rule at its left edge, then draws the
  text on top; `pdf._panel_close` adds the closing strip of padding. Consecutive bands abut, so the
  run reads as one box — and because each row owns its band, a closing summary of several paragraphs
  **breaks across a page and is still in the box on the next one**. Measuring the whole panel as a
  single rectangle would instead have forced it onto a fresh page or overflowed the tint.
- **A paragraph is never split across a page.** A running footer plus a paragraph that straddles the
  break reads, in the *extracted* text, as the confidentiality marking shoved into the middle of a
  sentence — which is exactly what a reader reported on pages 1 and 2, and what an AI asked to review
  the reading sees. Paragraphs in a reading are short, so `pdf._bullet` measures each one first
  (fpdf2's `dry_run`) and `pdf._keep_together` moves it whole to the next page when it would
  otherwise be cut; sub-headings are kept with the lines that follow them. A block genuinely taller
  than one page still flows, because refusing to draw it would lose content. The footer is also
  wrapped in em dashes and labelled `page <n>`, so where a break is unavoidable the marking still
  reads as a page artefact rather than a clause.
- **The footer is server-owned and fixed** (`pdf.FOOTER_TEXT`), not taken from the request. It used
  to be whatever the client sent — the share panel's "Gửi từ Fate Reader" / "Sent from Fate Reader"
  line — but it is now a **confidentiality marking**, and a marking the client can choose is not a
  marking: an old cached page, a translated string or a hand-made request could each quietly drop it.
  The PDF's `/Title` metadata is the reading's own title (what the document *is*), no longer a copy of
  the footer. The **emailed** reading keeps its "sent from" line — only the file is marked.
- **The ruleset is stamped on every PDF, and it is server-owned for the same reason.**
  `pdf._ruleset_stamp()` reads `tuvi.ruleset()` and writes `Bộ quy tắc / ruleset:
  FR_VI_HYBRID_VDC_TTL_2.1 v2.1 · độ sáng VI_THAI_THU_LANG_v1.0 · tứ hóa
  ZHONGZHOU_WANG_TINGZHI_v1.0`, followed by the six module sources with their authority levels and
  the synthesis policy (`FR_CROSS_SOURCE_SYNTHESIS_2.1` — no named rule means `NO_SYNTHESIS_RULE`,
  and no cát–hung scalars), as a small muted block under the
  title rule **and** into the PDF's `/Subject` and `/Keywords` metadata, so it survives a copy that
  loses the cover page and is machine-readable. An exported reading is the artefact people argue over
  months later, and a grade can only be defended if the file says which tables produced it: the
  brightness-table defect fixed in ruleset `1.3` was found by a reviewer reading an exported PDF who
  could not tell whether its độ sáng was Vietnamese or Trung Châu — it was, in fact, both. Naming the
  two pinned ruleset ids (not "the Vietnamese table") is what lets anyone re-cast the same birth data
  and compare cell by cell.
- **Bounds and degradation.** The body is untrusted, so it is bounded before it is drawn — at most
  40 sections, 3 000 rows, 6 000 characters a row and an 8 MB chart — and control characters are
  stripped. `pdf.is_available()` (fpdf2 importable **and** both font files on disk) drives
  `config.pdf`; false hides the panel and answers 503. Nothing selected is a 400, a render failure is
  a 502, and a chart image that cannot be decoded costs **the picture, not the document**. This is
  independent of ACS, so losing email leaves PDF export working and vice versa.

#### Sharing the file, never a link to it

On a phone the file is the point: a reader wants it in WhatsApp, Slack, Zalo or Messages, not in a
Downloads folder. The original client only ever did `a.download` on a `URL.createObjectURL(blob)`
link, and **that is a bug on iOS, not a limitation**. `a.download` is ignored by iOS Safari, so the
reader is left holding a *URL* — `blob:https://appbunker.org/<uuid>` — and the system share sheet
duly shares that string as text. A `blob:` URL is an opaque handle that only resolves inside the
document that minted it, so the messaging app on the other end fetches it, gets the app shell (or
nothing) instead of a PDF, and the recipient opens a few-hundred-byte blank page. That is exactly
what was reported: an 827-byte blank "PDF" in Slack, and a stray link in the message.

The fix is **Web Share Level 2**, which hands over bytes rather than a reference:

- `makePdfFile(blob, name)` wraps the response in a real `File` (`application/pdf`), and
  `canSharePdf(file)` asks `navigator.canShare({files:[file]})` — true on iOS Safari 15+ and Android
  Chrome, false on most desktops, which is right because there the download was always the better
  answer.
- **`sharePdf()` calls `navigator.share({ files: [file] })` and passes nothing else.** No `title`,
  no `text`, no `url`. Any of those is what puts a line of text — and on iOS the blob link — into
  the message beside the attachment, so their absence is the feature, not an omission. **Do not add
  them back.**
- **Generating and sharing are two taps, and deliberately so.** iOS only allows `share()` from a
  fresh user gesture, and building the file costs a round trip, so the automatic attempt made right
  after the export can be refused. `sharePdf(true)` therefore treats a rejected *automatic* attempt
  (and an `AbortError` from a closed sheet) as a non-event: the file is already in `state.pdfFile`
  and the **Chia sẻ file PDF / Share the PDF** button (`#fr-pdf-share`) is on screen, where one
  deliberate tap always works. A failed *deliberate* share falls back to the download and says so.
- `#fr-pdf-download` sits beside it so the file can still be saved without going through the sheet,
  and both buttons stay hidden until a file exists. `state.pdfFile` is keyed by `currentShareKey()`,
  so a file belonging to a chart that is no longer on screen is dropped rather than shared as if it
  were the reading being looked at — and saving/deleting the chart re-keys it instead of discarding
  it, since the reading itself did not change.
- **The launcher must delegate the capability.** `webapp/templates/index.html` frames apps, and a
  framed document needs `web-share` in the iframe's `allow` list; without it the share sheet never
  opens for anyone using the home page rather than `/fate_reader` directly.
- Where Web Share (or the `File` constructor) is missing, `exportPdf()` behaves exactly as before —
  `saveBlob()` and "Đã tải file PDF về máy." — so no desktop browser regressed.

### Accounts & saved charts

A user can **save a cast chart to their account** and load it back later. This is the app's only
stateful feature and it is entirely optional — it appears only when both the platform Google OAuth and
the database are configured (`/config` `auth` and `save`).

- **Identity is the shared platform sign-in.** There is no Fate-Reader login. `auth.py`'s Google
  button already shows on every app via `base.html`; a chart is scoped to the signed-in user's Google
  `sub`, so accounts never see each other's charts. `store.py` enforces the scope on every read, list
  and delete.
- **Save panel (step 3).** Below the export panel, a signed-in user sees a name field, a **voice mic**
  to speak the name (same `SpeechRecognition` as the birth input, following the UI language), and a
  **Save** button. Saving posts `{name, birth, chart, lang}` to `POST /api/saved`; the name is
  trimmed/clamped server-side (`normalise_name`, ≤120 chars). A signed-**out** user sees a short
  prompt and a sign-in link instead of the form. **When the chart on screen is itself a saved chart**
  — opened from the saved list, or just saved — the panel's heading becomes *"Lá số đã lưu / Saved
  chart"* and, in place of the name+Save form, it shows the chart's **current saved name** with
  **Rename** and **Delete** actions (the same operations as the home-screen saved list, wired to
  `state.loadedSavedId`). Renaming there updates the name shown in place; deleting reverts the panel
  to the save form (the chart stays on screen, now unsaved). Casting a fresh chart clears
  `loadedSavedId`/`loadedSavedName`, so it returns to the save form.
- **Saved-charts list (step 1, at the bottom).** A signed-in user sees their saved charts
  newest-first, each with an **Open** (loads it back to the chart step via `GET /api/saved/<id>`), a
  **Rename** ("Đổi tên") and a **Delete** (`DELETE /api/saved/<id>`) action. **Opening a saved chart
  re-casts it from its stored `birth` via `/api/chart` rather than trusting the `chart` snapshot saved
  with it**, so any later correction to the chart engine (e.g. the `_THAN_CHU` or `_BRIGHTNESS` tables)
  reaches an already-saved profile the moment it is re-opened, and the AI reading — keyed on the chart
  brief — is regenerated from the corrected figures instead of the stale ones. Casting is pure,
  server-side and idempotent; if it fails (offline), `loadSavedChart` falls back to the saved snapshot
  so the chart still opens. Rename prompts for a new
  name (prefilled with the current one) and `PATCH`es `{name, lang}` to `/api/saved/<id>`; the name is
  trimmed and clamped server-side exactly like on save, an empty or unchanged name is a no-op, and the
  list plus the compare picker refresh so the new name shows everywhere. The list is hidden entirely
  when signed out or when
  saving is off. It lives in **its own card at the very bottom of the input step**, *below* the
  new-chart form, so a user's first action is always entering a new chart — a heavy save history no
  longer pushes the form down the page.
- **Paginating the saved list (step 1).** The list shows at most **5 charts per page**
  (`SAVED_PAGE_SIZE`). When the filtered set spills past one page, a pager (`#fr-saved-pager`) appears
  with **Prev**/**Next** buttons and a "Trang {page}/{pages}" indicator; the edge buttons disable at
  the ends. The current page is held in `state.savedPage`, clamped to the available range on every
  render (so deleting the last row on a page steps back), and reset to 1 whenever the filter changes.
- **Filtering the saved list (step 1).** Above the list a **filter box** (`#fr-saved-filter`, "Lọc lá
  số theo tên…") narrows the saved charts by name as the user types, with a **"Xoá bộ lọc" (Clear
  filter)** button that appears only while a query is active. Matching is **case- and
  diacritic-insensitive** (`foldText()` strips tone marks via `NFD` and maps `đ→d`), so a typed "hang"
  finds "Hằng". The whole view is driven by one function, `renderSaved()`: it hides the entire section
  when nothing is saved, otherwise shows the filter row, renders the matching **page** of rows, drives
  the pager, and shows a **"no match" note** (`#fr-saved-nomatch`) when the query excludes everything —
  distinct from having no saved charts at all. Filtering is **purely client-side** over the
  already-loaded `state.savedCharts`, so it needs no server call and the filter query is held in
  `state.savedFilter`. It re-applies on a language switch. `renderSavedList()` only builds the `<ul>`
  for the current page; section/empty/no-match/pager visibility lives in `renderSaved()` /
  `renderSavedPager()`.
- **Surviving the OAuth round-trip.** Signing in is a **top-level navigation** that reloads the page
  and drops the in-memory chart. So when a signed-out user presses Save, the client stashes
  `{birth, chart, name}` in `localStorage["fate_reader.pending"]` and navigates
  `window.top.location` to `/auth/login?next=/fate_reader/` (the launcher frames apps in an iframe, so
  the login link uses `target="_top"`). On the next load, once `/auth/me` confirms the user is signed
  in, `restorePending()` re-renders that chart on step 3 and prefills the name, ready to save with one
  click.
- **Client caps.** The store keeps at most `MAX_CHARTS_PER_USER` (200) charts per user; the full
  `{birth, chart}` object is stored verbatim as JSON so a load re-renders exactly what was cast.

#### Resuming reading progress

A saved chart is a **profile**, so the app remembers **where in the reading the user left off** and
resumes there next time — the reader never has to re-open the aspect summaries, re-expand a
particular aspect's deep reading, re-open the đại vận overview or re-expand a period they had already
read. It works across sessions, devices and **either language**.

- **What is stored — the sections viewed, never their text.** Progress is a small, bounded JSON blob
  on the chart's own row (a `progress` column on `fate_reader_charts`, added by `schema._migrate`
  alongside `owner_name`): `{aspectsLoaded, daiVanLoaded, aspects:[keys], periods:[indexes], lang}`.
  It records *that* the reader opened the aspect summaries / the đại vận overview, *which* of the
  aspect deep-readings they expanded, and *which* đại vận period details they expanded — not the
  readings themselves (those already live in the language-keyed `fate_reader_readings` cache). So it
  is **language-independent**: it names sections, and a resume renders them in whatever language the
  UI is now in. `store.normalise_progress` sanitises every write — dropping unknown aspect keys and
  out-of-range period indexes — so the blob can never grow unbounded or carry data the reader could
  not have produced. `lang` is the language last viewed in, kept for information only.
- **When it is saved (auto, debounced).** The client (`fate_reader.js`) tracks these opens in
  `state.progress` and `PUT`s them to `/api/saved/<id>/progress` ~700 ms after the last change
  (`scheduleSaveProgress`), so a burst of expands makes one request. It only tracks a chart that is a
  saved profile — `state.loadedSavedId` is set — and only for a signed-in user with saving on. A
  failed progress save is swallowed and **never** disturbs the reading. Saving a freshly cast chart
  adopts its new id and immediately persists any sections the reader had already opened before
  saving.
- **When it is restored.** `loadSavedChart` reads `progress` off the `GET /api/saved/<id>` response
  (it is returned inline, so no extra round-trip) and `restoreProgress` replays it: it re-loads the
  aspect summaries and/or đại vận overview the reader had opened, then re-expands exactly the aspect
  and period details they had viewed, by locating each rendered card via its `data-aspect` /
  `data-period` attribute and triggering the same open path a click would. A `state.restoringProgress`
  guard stops that replay from re-saving what it is replaying — and also drops every replayed request
  to the bottom of the AI queue (priority 4), because a dozen restored sections must not out-rank the
  panel the reader is looking at. The replay is what made "load nhiều quá rồi bị lỗi" reproducible;
  it is now the case the scheduler is tuned for.
- **Across a language switch.** Switching Tiếng Việt ↔ English re-renders the board and readings
  (which clears the panels), so `setLang` snapshots the loaded chart's progress and calls
  `restoreProgress` again in the new language — the reader keeps their exact place, now translated.
  Because readings are cached per language and warmed on save, the resumed sections come back
  instantly on the saved language and generate once (then cache) on the other.
- **Degradation.** Progress rides entirely on the accounts layer: no sign-in or no database means no
  `loadedSavedId`, so nothing is tracked or restored and the reader simply opens sections by hand as
  before. The `progress` column is nullable and defaulted, and a NULL/legacy/corrupt value reads back
  as empty progress, so charts saved before this feature existed load fine and start accumulating
  progress the first time their reader opens a section.

The 4×4 grid maps each branch to a fixed cell (Tỵ top-left … Hợi bottom-right), with a 2×2 centre
holding the identity summary — the classic layout.

### Comparing charts

A signed-in user can compare the chart they are looking at against any chart **they saved
earlier** — their own charts only — and see where the two are in harmony (**tương
hợp**) and where they clash (**xung khắc**). It rides on top of the same accounts layer and
degrades the same way — it appears only when `save` is on and the visitor is signed in.

- **Two layers, like the reading.** `compare.py` is the deterministic heart: pure maths over the
  classical relationships, always available and never touching the network. `llm.compare_charts` is
  an optional AI narrative on top, disabled cleanly (its section simply omitted) when luna is off,
  exactly as the readings are. So a comparison always renders its reasoned breakdown; the prose is a
  bonus. A deeper, đại-vận-based **detailed interpretation** (`llm.compare_charts_detail`, served by
  `POST /api/compare/detail`) sits behind a click-to-expand toggle under the AI narrative.
- **No compatibility percentage, and no hidden tally either — by design.** Earlier versions
  headlined a 5–98 “Mức độ hợp %”. That number was an *ungrounded* weighting of the relationships
  (there is no defensible reason a tam hợp is worth exactly `+20` and a lục hại `−12`), so it read as
  false precision. The owner asked what the % was based on and to drop it if it had no solid basis —
  so the percentage went. The tally itself **survived**, hidden, still choosing the headline; the
  ruleset refactor's Rule 0 (no invented scalar may stand for cát–hung) removed it too.
- **What it measures (`compare.compare`).** Each relationship emits a **named signal**, and the
  verdict is chosen by a declared precedence over which *classes* of signal are present. Nothing is
  summed and nothing is weighted:
  - **Ngũ hành of the two bản mệnh** (year nạp âm element): `ELEMENT_GENERATING`, `ELEMENT_SAME`,
    `ELEMENT_OVERCOMING`.
  - **Year branch (con giáp) relationship** off the bát tự year pillar: `BRANCH_TAM_HOP`,
    `BRANCH_LUC_HOP`, `BRANCH_SAME`, `BRANCH_LUC_HAI`, `BRANCH_LUC_XUNG`.
  - **Ngũ hành complementarity (bổ khuyết)**: `ELEMENT_COMPLEMENT` when either person supplies the
    element the other most lacks, read from each chart's `elementBalance.counts`. Both directions are
    the same *kind* of support, so the second adds a reason, not a bigger number.
  - **The two Mệnh palaces' branches**: `MENH_SAME`, `MENH_HARMONY`, `MENH_XUNG`.
  The bands, first rule wins: a hard conflict (lục xung, tương khắc) with no harmony at all → Nhiều
  thử thách; a hard conflict alongside harmony → Cần dung hoà; a strong harmony (tam hợp, lục hợp,
  tương sinh) with no soft friction → Rất hợp; a strong harmony with friction, or supporting harmony
  alone → Khá hợp; otherwise Tương đối hài hoà. The result is **already localised** to `lang`
  (vi/en), like every other user-facing string, so the client just renders `{verdict, harmonies[],
  conflicts[], neutral[], summary, signals[]}` — no `score`.
- **Đại-vận-grounded narrative.** Both `llm.compare_charts` (the short overview) and
  `llm.compare_charts_detail` (the deep reading) are handed each person's **current đại vận**
  (`llm._current_dai_van` finds the period covering today's âm-age) so the AI anchors the fit in the
  ten-year run each person is living now, rather than in the abstract. The detail reading is asked to
  work through the coming years — naming calendar years and can-chi where the charts support it — and
  to lay out the compatible and incompatible parts separately before a frank “Tóm lại”.
- **Which charts, and privacy.** `store.list_compare_targets(sub)` returns the picker's options:
  the caller's **own** saved charts only (`self: true` always), newest-first, as *narrow* summaries —
  `{id, name, owner, createdAt, birthYear, gender, self}`. **A user may only compare charts they
  created themselves** — other accounts' charts are never listed and never comparable. The full chart
  is **never** listed; it is only ever read server-side, inside a comparison, via
  `store.get_compare_target(sub, id)`, which is **scoped to the caller** (`user_sub == sub`), so
  another account's chart id resolves to `None` → **404**, even if supplied directly to `/api/compare`.
  This is the privacy boundary: one user can neither see nor read another user's chart through compare.
  The picker shows the chart's name and the birth year/gender to tell entries apart — enough to choose
  one. The client hides the currently-loaded saved chart from the list so a chart is never offered to
  be compared against itself.
- **Owner display name.** So a comparison can label *whose* chart it is, `save_chart` records the
  saver's Google account **name** (falling back to their email) in the `owner_name` column
  (`VARCHAR(200)`, nullable). `schema.py` adds the column to `fate_reader_charts` and `_migrate()`
  brings existing databases forward with an idempotent `ALTER TABLE … ADD COLUMN IF NOT EXISTS`,
  run lazily from `ensure_schema()`. Since only the caller's own charts are ever compared, the
  comparison result labels the target “của bạn / yours”; the column remains for the saved-charts list.
- **UI (step 3).** Below the save panel a **“So sánh lá số”** panel offers a `<select>` of the
  caller's **own** saved charts and a **So sánh** button; the result renders a plain-language
  **verdict headline** (no percentage), a **Điểm tương hợp** list (green) and a **Điểm xung khắc**
  list (accent), plus the
  AI **Luận giải** and an expandable **Luận giải chi tiết** (đại-vận-based deep reading, fetched from
  `/api/compare/detail` on first expand and cached) when luna is on. Signed out, it shows a sign-in
  prompt (same top-level `/auth/login` break-out as saving); with nothing else saved yet, it shows an
  empty note. The picker re-labels on a language switch and preserves the selection. A ghost
  **“Làm mới”** button (`#fr-refresh-compare`) sits next to **So sánh** and appears only once a
  comparison with an AI reading is on screen: re-running the same pair is otherwise served from the
  cache, which is exactly the point — the reading loads instantly the second time, and re-rolling it
  is an explicit, deliberate press.

## Environment variables

The reading uses the shared luna credentials; the chat's voice dictation reuses those **and** the
platform's Azure Speech; saving reuses the platform database and Google OAuth. The **only** variables
this app introduces are the ACS **email** pair for the share-by-email panel. All are read server-side.
The `*_BACKUP_*` trio is optional — without it the app behaves exactly as it did before the failover
existed, and with it a main-resource outage costs nothing.

| Variable | Purpose | Set where |
| -------- | ------- | --------- |
| `AZURE_OPENAI_LUNA_ENDPOINT` | luna v1 Responses endpoint | `.env`, App Service |
| `AZURE_OPENAI_LUNA_KEY` | luna api-key | `.env`, App Service |
| `AZURE_OPENAI_LUNA_DEPLOYMENT` | luna deployment name | `.env`, App Service |
| `AZURE_OPENAI_LUNA_BACKUP_ENDPOINT` | **Failover** luna endpoint — a different Azure resource in a different subscription, used only when main luna cannot answer | `.env`, App Service |
| `AZURE_OPENAI_LUNA_BACKUP_KEY` | failover api-key (its own key, deliberately not main's) | `.env`, App Service |
| `AZURE_OPENAI_LUNA_BACKUP_DEPLOYMENT` | failover deployment name (`gpt-5.6-luna`, the same model) | `.env`, App Service |
| `AZURE_SPEECH_KEY` / `AZURE_SPEECH_REGION` | Azure Speech, for the chat's server-token voice dictation | `.env`, App Service |
| `DATABASE_URL` (or the Azure `*_CONNECTIONSTRING` shapes) | saved-charts storage **and the reading cache** (`fate_reader_readings`) | `.env`, App Service |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | platform Google sign-in for saving | `.env`, App Service |
| `ACS_EMAIL_CONNECTION_STRING` | ACS **email** resource (verified sender domain) for the share-by-email panel — **not** the MeetingApp chat/calling resource | `.env`, App Service |
| `ACS_EMAIL_SENDER` | the verified sender address emails are sent from | `.env`, App Service |
| `ACS_EMAIL_BACKUP_CONNECTION_STRING` | a second ACS email resource, used when the primary fails to accept or deliver | `.env`, App Service |
| `ACS_EMAIL_BACKUP_SENDER` | the backup resource's **own** verified sender — a sender is verified per resource, so this pairs with the line above and the primary's address will not work here | `.env`, App Service |
| `FATE_READER_NEW_FRAMEWORK` | which **pipeline** computes the astrology. Off by default. | `.env`, App Service |
| `FATE_READER_USER_READING_UI` | which **presentation** is shown — the overview-first reading (`USER_READING_MODE`) or the existing technical one. Off by default. Presentation only: it cannot change a reading, and it is deliberately a separate variable from the line above so a layout change and a semantics change can never look the same from outside. | `.env`, App Service |

The luna and Azure Speech credentials are already on the App Service, so the reading and the chat's
server-token voice dictation work in production out of the box. Saving lights up wherever the database
and Google OAuth are configured; when either is missing the feature simply hides itself. The
**birth-input and save-name** mics still need **no** server configuration — they are a pure browser
capability; only the improved **chat** dictation uses the server (Azure Speech + luna), and it falls
back to the browser recogniser when those are off.

**PDF export introduces no variable at all** — it is a pure code capability. What it does add is a
runtime dependency, `fpdf2==2.8.7` in `webapp/requirements.txt` (which pulls in Pillow and fonttools),
plus the two committed DejaVu font files it embeds. It is therefore configured by *deployment*, not by
environment: if either the package or a font file is missing, `config.pdf` is false and the panel
hides itself.

## Degradation matrix

| Condition | Effect |
| --------- | ------ |
| luna unconfigured / unreachable | `/config` `ai:false`; reading buttons + chat hidden; a note explains it; the computed chart still renders fully. AI routes (`/api/interpret`, `/api/interpret/group`, `/api/aspect-detail`, `/api/dai-van`, `/api/chat`) return 503/502, never 500. `/api/dai-van/periods` is unaffected — it never calls the model. `/api/translate` returns the glossary-only map, so the English board keeps its structural terms in English and any remaining proper noun falls back to Vietnamese. `ai` is now true when **either** main luna or the backup is configured, so only losing *both* reaches this row. |
| Main luna resource down — rotated key (401), deployment gone (404), region out (5xx), dead socket | **The backup Luna deployment serves instead** (`AZURE_OPENAI_LUNA_BACKUP_*`, a different resource in a different subscription), so the reader gets a normal reading. Logged at warning on every such call, because a silent backup makes a main-resource outage invisible. Main then goes into a 120s cooldown so the next reading does not pay its wire timeout again; main is still tried second, and one success clears the cooldown. Not applied to `400`/`413`/`422` (our request is wrong — the backup rejects it identically) or to an empty/`incomplete` reply (a token-budget fault). |
| Backup unconfigured and main down | Exactly the pre-failover behaviour: the section reports its error, the chart still renders. The error reported is always main's. |
| Reading cache DB down / unconfigured | The `fate_reader_readings` cache falls back to the in-process LRU tier (still instant within a process), and failing that to generating on demand — i.e. exactly the pre-cache behaviour. Warming is best-effort and no-ops when the reading is already cached or luna is off. A cache failure never surfaces to the reader and never 500s. |
| Aspect summary loaded, detail failing | Each aspect card shows its summary regardless; if expanding one fails to fetch its deep reading the card shows a localised note in place and stays usable, and other aspects are unaffected. Details are fetched only on expand, warmed in the background once the last summary group has been asked for, and cached server-side (per chart+aspect+lang) plus per aspect in `state.aspectDetails` for the session. A failed reading is not cached, so a retry can succeed. |
| One summary group fails (slow/busy model, a dropped connection) | Only that group's 2-3 cards are lost: the slot shows a localised message and a **"Thử lại phần này"** button, the summaries already on screen stay, and the panel still counts as loaded (so Làm mới and the section pickers work). Retrying re-fetches just that group at watching-the-screen priority. Verified by breaking the connection mid-load: 6 cards survived, 2 parts offered retries, one retry restored its 3 cards in the right order. |
| A retry is still in flight when the panel is reloaded | Each run of a panel takes a generation number (`state.aspectsRun` / `daiVanRun`) and every handler drops out if it is no longer the current run — so a held-open retry cannot render pre-refresh text into the panel that replaced it. `insertAspectCard` also replaces a card for the same aspect rather than adding a second one. Verified by holding a retry open across a "Làm mới": 11 cards, no duplicates, no stray failure notes, buttons re-enabled. |
| A group's request rejects for an unexpected reason | The panel still settles: the completion handler counts a rejection as a settled group, and a non-fallback rejection reaching the top calls `finish()`. Without that the Load/Làm mới buttons stayed disabled for the session and `restoringProgress` stuck true, which silently stops every progress save. |
| A malformed chart is posted by hand | Every reading route catches `_CHART_ERRORS` (`AttributeError`, `IndexError`, `KeyError`, `TypeError`, `ValueError`) around the model call as well as validating the shape, so a `daiVan` of non-dicts is **400 `invalid_request`**, never a 500 with a traceback. |
| Model busy (429) or a 5xx from luna | `llm._respond` backs off and retries twice (honouring `Retry-After`, else 1.5s/3s, inside a bounded budget), then **fails over to the backup Luna deployment** if one is configured; the client retries once more on a 502/503/504 or an aborted connection. Only a failure of *both* resources reaches the reader, and then only as that one section's error. |
| Grouped route missing (an older server) | The client falls back to the whole-panel `/api/interpret` automatically on a 404/405, with a timeout that actually covers the call. The reader loses the progressive fill-in, nothing else. |
| `/api/dai-van/periods` fails or the overview does | The two are independent: the periods are pure maths (no model), so a failed overview leaves the full, expandable period list on screen with a note where the overview would be, and a failed periods call still gets the list back from the overview response. |
| English UI, chart just cast | The board renders immediately in Vietnamese, then `/api/translate` fills in English proper nouns/prose in place (a few seconds cold, ~1–2s once the process's star vocabulary is cached). A translate failure leaves the Vietnamese board untouched — never an error to the user. |
| Browser without `SpeechRecognition` | The **birth-input and save-name** mics hide (a hint tells the user to type). The **chat** mic still works whenever `/config` `voice` is true (the Azure server-token path doesn't need `SpeechRecognition`); it hides only when Azure voice is also off. Everything else works. |
| Chat voice: Azure Speech or luna unconfigured | `/config` `voice:false`; the chat mic falls back to the browser `SpeechRecognition` where available, else hides. `POST /speech/token` → 502/503 and `POST /api/voice` → 503/502, never 500. |
| Chat voice: luna unreachable after recording | `/api/voice` fails, so the client drops the **raw transcript** into the chat box (never losing the dictation) and shows a localised error note. |
| Mic permission denied / no speech / network error | The voice status line shows a specific, localised message; the fields stay editable by hand. |
| Invalid birth data | `/api/chart` → 400 with a message localised to `lang`; the input step shows it inline. |
| `viewYear` omitted | The lưu tinh (and `viewYear` block) default to the current civil year. |
| Transient network blip / server restart while casting | `castChart()` retries the idempotent cast up to five times with an 8s per-attempt timeout and exponential backoff, so a stalled request is abandoned and retried quickly and a few seconds of server unavailability is survived; `postJSON` never lets a non-JSON error body reject as a raw "connection error". Only a persistent failure shows `err.conn`. |
| Signed out | Save panel shows a sign-in prompt; saved-charts list is hidden. Casting, reading and export all work. `/api/saved` → 401. The compare panel likewise shows a sign-in prompt; `/api/compare-targets` and `/api/compare` → 401. |
| ACS email unconfigured / send fails | `/config` `email:false`; the **share-by-email** panel is hidden entirely, on the technical page (`#fr-share-panel`) and in `USER_READING_MODE` (`#fru-share`) alike. `/api/share-email` → 503 `unavailable` when unconfigured, 400 `invalid_request` on a bad recipient address, 502 `mail` on an ACS failure — never 500. A malformed or oversize chart attachment is dropped silently and the text still sends. Everything else is unaffected. |
| luna off but comparing | The comparison still returns its deterministic qualitative breakdown (verdict + harmonies/conflicts); only the AI `analysis` narrative and the expandable **Luận giải chi tiết** are omitted (empty / `/api/compare/detail` → 503), so the compare panel drops just those AI blocks. |
| PDF renderer unavailable (fpdf2 or a font file missing) | `/config` `pdf:false`; the **Xuất file PDF** panel is hidden entirely, on the technical page (`#fr-pdf-panel`), in `USER_READING_MODE` (`#fru-pdf`) and under `READING_STRUCTURE_V2` (`#frv2-export`) alike — the V2 page reads `/fate_reader/config` on boot and a capability it cannot confirm stays off rather than being guessed. `/api/export-pdf` → 503 `unavailable`, 400 `invalid_request` when nothing was picked, 502 `pdf` on a render failure — never 500. A chart image that cannot be decoded is dropped and the text pages still render. Independent of ACS, so email sharing is unaffected either way: an emailed reading simply arrives with `pdfAttached:false` and its covering note alone. |
| Web Share unavailable (most desktop browsers, an old WebView, or a frame denied `web-share`) | `canSharePdf()` is false, so the **Chia sẻ file PDF** and **Tải về máy** buttons never appear and `exportPdf()` downloads the file exactly as it always did ("Đã tải file PDF về máy."). A share that is *offered* and then fails on a deliberate tap also falls back to the download and says so ("Không mở được bảng chia sẻ…"); a sheet the reader simply closes (`AbortError`) is not an error and leaves the button ready. |
| Database down or unconfigured, or Google OAuth unconfigured | `/config` `save:false` (and `auth:false` if OAuth is off); the save panel, saved-charts list **and the compare panel** hide entirely. Saving and comparison routes return 401/503, never 500. Everything else — casting, reading, export — is unaffected. |
| Reading-progress save fails, or chart isn't a saved profile | Progress is auto-saved only for a signed-in user's **saved** chart (`loadedSavedId` set); an unsaved cast tracks nothing. A failed `PUT /api/saved/<id>/progress` (503/404) is swallowed and never disturbs the reading — the reader just opens sections by hand. A NULL/legacy/corrupt `progress` value loads as empty, so pre-feature charts resume cleanly and start recording on first open. |
| The basis appendix cannot be built | It is the only part of the reading that may be missing without anything else changing. On the web the `<details>` block shows a localised "chưa lấy được" note and the reading above it is untouched; in the PDF `_basis_section()` returns `None` and the export renders exactly as before. The appendix is derived from records that already exist, so it never blocks generation, and it never calls the model. |
| The canonical fact layer or the synthesis brief fails to build | Both are wrapped in `llm._chart_brief`, logged, and skipped — a brief must never fail to build. The model then reads the chart without the locked fact table, so the persona's "you are the last stage" rule and the post-hoc `validate_narrative` gate are what still hold the line. |

## Known gaps / non-goals

- The chart now casts the twelve palaces (correct nghịch direction), fourteen chính tinh **with độ
  sáng (brightness)**, the phụ tinh (incl. Địa Không/Kiếp, Hỏa/Linh, Thiên Mã), Tứ Hóa, the three
  twelve-star cycles (vòng Tràng Sinh, Thái Tuế, Bác Sĩ — all three now in a consistent direction),
  Tuần & Triệt, cục, đại vận (also surfaced per palace as `daiHan`), the Tứ Trụ / bát tự and a
  bát-tự-based ngũ hành. It also now places **~40 minor sao lẻ** (Đào Hoa, Hồng Loan, Thiên Hỷ,
  Thiên Khốc, Thiên Hư, Long Trì/Phượng Các, Cô Thần/Quả Tú, Thiên Hình, Thiên Diêu, Tam Thai/Bát Tọa,
  Ân Quang/Thiên Quý, and the rest — see the star list above), the **lưu tinh of a viewing year**
  (`viewYear`, `kind:"lưu"`, `L.`-prefixed), **cân lượng** (bone weight), **sao chủ Mệnh/Thân** and the
  **lai nhân cung**, all verified zero-mismatch against the Đinh Mão / giờ Tỵ reference chart from
  tuvi.vn. It does **not** yet compute tiểu vận within a đại vận or tiểu hạn for a specific year — so
  the lưu layer covers annual (lưu niên) stars but not the finer tiểu-hạn month/day breakdown. The
  Canh-year Tứ Hóa follows one common school; other schools differ. The Hỏa/Linh direction (Hỏa thuận,
  Linh nghịch by the hour) matches tuvi.vn and the reference chart; some schools instead key Linh Tinh
  off âm-dương/gender (which for an âm-year female would send it thuận) — a known school difference,
  left as tuvi.vn has it so the chart stays verifiable against that reference.
- The chart is **pure deterministic maths, not an LLM** — an-sao and bát-tự rules are exact and
  reproducible, so casting the chart and tallying ngũ hành must never be delegated to a model (which
  cannot be trusted to place stars or count elements reliably). luna is used **only** to *interpret*
  the already-computed chart. This separation is the whole reason `/api/chart` never needs the network.
  **Corollary, learned the hard way: anything derived that a reading needs must be computed here too.**
  The đại vận tứ hóa, vô chính diệu / mượn sao and the lưu-niên coincidences were all *derivable* from
  the chart but not *stated* in it, so the model derived them — and got the đại vận set wrong for
  every period. The engine now also states the rotated `palaceByVan` / `palaceByYear` names and the
  Lưu Mệnh overlay, so a reading does not accidentally use natal palace names for a vận or year — and
  the same lesson applied twice more: the **Lưu Mệnh focus block** and the **cách cục list** are both
  things a reading could in principle have derived from the star positions and reliably did not. A
  lưu Kình Dương on Ngọ is textbook *Mã đầu đới kiếm* and went unmentioned on every pass, and the
  year's tensest palace kept being demoted to a health footnote because its natal label said Tật Ách.
  Both are now stated, with the lưu layer marked lighter than the natal one.
- **The độ sáng table is pinned to one source, and single cells are never re-tuned.** `_BRIGHTNESS` is
  one 14×12 table taken from **Vân Đằng Thái Thứ Lang, *Tử Vi Đẩu Số Tân Biên*** and declared as
  `VI_THAI_THU_LANG_v1.0` with `brightnessFallback: "none"`; it is the same table the reading is told
  to quote verbatim. Individual cells do differ between printed schools — Tham Lang at Dần is Đắc here
  where several Vietnamese tables print Bình, and Thất Sát at Ngọ is Miếu here where they print Vượng
  — but these are *school* differences, and changing single cells piecemeal is precisely how the table
  stopped matching any one source last time: three Trung Châu cells (Thái Dương Sửu, Thái Âm Sửu,
  Thái Âm Tý) had been reasoned in from doctrine rather than read off the pinned column, so the engine
  declared one table and used two. They are corrected, `BRIGHTNESS_ANCHORS` locks them, and
  `check_fate_reader.py` fails the build if any of them moves back.

  **A grade that belongs to another school belongs in another preset**, complete and with its own
  ruleset id — never patched into this one. Remaining work is provenance depth, not content: pinning
  `brightnessSource.edition` to a specific printed edition and page range, which `editionStatus`
  discloses is not yet done.

  What is also closed is the silence: the engine declares the hybrid outright (`tableMix`, and the
  ruleset is now named `FR_VI_HYBRID_VDC_TTL_2.0` rather than implying a pure Vietnamese ruleset) and
  reports,
  per chart, the cells where the two tables are known to disagree (`brightnessVariance`, shown in the
  brief and as its own summary card, engine grade first and the other school's marked as comparison).
  **That list covers only cells this codebase can point at, not the whole table** —
  `brightnessVarianceCoverage` says so, and completing it is part of the same edition-pinning work.
- **Thiên Lương hóa Lộc is flagged, not yet re-polarised.** Under the declared Trung Châu / Vương
  Đình Chi table it is generally read as unfavourable — an ấm tinh carrying Lộc turns favour into
  duty and thị phi — and the reading used to take it as plain good fortune. The engine now attaches a
  caveat on every layer it appears in, with the chart's own context. Going further and inverting the
  interpretation would move a load-bearing conclusion on any chart that has it, so it is left as a
  disclosed caveat until someone who knows VĐC confirms the polarity.
- **The Tứ Hóa table is disclosed but not selectable.** Ruleset `1.2` makes the three contested stems
  one school's throughout (Trung Châu / Vương Đình Chi) and returns the other column on the chart as
  `tuHoaVariance`, so nothing is hidden — but a reader whose teacher uses Tả Phụ for Nhâm still cannot
  *switch* the engine to that table. Doing so means a table parameter threaded through `build_chart`,
  the API, saved charts and the cache key, and a saved chart must record which table it was cast
  under. That is the natural next version, not a patch.
- **The strength ruleset takes the month branch's element as the season's ruler, so the four Thổ
  months put Thổ at vượng.** The tứ-quý reading — treating Sửu, Thìn, Mùi and Tuất as the tail of the
  preceding season rather than as Thổ's own — is a real school and `BAZI_STRENGTH_CANONICAL_v1.0`
  does not implement it. Nor does it weight tàng can by bản khí / trung khí / dư khí, weight pillar
  position, or consider branch hợp/xung/hóa. All four are written into `RULESET_SOURCE` rather than
  left as unstated assumptions, because the point of the layer is that a verdict can be traced to a
  rule and argued with. Changing any of them means shipping `v1.1` with its own review, not editing
  the locked tables — and the gates are deliberately boolean rather than a weighted score, since a
  score would track whichever parameter set was chosen (measured: Kim and Thổ on the reference chart
  swing 5.5× to 2.07× on the residual-khí weight alone).
- **The strength layer will decline to make a claim rather than guess.** Two subjects two ranks apart
  produce the pair lock; anything closer produces silence, and silence is the correct output when the
  evidence does not separate them. On the chart that raised this, that means the reading no longer
  says "Tỷ Kiếp vượng, Tài nhược" at all — both are thiên vượng. A reader used to seeing that line
  will notice it is gone; it was never proven.
- Voice parsing is best-effort on the browser transcript; the confirm step exists precisely so the
  user fixes anything misheard.
- Interpretation quality depends on luna; the app never invents stars — it feeds the model only the
  computed chart.

---

## The zyzy audit — A1–A10, and the seam the whole class of defect lived in

An external AI audit of the reading for **nữ, 06/05/1987, giờ Tỵ, viewed 2026** (ruleset
`FR_VI_HYBRID_VDC_TTL_2.1`) filed ten technical defects. Regenerating the fixture and dumping the
canonical layer settled the important question immediately, and it is worth stating first because it
determined the whole shape of the fix:

> **Every canonical table was already correct. Every defect was a consumer.**

The 33–42 đại vận under can Quý really does produce Lộc Phá Quân / Quyền Cự Môn / Khoa Thái Âm / Kỵ
Tham Lang; natal Mệnh really is at Tý and Nô Bộc at Tỵ; the lục hợp registry really does hold all six
pairs including Thìn–Dậu; `relations_among([Hợi, Mão, Mão])` really does refuse to complete the Mộc
cục. What was missing was anything checking the **seam** between a correct fact and the sentence
quoting it — so patching sentences would have fixed nothing, and the refactor went into the seams.

### The findings

| # | Issue | Status | Root cause |
| - | ----- | ------ | ---------- |
| A1 | Hóa Quyền Cự Môn read as Hóa Khoa Cự Môn | **CONFIRMED** (consumer) | The chart carries Hóa Khoa Thiên Cơ, Hóa Kỵ Cự Môn and Hóa Quyền Cự Môn **all at Mão**, so every word of "Hóa Khoa Cự Môn" is on the board and only the *pairing* is invented. Nothing owned the join, so prose could make it |
| A2 | "Mệnh gốc tại Tỵ" | **CONFIRMED** | `_strip_tones("Tý") == _strip_tones("Tỵ") == "ty"`, and `_palace_frame_violations` resolved a written chi by scanning `BRANCH_NAMES_VI` for the first tone-equal entry — which is **always Tý**. A correct "Nô Bộc gốc tại Tỵ" was therefore checked against the palace at Tý, found to be Mệnh, and reported as a frame error whose suggested repair is the sentence that shipped |
| A3 | Branch relations inconsistent between consumers | **CONFIRMED** | The four Bát Tự pillar branches were **not canonical anchors**, so no fact existed for "what is Mùi to the tứ trụ?". With no canonical answer the narrative supplied one, and "Mùi không có quan hệ với Mão, Tỵ" is what it supplied |
| A4 | Duplicate Mão counted as a complete tam hợp | **CONFIRMED** (as a missing API) | `relations_among` was already right, but nothing exposed *group completion over a given context*, so a consumer asking the pair-level question had no way to ask the group-level one |
| A5 | Natal and annual Kình–Đà mixed | **CONFIRMED** | Both flank facts were correct (natal flanks Ngọ, annual flanks Tỵ). `_giap_violations` allowed any palace name the resolver returns for the flanked chi **on any layer**, and Ngọ *is* the 2026 Lưu Mệnh — so the sentence passed. The invariant `left_star.layer == target.layer == right_star.layer` was nowhere |
| A6 | Dần–Ngọ–Tuất mixing NATAL and ANNUAL | **CONFIRMED** | The triad fact was emitted with no record of which board each participant came from, so a true geometry became a synthesis licence by default |
| A7 | Lục Hợp manifest missing Thìn–Dậu | **CONFIRMED** (report, not registry) | `reading_basis` built its rule list purely from `appliedTo` — i.e. **matches** — and printed it under a caption that reads like a definition. Thìn–Dậu is absent from this board, not from the table |
| A8 | Rule ledger incomplete | **CONFIRMED** | Same cause as A7: one hybrid list, no separation between applicability and use |
| A9 | 23–32 tuổi given as both 2010–2020 and 2009–2018 | **CONFIRMED** | Three consumers, three arithmetics — `birth_year + age − 1`, `birth_year + age`, and the Bát Tự decimal-age floor — with no type that could be asked which was right |
| A10 | Provenance still `SOURCE_PENDING` | **CONFIRMED** | Two modules are legitimately pending, and there was **no release gate at all**: nothing distinguished a build entitled to call itself audited from one that was not |

### What the fix added

- **`periods.py` — `PeriodRef`.** One source for every age→year span. `TUVI_DECADE` is tuổi mụ
  (`birth_year + age − 1`); `BAZI_LUCK_PILLAR` is decimal solar-term age; **an eleven-year Tử Vi
  decade cannot be constructed**, which is the only way to stop it being rendered. 23–32 tuổi is
  `2009–2018`, ten ages and ten years, everywhere.
- **The relation registry states its own contract.** `GROUP_COUNTS` (6/6/4/6/7/6 = 35),
  `REGISTRY_VERSION`, `registry_hash()` and `registry_manifest()`. A cache key that omits the hash
  cannot survive a doctrine edit; the audit asserts the counts, so a missing group is a failure
  rather than a short list.
- **Pair membership and group completion are two APIs.** `resolve_pair_relations(a, b)` answers
  membership; `resolve_group_status(group_id, context)` returns a `RelationGroupMatch` with
  `present_distinct`, `multiplicity`, `missing` and `completion_status`. **`COMPLETE` iff
  `set(members) ⊆ set(present_distinct)`** — multiplicity is reporting only, so Hợi + Mão + Mão is
  `PARTIAL, missing [Mùi]` and `participant_occurrences >= 3` is unwritable.
- **The Bát Tự pillars are canonical anchors, and `canon.pillar_relations(chart, branch)` is the
  answer that did not exist.** It returns every code covering each pillar pair plus each group's
  completion over *the tứ trụ context*, and `isEmpty` — the only thing that licenses the words
  "không có quan hệ".
- **Every relation fact carries its layers.** `layerSignature`, `commonLayers`, `mixedLayer`; a
  mixed triad is kept as a **geometric diagnostic** (`diagnosticOnly: true`) and
  `MIXED_LAYER_SYNTHESIS = DENY` refuses it for synthesis unless a rule declares a genuinely
  cross-layer `allowed_layer_signature`.
- **`canon.transformation_label(fact)` is the only thing allowed to join a hóa to a star**, built
  from `transformation_code + star_id`; `transformation_label_with_layer` adds the cycle, which this
  chart needs because Cự Môn carries Kỵ natally and Quyền in the decade.
- **`canon.report_snapshot(chart)`** — one immutable, content-addressed
  `ReportCalculationSnapshot` (`snapshotId`, `inputHash`, ruleset + relation + source registry
  hashes, all facts, the release status). `snapshot_cache_key` embeds the registry version and hash.
- **The appendix is two lists, labelled.** `ruleDefinitions` is full applicability (all six lục hợp,
  Thìn–Dậu included) and is chart-independent; `relationMatches` is what this board matched, each
  entry carrying its `factId`. They may not be merged.
- **`report_status()` is the release gate.** `AUDITED` **iff** `SOURCE_PENDING.count == 0`, with no
  override; this build is `DRAFT_UNVERIFIED_SOURCE` because `FR_AN_SAO_CLASSICAL_v1.0` and
  `FR_TUAN_TRIET_MODIFIER_v2.0` are not yet locked to an edition and page. Inventing an author to
  clear the count is the failure the gate exists to make visible.
- **Seven new narrative violations**, each keyed to a filed defect:
  `TRANSFORMATION_PAIR_NOT_A_FACT` (A1), `ANCHOR_BRANCH_MISMATCH` (A2), `FALSE_NO_RELATION` (A3),
  `RELATION_GROUP_NOT_COMPLETE` (A4), `GIAP_LAYER_MISMATCH` (A5), `PERIOD_SPAN_MISMATCH` (A9) — plus
  `synthesis.branch_from_text`, which **refuses** an ambiguous tone-stripped chi rather than
  guessing, and is what closed A2 at its root.

### Evidence

`tools/check_fate_reader.py` §26 holds the whole of Part C: every named unit test, the ten filed
sentences (each must be rejected with its own code) and the six corrected ones (each must pass
byte-clean), the **ten mutations** of §C4 — each of which must break at least one check — and a
synthetic corpus covering all twelve branches, all six codes, all three completion states, and
one/two/three occurrences, so nothing above is true only for one birth date. No check is keyed on a
birth date, a name or a filename.

`tools/fate_reader_audit_artifacts.py` writes `canonical_facts.json`, `approved_claims.json`,
`execution_trace.json` and `snapshot.json` for the fixture, so two builds are compared as facts
rather than as PDFs — which is what the original audit had to do, and why it took ten findings to
describe two underlying causes.

### Still open

- **A10 is not closed and cannot be closed in code.** Two modules need a real edition and page
  number. The gate now reports it honestly instead of the build claiming an audit it has not had.
- Mixed-layer *reading* remains unavailable rather than merely unlicensed: no named cross-layer rule
  exists yet, so `NO_SYNTHESIS_RULE` is the answer for combinations like natal Dần + annual Ngọ +
  natal Tuất. That is the intended default, but a school that wants those readings needs a rule with
  a source, tests and its own conclusion scope.
- The narrative model still receives rendered fact lines rather than protected tokens
  (`[[TRANSFORMATION:tf_502]]`, B6's stricter form). The validators above make a wrong label a build
  failure, which closes the defect; token substitution would make it unexpressible, and is the next
  step rather than a completed one.

## The release audit — claim tokens, clean room, oracles and the gate

The round after A1–A10 asked six things of the pipeline. The last item of the previous section said
token substitution "is the next step rather than a completed one"; this is that step, plus the
acceptance machinery around it. Everything below is checked by `tools/check_fate_reader.py` §27 and
reproducible from `tools/fate_reader_cleanroom.py` and `tools/fate_reader_audit_artifacts.py`.

### 1. Reverse parsing: what went, what stayed, and why

**The claim path has none.** A technical clause is now engine-authored, carried by a
`[[CLAIM:claim_id]]` token and substituted by `claims.ClaimSet.render`, so there is nothing to read
back. `claims.py` is asserted to contain no `branch_from_text` and no `_strip_tones(` outside its
docstring.

What was a *loop* — engine → brief → model prose → `validate_narrative` **reads the prose back** to
work out which claims were made — is now one-directional. That loop was the defect, not its regexes:
it could only ever be as good as its ability to re-derive intent from Vietnamese, it deletes a correct
sentence when it guesses wrong (which is exactly why `branch_from_text` refuses the Tý/Tỵ pair rather
than picking one), and every clause it failed to recognise shipped unchecked.

| Site | Verdict | Why |
| ---- | ------- | --- |
| `synthesis.branch_from_text` (4 call sites) | **kept** | No longer on the claim path. It backs the prose validator only, and it already refuses the ambiguous Tý/Tỵ pair instead of guessing. |
| `synthesis.validate_narrative` and its 32 tone-strip / 32 prose-regex sites | **kept** | Defence in depth over *model-authored connective prose*. A token layer cannot stop the model typing a technical word of its own accord — only detect it. What changed is that this is no longer the only thing between a wrong claim and a reader. |
| `synthesis._palace_frame_violations`, `_PALACE_ALT` (7 sites) | **kept** | Same reason. Deliberately conservative: it trusts only two anchors, because a wrong flag deletes a correct sentence. |
| `render.py` (4 sites) | **kept** | Structural, not semantic — it asks whether a block has a premise, never what the block *claims*. |
| `claims.unclaimed_technical_terms` | **new, and the only prose inspection this layer owns** | Set membership over protected terms, run on the **unrendered** text. It does not try to understand a sentence; it asks whether a protected term stands outside a token. |

The list is not prose in a commit message: it is `_REVERSE_PARSING_KEPT` in the check suite, and a
check asserts every named site still exists and still carries a reason. A stale entry fails, because
an entry that describes deleted code claims a decision was reviewed when it was not.

### 2. The claim layer — `webapp/fate_reader/claims.py`

```
canonical facts ─┐
                 ├─► approved claims ─► [[CLAIM:id]] ─► ClaimSet.render ─► narrative
synthesis records┘        │
                          └─► rejected claims (violation_code, fact_ids, layer_signature, reason, section)
```

- **One clause, one `claim_id`.** A token expands to exactly one `ApprovedClaim`, which carries its
  `fact_ids`, `rule_id`, `source_ids`, `layer_signature`, `section` and `snapshot_id`. A technical
  clause traces back through a single hop rather than through a regex's opinion of it.
- **Content-addressed ids** (`c_<sha256[:10]>` over kind + key), not sequential. Sequential ids
  renumber the whole document when one fact appears, which makes two builds impossible to diff — and
  diffing two builds is the entire point of the artefacts.
- **Eight kinds**, covering the six things the audit says the model may not write plus voids and
  synthesis: `STAR_POSITION`, `TRANSFORMATION`, `PALACE_LAYER`, `BRANCH_RELATION`, `PERIOD_SPAN`,
  `FLANKED_BRANCH`, `VOID_POSITION`, `SYNTHESIS`. The fixture yields 151 approved claims.
- **The renderer is deterministic and total.** An unknown id is not left in place — a stray token
  would print `[[CLAIM:…]]` to a reader — it is removed and reported as
  `UNKNOWN_CLAIM_TOKEN`.

### 3. `rejected_claims.json` — a refusal is a record, not an absence

"No bad sentences" and "no sentences" look identical from outside, so every refusal carries all six
required fields and, where one exists, `replacedBy`. The fixture produces **32** refusals:

| `violationCode` | n | What it refuses |
| --------------- | - | --------------- |
| `CROSS_LAYER_CANCELLATION` | 18 | a natal hóa and a decade/annual one cancelling each other |
| `UNLICENSED_SYNTHESIS` | 8 | a conclusion joining two or more facts with no named rule |
| `MERGE_REFUSED_SEPARATE_READ` | 2 | a contested combination whose canonical state is "read apart" |
| `RELATION_GROUP_NOT_COMPLETE` | 2 | "the trine is formed" when only two of three branches are present |
| `SOURCE_NOT_EDITION_LOCKED` | 2 | the release gate, as claims — see §6 |

**The two-way test.** 12 of the 32 name a `replacedBy`, and the check asserts that replacement exists,
is approved, is **non-empty** and renders to its own text. Deleting the paragraph satisfies "the bad
sentence is gone" and fails this.

### 4. Clean-room acceptance

`tools/fate_reader_cleanroom.py` wipes every module-level cache and the output directory, then
regenerates twice **in two fresh interpreters** — clearing caches in one process cannot prove that an
import-time computation is not carrying state — and compares thirteen semantic keys:

```
ok  snapshot_id             09cf33d8d79427dc
ok  input_hash              da465c49146b2a67
ok  canonical_facts_hash    f9b9164aa3d3acc7
ok  approved_claims_hash    8a850d4d486acc08
ok  rejected_claims_hash    3ceea136c299abf0
ok  relation_registry_hash  5989e7e007eb6519
ok  source_registry_hash    86bf7db827e3a6fb
ok  ruleset / version       FR_VI_HYBRID_VDC_TTL_2.1 / 2.1
ok  report_status           DRAFT_UNVERIFIED_SOURCE
ok  claim counts            151 approved / 32 rejected
ok  pdf_doc_hash            e624ffcd593df9e2
CLEAN-ROOM: identical
```

`rejected_claims_hash` is in the gate on purpose: a refusal set that drifts between builds is a gate
that lies. **The PDF is compared semantically, not by bytes** — `fpdf2` stamps a creation date, so two
identical readings produce two different files; the gate is on the document handed to `pdf.build`,
of which the PDF is a pure function, and the binary hashes are reported as information.

### 5. One snapshot, every consumer

Before this round **nothing published the snapshot at all**: `canon.report_snapshot` computed it and
no consumer read it, so "they all use the same body" could only be tested as "they all return 200",
which is what the audit says is not enough. `canon.provenance(chart)` is now the one block —
`snapshotId`, `inputHash`, ruleset id and version, relation registry version and hash, source registry
hash, report status, mixed-layer policy — and it is published by `/api/chart` (`chart.provenance`),
the appendix (`reading_basis.provenance`), the exported PDF's appendix (printed in its ruleset block)
and the audit artefacts. §27c asserts all four agree with `canon.provenance` field by field, and a
mutation that drifts one consumer's snapshot id is caught.

### 6. Independent oracles — `tools/fate_reader_oracles.py`

A test that builds its expectation from `relations.GROUPS` proves that `relations.GROUPS` equals
itself. Every table here was typed from the doctrine and reviewed by eye, the file is asserted to
import nothing from `fate_reader`, and every comparison is an **exact set** — a count still matches
when two rows are swapped.

| Oracle | Content |
| ------ | ------- |
| `BRANCHES` | the twelve địa chi with their ASCII codes, including the Tý/Tỵ → `TY`/`TI` collision |
| `RELATION_GROUPS` | all 35 group ids, plus `DIRECTED_GROUPS` for the seven tương hình cycles |
| `TU_HOA` / `TU_HOA_ALT` | all ten stems, **school-scoped** |
| `PALACE_ROTATION` | the twelve palaces nghịch from Mệnh, checked for all twelve Mệnh positions |
| `PERIOD_BOUNDARIES` | the fixture's đại vận spans, derived from its cục rather than copied |

**Writing the oracle by hand found two of my own errors, which is the point.** The period boundaries
were written as 3–12 only after the first draft said 2–11 from mis-remembering the chart as Thủy Nhị
Cục; and the tứ hóa table was first written with Canh Khoa = Thái Âm (the Bắc phái reading) next to
Nhâm Khoa = Thiên Phủ (the Trung Châu reading) — two schools in one table, which would have failed a
correct engine and might have been "fixed" by changing the engine to match a table agreeing with
nobody. **A tứ hóa oracle that does not name its school is not an oracle**, so the frozen table now
carries `TU_HOA_SCHOOL` and the three contested Khoa cells (Mậu, Canh, Nhâm) are checked against
`TU_HOA_ALT` separately.

### 7. The release gate

`DRAFT_UNVERIFIED_SOURCE` holds. Two modules — `FR_AN_SAO_CLASSICAL_v1.0` and
`FR_TUAN_TRIET_MODIFIER_v2.0` — still lack an edition and page, and the gate is now checked on the
**data** as well as the status string: every cross-layer pair the engine finds must come back
`NO_SYNTHESIS_RULE` and must forbid `cross_layer_cancellation`, no named rule may allow that
conclusion, and the two pending sources appear as `SOURCE_NOT_EDITION_LOCKED` refusals so an auditor
can see which claims hold the gate shut. **No new cross-layer synthesis was added this round.**

### Artefacts

`webapp/audit-artifacts/` is git-ignored build output; regenerate with:

```powershell
cd webapp
python tools\fate_reader_cleanroom.py audit-artifacts        # cleanroom.json
python tools\fate_reader_audit_artifacts.py audit-artifacts  # the five JSON artefacts
python tools\check_fate_reader.py > audit-artifacts\test_log.txt
```

### Still open after this round

- **The shipped narrative path does not yet emit claim tokens to the model.** `claims.py` is built,
  enforced and tested end to end, but `llm.py`'s brief still hands the model rendered fact lines, and
  the old prose validator is still what gates the generated text. The pipeline exists and is proven;
  routing production narration through it is the remaining work, and until that lands the claim layer
  is a parallel guarantee rather than the only path.
- **Claims carry Vietnamese text only.** `ApprovedClaim.text_vi` has no English sibling, so the
  English board would still need the model to render technical clauses itself.
- **`unclaimed_technical_terms` covers hóa names, layer-qualified palace tokens and relation labels.**
  Star names are excluded deliberately (a reading names its stars constantly and correctly); period
  spans and flank phrasings are **not** covered yet and should be.
- **A10 is still not closable in code.** Two sources need a real edition and page number.
- **The brightness table has no frozen oracle.** Five of the app's tables do; that one still checks
  against itself.
- **`rejected_claims.json` is generated for the one fixture chart.** A corpus-wide refusal diff —
  every fixture, every build — would catch a gate that silently stops firing for a whole class of
  chart, and does not exist yet.

### Generating the whole reading as a document

`tools/fate_reader_full_report.py` regenerates one profile end to end — the chart, the eleven aspect
summaries and deep details, the đại vận overview in its declared parts, a detail per readable period,
the audit appendix and the engine's own basis appendix — and renders it through the same `pdf.build`
the export route uses:

```powershell
cd webapp
python tools\fate_reader_full_report.py audit-artifacts
```

Two things about it are deliberate. **The reading is cached to disk per section**, keyed on the
snapshot id: the report is roughly thirty realtime-billed model calls, and a crash on section 28 must
not re-pay for the first 27 — while a chart or ruleset change invalidates the cache rather than
silently serving a reading of a different body. And **a section that fails is written into the
document as a failure**, not dropped: a missing section in a PDF is indistinguishable from a section
the engine had nothing to say about, and this is the artefact someone argues over months later.

The zyzy build is 42 pages over 23 sections. Its audit appendix carries the snapshot id, the registry
hashes, the approved-claim counts and **every** rejected claim with its reason and its sanctioned
replacement, so the document can be checked against the five JSON artefacts without opening them.

## Closing the chain — five seams between the facts and the reader

A second audit filed five defects against the claim pipeline. None was a wrong sentence; every one
was a **seam** — a place where something true could reach the reader with nothing behind it, which is
the only failure this architecture is supposed to make impossible. All five were reproduced before
being fixed, and all five fixes are mutation-tested (`check_fate_reader` §28).

### 1. The snapshot covered one decade; the document rendered twelve

`canon.report_snapshot` called `canonical_facts(chart, period_index)`, and `transformation_facts`
resolved the tứ hóa of **one** cycle. The exported PDF renders every đại vận, each carrying its own
tứ hóa off its own palace stem — so the layer knew 12 transformations while the document printed 48.
Measured on the fixture: **32 of 48 rendered hóa pairs had no canonical fact and therefore no approved
claim.** `Hóa Lộc Liêm Trinh`, `Hóa Khoa Vũ Khúc`, `Hóa Quyền Phá Quân` and `Hóa Kỵ Thái Dương` were
all correct and all unbacked.

The fix is at the schema, not the text: `canonical_facts(..., all_periods=True)` resolves palace
mappings, branch relations and transformations **per rendered period** and merges them by fact id,
and `report_snapshot` uses it whenever no explicit period is asked for. The snapshot now carries
`scope: "REPORT"`, and the fixture goes from 12 transformation claims to 47. Pass an explicit
`period_index` for the narrower per-period identity.

### 2. The renderer cut a paragraph in half to enforce a bound

The filed symptom was a bullet ending `… còn Hóa Kỵ Li` at the foot of page 7, followed by a new
section. The cause was one expression: `return text[:limit]` in `pdf._clean`. A bound on untrusted
input is right; enforcing it by destroying the middle of a sentence — with no ellipsis, no error and
no record — is not.

`_clean` no longer truncates. `_split_long` splits an over-long paragraph at a sentence boundary
(`. ` → `; ` → `, ` → space), so the bound holds and the content survives; splitting a paragraph in
two is a rendering decision nobody notices, cutting one in half is a loss the reader cannot even see.
Hitting `MAX_SECTIONS` or `MAX_LINES` is now reported in `dropped` and `pdf.verify_complete` turns it
into a **BUILD FAIL** rather than a silent deletion.

### 3. Claim ids were hashed from too little payload

`_claim_id(kind, key)` hashed a short key, and cross-layer refusals keyed on `star|hóa|hóa` alone —
so the same star carrying the same pair of transformations in two different palaces produced **the
same id**. Seven collisions in one fixture, each hiding a distinct refusal from an auditor counting
them.

The identity is now the payload an auditor would use to tell two claims apart: **claim type + sorted
factIds + layerSignature + section + rule/violationCode**. And `_dedupe` closes the loop from the
other side: two records with the same id and the *same* payload are one claim and collapse; two with
the same id and a **different** payload raise `ClaimIdCollision` — a hard failure, because that means
the identity is derived from too little again.

### 4. Refusals cited fact ids that existed nowhere

The cross-layer refusals composed their own fact ids —
`f"transformation:{value}@{starCode}@{layer}"` — strings the claim layer invented and no snapshot
contained. Eighteen of them, so `rejected_claims.json` read as eighteen refusals about facts this
chart does not hold, which an auditor cannot tell from a synthetic negative test.

Now every refusal resolves its facts against the snapshot's canonical index and is **dropped if it
cannot**; the containment is asserted by `claims.audit_chain`. Synthetic cases moved to their own
artefact, `negative_test_cases.json`, with an explicit `hypothetical: true` and a note saying they are
not claims about the chart. The two files answer different questions and must not be one file.

### 5. Provenance stopped at the fact

119 of 151 approved claims carried `sourceIds: []` while `canon.FACT_SOURCES` knew the source of
every family. The claim was reading only `detail["sourceId"]`, which most families never set.
`_fact_source_ids` now derives it from the family registry plus the fact's own entry, and a synthesis
claim takes the **union of its facts' sources plus its rule's**. Zero empty `sourceIds` on the
fixture, and a technical claim with an empty one is a build failure.

### The invariant

```
PDF_TECHNICAL_FACTS  ⊆  APPROVED_CLAIMS  ⊆  CANONICAL_FACTS
```

`claims.audit_document(sections, claim_set)` walks the **document that is actually rendered** and
reports every `(hóa, star)` assertion with no approved claim behind it — a non-empty result is a
BUILD FAIL. `claims.audit_chain(claim_set, index)` asserts the other containment for both approved
and rejected claims. Verified against the real 40-page zyzy export: **0 unmapped assertions, 0 claims
outside the snapshot, 0 content lost.**

This is deliberately not a return to reading prose for meaning. `document_transformations` does not
ask what a sentence claims; it asks which members of two closed vocabularies appear adjacent, which
is the one assertion a reader can check against `approved_claims.json` by eye.

### Mutation results — 5/5 caught

| Mutation | Caught by |
| -------- | --------- |
| snapshot narrowed back to one period | `scope là PERIOD, phải là REPORT` + unmapped tứ hóa |
| `_clean` truncates again | paragraph not split; tail missing |
| claim id derived from `kind` alone | `ClaimIdCollision` raised |
| refusal cites a phantom fact | `audit_chain` reports it outside the snapshot |
| `sourceIds` stripped | 5 technical claims with empty provenance |

## Phase 2 — one read model per cung: `PalaceReadingContext`

Every part of a reading that discusses a palace follows the same order:

```
BẢN CUNG → TAM HỢP → XUNG CHIẾU → GIÁP CUNG → TỨ HÓA → TUẦN/TRIỆT
        → VÔ CHÍNH DIỆU / MƯỢN SAO → CÁCH CỤC → TỔNG HỢP
```

Before Phase 2 that order lived in prose — in a prompt, in a template, in the head of whoever wrote
the section — so two sections could read one cung from different ingredients and neither could be
shown to be wrong. `palace_context.py` makes the ingredient list a **data structure**, assembled once
per palace, so Phase 3A's pattern engine and every later reader start from the same board.

```
CANONICAL FACTS  →  PalaceContextBuilder  →  PalaceReadingContext
```

### It is a read model, not a second source of truth

A context holds **fact ids and geometry, never a copy of a canonical value**. No star table, no
brightness table, no relation table; no tứ hóa is recalculated; no palace name is invented (every one
comes from `canon.palace_mapping_facts`, i.e. from `synthesis.palace_map`). A caller that wants a
value resolves the ids against `canon.canonical_facts(chart, …)["index"]` — `palace_context.resolve()`
does exactly that, and reports an unknown id as `{"factId": …, "missing": true}` rather than dropping
it, because a silently shortened list is how a context that has lost a fact goes on looking complete.

A test asserts the absence of copied values: a serialised context may not contain `"brightness"`,
`"stars"` or a star code as data.

### The nine facets, and the five words each may say

Each facet is a `PalaceFacet` — Phase 1's `ContextFacet` with a `provenance` and its `palace_refs` —
and it always carries one of five statuses:

| Status | Means |
| ------ | ----- |
| `PRESENT` | Looked, and found. `fact_ids` says what. |
| `ABSENT` | **Looked, and there is none.** A statement a reader may rely on. |
| `NOT_APPLICABLE` | The question does not arise — mượn sao at a palace that has its own chính tinh. |
| `NOT_EVALUATED` | **Nobody looked yet.** Exactly one facet is here after Phase 2 alone: `pattern_matches`, until Phase 3A's engine runs. |
| `SOURCE_PENDING` | Deterministic placement whose doctrine is not edition-locked. |

`ABSENT` and `NOT_EVALUATED` are the distinction the whole vocabulary exists for, and it is enforced
rather than documented: a facet cannot be constructed without a valid status (`None`, `""` and an
unknown word all raise `FacetStatusError`), and a facet that says `ABSENT`, `NOT_APPLICABLE` or
`NOT_EVALUATED` may not carry fact ids.

| Facet | What it cites |
| ----- | ------------- |
| `self_palace` | the palace-mapping fact, the resident stars, this scope's tứ hóa, any Tuần/Triệt on the cell; `detail` partitions the star ids into chính tinh / phụ tinh / those carrying a brightness grade |
| `tam_hop` | the two cells four either side — **palace geometry**, `geometryType = PALACE_TAM_HOP_GEOMETRY` |
| `opposition` | the one cell six away |
| `adjacency` | the two neighbouring cells — *not* a thế giáp |
| `flank_patterns` | named flanking pairs on this board, else `ABSENT` with a note saying it was checked |
| `transformations` | tứ hóa whose own `layer` **and** `sourceCycleId` match the scope |
| `void_modifiers` | Tuần / Triệt **position only**; `interpretation` is always `null` |
| `borrowed_stars` | the vô chính diệu loan as `BorrowedStarFact` records, else `NOT_APPLICABLE` |
| `pattern_matches` | `NOT_EVALUATED` from the builder; Phase 3A's engine replaces it with the chart-level `pattern_match_id`s this cung takes part in — see [Phase 3A](#phase-3a--deterministic-pattern-detection-patternspy) |

### Four distinctions the structure enforces

**Adjacency is not a thế giáp.** Two cells always sit either side of a cung; a giáp exists only when
a named pair stands in them. So `adjacency` is always `PRESENT` and `flank_patterns` is very often a
checked `ABSENT` — on the audit fixture, 3 palaces are flanked and 9 are checked and are not.

**A tứ hóa belongs to a cycle, not to a cell.** `build_palace_context` takes an explicit `LayerScope`
and filters transformations on the fact's own layer *and* its `sourceCycleId`. A lưu niên Hóa Kỵ
landing on a natal cell stays out of the natal context; injecting one into the builder's fact list
changes nothing, and asking for a natal palace with an annual scope raises `LayerLeak`.

**A borrowed star is not a resident star.** `resident_star_fact_ids` and `borrowed_star_facts` are
separate fields and disjoint by invariant. The detection is the engine's own
(`synthesis.vo_chinh_dieu_sources`) — no second VCD resolver was written — and each
`BorrowedStarFact` carries `source_palace_ref`, `target_palace_ref`, `star_fact_id`, `borrow_rule_id`
and `layer`, so the existing rule (a borrowed star reads the palace's affairs but does not assemble a
cách) can be honoured by Phase 3A without re-deriving it.

**Two things are called "tam hợp".** The Tử Vi palace trine always exists and has no completion
state; the Bát Tự branch tam hợp has `MEMBERSHIP` / `PARTIAL` / `COMPLETE`. `PalaceTamHopGeometry`
and `BaziBranchTamHop` are therefore separate types with no coercion, and `reject_bazi_tam_hop()`
raises a `TypeError` — the same device `layers.py` uses for the two ten-year objects and
`foundation.py` for the two twelve-stage rings.

### Completeness, and why it says `SOURCE_PENDING`

`PalaceContextCompleteness` carries nine booleans and an overall status. Phase 2 expects the eight
required flags `true` and `patterns_checked` `false`. `COMPLETE_FOR_PHASE2` additionally requires
every facet's provenance to be `LOCKED`; while `star_placement_source` and `void_rule_source` are
`SOURCE_PENDING` in the ruleset, every context is honestly `SOURCE_PENDING` — the same open item the
release gate already reports as `DRAFT_UNVERIFIED_SOURCE`.

### The snapshot is referenced, not extended

`NatalPalaceContextSet` holds exactly twelve contexts on twelve distinct cells (refused at
construction otherwise) and every context carries the report's **current** `snapshot_id`. Contexts
are deliberately *not* folded into the snapshot hash — neither are Phase 1's foundation facts — and
the outstanding migration is recorded as
`UNIFIED_SEMANTIC_SNAPSHOT_REQUIRED_BEFORE_AUTHORITATIVE_REPORT_COMPOSITION`. Building contexts does
not move the snapshot, and a test asserts it.

Phase 2 also closed a Phase 1 finding: the Cục → Trường Sinh start table was declared twice, in
`tuvi._TRANG_SINH_START` and `foundation.TRANG_SINH_START`, with identical values. There is now one
table — `foundation`'s, pinned by the frozen oracle — and `tuvi.py` imports it.

### Tests — `check_phase2_palace_context()`

Twelve contexts per chart over the nine-chart corpus, `opposition(opposition(P)) == P` on all twelve
cells, trine symmetry, no self-opposition or self-adjacency, resident stars equal to the canonical
placement, exact Tuần/Triệt facts with their provenance intact and no interpretive word anywhere in
the facet, and a corpus that covers all twelve Mệnh positions, VCD and non-VCD, Tuần and Triệt, a
flank and a checked absence, a palace carrying two tứ hóa, and Tý and Tỵ in one chart with distinct
codes.

Ten mutations (M1–M10, thirteen cases in all) each have to break at least one check: a star fact
filed at Tý whose code says Tỵ, a wrong xung chiếu, a wrong tam hợp partner, an annual and a decade
hóa leaking into a natal context, a promoted borrowed star, a double-counted one, a status-less
facet, `pattern_matches` marked `ABSENT`, `patterns_checked` set true, a duplicated palace and a
dropped provenance. `webapp/tools/fate_reader_phase2_package.py` re-runs them and reports what it
observed — **13/13 killed**, suite green, and a semantic diff against the pre-change fingerprint with
**0 unexpected changes, 0 removed facts, 0 changed facts** across all nine charts.

## Phase 3A — deterministic pattern detection: `patterns.py`

Phase 3A answers **one** question about a cách cục, and is built so it cannot answer the next one:

> Does this structure **exist** on this board?

Not whether it is strong, broken, lucky, worth a sentence, or diminished by a Hóa Kỵ. That is Phase
3B, and the separation is the whole point — a cách that reads `PARTIAL` because a Tuần cut it looks
exactly like a cách that is genuinely missing a star, and no later reader can tell which happened.

```
NatalPalaceContextSet  →  PatternEngine  →  NatalPatternSet  →  PatternMatch ids
                                                             ↘  PalaceReadingContexts reference them
```

### The engine is chart-level, and each cách is matched once

A cách that spans three cung is **one** `PatternMatch` that three palaces reference by id — never
three copies free to drift apart. `PatternEngine` is constructed from the whole
`NatalPalaceContextSet`, so it can only see what Phase 2 already decided: which star facts are
resident, which are borrowed, which cells are flanked, which palaces are vô chính diệu. It never
touches the chart's star placement and therefore cannot develop a second opinion about it.
`NatalPatternSet` refuses at construction to hold two matches for one `pattern_id`.

`with_pattern_matches()` returns a **new** context set carrying the references.
`PalaceContextBuilder` is untouched, so Phase 2's own output still says `NOT_EVALUATED` — which
stays the truth for anyone who only ran Phase 2. `patterns.natal_reading_model(chart)` returns the
joined pair, and is what a Phase 3B consumer should ask for.

### Detection is not qualification, and it is enforced twice

- `PatternMatch.__post_init__` raises `PatternQualificationLeak` for any `qualification_status`
  other than `NOT_EVALUATED`. `QUALIFIED`, `WEAKENED`, `STRONG`, `GOOD`, `BAD`, `BROKEN`,
  `AUSPICIOUS`, `INAUSPICIOUS` are named in `FORBIDDEN_QUALIFICATIONS` so the merge cannot be made
  quietly.
- A match may only rest on the two fact families that describe **where things are** —
  `star_position` and `flanked_branch`. A `void_position` or `transformation` fact id raises
  `PatternGeometryLeak`. A brightness grade travels inside a star fact's `detail`, and this module
  reads star fact **ids** and never their values.

So a Tuần/Triệt, a tứ hóa and a độ sáng are all structurally incapable of changing a completeness.
They are Phase 3B's ingredients, recorded by Phase 2 and left alone here.

### Geometry is typed palace geometry, derived

Frames come from `relations.trine_partners` and `relations.opposite`, not from a list:

| Geometry | Frames | Used by |
| -------- | ------ | ------- |
| `PALACE_TRINE` | 4 axes of 3 cells | — (available; the shipped chính-tinh cách use the wider one) |
| `PALACE_TRINE_WITH_OPPOSITION` | 2 axes of 6 cells | Tử Phủ Vũ Tướng, Sát Phá Tham, Cơ Nguyệt Đồng Lương |
| `SAME_PALACE` | 12 single cells | Không Kiếp đồng cung, Hỏa Linh đồng cung |
| `FIXED_BRANCH` | the cells the definition names | Mã đầu đới kiếm (Kình Dương cư Ngọ) |
| `FLANK` | the canonical flank facts themselves | the six giáp cách |
| `PALACE_STATE` | the palaces in that state | Vô chính diệu |

A required star counts **only where it is resident inside the declared frame**. "The stars appear
somewhere on the chart" is not a frame and there is no way to express it, which is the difference
between this engine and `tuvi._CHINH_TINH_FAMILIES` — see finding P3A-F2. `reject_bazi_tam_hop()`
still guards the other direction: the Bát Tự branch grouping with its `PARTIAL`/`COMPLETE` states is
a different question and may not be used here.

### Completeness, and what `missing_requirements` has to say

| State | Means |
| ----- | ----- |
| `COMPLETE` | every required star resident in one frame. `missing_requirements` must be empty. |
| `PARTIAL` | some, not all. `missing_requirements` must name each one and why. |
| `ABSENT` | no frame holds any of them. No affected palaces. |

Both halves are invariants: `COMPLETE` with a missing requirement and `PARTIAL` with none are both
refused at construction. The engine picks the frame that satisfies the most required stars,
tie-broken deterministically, and a test asserts no better frame existed.

### Flank cách and vô chính diệu are cited, never re-detected

Giáp cách read the canonical flank facts Phase 2 already surfaces (`canon.flank_facts`), and vô
chính diệu reads Phase 2's own `borrowed_stars` facet. A second resolver is a second answer, and the
second answer is the one nobody tests. The suite re-derives both from the canonical layer and
compares.

### A borrowed star does not complete a cách

Every shipped definition declares `borrowed_star_policy = DIAGNOSTIC`: a borrowed star inside a
frame is **recorded** in `borrowed_star_fact_ids` and named in `missing_requirements` as the reason
a cách is only `PARTIAL`. `ALLOWED` exists but a definition may not use it without a locked source,
and the dataclass refuses the combination.

Worth knowing (finding P3A-F4): for the shipped chính-tinh cách the policy cannot change any answer,
because tam hợp + xung chiếu is closed under opposition — a vô-chính-diệu cung inside the frame
always borrows from a cung also inside it. The rule is still exercised, by a trine-only probe the
suite builds from a real chart, so it is tested rather than merely declared.

### The registry publishes its scope instead of implying it

`PatternDefinition` is versioned, hashed, and carries `source_id`, `authority` and `source_status`.
Only `LOCKED` definitions are evaluated:

| | |
| - | - |
| Supported (13) | Tử Phủ Vũ Tướng, Sát Phá Tham, Cơ Nguyệt Đồng Lương, Không Kiếp đồng cung, Hỏa Linh đồng cung, Mã đầu đới kiếm, the six giáp cách (Kình Đà, Không Kiếp, Hỏa Linh, Tả Hữu, Xương Khúc, Khôi Việt), Vô chính diệu |
| `SOURCE_PENDING` (4) | **Cự Nhật** — the app's two existing detectors disagree and the Dần/Thân condition is not locked anywhere; **Nhật Nguyệt** — prose and the brightness table only; **Phủ Tướng** — no definition exists in the codebase at all; **Lộc–Quyền–Khoa** — layer, seating vs hội chiếu, geometry and whether all three are required are all undecided |
| Out of scope | `tuvi._CHINH_TINH_FAMILIES`' whole-board matching, and the lưu-niên copies of Kình Đà giáp / Mã đầu đới kiếm (a cách on another layer needs its own match) |

None of the four pending definitions was guessed from its name — that is exactly what §4 of the
brief forbids, and it is the reason `LOC_QUYEN_KHOA` is declared and not detected rather than
detected badly.

Because that list is non-empty, `NatalPatternSet.registry_coverage_status` is `SOURCE_PENDING`, and
every palace facet carries it. **This is what keeps `ABSENT` honest:** it means "scanned the
supported registry and found nothing", never "this chart has no cách cục". A cung holding a star
that a pending definition names gets `SOURCE_PENDING` rather than `ABSENT`, with the pending ids
listed.

### After the scan

| Facet status | When |
| ------------ | ---- |
| `PRESENT` | at least one match names this cung; `fact_ids` cites their facts |
| `SOURCE_PENDING` | no supported match, but this cung holds a star a pending definition names |
| `ABSENT` | scanned the supported registry, nothing matched — with the scope attached |

`patterns_checked` becomes `true` and no natal cung is left `NOT_EVALUATED`. Overall completeness
stays `SOURCE_PENDING`, unchanged, because `star_placement_source` is still open in the ruleset.

The pattern set references the current `snapshot_id` and is **not** folded into the snapshot hash —
`UNIFIED_SEMANTIC_SNAPSHOT_REQUIRED_BEFORE_AUTHORITATIVE_REPORT_COMPOSITION` still stands, and
scanning does not move the snapshot.

### Nothing narrative

Phase 3A detects, traces and tests. It writes no prose, calls no model, changes no PDF and does not
reach the report: the shipped chart brief is byte-identical after a scan, and a test asserts the
module cannot import the LLM layer. The audit rendering in
`webapp/tools/fate_reader_phase3a_package.py` is the only human-readable output.

### Tests — `check_phase3a_pattern_engine()`

A corpus of **14 charts** puts Mệnh on all twelve cells and produces all three completeness states,
with VCD, borrowed stars, Tuần/Triệt present and Tý/Tỵ distinguished. `_phase3a_problems()` re-derives
every claim from `canon.star_position_facts`, `canon.flank_facts` and
`synthesis.vo_chinh_dieu_sources` — independently, because a verifier built out of the thing it
verifies agrees with every mutation of it.

Twelve mutations each have to be killed: a dropped required star, a foreign star counted, the right
stars in the wrong geometry, a cross-layer completion, a promoted borrowed star, a duplicated match,
a cung left `NOT_EVALUATED`, hidden registry scope, a source-pending definition treated as verified,
a quality driving completeness, a forged flank that bypasses the canonical resolver, and a duplicated
pattern id. `webapp/tools/fate_reader_phase3a_package.py` re-runs them and reports what it observed —
**12/12 killed**, suite green, and a semantic diff against the pre-change fingerprint with
**0 unexpected changes, 0 removed facts, 0 changed facts**.

## Phase 3B0 — the qualification doctrine audit

Phase 3A says whether a cách cục **exists**. Phase 3B would say what it is *worth*. Phase 3B0 is the
step between, and it changes no production logic at all: it reads the ruleset, classifies what can
be cited, and reports what cannot.

Its result is one sentence:

> **A placement source is not a qualification source.**

The ruleset names two real works — Vân Đằng Thái Thứ Lang for brightness, Vương Đình Chi (Trung Châu)
for tứ hóa — and both are cited for *where things sit*: which star is miếu on which branch, which
star takes which hóa under which stem. Neither says what a star being miếu does to Cơ Nguyệt Đồng
Lương. **Every legacy rule this codebase has already removed made exactly that leap**, which is why
`REMOVED_RULES` is the most useful thing in the audit: the brightness×hóa matrix, the
void-means-delay default and the automatic Khoa-giải-Kỵ were each tried, found sourceless, and taken
out. Phase 3B must not reintroduce them under new names.

Measured, not asserted:

| | |
| - | - |
| Source modules locked to an edition **and a page** | **0 of 6** |
| Named rules with a locked `source_location` | **0 of 6** |
| Named rules that qualify a **cách** | **0** |
| Star classifications in the engine | **2**, both structural (chính tinh / phụ tinh) |
| cát / sát classification | **does not exist anywhere in code** |
| Qualification phrases left in the engine | 27 — **all** prohibitions, refused claims, comments, or a different word sense |

That last row matters more than it looks. Vietnamese `cách` alone means *method*, so "cách hóa giải
áp lực" is advice about relieving pressure and nothing to do with a cách cục; and "phá cách" is Phá
Quân's personality keyword for *unconventional*, not a claim that a structure is broken. An inventory
that reported those as findings would send someone to delete a guard rail, so the audit classifies
each hit by why it is there and reports **0 candidate assertions**.

### The verdict: `PARTIAL_GO`

Not a GO, because **no doctrine family is READY** — every candidate is unsourced, already removed for
being unsourced, or sourced only for a different scope. Not a NO_GO either, because the structural
half can be built safely: a `PatternQualification` record attached to a `pattern_match_id` whose every
effect is `NO_DOCUMENTED_EFFECT` and whose status is `SOURCE_PENDING` changes no reading, and is the
place the first sourced rule goes.

Blocked outright: `QUALIFIED`/`WEAKENED`/`MIXED` verdicts, any sentence calling a cách strong or
broken, brightness / Tuần-Triệt / tứ hóa as pattern qualifiers, and detection of the four
`SOURCE_PENDING` cách. Cự Nhật is a **`SOURCE_CONFLICT`**, not a gap: the repository holds two
in-repo definitions that disagree on geometry and neither cites anything, so it needs a product
decision rather than more research.

The proposed effect vocabulary deliberately omits `GOOD`, `BAD`, `LUCKY` and `UNLUCKY` — they are
conclusions, not primitives, and a vocabulary containing them will be used to reach them. `READ_
SEPARATELY` is the default for conflicting modifiers, inherited from the engine's existing
`NO_SYNTHESIS_RULE` behaviour rather than invented.

`webapp/tools/fate_reader_phase3b0_audit.py` regenerates the fifteen-artefact package from the live
ruleset, so the audit re-runs rather than ages.

## Phase 3A.5 — one source of truth for cách cục

Phase 3A built an engine. Phase 3A.5 is the migration that made it **the** engine.

Before it, three detectors could each put a cách's name in front of the model:

| Detector | What it called a cách |
| -------- | --------------------- |
| `tuvi._CACH_CUC` | member stars in the **Mệnh** trine + facing palace — so the same cách on another axis was invisible |
| `tuvi._CHINH_TINH_FAMILIES` | member stars **anywhere on the board**, with `sameTrine` reported afterwards as a flag rather than required |
| `tuvi._sat_cach_cuc` | a star on a fixed branch, or a pair sharing / flanking one — built for the natal *and* the annual board |

They disagreed with each other, all three reached the LLM brief, and "why does the reading say Tử
Phủ Vũ Tướng?" had three possible answers and no way to choose between them. There is now one:

```
CANONICAL FACTS → PALACE CONTEXT → NATAL PATTERN SET → PATTERN MATCH
               → APPROVED PATTERN CLAIM → PRODUCTION NARRATIVE → PDF
```

### `PatternClaim` — the only licence to name a cách

`claims._pattern_claims` turns each `PatternMatch` into one `ApprovedClaim` of kind `PATTERN`,
carrying the match's fact ids, its detection rule, its source ids and the current `snapshot_id`. The
**text is composed by the engine** from the registry, so the model never writes a cách's name — which
is what makes "did it invent this?" a decidable question rather than a judgement call. The claim id
is content-addressed over the semantic payload, so a second claim for the same match is a collision
the dedupe gate raises on, not a duplicate that survives.

The four completeness states get four different licences, and the differences are the point:

| State | Licence |
| ----- | ------- |
| `COMPLETE` | may name the cách — and may say **nothing** about its worth |
| `PARTIAL` | may only say a *part* of the structure is present, naming what is missing. Never "có cách X", never "cách X yếu" |
| `ABSENT` | says nothing at all. A reading does not list the cách you do not have |
| `SOURCE_PENDING` | a **rejected** claim on the record — neither asserted nor denied. Silence would be indistinguishable from "we checked and it is not there" |

### The prose vocabulary, and where it lives

`patterns.ASSERTION_TERMS` maps each pattern id to the phrases that **assert** it, including the
spellings the legacy detectors used ("giáp Kình Đà" as well as "Kình Đà giáp"), because those are the
ones that actually appear in generated text. It is deliberately **not** a field on
`PatternDefinition`: the registry manifest hash is part of Phase 3A's accepted contract, and adding a
field would move it and make a migration look like a doctrine change.

`VO_CHINH_DIEU` is deliberately absent from that map. "Vô chính diệu" is a palace *state* the reading
describes constantly and correctly through Phase 2's borrow clause, not a claim that a named cách is
present; protecting it would fail every existing reading for saying something true and licensed
elsewhere.

`claims.pattern_quality_violations` scopes to the **sentence**, not to a character window. A window
has to pick a number and the number is always wrong in one direction — a verdict at the end of a long
clause is still a verdict about the cách that opened it. Matching is on word boundaries, because
Vietnamese substrings collide viciously: a naive `"phú" in text` fires on **Phúc Đức**, which is a
palace, and a guard that is wrong about a palace name is a guard somebody deletes. `quý`, `vượng`,
`hãm`, `cát` and `hung` are excluded for the same reason — each is a legitimate word of another
layer.

### The guard now runs in production

`claims.audit_document` existed before this phase and had **no production caller** — it was reachable
only from the test suite. `api._pattern_gate` runs it on export and **removes** any sentence naming a
cách no claim licenses.

That is a deliberate departure from the line above it in `_document_gate`, which reports an
inconsistency rather than deleting it. The two cases are not alike: a contradiction between two pages
is something the engine cannot arbitrate, while an unlicensed cách is something it can decide
completely — either a `PatternMatch` says the structure is there, or nothing does.

### Legacy detectors: kept, and proven unreachable

All three still compute, marked `patterns.LEGACY_REGRESSION_COMPARISON_ONLY`, so the package can diff
the two engines. What changed is **production reachability**, and it is measured rather than asserted:
the package walks the whole corpus and reports `remaining_authoritative_legacy_consumers`, which must
be empty. Where the two disagree, the Pattern Engine wins and the sentence goes — the audit records
**34 expected corrections** across the corpus.

The quietest leak was not a cách field at all: `tuvi._luu_focus` and `_build_dai_van` interpolated a
formation's *name* into an annual or decade note, which the brief then printed verbatim. Those notes
keep their geometry and lose the name.

### `/api/chart` was a producer too

The first pass of this phase audited every path that builds a **sentence** and missed the one that
builds none: `/api/chart` published the computed chart verbatim, so `highlights.cachCuc`,
`highlights.chinhTinhFamilies`, `chart.cachCucSatTinh`, `luuNien.cachCucSatTinh` and each
`daiVan[].cachCucSatTinh` reached any client that asked. Nothing in the brief or the narrative showed
it, which is exactly why it survived the sweep — but §12 names the route on purpose: **a cách cục
verdict a client can read is a production assertion**, whether or not prose was ever built from it,
and those fields carry the legacy detectors' verdicts with no claim behind them.

`api._public_chart()` is the boundary now. It strips the five fields and adds a `patterns` block
carrying the approved `PATTERN` claims (with their `claim_id` and `fact_ids`) and the source-pending
refusals. There is deliberately **no** absent list: a reading does not tell you which cách you do not
have, and neither does its API.

Two details are load-bearing. The strip **copies** the two containers it changes rather than mutating
them, because the computed body is shared and every other consumer keys its snapshot off it. And the
pattern block is best-effort while the strip is not — if the claim layer cannot build, the client
gets a chart with no cách cục rather than the old unlicensed answer as a fallback. Losing the data is
recoverable; re-publishing an unattributable verdict is the defect being removed.

### Tests — `check_phase3a5_pattern_cutover()`

Ten mutations, each killed: both legacy detectors reconnected to the brief, a model-invented name,
`PARTIAL` rendered as complete, `ABSENT` rendered, a source-pending cách asserted, a quality
adjective, a duplicated claim, a claim pointing at the wrong match, and preferring the legacy answer
on a chart where the two disagree. The corpus check is the strong one: over fourteen charts, every
cách named in the brief is licensed and the brief passes the document audit.

Section **O** covers the payload over that same corpus: none of the five legacy fields survives
`_public_chart`, the computed body is untouched by the strip, every claim the block publishes is one
from the approved set with its fact ids intact, the registry hash matches, and no unlicensed cách
name appears anywhere in the claims it asserts. The source-pending refusals are scanned separately
and only for their violation code — a refusal has to name what it refuses, or an auditor cannot tell
which definition is unlocked.

`webapp/tools/fate_reader_phase3a5_package.py` regenerates the whole review package **including a
real fixture PDF**, and exits non-zero unless every acceptance criterion holds — 16/16, with 0
unlicensed assertions left in the PDF and 3 removed by the gate.

## Phase 3B.1 — the qualification socket, with nothing plugged into it: `qualification.py`

Phase 3B0 counted the pattern-qualification rules this repository can cite to an edition and a page.
The count was **zero**. Phase 3B.1 is what you build on that answer: the whole pipeline a sourced rule
will one day plug into, shipped with the rule registry **empty**.

```
PatternMatch → ObservedPatternIngredient → PatternQualificationRule → QualificationEffect
                                                  ↓ none executable
                                           PatternQualification(SOURCE_PENDING)
```

On the fixture chart that produces **70 observations, 70 unresolved ingredients, 0 executable rules
and 0 effects**. The reading a user receives is byte-identical.

Infrastructure with no doctrine is exactly the state in which doctrine is easiest to invent by
accident, so five separations are enforced at construction rather than described:

| Separation | What it refuses | Error |
| ---------- | --------------- | ----- |
| Observation ≠ effect | an effect with no `rule_id`, inputs or sources — so a Miếu cannot become `SUPPORTS_PATTERN` | `QualificationDoctrineLeak` |
| Unknown ≠ "no effect" | `NO_DOCUMENTED_EFFECT`, by name | `QualificationDoctrineLeak` |
| Detection is immutable | any change to a match's `completeness` | `DetectionMutation` |
| No scoring, ever | a number, or a key named `benefic_count` / `strength` / `score`, anywhere | `QualificationScoreLeak` |
| Same layer only | a DECADE or ANNUAL hóa qualifying a NATAL cách | `QualificationLayerLeak` |

**`NO_DOCUMENTED_EFFECT` is the one place this phase overrules Phase 3B0.** The audit proposed it as
"the honest default"; it is not. It reads as *we know this modifier does nothing*, which is a claim
with a source requirement of its own. What is actually true is *the ingredient is there and no
approved rule speaks to it* — an `UnresolvedQualificationIngredient`, which asserts nothing and is
kept on the record so a future source lock resolves it without recomputing the chart.

That record is load-bearing in a way that is easy to underrate: **a dropped ingredient is
indistinguishable from a modifier that was never on the chart.** `PatternQualificationSet` therefore
refuses to exist if any observation appears in neither an effect nor the unresolved list, and that
invariant caught a real bug during the build — an early `unresolved_for` returned `None` whenever a
rule of the right *type* existed anywhere, which silently stranded the ingredients of every cách
outside that rule's scope.

Ingredients are only ever a re-presentation of a canonical fact that already exists, observed on the
cells the Pattern Engine already says the cách occupies: `STAR_BRIGHTNESS`, `TRANSFORMATION`, `VOID`,
`FLANK`, `BORROWED_STAR`, `RESIDENT_STAR` (co-resident modifiers — Kình/Đà, Hỏa/Linh, Không/Kiếp,
Lộc Tồn), and `OTHER_CANONICAL_MODIFIER`, which is deliberately unpopulated rather than used as a bin.
Nothing is searched for anywhere else, so an observation can never become a second, quieter detector.

Conflicts are `READ_SEPARATELY`: two effects are preserved side by side, never added, cancelled or
ranked. Precedence is itself doctrine and needs its own named, sourced rule.

**The one production change** is `_pattern_gate` in `api.py`. It already removed a sentence judging a
cách; it now also records an `UNLICENSED_PATTERN_QUALIFICATION` incident when it does. Removal alone
erases the evidence that a generator produced an unlicensed judgement at all, and sentence deletion
must not become the correctness mechanism — the incidents are what the claim-token narrative
migration will be planned from.

### Tests — `check_phase3b1_qualification()`

Fourteen mutations, each of which must raise its **named** error (a mutation stopped by the wrong
guard is a guard the next refactor will move): brightness auto-support and auto-weaken, Hóa Lộc
auto-support, Hóa Kỵ auto-weaken, Triệt auto-break, a cát/sát tally, unsourced cancellation, a
`SOURCE_PENDING` rule executing, a `SOURCE_CONFLICT` rule executing, a cross-layer qualifier,
qualification mutating completeness, an ingredient silently dropped, a fake `NO_DOCUMENTED_EFFECT`,
and a user-facing quality claim.

The opposite failure is tested too, because **a socket that refuses everything is not a socket**: a
synthetic VERIFIED rule is pushed through the same path and must produce a real effect. That is what
makes "0 effects" a statement about the sources available rather than about broken plumbing.

`webapp/tools/fate_reader_phase3b1_package.py` regenerates the twelve-artefact review package by
running the real pipeline — so the numbers in the package are the app's, not the document's — and
exits non-zero unless executable rules and effects are both 0, the semantic diff is empty and the
suite passes.

## Source Locking S1 — a placement source may not license anything else

Two of the ruleset's six modules had carried `SOURCE_PENDING` since the ruleset was declared, and
they were the oldest gaps in the app: `FR_AN_SAO_CLASSICAL_v1.0` (every star the engine places) and
`FR_TUAN_TRIET_MODIFIER_v2.0` (Tuần / Triệt). S1 is the audit that dismantles them.

**It changes no placement.** Every formula in `tuvi.py` is exactly what it was, and a 36-star frozen
oracle asserts that on every run. What changed is what a claim built on one of those formulas is
allowed to say it rests on.

### The three things that were wrong

**One source id stood for twenty-seven propositions.** `canon.FACT_SOURCES` mapped the whole
`star_position` family to `FR_AN_SAO_CLASSICAL_v1.0`, so "Kình Dương sits one branch after Lộc Tồn"
and "Đẩu Quân is counted nghịch to the birth month then thuận to the hour" cited the *same string*.
A source that covers everything can be checked against nothing — finding a page for one of those
propositions would have appeared to verify all twenty-seven. `sources.py` holds the real families,
read out of the code, each with its own scoped id and its own one-sentence proposition.

**Placement and interpretation shared an id.** `FR_TUAN_TRIET_MODIFIER_v2.0` was cited both for
*where* Tuần and Triệt sit and for *what they do*. Those are not the same claim, do not need the same
evidence, and are not at the same stage of being answered — where they sit is a table, what they do
is doctrine this ruleset has deliberately refused to state (the "Triệt means delay" default is in
`REMOVED_RULES` precisely because nothing supported it). The record is now split three ways, and
`sources.assert_scope()` makes citing a placement record for an interpretation claim a
`ScopeViolation` rather than a plausible sentence.

**The release gate counted modules, not claims.** `synthesis.report_status()` asks "are all six
source modules locked?", which is a question about the repository. `ClaimSet.release_gate()` asks the
one a reader needs — "is everything *this report actually said* sourced?" — computed from the source
ids the claims really carry. Both are kept; they are different questions.

### The registry — `webapp/fate_reader/sources.py`

| Thing | What it is |
| ----- | ---------- |
| `Work` | one bibliographic work, independent of any proposition. Three are declared. |
| `SourceRecord` | one work cited for one **proposition** at one **scope**, with a `content_hash` |
| `PlacementRuleFamily` | one family of placement rules the engine really runs — files, functions, tables, input fields, output fact types, stars |
| `SourceEvidence` | §9: proposition + exact location + `DIRECT`/`PARTIAL`/`INDIRECT`/`NONE` support |
| `EngineSourceComparison` | §10: `MATCH` / `PARTIAL_MATCH` / `CONFLICT` / `SOURCE_NOT_FOUND` |
| `LEGACY_MAP` | old umbrella id → the scoped ids that replaced it, so saved snapshots keep their meaning |

Scope is the point: `SCOPE_PLACEMENT`, `SCOPE_INTERPRETATION`, `SCOPE_QUALIFICATION`, and a
`SCOPE_LICENSES` table with no cross-licensing in it. `assert_scope()` refuses two things — a
placement record used for anything but placement, and a **legacy umbrella id used for anything at
all**, because an id that never meant one thing cannot be checked against one claim.

`claims._fact_source_ids()` now resolves per star and per void rather than per family, so
`star_position` claims carry the record that makes exactly their assertion. An unrecognised star
falls back to the umbrella rather than to `""` — losing provenance would be worse than carrying a
coarse one, and `release_gate()` reports the coarse ones as `unmigratedLegacyIds` instead of letting
them pass quietly.

### What S1 could and could not establish

**Nothing reached `VERIFIED`, and that is the honest result.** `VERIFIED` requires an edition *and* a
page or table location, and this audit had no physical edition in hand. The module is written so the
alternative is not expressible: constructing a `SourceRecord(review_status=VERIFIED)` without those
fields raises `SourceError` at import, and a `LOCATOR`-authority work (a blog, a forum) can never
back one.

| Result | Count |
| ------ | ----- |
| placement rule families | 27 |
| `VERIFIED` | 0 |
| `PARTIALLY_VERIFIED` | 3 — Tuần, Triệt, tứ hóa attachment |
| `SOURCE_PENDING` | 21 |
| `NEEDS_REVIEW` | 3 — the declared school splits |
| `SOURCE_CONFLICT` | 0 |
| calculation changes | 0 |
| release status | `DRAFT_UNVERIFIED_SOURCE`, unchanged |

Two results are worth more than a padded count. The works are identified at edition level — Vân Đằng
Thái Thứ Lang, *Tử Vi Đẩu Số Tân Biên* (Tín Đức Thư Xã, Sài Gòn, 1957). And the **Tuần and Triệt
placement tables were differentially checked against an independent statement of the classical rule
and match cell for cell** — 60/60 stem-branch pairs for Tuần's six giáp decades, 10/10 stems for
`_TRIET`. That check is *executed* by `sources.differential_checks()` and asserted by the gate, so
the `PARTIALLY_VERIFIED` status is a statement about numbers that still agree rather than a memory.

`NEEDS_REVIEW` is not a softer `SOURCE_PENDING`. Hỏa/Linh's counting direction, Đẩu Quân's method and
vòng Bác Sĩ's direction are places where the schools disagree and the engine has **already declared**
which one it follows. For those, a book that merely says "the formula is this" locks nothing — the
source has to be the chosen school's own. Marking them apart is what stops the next round locking
them to the wrong tradition and calling it done.

### The finding S1 deliberately did not fix

`patterns.py` uses `_SRC_STAR = canon.FACT_SOURCES[star_position]` as the source of supported **cách
cục definitions** — and "cách X exists when these stars stand in this relation" is not a placement
proposition. That is the same category error this whole phase is about, one level up, and it is why
`FR_AN_SAO_CLASSICAL_v1.0` still appears in claim provenance after the migration.

It is left alone on purpose. Pointing it at a narrow placement id would make it *worse*: a
wrongly-scoped proposition would start to look properly sourced. The umbrella id sitting there is an
honest marker that this proposition has never been scoped at all, and `release_gate()` surfaces it as
`unmigratedLegacyIds`. It is the top item of the next source track.

### Tests — `check_source_locking_s1()`

The §14 battery, all eight: a `VERIFIED` record must carry the §6 fields (and the constructor must
refuse a fabricated one); a placement source must not license interpretation or qualification, and a
legacy id must license nothing; every star in the corpus resolves to a scoped id and every claim
carries one; **no calculation drift**; conflicts never rewrite the engine; partial support never
verifies a whole family; unsourced interpretation keeps the report at `DRAFT_UNVERIFIED_SOURCE`; and
the clean room gives the same `snapshotId` and the same source set twice.

The drift oracle is the one that needed a second attempt. Its first draft compared the built chart
against `tuvi._TRIET` — the very table a drifting edit would change — so it agreed with itself no
matter what moved. It is now a hand-transcribed 36-star table, cross-checked against the independent
classical tables, and it was verified by mutation: moving `_LOC_TON` produces four failures, changing
one row of `_TRIET` produces two, removing a star from the inventory produces twenty-four, and
letting a placement source license interpretation produces twenty-seven.

`webapp/tools/fate_reader_s1_source_locking.py <dir>` writes the fourteen-artefact review package
(`s1_summary.md`, `s1_go_no_go.json`, the inventory, evidence, comparison, both gap audits, the
registry and claim-provenance diffs, and the release-gate analysis).

## Source Locking S2 — pattern definition provenance

S1 asked where the engine's facts come from and found one answer that was not an answer. Every
`PatternDefinition` in the shipped registry cites `FR_AN_SAO_CLASSICAL_v1.0` — the **star placement**
source. That source supports exactly one kind of proposition:

> given this birth data, this star sits in this cell.

A pattern definition makes a different one:

> these stars, in this geometry, under these positional conditions, **are** the structure called X.

A source for the first is not weak evidence for the second. It is evidence about something else, and
once a source id has been copied across that line nothing downstream can see that it happened. S2 is
the pass that makes it visible, and then makes it impossible.

### S2 adds one scope to S1's machinery, not a second machine

`sources.py` already had the distinction and the enforcement: scoped source records,
`assert_scope`, `ScopeViolation`, and the rule that a placement record licenses placement claims and
nothing else. What it did not have was a scope for *what a named structure is*. S2 adds
**`PATTERN_DEFINITION`** to that module, and `pattern_sources.py` reuses S1's exception, support
tiers, review statuses and authority levels rather than spelling them a second time. Two provenance
systems would each be checkable and the pair would not — the same "second resolver, second answer"
failure this codebase refuses everywhere else.

Two details do the work:

- **An undeclared source fails.** "We have not said what this proves" and "this proves anything" must
  not be the same state, so an unknown id raises rather than passing.
- **The guard runs in `PatternDefinitionEvidence.__post_init__`.** An evidence record citing a
  placement source cannot be *constructed*, so the category error is unrepresentable rather than
  discouraged.

`scope_findings()` reports the shipped registry against that rule, and the verdict the thirteen
supported definitions get is `LEGACY_UMBRELLA`: they cite `FR_AN_SAO_CLASSICAL_v1.0`, which S1 split
into scoped placement records and now refuses for *every* scope. **The citation fails twice, and
repointing it at one of the scoped placement records would not help** — those are `PLACEMENT`, and a
definition is not. The other four definitions cite no source at all.

The three proposed definition sources (`紫微斗數全書`, *Tân Biên*, 王亭之) are declared as S1
`SourceRecord`s with the new scope but are deliberately **not** installed into `sources.SOURCES`:
that registry is shipped and hashed, and quietly adding three approved-looking ids to it for a
proposal nobody has signed off is exactly the drift this track exists to catch.

### A status is derived, never written

There is no field to put `VERIFIED` in. `PatternDefinitionAudit.status()` computes it from the
evidence on file, so a reviewer cannot raise a status by deciding to:

| Status | When |
| ------ | ---- |
| `VERIFIED` | a `DIRECT`, geometry-stating, reviewer-verified record **and** every compared field matches the engine |
| `PARTIALLY_VERIFIED` | real support, but something the source does not state — most often the geometry |
| `SOURCE_CONFLICT` | sources disagree, or a reviewer marked one `CONFLICT`. Never resolved by preference |
| `ENGINE_SOURCE_MISMATCH` | the source states the definition and the engine implements a different one |
| `SOURCE_PENDING` | evidence exists, none of it settles the definition |
| `SOURCE_NOT_FOUND` | the sources were searched and the definition is not in them — a finding, not a gap |

`VERIFIED` additionally needs the whole chain in the record — edition, page/section, the exact
proposition, the school, `DIRECT` support, and an authority in S1's `LOCKABLE_AUTHORITIES`
(`PRIMARY_TEXT` or `PUBLISHED_EDITION`) — checked in the
constructor. A blog, forum or AI summary may be recorded, and is, but only to **locate** a primary
source; it can never verify one. That is why the evidence in `pattern_source_records.py` leaves
`edition` empty rather than filling in a plausible printing: an invented edition would pass the gate.

The comparison is field-by-field and tri-state. A field the source is silent about is `UNKNOWN` and
**is never counted as agreement**, which is the difference between an audit and a rubber stamp.

### What the audit found

Zero `VERIFIED`, and that is the correct result rather than a disappointing one — no page-locked
edition has been read yet. The substantive finding is elsewhere:

| Status | Count |
| ------ | ----- |
| `ENGINE_SOURCE_MISMATCH` | 10 |
| `SOURCE_CONFLICT` | 4 |
| `SOURCE_NOT_FOUND` | 2 |
| `SOURCE_PENDING` | 1 |

**Where the classical text does define these names, it names a target palace or a branch that the
engine does not require.** Three examples carry the point:

- **Cơ Nguyệt Đồng Lương.** 《紫微斗數全書》卷三 says 「機月同梁作吏人，命在寅申方論」 — only discussed
  when Mệnh is at Dần or Thân. The engine requires no position at all.
- **The six giáp cách.** The classical named patterns are 羊陀夾**命**, 空劫夾命, 火鈴夾命, 左右夾命,
  昌曲夾命, 魁鉞夾命 — all of them flanking **Mệnh**, and 羊陀夾忌 additionally wants a Hóa Kỵ in the
  target. The engine detects *any* flanked palace. The flank geometry itself matches exactly; the
  difference is scope, not arithmetic.
- **Mã đầu đới kiếm.** Three schools, three definitions, agreeing only that Kình Dương is at Ngọ.
  The engine implements the union of all three, which is to say none of them.

And two of the four unlocked names turn out to be misframed rather than merely unsourced: **Nhật
Nguyệt** is a family of at least seven separately named structures (日月同臨, 日月同宮, 日月並明,
日月會明, 日月照壁, 明珠出海, 日月反背) that must not be collapsed into one predicate, and **Phủ Tướng**
is not a named cách at all — the named one is 府相朝垣, with three school-dependent geometries.

### What S2 did not do

It changed no detection. Not a definition, not a source id, not a geometry, not a status the engine
acts on. `patterns.py` is byte-identical in behaviour, and that is asserted rather than asserted-in-
prose: the registry hash `5efc3edc44b4318a` and a digest of all 17 definitions are **pinned in the
check suite**, and the package generator recomputes every `PatternMatch` over the regression corpus
and refuses a clean report unless the digest matches the pre-S2 freeze.

The reason is not caution. A provenance pass that is allowed to adjust the engine to agree with what
it found stops being evidence about the engine and becomes a second opinion inside it — and the next
audit has nothing independent left to compare against. Every mismatch above is therefore a
recommendation to a separate semantic-correction phase, and every school choice is a product
decision listed in `s2_go_no_go.json`.

### Editions — why nothing is page-locked yet

Pagination is not stable across reprints, and the audit proved it rather than assuming it: *Tử Vi
Đẩu Số Tân Biên* circulates as 277, 358, 360 and 427-page settings; 《紫微斗數全書》 as 240, 266 and
~426-page editions plus two Internet Archive PDFs with different leaf counts. So "Vân Đằng Thái Thứ
Lang, p. X" identifies nothing. Ten candidates are recorded with their provenance quality; the one
`RECOMMENDED` for the primary text is the **心一堂 2017 colour facsimile** of the late-Ming/early-Qing
woodblock (ISBN 9789888266944), whose own publisher documents how corrupt the widely reprinted
Republican lithograph is. Choosing the *app's* canonical edition remains a product decision.

Section identifiers (`卷三〈擎羊〉`) are recorded alongside any page, because a section survives
repagination and a page number does not.

### Tests — `check_s2_pattern_definition_sources()` (34)

Nine, one per way a provenance ledger quietly becomes decorative: a placement source satisfying a
definition; a `VERIFIED` record missing its edition, page, proposition or school; a `VERIFIED` from
an unattributed source; a source that names the stars but not the geometry being rounded up; a
conflict resolved by preference; a source-pending cách acquiring a licence; detection moving under a
track that may not touch it (pinned hash **and** definition digest); a qualification word entering
through an audit field; and non-determinism. Plus the completeness one that matters most — **every
one of the 17 registry entries must carry an audit record**, because an unaudited definition is
exactly the silence the track exists to remove.

### Regenerating the package

```powershell
cd webapp
py -3.11 tools\fate_reader_s2_package.py --out <dir> --baseline <freeze.json> --run-tests
```

Sixteen deliverables, all generated from the registry and the records — `s2_summary.md`,
`s2_current_pattern_definitions.json`, `s2_pattern_source_inventory.json`,
`s2_pattern_source_evidence.json`, `s2_pattern_definition_comparison.json`,
`s2_supported_patterns_audit.json`, `s2_pending_patterns_audit.json`,
`s2_flank_patterns_audit.json`, `s2_edition_candidates.json`, `s2_school_interactions.json`,
`s2_source_conflicts.json`, `s2_pattern_source_registry_proposal.json`,
`s2_source_registry_diff.json`, `s2_test_results.md`, `s2_findings.json` and `s2_go_no_go.json`. It
exits non-zero if the detection digest has moved.

## Source Locking S2.5 — the ontology, and why the patterns were never the problem

S2 audited seventeen definitions and came back with **0 `VERIFIED`, 10 `ENGINE_SOURCE_MISMATCH`,
4 `SOURCE_CONFLICT`, 2 `SOURCE_NOT_FOUND`**. A result that shape is not a citation problem. Carrying
on to page-lock the current definitions would have produced thirteen well-cited mistakes.

So S2.5 stopped asking *"how do we source the patterns the app already has?"* and asked *"what are
these concepts supposed to be?"* — and the answer was that one category, `PatternDefinition`, was
doing the work of six.

### Three findings, in the order they were reached

**Sát Phá Tham is not a cách.** Vương Đình Chi states plainly that Thất Sát, Phá Quân and Tham Lang
*always* meet one another in tam hợp — it is how the star system is built. So a detector for "these
three in a trine" fires on every chart ever cast. It is not weakly sourced; it carries no
information at all, and no edition of any book would ever have revealed that, because the defect is
in the **category** rather than the citation.

**Tử Phủ Vũ Tướng follows the same way.** No `紫府武相` compound exists in the 全書, and the single
source that names the group defines *hội hợp* as đồng cung **or** mutual chiếu. That is a family
relation, not a geometry — and the engine was detecting a specific geometry nobody stated.

**The ten mismatches are one defect wearing ten faces.** Where the classical text does define these
names it names a **target palace**: 機月同梁 wants Mệnh at Dần/Thân, all six giáp cách are 夾**命**,
命無正曜 is about Mệnh. The engine anchors none of them. Ten separate "fix the definition" tasks
would have missed that they are one decision.

### The ontology

| Type | What it is | The test that decides it |
| ---- | ---------- | ------------------------ |
| `NAMED_PATTERN` | a named doctrinal structure: exact stars, exact geometry, exact conditions | does a source give it a **name**? |
| `STAR_FAMILY` | stars with a real structural relation whose presence names nothing | if the relation always holds by construction, detecting it carries no information |
| `PALACE_STATE` | a property of one cung | does it speak about a palace, or about a structure across palaces? |
| `DESCRIPTIVE_CONFIGURATION` | deterministic, worth reporting, unnamed in any source | is it in a book under a name? no → this |
| `FLANK_PATTERN` | an exact pair flanking an exact **target** | does the source name the target palace? |
| `TRANSFORMATION_PATTERN` | Lộc/Quyền/Khoa/Kỵ is part of the **definition** | remove tứ hóa — does the definition still stand? |
| `PATTERN_FAMILY` | an umbrella over several named patterns; never one detectable thing | how many geometries does this name cover? |

Every entry also carries a **variant line** — `CLASSICAL_VARIANT` (全書), `VIETNAMESE_VARIANT`
(Vân Đằng), `ZHONGZHOU_VARIANT` (Vương Đình Chi) — because the app is a declared Vietnamese hybrid
and none of the three is the default. The rule that makes that work is **one PatternDefinition, one
doctrinal variant**: a definition reading "X or Y" is one that no school teaches and no reader can
check, so where sources disagree the answer is two variants, never a union. `PatternDefinitionVariant`
refuses to be constructed without a variant and a school.

### What is proposed for the seventeen

| Action | Concepts |
| ------ | -------- |
| `RECLASSIFY` (3) | Tử Phủ Vũ Tướng → star family; Không Kiếp and Hỏa Linh đồng cung → descriptive configurations |
| `SPLIT` (13) | the six giáp cách → a named Mệnh-anchored form **plus** the any-palace geometry kept as description; vô chính diệu → `PALACE_VO_CHINH_DIEU` + `MENH_VO_CHINH_DIEU`; Mã đầu đới kiếm, Cự Nhật, Phủ Tướng → their real school variants; Nhật Nguyệt → a family with two buildable children |
| `RENAME` (1) | Lộc Quyền Khoa → `TAM_KY_GIA_HOI_*`, as a `TRANSFORMATION_PATTERN` |

Two details are worth calling out because they are the kind that get lost:

- **The flank split keeps everything.** The engine's flanking geometry is *correct* — two adjacent
  palaces either side of a target. Only the target was missing. So the named pattern gains
  "target = Mệnh" and the existing any-palace detection survives as a descriptive configuration. It
  was never a choice between being right and being useful.
- **`VO_CHINH_DIEU` gets a new id, not a new meaning.** One id currently carries "any palace with no
  chính tinh" and would silently come to mean "Mệnh with no chính tinh". Two meanings, two ids, and
  the old one deprecated with a migration mapping.

### A correction to S2

S2 reported that the Trung Châu 貴星夾命 variant was unbuildable because the app "does not compute
恩光/天貴". **That was wrong.** `tuvi.py` places Ân Quang and Thiên Quý and they appear on every
chart as phụ tinh. What is true is narrower and far more fixable: they are absent from
`canon.ALL_STAR_CODES`, so no `PatternDefinition` may name them. "Impossible" and "one row short in
the canonical star table" are very different answers to a product question, and the second one is
recorded in `s25_source_gaps.json`.

### The shadow evaluator, and the rule about the corpus

`shadow_evaluate()` simulates a proposed definition by reading the **existing** V1 `PatternMatch` and
applying one of a deliberately tiny set of constraints (`TARGET_PALACE_MENH`, `MENH_BRANCH_IN`,
`RETIRE`, `NOT_EVALUABLE`). It never constructs a pattern set and never writes one back; a lint over
`fate_reader/*.py` fails if any production module so much as mentions the module, because a shadow
production can import is not a shadow.

Over the seven-chart corpus: **96 unchanged, 37 `COMPLETE_TO_ABSENT`, 28 `RETIRED`, 105
`NOT_EVALUATED`** (definitions that need detection inputs the V1 match does not carry). Those numbers
priced the proposals and did not choose them — which is exactly why Sát Phá Tham is retired despite
being the cách the app reports most often.

### The decisions, with recommendations

Nine product questions, each with options, evidence per option, a recommendation, a confidence and
the consequences — because "product decision required" with no recommendation is the work handed
back. `ProductDecision` enforces it: either a recommendation that is one of the stated options, or
an explicit `NO_RECOMMENDATION`, never a blank.

The edition answer is **`ADOPT_AS_PRIMARY_CLASSICAL_PATTERN_WITNESS`** for the 心一堂 2017 facsimile
(ISBN 9789888266944) — primary witness for the *classical variant only*, with the Vietnamese and
Trung Châu lines untouched, and nothing becoming `VERIFIED` until someone opens the page.

And one architectural question is surfaced rather than answered: the classical Kình Đà giáp is
**羊陀夾忌** — it wants a Hóa Kỵ in the target — while Phase 3A forbids tứ hóa from reaching an
existence verdict. That is a conflict between a doctrine and an architecture, and the recommendation
is a separate layer that may see tứ hóa, *not* a relaxation of Phase 3A. Relaxing it would reopen
precisely the door Phase 3A closed.

### Tests — `check_s25_pattern_ontology()` (35)

A design phase fails in exactly two directions, and both are tested. It can **touch production** —
the V1 registry hash is pinned, the shadow evaluator is proven read-only, and the lint proves it is
unreachable. Or it can **decide nothing** — so every one of the 17 concepts must carry exactly one
decision and one migration, every product decision must carry a real recommendation with a reason,
every draft entry must declare its ontology type and school, a family must never be detectable as
one pattern, and a palace state must never masquerade as a named one.

```powershell
cd webapp
py -3.11 tools\fate_reader_s25_package.py --out <dir> --baseline <freeze.json> --run-tests
```

Fifteen deliverables — `s25_summary.md`, `s25_ontology.md`, `s25_doctrine_decisions.json`,
`s25_product_decisions.json`, `s25_edition_decision.json`, `s25_pattern_variants.json`,
`s25_pattern_registry_v2_draft.json`, `s25_v1_v2_migration_map.json`,
`s25_shadow_match_comparison.json`, `s25_semantic_impact.json`, `s25_school_interactions.json`,
`s25_source_gaps.json`, `s25_test_results.md`, `s25_findings.json`, `s25_go_no_go.json` — and a
non-zero exit if the V1 detection digest moved.


## Source Locking S2.6 — the correction ships: `FR_PATTERN_REGISTRY@2.0`

S2.5 asked what the seventeen concepts *are* and answered with an ontology. S2.6 is where that
answer stops being a draft. Nine doctrine decisions came back approved, and this is the phase that
changes production semantics — deliberately, and for the first time in the source-locking track.

**Two modules, and V1 untouched.** `pattern_registry_v2.py` is the registry; `pattern_engine_v2.py`
is the evaluator. `patterns.py` still holds `FR_PATTERN_REGISTRY@1.0`, its manifest hash still pins
to `5efc3edc44b4318a`, and its engine still runs — kept reachable for migration and regression
comparison and for nothing else. What changed is who is *authoritative*.

### The four record types, where V1 had one

`PatternMatch` was doing the work of six categories, which is exactly how a star family came to be
published as a cách. V2 keeps the detection and splits the output:

| Record | Concepts | What a reading may say |
| ------ | -------- | ---------------------- |
| `PatternMatch` (reused unchanged) | `NAMED_PATTERN`, `FLANK_PATTERN` | `cấu trúc X có đủ …` — a cách |
| `StarFamilyMatch` | Tử Phủ Vũ Tướng, Sát Phá Tham | `Bộ sao X hiện diện …` — never the word *cách* |
| `DescriptiveConfiguration` | the two đồng cung pairs, the six any-palace giáp geometries | `A và B đồng cung tại …`, `… tạo thế giáp tại cung …` |
| `PalaceStateRecord` | vô chính diệu, per cung | `Cung X vô chính diệu.` |

Reusing `patterns.PatternMatch` for the named half is what lets Phase 3B.1 keep working with no
change to its contract: a qualification ingredient is the same fact whichever registry named the
structure beside it. `qualification.natal_qualification_set` now reads the V2 set by default.

### The registry: 26 concepts, and three rules enforced at construction

18 are `ACTIVE` (evaluated on every chart), 4 are declared-but-not-evaluated, 4 are families that are
never detectable at all.

| Rule | Enforced by |
| ---- | ----------- |
| One concept, one doctrinal variant, one school | `ConceptV2.__post_init__` refuses a missing variant/school and a definition whose `school` names two |
| A named flank form must anchor its target to Mệnh | an `ACTIVE` `FLANK_PATTERN` without `TARGET_MENH` is refused |
| A transformation pattern runs the chart's own tứ hóa table or does not run | `tu_hoa_school` must equal `foundation.SOURCE_TRANSFORMATION`; and S2.6 refuses an `ACTIVE` transformation pattern outright |

Star families and descriptive configurations are refused if they acquire a `target_constraint` —
anchoring one is how it silently becomes a named pattern again.

### What each approved decision did

| Decision | Outcome |
| -------- | ------- |
| **D1** Tử Phủ Vũ Tướng | `STAR_FAMILY`. No `PatternMatch`, no PatternClaim. |
| **D2** Sát Phá Tham | `STAR_FAMILY`; the Mệnh-anchored form is declared `SOURCE_PENDING` (third-hand source only). |
| **D3** Không Kiếp / Hỏa Linh đồng cung | `DESCRIPTIVE_CONFIGURATION`. Same detection, no *cách*. |
| **D4** Mã đầu đới kiếm | Vietnamese variant **chosen**, not productionized — see the blocker below. |
| **D5** Six giáp cách | Split: five named `…_MENH` forms that fire only when cung Mệnh is flanked, plus six `…_CONFIG` any-palace geometries. |
| **D6** Kình–Đà | No named form in S2.6. `GIAP_KINH_DA_HOA_KY_MENH` is declared `ARCHITECTURE_PENDING`; the geometry stays descriptive. |
| **D7** Vô chính diệu | Split into `PALACE_VO_CHINH_DIEU` (state) and `MENH_VO_CHINH_DIEU` (named, new id). Old id deprecated, never redefined. |
| **D8** Nhật Nguyệt | `PATTERN_FAMILY` only; no child built. |
| **D9** Tứ hóa school | `TRANSFORMATION_PATTERN_MUST_USE_ACTIVE_TU_HOA_SCHOOL`, enforced at construction, no fallback. |

**Cơ Nguyệt Đồng Lương** is the one named chính-tinh cách that ships: it requires Mệnh at Dần or
Thân and the four stars on **Mệnh's own tam phương tứ chính** (4 cells, derived from
`relations.trine_partners` / `relations.opposite`). V1 scanned that shape on every axis of the board
and asked no question about where — one systematic defect wearing ten faces.

### Three concepts are declared and not built, on purpose

A definition that has to be guessed is worse than one that is missing, because a fabricated
definition is indistinguishable from a sourced one once it ships.

- **`MA_DAU_DOI_KIEM_VIETNAMESE`** — `SOURCE_PENDING`. The approved variant leaves three things open,
  and each reading gives a different match set: whether *hội chiếu* means tam hợp (3 cung) or tam
  phương tứ chính (4 cung); whether Thiên Hình and Thiên Mã must meet the **same** target; and
  whether the target is Mệnh, or Mệnh **or** Quan Lộc. V1's broad "Kình Dương cư Ngọ" stops running,
  so this cách disappears from readings until those are answered.
- **`QUY_TINH_GIAP_MENH`** — `PREREQUISITE_PENDING`. The Trung Châu variant needs Ân Quang and Thiên
  Quý resident at Mệnh; `tuvi.py` places both but `canon.ALL_STAR_CODES` does not carry them, so no
  definition may name them. The classical `魁鉞夾命` ships instead — the required stars were **not**
  silently dropped to make a definition run.
- **`GIAP_KINH_DA_HOA_KY_MENH`** — `ARCHITECTURE_PENDING`. `羊陀夾忌` needs Hóa Kỵ in its own
  definition and Phase 3A forbids tứ hóa in an existence verdict. S2.6 does not relax that rule.

### Ontology-typed claims and a gate that knows the difference

`claims.py` gains `STAR_FAMILY`, `DESCRIPTIVE_CONFIGURATION` and `PALACE_STATE` beside `PATTERN`,
and every claim carries `ontology_type` and `concept_id`. `ONTOLOGY_CLAIM_KIND` is total and
one-to-one, so no kind can borrow another's wording template.

The export gate (`claims.audit_document`) adds two codes:

| Code | Fires when |
| ---- | ---------- |
| `ONTOLOGY_TYPE_RENDERED_AS_NAMED_PATTERN` | the document calls a star family, a descriptive configuration or a palace state a *cách* |
| `DEPRECATED_V1_CONCEPT_ASSERTED` | the document uses a retired V1 concept name with its old semantics |

`rendered_as_named_pattern()` matches two phrase shapes anchored to the term — `cách X` before, and
`X là/thành/đắc/hợp (một) cách` after — never the whole sentence, because a sentence may honestly
name a real cách and mention a star family in the same breath.

**Vô chính diệu is watched differently, and that is deliberate.** The phrase appears constantly and
correctly in readings through Phase 2's borrow clause, so it lives in `STATE_TERMS_V2` rather than
`ASSERTION_TERMS_V2`: mentioning it needs no claim, and *labelling* it a cách is the violation.
`ASSERTION_TERMS_V2` (which does require a claim) covers named patterns, star families and
descriptive configurations.

### Legacy ids cannot reach production

`LEGACY_MIGRATION` covers all 17 V1 concepts, each with an action, the V2 ids that replaced it, the
semantic change and `production_reachable = False` — asserted at construction, so a `True` cannot be
written. A legacy API consumer gets `deprecation_metadata()`, never the old semantics; `/api/chart`'s
`patterns` block publishes it under `deprecated`, alongside `starFamilies`,
`descriptiveConfigurations` and `palaceStates` split out from `claims`.

### The corpus diff, and what "expected" means

S2.6 is the first phase where a moved `PatternMatch` is the deliverable rather than a stop signal.
`_s26_corpus_diff` runs V1 and V2 side by side across 14 charts × 17 concepts and categorises every
row (`UNCHANGED`, `RECLASSIFIED`, `RETIRED`, `COMPLETE_TO_ABSENT`, …). A row's reason is looked up in
`LEGACY_MIGRATION`, so a concept with no migration entry is `UNEXPECTED_CHANGE` **by construction**
rather than by judgement. Acceptance is `unexpected_changes == []`.

Measured: 101 `RECLASSIFIED`, 51 `UNCHANGED`, 46 `COMPLETE_TO_ABSENT`, 25 `RETIRED`, 14 `PENDING`,
1 `COMPLETE_TO_PARTIAL`, **0 unexpected**.

### Narrative corrections a reader will actually see

| Before | After |
| ------ | ----- |
| Lá số có **cách** Sát Phá Tham. | Bộ sao Sát Phá Tham hiện diện trên bàn nguyên cục tại … |
| Cung X có **cách** Vô Chính Diệu. | Cung X vô chính diệu. |
| Kình–Đà giáp cung Y là một **cách**. | Kình Dương – Đà La tạo thế giáp tại cung Y. |
| Có **cách** Không Kiếp đồng cung. | Địa Không và Địa Kiếp đồng cung tại … |

### Tests

`check_fate_reader.py` check **(36)** covers B–N plus the corpus diff, a clean-room determinism run
and mutations **M1–M12** (each mutation is actually constructed, not merely described). Check (32)
is superseded in part: the property it tests is unchanged, but every expectation phrased in V1
concept ids is restated against V2, and V1's own immutability is still asserted there.

```powershell
cd webapp
py -3.11 tools\fate_reader_s26_package.py --out <dir> --run-tests
```

Sixteen deliverables — `s26_summary.md`, `s26_files_changed.csv`, `s26_registry_v2.json`,
`s26_v1_v2_migration.json`, `s26_star_families_fixture.json`,
`s26_descriptive_configurations_fixture.json`, `s26_pattern_matches_fixture.json`,
`s26_palace_states_fixture.json`, `s26_claims_fixture.json`, `s26_corpus_semantic_diff.json`,
`s26_narrative_diff.json`, `s26_test_results.md`, `s26_mutation_results.json`, `s26_findings.json`,
`s26_snapshot_reference.json`, `s26_report.pdf` — plus `s26_go_no_go.json`, which exits non-zero on
`NO_GO`. The shipped run is **`PARTIAL_GO`**: everything approved is implemented, and D4 and D6 are
deferred with named blockers rather than guessed.


---

## Source Locking S2.7 — the data model gets exact, and the astrology does not move

S2.6 typed the ontology and shipped it. What it left behind were four places where the **record** was
weaker than the verdict it carried — each invisible until somebody audits a sentence and cannot get
from it to a fact.

| # | The record was | Which meant |
| - | -------------- | ----------- |
| 1 | Vô chính diệu cited only the **borrowed** stars, which sit in the facing cung | A statement about cung X was proved with cung Y's stars, and "checked, has a chính tinh" was byte-identical to "never looked" |
| 2 | Ân Quang and Thiên Quý were placed on every board and nameable by nothing | `QUY_TINH_GIAP_MENH` was blocked on two missing rows, and no claim could cite either star's position |
| 3 | Every descriptive configuration cited `FR_AN_SAO_CLASSICAL_v1.0` | One umbrella id, standing for twenty-five placement rules, attached to a claim about none of them — the exact defect S1 dismantled it for |
| 4 | Existence was importance | Sát Phá Tham is on **every chart ever cast**, was correctly typed as a star family by S2.6, and still reached the model — because being real was enough to be handed over |

S2.7 fixes the four **without making the astrology one step smarter**. The hard gate is that not one
COMPLETE / PARTIAL / ABSENT moved: `detection_digest_unchanged = true`, `pattern_match_changes = 0`,
`unexpected_changes = 0`.

### The palace main-star state fact — `webapp/fate_reader/palace_state.py`

`PalaceMainStarStateFact` records the state of **all twelve** natal cung, every time, so an absence
is a measurement rather than a silence.

```
fact_id                        palace_main_star_state:<snapshot>:NATAL:<branch code>
palace_ref, layer_signature
resident_main_star_fact_ids[]  the cung's OWN resident chính tinh, from Phase 2's self_palace facet
main_star_count                == len(resident_main_star_fact_ids), enforced
state                          HAS_MAIN_STAR XOR VO_CHINH_DIEU, enforced both directions
derivation_rule_id             RULE_PALACE_MAIN_STAR_STATE_v1
source_ids[]                   scoped placement records, never the umbrella
```

Three rules make it a fact rather than a second opinion, and all three are enforced in
`__post_init__` or by the producer rather than reviewed:

- **Only resident chính tinh count.** The ids come from the partition `palace_context` already
  publishes, so there is no second definition of "chính tinh".
- **Borrowed stars never decide the state.** A VCD cung reads its 對宮's chính tinh as a *reading
  procedure*; that loan lives on the `borrowed_stars` facet and is absent from this record's inputs.
  Letting it in would make every VCD cung report `HAS_MAIN_STAR`.
- **The facing cung is never primary evidence.** `PALACE_VO_CHINH_DIEU` now cites exactly one fact —
  its own state fact — and `PalaceStateRecord` refuses to be constructed with a borrowed id in
  `fact_ids`.

`MENH_VO_CHINH_DIEU` stays a separate `NAMED_PATTERN` with its own doctrinal definition; it too now
proves itself with cung Mệnh's state fact, and records the loan under `borrowed_star_fact_ids` where
it cannot be mistaken for evidence.

The family `palace_main_star_state` is **derived, not stored**: it is a count over `star_position`
facts of the same board, so it is deliberately outside `canon.FAMILIES` (the snapshot builder does
not produce it) and inside `patterns.ALLOWED_FACT_FAMILIES` (a verdict may rest on it, because it
says only where things are). `ClaimSet.derived_facts` publishes the derivation, and `audit_chain`
therefore does the **stricter** thing rather than the easy one: a derived fact must be declared and
every one of its own inputs must be in the snapshot. Skipping ids by prefix would have let anything
starting with the right word through.

### Ân Quang / Thiên Quý — canonicalisation, not an astrology change

`tuvi.py` has always placed both deterministically — `(Văn Xương + ngày âm − 1) mod 12` and
`(Văn Khúc − ngày âm + 1) mod 12` — and they have always appeared on the board. What they lacked was
a canonical **identity**. Two rows in `canon.AUX_STAR_CODES` give the fact layer a name for something
the engine already knew, and nothing else:

- placement is **byte-identical** before and after (`placement_changes = 0`), re-derived from the
  chart in the test rather than read back from the fact it is meant to check;
- they are `phụ tinh`, carry no brightness and gain no cát/sát class;
- they resolve to the scoped record `FR_AN_PHU_TINH_NGAY_v1.0`, never the umbrella;
- **no `PatternDefinition` begins using them.** `QUY_TINH_GIAP_MENH` stays `PREREQUISITE_PENDING`:
  canonicalisation resolved the *infrastructure* half of its prerequisite, and the remaining half is
  doctrine, which §17 forbids S2.7 from choosing. Its `blocking_prerequisite` was rewritten to say
  exactly that — leaving a sentence that had just become false would be worse than moving a hash.

Two canonical star facts per chart appear, so the content-addressed **snapshot id moves on every
chart**. That is the necessary consequence of canonicalisation, not a snapshot migration; S2.7
performs none, and `UNIFIED_SEMANTIC_SNAPSHOT_REQUIRED_BEFORE_AUTHORITATIVE_REPORT_COMPOSITION`
stands.

### `ConfigurationProvenance` — a geometry is sourced by its inputs and its rule

A descriptive configuration says a piece of deterministic geometry and nothing more. That proposition
needs no doctrinal pattern source, because no book has to call it anything for it to be true. What it
needs is what it is derived from:

```
configuration_id
input_fact_ids[]         the canonical facts the geometry was read from
derivation_rule_ids[]    RULE_V2_GEOMETRY_SAME_PALACE | RULE_V2_GEOMETRY_ADJACENCY_FLANK,
                         plus RULE_V2_SAME_LAYER
source_ids[]             DERIVED from the input facts (sources.source_for_star), never supplied
provenance_status        LOCKED | SOURCE_PENDING | LEGACY_UMBRELLA_FALLBACK
unlocked_source_ids[]    the named records that are not page-locked yet
```

`StarFamilyMatch` got the same migration, for the same reason: its members are canonical star
positions with scoped records of their own, so the family now cites its concept's doctrinal source
(the relation) **plus** those records (the placements), and never the umbrella.

`DescriptiveConfiguration` refuses to be built if its `source_ids` differ from the provenance's, so
nothing downstream — least of all a narrative layer — can add one. `ConfigurationProvenance` refuses
the umbrella id outright unless the status says `LEGACY_UMBRELLA_FALLBACK`, which the S2.7 gate then
fails on. Result: `legacy_umbrella_provenance_remaining = 0`.

Every configuration is still `SOURCE_PENDING`, and §9's distinction is the whole point of the work:
it is pending because a **named, exact** record (`FR_AN_KINH_DA_v1.0`, `FR_AN_KHONG_KIEP_v1.0`, …) is
not page-locked — not because a placeholder was standing where a source should be.

### Reportability — `webapp/fate_reader/reportability.py`

Three questions had been collapsed into one:

| | |
| - | - |
| **existence** | Is it on the board? — Phase 2 and the V2 engine |
| **reportability** | Should the main narrative see it? — *this module, and nothing else* |
| **interpretation** | Is it good, bad, strong, broken? — Phase 3B, still unbuilt |

`ALWAYS_REPORT` / `REPORT_IF_RELEVANT` / `DIAGNOSTIC_ONLY`, decided per **concept**, never per chart:

- **Nothing is `ALWAYS_REPORT`.** §11 requires an explicit product decision and none has been taken,
  so the level exists and the registry is empty of it — asserted by the test.
- Named patterns, flank patterns, descriptive configurations and palace states default to
  `REPORT_IF_RELEVANT`. Star families, pattern families and anything the registry cannot evaluate are
  `DIAGNOSTIC_ONLY`.
- **Sát Phá Tham and Tử Phủ Vũ Tướng are `DIAGNOSTIC_ONLY` by explicit override.** The three stars
  always meet in tam hợp by the construction of the star system, so their presence is true of every
  chart and carries no information. S2.7 builds no relevance engine, so §12's safer reading is taken.
- There **is** no relevance engine, and the module says so instead of pretending:
  `RELEVANCE_POLICY_S27` is a *standing approval with an id*, scoped to concepts anchored to a
  location a reader can point at. Star families are outside it, which is exactly why they are
  diagnostic.
- **Reportability never uses brightness, tứ hóa, Tuần/Triệt or cát/sát** (§13). A test greps the
  serialised policy for each of those words.

Two boundaries move and no others. `llm._pattern_claim_lines` filters on
`ApprovedClaim.may_reach_main_brief`, and tells the model only *how many* concepts were withheld —
never their names, for the same reason the pending block gives a count: a list of forbidden words in
a prompt is a list of words the model has now read. And `claims.audit_document` gained
`DIAGNOSTIC_ONLY_CONCEPT_ASSERTED`, a **separate** violation code because the sentence it catches is
otherwise faultless: right type, right wording, real claim, and still noise.

**Nothing is deleted** (§15). The `StarFamilyMatch`, its `ApprovedClaim`, `/api` output and the audit
package all survive untouched; a fact that is not reportable is still a fact.

### §17 — semantic hash vs metadata hash

S2.7 changes registry *metadata*, so `RegistryV2Manifest` now publishes two numbers:

| | Covers | S2.7 |
| - | ------ | ---- |
| `semantic_hash` | only `pattern_registry_v2.SEMANTIC_FIELDS` — the fields that decide what matches | **unchanged**, pinned at `632fc5322ba1743d` |
| `hash` | the whole concept, including notes and blocking prose | moved once, for one sentence |

A test asserts the two differ and that `note`, `blockingPrerequisite`, `sourceIds`, `displayNameVi`
and `sourceStatus` are **not** in `SEMANTIC_FIELDS` — a metadata field inside the semantic hash would
make that number stop saying anything about detection.

### Tests — `check_s27_pattern_data_model()` (37)

Covers §19–§22 across all 14 corpus charts plus mutations **M1–M12** (`_s27_mutations`), each
actually constructed. Highlights: twelve state facts per chart with the count re-derived from the
canonical partition; the XOR both ways; borrowed and facing-cung stars excluded from evidence;
Ân Quang/Thiên Quý placement re-derived from the chart rather than read back from the fact under
test; every configuration's `source_ids` recomputed independently and compared; the whole
reportability map total, with no `ALWAYS_REPORT`; `DIAGNOSTIC_ONLY` absent from the real brief while
palace states still reach it; and the dangling-input case deliberately aimed at a derived fact a
claim actually cites, because breaking one nothing points at proves nothing.

```powershell
cd webapp
py -3.11 toolsate_reader_s27_package.py --freeze <before.json>   # BEFORE any change (§1)
py -3.11 toolsate_reader_s27_package.py --out <dir> --before <before.json> --run-tests
```

Sixteen deliverables — `s27_summary.md`, `s27_files_changed.csv`,
`s27_palace_main_star_states.json`, `s27_canonical_star_diff.json`,
`s27_descriptive_provenance.json`, `s27_claim_provenance_diff.json`,
`s27_reportability_registry.json`, `s27_reportability_diff.json`, `s27_narrative_diff.json`,
`s27_test_results.md`, `s27_mutation_results.json`, `s27_semantic_diff.json`, `s27_findings.json`,
`s27_snapshot_reference.json`, `s27_report.pdf`, `s27_go_no_go.json` — plus the two freezes the diff
was computed from. Without `--before` the diff sections say so rather than reporting zero, because
reporting zero changes when nothing was measured is exactly what this phase exists to prevent.

The shipped run is **`GO`**: 168 state facts (12 × 14), 2 canonical stars added, 0 placement changes,
0 legacy umbrella provenance remaining, 42 expected reportability narrative changes, 0 unexpected
changes, detection digest unchanged, 12/12 mutations killed, suite PASS.

### Findings carried forward, not solved (§28)

`FR_S27_F1` Mã đầu đới kiếm's three undetermined readings · `FR_S27_F2` Cơ Nguyệt Đồng Lương's exact
page · `FR_S27_F3` the Kình–Đà transformation-pattern architecture · `FR_S27_F4` the four unbuilt
pattern families · `FR_S27_F5` page locking, which is now the *only* thing between every
`ConfigurationProvenance` and `LOCKED` · `FR_S27_F6` the unified semantic snapshot · `FR_S27_F7` the
relevance engine, after which the two star families should be reconsidered.

---

## Phase 3C — one semantic identity: `snapshot.py`

Every layer of this engine already knew how to say *which* snapshot it belonged to. Not one of them
helped decide **what** that snapshot was.

`canon.report_snapshot` hashed the canonical facts, the ruleset and the registries. Then
`foundation.py`, `palace_context.py`, `palace_state.py`, `pattern_engine_v2.py`, `qualification.py`
and `periods.py` each took that id as an *input* and stamped it onto their own records. A reference,
never a contribution. So the following was true and nothing in the repo could see it:

> A reading could change every PatternMatch, every palace state, every qualification observation and
> its entire Bát Tự, and keep the **same** `snapshot_id`. Every consistency check in this file went
> on passing, because they all compared an id that was never going to move.

And the mirror-image defect, which is worse because it fires constantly: `report_snapshot` hashed
the **source registry**, so locking a page number for one book changed the snapshot id of *every*
chart ever cast. An identity that both omitted what it had to carry and carried what it must not.

This is `FR_S27_F6`, carried forward from S2.7 and closed here.

### Three identities, because one hash cannot mean three things

| identity | what it means | moves when |
| -------- | ------------- | ---------- |
| `semantic_snapshot_id` | what the chart and its calculation **mean** | any deterministic reader-relevant fact moves |
| `provenance_hash` | what **evidence** supports that meaning | a source id, status, edition, page or authority moves |
| `report_build_id` | the exact **report build** | either of the above, or a composition / narrative / renderer version |

A star that stays at Mão across a page-lock keeps its `semantic_snapshot_id`; the other two move. A
star that moves changes all three. That asymmetry is the whole point, and it is the thing a single
overloaded hash structurally cannot express.

`snapshot.identity_policy()` publishes the field lists as data, so a reviewer can check the policy
without reading the code, and a later phase that moves a field between identities has to move it
there too.

### Eleven components, and the id is a hash *of their hashes*

```
UnifiedSemanticSnapshot
  input_identity          birth data, hour branch, lunar date, pillars — and the VIEWING YEAR (§16)
  chart_facts             every canonical fact by factId/family/subject/value/layer
  foundation              YinYangProfile, MenhCucRelation, Tràng Sinh, natal tứ hóa
  palace_contexts         twelve reading contexts: geometry, transformations, voids, borrowed stars
  palace_states           HAS_MAIN_STAR / VO_CHINH_DIEU per cung
  patterns                Registry V2 SEMANTIC hash + every PatternMatch
  star_families           StarFamilyMatch
  descriptive_configurations
  qualifications          observed ingredients, what stays unresolved, effects
  bazi                    pillars, ten gods, strength verdict, luck run  ← new object
  periods                 every PeriodRef, on its own declared clock
        ↓
  semantic_snapshot_id = digest(component hashes + schema + ruleset)
```

Deriving the id from the component hashes rather than from one blob is what turns *"the snapshot
changed"* into *"the foundation component changed"*. The same comparison that detects a difference
localises it, with no extra bookkeeping — and it is visible in practice: changing the viewing year
moves exactly `input_identity` and `chart_facts` and nothing else, which is the annual layer and
only the annual layer.

### What is deliberately left out

Each component is an explicit **projection**, not a dump of `to_dict()`. Hashing the objects whole
would have pulled `labelVi`, `spanVi`, `participantsVi`, audit notes, facet prose and — worst — the
registry's **metadata** hash into the semantic identity. S2.7 split `MANIFEST.semantic_hash` from
`MANIFEST.hash` precisely so a metadata edit could be proved not to change detection; substituting
one for the other here would have undone that split one level up. That substitution is mutation M13.

So: prose out, display labels out, source evidence out, composition versions out, timestamps out.
`PeriodRef` contributes its clock and its boundaries, never its label.

### The identity is not an input to itself

Every record id in this app is `<kind>:<snapshot_id>:<layer>:<concept>` — and some are nested,
`actual_geometry` on a PatternMatch embeds `palace_main_star_state:<snapshot>:NATAL:HOI` several
levels down. Hashing the layers naively hashes the very id being derived.

Two mechanisms, and both are needed:

- `IDENTITY_KEYS` strips fields that **are** an identity (`snapshotId` and friends) at any depth;
- `_scrub()` replaces the bound identity wherever it appears **inside** a value, so a scoped address
  collapses to `<kind>:<SNAPSHOT>:<layer>:<concept>`.

Doing the second by substitution rather than by naming offending fields means a future layer that
invents a new scoped address is neutralised automatically. `build()` then does two passes — one at a
placeholder identity to derive the id, one at the real id so **no record carries a placeholder or a
stale reference** — and `verify_binding=True` asserts the components are byte-identical across the
two. That assertion is not decoration: it is what caught the nested geometry address.

### Bát Tự joins the same universe (§14)

There was no `BaziSnapshot` at all. The Bát Tự sections read the chart dict directly, so nothing
could prove a Tử Vi claim and a Bát Tự fact in one document came from one calculation — the
precondition for the mandatory cross-check that comes later. `snapshot.bazi_snapshot()` gives them
one addressable identity. **No Bát Tự rule is touched and the two rulesets are not merged**: only
the calculation identity is unified. Its prose (`elementBalance.notes`, the strength verdict's
evidence sentences) is excluded, being generated from the facts already in the component.

### One object with explicit layers, not a three-object chain (§17)

A `Natal → Period → Annual` chain of snapshots was evaluated and rejected, for a reason specific to
this engine rather than taste: a reading casts **one** lưu niên — the viewing year — and renders
every decade from a single board, so the chain would manufacture dozens of identity objects per
report that no consumer asks for, each one another thing that can be quoted in the wrong place. The
layering that matters is kept and made *visible* instead: `LAYER_MAP` says which component is natal,
which is period-scoped and which is annual, and the viewing year sits in `input_identity` so the
2026 and 2027 readings of one birth can never collide.

### Backward compatibility (§18)

Option B. `semantic_snapshot_id` is introduced; `canon.report_snapshot`'s `snapshotId` keeps its
**exact value and meaning** — external consumers hold it — and is published alongside as
`legacySnapshotId`, deprecated. `snapshot.migration_map()` records what replaced what. Nothing is
silently redefined, and the acceptance suite asserts the old id has not moved on any chart in the
corpus.

### The cache was keyed on nothing that could go stale

`cache._key` hashed the model's chart brief, the kind, its version, the index and the language.
Not the ruleset version, not a registry hash, not the narrative policy — none of which appear in the
text the model is shown. A reading cached before a doctrine edit was therefore served unchanged
after one. `report_build_id` is now part of the key, so an entry written under one build is
**unreachable** under the next rather than merely unlikely to be hit. That is mutation M10, and it
was a live defect, not a hypothetical.

### Published, and checked

`canon.provenance()` carries `semanticSnapshotId`, `snapshotSchemaVersion`, `provenanceHash`,
`reportBuildId`, `legacySnapshotId` and the eleven `componentHashes`; `PROVENANCE_KEYS` compares them
across consumers. The PDF's basis appendix prints all three identities and every component hash —
audit appendix, never the reader's narrative (§21). `ClaimSet` carries `semantic_snapshot_id` and
`provenance_hash`, and `assert_bound_to` makes §12's invariant executable: a claim built for one
semantic state is a **hard failure** in another, and an empty binding fails too, so a degraded build
cannot pass by accident. A per-period claim set deliberately carries no identity rather than
borrowing the report's.

`check_phase3c_unified_snapshot` covers §8 canonicalisation (key order, set order, `-0.0`, `nan`,
unserialisable objects, identity-key stripping), §13 binding, §14 Bát Tự, §15 the two clocks, §16
the annual layer, §19 cache keys, §20/§21 the build id and the appendix, §22 clean-room determinism
across two fresh interpreters with a random `PYTHONHASHSEED`, §23 five change-sensitivity cases, §24
non-semantic stability, §25 six consumers agreeing, §26 the stale-object hard fail, §27 no astrology
drift on the corpus, and §28's fourteen mutations — each killed by removing a component from the
derivation rather than by reading the constant list, because a list that names a component proves
nothing about whether the code uses it.

### The shipped run

**`GO`**. Against a freeze taken from the pre-migration tree across nine charts:
`chart_fact_changes`, `foundation_fact_changes`, `palace_context_changes`, `palace_state_changes`,
`pattern_match_changes`, `star_family_changes`, `descriptive_configuration_changes`,
`bazi_fact_changes`, `period_changes` and `technical_narrative_fact_changes` are **all 0**, and
`unexpected_changes = []`. 14/14 mutations killed, suite PASS.

Build the package with:

```powershell
py -3.11 webapp\tools\fate_reader_phase3c_package.py --freeze before.json   # on the pre-3C tree
py -3.11 webapp\tools\fate_reader_phase3c_package.py --out <dir> --before before.json --run-tests
```

### Findings

| # | severity | finding |
| - | -------- | ------- |
| F1 | HIGH | Seven deterministic layers only **referenced** `snapshot_id`; none contributed to it |
| F2 | HIGH | Source evidence was **inside** the semantic identity — a page-lock changed every chart's id |
| F3 | HIGH | Bát Tự had no snapshot object at all, so no cross-check could ever be proved |
| F4 | HIGH | The reading cache carried no identity, so a stale reading survived a doctrine edit |
| F5 | MEDIUM | Scoped record ids are nested inside geometry blobs — a naive hash hashes its own id |
| F6 | MEDIUM | `report_build_id` was briefly a **constant** for every chart: hashing a dict whose keys were `semanticSnapshotId`/`provenanceHash` had both silently stripped by the canonicaliser. Caught by asserting two charts get two build ids, which a single-chart test never would |
| F7 | LOW | `PeriodRef.to_dict()` carries display labels; they are excluded from the hash |
| F8 | INFO | S2.7's semantic/metadata registry split is reused verbatim at snapshot level |

### Carried forward, not solved

Source page locking · Mã đầu đới kiếm doctrine · Cơ Nguyệt Đồng Lương page/geometry · Kình–Đà
transformation pattern · the four unbuilt pattern families · qualification doctrine · the relevance
engine · report framework migration · full claim-token narrative migration · and, for Phase 3D,
deriving `claim_id` from `semantic_snapshot_id` so the claim layer stops needing the legacy id at all.

## Phase 3D — the Relevance Engine: `relevance.py`

Phase 3C gave the reading **one semantic identity**. Phase 3D asks the next question, and it is a
narrower one than it looks:

> Of everything this chart canonically *is*, which parts does **this section** read from?

That is a **selection** question. The reason this phase needs a whole module, a lint and fifteen
mutations is that selection turns into **interpretation** almost by accident, and when it does there
is no symptom. An engine that quietly starts letting brightness, Hóa Kỵ, cát/sát or Bát Tự strength
influence what gets picked still returns a plausible list, still passes every consistency check in
the suite, and still produces a report nobody can tell from a correct one. It has simply stopped
answering the question it advertises.

So the boundary is drawn in one sentence and then enforced three ways:

> **Relevance comes from structural relationship to the section. A Hãm star is exactly as relevant to
> Mệnh as a Miếu one, and a Hóa Kỵ is not automatically more important than anything.**

| Phase 3D answers | Phase 3D does **not** answer |
| ---------------- | ---------------------------- |
| which cung this section reads | whether what it finds there is good or bad |
| which facet of that cung a fact came from | whether a fact is strong or weak |
| which layer and which period a fact belongs to | what will happen |
| which Bát Tự domain a topic declares | whether Bát Tự **confirms** the Tử Vi reading |

### It is a selection layer, in the strongest sense

`relevance.py` creates no astrology. It places no star, rotates no palace, derives no tam hợp,
matches no pattern, computes no tứ hóa and never recalculates a pillar, a Ten God, a strength verdict
or a luck period. Every value it emits is a **reference** into
`snapshot.UnifiedSemanticSnapshot` — a `fact_id`, a `claim_id`, a `PalaceRef`, a `PeriodRef` or a
dotted path into the frozen `bazi` block. The suite checks this directly: every fact id in every
section of every corpus chart must already exist in the snapshot, or the build fails.

```
UnifiedSemanticSnapshot
        ↓
RelevanceContext          (the snapshot + two chart lookups: the cung Thân sits on, the viewing year)
        ↓
SectionDependencyDefinition   (data, versioned, one registry)
        ↓
RelevanceRecord[]         (five categorical rungs, no score)
        ↓
SectionRelevanceSet       (allowed / excluded claims, every exclusion explained, completeness)
        ↓
Phase 4 report composition — which this phase does not touch
```

### There is no number, and there cannot be one

§9 forbids `relevance_score = astrology_strength × …`, any 1–10 scale and any weighted cát/hung.
`RelevanceRecord` therefore has **no score, weight, rank or importance field**, and the suite asserts
none is ever added. The only gradation is a five-rung ladder of *structural positions*:

| rung | what earns it |
| ---- | ------------- |
| `PRIMARY` | the section's own cung, its own cell |
| `DIRECT` | what happens *to* that cell — tứ hóa landing on it, Tuần/Triệt over it, a chính tinh borrowed into it |
| `STRUCTURAL_SUPPORT` | the geometry read *with* it — tam hợp, xung, giáp, and pattern references |
| `CONTEXTUAL` | a declared supporting cung, whole; and Bát Tự domain matches |
| `DIAGNOSTIC` | present for audit, structurally unable to reach the narrative |

The rung is a pure function of `(facet, role)` — a table lookup, nothing else — and the suite pins
that table **explicitly** rather than asking the module what it says. That distinction cost a
canary: a test that compares the engine's output against the engine's own table proves only
self-consistency, and would pass happily against a table edited to rank a facet by brightness.

### The palace formula is preserved (§7)

When a cung is relevant, its **whole** `PalaceReadingContext` is referenced — bản cung → tam hợp →
xung → giáp → tứ hóa → Tuần/Triệt → VCD/mượn sao → pattern references — never resident stars alone.
All nine facets emit a record **even when the facet is empty**, because "we looked at the trine and
it holds nothing" and "nobody looked at the trine" are different states, and a selection layer that
only emits what it found cannot tell a later reader which one it is. Ranking happens *between* the
facets; a facet is never dropped to make room.

### Dependencies are data, and they say who decided them

`SECTION_DEPENDENCIES` is one versioned registry keyed by the 24 canonical section ids. Nothing is
hard-coded in a prompt or a template, because a dependency stated in four places drifts into four
different dependencies with no single place to test.

Every definition and every rule declares an **authority**, and it is `PRODUCT_POLICY` or
`FRAMEWORK_POLICY` — never `TEXTUAL_DOCTRINE`. "The career section reads Mệnh + Quan + Tài + Di +
Nô" is a decision about *this report*; presenting it as a classical requirement would be a
fabricated citation in the one layer whose entire job is traceability. `AUTHORITY_TEXTUAL_DOCTRINE`
exists in the vocabulary precisely so `validate_registry()` can refuse it — a vocabulary that omits
the forbidden value cannot express the mistake it is meant to prevent.

**Thân is not a palace code.** It is not one of the twelve cung; it *stands on* one, and which one
is a property of the chart. Writing `"THAN"` into a palace list would be a category error that
happens to be right on no chart at all, so it is declared as a **role** (`than_role`) and resolved
per chart. The corpus check asserts the resolved cung differs across charts, which is what catches a
value that has quietly become a constant.

### Layers and periods: what actually leaked

A natal section cannot receive a đại vận or lưu niên fact, a đại vận section receives exactly one
decade, and a lưu niên section receives exactly one year nested in exactly one decade. Both filters
read the layer **off the fact**, never off where the fact was used.

The subtlety that produced a real bug: the canonical layer holds **two kinds** of period-scoped fact
and they must be matched differently.

- `palace_mapping` carries an **exact** layer (`DECADE#4`, `ANNUAL:2026`), one row per branch per
  board, never deduplicated. Matched on the layer string, full stop.
- `transformation` carries a **bare** layer (`DECADE`, `ANNUAL`) and *is* deduplicated by cycle —
  `canon.transformation_facts` refuses to emit one fact twice, so a decade whose palace stem repeats
  an earlier decade's has no fact carrying its own cycle id. Matched on the cycle recorded on the
  fact: by **stem** for a decade, by **year** for a lưu niên.

A first cut used stem matching for both. It silently imported **decade 2's twelve palace labels into
decade 4's section** — the fact ids look plausible, the palace names are real, they are just the
wrong board. This is exactly the adjacent-decade leakage §32 names, and the test that was supposed
to catch it did not, because the pool handed to the filter had already been narrowed to the right
decade. The fix was to hand the filter **every** decade's mappings and let it do the work, so a
weakened filter changes the record's contents instead of changing nothing. With that, the canary
bites: `3D §32: mục đại vận rò dữ kiện của đại vận khác: ['DECADE#2']`.

Matching by stem is not a recalculation and cannot import a *different* fact: two decades that match
there are two decades the fact layer already decided are the same cycle. Refusing to reverse the
deduplication would instead give half the decades an empty tứ hóa list, which §23 names by
name — never silently produce a thin section.

### Bát Tự: a domain match is not a verdict

Topic → Bát Tự domain is a declared mapping (`OFFICER`, `WEALTH`, `RESOURCE`, `PEERS`, `OUTPUT`,
`DAY_MASTER`, `LUCK_PERIOD`), addressed through the `groupId` the Bát Tự layer already publishes —
never through the Vietnamese group names, which are display strings this module has no business
hard-coding. Facts are dotted paths into `snapshot.bazi`, resolved generically, and the suite asserts
every one of them resolves.

`BAZI_DOMAIN_MATCH` means **"these Bát Tự facts belong to the same report topic"**. It does not mean
"Bát Tự supports the Tử Vi conclusion". The four `CrossCheckResult` values stay exactly where Phase
3C left them, Phase 3D writes none of them, and the suite greps every serialised set to prove it —
in particular `NO_DIRECT_CORRESPONDENCE` is never promoted by facts merely being selected next to
each other.

Two sections declare **no** domain and say why on the record rather than in a comment:

| section | why the domain is empty |
| ------- | ----------------------- |
| `TOPIC_RELATIONSHIP` | the framework has not defined one; reading Quan/Sát or Tài as "the spouse" would be a guess. Recorded for review. |
| `TOPIC_HEALTH` | §19 forbids inventing medical correspondences. Five-element → pathology is exactly what this phase must not do. |

`undefined_bazi_note` carries the reason, so an empty tuple can never be read as an oversight.

### Reportability is obeyed, not renegotiated

`DIAGNOSTIC_ONLY` concepts — both star families, every pattern family, and anything S2.7 has not
ruled on — become `DIAGNOSTIC` records: present for audit, structurally unable to reach
`allowed_claim_ids`. §12 forbids Phase 3D inventing a "report the family when it touches Mệnh"
policy, so there is **no branch that could**. `ALWAYS_REPORT` remains empty and the suite fails if it
stops being; S2.7's policy is not adjusted to make content appear.

### Every exclusion is explainable, and a broken section says so

A claim is a *candidate* only if it touches a fact the section selected — listing all three hundred
claims against every section would bury the handful of refusals that mean something. Candidates are
refused with exactly one of six reasons: `DIAGNOSTIC_ONLY`, `WRONG_LAYER`, `WRONG_PERIOD`,
`SOURCE_PENDING_ASSERTION`, `NOT_IN_SECTION_DEPENDENCY`, `NO_RELEVANCE_RULE`.

Completeness has four states, and the ordering matters:

| state | meaning |
| ----- | ------- |
| `ERROR` | a **required** dependency did not resolve. Career without a Quan Lộc context is `ERROR`, never a short section. |
| `PARTIAL_UNSUPPORTED` | something declared produced nothing — a missing supporting cung, a domain that resolved to no facts. |
| `PARTIAL_SOURCE_PENDING` | everything resolved, but rests on a module whose source is still open. Today every palace-reading section is here, which is the same thing the release gate already says about the report. |
| `COMPLETE` | nothing outstanding. A concept excluded for being `SOURCE_PENDING` does **not** demote a section — §23 says so explicitly. |

### The summary contract (§21), defined and not implemented

`SummaryAllowedClaimSet ⊆ TechnicalRelevantClaimSet`, enforced in `SectionRelevanceSet.__post_init__`
*and* by `assert_summary_subset`. A claim reaches the summary-safe set only when every fact it rests
on was selected at `PRIMARY` or `DIRECT`. `PLAIN_LANGUAGE_SUMMARY` itself selects nothing and reports
`PARTIAL_UNSUPPORTED`: a summary section that quietly selected facts would be the very "raw chart
facts reach the summary model" leak the contract exists to prevent.

### No LLM, and no narrative migration

§25: no model chooses relevance, and there is no place in `build_section` where one could. §26: the
production report is not rewritten, no section is reordered, the PDF is untouched. The only outputs
are `relevance_debug.json` and `relevance_debug.md`, and the suite asserts `pdf.py` and `render.py`
still contain no reference to this module at all.

### The lint (§8/§35)

`interpretation_lint()` walks this module's own AST and fails if relevance code *reads* an
interpretation signal — as an identifier (`x.brightness`), a literal subscript (`fact["brightness"]`)
or a `.get("…")`. Its scope is stated precisely so it cannot be over-read: it does **not** flag prose
in docstrings, nor a signal name appearing as data. `BAZI_DOMAIN_PATHS` names `dayMasterStrength`
because §19 lets the finance topic *select* the day-master verdict as a Bát Tự fact, and selecting a
fact is not the same act as consulting it to rank one. This is also why `_resolve_bazi_path` walks a
dotted path generically: a literal `bazi["dayMasterStrength"]` in engine code would be an
interpretation signal in engine code, and the lint would — quite correctly — refuse it.

A lint rather than a convention, because "we simply do not do that" is not a property a build can
verify, and this particular failure produces no exception and no visibly wrong output.

### What the suite checks

`check_phase3d_relevance` (**39**) covers §3 stable machine-readable ids, §4/§27 the registry and its
authorities, §6/§28 every topic's exact primary and supporting cung with no unrelated cung pulled in,
§5 that `CORE_MENH` does not become "all palaces relevant", §7/§29 the complete palace formula and
that no fact is invented, §11/§12/§30 reportability (`DIAGNOSTIC_ONLY` never reaches an allowed
claim, both star families stay diagnostic, `ALWAYS_REPORT` stays empty, fact existence unchanged),
§18/§31 layers (no record mixes two non-`UNSCOPED` layers; natal sections take no đại vận/lưu niên
fact), §16/§17/§32 periods (the right decade for the viewing year, annual nested in its decade, no
adjacent-decade or other-year leakage, and the decade's own board actually present so the leak test
proves something), §19/§20/§33 Bát Tự (every path resolves in the snapshot, no cross-check verdict
anywhere, health and relationship empty *with a recorded reason*), §21/§34 the summary subset,
§9/§35 the pinned ladder and the lint, §22 every exclusion explained, §23 all four completeness
states including a deliberately removed Quan Lộc context, §26 the debug artefacts and the untouched
renderers, §36 the eight-chart corpus, and §37's fifteen mutations.

### The freeze held (§1)

Phase 3D added one module and one check; it changed no production module. Across the suite the four
identities are byte-identical to the pre-3D tree — semantic `463fe46fbe7009b7`, provenance
`0a16e798eabf3520`, build `e4929b3ebd203252`, legacy `a71c7f5ac2e1980c` — and Pattern Registry V2's
semantic hash `632fc5322ba1743d` did not move. No star placement, tứ hóa, palace geometry,
`PatternMatch`, Bát Tự, `PeriodRef` or foundation fact changed, so the `PHASE3D_BLOCKED` condition
was never reached.

### Carried forward, not solved

§24's claim-id migration is **recorded, not attempted**. Claim ids are still derived from the legacy
snapshot id upstream, and §24 explicitly permits deferring it: every `RelevanceRecord` already binds
`semantic_snapshot_id` directly, so relevance is in the new universe whatever the claim ids say, and
forcing an id rewrite would have blocked the Relevance Engine on work it does not need.
`CLAIM_ID_MIGRATION` names the state on the registry manifest so it cannot be forgotten.

Also carried forward: a `PRODUCT_POLICY` rule for star families should one ever be approved (§12
requires it be explicit, with a stable reason code, and reviewed separately), Bát Tự domains for
relationship, and Phase 4's actual report composition.

## Phase 4A — report composition, claim-first: `composition.py`

Phase 3D answered "which facts does this section read?" and stopped there, deliberately: §26 of that
brief forbade it from touching the narrative. Phase 4A is the first phase that **composes a report
out of the answer**, and it migrates the first four sections onto the new path:

```
UnifiedSemanticSnapshot → SectionRelevanceSet → ApprovedClaims → ReportComposition
```

Every arrow narrows, every narrowing is deterministic, and the model appears only after the last one
— as connective tissue between tokens it cannot alter.

### The files

| File | What it owns |
| ---- | ------------ |
| `composition_registry.py` | §2 — the section list, versioned as data. **A leaf module**: it imports nothing from `fate_reader`, so `snapshot.py` can read it without a cycle. |
| `composition.py` | §3–§6, §22, §24, §25, §31, §32 — the records, the semantic claim ids, the strict renderer, the status object, the orchestration. |
| `section1.py` | §7 — Dữ liệu lá số & cấu trúc. |
| `section2_adapter.py` | §8, §9 — brings Phase 1's `section2.py` into the composition; does not rewrite it. |
| `section3.py` | §10–§15 — Mệnh, Thân, Phúc Đức, and the synthesis that is allowed to conclude nothing. |
| `section4.py` | §16–§21 — cách cục & điểm nổi bật, with no qualification anywhere. |
| `tools/fate_reader_phase4a_package.py` | §27 — builds `OLD_REPORT` and `NEW_FRAMEWORK_V1` over a corpus and diffs them. |
| `tools/fate_reader_phase4a_freeze.py` | §1 — the pre-migration freeze, so §26 is proven rather than asserted. |
| `authority.py` | The route authority: one pipeline decision, one entry point, fail-closed under flag ON. |
| `tools/fate_reader_route_authority.py` | The evidence that the flag now selects the served pipeline, on seven charts × both states. |

### The server owns the report's shape

`ReportCompositionDefinition` is built at import, so a malformed registry fails the process rather
than a request. Its Phase 4A slots are:

| Order | Section | State | Composed from (relevance) |
| ----- | ------- | ----- | ------------------------- |
| 1 | `INPUT_AND_STRUCTURE` | REQUIRED | `INPUT_AND_STRUCTURE` |
| 2 | `FOUNDATION` | REQUIRED | the four `FOUNDATION_*` sets |
| 3 | `CORE_MENH_THAN_PHUC` | REQUIRED | `CORE_MENH`, `CORE_THAN`, `CORE_PHUC` |
| 4 | `PATTERNS_AND_HIGHLIGHTS` | REQUIRED | `PATTERNS_AND_HIGHLIGHTS` |
| 5–7 | `TOPICS`, `DECADE`, `ANNUAL` | **FUTURE** | — (Phase 4B/4C; §29, §30) |

> Superseded in part by Phase 4B: `TOPICS` is now `REQUIRED` and composes from the ten
> `TOPIC_*` relevance sets. `DECADE` and `ANNUAL` are still `FUTURE`, still Phase 4C's.

`FUTURE` is a declared state, not a missing key, and a `FUTURE` slot that names a relevance section
raises — otherwise "not migrated yet" would read as "migrated" to anything walking the registry,
which is the "looks complete" failure §25 exists to prevent.

`assert_client_selection` is what makes §2 real: a client may *ask* for sections, and the server
still returns its own list. A duplicate id, an unknown id and a missing required id are all errors;
the one thing a client can never do is shorten the report.

### Claim ids move to the semantic snapshot — by dual publication

Phase 3D recorded `CLAIM_IDS_STILL_DERIVED_FROM_LEGACY_SNAPSHOT_ID_RECORDED_FOR_PHASE4`. Phase 4A
resolves it the way §5 permits: **dual publication**, not an in-place rewrite.

Rewriting `claims._claim_id` would renumber every claim in the legacy pipeline — the one still
serving nine topic sections and every period reading — for no benefit to them. Instead
`semantic_claim_id()` derives a `sc_…` id from exactly §5's six inputs (`semantic_snapshot_id`,
kind, sorted `fact_ids`, `rule_id`, layer signature, section semantic role), and
`SemanticClaimCatalogue` keeps the map **both ways** so audit history survives. New `ReportSection`
records carry only `sc_…` ids and `ReportSection.__post_init__` refuses anything else.

The claim's **text is deliberately not** an id input: two claims saying the same thing about the same
facts under the same rule are the same claim however they are worded, so a rewording must not
renumber the document.

### The four-layer section, and what "checked" means

Every interpretive subsection carries A/B/C/D (§6). Two properties are worth stating because they
look like omissions:

- **`INTERPRETATION_RULES`, `CROSS_SYSTEM_RULES` and `SYNTHESIS_RULES` are all empty.** So layer B is
  `FACT_ONLY` everywhere, every cross-check verdict is `NO_DIRECT_CORRESPONDENCE`, and
  `CoreProfileSynthesis.output_claim_ids` is `()`. `BaziCrossCheck` **raises** if given a verdict
  other than `NO_DIRECT_CORRESPONDENCE` without a rule id, and `CoreProfileSynthesis` raises if given
  an output claim without a synthesis rule. The emptiness is enforced, not merely observed.
- **Facet completeness is data, never prose.** §11 wants proof that all eight facets of the palace
  formula were checked, and §11 also says `flank = ABSENT` need not be written. Both hold because
  `Subsection.facets_checked` carries the status map: a test asserts every facet was checked, and the
  reader is never told about an absence that carries no meaning.

`section3.py` reads `pattern_engine_v2.natal_reading_model_v2`, not the bare Phase 2 context set —
Phase 2 leaves `pattern_matches` at `NOT_EVALUATED` on purpose, and shipping a section that never
checked one of its eight facets while looking complete is exactly the defect the facet vocabulary
exists to prevent. This was caught by the §37 check, not by review.

### An unknown token is a hard failure

`ClaimSet.render` deletes an unknown token and reports it, which is right for a pipeline that checks
its output afterwards. `SemanticClaimCatalogue.render` **raises `UnknownClaimToken`**, because a
Phase 4A section is composed *of* claims: shipping the sentence minus its technical clause is the
"conclusion without premise" defect the render gate already had to be built to catch.

`compose_narrative` implements §31 exactly: reject the draft, retry **once** with the violations
supplied, then fall back to `deterministic_section_lines`. §32's floor is real — the whole report
renders with no model in the process, and `render_lines` is that path.

### The presentation policy — short headings, one legend, and what may repeat

`composition_registry.py` declares a **presentation policy** (`PRESENTATION_POLICY_VERSION_ID`,
currently `FR_REPORT_PRESENTATION_v1.0`) that owns everything about how much scaffolding the report
reprints, and nothing about what it asserts. It exists because the final cutover audit measured 124
verbatim-repeated lines in the fixture's report, of which the largest part was the same explanatory
paragraph printed under all forty subsections.

- The four layer headings are short — `A · Dữ kiện`, `B · Luận giải`, `C · Bát Tự`, `D · Tóm tắt` —
  and layer B and C carry their state as a compact suffix (` — chỉ dữ kiện` for `FACT_ONLY`,
  ` — chưa có đối chiếu được cấp phép` for `NO_DIRECT_CORRESPONDENCE`).
- `PRESENTATION_LEGEND_VI` carries the long explanation of what each layer is and what those two
  states mean, and `render_lines` prints it **once** at the head of the document. The text still
  ships in the same words; it moved, it was not deleted.
- `PresentationState` is document-level memory shared across sections. It de-duplicates standing
  explanatory copy in **layers B and C only**. Layers A and D are never suppressed: a technical
  assertion that stops being rendered is a different report, and `audit_technical_assertions` reads
  every technical line back out of the exported PDF precisely to catch that.
- The natal synthesis narrative was a verbatim second copy of its own six parts' layer-B lines, so it
  is now rendered once — the parts keep it, attributed to 6.1–6.6.
- `plain_summary` compresses **claim by claim**, never by character count. It names whole claims while
  the result stays inside `SUMMARY_LENGTH_RATIO` of the technical layer it summarises, then says how
  many remain and where they are. When the technical layer is a single short line, restating it cannot
  simplify it, so the summary is `PRESENTATION_SUMMARY_REFER_BACK` — it refers back to layer A rather
  than repeating it. `PlainSummary.claim_ids` is unchanged in every case: *which* claims a summary
  rests on is semantics, *how many are spelled out* is presentation.

**`RENDERER_VERSION` is bumped whenever this policy changes**, which is what moves `report_build_id`
while `semantic_snapshot_id` and `provenance_hash` stand still. That asymmetry is the whole of §26 and
is asserted by `fate_reader_presentation_pass.py`, not assumed.

#### Two audit detectors had to be redefined, and the redefinition is itself audited

`USA-01` used to fire on *any* line rendered more than once, and `USA-04` counted cross-check
**objects** whose verdict was `NO_DIRECT_CORRESPONDENCE`. Neither could be cleared without breaking a
rule the same audit enforces: a claim adopted by several sections is legitimately rendered in each of
them (semantic reuse), and every cross-check object and verdict is mandatory. So they now measure the
defects they are named for — repeated **textual duplication**, and how many times the same
explanation is **printed** — while still reporting the raw counts beside them.

An exclusion list is a way to stop measuring, so `PRESENTATION_MARKERS_VI` is closed, published, and
capped by `PRESENTATION_MARKER_CEILING`, with a per-marker length limit. The audit's
`presentationPolicy` check treats a breach as a **technical blocker**: the audit being disarmed is a
more serious event than anything it would have reported.

#### `USA-02` is open, and it is a denominator

Removing the reprinted scaffolding pushed `technicalLines / totalLines` from 0.542 to 0.633, past
`USA-02`'s 0.6 threshold — with the numerator unchanged at 649. Measured on a basis no renderer change
can move (technical lines as a share of the object model's own content lines) the report was **0.646
technical before this pass and 0.646 after**, so it did not become more technical; the old denominator
was counting duplicated boilerplate as reader-facing material. Clearing it needs a *content* decision —
§14's technical appendix, or cross-referencing duplicate renderings — which changes which technical
facts a section shows rather than how they are worded, so it is recorded rather than implemented
inside a presentation pass.

### Section 4 says what is present, not how good it is

With zero verified qualification rules, §18 makes this section structural. `qualification_violations`
is a blunt substring lint over a flattened string, and it is applied to the engine's *own* output —
a qualification word in a line the engine wrote would be an engine bug, and it is the kind an edit
introduces quietly. The lint's bluntness is a feature: it caught the section's own disclaimer quoting
the forbidden words, which was reworded rather than the lint being made cleverer.

Type-safe wording (§17) is not re-implemented here. S2.6 already gave every V2 concept its own claim
kind and sentence shape, so this module emits the claim's engine-authored text and never formats a
concept name itself — the only wording that was type-checked is the only wording that ships.

Highlights (§20) join on the **concept**, not on `RelevanceRecord.claim_ids`, which is empty by
design: claim admission is tracked in `allowed_claim_ids`. Reading that empty tuple as "nothing was
selected" produced an empty highlights list on a chart with three, which is why the join is
documented rather than obvious.

### §26 — one identity moves, two do not

| Identity | Phase 3D | Phase 4A | Why |
| -------- | -------- | -------- | --- |
| `semantic_snapshot_id` | `463fe46fbe7009b7` | **`463fe46fbe7009b7`** | No astrology fact moved. |
| `provenance_hash` | `0a16e798eabf3520` | **`0a16e798eabf3520`** | No source registry changed. |
| `report_build_id` | `e4929b3ebd203252` | **`99211ecad9038eee`** | Composition and narrative policy both changed. |

`REPORT_COMPOSITION_VERSION` is now read from `composition_registry` (`FR_REPORT_COMPOSITION_v2.0`,
bumped to `v3.0` by Phase 4B),
and `report_build_id` additionally hashes `composition_registry.registry_hash()` — so adding a
section moves the build id even without a version bump. The check asserts both halves: that the
registry hash participates, and that the two semantic identities did **not** move. Had they moved,
§1's `PHASE4A_BLOCKED` condition would have applied.

### Cutover (§27) — both pipelines, flag off

`NEW_FRAMEWORK_V1` is built and tested on every run; the flag only decides whether it is
*authoritative* for a served reading.

| | |
| - | - |
| Env var | `FATE_READER_NEW_FRAMEWORK` (`1`/`true`/`yes`/`on`) |
| Default | **off** — §27 wants corpus comparison before Sections 1–4 change under readers |
| Reported at | `GET /fate_reader/config` → `reportComposition.newFrameworkAuthoritative` |
| Definition at | `GET /fate_reader/composition` |

The old pipeline is untouched. §29 and §30 hold: no topic section and no đại vận / lưu niên migrates
in this phase, and the period engine is unchanged.

### The controlled cutover attempt, 2026-08-18 — stopped before enable

A controlled cutover ran to the point of flipping the flag and **stopped there**, verdict
`CUTOVER_FAILED_BEFORE_ENABLE`. The reason is worth writing down, because everything *around* the
flag is ready and it is the flag itself that is not:

> **`FATE_READER_NEW_FRAMEWORK` has no consumer.** `api.new_framework_authoritative()` is read in
> exactly one place — the `/fate_reader/config` response — and `composition.build_report`
> (`NEW_FRAMEWORK_V1`) has no caller outside `webapp/tools`. No served route, no template and no
> client script reads either.

So enabling it would make `/fate_reader/config` report `newFrameworkAuthoritative: true` while every
served reading still came from `OLD_REPORT`. That is not a cutover; it is the config asserting an
authority the server does not implement — precisely the half-migrated state the field was added to
make visible, inverted into a false statement about the product. Verified both ways: statically
(one caller, no production caller of `build_report`) and empirically, by running the frozen build
locally with the variable at `1` and at `0` — `newFrameworkAuthoritative` flips, and the served
payload is byte-identical.

What the same run *did* establish, all green, on commit `af0ba0c`:

| Step | Result |
| ---- | ------ |
| Rule retirement (above) | `DISABLED_PENDING_DOCTRINE`, proven non-semantic over seven charts |
| Frozen build | semantic `463fe46fbe7009b7` · provenance `0a16e798eabf3520` · build `1dd519893f92c4c4` · composition `FR_REPORT_COMPOSITION_v4.0` (`07f66e59bbede054`) · renderer `FR_CLAIM_RENDERER_v4.0` · pattern registry `e636abb81d9c7211` · source registry `f46d55a21c38b2ad` |
| Health | `/health`, `/health/db`, `/fate_reader`, `/fate_reader/config` all 200 |
| Live smoke | 7 charts (main fixture, missing-requirements, vô chính diệu, Tý/Tỵ Mệnh, opposite sex + other year, Tuần/Triệt, source-pending): 7/7 build, 7/7 export a real PDF, 8 sections, 10 topics, annual present |
| Live identity | live `semantic_snapshot_id` and `provenance_hash` rebuilt from the *served* chart equal the frozen build's, 7/7 |
| Containment | 0 containment blockers, 0 safety blockers; the unsupported 5.8 synthesis sentence still absent |
| Regression | `check_fate_reader.py` OK; 600-chart sweep, 0 build failures; corpus 4/4 |
| Rollback | flag unset in production; `FATE_READER_NEW_FRAMEWORK=0` restores the reported state with no code revert |

**The next step is a development task, not a cutover one:** make `composition.build_report` the
source of Sections 1–8 for a served reading when the flag is on, keep `OLD_REPORT` when it is off,
then run the cutover again unchanged. Until the flag selects a pipeline, it must stay off.

### Route authority wiring, 2026-08-18 — the flag now selects the pipeline

That development task is done. `webapp/fate_reader/authority.py` is the **one** place that decides
which pipeline a reader is served, and every user-facing report path goes through it. The flag is
still **off** in production: this task wired the switch, it did not throw it.

| | |
| - | - |
| Router | `fate_reader/authority.py` — `active_pipeline()` decides, `build_authoritative_report()` serves |
| Decision points | exactly one. `api.NEW_FRAMEWORK_FLAG` and `api.new_framework_authoritative` are aliases of the router's, not a second reader |
| Served paths | `POST /api/report` (the page's document) and `POST /api/export-pdf` (the file) |
| Fail-closed | `AuthorityError` → `502 report`. **Under flag ON there is no path back to `OLD_REPORT`** |
| Cache | the pipeline participates in `cache._key`; `OLD` carries the empty token |
| Rollback | `FATE_READER_NEW_FRAMEWORK=0`/unset. No code revert, verified 0 → 1 → 0 in one process |

**Why the old pipeline is passed *in* rather than reimplemented.** `build_authoritative_report`
takes the caller's existing old builder as `old_document`. With the flag off it calls exactly the
code that ran before the router existed and returns what it returned, so "before wiring" and "after
wiring, flag off" are the same code path with one branch in front of it — which is what makes the
byte-equality below a proof rather than a hope.

**Why the PDF discards what the browser posted.** The export route has always been handed
`sections[]` assembled by the page. Under `NEW` that would be the client choosing the pipeline by
another name, and it is precisely how a page on NEW and a PDF on OLD would ship together with
nobody able to see it. So under `NEW` the rows are dropped and the document is recomposed from
`chartData`. The response also carries `X-Fate-Reader-Framework`, so the pipeline behind a served
file is observable **without changing the file** — flag-off bytes are still the old route's bytes.

**Why `OLD` has an empty cache token.** Both directions are separated either way, because `NEW`
writes under a key `OLD` cannot form. Leaving `OLD` empty additionally means shipping the wiring
does not orphan every reading already cached in production — a cache flush charged to real model
calls, for a change that is supposed to be invisible while the flag is off.

**Routing is not semantics.** `semantic_snapshot_id` and `provenance_hash` are untouched by the
flag and the flag is deliberately not folded into them; `report_build_id` stays the identity of a
report implementation. Verified, not asserted — see the semantic diff below.

**Why `share-email` is not in that list.** It does not build a report; it transports the sections
the reader ticked, as already-formatted HTML. Under `NEW` the page's own picker offers the composed
report and the old panels are hidden, so what it carries follows the pipeline automatically. It is
recorded in `route_inventory.json` with `usesAuthorityRouter: false` for exactly that reason —
stated, not omitted, because an export path nobody listed is how HTML and email drift apart.

Evidence, from `python tools\fate_reader_route_authority.py` (verdict
`ROUTE_AUTHORITY_WIRING_COMPLETE`), seven smoke charts × both flag states:

| Check | Result |
| ----- | ------ |
| Report routes using the router | `/fate_reader/api/report`, `/fate_reader/api/export-pdf` — 2/2, none outside |
| Served report switches with the flag | 7/7 `OLD_REPORT` → `NEW_FRAMEWORK_V1` |
| PDF switches with the flag | 7/7, and `config`/report/PDF agree on the pipeline in all 14 servings |
| Flag OFF equivalence | 7/7 PDFs identical to the pre-wiring path over every byte except the render timestamp |
| Flag ON equals the frozen NEW build | 7/7 identical `semantic_snapshot_id`, `provenance_hash`, `report_build_id`, section set; 8 sections, 10 topics, decade + annual present |
| Cache | 7/7 keys distinct across pipelines; the OLD key is unchanged by the wiring |
| Rollback | `OLD → NEW → OLD` in one process, no code revert |
| Semantic drift | none |
| Routing mutations | M1–M8 killed, 8/8 |
| Build / PDF errors | 0 / 0 |
| Production flag after deploy | **OFF (unset)** — production still serves `OLD_REPORT` |

The mutations are the point of the exercise, because each one is a way this wiring could have been
theatre: M1 the flag moving `/config` and nothing else (the defect this replaced), M2/M3 the page
and the PDF on different pipelines, M4 the client choosing, M5 a `NEW` failure quietly serving
`OLD`, M6/M7 a cached report crossing the boundary in either direction, M8 the flag leaking into
`semantic_snapshot_id`.

**Recommended next action:** rerun the existing controlled NEW framework cutover prompt unchanged.

### What Phase 4A deliberately did not do

- **No interpretation doctrine was added.** Every layer B is `FACT_ONLY`, which is a statement about
  the source registry, not about the pipeline.
- **No qualification rule was added**, so Section 4 ranks nothing.
- **No cross-system rule was added**, so every Bát Tự verdict is `NO_DIRECT_CORRESPONDENCE`.
- **Sections 5+ were not touched**, and their slots say so with a phase attached. (`TOPICS` was
  migrated in Phase 4B; `DECADE` and `ANNUAL` remain untouched and belong to Phase 4C.)
- **The legacy claim ids were not deleted.** They remain resolvable through the migration map and are
  never asserted in a Phase 4A section.

## Phase 4B — the ten topic readings: `topics.py`

Phase 4A composed Sections 1–4 out of claims and left the topics — sự nghiệp, tài chính, tình cảm and
the rest — on the old prose path, in a slot marked `FUTURE`. Phase 4B fills that slot. Ten topics
move onto the same pipeline, with one extra arrow that matters:

```
UnifiedSemanticSnapshot → SectionRelevanceSet → PalaceReadingContext → ApprovedClaims
→ (licensed interpretation) → Bát Tự cross-check → plain summary → ReportSection
```

Đại vận, lưu niên and the final period synthesis are **not** migrated (§35). No `PeriodRef` is read
or written, and the topic readings are natal/core only.

### The files

| File | What it owns |
| ---- | ------------ |
| `composition_registry.py` | §3 — `TopicSlot` and `TOPIC_SLOTS`: the topic list, versioned as data alongside the section list, and `assert_client_topics`. |
| `topics.py` | §5–§30 — `TopicReadingContext`, `TopicConclusion`, `TopicSectionStatus`, the per-topic composition and the TOPICS section builder. |
| `composition.py` | one new line in `build_report`'s builder table, plus `source_status_for_completeness` split out of `source_status_for`. |
| `tools/fate_reader_phase4b_package.py` | §32 — both frameworks over a corpus, per-topic completeness, and the §2 drift check pinned rather than printed. |
| `tools/fate_reader_phase4a_freeze.py` | reused unchanged — it already freezes exactly what §2 freezes, so the before/after diff *is* the evidence. |

### Nothing about the astrology moved, and that is checkable

§2 freezes the semantic snapshot, provenance, component hashes, canonical facts, FoundationFacts,
`PalaceReadingContext`s, Pattern V2 results, the Bát Tự snapshot, `PeriodRef`s, the
`SectionRelevanceSet`s, Sections 1–4 and the approved/rejected claim sets. The freeze tool was run
before and after; across all three fixtures **exactly one field differs**:

| Identity | Phase 4A | Phase 4B | Why |
| -------- | -------- | -------- | --- |
| `semantic_snapshot_id` | `463fe46fbe7009b7` | **`463fe46fbe7009b7`** | No astrology fact moved. |
| `provenance_hash` | `0a16e798eabf3520` | **`0a16e798eabf3520`** | No source registry changed. |
| `report_build_id` | `99211ecad9038eee` | **`afb7347456652cb5`** | Composition and narrative policy changed (§31). |

Sections 1–4 were checked a second way, because "we did not edit those files" is not evidence: their
composed JSON was hashed at `HEAD` and again after the migration, on three charts, and the digests
are identical. `COMPOSITION_VERSION` moved `2.0 → 3.0` and `NARRATIVE_POLICY_VERSION` `v2.0 → v3.0`
(topic narrative policy is new); `RENDERER_VERSION` deliberately did **not**, because the renderer
did not change and a version that moves for company is a version nobody can read.

Had either semantic identity moved, §2's `PHASE4B_BLOCKED` would apply — which is why the package
tool pins the frozen values instead of printing them.

### The server owns the topic structure, and there is still only one dependency registry

`TopicSlot` carries a stable `topic_id`, an order, a report number (`5.1`…`5.10`), a display heading
and **a reference to a Phase 3D relevance section**. What it deliberately does not carry is which
palaces the topic reads: that is `relevance.SECTION_DEPENDENCIES`, and §4 forbids a second registry.
A slot that named its own palaces would be that second registry, and the two would drift the first
time one was edited alone.

`assert_client_topics` mirrors `assert_client_selection`: a client may ask, and the server answers
with its own list. Dropping a required topic, duplicating one and injecting one are errors; asking
for a different order is allowed to be *asked* and cannot take effect. `topic_id` and `title_vi` are
separate fields precisely so a heading can be rewritten without renumbering anything.

`ReportCompositionDefinition.__post_init__` additionally refuses a `TOPICS` slot whose relevance list
disagrees with `TOPIC_SLOTS`. §3's "a client cannot drop a topic" is worth nothing if the server can
drop one by omission.

The registry participates in `registry_hash()`, so it reaches `report_build_id` (§31): adding,
removing or reordering a topic moves the build id and moves nothing else.

### The brief's framework, and who wins when they disagree

§4 prints an expected palace framework and then says, in terms, that if it differs from Phase 3D the
**Phase 3D registry wins**. It was compared row by row and it agrees, with one wrinkle worth
recording: for `INNER_LIFE` the brief lists Thân among the supporting palaces, while the registry
expresses the same thing as `than_role=CONTEXTUAL` — Thân is not a fixed cung, so a registry cannot
name it in a palace list without being wrong on every chart but one. No registry edit was made, and
the check asserts the registry's values rather than the brief's.

That `than_role` is also why the topic reads its palace roles from the **relevance records** rather
than from `primary_palaces`: on the 6/5/1987 fixture Thân sits in Phu Thê, so `PERSONALITY`'s primary
palaces resolve to Mệnh, Phúc Đức *and* Phu Thê. The records are where that decision actually landed.

### One palace formula — §5

Every palace any topic reads is a `PalaceReadingContext` from
`pattern_engine_v2.natal_reading_model_v2`, the same call Section 3 makes and for the same reason
(the bare Phase 2 set leaves `pattern_matches` at `NOT_EVALUATED`). `topics.py` contains no geometry:
no tam hợp arithmetic, no opposition lookup, no borrowed-star resolution, no palace-name lookup — even
`_palace_id` *parses* the subject reference Phase 3D wrote rather than asking the chart, because
asking the chart would be a second resolver.

`Subsection.facets_checked` carries `PALACE.facet → status` for every palace and all nine facets, so
the check "CAREER did not read Quan Lộc its own way" is a data assertion rather than a code review.

### Claim-first, and no model at all

A topic is composed **without calling an LLM**. Every technical line is an approved claim's own
`text_vi`, so §34's deterministic rendering is not a fallback that gets exercised when something
breaks — it is the only path there is. Across four corpus charts the package tool reports
**0 technical lines not carried by a claim**.

Ordering is the engine's (§9): each claim takes the strongest relevance tier any record carrying its
facts was given, and claims are sorted `PRIMARY → DIRECT → STRUCTURAL_SUPPORT → CONTEXTUAL`. Only the
first three tiers are narrated; `CONTEXTUAL` claims stay in the topic's licensed set — they are
selected, auditable and available to the summary and the appendix — and the count of what was not
narrated is stated in layer B. "Do not dump every fact" is an instruction about the narrative, not a
licence to drop a selection Phase 3D made.

### Two narrowings compose to nothing — the §27 mistake worth recording

`PERSONALITY` reads the same three palaces Section 3 publishes in full, so §27 forbids reprinting the
block. The first implementation applied **two** narrowings: keep only the primary tier, *and* drop
every claim Section 3 had already printed. On a real chart the second removed everything the first
had kept, and the topic came out as a heading, a pointer and no content — which is not what "do not
duplicate the full technical block" asks for. One mechanism now does the job: `PERSONALITY` narrates
its primary tier (17 lines against Section 3's 100 on the 6/5/1987 fixture), carries every relevant
claim id as a reference, and points the reader at Mục 3 in layer B.

### The Bát Tự slot is mandatory; eight of ten are correctly empty

Every topic carries layer C. The facts come from `relevance_set.bazi_records` and nowhere else, so no
topic can widen what it quotes or recalculate any of it (§24). Only `CAREER` and `FINANCE` declare a
Bát Tự domain in Phase 3D; the other eight get §25's rendering verbatim:

> Ruleset hiện chưa có đối chiếu Bát Tự được cấp phép cho chủ đề này.

**and that counts as complete.** `HEALTH` and `RELATIONSHIP` are the two the brief singles out, and
the registry's `undefined_bazi_note` on both says why the silence is deliberate; each topic records
`BAZI_DOMAIN_UNDEFINED_BY_REGISTRY:<topic>` so a reader can tell "no rule" from "not looked at".

With `CROSS_SYSTEM_RULES` empty every verdict is `NO_DIRECT_CORRESPONDENCE`, and `BaziCrossCheck`
**raises** on any other verdict without a named rule — so "cannot become `SUPPORTS` without a rule"
is a property of the type, not of this module's good behaviour. The enum is never printed; the note
says it in the reader's language.

### What each topic refuses, on the record

A reader cannot tell "the engine had nothing to say" from "the engine refused to say it", and the
second is what matters when someone asks why the report is quiet about divorce or diagnosis. So every
topic records its refusals as named codes — 44 in total on a corpus chart — six shared
(`INTERPRETATION_WITHOUT_LICENSED_RULE`, `BRIGHTNESS_AS_OUTCOME_WITHOUT_RULE`,
`TRANSFORMATION_AS_OUTCOME_WITHOUT_RULE`, `TUAN_TRIET_AS_DELAY_WITHOUT_RULE`,
`UNLICENSED_MULTI_PALACE_SYNTHESIS`, `TENDENCY_UPGRADED_TO_CERTAINTY`) plus per-topic ones such as
`CAREER_AS_EXACT_JOB_TITLE`, `FINANCE_HOA_LOC_AS_WEALTH`, `RELATIONSHIP_AS_DIVORCE_PREDICTION`,
`CHILDREN_AS_EXACT_COUNT`, `PROPERTY_AS_INHERITANCE_EVENT` and the five health ones.

`HEALTH` is checked hardest (§41): its technical lines, summary and cross-check note may not contain
`ung thư`, `đột quỵ`, `tâm thần`, `tử vong`, `tuổi thọ`, `chẩn đoán` or `mắc bệnh`, while its layer B
**must** say `KHÔNG phải chẩn đoán y khoa`. The disclaimer is scanned separately from the assertive
layers, because a rule that cannot tell a disclaimer from a prediction forces you to delete the
disclaimer.

### `TopicConclusion` exists and is never used, on purpose

§11 permits a structured conclusion when licensed interpretation exists. `INTERPRETATION_RULES` is
empty, so none is built — and `TopicConclusion.__post_init__` refuses any strength, risk, condition
or confidence that does not name the claims it came from. An empty schema is not filled in; it is a
shape waiting for a rule.

### Completeness — `TopicSectionStatus`

| State | Means |
| ----- | ----- |
| `COMPLETE` | Everything resolved and a licensed interpretation applied. |
| `COMPLETE_FACT_ONLY` | Finished; there was no interpretation rule to apply. |
| `COMPLETE_WITH_SOURCE_PENDING` | Finished; some component still has an unlocked source. |
| `ERROR` | A primary palace did not resolve. The only unusable state. |

`status` reports the source-pending case ahead of the fact-only one deliberately: whether an
interpretation rule existed is already carried verbatim by `interpretation_status`, so letting
`status` repeat it would cost the record its only chance to say something else. All ten topics
currently reach `COMPLETE_WITH_SOURCE_PENDING`. §30's closing line — "less prose does not mean
incomplete" — is why this is two fields and not one number.

### A claim is re-issued twice, and reading the map backwards is silent

The bug this phase actually hit. `migrate_claims` issues `legacy → sc_A`; then every section that
adopts the claim issues `sc_A → sc_B` with its own section role. `composition.adopt` records the
reverse hop **only for the first adopter**, so a topic that resolves its claims by reading
`semantic_to_legacy` backwards gets an answer that is right for whichever section adopted first and
wrong for everyone else. The symptom is not an exception: the intersection with
`summary_allowed_claim_ids` comes out empty and every topic's summary silently disappears, which
reads exactly like a chart with nothing to summarise. Section 3 has the same latent issue, masked by
a `or migrated[:4]` fallback.

`topics.py` therefore carries the legacy id forward from the point it is still correct, and exposes it
as `TopicComposition.legacy_claim_ids` so the audit trail and the tests read the same map the builder
did.

### Cutover (§32) — still both pipelines, still flag off

`FATE_READER_NEW_FRAMEWORK` remains **default off**, and the check asserts it. Phase 4B does not make
the new framework authoritative; that is a candidate only after Phase 4C and a final end-to-end
audit. `tools/fate_reader_phase4b_package.py` is how the comparison is read, and §33 governs the
diff: an old technical statement that is supported migrates through claims, and one that is
unsupported, wrongly typed or an unlicensed synthesis is corrected or omitted. Correctness beats word
count.

### What Phase 4B deliberately did not do

- **No interpretation doctrine was added.** All ten layers B are `FACT_ONLY`.
- **No cross-system rule was added**, so all ten verdicts are `NO_DIRECT_CORRESPONDENCE` and eight
  Bát Tự domains stay empty.
- **No synthesis rule was added**, so no topic draws a conclusion from two palaces together.
- **No qualification rule was added**, so no topic prose ranks anything.
- **The Phase 3D dependency registry was not edited.** Not one line — which is what made proving the
  §2 freeze a matter of running a tool rather than an argument.
- **Đại vận and lưu niên were not migrated**, `PeriodRef` was not touched, and both slots still say
  `FUTURE` with `4C` attached.

## Phase 4C — the last three sections: `natal_synthesis.py`, `decade.py`, `annual.py`

Phase 4A composed Sections 1–4, Phase 4B the ten topics, and both left the same three slots marked
`FUTURE`. Phase 4C fills them and **closes the composition**: tổng hợp nguyên cục, đại vận and lưu
niên become sections 6, 7 and 8, all `REQUIRED`, and `future_sections` is now empty (§26). That
emptiness is the point rather than a tidy-up — while any slot was future, "this report is complete"
meant "complete for the sections that exist", which is a sentence nobody can act on.

```
UnifiedSemanticSnapshot → PeriodRef → SectionRelevanceSet → layer-safe PalaceReadingContext
→ Approved Semantic Claims → (licensed synthesis) → Bát Tự period cross-check
→ plain summary → ReportSection
```

### The files

| File | What it owns |
| ---- | ------------ |
| `composition_registry.py` | §4 — the full eight-slot manifest at `COMPOSITION_VERSION 4.0`. No `FUTURE` slot remains. |
| `period_context.py` | §7/§14/§18 — `LayerBinding`, `LayerActivation`, `BaziPeriodCrossCheck`, `DecadeReadingContext`, `AnnualReadingContext`, the period claim minting, and the reading-order step vocabulary. |
| `natal_synthesis.py` | §5/§6 — SECTION 6, the conservative editorial synthesis and the amplification guard. |
| `decade.py` | §7–§13, §22 — SECTION 7, one composition per đại vận, the eleven-step record, the verdict/event guards. |
| `annual.py` | §14–§21, §23 — SECTION 8, the viewing year only, bound to its active decade. |
| `composition.py` | §3 — `ClaimAdoption`, the many-to-many adoption relation, `adopt(..., adopter=…)`, and §26's `COMPLETE_FACT_ONLY`. |
| `relevance.py` | four public doors (`period_palace_id`, `layer_facts`, `cycle_id_for`, `tam_phuong_of`) so period modules read facts through the engine that selected them instead of resolving palaces a second time. |
| `tools/fate_reader_phase4c_package.py` | §29/§30/§40 — the output package, the OLD-vs-NEW classification, and the full eight-section PDF. |

### §3 — the Phase 4B claim-adoption bug, fixed at the source

Phase 4B recorded a defect it had to route around: a claim admitted by several sections was
**re-issued once per section**, and the reverse map kept only the first adopter. Nothing raised. A
topic asking "which claim was this?" got an answer belonging to whichever section adopted it first,
its intersection with `SummaryAllowedClaimSet` came out empty, and every topic summary silently
looked like a chart with nothing to summarise.

The cause was in the claim's *identity*: Phase 4A's `semantic_claim_id` included a `section_role`,
so one proposition adopted by four sections was four claims with four ids. §3 forbids exactly that —
"no duplicate semantic claims should be created merely to avoid many-to-many adoption" — so the fix
is to take the section out of the identity and put adoption where it belongs:

| Before (4A/4B) | After (4C) |
| -------------- | ---------- |
| id = `f(snapshot, kind, facts, rule, layer, **section_role**)` | id = `f(snapshot, kind, facts, rule, layer)` |
| `legacy → semantic` effectively one-to-many, read back as first-adopter | genuinely one-to-one, correct for **every** adopter |
| "who used this claim?" unanswerable | `ClaimAdoption {semantic_claim_id, section_ids[]}`, queryable both ways |

`SemanticClaimCatalogue` now carries `adoptions` (claim → sections) and `adopted_by_section`
(section → claims), with `sections_for`, `claims_adopted_by`, `is_adopted_by` and `legacy_for`.
`CLAIM_ID_POLICY_VERSION` moves to `v2.0` so an archived Phase 4A artefact stays legible as having
been minted under the old policy.

Measured on the corpus: **61–66 of ~300 claims are adopted by more than one section, and the most
shared claim is used by 15**. Before this change that number could not be computed at all.

Two consequences worth stating:

- **Section 3's latent fallback is gone.** It ended its summary lookup with "…or the first four
  claims", which was load-bearing in the worst way: the lookup beneath it was wrong, so the fallback
  fired routinely and summarised an arbitrary prefix. A summary built from a set nobody selected is
  not a smaller summary, it is an unlicensed one. Removing it was only safe *because* the lookup no
  longer guesses, and a check greps the source so it cannot come back.
- **Section 6 became possible.** "Which facts do several independent sections read?" is the natal
  synthesis's core query, and it has no answer under a first-adopter map.

### §9/§16 — layer identity is typed, never textual

The single defect a period section must not have is reading one period's facts under another. Phase
3D already found adjacent-decade leakage matched by branch text, and the reason is arithmetic: two
decades ten years apart legitimately share a chi and can share a can, so *any* test that reads the
text of a period identifies nothing.

`LayerBinding` therefore carries four things — layer type, signature (`DECADE#4` / `ANNUAL:2026`),
`PeriodRef` and `sourceCycleId` — and `owns_fact()` compares the fact's own `layer` field to the
signature. That is the only admission test in the module, and there is deliberately no
"facts near this branch" selector for anyone to reach for.

The layer signature also enters every period claim, which is what makes `DECADE#2` and `DECADE#4`
different claims even when they carry identical stems. Measured across four charts × twelve decades:
**zero claims shared between any two decades, and zero facts admitted from a foreign layer.**

### §10 — a natal board is not a decade board

Tử Vi reads a decade *over* the natal chart, so the stars under a decade Mệnh are natal residents
that the decade activates. Calling them decade residents is one rename away at all times, and it
turns "Kình Dương ở Ngọ" into "đại vận có Kình Dương" — a sentence about a different object. So the
four things §10 separates are four record kinds (`FACT_ROLES`), and every natal palace a period
reaches is carried as a `LayerActivation` with a rule id, never as a resident fact.

`LayerActivation` also fixes a subtler error found while building it. The first draft gave every
activation the same first few mapping facts of the layer; an auditor following a claim about Quan
Lộc would have arrived at a fact about a different cung. It surfaced as a claim-id collision — three
activations citing one fact set collapse to one id with three different sentences — but the
collision was the symptom and the miscitation was the defect. `mapping_facts_for_palace()` now cites
the facts of the cung the activation is actually about, and an activation with no such fact is not
written at all: §18 is a permission, not an obligation.

### §8/§15 — the reading order is a record, not a habit

§8 lists eleven steps for a decade and §15 twelve for a year, and adds that a step may not be skipped
because the narrative would be shorter. A prose-first pipeline cannot honour that: a step that
produced no sentence is indistinguishable from a step nobody ran. So each step writes its outcome
into the read model, and the vocabulary distinguishes `CHECKED`, `CHECKED_NONE_FOUND`,
`CHECKED_WITHHELD_UNLICENSED` and `NOT_CHECKED` — with the check failing on the last one.

### §13/§34 — two clocks that stay two

A Tử Vi đại vận is ten whole ages on the âm-age clock; a Bát Tự luck pillar starts on a fraction of
a year off the solar terms. The cross-check block prints both spans with their own boundaries,
records the overlapping civil years, and stops:

- boundaries are **never** forced to match — rounding a pillar to the decade's start moves it by up
  to a year for every reader;
- overlap is arithmetic and is **not** agreement. `verdict` stays `NO_DIRECT_CORRESPONDENCE`
  because `CROSS_SYSTEM_RULES` is empty, and `BaziPeriodCrossCheck` refuses any other verdict
  without a named rule, so this is a property of the type rather than of good behaviour;
- a decade with no overlapping pillar gets an honest empty block, not the nearest pillar.

### §12/§17/§19 — what the period sections will not say

Four rule registries are empty, and each is empty for a different reason so that they can be granted
independently:

| Registry | Would license | State |
| -------- | ------------- | ----- |
| `INTERPRETATION_RULES` | "đại vận này thuận cho…" | empty → every layer B is `FACT_ONLY` |
| `PERIOD_PATTERN_RULES` | a cách completed across natal + decade | empty → same-layer only, facts presented separately |
| `CROSS_LAYER_SYNTHESIS_RULES` | natal + decade + annual → a fourth technical claim | empty → selection across layers yes, synthesis no |
| `EVENT_PREDICTION_RULES` | marriage, job loss, illness, … | empty → no event, from one fact or from many |

Both period modules run every line they emit — including their own fixed copy — through a verdict
word list and an event word list. These are engine-written sentences, so a hit would be an engine
bug; the guard exists because "make the period section read less clinically" is exactly the later
edit that would introduce one.

### §23 — one year, and why not more

The production report renders the **viewing year only**. Generating a decade of annual prose is both
unrequested and unsafe: every extra year is another surface for the adjacent-year leak §16 forbids.
`build_year(ctx, year)` takes the year as an argument so an audit tool can sweep a corpus; the
section's own `rendered_years()` returns exactly one.

An annual reading binds **year + active decade + annual layer** (§16). Two of the three is not
enough: bound to year alone, 2026 and 2027 share facts the moment their stems repeat; bound to layer
alone, the year floats free of the decade §14's read model needs to place it. Checked directly —
2026 and 2027 share **no** claim.

### §26 — a fourth report status, because three collapsed two things

`COMPLETE_FACT_ONLY` is new. A report can be complete, fully sourced, and still assert no
interpretation anywhere because no interpretation rule is licensed; Phase 4A reported that as
`COMPLETE_WITH_SOURCE_PENDING` — via the blocked assertions every section honestly records — which
told a reader to wait for a page reference that was never the problem. Blocked assertions are still
reported and no longer *downgrade* the status: a refusal is a finished decision, not an open one.

### Identity: one field moved, and it is the right one

| Identity | Phase 4B | Phase 4C | Why |
| -------- | -------- | -------- | --- |
| `semantic_snapshot_id` | `463fe46fbe7009b7` | **`463fe46fbe7009b7`** | No astrology fact moved. |
| `provenance_hash` | `0a16e798eabf3520` | **`0a16e798eabf3520`** | No source registry changed. |
| `report_build_id` | `9ddcb371b7c2fbf0` | **`5d1c3a1ffb2e7622`** | Composition `3.0 → 4.0` and narrative policy `v3.0 → v4.0` (§27). |

`RENDERER_VERSION` deliberately did **not** move: the renderer did not change, and a version that
moves for company is a version nobody can read.

### Acceptance, measured

`py -3.11 tools\fate_reader_phase4c_package.py` reports `PHASE4C_COMPLETE` on four charts:

- 8/8 sections built, `future_sections == []`;
- **0** orphan technical assertions;
- **0** claims shared between any two decades;
- **0** unexpected differences in the OLD-vs-NEW classification;
- the full PDF renders through the production `pdf.build` path — 8 sections, ~1200 lines, and
  `pdf.verify_complete` reports nothing dropped.

`check_phase4c_periods()` in `tools/check_fate_reader.py` adds the §31–§38 suite, including fifteen
mutations (first-adopter identity, adjacent-decade leakage, adjacent-year leakage, natal star as
decade resident, malformed layer signatures, activation without a rule or without a target, a Bát Tự
pillar forced onto the Tử Vi clock, overlap promoted to `SUPPORTS`, a Tử Vi period in the Bát Tự
slot, synthesis without a rule, a legacy claim id in a period section, a missing required section, a
period verdict, an event prediction, and "repeated therefore stronger"). All fifteen are killed.

### What Phase 4C deliberately did not do

- **The flag stays off.** `FATE_READER_NEW_FRAMEWORK` remains default off (§28); `NEW_FRAMEWORK_V1`
  is built beside `OLD_REPORT` and compared, not switched on.
- **No astrology engine was touched.** No natal calculation, star placement, tứ hóa table, Bát Tự
  calculation, `PeriodRef` boundary or `PatternMatch` semantic changed — which is why the identity
  table above has two unmoved rows.
- **No rule was added to any of the four registries.** Every "we cannot say that" in the period
  sections is the honest state of the rule base, not a placeholder.
- **No second palace resolver, no second period calculator.** The period modules read through
  `relevance.py` and `periods.py`; the four new public helpers exist so that stays true.

## The final cutover audit — `tools/fate_reader_final_cutover_audit.py`

Phase 4C closed the composition, so the remaining question is no longer "does the new framework
build" but "may it be switched on". That decision needs one artefact rather than a conversation,
and this tool is it. It **never enables the flag** — it asserts `newFrameworkAuthoritative = false`
throughout and records the flag state in the freeze block, because an audit that quietly turned the
subject on has answered a different question from the one asked.

```powershell
cd webapp
py -3.11 tools\fate_reader_final_cutover_audit.py                 # summary to stdout
py -3.11 tools\fate_reader_final_cutover_audit.py --selftest      # the detector negative control
py -3.11 tools\fate_reader_final_cutover_audit.py --package DIR   # the 31-file output package

py -3.11 tools\fate_reader_presentation_pass.py --before BEFORE --package AFTER
```

`fate_reader_presentation_pass.py` reruns that audit unchanged and then diffs the build against a
package captured before a presentation change, along the four axes such a change could damage:
semantic identity, repetition, the Bát Tự cross-check, and the summaries. The semantic diff is the
strict one — a moved `semantic_snapshot_id`, `provenance_hash` or unique technical assertion set is
`PRESENTATION_PASS_BLOCKED`, while a moved `report_build_id` is the *expected* signal that the
renderer changed at all. It writes `presentation_*.json`, `presentation_pass_summary.md`,
`presentation_test_results.md` (20 properties the pass could have broken) and
`final_cutover_audit_rerun_verdict.json` alongside the full audit package.

It audits the **product**, not the architecture: the report is built through
`composition.build_report` → `deterministic_section_lines` → `pdf.build`, and the technical
assertions are read back out of the **rendered PDF text** with `pypdf`, so a line that traces
perfectly in memory and vanishes at export is caught. `pypdf` is a development dependency like
Pillow for the icon generator — it is deliberately **not** in `requirements.txt`, and its absence
degrades to `pdfTextAvailable: false` rather than to a silent pass.

### Two things it does that a checklist would not

**It filters context, because a Vietnamese keyword search is worse than useless.** The report's own
containment sentences say things like *"đây là mô tả cấu trúc, không phải dự đoán tốt xấu"* — which
contains both "tốt" and "xấu" and is the framework refusing to make that judgement. The first run
of this tool reported 27 qualification violations, 147 unlicensed interpretations and 2 health-safety
violations, and **every one of them was a disclaimer**. `CONTAINMENT_MARKERS` and `_split_hits` sort
hits into assertions and containment sentences; both are written to the package, only the first
blocks. Class C is decided by the product's own `composition.validate_draft` rather than by a second
definition invented in the audit.

**Its zeros are tested.** Every count in the package is a zero, and a zero has two explanations: the
product is clean, or the detector is broken — and these detectors were *tuned against a passing
product*, which is the classic way to tune them down to nothing. `--selftest` shows each detector a
sentence it must reject and a lookalike it must not (a lunar date `10/10/1975` is not a score out of
ten; `4.2 điểm nổi bật` is a heading, not a strength score). 16/16 must pass, or the audit's clean
sheet means nothing.

### What it found: the framework cannot build one chart in ten

The four-chart corpus answers *is the report correct*. It cannot answer *does the report exist*,
because a chart that raises never becomes a row in any audit — it is simply absent, and absence is
what a fixture-shaped audit cannot see. `audit_build_robustness` therefore sweeps a 600-chart grid,
and **60 of them (10%) cannot be built at all**:

| | |
| - | - |
| Symptom | `snapshot.build()` raises `TypeError: '<' not supported between instances of 'dict' and 'dict'`, so `composition.build_report()` raises too — there is no report, not a degraded one |
| Root cause | `pattern_engine_v2.py` builds `PatternMatch.missing_requirements` as a tuple of dicts (`{kind, value, reason}`); `snapshot.py` line 432 calls bare `sorted(match.missing_requirements)`. Python compares dict with dict as soon as a match is missing **two or more** requirements |
| Why 10% | One missing requirement never compares. Only charts where some pattern misses two or more trip it, and no fixture does |
| Why nobody noticed | `claims._unified_binding` catches it and degrades to an empty binding, so the **old** framework keeps serving. The defect is invisible in production *because the flag is off* |
| Recommended fix | Sort with a stable key, or pass it through `_canonicalise` as `requiredGeometry` already is. Every chart that builds today has 0 or 1 entry, so a keyed sort is byte-identical for them — `component_hashes`, `semantic_snapshot_id` and `provenance_hash` do not move |

Per §31 of the audit brief the defect is **recorded, not patched**: it is a semantic/technical
failure, and the only fixes the brief permits an auditor to make are presentation ones. The verdict
is therefore **`CUTOVER_BLOCKED`**, and it is *computed* from the blocker lists rather than written,
so it cannot say READY while a blocker is present.

Everything else passed on all four charts: 649 technical assertions traced to claims with zero
orphans and zero missing from the rendered PDF, 311 fact references resolved against the snapshot,
zero wrong-layer / unlicensed interpretation / unlicensed qualification / unlicensed synthesis /
invented cross-system / event-prediction / health-safety findings, all 8 sections and 10 topics
complete, 12 đại vận with zero claim leakage, independent Tử Vi and Bát Tự clocks, and a
deterministic fallback whose technical assertion set is identical with every `llm` entry point
forced to raise.

The 12 remaining findings are presentation only (`EXCESSIVE_REPETITION`, `REDUNDANT_BAZI_NOTICE`,
`SUMMARY_NOT_SIMPLER_THAN_TECHNICAL`) and do not block a cutover on their own.

**That blocker is now fixed** — see the next section. The table above is kept as the record of what
the audit found, because the reason the defect was invisible is the more useful half of it.

## The cutover hotfix — `tools/fate_reader_hotfix_package.py`

The audit's one blocker is repaired in `snapshot.py::_component_patterns`:

```python
"missingRequirements": sorted(
    (_canonicalise(requirement) for requirement in match.missing_requirements),
    key=_stable_key,
),
```

Not a hand-written `key=lambda r: (r["kind"], r["value"], r["reason"])`. `_canonicalise` and
`_stable_key` are the module's **own** canonical serialiser and total order — the same pair already
used for every `set` and, two lines above, for `requiredGeometry`/`actualGeometry`. Reusing them
means the ordering covers every semantic field the record carries **including any added later**,
which a hand-written tuple of three keys silently would not: a fourth field would join the record,
change nothing about the order, and quietly make two distinct requirements sort equal.

### Why a fix to this line needed a proof, not a test

`missingRequirements` feeds the patterns component, which feeds `semantic_snapshot_id` and
`provenance_hash`. A change here that reordered, renamed or dropped a field would **re-identify
every chart in the product** — quietly, and far more expensively than the crash it repairs. So the
tool captures the identity of all 600 sweep charts *before* the change and requires it back
afterwards:

```powershell
cd webapp
py -3.11 tools\fate_reader_hotfix_package.py --freeze before.json    # BEFORE the fix
py -3.11 tools\fate_reader_hotfix_package.py --sort-regression       # §3's cases
py -3.11 tools\fate_reader_hotfix_package.py --package DIR --baseline before.json
py -3.11 tools\fate_reader_hotfix_package.py --assemble OUT --audit-dir A --hotfix-dir DIR
```

| Measured | Result |
| -------- | ------ |
| Grid sweep, the audit's own 600 charts | **0 build failures**, was 60 |
| Charts that could not build and now do | **60** |
| New failures | **0** |
| Charts whose `semantic_snapshot_id`, `provenance_hash` and full `component_hashes` are byte-identical | **540 of 540** that built before |
| Corpus charts whose technical assertion set, rendered lines or pattern component moved | **0 of 4** |
| Sort regression | **5/5**, and every multi-record case raises against the pre-hotfix expression |

The sweep grid is **imported from the audit module**, not restated, so "the sweep the hotfix ran"
and "the sweep the audit ran" cannot drift apart — which is the entire claim being made.

### The regression has to be able to fail

A test written after a fix usually passes for the wrong reason. Each case therefore also runs the
*pre-hotfix* expression (`sorted(records)`) against its own records and records the result in the
artefact, so `hotfix_sort_regression.json` shows that the ≥2 cases raise without the fix rather than
asserting it. Run against the unfixed tree the regression scores **2/5**; against the fixed tree,
5/5.

**Order independence is asserted on every case, not tested as one of them.** Each case is serialised
in up to six input permutations and every permutation must produce the identical canonical list and
hash. `sorted()` on an already-ordered list is indistinguishable from no sort at all, so the absence
of an exception proves nothing on its own — reproducibility of the snapshot id is the property that
matters, and it is a property of the *content*, not of the order the engine happened to append in.

### Verdict after the rerun

`CUTOVER_READY_WITH_MINOR_FIXES` — 0 technical, 0 safety and 0 containment blockers, deterministic
fallback valid, flag still off. The 12 rows of presentation findings in the verdict are **three
findings seen on four charts** (`USA-01 EXCESSIVE_REPETITION`, `USA-04 REDUNDANT_BAZI_NOTICE`,
`USA-06 SUMMARY_NOT_SIMPLER_THAN_TECHNICAL`); none is semantic, and none is implemented here.
`hotfix_presentation_findings.json` classifies each with the reason it was left: they are policy and
editorial decisions about reader-facing output — how every subsection is framed, how a mandatory and
separately-audited cross-check block is compacted — rather than defects, and a blocker hotfix is the
wrong change to make them in.

## Source Locking S2.8 — the claim was trusted because its inputs were true

The final presentation PDF carried this under **5.8 Nhà cửa & tài sản, `A · Dữ kiện`** — the layer
headed *data*, the one a reader is entitled to read as engine-computed fact:

> Việc nhà cửa, tài sản hoặc thỏa thuận gia đình **dễ phát sinh tranh luận** và **phải sửa hồ sơ
> hoặc phương án**. Thiên Cơ Hóa Khoa **cho đường xử lý** qua kế hoạch, dữ liệu và giấy tờ rõ; Triệt
> **khiến tiến trình khó đi thẳng** ngay từ lần đầu.

…while the final cutover audit reported `unlicensed_interpretation_count = 0`.

**Both were true, and that is the finding.** The sentence is licensed: it is the `narrative_vi` of
`CO_CU_MAO_NATAL_KHOA_KY_TRIET_DIEN`, a named rule citing five real canonical facts. Every detector
asked whether a rule existed, and one did. Nothing asked **what kind of statement it is**, and
therefore **which layer may carry it** — so an interpretation walked into the fact layer holding a
valid passport.

### The trace, in full

| # | Stage | Value |
| - | ----- | ----- |
| 1 | PDF line | `5.8 · A · Dữ kiện` · bullet 4 |
| 2 | rendered token | `Subsection.technical_lines_vi[3]` |
| 3 | semantic claim | `sc_15caa1357478` (legacy `c_f54330b61e80`) |
| 4 | kind | `SYNTHESIS` |
| 5 | rule | `CO_CU_MAO_NATAL_KHOA_KY_TRIET_DIEN@1.0`, `output_type=TRANSFORMATION_EFFECT` |
| 6 | source | `FR_CROSS_SOURCE_SYNTHESIS_2.1`, `authority=CROSS_SOURCE_PRODUCT_SYNTHESIS`, `source_location=SOURCE_PENDING`, **declared in no registry** |
| 7 | claim producer | `claims._synthesis_claims` ← `synthesis.synthesize_chart` |
| 8 | layer producer | `topics.build_topic`, adopter `TOPICS/5.8/A_TECHNICAL` |

**Why three separate audits all passed it**, each for a different reason — which is why no single
fix would have found it:

- `audit_interpretation` reads only `interpretation_lines_vi`. It never looks at layer A.
- `audit_synthesis` checks the claim's `rule_id` against the named registry. The rule is real.
- `audit_provenance` resolved the rule's source through `_declared_source_ids()`, which added
  **every synthesis rule's own `source_id`** as a "derivation" source. A rule vouching for its own
  source is not provenance, and it is how an id declared nowhere was reported `LOCKED`.

### The contract — `claims.py`

Correctness is **structural**: kind, rule, producer, provenance. The text lint is defence in depth
and is never the primary mechanism.

| Concept | What it says |
| ------- | ------------ |
| `claim_class(claim)` | `FACT`, `INTERPRETATION`, `SYNTHESIS`, `EVENT`, `QUALIFICATION`. Only `KIND_SYNTHESIS` is conditional: `NO_SYNTHESIS_RULE` means *a rule looked and declined to merge*, so the claim is a juxtaposition of facts and is fact-class. A synthesis claim naming a **real** rule is a conclusion. |
| `LAYER_ALLOWED_CLASSES` | Layer A (`Dữ kiện`) and layer D (its summary) carry `FACT` only. Layer B may carry interpretation and synthesis. |
| `PRODUCER_OWNERSHIP` | producer → the kinds it may build. Only `_synthesis_claims` may build a synthesis claim, and only after the contract clears it. |
| `interpretation_publishable` | An interpretation or synthesis may be asserted only if its rule's source is edition-locked. This is §20's existing release policy, applied where it was never applied. |
| `effect_findings` | Nine controlled phrase families (`CAUSAL`, `TENDENCY`, `FACILITATION`, `OBSTRUCTION`, `CANCELLATION`, `DELAY`, `MAGNITUDE`, `VERDICT`, `OUTCOME`), sentence-scoped, with negation markers skipped. |
| `audit_claim_containment` | The final gate, over the **catalogue** as the document renders it. |

`composition.adopt` is the **one door** that enforces the layer contract, because every producer
already routes through it and the adopter id (`TOPICS/5.8/A_TECHNICAL`) names the layer. It is not
in `Subsection`, which holds claim ids it cannot resolve, and not in each producer, because "every
producer remembers" is exactly the assumption the canary disproved: `topics.build_topic` put every
claim it was handed into `technical_lines_vi` and had no reason to think otherwise.

### What actually changed in the report

The conclusion is **refused at the producer** and the canonical facts stay. 5.8's layer A keeps
`Điền Trạch gốc`, `Cự Môn tại địa chi Mão`, `Thiên Cơ tại địa chi Mão`, `Hóa Khoa Thiên Cơ của
nguyên cục`, `Hóa Kỵ Cự Môn của nguyên cục` and `Triệt tại địa chi Mão`; in place of the conclusion
it now carries the separate reading of the same facts. **No new rule was created to keep the
sentence** (§14): the rule that existed rests on a source nobody has locked, and that is the answer.

Two smaller repairs, both of the same shape — a sentence that said more than its data:

- **`section2._bazi_lines`** printed `Thập thần của các can trong tứ trụ: Giáp, Ất, Bính, Đinh, Mậu,
  Kỷ.` `stemTenGods` is a dict keyed by **all ten heavenly stems**, so iterating it yielded its
  *keys*, the `isinstance(g, dict)` branch never ran, and `[:6]` cut the table to six. The wording
  also claimed the four pillars' stems, which are `Đinh, Ất, Ất, Tân`. It now reads
  `Thập thần của can bốn trụ, so với nhật chủ Ất: Năm Đinh — Thực Thần; Tháng Ất — Tỷ Kiên; Ngày Ất
  — nhật chủ; Giờ Tân — Thất Sát.` The data was always correct; only the renderer was wrong, so this
  is `CORRECTED_MISLABELLED_FACT` and does not block cutover.
- **`section1`** printed `mọi dữ kiện trong phần này đều đã khóa nguồn`, derived from
  `source_status_for(relevance_set)` — the *relevance engine's completeness*, printed as an absolute
  statement about provenance. It is now computed by `claims.section_source_status` from SECTION 1's
  own rendered claims, and it distinguishes the two things §11 warns about conflating: every SECTION
  1 claim rests on `FR_USER_SUPPLIED_BIRTH_DATA`, which is **deterministic**, not edition-locked.
  There is no edition and no page, so "khóa nguồn" borrowed the vocabulary of a check that never
  happened.

### Identity

`semantic_snapshot_id` and `provenance_hash` **do not move** — no canonical fact and no source
changed, and the refused claim participated in report composition only. `report_build_id` moves
because `RENDERER_VERSION` moved to `FR_CLAIM_RENDERER_v4.0`, which is exactly what that constant
exists to record.

### Measured

```powershell
cd webapp
python tools\fate_reader_claim_containment.py --mutations
python tools\fate_reader_claim_containment.py --package claim_containment
python tools\fate_reader_final_cutover_audit.py
```

| Measured | Result |
| -------- | ------ |
| Rendered claims carrying effect language, before | **1** (the canary, fixture 1) |
| Rendered claims carrying effect language, after | **0** |
| Rendered claims by class, after | `FACT` 301, `INTERPRETATION` 0, `SYNTHESIS` 0 |
| Synthesis rules that ever produce a conclusion in the corpus | **1 of 6** — so the blast radius is exactly the leak |
| Mutations M1–M10, injected as approved claims *after* construction | **10/10** |
| Rendered claims citing a source declared in no registry | **0**, was 3 |
| 600-chart sweep | **600/600 built**, 0 failures |
| `semantic_snapshot_id` / `provenance_hash` drift | **0 of 4 charts** |

The mutations are injected into the **catalogue** and adopted into a real subsection, not checked at
construction. A mutation caught at construction proves only that the producer is careful; the point
of §9 is that the *document* audit catches an upstream mistake it did not make itself.


## The user reading experience — `user_reading.py`, `vocabulary.py`

Everything above makes the report **correct**. This makes it **readable**, and it does so without
touching any of it.

The problem it solves is measurable rather than aesthetic. On the main fixture the deterministic
document is **1,034 lines**, of which **300** carry a token written for a machine
(`[DECADE#4] cung Mệnh an tại MAO`, `• DIEN_TRACH (STRUCTURAL_OVERLAY)`, `DAY_MASTER`) and **266**
are bare star placements. A reader who wants to know about their career has no route to it. That is
not a defect in the engine — an auditor needs exactly those tokens — it is the absence of a
presentation layer.

```
composition.build_report(chart)            ← the one authoritative semantic report
        │
        ├── authority._new_document()      → AUDIT_TECHNICAL_MODE  (/api/report, PDF)
        │
        └── user_reading.build()           → USER_READING_MODE     (/api/user-reading)
                    │
                    └── vocabulary.humanise()   engine token → reader word
```

### The rule the whole layer is built on

**It selects, groups, orders, summarises and re-words. It never decides what is true.** Every
substantive sentence a reader sees is one of exactly three things:

1. an approved claim's own `text_vi`, looked up by claim id;
2. an approved layer-B interpretation line;
3. an approved `PlainSummary`;

plus deterministic editorial sentences that only **count and name** those — which is what §10 of the
brief means by "deterministic editorial summaries of approved FACT claims". There is no fourth
category, and in particular there is no model: `user_reading.py` imports no LLM and makes no network
call, so the entire experience is the deterministic floor rather than a narrative with one.

### `vocabulary.py` — one table, read in both directions

`humanise()` rewrites a line for a reader; `scan()` reports any engine token still in it. Both read
the **same** table, and that symmetry is the point: a term added to the vocabulary is automatically
audited, and a term the audit can find is automatically translatable. The failure where the UI grows
a new leak the internal-term test does not know to look for cannot happen quietly.

The tables are taken from the engine's canonical maps — `synthesis.BRANCH_CODES` /
`BRANCH_NAMES_VI`, `synthesis.PALACE_NAMES_BY_CODE`, `period_context.ACTIVATION_TYPES`,
`relevance.BAZI_DOMAINS`, `ten_gods.LABELS` — never from a copy written for the UI. A second,
drifting copy of "what `MENH` is called" is how a presentation layer starts telling a different story
from the engine underneath it.

One subtlety worth keeping: the token boundary is `(?<![A-Z0-9_])`, not `\b`. `_` is a word
character, so `\b` cheerfully matches `MENH` inside `CORE_MENH` and leaves a half-translated
identifier behind.

### Where the content comes from

| Reader-facing thing | Source | Rule it satisfies |
| ------------------- | ------ | ----------------- |
| Takeaway | the first licensed interpretation/synthesis claim, **or nothing** | §11 — only if supported (see `USER_READING_V2` below) |
| Overview | the section's approved layer-B prose with methodology sentences routed out, then a structural axis sentence, then the level-3 pointer | §8/§47 — a composer, not three claims concatenated |
| Nói gọn | licensed conclusions, or nothing | §12 — the least technical content in the section, never a palace mapping or a star inventory |
| Bát Tự | one compact convention while nothing is merged; the lines and the long note live in level 3 | §15, §48, §52 |
| Evidence facets | `Subsection.facets_checked`, grouped by palace | §12 — proves each step was *checked* |
| Evidence groups | admitted claims bucketed by the `kind` the engine already stamped | §12/§37 — a lookup, not a second classifier |
| Evidence method notes | every sentence `user_copy.partition` routed out of levels 1–2, verbatim | §4/§16 — moved, never deleted |

`facets_checked` deserves the emphasis. It is the engine's record that each of the nine facets of the
palace formula was examined, **including the ones that found nothing** — and "we looked and found
nothing" is a different statement from "we did not look". Collapsing them into a blank row would
quietly downgrade the strongest claim this report makes about itself, so the evidence panel renders
the state of every facet in words.

#### The second pass, and the two things the first one left

The first content pass hit every number §21 asks for — 0 methodology lines at level 1, 0 fact-count
references, 0 raw identifiers — and an independent audit of the shipped reading still found two
things §12 and §2 name in as many words. Both are worth recording, because both are the same shape:
a sentence that *reads* like a reading and is not one.

**`Nói gọn` kept a palace mapping and a star inventory.** The star list and the row count were
removed, and what remained was *"Trọng tâm của phần này nằm ở cung Mệnh, Quan Lộc và Nô Bộc."* and
*"Trên lá số có cấu trúc Kình Dương – Đà La tạo thế giáp tại cung Thiên Di (Ngọ)…"*. §12's
prohibition list has "palace mappings" and "raw star inventories" on it; the first was also a verbatim
repeat of the reading's own second sentence, sitting directly above it. So the block is now licensed
conclusions or nothing, and with a fact-only ruleset it is empty on every topic. A period keeps its
own structural line, because §13 asks for the areas a decade activates to stay in the default view.

**Level 2 opened with the section describing itself, thirteen times per chart.** *"Mục này đọc Mệnh
và Quan Lộc, có tham chiếu Tài Bạch, Thiên Di và Nô Bộc, để nói về cách làm việc…"* is the engine
naming the palaces it selected and why the section exists — §2's "how the engine works", at the top
of nearly every topic. It survived the first pass because it reads like orientation, which is exactly
why it is worth a marker: `section-self-description`. Nothing is lost, because the very next
paragraph already says the same thing about the reader's own chart —
*"Trên lá số của bạn, phần này nổi rõ ở trục Mệnh – Quan Lộc – Nô Bộc."*

That marker is deliberately narrow — `mục này đọc`, `mới dừng ở`, `chỉ dừng ở`. It does **not** match
`mục này không`, because the sentence that would catch is *"Đây KHÔNG phải chẩn đoán y khoa: mục này
không gọi tên bệnh, không dự đoán tuổi thọ…"*, which is a safety boundary §8 wants in front of the
reader rather than an explanation of the pipeline. A lint that quietly removed it would be a
regression wearing a passing test.

### Two levels over the wire, and why

`/api/user-reading` returns levels 1–2 (identity, overview, eight primary cards, secondary set,
timeline, current decade, current year). It carries **no** `technicalLinesVi`, no subsection layers
and no claim catalogue — 76 KB against the audit document's 247 KB.

`/api/user-reading/evidence` returns level 3 for one topic, and **checks `readingId`**: a detail
request that does not match the reading on screen is refused with `409` rather than answered from a
freshly built one. That check is why this is a separate route rather than a bigger first payload.
Lazy loading a fragment is only safe if the fragment cannot come from a different reading than the
overview it appears beneath, and an evidence panel quietly describing another chart would be
invisible to a reader and to any test that only checks status codes.

Both routes go through `authority.build_authoritative_composition()`, which was added for this and is
the **only** accessor handing out the composed report's live builder objects. The presentation layer
deliberately does not call `composition.build_report` itself: that would be a second place deciding
which pipeline a reader is served, and the two would eventually disagree.

### The flag is presentation, and is not the other flag

`FATE_READER_USER_READING_UI` selects the layout. `FATE_READER_NEW_FRAMEWORK` selects the astrology.
They are deliberately **not** merged into one "mode", because a single switch that moved both would
make "we changed the presentation" and "we changed the reading" indistinguishable from outside —
which is the one thing this codebase has consistently refused to allow.

Default **off**. With it off, `fate_reader.index()` is byte for byte the call that was there before,
and `/fate_reader/reading` 404s. It is no longer the *last* word on what `index()` renders, though:
`FATE_READER_READING_STRUCTURE_V2` is read above it and wins when on — see
[Which page the flag serves](#which-page-the-flag-serves-the-cutover).

### Measured

```powershell
cd webapp
python tools\check_fate_reader_user_reading.py --grid 600 --json ..\.ux_package\ux_600_chart_results.json
python tools\fate_reader_ux_screenshots.py      # needs a dev server with both flags on
python tools\fate_reader_ux_package.py
```

| Measured (fixture: nữ 06/05/1987 10:00, viewing 2026) | Current UI | User reading |
| ----------------------------------------------------- | ---------- | ------------ |
| Visible lines on first load | 1,034 | **50** |
| Raw internal terms visible | 300 | **0** |
| Star facts visible before expansion | 266 | **0** |
| Primary choices offered | 0 | **8** |
| Technical panels expanded by default | all | **0** |
| Interactions to Sự nghiệp / current decade / current year | — | **1 / 1 / 1** |

| Invariant | Result |
| --------- | ------ |
| `semantic_snapshot_id`, `provenance_hash`, `report_build_id`, registry hash | **unchanged**, flag off vs on, 8 charts |
| Claim catalogue | **unchanged** |
| Reader strings audited for engine tokens (8 charts) | **21,524**, leaks **0** |
| Checks in `check_fate_reader_user_reading.py` | **41/41** at `V1`; the suite is now 47 checks — see `USER_READING_V2` below |
| Mutations M1–M15 | **15/15 killed** |
| Existing `check_fate_reader.py` | **passes unchanged** |

Nothing was deleted to achieve the line count. Every technical line the audit document renders is
still reachable through level 3, grouped, which is the difference between progressive disclosure and
simply showing less.

---

## `USER_READING_V2` — the level 1–2 content refinement: `user_copy.py`

The UX rebuild above got the *shape* right and left a content problem behind it, and the content
problem is more interesting than the layout one was.

Read the V1 career card out loud:

> **Sự nghiệp được đọc từ cung Mệnh, Quan Lộc và Nô Bộc (cùng 2 cung nữa), dựa trên 55 dữ kiện đã
> duyệt trên lá số của bạn.**
>
> Mục này đọc Mệnh và Quan Lộc… Không có quy tắc có nguồn nào cho phép suy từ một sao ra một nghề
> cụ thể, nên mục này không gọi tên nghề.
>
> Ngoài các dữ kiện trên, khung phụ thuộc còn chọn 15 dữ kiện thuộc nhóm bối cảnh cho chủ đề này…
>
> **Nói gọn** · Các sao được tính đến: Hồng Loan, Thiên Hình, Thiên Phủ và Thiên Tướng. · Phần này
> dựa trên 55 dữ kiện đã duyệt của lá số.

Every sentence is true and traceable. Not one of them is about the reader. It is a **description of
the pipeline**, and a card that opens by telling you how many rows it read has answered a question
nobody asked.

### The measurement, before anything was rewritten

`user_copy.METHODOLOGY_MARKERS` run over V1's levels 1 and 2, on the standard fixture:

| | level 1 | level 2 |
| --- | ---: | ---: |
| reader-visible strings | 61 | 234 |
| methodology lines | **21** | **148** |
| fact-count references | **21** | **80** |
| raw technical lists | 0 | 4 |

Those are not estimates. `tools/fate_reader_user_content_baseline.py` runs the **V2 detector**
against the **V1 model** in a detached worktree at the commit that shipped it, on the same chart and
therefore the same `semantic_snapshot_id`, so the only thing that differs between the two columns of
the before/after table is the copy. A before/after where the "before" is a remembered number is not
a measurement.

### Why the engine's prose looks like this, and why that is not a bug

The engine's own approved layer-B lines have the same two-part shape:

> "Mục này đọc Mệnh và Quan Lộc, … để nói về cách làm việc, môi trường nghề nghiệp, trách nhiệm và
> nguồn lực cộng tác. **Không có quy tắc có nguồn nào cho phép suy từ một sao ra một nghề cụ thể,
> nên mục này không gọi tên nghề.**"

Sentence one is a reading. Sentence two is a statement about the ruleset. The line was written for a
document whose reader is an auditor, and for that reader they belong together.

So the fix is **not** to rewrite the engine's prose, and it is emphatically not to run it through a
model. It is to **classify it a sentence at a time** and route each sentence to the level that wants
it — `user_copy.partition()` returns both halves, and the caller puts the second one into the level-3
evidence block verbatim. That is what makes "moved, not deleted" a property of the code rather than a
promise in a commit message: `check_fate_reader_user_reading.py` #47 counts the sentences that left
levels 1–2 and asserts they are present in level 3.

### `user_copy.py` — a detector, never a sanitiser

Eleven markers, each naming an *implementation* concept: how many facts were admitted
(`approved-fact-count`), which selection frame chose them (`dependency-frame`), which layer they sit
on (`layer-mechanics`), whether a rule exists to combine them (`ruleset-status`). A hit is
**classified**, not stripped:

| Classification | Meaning |
| --- | --- |
| `USER_RELEVANT` | The copy is *supposed* to say this — §9's one centralised explanation. |
| `MOVE_TO_LEVEL_3` | Methodology in a level-1/2 slot. The failure being caught. |
| `FALSE_POSITIVE` | A marker matched ordinary Vietnamese. |

The acceptance condition is *unexplained hits = 0*, not *hits = 0*, and the difference matters. §9
asks for the fact-only situation to be explained **once**, near the top, in the reader's language —
and that sentence necessarily contains the words the detector looks for. Suppressing the marker there
would make the lint lie; classifying the sentence keeps the count meaningful.

The single most important negative requirement: **Tử Vi vocabulary is not engineering vocabulary.**
Mệnh, Thân, Phúc Đức, Quan Lộc, Tài Bạch, Tứ Hóa, Tuần, Triệt, đại vận and lưu niên are the subject
matter. `user_copy.DOMAIN_TERMS` records that as data so a test can assert it (#45), and every marker
is written so it cannot fire on a bare domain term — `lớp lưu niên` is engine framing, `lưu niên` on
its own is the thing being read. A "clean" reading with no palace names in it would pass every other
check and be worse than what it replaced.

### What each change actually is

| Slot | V1 | V2 | Why |
| --- | --- | --- | --- |
| Card tile | purpose + palaces read + "55 dữ kiện đã duyệt" | purpose + one licensed highlight *if there is one* | §3/§10 — a chooser answers "is this worth opening?" |
| Takeaway | always a sentence, so always the pipeline one | the first licensed conclusion, else **empty** | §11/§7 — nothing beats a manufactured reading |
| Reading | approved prose + star inventory + dependency-frame note | user-facing prose + `Trên lá số của bạn, phần này nổi rõ ở trục Mệnh – Quan Lộc – Nô Bộc.` + the level-3 pointer | §8's structural shape |
| Nói gọn | 4 bullets: palace mapping, star list, structures, fact count | licensed conclusions only — today, empty | §12 — the *least* technical content in the section |
| Bát Tự | the correspondence architecture, per section | `Bát Tự được xem song song trong phần này.` | §15 — one compact convention |
| Status | "Phần này hiện được trình bày chủ yếu từ cấu trúc lá số.", ×14 | `Đang đọc ở mức cấu trúc.` + one notice at the top | §9 — a disclaimer printed fourteen times is wallpaper |
| Annual card | taught NATAL / DECADE / ANNUAL in the default view | shows the year and its decade context; the layer roster is level 3 | §14 |

Two details are worth keeping when this is rebuilt:

- **`_join_vi(count_tail=False)`** for everything at levels 1–2. The "(cùng 2 cung nữa)" tail was
  there for honesty, and honesty is still owed — it is now paid once, better, by the pointer sentence
  promising the rest is one tap away, instead of eight times as a parenthetical.
- **`_activated()` asks "does this bullet name a palace"**, read from
  `synthesis.PALACE_NAMES_BY_CODE`, not from a phrase list. The decade emits *"Điền Trạch (cung chính
  của giai đoạn)"* — an area, kept. The annual section emits *"Lưu niên (thời điểm / kích hoạt): năm
  2026, lớp lưu niên 2026"* — a roster of which layer plays which role, which is exactly the lecture
  §14 forbids. A phrase list would need rewriting every time the engine reworded a bullet, and would
  fail open.

`UserReading.level_entries()` labels every reader-visible string with its level, written out field by
field rather than walked. `reader_text()` walks, because its question — "is any engine token visible
anywhere?" — has the same answer for every field, so a field it forgets is a hole. `level_entries()`
answers "*which level* is this on?", which differs per field, and a walk would have to guess it from
the key name. A guess must not decide whether a sentence counts against a target.

### The finding that outlives the copy change

The coverage matrix is derived from `claims.claim_class()` and `claims.interpretation_publishable()`,
never from reading the Vietnamese — §5 is explicit about that, and the reason is that the prose is
convincing. Career's opening line *reads* like an interpretation; every claim behind it is
fact-class. A human skim classifies it `INTERPRETATION_PARTIAL` and is wrong.

Measured across the whole approved catalogue on the fixture: **576 claims, 576 fact-class. Zero
interpretation-class, zero synthesis-class, zero qualification-class. All 40 subsections
`FACT_ONLY`. All 14 topics `FACT_ONLY`.**

So the answer to "what is the remaining bottleneck?" is **BOTH**, and collapsing it to either half
would be wrong in a different direction each time:

- the **composition** was the visible problem and is now measurably fixed — 0 methodology lines, 0
  fact counts, 0 internal identifiers across 208 reader-visible strings;
- the **doctrine** gap was underneath it the whole time. Level 2 answers *"what can the approved
  rules tell me about this area?"*, and for all fourteen topics the honest answer is still *"the
  structure of your chart, and no conclusion drawn from it"*. No amount of composition changes that,
  and §7 forbids disguising it: *"Quan Lộc có Tử Vi – Thiên Tướng"* does not become *"Bạn có tố chất
  lãnh đạo"* by being written more warmly.

That is why the copy change alone is not a reason to enable anything.
`FATE_READER_USER_READING_UI` stays **OFF**.

### Measured

```powershell
cd webapp
python tools\check_fate_reader_user_reading.py --grid 600
python tools\fate_reader_user_content_pass.py --grid 600 --baseline .user_content_package\v1_baseline.json
python tools\fate_reader_user_content_screenshots.py   # needs a dev server with both flags on
```

| Measure (levels 1–2, fixture) | `V1` | `V2` | Target |
| --- | ---: | ---: | ---: |
| Methodology lines, level 1 | 21 | **0** | 0 |
| Methodology lines, level 2 | 148 | **0** | 0 |
| Fact-count references | 101 | **0** | 0 |
| Raw internal identifiers | 0 | **0** | 0 |
| Raw technical lists | 4 | **0** | — |
| Characters a reader meets | 28,450 | **11,491** | — |
| Sentences moved to level 3 | — | **75** | — |
| Licensed interpretation sentences | 0 | **0** | — |

| Invariant | Result |
| --- | --- |
| `semantic_snapshot_id` (`463fe46fbe7009b7`) | **unchanged** |
| `provenance_hash`, claims (576), PatternMatches, PeriodRefs, Bát Tự facts (77) | **unchanged** |
| 600-chart `UserReadingViewModel` sweep | **600/600 build, 600/600 lint-clean** |
| `check_fate_reader_user_reading.py` | **47/47** |
| `check_fate_reader.py` | **passes unchanged** |
| Browser acceptance over the six §20 screenshots | **0 methodology hits, 0 fact counts** |

The browser pass is not redundant with the server-side one. The model is what the lint reads; the
screenshots are what a reader's eyes land on. A field the model carries but the client never renders
would pass the lint and fail a human, and a technical string hardcoded in the template would do the
reverse — so the screenshot tool asserts its own marker list is a **subset** of
`user_copy.METHODOLOGY_MARKERS`, and fails on drift. It caught exactly that on its first run.


---

## Speech runs on a pool (primary + backup)

Voice dictation in the "Đối thoại với AI" chat panel is served by **`speech.py` (token minting for the browser recogniser)**, which holds no key of its own: it is a thin wrapper over the
platform pool in **`webapp/speech_pool.py`**. That pool holds two interchangeable Azure AI Speech
resources and moves between them by itself.

| Role | Resource | Region | Subscription |
| ---- | -------- | ------ | ------------ |
| primary | `PhuAzureSpeech` (`AI-Hub`) | `centralus` | MSFT Employee 150 with limit |
| backup | `SpeechCentralUS` (`AI_150NoLimit`) | `centralus` | 150 credit with pay, no limit |

**This is a repair, not a precaution.** The primary's subscription is disabled, so its `issueToken`
answers **401** — measured, not assumed. Before the pool existed this app read `AZURE_SPEECH_KEY`
directly and had therefore lost chat dictation, in production, with nothing anywhere reporting it. Six apps
shared that one key and all six were down together.

### What the pool guarantees

- **A failure is remembered, not rediscovered.** A failed resource is skipped for
  `COOLDOWN_SECONDS` (60), so exactly one request a minute pays the discovery cost. The App Service
  runs one worker with 32 threads for the *whole site*, so re-probing a dead resource on every
  request is a site-wide cost, not a local one. The cooldown expiring **is** the fail-back
  mechanism — there is no health check to run and nothing to reset by hand.
- **A denied credential waits for a human.** 401/403 gets `AUTH_COOLDOWN_SECONDS` (900) and is
  flagged `needsAttention`, because a rotated key or a disabled subscription answers identically in
  sixty seconds. That is what keeps today's permanently-401 primary down to one round trip per
  quarter hour per process instead of one a minute.
- **A 400 is never failed over.** Speech answers 400 to an unknown voice name or invalid SSML, which
  is the caller's error on every resource. Retrying it elsewhere would double the latency for the
  same answer.
- **Everything else fails over**: timeout, connection refused, DNS, 408, 429 and any 5xx.
- **All resources cooling still results in a call.** "Every resource has failed recently" and "there
  is nothing to try" are different things, and only one of them is true.
- **`is_enabled()` asks whether a resource is *configured*, never whether it is answering.** A
  capability that hid itself the moment its primary went unhealthy would take the feature away from
  users the backup serves perfectly well.

### Environment

`AZURE_SPEECH_KEY` + `AZURE_SPEECH_REGION` (primary) and `AZURE_SPEECH_BACKUP_KEY` +
`AZURE_SPEECH_BACKUP_REGION` (backup). **Key and region travel together** — a half-configured
resource is dropped with a warning, because answering "yes, there is a backup" when there is not is
the reassurance someone accepts instead of going and fixing it. `AZURE_SPEECH_NAME` and
`AZURE_SPEECH_BACKUP_NAME` are optional labels; both resources are in `centralus`, so without them a
log line and the health list cannot tell the two apart. With **nothing** configured the capability
is simply off and this app degrades exactly as it always did.

### Observability

`/fate_reader/config` → `voiceResources` publishes one row per resource: `name`, `role`, `region`, `healthy`, `cooldownSeconds`,
`lastError`, `needsAttention`. A silent fallback is how a primary that died weeks ago goes unnoticed
— the feature still works, so nobody looks.

`healthy` is **network-free**: it means "not in cooldown", so a resource that has never been called
reads as healthy until real traffic teaches the pool otherwise.

### Verifying it

```powershell
python webapp\tools\check_speech_failover.py
```

Drives the real pool for failover, cooldown, auth-cooldown, the no-failover-on-400 rule and the
all-cooling case, then mints a live token and synthesizes a line, printing which resource served
each.


## Interpretation Doctrine V1 — the first source-locked interpretation: `interpretation.py`

The measured bottleneck was never the reading UX. `USER_READING_V2` shipped a presentation-clean
level 1–2, and the coverage matrix still read:

```
interpretation_rich_topic_count    = 0
interpretation_partial_topic_count = 0
fact_only_topic_count              = 15
```

The reason is worth stating plainly, because it is not a copy problem and no amount of softer
Vietnamese could have fixed it honestly: **the product could not produce a claim of class
`INTERPRETATION` at all.** There was no interpretation rule registry, `claims.KIND_CLASS` mapped
every kind to `FACT` except synthesis, and the source registry held exactly **one**
interpretation-scope record — `FR_TUAN_TRIET_INTERPRETATION_v1.0`, itself `SOURCE_PENDING` and naming
no work. Every topic was `FACT_ONLY` **by construction**.

Worse, the whole registry was unlockable: of 28 source records, **zero** were `VERIFIED`, and every
single one was missing `edition`, `page` *and* `table_or_section`. `interpretation_publishable`
requires `PROVENANCE_LOCKED`, `PROVENANCE_LOCKED` requires a `VERIFIED` record, and `VERIFIED`
requires an edition and a page. Nothing could ever have passed that gate.

### What V1 adds

`interpretation.py` is a registry of **atomic doctrinal propositions**, each pinned to one locatable
passage of one named edition, and each refused publication until that pin exists.

| Thing | Where |
| ----- | ----- |
| Rule schema + registry + audit table | `webapp/fate_reader/interpretation.py` |
| Claim kind / class / producer | `claims.KIND_INTERPRETATION`, `claims._interpretation_claims` |
| Publication gate | `interpretation.publishable`, consulted by `claims.interpretation_publishable` |
| Topic admission (layer B) | `topics._interpretation_claims_for`, `topics.build_topic` |
| Audit, oracles, mutations, package | `webapp/tools/fate_reader_interpretation_v1.py` |

The source is 《紫微斗數全書》 — the classical root text both the declared VDC/TTL hybrid and the
Trung Châu school descend from — read in the public-domain Chinese Wikisource edition, `卷一`,
`諸星問答論`. Every `ACTIVE` rule carries the **verbatim passage** it was encoded from, so a reviewer
checks the rendering against the text rather than against the encoder's memory.

### The audit is data, not prose

All fourteen chính tinh have a row in `STAR_AT_MENH_AUDIT`, including the ten that produced nothing
publishable. A star absent from a registry looks identical to a star nobody examined.

A proposition becomes `ACTIVE` only if it is **(a)** explicitly scoped to 命 / 身命 in the text,
**(b)** a disposition rather than an outcome, rank or event, **(c)** free of any second star,
brightness, transformation or birth-stem condition, and **(d)** safe to say to a reader about
themselves. All four are required.

| Outcome | Count | Stars |
| ------- | ----- | ----- |
| `ACTIVE` | 4 | Thiên Cơ, Thiên Đồng, Thiên Tướng, Thiên Lương |
| `SOURCE_PENDING` | 4 | Vũ Khúc, Thái Âm, Tử Vi, Thái Dương |
| `PRODUCT_DECISION_REQUIRED` | 6 | Thiên Phủ, Cự Môn, Thất Sát, Phá Quân, Tham Lang, Liêm Trinh |

Criterion **(a)** does most of the work, and it is §9's rule rather than a preference. 武曲's
「主於人，性剛果決」 and 太陰's 「其為人也聰明俊秀」 are perfectly good character sentences that never
say *at which palace* they are read; encoding them as Mệnh rules would assume a generic meaning
applies in a specific place, which is exactly what the brief prohibits.

The six `PRODUCT_DECISION_REQUIRED` rows are the interesting ones. Their sources are **clear** and
explicitly Mệnh-scoped — 天府 「命逢終是富」, 破軍 「主人暴凶狡詐」, 七殺 「定歷艱辛……夭折」 — and
that is the problem: they are wealth verdicts, character insults and lifespan predictions, which
§12/§16 forbid the product to say. Marking them `ACTIVE` would ship a fortune verdict; deleting them
would lose the audit finding; **softening them would be expanding the source proposition**, which is
mutation M4. So they are recorded and withheld, and `PRODUCT_DECISIONS` names the decision.

### It is layer B, and the layer contract proved it

Interpretation claims go to `Subsection.interpretation_claim_ids` and never to
`technical_claim_ids`. This is not stylistic: `claims.LAYER_ALLOWED_CLASSES` gives layer A
`(CLASS_FACT,)` only, because layer A is headed *"A · Dữ kiện"* and a reader is entitled to treat
everything under it as engine-computed fact.

That contract caught a real leak during this change. Relevance is decided from **fact ids**, and a
licensed interpretation cites exactly the same facts as the star position it reads — so
`ctx.claims_for()` swept the interpretation claim into layer A and 17 of 60 sweep charts failed with
`CompositionError`. The fix is one line in `composition.CompositionContext.claims_for`: that accessor
is what every layer-A builder uses, so it now returns **fact-class only**, and layer B claims are
fetched deliberately by the one builder that owns them. A claim can no longer reach the fact layer by
proximity.

`user_reading._claims` was also widened to read `approved_claim_ids` (both layers) rather than
`technical_claim_ids`. It read layer A alone, which was correct only while layer B was always empty —
otherwise the coverage matrix is structurally guaranteed to report zero.

### Verifying it

```powershell
python webapp\tools\fate_reader_interpretation_v1.py --grid 600
```

Writes the review package to `.interpretation_v1/` at the repo root. Measured, current:

- **oracles 5/5** — four charts where a locked star sits at Mệnh and the rule must fire, plus a
  near-miss (the product fixture) where it must not. Written against birth data and doctrine, not
  against the rule table, so they keep meaning if the table is edited.
- **mutations 14/14** — M1–M14 *performed* against the real gate. A mutation the code cannot express
  is reported `NOT_APPLICABLE`, never counted as a pass.
- **600 charts, 0 build failures.** Fire rates 6.2–11.2%; **no universal-firing rule**, which §26
  requires a human to review.
- **`canonical_calculation_changes = 0`.** Canonical facts are computed from the chart alone and the
  registry is read only when claims are built, so no natal calculation can depend on doctrine.

### The number that did not move, and why that is the honest answer

On the product fixture (06/05/1987, 10h, nữ) coverage is **unchanged**: 0 partial, 14 fact-only. Its
Mệnh holds **Vũ Khúc and Thiên Phủ**, and everything the audited source says about those two at Mệnh
is a wealth verdict the product may not publish.

So the package reports a second chart as well (06/01/1980, 01h, nam — Thiên Cơ at Mệnh), where the
same code moves `personality` from `FACT_ONLY` to `INTERPRETATION_PARTIAL` and `fact_only` from 14 to
13. Reporting only the fixture would hide that the chain works; reporting only the demonstration
would imply the fixture improved. Both are measured and both are printed.

### What is deliberately absent

Cách cục qualification, cross-layer synthesis, annual event prediction, "Khoa giải Kỵ", brightness ×
Tứ Hóa matrices, benefic/malefic scoring, numeric strength, and any rule taking more than one factor.
`FATE_READER_USER_READING_UI` stays **OFF**; V1 ships doctrine under the existing model and the new
presentation stays under human review.


## Product Interpretation V1 — the product says what it means: `product_interpretation.py`

`interpretation.py` answered *what may we assert because a named edition says it*, and answered
honestly: four rules, one scope, and a product in which all fifteen reader topics were `FACT_ONLY`.
That is the correct answer to a question about **licensing**, and the wrong answer to the question a
reader is actually asking, which is *"điều này có ý nghĩa gì đối với tôi?"*.

This release adds the product's own answer, under a **separate authority**, and the distinction is
the whole design:

| Authority | Rests on | Registry |
| --------- | -------- | -------- |
| `CANONICAL_FACT` | the deterministic engine | `canon.py` |
| `SOURCE_BACKED_INTERPRETATION` | a named edition at a locatable page | `interpretation.py` |
| `PRODUCT_INTERPRETATION` | a named, versioned, reviewed policy rule | `product_interpretation.py` |
| `PRODUCT_INTERPRETATION_SYNTHESIS` | approved product interpretations of one topic | `product_synthesis.py` |
| `DOMAIN_INTERPRETATION_PROJECTION` | one already-approved meaning, restated for one life question | `domain_projection.py` |
| `PRODUCT_CROSSCHECK` | two independent approved interpretations | `product_crosscheck.py` |
| `UNSUPPORTED` | nothing — refused | `product_safety.py` |

**What a product rule drops is the bibliographic pin, and nothing else.** It still declares the exact
technical state it reads as data, still fires only on a state the deterministic engine produced,
still carries a named versioned rule id every reader-facing sentence traces back to, and is still
closed — the model downstream may rephrase its dimensions and may not add a fifteenth one. Facts stay
where they were: **interpretation is downstream of fact, and nothing in these modules computes
astrology.**

### The registry — `FR_PRODUCT_INTERPRETATION_POLICY_v1.0`, 63 rules

| Scope | Rules | Reads |
| ----- | ----- | ----- |
| `YIN_YANG_PROFILE` | 4 | `foundation.yin_yang_profile` — all four combinations |
| `MENH_CUC_RELATION` | 5 | `foundation.menh_cuc_relation` — all five states |
| `TRANG_SINH_STAGE` | 12 | `foundation.trang_sinh_facts`, scoped to the palace it lands on |
| `NATAL_TU_HOA` | 4 | `chart["tuHoa"]`, scoped to the palace it lands on |
| `STAR_AT_MENH` | 14 | every chính tinh resident at natal Mệnh |
| `THAN_CU` | 6 | Mệnh, Phúc Đức, Quan Lộc, Tài Bạch, Thiên Di, Phu Thê |
| `PALACE_DOMAIN` | 12 | all twelve palaces |
| `TUAN_TRIET` | 2 | modifier |
| `BRIGHTNESS` | 3 | modifier — MIẾU/VƯỢNG/ĐẮC, BÌNH, HÃM |
| `VO_CHINH_DIEU` | 1 | modifier |

Four things about the shape are load-bearing.

**Every rule fills all six parts of the content model** — cấu trúc, trạng thái, luận giải, mặt thuận,
điểm cần lưu ý, nói gọn. `ProductRule.__post_init__` refuses a rule missing either half of the
balance, so a rule that can only say what is good about a configuration (a horoscope) or only what is
risky (a warning label) cannot exist in the registry even transiently.

**The register is enforced at import time.** `FORBIDDEN_ABSOLUTES` and `FORBIDDEN_SUBJECTS` are
checked against every string a rule ships, in the constructor. A rule written as a verdict cannot
reach a reader, and the check is a *test* rather than a style note somebody has to remember. The
match is a blunt substring, and that costs something worth naming: it also refuses a **denial**. The
Tật Ách rule originally read "không phải một chẩn đoán" — exactly the right thing to say — and was
rejected for containing the word. The rule was reworded rather than the check loosened, because a
negation-aware matcher is a matcher that can be talked around, and the asymmetry is stark: a false
positive costs one rewording at authoring time; a false negative ships a medical claim.

**Modifiers never lead and never stand alone.** `MODIFIER_SCOPES` marks the three families that
change *how* a tendency expresses rather than asserting one, they declare no topics, and
`firings_for_topic` admits them only through the firing they modify. `SCOPE_READING_ORDER` then puts
them last. That ordering is not cosmetic: sorted by rule id, `PR_BRIGHTNESS_STRONG_v1` sorts before
everything, and the "Bạn là ai" card opened with *"Mức sáng: Miếu/Vượng/Đắc"* — a remark about how a
tendency expresses, offered before the tendency itself had been stated.

**Two families take their topics from the chart, not from the rule.** A Tràng Sinh stage and a Tứ Hóa
transformation mean something about *where they fell*, so one rule feeds Sự nghiệp on one chart and
Tài chính on another (`PALACE_SCOPED_SCOPES`). The alternative is twelve copies of each rule saying
the same sentence, which is twelve places for them to drift apart.

### Synthesis — `product_synthesis.py`

`TopicInterpretation` is §16's schema: `core_theme`, `strengths[]`, `challenges[]`, `conditions[]`,
`practical_expression[]`, `summary`, and the input claim ids. **No scalar anywhere** — no score, no
fortune number, no ranking — and the absence is structural: no field could hold one.

Synthesis may combine and may not invent, and the mechanism makes violating that hard rather than
merely forbidden:

* `strengths` / `challenges` / `conditions` are a **verbatim** deduplicated union of the input rules'
  own lines. There is nothing for a new idea to hide in, and `product_safety.verbatim_violations`
  checks it exactly.
* `core_theme`, `summary` and `practical_expression` are assembled from two closed vocabularies —
  `TOPIC_FRAME` and `DIMENSION_THEME` / `DIMENSION_PRACTICE` — keyed by dimensions a firing actually
  declared. No dimension, no phrase. A practical line is therefore never advice about the topic in
  general; it is the practical face of a dimension *this chart* produced.

`SCOPE_PRIORITY` decides which input leads, most specific first: a chính tinh at Mệnh describes the
person, Thân cư says where attention concentrates, a palace rule frames the domain, a Tứ Hóa marks
what is emphasised, a Tràng Sinh stage tones it, and the two chart-wide foundations sit last because
they are true of everything and therefore distinguish nothing. Reading a topic led by the most
general fact available is how every topic ends up sounding the same.

`summary_lines` exists because two summaries concatenated made a three-clause, two-semicolon
sentence — exactly the shape `user_copy.is_technical_list` identifies as an engine row-dump, and it
identified it correctly: the plainest block on the card had become its densest string. They are
separate bullets now and the joined form is unreachable.

Periods (§28/§29) use the same machinery: `synthesize_period` reads the natal meanings of the palaces
the engine says a period activates, so **a period reading can never say something the natal reading
would not**. Nothing here derives a boundary, an age or a date.

### Cross-check — `product_crosscheck.py`

A cross-check is not "Bát Tự data next to Tử Vi data" — that is a juxtaposition, and the product
already had one. §30 requires two systems to *independently* produce an approved interpretation in
the same domain, so the Bát Tự side needs approved interpretations of its own: five conservative
rules over the ten-god groups, speaking the **same closed dimension vocabulary**.

The shared vocabulary is the mechanism. Comparing two systems by reading their Vietnamese compares
two writing styles; comparing them by the dimensions each declared is a set operation, and it is
decidable. Verdicts are `REINFORCES` (shared dimension), `DIFFERS` (a contrasting pair),
`COMPLEMENTS` (disjoint, no contrast) and `NO_CLEAR_SIGNAL` (either side silent) — and
`CrossCheck.__post_init__` refuses any non-silent verdict that cannot cite both inputs. There is
deliberately **no `conclusion` field**: §30 forbids deriving anything new from agreement, and the
cheapest way to enforce that is to give the object nowhere to put it.

`GROUP_THRESHOLD = 2` because a single stem is one quarter of the visible chart and is not a
tendency of it — a threshold of one makes three or four groups "nổi" on almost every chart, which is
how a cross-check quietly becomes a horoscope that always agrees with itself. On the product fixture
that yields `REINFORCES` on three topics and `NO_CLEAR_SIGNAL` on seven, which is the honest answer.

### Safety — `product_safety.py`

Eleven categories, each reported by name rather than as a generic refusal: medical conclusion,
death/lifespan, guaranteed event, specific profession, criminality, absolute wealth/poverty,
guaranteed marriage/divorce, guaranteed childbirth, unsupported certainty, unsupported dimension,
and **unlicensed causal modification** (below).

`unsupported_dimensions` is §33's "validate output against input dimensions", made mechanical by the
closed vocabulary. **Overlapping phrases resolve in favour of the supported one**, and that is not a
convenience: the Phúc Đức rule says *"độ ổn định bên trong"* and declares `INNER_STABILITY`, while
the phrase for `STABILITY` is *"độ ổn định"* — a substring of it. Without the overlap rule every
chart reported an unsupported `STABILITY` on Nội tâm (6 of 40 charts in the first sweep), and that is
precisely the noise that gets a real guard switched off.

**The module refuses; it never rewrites.** A validator that repaired its input would make the failure
invisible and would itself become an unreviewed author of doctrine.

The one exemption is `_safety_disclaimers()`: the health focus line names two blocked substrings in
order to *promise* it will not cross them. It is exempted by **containment in a whole string imported
from where it is defined** — so a fragment of a disclaimer is exempt, a disclaimer with a prediction
appended is not contained and therefore is not, and an exemption for copy nobody displays any more is
impossible.

### Composition vs causal modification — `causal_guard.py`

Two factors landing on one domain can be written about in two registers, and until this module the
engine had no way to tell them apart.

**Compositional** — both factors have an approved meaning, both bear on the domain, and the sentence
says only that those meanings coexist and interact: they point the same way (`REINFORCES`), they run
in parallel (`COMPLEMENTS` / `PARALLEL_EFFECT`), they pull against each other (`TENSION`), or one
sets a condition on how the other shows (`CONDITIONS_EXPRESSION`). This is arithmetic over meanings
the chart already declared, so it needs **no per-pair rule** — demanding one would mean a table entry
for every pair of factors that can ever share a palace.

**Causal modification** — the sentence says A *giải* / *cứu* / *chế* / *phá* / *làm mạnh* / *làm yếu*
/ *triệt tiêu* / *thay đổi bản chất của* B. That is a **third proposition** neither factor's approved
meaning entails. "Dưỡng nuôi nền" and "Địa Không tạo áp lực lên tính liên tục" are both approved;
"Dưỡng kìm Địa Không" follows from neither. It is doctrine, and it needs a named rule with a source —
the standard `synthesis.synthesis_licence` already applies one layer up.

The failure this closes is specific and quiet: a reading built **entirely** from approved meanings can
still ship an unapproved claim, because the claim lives in the *verb* joining them. Every other guard
reads the halves.

#### The idea was already here; the subjects were not

`synthesis._SYNTHESIS_VERB_RE` has been a closed lexicon of exactly these verbs since the ruleset
shipped, with `licensed_hoa_pairs` as the licence and `validate_static_copy` as the enforcement. What
it could not do is *see* most subjects: its mention pattern is `_HOA_MENTION_RE`, the four Tứ Hóa, so
a sentence naming one hóa or none returned before it reached the verb list. Measured:

| Sentence | Before | Now |
| -------- | ------ | --- |
| `Hóa Khoa giải Hóa Kỵ.` | refused | refused |
| `Triệt giải Hóa Kỵ.` | **allowed** | refused |
| `Tuần khắc chế Hóa Kỵ.` | **allowed** | refused |
| `Dưỡng kìm Địa Không.` | **allowed** | refused |
| `Địa Không triệt tiêu Dưỡng.` | **allowed** | refused |

So the guard covered one pair of factor *kinds* out of every pair a chart can produce.
`causal_guard` keeps the contract identical and takes its subjects from `star_traits.CATALOG` — 110
entries, including the lục sát, Tuần/Triệt, Lộc Tồn and all twelve vòng Trường Sinh stages — plus the
four hóa. Deliberately not a new list: a guard whose subject vocabulary is its own invention drifts
away from what the engine actually places, and the drift shows up as silence.

#### Three details that are load-bearing

- **Diacritics are kept, not folded.** The obvious matcher folds tones so `hoa giai` is caught too,
  and the ruleset's own verb pattern is written that way. In Vietnamese the tone *is* the word:
  `giải` folds onto `giai`, and **`giai đoạn` means "phase"**. Measured on six charts and 32,433
  reader-facing strings, the folded matcher reported **62 causal claims, every one a false positive**,
  almost all of them the stock line *sắc thái của giai đoạn*. A guard that cries wolf sixty-two times
  on correct output is one somebody switches off.
- **The negation test runs on the sentence with factor names blanked out.** `Địa Không` contains the
  word *không*, so an unmasked test reads the star's own name as a negation and concludes every
  sentence naming it is stating the policy rather than breaking it — switching the guard off for
  exactly the factor the canary was written around, silently.
- **One combined longest-match scan**, because the vocabularies overlap and every order of separate
  passes gets a real sentence wrong: verbs-first turns the star **Phá Quân** into *phá*, factors-first
  turns *triệt tiêu* into **Triệt** plus a stray "tiêu", and either before `NON_CAUSAL_PHRASES` turns
  *tự giải quyết* into *giải*.

#### A false positive that was hiding a false negative

`_HOA_MENTION_RE` had no exclusions, so **Quan Lộc** (a palace) and **Lộc Tồn** (a star) both read as
the transformation *Hóa Lộc*. That made `Triệt giải Hóa Kỵ tại Quan Lộc` come back *refused*, which
looked like the guard working — drop the palace name and the same sentence passed. It is the worst
kind of false positive, because it hid the coverage gap underneath it. The pattern now excludes both.

#### Where it runs

`product_safety.validate_rendering` / `validate_reading` (the product reading), and
`synthesis._synthesis_violations` / `validate_static_copy` (model narrative and engine-written copy).
Engine copy is held in `strict` mode — two factors anywhere in the sentence plus an un-negated verb —
because the passive order *"Hóa Kỵ ở đó được làm nhẹ đi nhờ Triệt"* is the natural Vietnamese phrasing
of exactly the claim being refused, and we have no excuse for writing it. Omitting the chart is the
**strict** reading, not a degraded one: no fired rules means no licensed pair.

`python webapp\tools\check_fate_reader_causal_guard.py` — 39 checks. It pins the refusals *and* the
absence of false positives, over the whole approved corpus (447 strings) and every string of a built
reading on six charts (40,000+), plus the core-binding and one-resolver invariants below.

#### Closed, not bounded — the domain core is now in the deep record

The ordering half of the contract is `DOMAIN CORE → supporting/pressure → modifiers → relationship →
conclusion`, and an interaction between two modifiers must not stand *in place of* the core. It used
to be able to. On the reference chart, 16 nodes carried relations and **7 cited no core at all** — 2
of them legitimately (vô chính diệu, §19) and **5 not**: `axis:HEALTH`, `axis:WEALTH`,
`palace:Huynh Đệ`, `palace:Phúc Đức`, `palace:Điền Trạch` built their whole mechanism, relations and
tensions from a `PALACE_DOMAIN` frame plus modifiers while a resident chính tinh existed and was
never fed to the layer. Across the six canary charts it was **33 sections**.

**The cause was that the two layers disagreed about what a modifier is.**
`deep_interpretation._substantive` filtered on `ProductRule.is_modifier`, under which a vòng Trường
Sinh stage and a Tứ Hóa are *substantive* (`PR_TRANG_SINH_DUONG_v1.is_modifier` is `False`), while
`synthesis_roles` maps the same firings to `TIMING_MODIFIER` and `TRANSFORMATION_MODIFIER`.
`product_synthesis` rebuilt the missing core for the **lead ordering** (§10/§13) and stopped there,
so it never entered the firing set the deep layer reasons over — and from inside that layer the set
looked complete, which is why nothing reported it.

Both halves are closed:

- **One resolver.** `synthesis_roles` now owns *both* questions and names them apart.
  `is_attached()` is the structural one (`rule.is_modifier`: this firing carries `modifies` and
  cannot stand alone) and `ATTACHED_SCOPES` records it; `is_modifier_role()` and `is_evidential()`
  are the semantic ones. The two legitimately differ for exactly two scopes — `NATAL_TU_HOA` and
  `TRANG_SINH_STAGE` stand alone structurally while being modifier *roles* — and an import-time check
  refuses the one combination that would be a contradiction rather than an asymmetry: an attached
  scope that is not a modifier role. Every consumer (`deep_interpretation`, `product_synthesis`,
  `topic_narrative`, `reading_v2`, `product_crosscheck`) asks by name; none re-derives.
- **Core-binding.** `synthesis_roles.bind_domain_cores(chart, palaces, firings)` adds each palace's
  resident `DOMAIN_CORE` to a section's firing set **before** mechanism, relations or tensions are
  derived. `deep_interpretation.for_axis` and `for_palace` both call it. A VCD palace yields none, so
  nothing is invented, and `pi.evaluate` is untouched — the canonical activation record,
  `semanticSnapshotId` and `provenanceHash` do not move (check 26 of the deep-interpretation suite
  still pins that).
- **`_substantive` is core-first, not modifier-free.** It returns `sr.evidential(firings)`: every
  firing that says something about *this* chart, cores first. Modifiers stay in — a Tràng Sinh stage
  is evidence, it simply may not stand where the core should — and because every derivation below
  names "the first factor that declared this dimension", ordering is all it takes for a core to lead
  the relation, the tension and the mechanism.

Measured, before → after, over the six canary charts: coreless sections **33 → 0**; relations
**165 → 344**; tensions **105 → 135**; modifier-pair relations on the fixture **11 → 6**. Nothing was
lost; the core arriving *adds* the statements it was supposed to be making all along.

One thing core-binding made common enough to be worth closing here: **two branches could fire on the
same pair of factors**. A chính tinh pair that agrees on one dimension and sits on an opposed pair in
another produced "Cùng chiều: Thiên Cơ và Cự Môn…" immediately followed by "Ghìm nhau: Thiên Cơ… còn
Cự Môn…", and a modifier that had already been named beside a core was then named again as changing
its expression. Both sentences are true; together they read as a contradiction the chart does not
have. `_relations` now keeps a `used_pairs` set and each branch **searches for the first unspoken
pair** rather than taking the head of each side — so the more structural statement keeps the pair and
the later branch still says something about a different one, instead of repeating or being dropped.
Check 39 pins it.

**`KNOWN_CORELESS_SECTIONS` is deleted.** Check 17 is unconditional and its only exemption is asked
of the chart, per section: `sr.has_domain_core(chart, section_palaces(node))`. That covers a vô chính
diệu palace and an axis every palace of which is vô chính diệu (the fixture's `axis:HEALTH`, whose
only palace is Tật Ách) without either being written down. Check 30 runs the same invariant over all
six canary charts, so a fix that held only on the chart it was measured against would fail.

#### `PARALLEL_EFFECT` — the one vocabulary addition, and why it is not manufactured

`COMPOSITIONAL_RELATIONS` has named `COMPLEMENTS` / `PARALLEL_EFFECT` since this module shipped, and
the deep layer could not emit either — a vocabulary entry nothing can produce is the same defect as a
guard nothing calls. Core-binding is what made the gap measurable: once a section's resident chính
tinh is in the reasoning set, a domain routinely turns out to be defined by **two** cores.

Measured over the six canary charts: **206 core×core pairs**, of which 108 share a dimension (so
`REINFORCES` fires), 9 sit on a declared opposed pair (`LIMITS` fires), and **89 produce nothing at
all** — including Thiên Tướng + Thất Sát on one career axis, and the domain-core-beside-structural-
core case (`Thân cư Phu Thê` + `Phá Quân`) that `LEAD_REASON_COMPOSED_CORES` already names one layer
up in prose.

`REL_PARALLEL_EFFECT` fills exactly that hole and nothing wider:

- **core × core only.** A modifier beside a core is already `CHANGES_EXPRESSION`; a modifier beside a
  modifier is the displacement the ordering contract forbids. Widening it would duplicate a relation
  or invent one.
- **fires after `REINFORCES` and `LIMITS`**, and never on a pair either of them can describe, so it
  can never stand in front of a more specific statement.
- **asserts co-presence and nothing else.** `TPL_REL_PARALLEL` is built on the same "… nghiêng
  về …, còn … nghiêng về …" shape the suite already carries as a compositional canary; no verb in it
  has either subject acting on the other, so no per-pair doctrinal rule is needed or implied. It is
  classified `CLASS_COMPOSITIONAL` in `DEEP_RELATION_CLASS` like the rest.

Checks 36–38 pin that it is actually emitted (8 on the fixture), that both sides are cores, and that
it never fires on a pair sharing a dimension. **No meaning was added for Địa Không or any phụ tinh,
and no doctrine was opened** — every side of every `PARALLEL_EFFECT` is an already-approved firing.



`claims.KIND_PRODUCT_INTERPRETATION` → `CLASS_INTERPRETATION`, its own producer
(`_product_interpretation_claims`), and a third branch in `interpretation_publishable`. It is a
**separate kind** from `KIND_INTERPRETATION` even though both are interpretation-class, because the
two answer to different registries and different gates: one must show an edition and a page, the
other a named ACTIVE policy rule. Merging them would make a single gate guess which question to ask,
and the cheap guess — fall through to the provenance check — silently refuses every product rule,
which reads exactly like a registry that is switched off.

`source_ids` is empty on a product claim and that is the point rather than an omission: naming one
would be a false citation. The gate never asks for one, because it recognises the rule id as
belonging to the product registry before reaching any provenance check.

Claims land in **layer B only**. Layer A is headed *"A · Dữ kiện"* and a reader is entitled to treat
everything under it as engine-computed fact.

Adoption happens in three places, and all three match on `(rule_id, fact_ids)` rather than on
`rule_id` alone — one product rule legitimately fires several times on one chart (`PR_TRIET_v1` on
two palaces, `PR_BRIGHTNESS_STRONG_v1` on two stars), and keying on the rule alone would admit a
Triệt scoped to Phúc Đức into a topic only Điền Trạch's Triệt was relevant to:

| Surface | Builder | Carries |
| ------- | ------- | ------- |
| §2 Nền lá số | `section2.build_section` + `section2_adapter` | Âm Dương, Mệnh–Cục, Tràng Sinh, Tứ Hóa |
| §3 Mệnh / Thân / Phúc Đức | `section3._product_claims` | the palace's firings, plus Âm Dương on Mệnh |
| §5 the ten topics | `topics._product_claims_for` | the topic's firings and their modifiers |

`section2` returns its layer-B claim **objects** (`_productClaims`), not just ids: the composition
adapter has to find each one in the report catalogue, which is keyed by *semantic* id assigned at
adoption — so an id from the Phase 1 builder resolves to nothing there, and layer B silently vanished
from the composed section while the builder's own output looked perfectly correct.

### The reader format (§31)

`TopicCard` gains `luan_giai`, `mat_thuan`, `diem_can_luu_y` and `thuc_hanh`, filled from the topic's
synthesis and **absent rather than empty** when the policy has nothing approved. `TopicDef` gains
`product_topic`, because "love" is a card a reader clicks and `RELATIONSHIP` is a slot the engine
composes; a card asking for its own id gets an empty synthesis and renders without a reading, which
is indistinguishable from a chart that had nothing to say.

`_overview(..., skip_licensed=True)` is passed when the card also renders **Luận giải**, which
carries the same lines. Printing both put the identical paragraph twice on one screen a few
centimetres apart — §48 is explicit that one fact should not have its full explanation repeated in a
single view, and two copies of a reading read as a bug rather than as emphasis.

`_takeaway` skips a short opening sentence when a longer one follows, because a product claim is
written *trạng thái, then luận giải* — "Âm Nữ — Âm Dương Thuận Lý. Cấu trúc này cho thấy…" — and
sentence one is a label where a reader expected a statement about themselves.

### Verification — `tools/fate_reader_product_interpretation_v1.py`

Verdict **`PRODUCT_INTERPRETATION_V1_READY_FOR_REVIEW`**:

| Measure | Result |
| ------- | ------ |
| §40 invariants | 10/10 pass |
| §34 coverage on the fixture | **10/10 topics interpreted**, 0 fact-only |
| §41 sweep | **600 charts, 0 build failures, 0 safety failures**, 10/10 topics on every chart |
| Canonical calculation changes | **0** |
| PatternMatch changes | **0** |
| PeriodRef changes | **0** |
| Register | 63/63 rules hedged, 0 absolutes, 0 forbidden subjects |
| `check_fate_reader` | OK |
| `check_fate_reader_user_reading` | 48/48, 60/60 charts clean |

The three regression numbers are **measured, not declared**. `--digest` prints a content hash of the
canonical facts, PatternMatch results and PeriodRefs over a deterministic chart grid, and imports
only modules that predate this release — so the same file runs against `origin/main` in a throwaway
worktree and the two digests are compared directly. The previous release's tool hardcoded
`canonical_calculation_changes: 0`, which is true and unverifiable in the same breath.

Two lint failures this release caused were fixed at the source rather than in the lint, and both are
worth recording because the lint was right each time:

* the joined `Nói gọn` sentence was a technical list (three semicolon-separated clauses), so the
  summary became separate bullets;
* the topic checks in `check_fate_reader` asserted `INTERPRETATION_FACT_ONLY` everywhere, which was
  the *old* contract. They now assert `SOURCED` **and** that the subsection carries claim ids —
  asserting the status alone would let a subsection declare a reading it does not have.

### Reviewing it

```powershell
cd webapp
python tools\fate_reader_product_interpretation_v1.py --charts 600 --baseline <base digest>.json
python tools\fate_reader_product_reading_text.py --out ..\.product_interpretation_v1\reading.txt
# screenshots (review only — production keeps the flag OFF)
$env:FATE_READER_NEW_FRAMEWORK = "1"; $env:FATE_READER_USER_READING_UI = "1"
python app.py                       # then, in another shell:
$env:FR_BASE = "http://127.0.0.1:9007"
python tools\fate_reader_product_screenshots.py
```

### What is deliberately absent

Any event, date or outcome; any profession; any medical conclusion; any scalar score, fortune number
or ranking; automatic "Khoa giải Kỵ" or any other cancellation rule; and any rule keyed to more than
the one technical state it names. `FATE_READER_USER_READING_UI` stays **OFF** (§42) — the doctrine
ships, the new presentation stays under human review.

---

## Topic Narrative V1 — one thesis per topic: `topic_narrative.py`

Product Interpretation V1 above made the product say what it means. This pass is about the sentence
that came next, which nobody had asked yet: **which of the things it means matters most here?**

### The problem, measured on the fixture

The career card of `06/05/1987 10:00 nữ, 2026` was built from **three** approved firings and shipped
**six strengths, four challenges and four lines of advice**:

> Khi hợp việc và hợp môi trường, năng lực được dùng đúng chỗ và đi xa. · Hợp với việc rà soát, tinh
> gọn và giữ chất lượng. · Nhìn được cái đã qua nên quyết định thường điềm tĩnh hơn. · Dễ nhận được
> hỗ trợ, tài nguyên hoặc cơ hội đúng lúc từ nền tảng sẵn có. · Khởi động một việc mới thường ít tốn
> sức hơn so với mặt bằng chung. · Có điều kiện đi đường dài vì hậu phương tương đối vững.

Every one of those is approved, sourced and traceable, and they are about five different subjects.
`product_synthesis` was answering *"what may this topic say?"* — correctly — and the answer was being
shipped whole. Three more symptoms followed from the same cause: **Có thể làm gì** was keyed to a
dimension but written as instructions (*"Đặt nhịp nghỉ vào lịch trước khi cần đến nó"* — a wellness
leaflet, not a reading of this chart), **Nói gọn** could pick up a state label (*"Cung Quan Lộc — sự
nghiệp, công việc và vai trò xã hội."*), and the Bát Tự block appended a whole second mini-reading.

### The shape of the fix

```
firings ─► rank_themes()  ─► primary  (+ optional secondary)
                          └► everything else ──► level 3, "Các yếu tố bổ sung"
                                    │
                                    ▼
              thesis · explanation · strengths · challenges · practical · Nói gọn
```

`TopicNarrativePlan` is a **presentation synthesis plan**. It calculates no astrology, adds no
meaning, and cites the claims behind every block it produces. `product_synthesis.py` is untouched —
it is still the audit path's vocabulary, and leaving it alone is what keeps the semantic diff at
zero.

### Theme selection is a lexicographic tuple, not a score

A weighted score can be tuned until it says what someone wanted and cannot be read afterwards. The
ranking is stated instead, most significant first:

| # | Key | Why it is where it is |
| - | --- | --------------------- |
| 1 | **discriminating scope** | `PALACE_DOMAIN` fires on **every** chart — every chart has all twelve palaces — so its dimensions are the same for everybody. Letting it lead is the fastest possible way to give every reader the same reading. It stays as the fallback, and a topic that has to use it is flagged `generic_reading_risk`. |
| 2 | **topic affinity** | `TOPIC_DIMENSION_AFFINITY` is `TOPIC_FRAME`'s *asks* expressed as dimensions. Without it the personality card led on *cách dùng nguồn lực* — approved, supported, and not an answer to "bạn là ai". |
| 3 | **scope specificity** | Straight from `product_synthesis.SCOPE_PRIORITY`, so a star at Mệnh outranks a chart-wide foundation for the same reason it already does upstream. |
| 4 | **support** | How many independent firings declared it. |
| 5 | **the lead rule's own declaration order** | A rule lists its dimensions most-characteristic-first; that is a policy author's judgement, and it beats the alphabet. |

Brightness, any lucky/unlucky notion, text length and model preference are **not reachable** — no
candidate carries a brightness band, a score or a length. There is no LLM anywhere in this path, so
§25's prohibitions are structural rather than validated.

Two selection rules were wrong on the first pass and are worth keeping written down:

* **The secondary theme is simply the next best candidate.** Preferring the next candidate carried by
  a *different rule* sounds like variety and is not: it pushed RELATIONSHIP past *mức gắn bó* — the
  second-strongest, on-topic axis — down to *cách dùng nguồn lực*, then repeated that same off-topic
  line on four cards. Redundancy is a property of the explanation, so it is handled there: the
  secondary paragraph is added only when the secondary's lead rule is not the primary's.
* **The selected firings are ordered so the rule that produced the thesis speaks first.** Without it
  the personality card argued for decisiveness and then opened its strengths with *"Đáng tin, giữ
  được cái đã có"* — both approved, both selected, and the wrong one leading.

### Each block has one job (§23)

| Block | Job | Source |
| ----- | --- | ------ |
| Tóm tắt | the thesis | `TOPIC_SUBJECT` + `DIMENSION_THESIS[primary]` |
| Luận giải | depth | the lead rule's `luan_giai_vi`, then `DIMENSION_DEPTH`, then the secondary rule |
| Mặt thuận / Điểm cần lưu ý | two sides of **one** idea | the selected firings' own halves, verbatim |
| Trong thực tế | behaviour | `DIMENSION_MANIFESTATION` — descriptive, never advice |
| Nói gọn | memory | approved `user_summary_vi`, screened |

`DIMENSION_MANIFESTATION` replaces `DIMENSION_PRACTICE` **in the reader's path only**, and every
entry is screened by `user_copy.is_descriptive` **at import time** — so an edit that reintroduces an
instruction cannot even import the module.

### Two new screens in `user_copy.py`

`is_descriptive` is structural: a reading describes, a leaflet instructs, and an instruction is
recognised by its opening verb. It catches **20/20** entries of the old advice table. The adverbial
strip in front of it is a closed list (`khi`, `mỗi lần`, `nếu`, …) rather than "anything before the
first comma", because a general strip turns the conjunction *nên* into the imperative *nên* and
refuses plainly descriptive sentences.

`is_noi_gon_ready` / `noi_gon_problems` is §11's prohibition list as a test. `is_reader_ready` is its
looser sibling for level-2 bullets — a bullet may be palace-scoped, but it may not be *an instruction
to go and read the chart* (`PR_VO_CHINH_DIEU_v1`'s risk half is "Cần đọc kỹ cung xung chiếu và sao
mượn thì mới thấy rõ nội dung", which tells the reader how to do astrology). Across the whole
registry the two screens refuse **3 of 259** half-lines and **5 of 63** summaries, all of them
modifier rules. `sao` is matched only in a star-naming context; a bare `\bsao\b` also fires on *vì
sao* and refused two ordinary lines.

`coaching_lint` is §22's named patterns, and it reports rather than forbids: a coaching phrase
carried by copy that a **declared dimension** produced is anchored and allowed; the same phrase with
no dimension behind it is the finding.

### Two declared text transforms

Third person → second person (*đương số* → *bạn*), and the engine's scope phrase → the topic's own
words (*"Ở cung đang xét"* → *"Ở phần này"*). Both are substitutions of a **reference**, not of a
claim: no clause is reordered, nothing is added, nothing is dropped. They are listed in
`traceability_audit.json` as `declaredTransforms` rather than done quietly, because the rule families
that can land in any palace have to write scope-neutrally and the result is the palace-inventory
register §12 asks the main narrative to avoid.

### Nothing is deleted — `Các yếu tố bổ sung`

Every approved interpretation that loses the selection keeps its own words in the level-3 evidence
block, under its own heading, above the raw evidence. Without it, "focus the narrative" and "throw
away five approved readings" would be the same change. On the fixture that is **48 lines across the
four reviewed topics**.

### Results — `tools/fate_reader_topic_narrative_pass.py`

Verdict **`TOPIC_NARRATIVE_READY_FOR_REVIEW`**:

| Measure | Result |
| ------- | ------ |
| Topics with a primary theme (fixture) | **10/10** |
| Strengths, before → after | Personality 6→3, Career 6→2, Finance 3→2, Tình cảm 6→3 |
| Challenges, before → after | Personality 6→3, Career 4→1, Finance 2→1, Tình cảm 6→3 |
| Generic coaching findings (unanchored) | **0** |
| Generic reading risk | **0 topics** |
| Nói gọn problems | **0** of 26 bullets |
| Cross-chart distinctiveness (12 charts) | **PASS** — 6/7/4 distinct primary themes, mean sentence overlap 0.07–0.26 |
| Canonical / interpretation-rule / PatternMatch / PeriodRef / Bát Tự changes | **0** |
| 600-chart build sweep | **600/600 built, 0 failures**, 6000 topic readings, 0 at genericness risk |
| `check_fate_reader` | OK |
| `check_fate_reader_user_reading` | 48/48, 60/60 charts clean |

### Reviewing it

```powershell
cd webapp
python tools\fate_reader_topic_narrative_pass.py --grid 600 --charts 12
python tools\fate_reader_product_reading_text.py --out ..\.topic_narrative_pass\reading.txt
# screenshots (review only — production keeps the flag OFF)
$env:FATE_READER_NEW_FRAMEWORK = "1"; $env:FATE_READER_USER_READING_UI = "1"
python app.py                       # then, in another shell:
$env:FR_BASE = "http://127.0.0.1:9011"
python tools\fate_reader_topic_narrative_screenshots.py
```

`FATE_READER_USER_READING_UI` stays **OFF** (§33). This pass changes what the reading *says*, not
whether it is served.

## The card reading UI — `cards.py`, one major idea per card

The reading was correct and unreadable. On a phone `USER_READING_MODE` arrived as one continuous
column — calculation, prose, methodology, more calculation — with the technical material carrying
the same visual weight as the interpretation. The model already had three levels; what it did not
have was a **level-1 face with a budget**, so every card shipped its whole level-2 body and the
client rendered all of it the moment the card opened.

`webapp/fate_reader/cards.py` is that face, and the rest of the change is the client rendering it.

### One card, three levels, in place

| Level | What it shows | How it opens |
| ----- | ------------- | ------------ |
| 1 | eyebrow, title, **headline**, 2 sentences, one strength, one watch-out | on arrival |
| 2 | Luận giải sâu, Mặt thuận, Điểm cần lưu ý, Trong thực tế, Nói gọn, Đối chiếu Bát Tự | *Xem luận giải chi tiết* |
| 3 | cung, chính tinh, phụ tinh, độ sáng, tam hợp, xung chiếu, giáp, Tứ Hóa, Tuần/Triệt, VCD, cấu trúc, Bát Tự mechanics | *Xem cơ sở Tử Vi* |

**Expanding replaces the short reading rather than stacking the deep one under it**, so the same
sentence is never on screen twice. Level 3 is still a separate snapshot-bound request
(`POST /api/user-reading/evidence`), so it is not merely hidden — it is not in the payload.

### `cards.py` selects; it never writes

Every string on a card is a sentence that already existed in an approved block, unmodified. There is
no summariser, no truncation mid-sentence and no rewording: a collapsed card that paraphrased its own
deep reading would be a second interpretation layer hiding inside a presentation layer.

| Constant | Value | Why |
| -------- | ----- | --- |
| `COLLAPSED_MAX_WORDS` | 220 | the policy ceiling for a collapsed face |
| `COLLAPSED_TARGET_WORDS` | 95 | what actually **fits a phone** — a 122-word card measured 784px tall on a 390×844 viewport, most of a screen for one card |
| `SHORT_READING_MAX_SENTENCES` | 2 | headline + 2 keeps a card under the "≤4 sentences before the first CTA" rule |
| `COLLAPSED_STRENGTHS` / `COLLAPSED_WATCHOUTS` | 1 / 1 | one of each; the rest live at level 2 |

The budget is enforced by **dropping whole sentences from the end**, never by shrinking type. Two
filters decide what may stand on a collapsed face: `user_copy.is_user_facing` keeps engine
methodology out (structurally — a sentence that would fail the level 1–2 lint can never be
*selected*), and `cards.REPORT_LANGUAGE` keeps the navigational sentences out — the pointer, the
central fact-only notice, and anything naming a ruleset or a version. Each of those still renders in
its own place.

### The feed is server-owned, like everything else here

`UserReading.sections` is the whole information architecture — Tổng quan, Bản thân, Công việc & tài
chính, Tình cảm & gia đình, Đời sống, Vận, Khám phá thêm — and it holds **card ids**, so a card
belongs to exactly one section and the client cannot render one twice. `user_payload()["feed"]`
carries those sections plus only the cards that exist nowhere else (the three core cards, four
foundation cards, twelve decade cards and the chart-information card); the topic cards already
travel in `primaryTopicCards`/`secondaryTopics` and the client merges by id. Shipping them twice
made the user payload *larger than the technical report it is a small view of* — check 14 catches
exactly that.

### What moved out of the reading

| Was | Now |
| --- | --- |
| Bộ quy tắc / phiên bản trình bày, in the feed | the **ⓘ sheet** (header, and a button at the foot) |
| Bát Tự strength mechanics (đắc lệnh / thấu can / thông căn, rule ids) | level 3 |
| Cân lượng, Chủ mệnh, Chủ thân, Lai nhân cung | the *Thông tin lá số* card in Khám phá thêm |
| Nền lá số, one block of four labelled rows | four cards: Âm Dương, Mệnh–Cục, Tràng Sinh, Tứ Hóa |
| Mệnh / Thân / Phúc Đức, three headings in one section | three cards under Bản thân |
| the pointer sentence ("Các dữ kiện chi tiết … bên dưới") | gone from collapsed faces; the CTA does that job |

Nothing is deleted. `tools/fate_reader_card_ui_package.py` writes `semantic_diff.json`, which
classifies every approved sentence as rendered, moved to level 3, or lost — and **lost is 0**.

### Two traps worth not rediscovering

**A level-2 body must never be the level-1 face minus nothing.** The first version subtracted the
collapsed sentences from the deep block, and on a card whose approved reading is a single
four-sentence paragraph that left the *expanded* card empty. A reader who taps for more and is shown
less reads the control as broken. Non-repetition is the client's job — it swaps rather than stacks.

**`luan_giai` and `overview` are concatenated, not chosen between.** They are different things: the
product policy's reading of the topic, and the structural paragraph saying what this part of the
chart is and which axis it is read on. Picking one silently dropped every structural paragraph on
any card that had a licensed reading — six approved sentences, invisible, with nothing failing.

**The platform sign-in pill owns the top-right corner of every app.** `.auth-fixed` is
`position: fixed` at z-index 50 and 160px wide on a phone; it *intercepts clicks* on anything an app
draws there. §15 asks for a top-right info button, and one there would have been unpressable — so
the ⓘ sits on the left of the header beside the menu, and the header title is width-capped rather
than allowed to run under the pill. This affects every app, not just Fate Reader.

### Verifying it

```powershell
python webapp\tools\check_fate_reader_user_reading.py --grid 600     # checks 51-61 are the card rules
$env:FATE_READER_USER_READING_UI = "1"; python webapp\app.py         # review only — production stays OFF
$env:FR_BASE = "http://127.0.0.1:9012"
python webapp\tools\fate_reader_card_ui_screenshots.py               # 17 images + browser-side measurement
python webapp\tools\fate_reader_card_ui_package.py                   # the review package
```

Checks 51–61 cover the feed shape, one section per card, the word budget, the ≤4-sentence rule,
report language, internal identifiers, methodology and version in the feed, Bát Tự mechanics on a
collapsed face, nothing open by default, semantic drift and evidence reachability. They also run
**inside the 600-chart sweep**, so the budget is a property of every chart rather than of the
fixture.

`FATE_READER_USER_READING_UI` remains **OFF** in production. This change does not enable it.

---

## Identity and personality are two questions, not one card printed twice

`Bạn là ai` and `Tính cách & năng lực` are both views of the one approved `PERSONALITY` synthesis,
which is correct — they are genuinely different questions about the same material. What shipped was
not: **both cards took the whole plan, so on every chart they were byte-identical** in headline,
takeaway, short reading, strength and watch-out. Measured on three fixtures before the fix, all
three returned `HEADLINES EQUAL: True`. A reader met the same paragraph twice within one screen of
scrolling and had no way to tell which card was supposed to tell them something new.

The fix is a **split by role, not a second interpretation.** Manufacturing a differently-worded
reading so two cards look distinct would be the presentation layer inventing astrology to satisfy a
layout rule, which is the one thing this whole design exists to prevent. So `TopicDef` gained a
`role`, and the one plan is divided by what each card is *for*:

| Role | Card | Leads with | Keeps | Defers |
| ---- | ---- | ---------- | ----- | ------ |
| `ROLE_PORTRAIT` | Bạn là ai | `plan.thesis` — the broad "what kind of person is this?" | its own Mệnh / Thân / Phúc Đức reading as the body, one strength, one watch-out | the explanation, the practical expression and the remaining strengths/challenges |
| `ROLE_DETAIL` | Tính cách & năng lực | the first sentence of its own `plan.explanation` | everything: the full explanation, all strengths and challenges, the practical expression | the thesis, which the portrait already carries |

Three properties are load-bearing:

* **Every line either card shows is a line the plan already produced.** Nothing is paraphrased,
  reworded or generated. `_apply_role` only selects.
* **Nothing is destroyed.** What the portrait sets aside goes to its own level-3 *Các yếu tố bổ
  sung* through `_evidence_block(deferred=…)` — the evidence block is built from the whole plan,
  *before* the role narrows it, for exactly this reason. Check 66 asserts it.
* **`_lead_sentence` is shared with `_takeaway`.** A product line is written as *trạng thái, then
  luận giải* ("Thiên Phủ thủ Mệnh. Cấu trúc này cho thấy…"), so taking sentence one gives a label
  where a reader expected a statement about themselves. That rule already existed inside
  `_takeaway`; it is now named and used by both, rather than reimplemented next to it.

The primary themes may still match, and that is deliberate. When one approved meaning underlies
both cards the policy is to give the **broad** reading to the portrait and defer the **detailed**
expression to the personality card — not to reach for a second-ranked theme so a trace field looks
different. What must never come back is the two cards saying the same thing in the same words, and
checks 63–66 plus the sweep pin that on every chart rather than on the fixture.

### Bản thân moved below the life flow, and that is part of the same fix

The section order was `Tổng quan → Bản thân → …`, so the last card of Tổng quan (*Bạn là ai*) and
the first card of Bản thân (*Tính cách & năng lực*) were **adjacent, equally weighted top-level
cards asking the same question** — which is what made the duplication unmissable. `SECTION_TITLES`
and `NAV_GROUPS` now read `Tổng quan → Công việc & tài chính → Tình cảm & gia đình → Đời sống →
Vận → Bản thân → Khám phá thêm`, so the reading opens with what a reader came for (who they are,
then work, money, relationships, family, health, and where they are now) and the deeper
self-analysis is somewhere you go next rather than a wall to pass through first.

Two smaller consequences, both in `NAV_GROUPS`:

* *Bạn là ai* is no longer listed under **Khám phá lá số**. It is a top-level card in Tổng quan, and
  a second route to a card the reader has already scrolled past is not navigation.
* **Bản thân now lists Mệnh, Thân and Phúc Đức**, via the `core` pseudo-id that expands from the
  built core profile. Their titles are the report's own subsection titles, so the nav table does not
  carry a second copy of them.

The navigation and the feed are generated from the same two tables, so they cannot disagree — a
table of contents in a different order from the thing it indexes is worse than no table of contents.

### Verifying it

```powershell
python webapp\tools\check_fate_reader_user_reading.py            # 62 (order), 63-66 (dedup), 48 (sweep)
python webapp\tools\check_fate_reader.py                         # semantics unchanged: drift 0
```

Check 62 asserts Bản thân sorts after Vận; 63 and 64 assert the two cards share neither headline nor
short reading; 65 asserts the portrait carries one strength and one watch-out; 66 asserts what it
set aside is still in its evidence. Check 48's sweep repeats the headline test on every chart it
builds, because a deduplication that held for one birth date would be a coincidence.

---

## The cutover — `USER_READING_MODE` is what production serves

`FATE_READER_USER_READING_UI` is **ON** in production (App Service `AppBunker2`, resource group
`PhuWebApp`, subscription `MSFT Employee 150 with limit`). Everything above about the flag being
off describes the state each change shipped into, and is left as written; this section is the
current one.

It was enabled **after** the identity/personality split had deployed, deliberately. Turning it on
first would have shown every reader the same paragraph twice under two headings, which is precisely
the defect the split exists to remove — a presentation cutover is only safe once the presentation is
right.

```powershell
$sub = 'MSFT Employee 150 with limit'
az webapp config appsettings set --resource-group PhuWebApp --name AppBunker2 `
  --subscription $sub --settings FATE_READER_USER_READING_UI=1
```

`FATE_READER_NEW_FRAMEWORK` is unchanged at `1`: **the astrology did not move.** The two flags are
separate for exactly this reason — one selects the pipeline, the other selects the layout, and a
change to either must never be able to look like a change to the other.

### What was verified live, and how

`GET /health`, `GET /fate_reader` and `GET /fate_reader/config` all return 200, and the config
payload reports `reportComposition.newFrameworkAuthoritative: true`, `userReading.enabled: true`,
`userReading.presentationMode: "USER_READING_MODE"`, `userReading.presentationVersion:
"USER_READING_V2"` and `activePipeline: "NEW_FRAMEWORK_V1"`.

Beyond the config probe, the live site was driven with the main fixture (6/5/1987, nữ, 10h, viewing
2026) at a 390×844 viewport — the reading itself, not a description of it. Twenty-one checks, all
passing: the overview and the 35-card feed load; *Bạn là ai* and *Tính cách & năng lực* share
neither headline nor short reading and neither contains the other; they sit at feed positions **0
and 23** rather than adjacent; the sections read *Tổng quan → Công việc & tài chính → Tình cảm & gia
đình → Đời sống → Vận → Bản thân → Khám phá thêm*; the career card expands to level 2 (385 → 1255
characters) and then to level 3 evidence; the current decade and current year cards render; no Bát
Tự strength mechanics, ruleset name, version or internal id appears anywhere in the collapsed feed;
no technical panel is open on arrival; *Phương pháp & nguồn* opens; the first collapsed card is
524 px of an 844 px viewport with the next starting at 602 px; and the sign-in pill neither overlaps
nor hit-tests over the ⓘ control.

`tools/fate_reader_card_ui_screenshots.py` was also run against production rather than only against
a local server, returning `findings: []` and `panelsOpenByDefault: [0, 0]`.

### Rolling back

**Set the flag to `0`. Nothing else.**

```powershell
az webapp config appsettings set --resource-group PhuWebApp --name AppBunker2 `
  --subscription 'MSFT Employee 150 with limit' --settings FATE_READER_USER_READING_UI=0
```

The technical presentation was not removed and is not deprecated — with the flag off, `/fate_reader`
renders the previous page exactly as before. Do **not** reach for `FATE_READER_NEW_FRAMEWORK` when a
reading looks wrong in the new layout: that flag changes what the reading *says*, and turning it off
to fix a layout complaint would swap the astrology underneath a reader while appearing to fix a UI
bug.

### The one known cosmetic issue, filed rather than fixed here

The platform sign-in pill is `position: fixed` in the top-right corner of every app at `z-index: 50`
and visually truncates the reading header's title on a narrow viewport. Fate Reader already works
around it — the ⓘ sits on the *left* of the header, which is why the hit-test above passes — and it
is a site-wide constraint rather than a Fate Reader defect, so it is tracked as its own issue and
was not a cutover blocker.

---

## Saved profiles in `USER_READING_MODE` — restoring what the cutover left behind

The cutover above turned the new presentation on for everyone. It moved the **layout** and not the
astrology, exactly as designed — but the page it switched to was built as a reading and nothing
else, so one whole capability of the old page simply stopped being reachable: **saving a chart to
your account, and getting your saved charts back**. Nothing was deleted. `fate_reader_charts`,
`store.py` and the six `/api/saved*` routes were untouched and still working the entire time; only
`fate_reader/index.html` had controls that called them, and after the flag went on nobody was being
served that page. A feature can be fully present in the server, fully tested, and still gone.

That is the shape to remember: **a presentation cutover can remove a capability without removing
any code**, and it will not show up in any check that asks whether the endpoints work.

The restoration is therefore **presentation only, and deliberately so**. No route, no table, no
column, no validator, no prompt and no interpretation module changed — the calculation and the
reading are byte-for-byte the ones the cutover shipped. The three files touched are
`templates/fate_reader/user_reading.html`, `static/js/fate_reader_user.js` and
`static/css/fate_reader_user.css`.

### What a reader gets back

| Surface | Where | What it does |
| ------- | ----- | ------------ |
| **Hồ sơ đã lưu** (`#fru-saved`) | the doorway, under the birth form | Their saved profiles, newest first, each with **Mở** / **Đổi tên** / **Xoá** |
| Filter (`#fru-saved-search`) | inside it, once there is more than one | Case- and diacritic-insensitive name search, so a typed `hang` finds `Hằng` |
| **Lưu hồ sơ** (`#fru-save`) | the reading, directly under the identity block | Name + save; once saved, the profile's name with **Đổi tên** / **Xoá** |
| **←** (`#fru-back`) | the reading header | Back to the doorway, which is where the list lives |

The whole thing is hidden unless `GET /fate_reader/config` reports **`save`** — sign-in *and* a
database both configured. Without either, the page is exactly the reading the cutover shipped, which
is the platform's degradation rule applied to a capability rather than to a service.

### The four decisions worth keeping

- **Opening a profile re-casts it; it never replays the snapshot.** `openSavedProfile` reads the
  stored `birth`, POSTs it to `/api/chart`, and only falls back to the stored `chart` if that call
  fails. This is the same rule the old page followed and it matters more here, because the reading is
  now built server-side from the chart: replaying a months-old snapshot would serve a *current*
  interpretation of *stale* figures, and nothing on screen would say so. The fallback is what keeps a
  saved profile openable when the cast call does not answer.
- **A profile is an identity the reading carries, not a fact about the birth data.** `state.savedId`
  is cleared by `loadReading` on every fresh cast, so a chart typed into the form is never shown
  under the previous profile's name with its rename and delete buttons attached. It is persisted in
  `sessionStorage` beside the interaction state, so a refresh — which rebuilds the reading from the
  server (§55) — comes back still knowing which profile it is.
- **Opening a different profile clears `open` / `openTech` / `evidenceCache`.** Card-open state is
  keyed by card id and every profile has the same card ids, so keeping it would resume one person's
  place inside another person's chart.
- **Rename and delete are offered from both screens, so the status line follows the reader.**
  `activeStatus()` picks `#fru-save-status` on the reading and `#fru-saved-status` on the doorway.
  Writing a failure to the hidden one is the same as not reporting it.

Sign-in keeps the old page's two properties, and both are load-bearing: the controls carry
`target="_top"` because Google refuses to render in the launcher's iframe, and the chart on screen is
stashed in `localStorage["fate-reader-user-pending-save"]` before the navigation, because signing in
reloads the page and would otherwise cost the reader the chart they were trying to save.

**Viewing progress is deliberately not wired up.** `store.normalise_progress` validates against the
old page's aspect keys and đại vận indexes; this layout's state is per-card and does not fit that
shape, so posting it would be silently dropped on the way in. The column and its endpoint keep
serving the technical presentation unchanged, and a progress model for this layout is its own change.

### Verified

Twenty-three checks driven against a real browser at **390×844** with the main fixture (6/5/1987,
nữ, 10h, viewing 2026) and both flags on — the journey, not a description of it: signed out the
panel offers sign-in and hides the list, and the link is `target="_top"`; signed in the list appears
empty; a cast renders the reading and its cards; the save block appears with its name form; saving
replaces it with the profile name and says so; the doorway then lists exactly one profile under that
name; **Mở** re-opens it, it is recognised as saved, its name comes back and the form is refilled
from its birth data; deleting it returns the reading to an unsaved chart and empties the list.

A server-side round trip covers the ownership rule the browser cannot: the profile is listed, opened,
renamed and deleted for its owner, is **404** for a second account and absent from that account's
list, and **401** when signed out.

### The guard that keeps it there — `tools/check_fate_reader_user_profiles.py`

The verification above was driven by hand, once. That is exactly the shape of assurance that let this
defect exist in the first place: **nothing about saving lives in the presentation layer, so nothing
about saving breaks when a presentation layer is replaced.** It only goes *absent*, silently, while
`store.py`, the `fate_reader_charts` table and every `/api/saved…` route keep passing their own
tests. A second cutover would lose it again the same way, and the same way nobody would notice.

So the round trip is now a committed check that runs in seconds, and it asserts both halves together
— the controls on the page *and* the ownership rule behind them — because either alone is the bug:

```powershell
python webapp\tools\check_fate_reader_user_profiles.py
```

**24 checks when it was written, 38 now that it runs across every layout** (see the section that
follows, which is why). On the HTML the app actually serves with the flag on (not a template read
from disk):
the gate's `#fru-saved` list and the reading's `#fru-save` panel are present control by control, so a
failure names the one that went missing; `#fru-back` exists, because without it a profile can be
saved but never re-opened without a page reload; sign-in is `target="_top"`; both panels are styled.
On the client: it calls `GET|POST /api/saved` and `GET|PATCH|DELETE /api/saved/<id>` — the endpoints
that already existed, so a second UI cannot quietly grow a second API — and it reads `/config` and
`/auth/me`, which is what makes the panels disappear entirely where saving is unconfigured. Then a
live round trip: signed out is `401` on both list and save; the owner can save, list, open, rename
and delete; and a second account gets `404` on open, rename and delete and does not see it listed.

Two details are deliberate. It stubs `cache.warm_saved_chart`, because an ownership test has no
business spending model credits on a reading it never reads. And it deletes its own row in a
`finally`, because the database it runs against is the real one.

It needs `DATABASE_URL` and `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET`; without them it reports that
it could not run rather than passing vacuously — a suite that goes quiet when its subject is
unconfigured is the same silence in miniature.

### It happened a third time, and the guard passed while it did — `READING_STRUCTURE_V2`

The section above says a second cutover would lose saving again "the same way, and the same way
nobody would notice", and then builds a guard so that it cannot. **A third cutover lost it anyway,
and the guard went green throughout.** That is the more useful half of this story, because the
repair to the page is mechanical and the repair to the guard is not.

`READING_STRUCTURE_V2` shipped a new doorway and a new reading — `templates/fate_reader/
user_reading_v2.html` and `static/js/fate_reader_v2.js` — and `__init__.py` reads
`reading_structure_v2_enabled()` **first**, so from the cutover onward `/fate_reader/` served that
page to every reader. It had no `#fru-saved` and no `#fru-save`. Once again nothing was deleted:
every `/api/saved…` route, `store.py` and `fate_reader_charts` were intact, `GET
/fate_reader/config` was reporting `save: true` in production, and the app's owner reported it in
Vietnamese as *"bật lại chức năng lưu profile cho user như trước đó"* — **turn the save-profile
feature back on, as it was before.**

The guard did not catch it for a reason worth stating plainly:

> **It pinned its own layout.** The file set `FATE_READER_USER_READING_UI=1` at import and asserted
> against the page that produced. That was the page production served on the day it was written, and
> it was still *a* page the route could serve — so every check kept passing, honestly, about a
> layout no reader was being given. A guard that names one presentation stops guarding at exactly
> the moment a new presentation is introduced, which is the only moment it was ever needed.

So the guard no longer names one. `LAYOUTS` is **every presentation `/fate_reader/` can serve**, with
the flags that select it and the client that drives it, and the control-by-control checks run once
per layout. Two consequences are the whole point:

- **Adding a fourth layout without saving fails here, not in production.** The failure names the
  layout and the control.
- **Each layout is asserted to be the one actually served.** `check_layout` sets the flags, requests
  `/fate_reader/`, and first checks that the HTML links that layout's own script — so a layout can
  never be "checked" while the route quietly hands back a different one. That check is the direct
  fix for the hole above: previously the flags said `USER_READING_MODE` and the route was free to
  disagree, and nothing looked.

The needles for the endpoint calls are **per layout**, because the two clients spell the same calls
differently (`req("GET", "/api/saved?lang=vi")` in V1 against `request("GET", "/saved?lang=vi")` in
V2, whose `API` constant already carries the prefix). What must be identical is the *endpoints*, not
the source line — a second UI still cannot quietly grow a second API.

**The restoration itself is again presentation only.** No route, table, column, validator, prompt or
interpretation module changed; the astrology and the reading are byte-for-byte the ones
`READING_STRUCTURE_V2` shipped. `fate_reader_v2.js` gains the same module V1 has — list, open, save,
rename, delete, diacritic-insensitive filter, `/config` + `/auth/me` gating, and the pending-save
stash across sign-in — and `user_reading_v2.html` gains `#fru-saved` under the birth form and
`#fru-save` directly under KHỐI 0. The CSS needed no change at all: `fate_reader_user.css` already
carried `.fru-saved` and `.fru-save`, and the V2 template was already loading it.

Three V2-specific details are deliberate:

- **`screen()` owns the saved panel's visibility.** V2's `screen()` toggles four sections; it now
  also calls `renderSaved()` and `updateSaveUI()`, so the doorway list cannot be left sitting above a
  loading screen or a reading. That is the same bug §"the saved-profile panel is hidden off the
  doorway" records against V1, fixed once here rather than discovered again.
- **The form's submit path became `cast(birth)`**, shared with the post-sign-in restore, and it
  clears `state.savedId` / `savedName` at the top. Without that a chart typed into the form appears
  under the previous profile's name with its rename and delete buttons pointed at it.
- **Progress is still not wired**, for the reason V1 gives: `store.normalise_progress` validates
  against the old layout's aspect keys, so V2's per-node state would be dropped silently on the way
  in. `PUT /api/saved/<id>/progress` is untouched.
- **Opening a profile is on the named loading checklist**, like every other wait in V2. It is three
  calls — read the profile, re-cast the chart, build the reading — plus one entry per section, and
  the middle one is named *"Lập lại lá số từ ngày sinh đã lưu"* because that is what actually
  happens. A cast that fails settles that step as **done** with *"Dùng lá số đã lưu (không lập lại
  được)"* rather than as a cross: the reader did get a result, and marking a step failed when it
  produced an answer is its own small lie. `check_fate_reader_loading.py` now asserts this wiring
  for **both** clients rather than for V1 alone — the same correction as the one above, applied to
  a guard that had picked up the same shape of blind spot.
- **`/fate_reader/config` is fetched once at boot.** `bootAccount` reads `save` and hands the same
  payload to `loadSectionPlan`, which keeps its own fetch only as a fallback for a caller with none.
  Two requests for one payload is how two readers of it drift apart.

**Verified.** `check_fate_reader_user_profiles.py` reports **38/38** across both layouts, and fails
3 checks — naming `fru-saved…`, `fru-save…` and the missing `target="_top"` — when the V2 template
is reverted to its pre-repair state, which is the proof that it now guards the page it claims to.
On top of that, 32 checks driven in a real browser at **390×844** against a locally served
`READING_STRUCTURE_V2` page with a minted session cookie (Google OAuth cannot run headless): signed
out the panel offers sign-in and hides the list with `target="_top"`; signed in an empty account
says so; a cast renders the reading and offers the save form; saving flips the panel to the profile
name; the doorway then lists it; **Mở** re-opens it as that profile; a fresh cast is *not* shown
under it; a second profile can be saved; renaming from the list works; the filter appears only above
one profile, matches `thu hai` against *thứ hai*, and reports no matches distinctly from an empty
account; deleting removes each in turn; and no page error is raised anywhere in the journey.
---

## PDF export and email in `USER_READING_MODE` — the third thing the cutover left behind

Same defect, same shape, third instance — and this one was reported by the app's owner, in
Vietnamese, as *"Tôi đã từng có chức năng xuất pdf và gửi email nhưng trên UI hiện tại đang không
có"*: **I used to have PDF export and email, and the current UI does not.** They were right, and
nothing was broken. `pdf.py`, `mailer.py`, `POST /api/export-pdf` and `POST /api/share-email` had
been working the whole time, `GET /fate_reader/config` was reporting `pdf: true` and `email: true` in
production, and the only page with controls that called them was `fate_reader/index.html` — which,
with `FATE_READER_USER_READING_UI` on, nobody is served.

That makes three capabilities lost to one presentation cutover, none of them by deleting anything.
**Assume there is a fourth.** When a presentation is replaced, walk the *capability* list in
`/config` (`save`, `email`, `pdf`, `voice`, `ai`) and ask which page the reader reaches each one
from; a flag that reports `true` while no served page can reach it is precisely how all three of
these hid.

### What a reader gets back

At the **foot of the reading**, after the last card and before the method link — which is where the
owner asked for it, and also the only place it belongs: a reading is exported once it has been read.

| Surface | Element | What it does |
| ------- | ------- | ------------ |
| **Lưu lại & chia sẻ** | `#fru-export` | The container. Hidden until a chart is on screen *and* at least one capability is configured |
| **Xuất file PDF** | `#fru-pdf` | Optional in-file note (`#fru-pdf-note`), then **Tạo file PDF** (`#fru-pdf-export`) |
| — | `#fru-pdf-share` / `#fru-pdf-download` | Revealed only once a file exists, and only where Web Share Level 2 will take a PDF |
| **Gửi qua email** | `#fru-share` | Recipient (`#fru-share-to`), optional note (`#fru-share-note`), **Gửi email** (`#fru-share-send`) |

The two blocks are gated **independently** — `#fru-pdf` on `/config` `pdf`, `#fru-share` on `email` —
because the PDF needs only the server-side renderer and the email only the ACS email resource. One
being unconfigured must never take the other away, and `#fru-export` itself appears if *either* does.

### The one decision that shapes everything else: the email carries the PDF

The old page let a reader tick sections and emailed those sections as the message body. That cannot
be repeated here, and the reason is not a UI preference:

- **Under `NEW_FRAMEWORK_V1` the posted sections are discarded.** `/api/export-pdf` asks the route
  authority for the document and, under `NEW`, recomposes it from `chartData` — a section picker
  would let a reader untick a part and still receive it, which is worse than having no picker.
- **The authoritative report is ~1,060 lines.** Pasted into a message body that is past the point
  where Gmail clips a message and hides the rest behind "View entire message".

So the two are one document in two skins, and the seam is now **on the server**:

```
        ┌─ POST /api/export-pdf   ─┐
        │                          ├─► _render_report_pdf(data, lang) ─► the same bytes
        └─ POST /api/share-email  ─┘        (compose via route authority, then pdf.build)
```

`api._render_report_pdf` is the single builder both routes call. Two routes each doing their own
compose is exactly how a page on `NEW` and a file on `OLD` would ship together unnoticed (§3, §4,
§9); with one builder they cannot disagree. The email's **body** is a covering note this page
assembles from the reading already on screen — headline, short reading, strength, watch-out per card,
level 1 only — and the full report rides with it as `fate-reader-<yyyy>-<mm>-<dd>.pdf`.

### The API change

`POST /fate_reader/api/share-email` takes four new optional fields. Everything else is unchanged, and
a client that sends none of them behaves exactly as before.

| Field | Type | Meaning |
| ----- | ---- | ------- |
| `attachPdf` | bool | Ask for the reading as an attachment. Ignored unless `chartData` is a chart object |
| `chartData` | object | The cast chart the document is composed from — the same field `/api/export-pdf` takes |
| `pdfName` | string | Attachment filename; defaults to `fate-reader.pdf` |
| `title` / `subtitle` / `note` | string | The document's presentation envelope, as for `/api/export-pdf` |

The reply gains two fields:

```jsonc
{ "ok": true, "id": "<ACS message id>", "pdfAttached": true, "pdfError": "" }
```

- **`pdfAttached` is not decoration.** A PDF that could not be built must cost the reader their
  attachment and nothing else: the mail still goes, because the covering note is worth sending, and
  `pdfAttached: false` with `pdfError` set is what stops an email that looks identical either way from
  implying the file was there. The page says so in as many words —
  *"Chưa đính kèm được file PDF, email chỉ có phần tóm tắt."*
- **A build failure never fails the send**, and a build larger than `_MAX_ATTACH_BYTES` (8 MB) is
  dropped the same way rather than being handed to ACS to refuse.
- **`ok: true` still means accepted, not delivered.** ACS taking a message says nothing about
  arrival; see the platform note on `ACSEmailStatusUpdateOperational` in `AGENTS.md`.

Because the send now composes a document, it is **slow on purpose**: ~20 s measured end to end
against the real ACS resource (~11 s of it the compose). The page says which of the two waits the
reader is in rather than showing a bare "Đang gửi…".

### Degradation

| Missing | What happens |
| ------- | ------------ |
| `pdf` false (no fpdf2 / no font) | `#fru-pdf` hidden; the email block stays, drops its "kèm file PDF" promise from `#fru-share-lede`, sends `attachPdf: false` and mails the covering note alone |
| `email` false (no ACS resource) | `#fru-share` hidden; PDF export unaffected |
| Both false | `#fru-export` never appears — the reading is exactly what the cutover shipped |
| Composer rejects the chart | `pdfAttached: false`, mail sent, reason in `pdfError`; `/api/export-pdf` itself still answers 400/502 as before |
| Bad address | `400 invalid_request`, refused in the page first, and **nothing is composed** — the validation runs before the builder, so a typo cannot cost a compose |

### Two client details that are easy to lose

- **The generated file belongs to the chart it was made from.** `exportKey()` is the birth inputs;
  `dropStalePdfFile()` and the status-clearing in `updateExportUI()` key off it, so opening a
  different profile cannot leave the previous reading's file behind the **Chia sẻ** button or its
  "Đã gửi tới …" on screen.
- **Sharing hands over bytes, not a link.** `a.download` on a `blob:` URL leaves iOS holding a URL
  that means nothing outside the tab that minted it, so a recipient opens a blank page.
  `navigator.share({files:[…]})` is tried first with no `text`/`url` beside it, and the download is
  the fallback. The launcher's iframe already carries `allow="… web-share"`, so this works framed.

### The guards — `tools/check_fate_reader_export.py` and `tools/check_fate_reader_export_ui.py`

Two checks, because either alone is the bug this section is about. The routes were never broken; the
*page* was.

```powershell
python webapp\tools\check_fate_reader_export.py                       # the routes
C:\Python\Python311\python.exe webapp\tools\check_fate_reader_export_ui.py http://localhost:9002
```

`check_fate_reader_export.py` casts the fixture chart, downloads a PDF, then sends an email with
`mailer.send` replaced — nothing is delivered and no ACS resource is touched — and asserts the
attachment is a real PDF, correctly named, and within 10 % of the downloaded file's size. Byte
equality is deliberately **not** asserted: the report embeds a build timestamp, so two composes of
one chart differ in a handful of bytes, and an equality check would fail for a reason that has
nothing to do with the property being tested. It then forces `pdf.is_available()` false and asserts
the mail still goes with `pdfAttached: false`, and that a bad address is refused before anything is
composed. Verified under **both** pipelines: `OLD_REPORT` (42 KB) and `NEW_FRAMEWORK_V1` (101 KB,
matching production byte for byte in order of magnitude).

`check_fate_reader_export_ui.py` drives a real browser at 390×844: the block is **absent on the
doorway**, present once a reading renders, and `compareDocumentPosition` proves it sits *after* the
card feed rather than merely existing somewhere. It clicks **Tạo file PDF** and catches the actual
download (100,571 bytes, `%PDF`), asserts every input is ≥ 16 px — a sub-16px field triggers the iOS
focus-zoom regardless of the platform's locked viewport — and asserts a bad address is refused in the
page. It deliberately does **not** click **Gửi email**: a check that mails somebody every time it
runs is a check people stop running.

Both flags must be on for the UI check (`FATE_READER_USER_READING_UI=1`,
`FATE_READER_NEW_FRAMEWORK=1`). Without the second, `POST /api/user-reading` answers **409
`pipeline`** and there is no reading to export — which reads exactly like a broken page and is not.

---

## The exported PDF is the reading on the page — `user_pdf.py`

The section above restored the export. It did **not** make the export the reader's own reading, and
that gap came back as the owner's next report, again in Vietnamese: *"Tôi muốn pdf đúng nội dung và
structure hiển thị trên website. Người dùng xem gì hiện lên web thì sẽ pdf đúng nội dung đó"* — **I
want the PDF to be exactly the content and structure shown on the website; whatever the user sees on
the web is what the PDF must contain.**

They were right, and again nothing was *broken*:

| | The page renders | The file contained |
| - | ---------------- | ------------------ |
| Built by | `user_reading.build` | `authority.build_authoritative_report` |
| Structure | 8 card sections — Tổng quan, Công việc & tài chính, … Bát Tự | 8 report sections — `INPUT_AND_STRUCTURE`, `FOUNDATION`, … `ANNUAL` |
| A unit is | a card: headline, Luận giải sâu, Mặt thuận, Điểm cần lưu ý, Nói gọn | a numbered subsection with its claim rows |
| Opens on | the reader's identity block | the ruleset stamp |

Both documents come from the same chart, the same claims and the same
`semanticSnapshotId` — so every consistency check the app had was passing while the reader
downloaded a document they had never seen, in an order they could not navigate, and could not find
the paragraph they wanted to keep. **"Provably the same content" and "the same document" are not the
same property**, and only the first was ever being checked.

### The rule

> **What the page renders is what the file contains — same content, same order, same structure.**

`webapp/fate_reader/user_pdf.py` implements exactly that and nothing else. It takes
`UserReading.user_payload()` — the object the browser is handed, not a second build — and walks it in
the order `fate_reader_user.js` paints it:

```
renderIdentity + #fru-ov-takeaway  ─►  band "Thông tin lá số": facts, the two now-chips, the opening line
renderFeed → renderFeedSection     ─►  one band per feed section, in order; "Vận" opens on the đại vận strip
  renderCard                       ─►  eyebrow → title(+badge) → rows → headline → the deep body
#fru-ov-status                     ─►  the closing status line, no band (it has no heading on screen)
renderMethodSheet                  ─►  band "Phương pháp & nguồn" — the sheet behind ⓘ
```

### Three things that are easy to get subtly wrong

- **A card is exported open.** On screen a card arrives collapsed and *swaps* its short reading for
  the deep one; `.fru-rc[data-level="2"]` hides `.fru-rc-short` **and** `.fru-rc-signals`. A file has
  no tap, so every card is written opened — headline, then the deep body — and the short reading and
  the two signal rows are written only for a card with no deep body to swap to. Writing both is not a
  harmless extra: the strength *is* the first line of Mặt thuận, so the card would state it twice
  under two labels and read as the reading repeating itself.
- **Nothing is added that the page does not show.** `overview.paragraphs` is in the payload and
  rendered nowhere, so it is not exported. Level-3 evidence is a separate request the file cannot
  make, so it is not invented. A superset fails the rule exactly as a subset does.
- **Prose stays prose.** `pdf.py` gained two row kinds for this: `★` (`LEAD`) is a card's headline,
  set larger and semibold like `.fru-rc-headline`, and `¶` (`PARAGRAPH`) is a `<p>` — full width, no
  bullet. Mặt thuận / Điểm cần lưu ý / Trong thực tế really are `<ul>` on the page and stay bullets;
  Nói gọn opens the tinted `◆` panel, which is `.fru-noigon` exactly. Before this, *every* line was a
  bullet, so a three-paragraph interpretation read as three unrelated points.

### The ruleset stamp moved; it was not dropped

The technical export opens on `pdf.ruleset_stamp()` — ~200 words of ids and authority levels — for a
stated reason: an exported reading is the artefact people argue over months later, and a độ sáng can
only be defended if the file says which table produced it. That reason survives; opening a *reader's*
reading on it does not, and §15 already says ruleset ids live behind **Phương pháp & nguồn**.

So `pdf.build` gained one field, `stamp` (default `True`, so every existing caller is untouched), and
the reader's document sets it `False` and appends the same text to the method section under **Bộ quy
tắc đã dùng**. It is still visible in print, still in the PDF metadata (`/Subject`, `/Keywords`), and
still reproduces the chart — it is simply no longer the first thing the reader meets.

### Which document a request gets

`api._render_report_pdf` still is the one builder both routes call, and it asks the same questions
the page asks, **in the same order `fate_reader.index()` picks a template in** — the structure flag
above the presentation flag — so the file and the page cannot land on different structures.

| Structure / presentation | The file |
| ------------------------ | -------- |
| `READING_STRUCTURE_V2` (production) | the V2 reading **as the reader has it open**, via `_render_user_reading_v2_pdf` → `user_pdf.build_document_v2` (see [The V2 export is what is on the screen](#the-v2-export-is-what-is-on-the-screen--build_document_v2)) |
| `USER_READING_MODE`, structure flag off | the V1 reading, via `_render_user_reading_pdf` → `user_pdf.build_document` |
| `AUDIT_TECHNICAL_MODE` (both flags off) | the authoritative report, byte for byte as before |
| `OLD_REPORT` pipeline with the UI flag on | the old document — `build_authoritative_composition` returns `None`, and the page cannot render a user reading either (`/api/user-reading` answers 409) |

**There is no fallback from the reading to the report.** A failed export answers 502 and says so; it
never substitutes the other document. Substituting is what produced this defect, and a silently
different document cannot even be noticed.

`year` is now sent by the page (`pdfRequest`, and the `share-email` body) and resolved by
`_reading_year`, falling back to `chartData.viewYear.year`. That fallback matters: `viewYear` is an
**object** (`{year, age, …}`), so `user_reading.build`'s own `int()` fallback cannot read it and the
export would have been composed for a different year than the page — silently, since a reading for
the wrong year renders perfectly.

### The guard — `tools/check_fate_reader_pdf_matches_page.py`

```powershell
python webapp\tools\check_fate_reader_pdf_matches_page.py
```

It casts the fixture chart, fetches `POST /api/user-reading`, composes the document, and asserts four
things: the bands are identity + the feed's sections in the page's order + the closing note + the
method sheet; **every** string the page can render (661 of them on the fixture — facts, chips, titles,
headlines, strengths, watch-outs, deep paragraphs, list items, Bát Tự lines, method rows) is in the
file, by substring, because a collapsed card's short reading is one *sentence* of a deep paragraph;
no technical-report section id or composition/structure version leaks into the reading body (the
method sheet is exempt — that is where they belong); and the whole thing renders through `pdf.build`
and comes back from the route as the same bytes.

The page-side extractor is written from the JS rather than from `user_pdf`, deliberately: a check
that walks the same code it is checking proves only that the code is self-consistent.

Measured on the fixture chart (6/5/1987, 10h, nữ, viewing 2026): **27 pages, ~101 KB, 11 bands, 46
cards**, and `check_fate_reader_export.py` still passes under both presentations.

---

## The V2 export is what is on the screen — `build_document_v2`

### The capability vanished for a fourth time, and again nothing changed

`README`-worthy on its own: **this is the fourth capability a cutover has removed without removing
any code.** Saved profiles and the named loading checklist went with the presentation cutover; PDF
export and email went with it too and were restored above; and then cutting `/fate_reader/` over to
`READING_STRUCTURE_V2` (#209) took the export away again. Nothing was broken — `pdf.py`,
`user_pdf.py`, `POST /api/export-pdf` and the renderer all kept working, and `/fate_reader/config`
kept reporting `pdf: true` in production. The only page with a control that called them was
`user_reading.html`, and with the structure flag on **nobody is served that page.**

The owner filed it as *"bật lại chức năng xuất pdf … để cuối màn hình"* — turn the export back on, at
the foot of the screen — and added the sentence that shapes everything below:

> *"xuất đúng content được load lên trên màn hình, những gì không được load lên thì không xuất"* —
> export exactly the content loaded onto the screen; what has not been loaded is not exported.

### Why V2 needs a second rule, not the same one

V1's rule was "the file is the page", and V1 could satisfy it by walking the payload, because the
page *had* the whole payload. V2 does not. `POST /api/user-reading/v2` ships **level 1 only** — Khối
0, six collapsed Part 1 cards, five collapsed axes, the timeline — and every deep reading, palace
drill-down, Bát Tự dive, đại vận and technical basis is a separate `/section` request made when the
reader taps for it. On the fixture chart that is **53 lazy nodes**, none of which a reader has seen
on arrival.

So exporting "the reading" under V2 would hand back a document the reader has never seen — the same
defect the technical report was, just longer. The rule therefore has two halves, and the file must
satisfy **both**:

| Half | Means |
| ---- | ----- |
| Nothing missing | Every collapsed face, and every node the reader opened, is in the file |
| Nothing added | A node the reader never opened, or opened and then collapsed, is **not** |

### Ids in, text out

The browser is the only thing that knows what is open, so it says so — and says **nothing else**.
`POST /api/export-pdf` gained two optional fields:

| Field | Type | Meaning |
| ----- | ---- | ------- |
| `openNodeIds` | `string[]` | The V2 node ids currently rendered and visible, in page order |
| `openTopicIds` | `string[]` | The level-3 evidence topics currently open |

Each id is resolved against the reading **this request rebuilds** (`reading.node_payload(id)`), and
an id that does not resolve is skipped in silence — a stale id means the page is a moment ahead of
this rebuild, which is not worth taking a reader's document away for. `sections` is still discarded
exactly as before. That division is the point: *the browser chooses the subset, the server composes
every word.* A browser that could post content could put anything in a confidential file.

Both are capped at 200 ids (`api._MAX_OPEN`), because the App Service runs one worker with 32
threads for the whole site and an unbounded list is an unbounded resolve on a shared thread.

### What the page reports, and why it reads the DOM

`fate_reader_v2.js` marks every body it renders a node into with `data-node-id` + `data-loaded="1"`
(and evidence panels with `data-topic-ids`), then collects them at export time:

```js
document.querySelectorAll("#frv2-main [data-node-id]")   // loaded === "1", and no hidden ancestor
```

**Read off the DOM, not off `state.nodes`**, and the difference is the whole instruction.
`state.nodes` is a cache of everything ever fetched — including a card the reader has since
collapsed and a đại vận the timeline slot has since replaced. Neither is on screen, so neither
belongs in the file. `check_fate_reader_v2_export_ui.py` asserts exactly this: open an axis and the
file grows by 5,419 bytes; collapse it again and the file returns to **byte-identical** to the
closed one.

### Composition order — `user_pdf.sections_v2`

The same discipline as V1: walk what the renderer paints, in the order it paints it.

| Band | From | Notes |
| ---- | ---- | ----- |
| **Thông tin lá số** | `khoi0` | 0.1 birth facts + confidence, 0.2 structure rows, 0.3 the twelve palaces |
| **1 Tổng quan** … **3 Đại vận và thời điểm** | `parts[]` | timeline first where present, then the cards, then any đại vận opened off the timeline, then the Lưu nguyệt placeholder |
| **Khám phá Bát Tự** | `baziExplore` | the §9A directory's row labels, plus any dive opened from it |
| **Phương pháp & nguồn** | `method` | with the ruleset stamp under **Bộ quy tắc đã dùng**, as V1 |

Four decisions inside that are worth not rediscovering:

- **An opened card swaps its face, it does not stack.** `renderCard` sets `face.hidden = true` when
  level 2 arrives, so `_v2_card_rows` writes the node body *instead of* the headline/strength/watch-out
  rows. Writing both states the strength twice under two labels — the same trap `_card_rows`
  documents for V1.
- **A closed child contributes nothing, not even its label.** A row reading "Chi tiết cung Mệnh"
  with no section under it promises the file has something it does not.
- **`gioiHan` is exported for V1 and not for V2**, because `fate_reader_user.js` renders it and
  `fate_reader_v2.js` does not. `_deep_rows(deep, gioi_han=…)` is one writer with one flag; a block
  that is on one page and not the other must not be in both files.
- **A node is written once**, at the first place the page shows it (`_Open.taken`). A Bát Tự node
  hangs under its axis *and* under the §9A directory, so a reader who explored both ways would
  otherwise get it twice.
- **Khối 0's palace grid and the method sheet are exported even though both are folded** (a
  `<details>` and a closed sheet). They arrive **with** the overview and are written into the page —
  folded, not unfetched. Only a *lazily fetched* node is absent from the file when it is absent from
  the screen.

Level 3 evidence is the one place V2 differs from V1 in what it will export. V1 deliberately left
the evidence panels out — there they were a request the file could not make. Under V2 they are a
request the reader has already made, so `openTopicIds` brings them in, composed from the same
`UserReading.evidence_payload` the endpoint serves. That store lives on the V1 reading, so it is
built **only when a panel is actually open**.

### The control — at the foot, in V1's own markup

`user_reading_v2.html` carries `#frv2-export` after the whole reading and before the **Phương pháp &
nguồn** link, using the same `.fru-export*` classes and the same stylesheet as V1's block, so this is
the control coming back rather than a second one being built. It is hidden until `/fate_reader/config`
reports `pdf: true`, and its lede states the rule the file obeys, because it is the one thing a
reader can act on:

> *File PDF chứa đúng những phần đang hiển thị trên màn hình. Phần nào bạn chưa mở ra đọc thì không
> có trong file.*

Share and download work exactly as V1's do: Web Share Level 2 gets the **File**, never a `blob:` URL
(which on iOS is a dead link outside the tab that minted it), with a download fallback everywhere
else. Only the PDF half is restored here; the email block is V1's and has not been ported.

### The guards

```powershell
python webapp\tools\check_fate_reader_pdf_v2_matches_page.py
# and, against a server started with FATE_READER_READING_STRUCTURE_V2=1:
C:\Python\Python311\python.exe webapp\tools\check_fate_reader_v2_export_ui.py http://localhost:9002
```

The first proves the **document**: bands in page order; every collapsed face present with nothing
opened; the 25 lines that are exclusive to `axis:SELF` absent until it is opened and present once it
is; the collapsed face swapped rather than stacked (asserted on the `★` row marker, since an axis's
headline is drawn from its core theme and the *words* legitimately reappear inside Luận giải); a
nested palace in and its sibling out; and an invented id composing nothing.

Both directions are stated **per node relative to what is already in the file**, not by raw
containment, and that is not a weakening — two axes reading the same chart legitimately share
sentences, so "a line of B appears in A's file" is not evidence of a leak. What is evidence is
whether the lines *exclusive* to B ever arrive without B being opened.

The second proves the **page**, which is what actually broke: the block is absent on the form screen,
present at the foot of the reading, its note field clears the 16 px iOS floor, and the posted
`openNodeIds` is `[]` → `['axis:SELF']` → `[]` as the reader opens and collapses one axis, with the
downloaded file's size following it exactly.

Measured on the fixture chart (6/5/1987, 10h, nữ, viewing 2026): closed export **50,423 bytes**, one
axis open **55,842 bytes**, collapsed again **50,423 bytes**.

---

## 0.3 is a lá số, not a list of twelve boxes — `board.py`

0.3 rendered the twelve palaces as a responsive list: palace name, can-chi, a few star names, two
per row on a phone. Every fact in it was true, and it was **not a chart**. The owner sent a
screenshot of a conventional lá số and asked for "chuẩn như style hình đính kèm".

That is not a request for decoration, and the reason is worth stating because it is the whole
justification for the work:

> **A lá số is read spatially.** The cell opposite Mệnh is its **xung chiếu**; the two cells at 120°
> are its **tam hợp**; the đại vận runs round the ring. Those three relationships are how a reader
> checks what the reading says against their own chart. A list preserves every *fact* and destroys
> every *relationship*, so it silently removes the reader's ability to verify anything.

### The form

4×4. Twelve palaces round the ring, placed by **branch** — never by palace order — with the middle
four cells given over to the thiên bàn:

```
 Tỵ    Ngọ   Mùi   Thân
Thìn  ┌───────────┐  Dậu
Mão   │  thiên bàn │  Tuất
 Dần   Sửu   Tý    Hợi
```

Each cell carries what a printed chart carries: can-chi and the palace name and the đại vận start
age on the head line; the branch's ngũ hành and the palace's own ordinal (`Th.1`…`Th.12`) beneath;
the chính tinh in caps with their brightness letter; then **the rest of the cung in two columns**
(§0.3.1); Triệt and Tuần as bars; and the foot strip
`ĐV.<palace> · <vòng Tràng Sinh> · LN.<palace>`.

### `board.py` positions and labels. It computes no astrology.

That constraint is the design, because the obvious way to fill in a paper chart's labels is to start
deriving them — and a layout module deriving astrology is a second engine nobody would ever compare
against the first.

| Label | Where it comes from |
| ----- | ------------------- |
| Cell position | The form itself. Fixed table. |
| Branch ngũ hành | A classical constant of the form. Fixed table. |
| `Th.n` | The palace's own ordinal. Fixed table. |
| Đại vận age | `palace.daiHan.startAge` — the engine's |
| `ĐV.*` | `chart.daiVan[current].hanPalaces` — **read, never re-derived** |
| `LN.*` | The same rotation applied to `chart.luuNien.menhBranch`, and **the rotation is read off this chart's own ring** rather than tabulated, so this module cannot disagree with the engine about the palace order |
| Vòng Tràng Sinh | Picked out of the palace's `kind: "vòng"` stars by name — that bucket also holds the vòng Thái Tuế and vòng Bác Sĩ, and printing the wrong cycle is invisible to a check that only counts stars |
| Brightness, tứ hóa, star kinds | The engine's own fields, abbreviated |
| A star's ngũ hành and cát/hung | `star_traits.lookup()` — the fixed table stored in `fate_reader_star_traits` (§0.3.1). Looked up, never worked out |

**`LN.` follows this deployment's lưu niên, which is the viewing year's branch** (`tuvi.py`:
`menhBranch = view_chi`). Sites that print **tiểu hạn** in that slot show a different palace, and the
reference screenshot is one of them. This deployment does not model tiểu hạn, and inventing it in a
layout module to match a screenshot is exactly what the table above exists to prevent — the board
would then disagree with the reading printed beside it.

## 0.3.1 The cung is two columns, and every star is coloured — `star_traits.py`

The owner sent a second screenshot of the same conventional chart and asked for four things: the
stars of a cung set as **two columns with the good ones on the left and the bad ones on the right**,
the **ngũ hành colour of the cung** shown, the **ngũ hành colour of every star** rather than only the
chính tinh, and the **lưu tinh placed after the natal stars**. With one instruction attached that
decides the shape of the answer:

> *"kiểm tra lại phần đánh giá tính chất tốt, hay không tốt này hệ thống có chưa. Nếu chưa thì không
> để tự generate trong mỗi lần hiển thị, mà cần thống nhất giá trị sẵn, lưu vào database và hiện lên
> theo đúng luật đã định."*

**The system did not have it.** There were two partial tables and neither could be used:

* `tuvi._STAR_ELEMENT` holds elements for the **fourteen chính tinh only** — it exists to feed the
  ngũ hành balance tally, not to colour a board, and it says nothing about the other ninety-odd stars.
* `llm._MALEFIC_STARS` is eight names used to **rank what a model should mention first** in a prompt.
  Reusing it as a display rule would have classed every star not on that list as benefic by omission,
  which is a claim about forty stars made by accident.

So the values are agreed once and stored. `star_traits.CATALOG` is the table — **110 stars**, each
with a ngũ hành and a nature (`cát` / `hung` / `trung tính`) — and `fate_reader_star_traits` is where
it lives.

### The database is the store of record; the constant is the seed

| | |
| - | - |
| Table | `fate_reader_star_traits` — `name` (PK), `element`, `nature`, `catalog_version`, `updated_at` |
| Seeded by | `star_traits.lookup()` on first use, via `schema.ensure_schema()`, rewriting every row **only** when the stored `catalog_version` differs from `star_traits.CATALOG_VERSION` |
| Cached | in-process for `CACHE_SECONDS` (600), so a reading is not a query per star and an operator's `UPDATE` still reaches readers without a restart |
| Degrades to | the same values from `CATALOG`, on `SQLAlchemyError` / `OSError` / `RuntimeError` — `RuntimeError` because `db.get_engine()` raises it when nothing is configured |
| Reported by | `star_traits.source()` — `"database"` or `"code"` |

The version gate is what lets a deploy publish a corrected table **without** destroying a manual
correction: bump `CATALOG_VERSION` in the same edit as the table and the next process rewrites the
rows; leave it alone and the stored rows stand. An **empty** table is treated as "the database has
nothing to say" and falls back to the seed, because zero rows would blank every colour and put every
star in one column — a silent, total loss that looks exactly like a stylesheet failure.

### Where the values came from, and the three that knowingly differ

Chính tinh elements are **read from `tuvi._STAR_ELEMENT`**, never copied, so the board and the ngũ
hành balance tally cannot disagree about the same star. Everything else is the classical Vietnamese
table, calibrated **against the owner's own reference chart star by star** — its legend (Kim grey,
Mộc green, Thủy black, Hỏa red, Thổ orange) makes the screenshot a readable data source, and doing
that turned a guess into a transcription.

Three entries are deliberately not what that chart shows, and they are named here so the difference
is a decision rather than a bug: **Tướng Quân** and **Thai Phụ** are `cát` here and appear on the
malefic side there, and **Đẩu Quân** is `hung` here to match it against the milder reading elsewhere.

Two whole groups are deliberately `trung tính`:

* **The fourteen chính tinh.** Whether Thất Sát is "bad" is answered far better by the brightness
  code already printed beside it, and the fourteen never enter the two columns anyway — they have
  their own line. A fixed label there would be a claim the board then could not show.
* **The vòng Tràng Sinh.** Its twelve entries are stages of a cycle, not stars. They carry no element
  either, and they are printed **only in the foot strip**, where a paper chart puts them — listing
  them in a column as well printed the same fact twice and pushed the real stars down.

### What the cell now draws

```
Nhâm Tý          MỆNH        3     <- can-chi · palace (in the cung's ngũ hành colour) · đại vận age
+Thủy                     Th.1     <- the cung's ngũ hành, coloured by it
VŨ KHÚC (V)  THIÊN PHỦ (M)         <- chính tinh, in caps, with brightness
Đào Hoa            Thiên Hình      <- cát left            hung right
Hồng Loan          Phi Liêm
Thiên Đức          L.Thiên Khốc    <- lưu tinh last, inside each column
Ân Quang           L.Thiên Hư
Phúc Đức (TT)      L.Tuế Phá
ĐV.TỬ   Mộc Dục   LN.DI            <- the foot strip
```

* **Neutral goes left.** A star nobody calls malefic is not evidence of trouble, and a third column
  does not fit a cell. Left is "cát và trung tính", which is what the reference chart does.
* **Order down a column** is `hóa → phụ → vòng → lưu` (`board.COLUMN_ORDER`) — the same weighting the
  reading itself uses (`llm._tiered_stars`), with the year's overlay last so it is visibly an overlay.
* **The split is `1fr 1fr`, not content-sized.** With `auto auto` a cung holding six benefics and one
  malefic would put its divide three-quarters across while the cung beside it put it at a third — and
  the eye reads the *position* of a name as its side. A fixed split makes "the right-hand column"
  mean the same thing in all twelve cells.
* **One name per line, clipped, both columns flush left.** A wrapped name runs under the other column
  and lands where a star of the opposite nature reads.
* The board's track floor grew from `10.5rem` to `13rem` and its `min-width` from `42rem` to `52rem`,
  because a half-column has to fit `Thiên Thương` without an ellipsis.

### Colour

Every star and every cung now carries a `frv2-el-*` class, so **an uncoloured name means "not in the
catalogue"** — a real and rare statement rather than the normal case it used to be. The scale is
written for the light shell first (`:root` is light; dark is a `prefers-color-scheme` override),
because Thủy really is the ink colour on a printed lá số: `--fr-ink` for Thủy, and Kim/Mộc/Hỏa/Thổ
darkened for paper and lifted again for dark. `.frv2-pal-el` overrides the sub-line's `opacity: .62`,
and the columns carry no opacity at all — an opacity below 1 mixes a colour with the background, and
a 62% Hỏa and a 62% Thổ are the same brown.

The legend under the board now names both rules — the five ngũ hành swatches, plus "Cát tinh — cột
trái" and "Hung tinh — cột phải" — and the note says in Vietnamese that the values come from the
system's fixed star table and are not re-derived per render. A reader who works the split out
backwards inverts every cung on the page, so it is not left to be inferred.

#### The palace name takes its cung's ngũ hành too

`.frv2-pal-name` was a single accent gold for all twelve cells. The element **was** on the board, but
only as a two-character label in the dimmed sub-line, so reading the ring's elements meant reading
twelve small labels one at a time — and the element of a cung is the first thing asked of it, because
Nô Bộc, Quan Lộc or Điền Trạch is weighed by how its ngũ hành sits against bản mệnh. The name now
carries `frv2-el-*` from `cell.elementName` (already published by `board.py` for the element label),
so the ring's elements are legible at a glance and one colour scale runs across the whole board:
cung name, cung element, star names and legend swatches.

Two details are load-bearing:

* **The accent fallback is written `:where(.frv2-pal-name) { color: … }`.** `.frv2-pal-name` and
  `.frv2-el-hoa` have equal specificity, so a plain rule would be decided by which block happens to
  sit later in the stylesheet — a colour that silently inverts the moment someone reorders two
  sections. `:where()` carries no specificity at all, so the element class wins on its own merit and
  the accent applies only to a cell with no element.
* **Thủy palaces come out ink, not gold**, exactly as Thủy stars and the Thủy element label do. That
  is the scale being honest rather than a missing colour, and it is what the check below distinguishes.

`check_fate_reader_board.py` asserts it where it can actually be wrong: all twelve names carry an
element class, the browser's **computed** colour on each name equals the computed colour of that
cell's element label, and the twelve names use at least four distinct colours. The class check alone
would pass a board painted one flat colour by a losing specificity battle, which is the exact defect
the `:where()` exists to prevent.

### It scrolls; it never reflows

Two facts make this the only workable option, and either alone would be enough:

* **The geometry is the content.** Reflowing to one column on a phone reproduces exactly the list
  this replaced — with extra steps.
* **Pinch-zoom is disabled platform-wide** (`pwa.VIEWPORT`), so a board scaled down to fit 390 px is
  unreadable and the reader has no way to enlarge it.

So the board is `min-width: 52rem` inside an `overflow-x: auto` wrapper: it fits the reading column
exactly on a desktop and pans on a phone. (It was `42rem` with `minmax(10.5rem, 1fr)` tracks until
the cung became two columns; a half-column has to fit `Thiên Thương` without an ellipsis.) Two sizing
traps were paid for on the way, and both are
recorded in the stylesheet: `minmax(0, 1fr)` tracks let the cells overflow *outside* their column
(clipping the fourth one instead of scrolling), and `width: max-content` blew the board out to
**3,715 px**, because a wrapping star list still reports its unwrapped row as its max-content width.

### The export follows

`user_pdf._khoi_0_section` writes 0.3 from the board when the payload carries one — the thiên bàn
rows, then one entry per palace with every label the cell shows, **including the two columns, written
as `Cát: …` and `Hung: …`**. Merging them back into one run would answer "is this a good palace?"
differently from the screen, which is the one thing that module exists to prevent. The file has no
4×4 grid worth drawing, but "the file is the page" is about the information, and a file still showing
the old flat list would be a different 0.3 from the screen. The by-kind lists stay as the fallback so
a payload built before the columns existed still exports.

### The guard — `tools/check_fate_reader_board.py`

```powershell
python webapp\tools\check_fate_reader_board.py                          # the payload
python webapp\tools\check_fate_reader_board.py http://localhost:9017    # and the page
```

It asserts the form (twelve branches, one per cell, the middle four free), and then the two
geometries the board exists for **against the engine's own answers**: the cell opposite Mệnh is its
`xungPalace`, and the cells at 120° are its `tamHopPalaces`. Then every label is compared with the
chart it came from — palace, `Th.n`, đại vận age, `ĐV.`, the vòng Tràng Sinh entry — every star on
the board is checked to belong to that palace, and **every element and every cát/hung is compared
against `star_traits.lookup()`**, so the board can neither invent a colour nor drift from the stored
catalogue. A star the catalogue has no element for fails outright: on a board where everything else
is coloured, one name in body colour reads as a broken stylesheet rather than as a data gap.

It then asserts the columns: the two of them hold exactly the cung's non-chính-tinh stars minus the
vòng Tràng Sinh stage, nothing sits on the wrong side, no lưu star precedes a natal one, and every
cung has an unsigned ngũ hành to colour its element label by. Finally it drives the page: twelve
cells, twelve two-column blocks, both columns populated, **no star name without a `frv2-el-*` class**,
all twelve cung elements coloured, no cell overflowing its track, all twelve ages rendered, the board
scrolling rather than fitting 390 px, the legend present, no page errors.

> The page half needs `FATE_READER_READING_STRUCTURE_V2=1` on the server it drives, or `/fate_reader/`
> serves the audit page and the run dies waiting for `#fru-day`.

---

## Named loading steps in `USER_READING_MODE` — the second thing the cutover left behind

The technical presentation replaced its spinners with a **named step list** for a stated reason,
and that reason is worth quoting because the new page reintroduced exactly the thing it was written
about:

> A single spinner collapses all of that into "something is happening", which is exactly what the
> app owner objected to — you cannot tell a section that is nearly done from one that has not
> started, and a wait with no visible movement reads as a hang.

`USER_READING_MODE` shipped with one spinner and one fixed sentence. Measured against **production**,
not a warm local server, that spinner covers:

| What | Measured |
| ---- | -------- |
| `POST /api/chart` | **3.7 s** |
| `POST /api/user-reading` (cold, never-seen chart) | **8.0 s** |
| `POST /api/user-reading/evidence` (one level-3 basis) | **9.5 s** |

So a cast is ~12 s of motionless spinner, and every level-3 open is ~9.5 s under the single line
*"Đang tải cơ sở…"*. Worth knowing while reading that table: **`/api/user-reading` is the
deterministic composition pipeline, not an LLM call** — a chart the server has never seen still
builds in 8 s. The time is real work, not a model queue, so it cannot be tuned away; it can only be
made legible.

### The component

`makeSteps(target)` in `fate_reader_user.js` is the technical page's component, ported to `fru-`.
Same four states — **waiting its turn, running, done, failed** — same tick-and-cross drawn from the
icon box itself (no icon font, no SVG), same `add` / `set` / `note` / `remove` API, plus a
`count(done, total)` helper for the *"Đã xong {done}/{total} mục…"* line.

**Its load-bearing rule is honesty, and it is the reason there is no progress bar.** A step moves
only because the request it stands for moved. There is no timer advancing anything, and no step for
work the client does not actually do. A fabricated step is *worse* than a spinner: it is a spinner
the reader cannot tell is lying.

That rule also decides how many steps each load gets. It would be easy to invent a longer, more
impressive list by naming the seven feed sections — but the server returns them in **one** response
and rendering them is instant, so those steps would flash past having measured nothing. The steps
below are the calls that genuinely happen, and nothing else.

### Every load that waits now says what it is doing

| Load | Steps |
| ---- | ----- |
| Casting from the form | *Lập lá số* → *Dựng bản đọc* |
| Opening a saved profile | *Mở hồ sơ đã lưu* → *Lập lại lá số từ ngày sinh đã lưu* → *Dựng bản đọc* |
| Opening a level-3 basis | *Tìm cơ sở kỹ thuật cho `<tên mục>`* |

Three details are deliberate:

- **The profile step says the chart is being cast _again_**, because that is what happens (see the
  saved-profile section above) and a reader watching a "re-cast" step is being told something true
  about why their saved reading can differ from the one they saved.
- **Falling back to the stored snapshot is marked _done_, not _failed_** — with its label rewritten
  to *"Dùng lá số đã lưu (không lập lại được)"*. A cross against a step whose result the reader
  actually received would be a lie in the other direction.
- **The level-3 step is named after its card.** Several cards can be open at once, so an unnamed
  step one level down is the same uninformative spinner again — the reader cannot tell which card
  is still working.

### A failed part fails alone, and offers its own retry

This is the behaviour that made the technical page's list worth more than a progress indicator, and
it is restored with it: a level-3 basis that fails marks **that step** failed, writes *"Chưa tải
được phần cơ sở."* and grows a **"Thử lại phần này"** button in place. The reading stays on screen,
the other cards are untouched, and fixing it does not mean collapsing and reopening the card. The
whole-screen error path (§58) is still there for a failure that really does cost the reading; what
changed is that one card's basis no longer borrows it.

The main load marks whichever part was still running before showing the error screen, so the error
is not the first hint that something stopped — the reader can already see *where*.

### Verified

**Sixteen checks in a real browser at 390×844**, with the network deliberately delayed by route
interception, because that is the only way to observe a transition on a warm local server and the
only way to force the failure path: both parts are named before either runs; the list is a polite
live region; part 1 is `running` while part 2 is `waiting`; the counter reads 0/2; part 1 becomes
`done` as part 2 becomes `running` and the counter moves to 1/2; the reading then renders. Then the
level-3 step is named after its card, an aborted request marks that step failed and offers a retry
while the reading stays on screen, and the retry loads the basis and clears the failure.

Four more cover the profile path: opening a saved profile declares **three** named parts, one of
them saying the chart is re-cast, its counter starts at 0/3, and the profile opens. The
twenty-three saved-profile checks were re-run unchanged as a regression.

**No Python changed here either.** Calculation, interpretation and every route are untouched; the
diff is the loading markup, the client and the stylesheet.

### Then the list named the calls, not the reading — so it also names the sections

What shipped above is right and is kept; this is the part of the owner's request it did not yet
answer. They asked for the app to *"hiện lên **các mục nhỏ** cần load … thông báo cho người dùng
đang load tới **mục nào**"*. Two entries — *Lập lá số*, *Dựng bản đọc* — describe what the **server**
is doing, and for the six-to-seven seconds `POST /api/user-reading` takes, one of them is still the
only thing on the page that is moving. The reader is told a call is in progress, not which part of
their reading is coming.

So the checklist also carries **one entry per section of the feed**, and the load is what fills them
in:

```
 ✓  Lập lá số
 ●  Dựng bản đọc
 ○  Tổng quan          ○  Đời sống          ○  Khám phá thêm
 ○  Công việc & tài chính   ○  Vận
 ○  Tình cảm & gia đình     ○  Bản thân
    Đã xong 1/9 mục…
```

- **The section names are server-owned** — `user_reading.section_plan()`, taken from the same
  `SECTION_TITLES` the feed itself is built from, served on `/fate_reader/config` as
  `userReading.sectionPlan` and read once by `bootAccount()` (the call that was already being made;
  a second fetch of one payload is how its two readers drift apart). The client keeps **no copy of
  the titles**, so the checklist cannot describe a page the server no longer builds.
- **They are contents, not stages, which is what keeps this inside §57.** "Công việc & tài chính" is
  a fact about the product; "resolving the semantic snapshot" would be the engine narrating itself
  at a reader. It also makes the list a table of contents for the page about to appear — the same
  rule the technical presentation's list follows ("Luận đại vận 3, 4", "Kể lại bằng hình ảnh").
- **Nothing about them is invented.** `renderFeed` is split into `indexCards` + `renderFeedSection`
  + `restoreOpenCards`, and `paintSections` renders **one section per turn of the event loop**, so an
  entry goes green *because its cards are in the DOM*. A section the reading produced no cards for is
  marked `skipped` — struck through — rather than reported as ready. Sections render in
  milliseconds; there is no artificial delay anywhere in it, and the point is not to make a fast
  thing look slow but to make the last seven entries **true**.
- **`setTimeout`, never `requestAnimationFrame`**, to yield between sections. rAF does not fire in a
  background tab, so a reader who switched away mid-load would come back to a reading frozen
  half-built with no error — the platform rule in `AGENTS.md`, and it applies exactly here.
- **The box is re-parented, not rebuilt.** The same node moves from the loading screen to the head of
  `#fru-feed`, so *Lập lá số* and *Dựng bản đọc* stay ticked across the screen switch — the moment the
  reader has most reason to want them — and the sections fill in beneath it. It is removed once
  everything has settled. `.fru-feed > .fru-steps` is its boxed-in-the-feed form.
- **Both routes share it**, so opening a saved profile counts to `n/10` and the form to `n/9`, off one
  list rather than two that can drift.

**Degradation is a shorter list, never a wrong one.** With `/config` unreachable no section entries
are added at all and the checklist is exactly the two- or three-entry one described above.

Two smaller fixes came with it, both visible in the screenshot that prompted them:

- **The level-3 step is now marked `done` before its panel repaints over it.** It was the only entry
  in the whole checklist that went from *being fetched* straight to gone, never recording that it had
  finished.
- **The saved-profile panel is hidden off the doorway.** `screen()` did not hide `#fru-saved`, so
  *"Hồ sơ đã lưu"* — and, signed out, a Google sign-in prompt — sat directly above the loading
  checklist and the error message. `renderSaved()` still owns *whether* there is a panel; `screen()`
  now owns *where* it is shown, and re-rendering the list can no longer reveal it from under a
  reading.

**Verified by `webapp/tools/check_fate_reader_loading.py`** (dev-only, Playwright, **not** in
`requirements.txt`), which drives a real load at 390×844 and asserts: the whole nine-entry plan is
named while the first call is still in flight; no label contains an engine word; `chart` runs first;
`reading` runs only after `chart` is ready; **never more than one entry is in progress at once**; the
box reaches the feed still carrying its ticks; every entry settles; the count climbs (`0/9 … 8/9`);
the box is removed only after the last entry moves; the level-3 step is named after its card and
reaches ready; and the saved-profile route still builds a checklist with section entries.

It records transitions with a **MutationObserver rather than polling**, and that is load-bearing: the
section entries settle in milliseconds, so a sampler at any sane interval catches the list
mid-cascade and reports a perfect load as broken — the first version of that file did exactly that,
claiming six steps "left unsettled". For the same reason it files a transition by the step's **id**
rather than by `closest()`: the level-3 step is marked ready and *then* its panel replaces its own
contents, so by the time the callback runs the node is already detached.

`check_fate_reader_user_reading.py` (64/64), `check_fate_reader_user_profiles.py` (24/24) and
`check_fate_reader.py` were re-run unchanged. **The only Python is `section_plan()` and the one
`/config` key that serves it** — no calculation, no interpretation, no route behaviour.

### And then `READING_STRUCTURE_V2` did it a third time

The structure cutover (#209) made `/fate_reader/` and `/fate_reader/reading` serve
`user_reading_v2.html`, and that page was written from scratch — so, exactly as `USER_READING_MODE`
had done to the technical presentation, it did not inherit the checklist. **The reader who asked for
this got a single motionless spinner back**, plus four separate bare `"Đang tải…"` sentences, one for
each thing V2 loads lazily. That is the same defect three times, and the third time it was worse:
V2 is lazy all the way down by design, so it has *more* waits than either page before it, not fewer.

The list of what showed nothing, and what each shows now:

| Wait | Was | Is |
| ---- | --- | -- |
| The cast — `POST /chart` then `POST /user-reading/v2` | one spinner, one fixed sentence | `Lập lá số`, `Dựng bản đọc`, then one entry per section: `0 Thông tin lá số`, `1 Tổng quan`, `2 Trục cuộc sống`, `3 Đại vận và thời điểm` |
| "Xem luận giải chi tiết" on a card | `Đang tải…` | `Dựng luận giải chi tiết cho <card>` |
| A đại vận tick | `Đang tải…` | `Dựng luận giải đại vận <ages> (<years>)` |
| A palace or Bát Tự disclosure | `Đang tải…` | `Dựng <what the control offered>` |
| "Xem cơ sở kỹ thuật" (level 3) | `Đang tải…` for *all* of its topics | **one entry per request**, `Tìm cơ sở kỹ thuật cho <card> (i/n)`, each relabelled to the real section title as it lands |

Everything above the client is the same component on the same `.fru-steps*` stylesheet, and the
rules it was written under still hold — a step moves only because the request or the render it
stands for moved, and there is no timer advancing anything.

Four things about the V2 wiring are worth knowing before changing it:

- **The plan is server-owned again, but from a different key.** `readingStructure.sectionPlan` on
  `/config`, built by `reading_v2.section_plan()` from `PART_TITLES` and the new `KHOI_0_*`
  constants. It is *not* `userReading.sectionPlan`: that one lists the V1 feed's sections, and a
  checklist naming parts of a page this structure does not build is worse than no checklist. The ids
  are the payload's own (`khoi-0`, `phan-1`…), which is what lets an entry declared before the first
  call answers be the same entry the render ticks.
- **The box is re-parented into `#frv2-main`, not `.fru-feed`** — this structure has no feed — so
  `fate_reader_v2.css` gives it the framing `fate_reader_user.css` gives it there.
- **The level-3 entries are relabelled on arrival, deliberately.** A basis's real title is only
  knowable from the answer, so promising it up front would be a fabricated step; `(i/n)` is what is
  honestly known before the call. One topic failing marks only its own entry and the rest still
  render, and the retry is offered only when *nothing* landed — otherwise it would refetch what is
  already on screen.
- **A `409` gets no retry button.** The reading on screen is no longer the one the server holds, so
  retrying returns the same 409; the reader is told to recast instead of being given a control that
  cannot work.

**`check_fate_reader_loading.py` is now structure-aware**, and that is the real lesson here rather
than a tidy-up. It asserted V1's selectors, so once V2 became authoritative it was green against a
page **no reader was being served** — it could not have caught this regression and did not. It now
reads `readingStructure.structure` from `/config` and drives whichever page is actually served,
with two checks added that only V2 needs: opening a card's level-2 detail must produce a named step
that runs and settles, and so must a đại vận tick. It also greps both clients for an *assigned*
`"Đang tải…"` literal, because every wait goes through `makeSteps` and that literal is the signature
of one that does not. Verified against both: **V1 green (9-entry plan, 8 sections), V2 green
(6-entry plan, 3 parts)**, and `check_fate_reader_reading_v2.py` 75/75 unchanged.

**No Python changed beyond `section_plan()`, three `KHOI_0_*` constants and the one `/config` key.**
Calculation, interpretation, composition and every route are untouched; the rest of the diff is the
loading markup, the client and the stylesheet.

### And then the reader asked what the *one long entry* was doing

Everything above is kept. This is the part of the same complaint the third pass still did not
answer, reported with a screenshot: the checklist named the four parts of the reading correctly,
and then **sat on `Dựng bản đọc` for the whole build** — five to eight seconds with `Đã xong 2/7
mục…` frozen underneath it — before the finished reading appeared all at once. The question was
exact: *"trong bước dựng lá số, có chia nhỏ các step đọc tới đâu màn hình loading báo hiệu tới đó
không?"*

It is the same defect as the original single spinner, one level down, and the reason it survived
three passes is that it was **structurally invisible**: every other entry in the list moves because
a request or a render moved, and this one entry *is* the request. Nothing outside the process could
see the eleven distinct things happening inside it.

#### What the wait is actually made of — measured, not guessed

`POST /api/user-reading/v2` is one call and eleven real stages, timed on the reference chart in a
warm process (`webapp/probe_stages.py`'s method; total ~5.3 s, ~7.5 s cold):

| Stage | Where | Cost |
| ----- | ----- | ---- |
| `chart-facts` — *Đọc dữ kiện lá số* | `composition.build_context` | **1.1 s** |
| `INPUT_AND_STRUCTURE` … `ANNUAL` (eight) | the composition's own section builders | **1.6 s** total, of which *Nền tảng tổng thể* is **1.0 s** and *Các mục chuyên đề* **0.4 s** |
| `compose` — *Viết lời cho từng mục* | `user_reading.build` | **0.6 s** |
| `structure` — *Sắp xếp bản đọc theo từng phần* | `reading_v2.build` | **2.0 s** |

So the wait is not one indivisible thing and never was — it is two heavy ends with eight named steps
between them.

#### The seam: `webapp/fate_reader/progress.py`

A **context-local reporter**, installed for the duration of one build and by one caller. Nothing is
threaded through `build_report` → section-builder signatures, and no module below knows a stream
exists. With nothing installed, `progress.stage()` is a `try/finally` around a call and
`progress.report()` is one `ContextVar.get`, which is what makes it safe to leave the instrumentation
in the deterministic pipeline permanently: the ordinary JSON route, every check and every offline
caller behave exactly as before.

`composition.build_report` brackets its own two loops; the route brackets the two assembly calls that
happen after the composition, because those are the route's calls and not the composition's.

**The labels are the composition registry's own `title_vi`**, read through
`composition.section_progress_label()`. There is no second copy of those titles anywhere, so a
section that is renamed, added or removed changes the checklist with it — the same rule
`section_plan()` follows one level up, and the reason `check_fate_reader_loading.py`'s
`FORBIDDEN_IN_LABELS` list can be applied to this plan unchanged.

#### The transport: the same POST, answered as a stream

```
POST /api/user-reading/v2
Accept: application/x-ndjson
   → {"stage":"chart-facts","label":"Đọc dữ kiện lá số","state":"running"}
     {"stage":"chart-facts",…,"state":"done"}
     …nine more…
     {"payload": { …the identical overview payload… }}
```

Four things about it are load-bearing:

- **Opt-in by `Accept`, not by a body flag.** The default is byte-identical to what shipped, so every
  existing caller — `check_fate_reader_reading_v2.py`, the PDF path, any client that has never heard
  of progress — is untouched, and a *new* client against an *old* server simply gets ordinary JSON
  and a quieter checklist.
- **The build runs on its own thread, with a queue between it and the generator.** Progress has to
  leave the process while the work is still going and the work is a single deep call stack, so
  something has to be free to write. The thread is bounded by the build itself and the request thread
  would have been blocked for exactly as long anyway — the platform's one-worker/32-thread budget
  buys one extra short-lived thread per in-flight build, not per request. The reporter is installed
  **inside** that thread, because it is context-local.
- **Errors are delivered in-band**, as a final `{"error":…, "status":…}`. The status line is long
  gone by the time a stage can fail, so `409 stale_reading` and `502` are raised by the client with
  the same `.status` and `.payload` a non-2xx body would have carried. A stream that ends with no
  final object is an error, never an empty reading. This is the one place where "it still returned
  200" would have been a silent success.
- **`X-Accel-Buffering: no`.** Nothing in front of this app is nginx, but a proxy that buffered the
  response would turn a live checklist back into the motionless entry this replaces *and the reading
  would still arrive*, so the failure would be invisible.

#### On screen: stages live **inside** the entry, not beside it

`makeSteps` grows a `sub(parentId)` handle; the stages render as a compact `.fru-steps-sub` list
within `Dựng bản đọc`'s own `<li>`, carrying `data-substep` rather than `data-step`.

That placement is the whole design, and it is why nothing above had to change:

- the top-level list stays a list of the **load's parts**, so exactly one top-level entry is ever in
  progress and the readiness count is still out of the same total — both existing invariants hold
  untouched;
- the count line gains the inside of the entry it is waiting on — `Đã xong 1/6 mục… (dựng bản đọc
  7/11)` — so the number under the list moves throughout the build instead of freezing;
- **the stages are declared up front**, all eleven, from `readingStructure.buildPlan` on `/config`,
  before the call goes out. A list that grew an entry as each finished would only ever be reporting
  work that was already over — the failure the whole checklist exists to fix, one level down;
- a stage the plan does not name is **ignored, not appended**: the declared list may not grow
  mid-load;
- when the entry settles its inside is removed, because the tick on the parent is the record and the
  box then follows the reader into their reading. A **failure keeps it** and marks the stage it
  stopped on, for the same reason the top-level list marks whichever part was running.
- Done sub-stages are a **tick, not a filled dot**. A dimmed filled dot was the first attempt and it
  sat beside a filled dot meaning *running*, which is the one confusion a checklist may not have.

**Degradation is, again, a shorter list rather than a wrong one.** No `buildPlan` (unreachable
`/config`), no readable body, or a server that answers ordinary JSON: no sub-list, and the load is
exactly the one that shipped before.

**A cache hit reports no stages, and that is correct.** `reading_v2.cached` answers a repeat visit
from memory without calling `produce()` at all, so nothing was built and nothing is claimed to have
been.

#### Verified

`webapp/tools/check_fate_reader_loading.py` is extended rather than joined by a second file, because
this is the same behaviour one level down. Its MutationObserver now also records `.fru-steps-substep`
transitions, and it asserts:

- `/config` publishes a `buildPlan` of at least six stages and **no label narrates the engine** — the
  existing `FORBIDDEN_IN_LABELS` list, applied to the new plan;
- every stage is **named before the build runs**, every one settles, and never two are running at
  once;
- the stages arrived **across** the build, not after it — `done` events spread over **≥250 ms**, and
  the first one before `reading` itself settled. This is the assertion that actually matters: a
  server reporting its stages only at the end would produce a perfect-looking list that ticked eleven
  times in one frame, and a reader could not tell it from the frozen entry it replaced;
- the sub-list is gone once the entry has settled.

It also now drives **a chart the server has never seen**, derived from the clock (birth year cycles
every 50 minutes, day under it, ~23-hour period). That is not incidental: with a fixed birth date the
file asserted the build exactly once per process and every later run was answered from the cache,
honestly reported no stages, and read as a broken build. A first load is also the only state in which
there is anything to watch, and it is the state a real reader is in.

Measured on a real load at 390×844: **11/11 stages ran and settled, one at a time, spread over
4.1 s**, with the count climbing `dựng bản đọc 1/11 … 11/11`. `check_fate_reader_reading_v2.py`
83/83, `check_fate_reader_user_reading.py`, `check_fate_reader_v2_refresh_cache.py` 16/16 and
`check_fate_reader.py` all re-run unchanged.

**No calculation, no interpretation and no reading content changed.** The only Python outside the
route is `progress.py`, two brackets in `composition.build_report`, `reading_v2.build_plan()` and one
`/config` key; the route gained a second answer shape for the same work.

**`LOGIC_VERSION` moves anyway, and should** — `39a4f9deb7a5` → `ff62047595af`. It is a digest of the
*source* of the modules that decide what a reading says, and `composition.py` is one of them, so
bracketing two loops in it is indistinguishable to the digest from changing what they produce. The
consequence is one flush of every reader's stored copy on the deploy, after which it repopulates
normally. That is the digest doing exactly the job it was added for: it cannot tell a harmless edit
from a harmful one, and the failure it exists to prevent — a stale reading, which is a perfectly
well-formed reading — is silent, while this cost is one slow load.
---

## Bát Tự V1 — the interpretation layer (`FR_BAZI_PRODUCT_INTERPRETATION_POLICY_v1.0`)

**The Bát Tự engine has been correct and silent.** It locks all 100 thập thần cells
(`BAZI_TEN_GODS_CANONICAL_v1.0`), locks the 25-cell seasonal table and the three strength gates
(`BAZI_STRENGTH_CANONICAL_v1.0`), and computes the luck run from real solar terms. What a normal
reader was shown was a luck-pillar table and one sentence: *"Bát Tự được xem song song trong phần
này."* Everything that would let someone answer **what does my Bát Tự say about me** stayed inside
the engine.

This phase adds the missing layer, and adds **only** that layer:

```
CANONICAL BAZI FACTS → BAZI TECHNICAL STATES → BAZI PRODUCT INTERPRETATION → BAZI TOPIC SYNTHESIS
   (already existed)      bazi_states.py        bazi_interpretation.py        bazi_synthesis.py
```

| Module | What it owns |
| ------ | ------------ |
| `webapp/fate_reader/bazi_states.py` | Deterministic **states** derived from published facts: day-master strength, thập thần prominence, element presence, *cấu trúc nổi bật*, and the Dụng Thần gate |
| `webapp/fate_reader/bazi_interpretation.py` | The **policy** and the 44-rule registry, plus `evaluate(chart) → list[BaziFiring]` |
| `webapp/fate_reader/bazi_synthesis.py` | `BaziTopicInterpretation`, thesis-first synthesis per topic, and the **BÁT TỰ TỔNG QUAN** overview |
| `POST /fate_reader/api/bazi-reading` | The whole reading for one chart, in three disclosure levels |
| `webapp/tools/check_fate_reader_bazi.py` | The verification, including the twelve-chart distinctiveness gate |

**It is a copy of the shape that already works for Tử Vi**, on purpose. `product_interpretation.py`
is imported for its *closed vocabularies* — dimensions, topic ids, and the two forbidden-language
lists — and for nothing else. A second copy of those would drift, and a Bát Tự reading that used a
dimension Tử Vi had never heard of could not be cross-checked against it later.

### The two gates: Dụng Thần and 格局

**Neither exists in this engine, and neither is guessed.** The audit is code, not a note:
`bazi_states.engine_audit()` reports `dungThan: False` and `classicalStructure: False`, and
`bazi_interpretation._assert_registry()` **refuses to import** a registry containing a rule that
reads either. So the gate cannot rot into a comment that someone later works around.

`dung_than_audit()` answers §10's four questions in its payload — does the engine calculate it (no),
by which method (none: no strength balancing, no 调候, no 格局 selection), are incompatible methods
mixed (no, there is nothing to mix — worth stating, because two half-methods averaged into a
confident answer is the failure that question guards against), is there a deterministic canonical
implementation (no) — and returns `DUNG_THAN_NOT_READY`. **The rest of the reading does not depend
on it**, so the gate costs a reader nothing else, and the note is shown rather than the section
silently omitted: a reader who has heard of dụng thần should find out *here* that this reading does
not conclude one.

For structure, `structure_state()` reports **cấu trúc nổi bật** — which thập thần groups are
prominent — stamped `BAZI_STRUCTURE_NOT_CLASSICAL` and `isClassicalStructure: False` in its own
payload, so a downstream layer cannot quietly promote it into a cách cục.

### Prominence is derived from the gates, never from a count

§13 permits `PROMINENT / PRESENT / WEAKLY_EXPRESSED / ABSENT_OR_MINIMAL` **only if deterministically
derivable**, so the derivation uses no number that is not already a published gate result:

* occurrence 0 → `ABSENT_OR_MINIMAL` (the strength ruleset's `ABSENT`/khuyết, which it is emphatic is
  not a soft form of weak);
* `STRONG`, or `LEANING_STRONG` **that is also thấu can** → `PROMINENT`;
* `LEANING_STRONG` without thấu can, or `LEANING_WEAK` **with** it → `PRESENT`;
* everything else → `WEAKLY_EXPRESSED`.

Thấu can is load-bearing in that rule: it is the difference between a force visible in the chart's
stems and one that only exists inside the branches, and a reading that leads on the second is an
assertion the reader cannot check against the chart on screen. **The occurrence count never decides
a state** — it travels beside it as evidence, exactly as `strength.RULESET_SOURCE["notCounted"]`
requires.

### The registry: 44 rules, and no holes

| Family | Count | Fires on |
| ------ | ----- | -------- |
| `BAZI_DAY_MASTER_STRENGTH` | 4 | the locked verdict — STRONG / LEANING_STRONG / LEANING_WEAK / WEAK |
| `BAZI_TEN_GOD_GROUP` | 20 | five groups × four prominence states |
| `BAZI_DAY_MASTER` | 10 | one per nhật can |
| `BAZI_TEN_GOD_EXACT` | 10 | one per exact thập thần **visible in a thiên can** |

Every rule carries `rule_id`, `rule_version`, `scope`, `input_fact_types`, `input_conditions` (the
technical state **as data a test can evaluate**), `dimensions`, `trang_thai_vi`, `luan_giai_vi`,
`positive_expression_vi`, `risk_expression_vi`, `conditions_vi` and `user_summary_vi`. The
constructor refuses a rule missing either half of the balance, carrying a dimension outside the
closed vocabulary, or containing a forbidden absolute or subject — at construction, so an
overclaiming rule cannot exist in the registry even transiently.

`_assert_registry()` runs at import and refuses a **hole**: a day master, a strength verdict or a
group/prominence pair with no rule produces a chart that reads as though that part of it did not
exist, and the missing one is by definition the case nobody looked at.

**Four ordering decisions, each of which was wrong first.**

1. **The strength verdict leads** (`SCOPE_READING_ORDER`). The same Thực Thương means one thing to a
   day master that can carry it and another to one that cannot.
2. **The day master's own nature is third**, not first. §6 calls it the baseline, not the reading;
   leading on it is exactly how every Ất Mộc chart ends up with the same paragraph.
3. **Firings inside the group family are ordered by `salience`, not by `rule_id`.** Ordering by rule
   id orders by the alphabet: every chart fires exactly one rule per group, `BPR_GROUP_OFFICER_…`
   sorts first, and the second theme therefore came from Quan Sát on nearly every chart whether or
   not Quan Sát was doing anything. Salience is `-prominence rank` then the fixed group order, so it
   is a fact about the chart and still identical on two runs.
4. **The primary theme comes from the loudest group, the secondary from the strength verdict.** The
   thesis says *"lá Bát Tự của bạn nói nhiều nhất về X và Y"*, so X has to be what this chart says
   most. Measured over the twelve-chart set: first two dimensions of the ordered list gave **2**
   distinct theme pairs, second-from-a-different-family gave **4**, and this gives **6** with 5/12
   distinct personality theses.

### Topic synthesis is subtraction

Ten rules fire on a typical chart and every one is true. A reading that prints all ten is the
registry with the ids removed. `BaziTopicInterpretation` carries §22's field names exactly —
`topic_id`, `primary_theme`, `secondary_theme_optional`, `input_interpretation_claim_ids`, `thesis`,
`explanation`, `strengths`, `challenges`, `practical_expression`, `summary` — and the lead firing
supplies the *meaning* while every other firing supplies only expressions. That asymmetry is the
whole of thesis-first.

**A topic with no rules behind it is absent, never padded.** A paragraph of general advice is worse
than a missing card, because the reader cannot tell the two apart.

### Three levels, and what may not lead

`POST /fate_reader/api/bazi-reading` takes `{chart}` and returns `overview` (Level 1), `topics`
(Level 2) and `states` (Level 3). §5 is explicit about what Level 1 may **not** lead with —
`Đắc lệnh ×`, `Thấu can ✓`, `score = 4` — and `check_fate_reader_bazi.py` asserts both halves: those
terms are absent from Level 1 **and** present at Level 3. Hiding the machinery is not deleting it.

The reading is a pure function of the chart, so there is no `readingId` to keep in step and two calls
return the same bytes. A chart whose locked Bát Tự facts are unreadable answers **422**, never 500 —
the capability disables only itself.

### The LLM is not on this path at all

§38 says the model may phrase an approved meaning and may not invent one. The cheapest possible
enforcement is that none of the three modules imports `llm`, so there is no call site to audit, and
the check proves the behavioural claim rather than the structural one: **the reading is byte-identical
with the model disabled**, because nothing ever asked it anything.

### Verification — `python webapp\tools\check_fate_reader_bazi.py`

Nine groups, no server, no browser, no database. The distinctiveness gate is the one worth naming:
twelve diverse births across five decades, both genders and every season, of which four pairs share
a nhật can. §34's block condition is *"if every Ất Mộc chart gets essentially the same reading:
QUALITY_BLOCKED"*, so that is asserted directly — charts sharing a nhật chủ must read differently —
alongside 8 distinct day masters, 3 distinct strength verdicts, 8/12 distinct overview readings and
12/12 distinct signatures.

`check_fate_reader.py` was re-run unchanged: **no Tử Vi drift.** The check also asserts it
structurally — the two registries are disjoint, no `BPR_` id is in the Tử Vi registry, no `PR_` id is
in the Bát Tự one, `product_interpretation.py` does not import the Bát Tự layer (the dependency is
one-way, so building a Bát Tự reading cannot change a Tử Vi one), and both locked engines still pass
their own verifiers.

### What V1 deliberately does not ship

Named rather than left as an absence someone has to notice:

* **The card UI** (§23–§25). The payload is shaped for three levels and the endpoint serves it; the
  cards are not yet rendered in `fate_reader_user.js`, so a reader still reaches this through the
  API rather than through the page.
* **Bát Tự luck-pillar and annual interpretation** (§26–§27). The pillars are computed and the
  reading does not interpret them yet. The invariant that the two clocks stay independent is
  untouched.
* **Tử Vi × Bát Tự cross-check** (§29–§32). It is explicitly last in the brief, and it needs both
  independent readings to exist first — which, as of this phase, they now do.
* **Ten-god interaction synthesis** (§14). The five groups are interpreted; pairs such as Ấn + Tỷ are
  not, because a synthesis rule needs its exact technical conditions defined and those are not.

## Bát Tự Interpretation V1.1 — the reading becomes reachable, and gains time

The phase above gave Bát Tự a real product interpretation: technical states, a rule registry, topic
synthesis, and `POST /api/bazi-reading` to serve it. Three things were missing, and each of them
fails **silently** — which is why they are grouped here rather than left as polish.

### 1. Nothing called the route (§23/§24)

`/api/bazi-reading` returned a complete Bát Tự reading and **no page requested it**. A reader opening
their reading still met the old door — *"Hệ Bát Tự được xem song song với Tử Vi"* — and the reading
built for them was reachable only by someone holding an HTTP client. From the reader's side, an
interpretation nobody can navigate to is indistinguishable from one that was never written, and no
check in the suite could tell those two states apart.

`bazi_reading.py` closes it as a **projection, not a second interpretation**. It takes what
`bazi_synthesis` already decided and lays it out as eleven cards — overview, eight topics, the two
periods below — using `cards.collapse()` and `cards.deep()`, the very functions the Tử Vi topic
cards use (§24 — *do not invent a second UX paradigm*).

The cards join the feed **server-side**: `reading.sections` gains `{"id": "bazi", …}` and the cards
go into `extra_cards`. The client needed **no** change for this, because `renderFeedSection` looks
every card up by id and `renderNav` builds its links from the sections. A new section is data.

**Level 3 goes through the existing fetch.** Each card's basis is moved into
`reading.evidence[<card id>]` — which never ships — and the card keeps a stub the client turns into
one `/api/user-reading/evidence` call. Shipping it inline is smaller on the wire and still wrong: a
panel that is merely *hidden* costs first paint and has to be scrolled past in a screen reader.
It carries the four pillars with tàng can, every gate with its evidence sentence, the ten-god groups,
the element distribution and the ruleset versions — and **no rule ids or state ids**, because level 3
is technical, not internal.

**Two presentation defects the checks caught, both about repetition:**

- *Cross-card repetition.* The synthesis correctly leads several topics with the same
  day-master-strength paragraph — that rule really does feed every topic. As a **feed** it read as
  one card printed five times, which is §33's generic output, and a reader who scrolls past five
  identical openings stops reading the sixth. `_prefer_new()` prefers the sentences a card does not
  share with the cards above it. Nothing is rewritten and level 2 still renders the full approved
  reading; only the collapsed face is selected differently.
- *The comparison has to be per sentence.* The first version compared whole blocks and found no
  duplicates at all while the reader saw nothing but duplicates — a block is a whole paragraph, and
  the collapsed face renders its first sentence or two. Splitting with the same splitter `cards` uses
  took the feed from 3 shared openings to **11 distinct of 11**.

**The Dụng Thần note is split by the existing classifier.** Its approved text mixes two registers:
two sentences addressed to the reader and one addressed to an engineer (*"Engine hiện chưa có một
phương pháp tất định cho phần đó"*). Check 42 of the user-reading suite flagged the third as
methodology in levels 1–2, and it was right. Rather than rewording approved text or suppressing the
gate, the note is split by `user_copy.is_user_facing`: reader sentences on the card, the whole note
including the methodology at level 3. §10's gate stays visible; §17's lint stays satisfied.

### 2. There was no reading of time (§26–§28)

No luck-pillar and no annual path existed at all. `bazi_periods.py` adds both over one
`PeriodState`, because §26 asks four questions of a decade and §27 asks the same four of a year —
a separate annual path would be a second place for the same doctrine to drift.

**§28 is absolute: the Bát Tự clock is Bát Tự's own.** The reference fixture's pillar starts at age
**30.37** — not a round number, not a Tử Vi đại vận boundary — and this module never imports
`decade.py` or reads a Tử Vi period. What makes a period reading belong to *this* chart is
`_natal_note()`: the same Mậu Thân pillar emphasises Tài for everybody alive, and what differs is
whether Tài was already carrying the chart, already thin, or absent from it.

A period **emphasises**; it does not **cause**. Every emitted reading carries that limitation rather
than stating it once in a footnote.

### 3. The cross-check was still comparing the old stub (§29–§32)

`product_crosscheck.py` still read its five ten-god-group readings, so it answered
`NO_CLEAR_SIGNAL` almost everywhere while a full second opinion sat unused. Its own docstring
explained why it was small — *"inventing it here to make the cross-check look better would be
manufacturing the second opinion the cross-check exists to obtain"* — and that is no longer true, so
`bazi_dimensions_for_topic()` reads the real policy and keeps the stub as the fallback for a chart
whose states cannot be built. A cross-check that raised would take the Tử Vi reading down with it.

**`REINFORCE_THRESHOLD = 4` is the load-bearing number, and it is empirical.** Both sides declare
dimensions from one closed vocabulary, and the full policy declares up to **twelve** for a topic
against Tử Vi's several — so "do they overlap at all?" is close to arithmetically guaranteed to be
yes. Measured at a threshold of one, `REINFORCES` took **nine of ten topics** on the reference chart:
a verdict that fires everywhere carries no information, and §30 says *do not force agreement*. At
four, a six-chart sweep gives `COMPLEMENTS 17 / REINFORCES 15 / DIFFERS 15 / NO_CLEAR_SIGNAL 13`.

Check 25 of the new suite pins that as a rule rather than a measurement: **no single verdict may
take more than half of all cross-checks over the sweep.** `CONTRASTING_DIMENSIONS` is kept short for
the same reason.

§32's placeholder is gone from the product surface. `BAZI_COMPACT_NOTE` and the section lede no
longer say *"Bát Tự được xem song song"*; they point at the reading that now exists. The
`NO_DIRECT_CORRESPONDENCE` status sentence is deliberately **left alone** — it says the two systems
are not merged into one conclusion, which is a different claim and still true.

### Verification

```powershell
python webapp\tools\check_fate_reader_bazi_reading.py
```

33 checks, **33/33**. It deliberately does not repeat `check_fate_reader_bazi.py`: that file already
proves the interpretation is sound, and this one checks only what shipping it *without a surface*
left open — reachability, disclosure levels, the periods, the cross-check distribution, §39 safety
over the new surface, and §40 zero Tử Vi drift. `check_fate_reader_user_reading.py` (64/64),
`check_fate_reader_bazi.py` and `check_fate_reader.py` were re-run and are green.

`_bazi_access()` degrades rather than raises, and check 32 exercises that path with an unreadable
chart: an optional section may not take a working report down with it.
## Bát Tự interactions, and the two questions six charts cannot answer

The Bát Tự section shipped reachable, with eleven cards, both periods and a cross-check that
compares the real policy. Three things the brief asks for were still missing, and they divide neatly
into one piece of product and two pieces of evidence.

### §9 — five approved ten-god interactions (`bazi_interactions.py`)

The section had five *group* readings — what Tỷ Kiếp being loud means, what Tài being loud means —
and no reading of what it means when **two** of them are loud together. §9 asks for a small set of
those, and opens with the sentence that makes them hard:

> Do NOT implement interaction just because two groups both exist.

Almost every chart has two groups present. An interaction registry built on co-presence fires on
nearly every chart, says something true and unspecific about all of them, and is a horoscope. So
each of the five rules — Thực/Thương → Tài, Quan/Sát + Ấn, Tài + Quan/Sát, Tỷ/Kiếp + Tài, Ấn +
Tỷ/Kiếp — carries an explicit condition: **both** groups must reach `PRESENT` or better under the
locked `BAZI_STRENGTH_CANONICAL_v1.0` ruleset. Nothing is inferred from element counts and no model
is asked. On the reference chart three of five fire; over 600 charts, 25 charts license none at all,
which is the answer a chart with one loud group should get.

Each rule ships **three** phrasings, chosen by which side is louder (`BALANCED` / `LEFT_LEADS` /
`RIGHT_LEADS`). That adds no doctrine — relative prominence is already computed by the locked
ruleset — and it stops every chart that fires a rule from receiving the identical paragraph.

Each also declares its **limitations**, which render under `Giới hạn của phần này` rather than
sitting in the record unread: *"Đây là quan hệ giữa hai nhóm thập thần trong lá số gốc, không phải
một kết luận về mức thu nhập"*. §10 is unchanged: these are `BAZI_PRODUCT_INTERACTION`, and
`BAZI_STRUCTURE_NOT_CLASSICAL` still stands.

**The interaction leads the topic card's body, before the synthesis explanation** — and that
ordering is the card's distinctiveness rather than a preference. `explanation` opens with the
day-master strength rule on *every* topic, because strength is the lead of the whole reading and the
engine is frozen (§1). A card led by the explanation therefore hands Tính cách, Sự nghiệp and Tài
chính the same opening two sentences. The interaction is selected per topic — by which of the fired
rules overlaps most with what that topic led with, ties broken by rule id — so putting it first is
what makes the topic cards read differently while still quoting only approved text. Measured over
twelve charts, career distinctiveness moved from 10/12 to 11/12 and finance from 7/12 to 8/12.

### §34 and §38 — `tools/check_fate_reader_bazi_sweep.py`

`check_fate_reader_bazi_reading.py` proves the section is *correct* on a handful of charts, which is
the right shape of test and cannot answer two questions that only volume can.

**Are the readings actually different?** A card that renders beautifully and says the same thing to
everyone passes every structural check ever written and is worthless — §34 calls that
`QUALITY_BLOCKED`. Twelve diverse charts (7 nhật chủ, 3 strength verdicts, 6 distinct lead
structures), five comparison surfaces:

| Surface | Distinct of 12 |
| ------- | -------------- |
| overview | 10 |
| personality | 10 |
| career | 11 |
| finance | 8 |
| current luck pillar | 12 |

**Does it build for everyone?** 600 charts across eighty years of births, both genders, every hour:
**600/600** build, the luck pillar card resolves on 600, the year card on 600, and the cross-check
answers `NO_CLEAR_SIGNAL` 1585 times without ever raising — which is the point, since one side
having no signal is the *common* case on a random chart rather than an edge one.

Finance is the weakest surface at 8/12 and the cause is named rather than hidden: the frozen V1
finance rules are coarser than the other topics', and §1 forbids changing them here.

### §39 — `tools/fate_reader_bazi_screenshots.py`

Eleven images, eight mobile and three desktop, plus two measurements a server-side check cannot
make. The first is §5: the model can be guaranteed free of `Đắc lệnh` and a template can still
hardcode it, so the collapsed surface is re-scanned **in the browser**. The second is that the Bát
Tự cards are actually in the DOM under their own heading — a card the server builds and the client
never places passes every payload assertion and is invisible to the reader, which is precisely the
failure the Bát Tự card work exists to repair and therefore deserves a test only pixels can satisfy.

That test earned its keep immediately, though not the way it was meant to: it failed against a
server process left running from an earlier build, which was serving a payload with no Bát Tự
section at all. A payload assertion against the same stale process would have failed identically —
but the screenshot run is the one that makes "the reader sees nothing" the literal failure message.

---

## Reading Structure V2 — the life-axis reading, loaded lazily (`reading_v2.py`)

**Flag: `FATE_READER_READING_STRUCTURE_V2`, default OFF in code. It is the visual cutover switch:
with it on, the reading a reader is actually served at `/fate_reader/` is V2** — see
[Which page the flag serves](#which-page-the-flag-serves-the-cutover) below. It shipped dark, was
reviewed, and is now **ON in production**.

V1 reads a chart as fourteen topics and sends all of them, whole. V2 reads the same chart as **five
life axes** and sends only what is on screen before the reader taps anything. Two changes, and they
are deliberately independent of each other and of everything above:

| | V1 (`user_reading.py`) | V2 (`reading_v2.py`) |
| - | - | - |
| Unit of interpretation | topic (14 cards) | **life axis** (5), each integrating several palaces |
| Modifiers (Tuần/Triệt, độ sáng, Tứ Hóa, VCD…) | inputs to a topic reading | inputs to **one axis thesis**; never their own essay |
| First payload | every card's level-2 body | **collapsed faces only** |
| Detail | shipped, then hidden | one request per node, snapshot-bound |
| Đại vận on arrival | all twelve, expanded down the page | **the current one**; the rest are one tap from the timeline |
| Measured first payload (reference chart) | 248,355 bytes | **24,349 bytes — 90.2% smaller** |

### It is a composition, not a pipeline

Every substantive sentence comes from where V1 takes it: an approved product rule through
`product_synthesis`, an approved claim through `composition.build_report`, or the Bát Tự reading.
The V2 reading binds the **same `semanticSnapshotId`, `provenanceHash` and `reportBuildId`** as the
audit document and as V1 — `check_fate_reader_reading_v2.py` checks 4–7 — and building it leaves the
engine's canonical components bit-identical (checks 8–11). Concretely: V1 and V2 of the same chart
contain the same astrology, arranged differently and delivered differently.

The only thing V2 owns that V1 does not is **which factors are read together**, and that is data:
`product_synthesis.AXIS_FRAMES`.

### The 1.4.1 configuration check — ten-step, evidence-first and still source-locked

The 1.4 overview node includes a separate `1.4.1` block for the requested **Tử Phủ Vũ Tướng Liêm**
formulation. `reading_v2._configuration_analysis()` now follows the ten-check reference sequence:
(1) verify the five resident chính tinh are actually on the Mệnh–Tài–Quan trine and show their exact
placements, (2) compare star, palace, Cục and Bản Mệnh ngũ hành, (3) compare Âm/Dương of the birth
year, gender and three core branches, (4) inspect Nhật Nguyệt and any Hóa Lộc link, (5) read the
Thái Tuế ring across the trine, (6) read the Lộc Tồn/Bác Sĩ ring, (7) read the Trường Sinh ring,
(8) localise Sát tinh, Hóa Kỵ, Thiên Hình, Không/Kiếp and the listed pressure markers, (9) check
whether Tuần/Triệt directly covers the core trine, and (10) list supporting stars, useful paired
stars and the natal four transformations. A separate conclusion joins those observations into a
structural statement, while `qualified` remains false: no named-rank or life-outcome verdict is
invented without an approved qualification rule for this five-star formulation.

The block is assembled only from the chart's computed placements, `foundation.py`'s canonical
relations, `star_traits.py`'s catalogue and the three published ring tables. It is attached to
`overview:patterns`, rendered by `fate_reader_v2.js` after the 1.4 synthesis and before placement
evidence, and included by `_node_rows()` in `user_pdf.py`, so page and PDF preserve the same 1.4.1
order. It is not part of Khối 0 and appears only when the reader opens card 1.4 under the lazy-node
contract. The acceptance suite locks the ten labels, the fixture's complete Tý–Thìn–Thân trine and
the presence of all requested intersections.

### The axis and palace synthesis — additive to the approved policy

`product_synthesis.py` gained three things and changed nothing:

- `synthesize_axis(chart, axis_id)` — the union of the axis's topics *and* its palaces, deduplicated
  by `(rule_id, palace)`, integrated by the same mechanism `synthesize_topic` already used. Strengths,
  challenges and conditions stay a verbatim union; `core_theme` still comes from the dimensions the
  chart's own firings declared, through the same two closed vocabularies. There is nothing here for a
  new idea to hide in, which is what makes "integrated" safe rather than creative.
- `synthesize_palace(chart, palace)` — one palace, one thesis. Modifiers are **named** ("Đã tính cả:
  …") and never explained; the explanation is methodology and lives at level 3.
- `OPPOSED_DIMENSIONS` — the brief asks for *mâu thuẫn nội tại*, and the only honest way to produce
  one is to report a tension when the chart declared **both halves** of an opposed pair, and never
  write one for a chart that declared one.

**An axis is led by its own palaces.** Scope priority alone opened the career axis on Huynh Đệ — a
real, approved firing that reaches it through the SOCIAL topic — and a sentence about siblings is not
an answer to "how do you work?". `_lead_key` ranks an off-axis palace last and orders the rest by the
brief's own palace order.

### An axis reads in its own vocabulary — `domain_projection.py`

A technical factor does **not** carry identical user-facing meaning into every topic, and until this
module existed the engine had nowhere to say so. 2.5 SỨC KHOẺ & ÁP LỰC rendered, under a health
heading:

> Khả năng tích lũy và giữ của trong lĩnh vực này thường tốt.
> Đặt ra nguyên tắc riêng cho việc dùng và giữ nguồn lực, rồi theo nguyên tắc đó.
> Tận dụng nền ổn định để làm việc dài, nhưng đừng để ổn định thành đứng yên.

Every one of those is an approved sentence, correctly derived and fully traceable. None of them
answers a question about health — "giữ của" is *keeping wealth*. It is not a wording mistake, so it
is not fixed by rewording.

**Where it came from.** Four rule families — Tràng Sinh, Tứ Hóa, Tuần/Triệt, vô chính diệu — declare
`topic_ids = ()`, because a stage describes the palace it landed on and the topic comes from that
palace. Their sentences are therefore written in a *placeholder voice*, "…trong lĩnh vực này". Mộ at
**Tài Bạch** is a statement about money; the identical rule at **Tật Ách** was rendering the identical
sentence. Alongside it, `DIMENSION_PRACTICE` was keyed by dimension alone, so `DIM_RESOURCE` said the
same thing in all five domains.

**The rule the module adds**, and the reason it is a rule and not a filter:

> A firing whose rule declares no topic is domain-agnostic. Its expressions may not be rendered into
> an axis **raw** — they are projected into that axis's domain first, and where no projection is
> licensed they are **withheld** rather than shown.

Reaching *any* axis is now a licensed step, so a finance expression cannot arrive at a health card by
accident. Three tiers, cheapest first:

| Tier | Mechanism | Covers |
| ---- | --------- | ------ |
| 1 | `DOMAIN_NOUN` — the placeholder voice is replaced by the axis's own noun | most of it: "phần yếu trong lĩnh vực này" → "phần yếu trong việc giữ sức" |
| 2 | `PROJECTION` — per-axis renderings for sentences whose *verb and object* are domain-bound, or `None` to withhold | "tích lũy và giữ của" → "dồn và giữ lại năng lượng"; "khả năng dẫn dắt" → withheld in HEALTH |
| 3 | `leaks()` — a per-axis vocabulary audit | **must find nothing.** Defence in depth only |

Tier 1 comes first because of §14 of the brief: a meaning that genuinely spans domains must be
**translated, not removed**, and *the noun is what translates it* — retention has a different object
in each domain (capital, position, attachment, energy). Withholding is a real answer and always a
*decision*: "có sức ảnh hưởng và khả năng dẫn dắt phần việc này" has no licensed health meaning, and
inventing one would be the free projection §19 forbids.

Three properties are load-bearing, and each is checked rather than asserted:

- **`PROJECTION` is keyed by the verbatim source sentence**, and `selftest()` proves every key still
  exists in the live corpus. Without that, a rule reworded upstream would silently orphan its
  projection and fall back to Tier 1 — which for "giữ của" means the original defect returns with
  nothing failing.
- **The leak filter must be idle.** `check_fate_reader_domain_projection.py` asserts the projection
  alone does the work; a build where the filter is load-bearing is one un-projected rule away from
  the bug.
- **Nothing is withheld by accident.** Withholding everything would score perfectly on every other
  check and destroy the product, so an undeclared withhold is a failure.

A rule that *did* declare a topic wrote its sentence for that topic and is still rendered **verbatim**
— §15's "synthesis may combine and may not invent" is exactly as strict as it was.

**Where it is applied.** `synthesize_axis`, `synthesize_topic` and `synthesize_palace` project by the
axis; `deep_interpretation.py` projects by **the palace each firing landed on**, which is what makes
it correct in the chart-wide nodes too — those mix palaces, so the *section* has no single domain but
every sentence in it does. Fixing only the axis would have left the leak one tap away, on the Tật Ách
drill-down.

Each `AxisInterpretation` carries `projections`: a tuple of `DomainInterpretationProjection` records
(`source_interpretation`, `target_domain`, `relevant_dimensions`, `excluded_dimensions`,
`translated_expression`, `supporting_claim_ids`, `projection_rule_id`), serialised into the payload,
because §19 requires the translation be as traceable as the interpretation it translates.

**Two smaller repairs came with it.**

- `is_methodology` gained `METHODOLOGY_EXTRA`. Its list looked for a sentence introducing the
  *section*; it did not catch an instruction to the *reader* wearing a risk's clothes. "Cần đọc kỹ
  cung xung chiếu và sao mượn thì mới thấy rõ nội dung" sat in **CẦN LƯU Ý** on the health card — a
  slot promising something to watch out for in your life, delivering a note on how to read a chart.
- `_lower_first` now leaves a **proper noun** alone. A health sentence may open on the palace it is
  about, and `Tật Ách vô chính diệu` lower-cased after a colon is a typo rather than a fragment. Two
  capitalised words in a row is what a palace name looks like, and no approved sentence starts with
  two ordinary ones.

`practical_expression` is capped at **2** on the health axis rather than 4: §9 of the brief is
explicit that a health card must not become productivity advice, and the shared practice lines were
productivity advice almost throughout — "đặt nhịp nghỉ vào lịch trước khi cần đến nó" is the one it
quoted back.

### The hierarchy, and what each part is for

```
KHỐI 0   0.1 dữ liệu sinh + độ tin cậy · 0.2 Mệnh/Thân/Cục/âm dương · 0.3 bảng 12 cung
PHẦN 1   1.1 chân dung · 1.2 cơ chế · 1.3 môi trường · 1.4 cấu trúc · 1.5 nhịp · 1.6 hai mặt
PHẦN 2   2.1 con người & nội tâm · 2.2 sự nghiệp & xã hội · 2.3 tài chính & tài sản
         2.4 tình cảm & gia đình · 2.5 sức khỏe & áp lực
PHẦN 3   3.0 dòng thời gian · 3.1 đại vận (3.1.1…3.1.n, n = periods.READING_DECADE_LIMIT) · 3.2 lưu niên · 3.3 lưu nguyệt
         ↑ on arrival Phần 3 carries 3.0, the **current** đại vận and 3.2 only — see the reset below
           every đại vận is read; the non-current ones are nodes, one tap from their tick
```

Each axis card opens onto: the deep reading → the palaces that carry parts of it → the Bát Tự
dive → the technical basis. Every one of those is a separate request.

**Part 1's cards must not repeat each other.** 1.1 and 1.2 read the same axis and came out
byte-identical on headline, short reading, strength and watch-out — the same failure the *identity vs
personality* work fixed in V1. A card's collapsed face now avoids sentences an earlier Part 1 card
already used; the deep readings are untouched, and a card left with less renders shorter rather than
repeating.

### Lazy loading, and the invariant that makes it safe

The overview carries level 1 and nothing else — checked by walking the payload for level-2 keys
(check 39), not by inspecting the fields anyone remembers. Everything else is a **node**:

| Node | What it is |
| ---- | ---------- |
| `overview:<key>` | a Phần 1 card's deep reading |
| `axis:<AXIS>` | the axis thesis, its tensions, its palace list and its Bát Tự block |
| `palace:<Tên cung>` | one palace, one thesis |
| `bazi:<AXIS>` | the independent Bát Tự reading for that axis, then the comparison |
| `period:<n>` / `year:<yyyy>` | one đại vận / the viewing year |
| `period-card:<n>` | the **collapsed face** of a đại vận nobody has selected yet (§12) |
| `luu-nguyet:<yyyy>` | the honest empty slot (below) |

`POST /fate_reader/api/user-reading/v2/section` takes `{chart, nodeId, readingId, year?}` and
**checks `readingId`**: a mismatch is `409`, never an answer from a freshly built reading. An overview
from snapshot A beside a detail from snapshot B is invisible to a reader and to any test that only
reads status codes, which is exactly why it is refused rather than reconciled. Unknown node is `404`;
the overview publishes `lazy.nodeIds` so a client never guesses one.

### Lưu nguyệt is not ready, and says so

There is **no deterministic monthly layer in the engine** — searched for, not assumed. 3.3 therefore
publishes `LUU_NGUYET_NOT_READY` and a disabled slot, and check 38 asserts no month-shaped sentence
appears anywhere in levels 1–2. Fabricating monthly astrology to fill a heading is the one failure
this section is written to make impossible.

### No prose is written in the presentation layer, and that is now a property

Interpretation comes from approved rules. But a few **structural** sentences are genuinely V2's —
how many đại vận this chart has, which one the reader is in, what a birth hour determines — so they
are declared as templates (`STRUCTURAL_SENTENCES`) rather than formatted inline. Check 48 asserts the
complement: every collapsed sentence is approved text **or** one of those templates. Add a sentence
to the module without declaring it and the check fails. Check 59 does the same over the lazily-loaded
detail, where invented prose would be least visible — most readers never open most nodes.

### 1.4 explains each structure it lists — `structure_gloss.py`

1.4 listed its structures and said nothing about any of them:

```
Kình Dương – Đà La tạo thế giáp tại cung Thiên Di (Ngọ)
Thiên Khôi – Thiên Việt tạo thế giáp tại cung Phu Thê (Tuất)
Kình Dương – Đà La giáp địa chi Ngọ
```

Every line is an approved claim and every line is unreadable to the person the reading is for: it
names two stars, a geometry word and a place, then relies on the reader already knowing what *giáp*
describes and what Thiên Di covers. A reader who knows both did not need the section. So each
structure now carries **one** sentence saying what its shape means, and the section reads:

```
Kình Dương – Đà La tạo thế giáp tại cung Thiên Di (Ngọ). Hai sao đứng ở hai cung liền kề hai bên
và kẹp cung Thiên Di vào giữa, tức phần lá số nói về môi trường bên ngoài và cách bạn ở giữa nó.
```

**What the sentence may contain is the whole design.** It explains the *geometry* — what giáp,
đồng cung or vô chính diệu actually describes — and the *place*, taken verbatim from
`product_synthesis.PALACE_FRAME`, the product's existing purpose copy, so there is no second answer
to "what is Thiên Di". It never says a structure is good, bad, strong, weak or fortunate and never
attaches a meaning to a star: those are doctrinal claims needing a named rule and a source, and this
ruleset has neither — which is exactly what 1.4's own `Nói gọn` already tells the reader
(*"Đây là mô tả cấu trúc có mặt, không phải xếp hạng hơn kém."*).

It is keyed on the **claim kind** and on the palace **named in the claim**, never on the chart, so
two charts with the same geometry get the same sentence and there is nothing here that can grow into
a per-chart reading. A kind with no sentence gets **no gloss**, and renders as the bare clause it
always did.

Two details are load-bearing and were each found the expensive way:

* **It reads the humanised clause, not the raw `text_vi`.** The raw form carries a branch *code* on a
  palace-level claim (`… (NGO)`) and a branch *name* on a branch-level one (`… địa chi Ngọ`), so a
  gloss reading the raw text cannot tell that those are the same place. Humanised, both say `Ngọ` —
  which is also what the reader sees.
* **The joined paragraph lives in the read model.** `patternOverview.entries[].line` is the exact
  string the page renders, composed once in `user_reading` rather than in each consumer. That keeps
  the payload, the page and the PDF from joining the two halves differently, and it is what lets
  checks 48/59 still assert that `reading_v2` composed nothing: the sentence is V1 text that V2
  selected, exactly like every other line in a node body.

`items` (the bare clauses) still ships and is still what the collapsed face shows — §26 gives that
face a word budget, and a glance wants the shortest honest form. The explained list is the opened
body, which is where a reader asks what the words mean.

One consequence worth naming: the engine approves both the palace-keyed flank and the branch-keyed
one underneath it, so the same pair of stars appears twice. Shown without explanation that reads as
the section repeating itself; the branch-keyed entry therefore says so —
*"Vẫn là thế kẹp ở trên, nói theo địa chi Ngọ thay vì theo tên cung Thiên Di."* — which is the
difference between a list with six things on it and a list with three.

### The layout reset — one idea, one home, and a Part 3 that is a timeline

The structure above got the *hierarchy* right and still read as a continuous report, because three
things it did not control were doing the damage. All three are fixed here, and each is now a number
`fate_reader_reading_v2_layout_audit.py` computes rather than an adjective in a review.

**1. Part 3 was expanding every đại vận.** The overview shipped all twelve collapsed period cards, so
a reader who wanted to know about *now* scrolled past eleven decades to reach it — 24 cards on
arrival, of which 13 were about time. Part 3 is now **timeline-first**: the arrival payload carries
3.0, the current đại vận and 3.2, and nothing else. Every other decade is a `period-card:<n>` node
one tap from its tick, and its reading is a second tap after that. Measured in the browser: **1**
period card on arrival (was 12), **1** request to select another, and selecting a second one
**replaces** the first rather than stacking it.

**2. The same interpretation had several homes.** `CONTENT_OWNERSHIP` now declares which section owns
each block, and the collapsed faces are deduplicated in **ownership order rather than render order** —
Part 2 → Part 3 → Part 1. That inversion is the fix: Part 1 renders first but reads *across* the
chart, so left to render order it claimed each axis's thesis and Part 2 repeated it a screen later.
Three re-homings followed from it, and each removed a real duplicate:

| Was | Now | Because |
| --- | --- | --- |
| 1.1 led on the self axis's thesis | leads on the Mệnh/Thân/Phúc Đức portrait blocks | §3 puts the axis thesis at 2.1.1; the portrait is what 1.1 owns |
| 1.2 led on the personality/inner *core themes* | leads on their **practical expression** | the core themes are the same claim as 2.1's, in different words |
| 1.6 rendered the cross-axis strength/watch-out roll-up on its face | renders the **tensions**; the roll-up stays in its deep body | every bullet was already on the axis card that owns it |

Sentence-identical dedup was not enough and this is the reason the count used to read zero while the
duplication was plainly visible: *"Về con người bạn, lá số của bạn nói nhiều nhất về cách dùng nguồn
lực và độ ổn định."* and *"Về con người **và nội tâm** bạn, lá số của bạn nói nhiều nhất về cách dùng
nguồn lực và độ ổn định."* are different strings and the same statement. `_near` therefore matches at
a similarity ratio of `NEAR_RATIO` (0.90), and claims carry the section that made them so a section is
never stripped of its own content by its own earlier claim.

**A đại vận nobody is living in has no approved reading of its own.** V1 fills those cards with one
generic blurb — "Bối cảnh của mười năm này trên lá số." — the identical sentence on all twelve, which
is a section description standing where a conclusion belongs. The only chart-specific thing available
is the natal meaning of the palace the decade runs on, and that already has a home on the life axis
that owns the palace. So the card **frames and points**: `TPL_PERIOD_THEME` names the decade and its
palace, `TPL_PERIOD_OWNER` names the section the reading lives in. Both are declared structural
sentences, so check 48 still holds and the metric cannot be gamed by wrapping a conclusion in a
template — only the template's own fixed words match.

Neither pointer carries a section *number*, and that is not cosmetic: `cards.collapse` selects by
sentence and its splitter reads the dot in "mục 2.1 Con người" as a full stop, so a numbered pointer
rendered on the card as "…được luận ở mục 2." followed by a stray "1 Con người và nội tâm.".

**3. Two things existed and were never rendered.** Bát Tự was reachable only from inside a life axis,
and `method` was composed into every payload and shown nowhere. §9A's directory (`baziExplore`) now
lists all five axes and links **the very same `bazi:<AXIS>` nodes** — a second route, never a second
copy — and §18's *Phương pháp & nguồn* opens as a sheet from one control at the foot of the reading.
Not in the header: the platform sign-in pill is `position: fixed` in the top-right of every app
(`.auth-fixed`) and covers that whole strip, so a control placed there is visible and not clickable
for a signed-out reader. Playwright found that in seconds; nobody would have found it by reading CSS.

**The numbering collided past seven đại vận, and Part 3 is now one level deeper.** The brief numbered
periods "3.1…3.n" and *also* fixed 3.8 = lưu niên and 3.9 = lưu nguyệt, which cannot both hold for a
chart with twelve decades: period 8 and the year were both "3.8", period 9 and lưu nguyệt were both
"3.9". The first build shipped that literally and left it for a reviewer to decide. The decision is
**đại vận is a section, not a run of sibling numbers**:

```
3.0  Dòng thời gian tổng quan
3.1  Đại vận
       3.1.1 … 3.1.n     ← one per PeriodRef, in PeriodRef order
3.2  Lưu niên
3.3  Lưu nguyệt          ← still LUU_NGUYET_NOT_READY
```

Three properties make it hold rather than merely look tidier:

- **A decade's number is its ordinal position in `periods.tuvi_decades(chart)`**, never the chart's
  own `index` and never an age. A chart whose `daiVan` entries are numbered from zero — or not
  contiguously — still gets 3.1.1…3.1.n, and no age range is hard-coded anywhere (check 34 still
  greps the module for one).
- **The number is composed once, onto the timeline entry**, and the card, the navigation and the
  accessibility label all read it from there. Formatting it a second time at a call site is exactly
  how the two schemes drifted apart before.
- **The collision is now a measured number, not an assurance.** The audit collects every number the
  reading publishes — Khối 0, the three parts, the 3.1 group heading, the timeline, every đại vận,
  the year card and the lưu nguyệt slot — and reports `numbering_collision_count`, which is `0` on
  the fixture and on all 600 sweep charts (check 73, check 75). `part3Sections` in the manifest is a
  *table of contents* and is deliberately outside that corpus, since a section is not a duplicate of
  its own entry; `part3_sections_match_surfaces` asserts the two agree instead.

Two smaller consequences. `3.1 Đại vận` is rendered as a heading **once**, above the đại vận cards,
because a child number whose parent appears nowhere reads as a typo; 3.2 and 3.3 get no heading, as
each is a single card carrying its number in its own eyebrow and a heading there would print the same
number twice. And the timeline still shows **ages and years**, never subsection numbers — the number
is on the tick's `aria-label` only, so a screen reader can say which đại vận this is without the
number competing with the thing a reader actually navigates by.

The audit keeps decades apart internally as `Đ<n>` (keyed on the PeriodRef index), which is unchanged:
two decades carrying the same paragraph is still a real duplicate and must not fold together.
`STRUCTURE_VERSION` is `FR_READING_STRUCTURE_V2_v2.1` — the payload shape changed (`periods`,
`sections`), the semantics did not.

### 0.1 shows both calendars

`Dữ liệu sinh và độ tin cậy` used to carry one date, the lunar one. That is what the chart is cast
from and it is the one that must never be dropped — but it is not the one a reader knows their own
birthday by, so the block was showing the number they cannot check and hiding the number they can.
It now shows both, as two labelled rows.

**The solar date is recovered by inverting the app's own converter, not by threading the form's input
through the engine.** `chart["lunar"]` is the only date the chart dict carries, because tử vi is cast
from the lunar date and nothing downstream ever needed the Gregorian one. Adding it to the chart
would change the chart dict — and with it every cache key, `semanticSnapshotId` and golden fixture —
for a display string.

So `lunar.lunar_to_solar()` searches solar dates from 1 January of the lunar year to 15 March of the
next, and returns the one `solar_to_lunar()` maps back to the lunar date in hand. Two consequences
worth stating:

- **It cannot disagree with the line beside it.** Running the new-moon maths the other way round
  would be a second implementation of the calendar, and the only thing worse than no solar date is a
  solar date that contradicts the lunar one. Defining the inverse *as* a search over the forward
  function makes agreement structural rather than tested-for.
- **The window has to overrun the lunar year at both ends.** A lunar date late in month 12 falls in
  the next Gregorian year — lunar 19/12/1989 is 15 January 1990 — and a lunar year can open in late
  January, which is the mirror case. Both are checked (check 82).

A lunar date that cannot exist returns `None` rather than a nearby guess, and `_solar_of` swallows a
conversion failure: a birth line that lost one of its two dates is a smaller reading, while one that
raised on a date conversion is no reading at all.

`_identity` publishes three shapes for the two dates, because the two places that render them want
different things: `solarLine`/`lunarLine` name their own calendar, for anywhere a date stands alone
(the V1 header, the PDF); `solarDate`/`lunarDate` are bare, for a row whose label already says which
calendar it is — otherwise 0.1 reads *"Ngày sinh (dương lịch): Ngày 06/05/1987 dương lịch"*; and
`birthLine` joins both, for a single-line consumer. The page falls back to `birthLine` only when
neither bare date is present, so the dates can never appear twice.

Checks 80–83: 0.1 carries both, the solar date is the one the fixture was cast from,
`lunar_to_solar` round-trips exactly on six dates chosen for the cases that break a naive inverse,
and an impossible lunar date resolves to nothing.

### Refreshing a section, and keeping one between visits

Two controls that pull in opposite directions, which is why they are one feature: a reader can
**refresh** any section, and a reading they have already been given is **kept** so the next visit is
immediate. Neither is safe without the other — a cache nobody can overrule is a bug you cannot
clear, and a refresh button on a page that never caches is a button that does nothing.

#### `reading_v2.LOGIC_VERSION` — what makes "keep it until the logic changes" true

The server already cached a whole reading per `(chart, year)` in an in-process LRU, keyed on
`STRUCTURE_VERSION` and `COMPOSITION_VERSION_ID`. **Both of those are constants somebody has to
remember to bump.** A deploy that changes what a reading says and touches neither is answered from
the previous deploy's cache — silently and indefinitely, because a stale reading is a perfectly
well-formed reading. That is this codebase's recurring failure shape one layer out, and it becomes
much more expensive the moment the browser caches too.

So `_logic_version()` hashes the **source of the modules that decide what a reading says** —
`LOGIC_MODULES` — *and* the modules that decide **what a stored reading is bound to** —
`SNAPSHOT_MODULES` — once at import, and the digest of the union (`CACHE_KEY_MODULES`) joins the
cache key. Named rather than derived, because "affects the logic" is a judgement: a module missing
from the list is one whose edit can be served stale, a module wrongly on it costs one rebuild. Those
are not symmetric, so when in doubt, add it.

**The second list was missing, and its absence broke the deep readings.** See
[When the id moves and the key does not](#when-the-id-moves-and-the-key-does-not) below — it is the
single most expensive thing in this section and it reads as an unrelated bug report.

It answers both halves of the requirement, and the second half is the one a hand-bumped constant
cannot give: a deploy that changes nothing about the logic leaves the digest **alone**, so every
reader keeps their instant page load through it.

| Surface | Field |
| --- | --- |
| `GET /fate_reader/config` | `readingStructure.logicVersion` |
| `POST /api/user-reading/v2` | `logicVersion` on the payload |
| `POST /api/user-reading/v2/section` | `logicVersion` on the node |

It is on the *payloads* as well as on `/config` because the two calls can be minutes apart and a
deploy can land between them: a reading filed under a version that did not build it is exactly the
mixing this is meant to prevent.

#### Refresh — `{"refresh": true}` on either V2 route

Read in `_v2_reading`, so the overview and a node cannot disagree about whether they are looking at a
rebuilt reading. It skips the cache **read** and not the write: the reader who pressed the button
pays for the rebuild and everyone after them gets it. Skipping the write instead would turn the
button into a way to disable the cache for as long as someone keeps pressing.

On the page, `refreshControl()` is appended by `renderNode`, so **every section that has a reading
has the control** rather than the ones somebody remembered to wire it into. It calls
`loadNode(nodeId, true)`, which bypasses `state.nodes`, bypasses the store *and* sends
`refresh: true` — a control that returns the bytes already on screen looks like it worked and is
worthless.

#### The reading store — `localStorage`, keyed on the deploy

`state.nodes` only ever made a section instant for the rest of that visit. A loaded overview and
every loaded node are now also written to `localStorage` under
`frv2-read:<logicVersion>:<kind>:<id>`, where a node's id also carries the `readingId` — so a stored
entry belongs to one chart *and* one semantic snapshot, the same guarantee the route's `409` gives.

`storePrune()` runs as soon as a version is known (from `/config` at boot, corrected from the first
payload if `/config` did not answer) and **deletes every entry from any other version**. Not just
tidiness: entries under an old key are unreachable but still consume the quota the new ones need,
which surfaces later as writes failing — a cache that quietly stops caching. Writes that hit quota
evict the oldest entries and retry once, then give up silently, because a cache is an optimisation
and must never break the page. Storage being unavailable at all (private mode) sets `storeState.ok`
false and the page behaves exactly as it did before this existed.

Measured on the reference chart: a first visit posts one overview request and builds; a second visit
to the same chart posts **none** and neither does re-opening a section it already has; after a
logic-version change it rebuilds and the previous deploy's entries are gone.

#### When the id moves and the key does not

This is the failure the section above was one list short of preventing, and it is worth reading in
full because nothing about how it presents points at a cache.

A stored overview carries a `readingId` — `snapshot.semantic_snapshot_id`, *what the chart means*.
Every "Xem luận giải chi tiết" sends it back and `/api/user-reading/v2/section` refuses a mismatch
with `409 stale_reading`, so a detail can never be shown beside an overview built from a different
snapshot (§23). That check is right and it is not what broke.

What broke is that the key the entry was **stored** under and the id the entry was **bound to** were
decided by two different sets of modules. `LOGIC_MODULES` answers "what does a reading say";
`semantic_snapshot_id` is decided by `tuvi.py`, `aux_stars.py`, `snapshot.py`, `patterns.py` and
thirty more — **none of which were hashed**. So a deploy that moved the astrology moved every
affected reader's `readingId` and left their cache key exactly where it was:

| | |
| --- | --- |
| Deploy | `ece8c3b1` — `tuvi.py`, `aux_stars.py`, `aux_star_positional.py`; no `LOGIC_MODULES` entry |
| `LOGIC_VERSION` | `df9fa1667510` → **`df9fa1667510`** (unchanged, so every stored reading stayed "valid") |
| `semantic_snapshot_id` | moved on **2 of 60** sweep charts |
| What those readers saw | the overview rendered perfectly; **every** deep reading answered `409` |

Two properties made it far worse than an ordinary stale cache, and both are the reason the fix is
not simply "add the modules":

* **Invisible until the reader taps.** A stale reading is a perfectly well-formed reading, so the
  page looked right and nothing anywhere reported a fault. It arrived as a user's bug report with a
  screenshot, which is the most expensive way for this codebase to learn anything.
* **Permanent.** A `409` deliberately offers no retry, and the advice it gave — *"Bản đọc đã thay
  đổi. Hãy lập lại lá số."* — could not work: `overviewId()` is keyed on **birth data**, so recasting
  read the same stored entry straight back out. The only escape was clearing site data, which is not
  something a reader knows to do or should have to.

So it is fixed on both sides, because each half fails without the other:

1. **`SNAPSHOT_MODULES` joins the key** (`reading_v2.CACHE_KEY_MODULES`, 63 modules). Any deploy that
   *can* move a `readingId` now orphans every stored reading — including, on the deploy that ships
   this, the stale ones already sitting in readers' browsers. Running the closure for the first time
   also found seven modules that decide what a reading **says** and were missing from
   `LOGIC_MODULES` too (`palace_mechanism.py`, `bazi_synthesis.py`, `architecture*.py`,
   `structure_gloss.py`, `bazi_interpretation.py`, `bazi_reading.py`) — the same defect, one layer in.
2. **A `409` now repairs itself** — `recoverStaleReading()` in `fate_reader_v2.js`. It purges the
   stored overview and every node bound to the dead id, rebuilds with `refresh`, and re-renders. The
   key cannot cover the one case that remains reachable: a deploy landing *between* the overview call
   and a section call, minutes apart, in one visit. Rare is not the same as recoverable.

   It re-renders the whole reading rather than dropping the fresh detail into the old page, because
   the overview on screen is genuinely from another snapshot — §23 applies to the recovery too. It
   runs once per stale id, so a server answering `409` unconditionally cannot become a rebuild loop,
   and it returns false when the rebuild comes back with the *same* id, because then the mismatch was
   never staleness and the reader must see the real error. When it cannot help, the message is now
   something that is actually left to do (`tải lại trang`) rather than the one that could not.

#### Verification — `python webapp\tools\check_fate_reader_cache_key.py`

**14 checks**, no browser. Every module the reading build reaches is classified as logic, snapshot or
explicitly non-semantic (`board.py`, `pdf.py`, `progress.py`) — a **new** module fails this until
somebody decides which it is, which is precisely the decision that silently did not happen. Then:
every hashed module exists (a rename would otherwise be folded in as `<unreadable>` and freeze part
of the key), the modules that decide `semantic_snapshot_id` are hashed **by name** so a refactor
cannot hide one behind an indirection, perturbing any hashed module really moves the digest (63
probes), and finally the symptom itself end to end — cast a chart, take the overview as the browser
stores it, ask for six deep readings with the id it published, and confirm an id from another
snapshot is still refused, so the `409`'s own guarantee is checked alongside the bug it caused.

#### Verification — `python webapp\tools\check_fate_reader_stale_reading_recovery.py`

**11 checks**, Chromium, starts its own server. It rewrites the first overview response in flight to
carry a foreign `readingId` — which is exactly the state a reader was left in — and nothing else is
faked: the `409` that follows is the real route refusing a real mismatch. It then asserts the page
rebuilds (a second overview call), says so, no longer prints the dead-end advice, and that the same
control opens a real deep reading afterwards. Run against the pre-fix client it fails 4 of 11 and
reproduces the reported screenshot exactly, including its wording — which is what makes it a
regression test rather than a description of the fix.

#### Verification — `python webapp\tools\check_fate_reader_v2_refresh_cache.py [base_url]`

**29 checks**, in two halves. The first needs neither browser nor server: it asserts the version is
published and in the cache key, that editing `topic_narrative.py` changes it and editing `mailer.py`
does not (both directions — one failure serves last week's reading for ever, the other throws away a
cache that was correct), that `refresh=True` rebuilds while an ordinary call does not, and that the
page is wired to both features. The second drives the real page in Chromium: the control appears on
an opened section, pressing it re-requests with `refresh: true`, a second visit asks the server for
nothing, and a simulated deploy makes it rebuild and drops the superseded entries. Pass `--no-ui` to
run only the first half.

### The đại vận section presents eight periods, and reads all of them

Two things were asked for together, and they turn out to be one change: **stop at đại vận 8**, and
**give every đại vận a luận giải instead of only the current one**.

**The cap is presentation, and it lives in one place.** `periods.READING_DECADE_LIMIT = 8` sits beside
the period arithmetic, and `periods.presented_decade_positions(decades, current)` returns the 1-based
positions the reading presents. `user_reading._decade_timeline` is the only caller; everything
downstream — the timeline ticks, the `3.1.1…3.1.n` numbering, the period cards, the nodes, the PDF —
counts entries and therefore follows without knowing the limit exists. Nothing under the presentation
layer changes: the engine still builds all twelve decades, the audit document still carries them, and
`chart["daiVan"]` and the 12-cung board are untouched. A period that is not presented is *absent from
the reading*, not missing from the chart.

**The current đại vận is never dropped, even past the limit.** For a reader old enough to be in the
ninth period, the current-period card, the year's decade layer and the transition block all resolve
through it, so trimming the far future must not be able to trim the present. `presented_decade_positions`
adds it back; check 78 drives the whole sweep against exactly that.

Because the reading now shows fewer periods than the chart has, 1.5's span sentence would have said
"Lá số này chia thành 8 đại vận" — a statement about tử vi, and false. `TPL_DECADE_SPAN_LIMITED` says
both numbers instead ("chia thành 12 đại vận; phần luận trình bày 8 đại vận đầu, từ … đến …") and is
declared in `STRUCTURAL_SENTENCES`, so check 48 still sees it as structural rather than invented.

**Every presented decade is now read.** `_period_blocks` — the deterministic machinery that turns a
period's activated palaces into an approved thesis — used to run for the current decade and nothing
else, so the other eleven cards carried a frame ("Giai đoạn 33–42 tuổi chạy trên cung Điền Trạch.")
and a pointer at another section. A reader tapping a tick got a card that names the period and then
declines to read it. `_decade_timeline` now builds one detail per presented decade into
`UserReading.decade_details`, and `reading_v2._part_3` looks the source up per period.
`TPL_PERIOD_THEME`/`TPL_PERIOD_OWNER` survive as the **fallback** for a decade whose activation list
yields no readable palace, because an empty card is indistinguishable from a broken one.

`decade_details` is deliberately **not** in `user_payload()`. Eight readings in the arrival payload is
exactly the level-2 body V2 exists to keep out of it; each one is published as a node the reader taps
for, and the initial payload is unchanged in shape (check 39, check 44). `current_decade` is the same
object as its entry in `decade_details`, not a copy, so the open card and the tapped card cannot
disagree. There is no model call anywhere in this: eight decades cost eight rule walks.

#### Two defects this exposed, both real and both measured

**A period read from an unordered palace set gives several decades the identical paragraph.** A đại
vận activates its own cung *and its tam phương tứ chính*, and a triad is shared by the palaces four
apart on the board — the decade on Mệnh and the decade on Tài Bạch touch the very same four cung. So
`plan_period` was handed identical input for up to four of a chart's twelve decades and returned the
same text at similarity **1.000**: sixteen colliding pairs across three charts. Invisible while one
decade was read; the headline defect the moment they all are.

`plan_period` therefore takes the period's own cung as `lead_palace` and prefers a theme whose leading
firing actually fired there, with that palace's dimensions breaking the ties beneath it. It re-orders
candidates and never adds one, so §20's gate is untouched. Two steps were needed, not one: dimension
affinity alone still left 2 colliding pairs per 14 charts where two palaces declared the same
dimensions. With both: **0 colliding pairs across 14 charts × 12 decades**, and check 77 holds it.

**A period explains itself with the paragraph another section owns.** A period is read from the natal
meanings of its palaces, so the decade on Thiên Di reached for 1.3's paragraph and the decade on Mệnh
for 1.1's — measured at 0.977 and 0.932, i.e. one claim with two primary homes, which is what §3
forbids and what `TPL_PERIOD_OWNER` was standing in for all along. The fix uses the ownership ledger
that was already there: `build()` claims 1.2's and 1.3's sources before Part 3 (1.1's already was),
each period's node body is filtered through `_unsaid` and then claims what it kept, and the current
đại vận claims first so an earlier period cannot take a sentence off the one card the reader arrived
on. `duplicate_primary_content_count` is back to **0** (checks 67, 69).

`_near` was made to `set_seq2` once and `set_seq1` per candidate, with `difflib`'s two documented
upper bounds as a prefilter — semantically identical, and it had to happen because `said` grew by
eight readings and V2's composition had become more expensive than the whole shared build it is
supposed to be a small addition to (check 46: 3.02 s → 2.06 s, against a 2.42 s baseline).

**The reading is layout-only.** `semantic_snapshot_id`, `provenance_hash`, `report_build_id`,
PatternMatch, PeriodRef and every canonical component are unchanged (checks 4–11); what moved is
which section a sentence appears in and when it is sent. `STRUCTURE_VERSION` is bumped to
`FR_READING_STRUCTURE_V2_v2.0` — it says how the reading was arranged and never participates in a
semantic identity.

### Verification — `python webapp\tools\check_fate_reader_domain_projection.py`

Offline: no browser, no database, no Azure credentials. That matters, because it has to run on every
change to the interpretation corpus, and a check with a dependency is a check that gets skipped.

**24/24 checks pass** over the fourteen fixed charts §18 asks for (the reported chart first, then
thirteen spread across seventy years, both genders and the full hour range — fixed rather than random,
so a regression is reproducible and "it passed on my run" is not a thing anybody can say):

| | |
| - | - |
| sentences classified, levels 1–2, five axes + twelve palace drill-downs | **2,912** |
| `CROSS_DOMAIN_LEAK` | **0** |
| `METHODOLOGY` | **0** |
| `DOMAIN_NATIVE` / `DOMAIN_PROJECTED_VALID` / `GENERIC_BUT_RELEVANT` | 2,476 / 322 / 114 |
| leaks the Tier-3 filter had to catch | **0** — every one prevented at the projection |
| sentences withheld without a declared decision | **0** (§14) |
| distinct health theses across 14 charts | 12 |
| §5 questions answered — A / D / E | 14/14 on every chart |

The checks are properties over a sweep, never a list of the three reported sentences: that version
passes the moment somebody rewords them and says nothing about the fourth. §17's bar in particular —
*fail if the reading could be moved to Finance, Career or Relationship with only the heading changed*
— is measured as vocabulary anchoring over every health card, which is why the 44 remaining
topic-agnostic sentences each have a health rendering rather than only the leaking ones. A sentence
like "vấn đề lộ ra sớm nên còn kịp sửa" leaks nothing, passes every vocabulary test, and reads
identically under all five headings; that is the *generic* half of the same defect.

### Verification — `python webapp\tools\check_fate_reader_reading_v2.py --grid 600`

**79/79 checks pass**, and the sweep is 600 charts across seventy years of births, both genders,
every hour, viewing years 2024–2030:

| | |
| - | - |
| overviews built | 600/600 |
| charts where all five axes resolved | 600/600 |
| charts where the timeline resolved | 600/600 |
| charts where sampled lazy nodes resolved | 600/600 |
| charts leaking engine vocabulary | 0 |

Checks 60–75 are the layout reset's own: Part 3 arrives as timeline + current đại vận + year and
nothing else (60), every non-selected decade is a node rather than a rendered card (61–62), every
non-selected decade carries its own reading rather than a frame and a pointer (63 — it asserted the
opposite until every đại vận was read), Bát Tự has a
second entry point that links the axes' own nodes (64), method and sources are a sheet rather than
an appendix to the reading (65), and 66–69 assert the layout audit's own numbers — no orphan block,
zero duplicate primary content, no palace card or technical factor in primary navigation, and a
ready-for-review verdict. 70–75 are the Part 3 numbering: the four subsections are 3.0/3.1/3.2/3.3
(70), 3.1 is published as the parent of its decades (71), the decades are 3.1.1…3.1.n in PeriodRef
order (72), no two sections publish the same number (73), the current đại vận is still highlighted
(74), and the whole numbering is contiguous and collision-free on **every** chart in the sweep (75) —
which matters because the collision it replaced only ever appeared on charts with nine or more
decades, a shape no single-fixture check can see. 66–69 and 73–74 call
`fate_reader_reading_v2_layout_audit.metrics_for()` directly, so the check suite and the review report
cannot disagree about a number.

76–79 are the đại vận cap and the per-period readings: the reading stops at
`periods.READING_DECADE_LIMIT` and never drops the current period (76 on the fixture, 78 across the
whole sweep — the sweep is where it matters, since only a birth year the fixture does not have puts a
reader past the eighth decade), no two đại vận are given the same paragraph (77), and every presented
đại vận is genuinely read on every chart in the sweep (79).

Performance on the reference chart (nữ, 06/05/1987, 10h, viewing 2026): initial payload
**248,355 → 24,349 bytes (90.2% smaller)**, cards rendered before any interaction **46 → 13**, and
the V2 composition adds **~1.3 s** on top of the shared `build_report` both structures already pay —
the extra ~0.4 s is twelve `synthesize_period` calls, which is what buys each đại vận a theme of its
own instead of one blurb repeated twelve times. Nothing accessible was deleted — level 2 holds
roughly three times as many strings as level 1, one request away.

`check_fate_reader_user_reading.py` still passes unchanged, and check 53 asserts the V2 flag changes
nothing about V1's payload byte for byte.

### Reviewing it

```powershell
$env:FATE_READER_NEW_FRAMEWORK="1"; $env:FATE_READER_READING_STRUCTURE_V2="1"
python webapp\app.py            # then open http://localhost:8000/fate_reader/reading-v2
python webapp\tools\fate_reader_reading_v2_screenshots.py    # review only — 20 images
python webapp\tools\fate_reader_reading_v2_layout_audit.py   # ownership map + §31 metrics
```

The screenshot run is not only a camera: it measures in the browser what no payload assertion can —
that **1** đại vận card is on screen at arrival, that selecting another costs exactly **1** request
and replaces rather than stacks, that no deep block is in the DOM before it is asked for, that a
re-toggle refetches nothing, and that the Lưu nguyệt slot is visibly present. Each of those failing
fails the run. The audit writes `webapp/tools/out/reading_v2_layout/{ownership_map.md,layout_audit.json}`
— the ownership map is the §27 deliverable: every user-facing block of the previous structure, its
one primary home, and any section allowed to refer to it.

`/fate_reader/reading-v2` is **404 while the flag is off**, like `/fate_reader/reading` before it. The
two dark launches are independent: V2 can be reviewed without switching the live reading UI, and
neither flag can turn the other on. `/fate_reader/config` reports `readingStructure.authoritative`,
`.structure` and the whole information architecture as `.manifest`, so what a reader is being served
is answerable from outside rather than inferred.

### Which page the flag serves — the cutover

For its whole dark-launch phase the flag was read in exactly one place that mattered — the review
URL — and `__init__.index()` did not consult it at all. That is what a dark launch *is*, and it is
also the state that produced the only real defect this structure has had: with the flag turned on in
production, `/fate_reader/config` answered `readingStructure.structure = READING_STRUCTURE_V2`, the
review URL rendered V2 correctly, **and every reader still got V1's topic feed**, because the address
they open is `/fate_reader/`. A reviewer comparing screenshots against the config payload had no way
to see the disagreement; both halves were telling the truth about different pages.

So the flag is now read **first** in `index()`, above the presentation flag, and `/fate_reader/` and
`/fate_reader/reading` render `user_reading_v2.html` whenever it is on:

| `..._READING_STRUCTURE_V2` | `..._USER_READING_UI` | `GET /fate_reader/` renders |
| - | - | - |
| on | either | `user_reading_v2.html` — the life-axis reading |
| off | on | `user_reading.html` — V1's topic feed |
| off | off | `index.html` — the audit/technical view |

Two properties are worth stating because they are the ones a future change could quietly lose:

* **`reading_structure()` and the served template cannot disagree.** The structure flag is not nested
  inside the presentation branch, so there is no combination of the two flags in which `/config`
  reports V2 and the page renders V1. That combination is the whole failure above, and making it
  unrepresentable is worth more than the tidier-looking nesting it replaced.
* **Rollback is still only `FATE_READER_READING_STRUCTURE_V2=0`, with no code revert.** With the flag
  off, both routes run precisely the code that ran before the cutover — verified by hashing the
  served HTML of `/fate_reader/` and `/fate_reader/reading` on both sides of the change, and by
  check 53, which asserts the flag changes nothing about V1.

`webapp/tools/fate_reader_v2_cutover_acceptance.py` is the check that belongs to this section. Every
other V2 tool casts against `/fate_reader/reading-v2`, which proves the renderer works and proves
nothing about what a reader gets; this one drives `/fate_reader/` at 390 px and classifies the old
feed's top-level cards (`Bạn là ai`, `Sự nghiệp`, `Tài chính`, `Tình cảm`, `Gia đình`, `Con cái`,
`Bạn bè / cộng sự`, …) as REMOVED or STILL PRESENT from the served DOM. It matches whole card
*titles* rather than substrings on purpose: "Sự nghiệp" occurs inside V2's own axis title "Sự nghiệp
và xã hội", so a substring test fails a page that is correct.

`webapp/tools/fate_reader_v2_semantic_freeze.py` covers the other half — it builds the reference
chart through V1 and V2 with the flag off and on, and asserts one distinct `readingId` across all
four. The cutover moves where a sentence appears; a differing `readingId` would mean it had moved
what the reading says.

`webapp/tools/fate_reader_v2_cache_routing.py` answers the question the other two cannot: whether a
browser that was already here can keep being served V1. It drives four paths — a fresh context, a
reload of a warmed session, a cache-bypassing hard reload, and a second tab under an installed
service worker — and requires V2's root, script and Khối 0 on every one. **Nothing needed clearing**,
and that is a property of `static/sw.js` rather than luck: navigations are network-first and never
cached, and `/<app>/static/**` is passed straight to the network because Fate Reader opts no boot
assets in. The check exists anyway, because "we believe nothing is cached" and "we entered the state
and looked" are different claims, and only the second one survives someone adding a boot-asset
opt-in later.

**The cutover took the PDF export with it, and that is now repaired.** `user_reading.html` was the
only page with an export control, so switching `/fate_reader/` to `user_reading_v2.html` removed the
capability for the fourth time without changing a line of its code — the same shape of loss as saved
profiles, the loading checklist and the export itself before it. The control is back at the foot of
the V2 reading, and it exports **only what the reader has loaded onto the screen**; see
[The V2 export is what is on the screen](#the-v2-export-is-what-is-on-the-screen--build_document_v2).
The lesson worth carrying past this instance: a cutover checklist should walk the *controls* on the
page being replaced, because every check in this section can be green while a feature disappears.

## Reading Structure V2 — content acceptance, and the four things that made it read like a leaflet

The structure above passed every check it had while producing readings that were **technically
correct and generically worded**, which is the failure mode no structural check can see. Checks 22,
23 and 25 assert an axis is one thesis and not one paragraph per factor; they were green while the
career axis's thesis was, verbatim, §8 of the content brief's *rejected* sentence:

> Về sự nghiệp và chỗ đứng xã hội, lá số của bạn nói nhiều nhất về sức chủ động và phong cách làm
> việc. **Phần này cho thấy cách đương số làm việc, quan hệ với trách nhiệm và vị trí mà đương số
> hướng tới trong môi trường nghề nghiệp.**

That is one paragraph, fully traceable, free of engine vocabulary — and it is a definition of what a
career section is, printed identically on every chart ever built. Four separate mechanisms produced
it, and they are worth naming because none of them looks wrong at its own call site.

### 1. Palace order outranked scope specificity, so the frame rule led

`_lead_key` sorted by the axis's palace order **before** `_priority`. A `PALACE_DOMAIN` rule is the
most on-axis input an axis has and the least informative one, so on any axis whose leading palace
holds no chính tinh, the domain frame won the thesis.

That is exactly why 2.1 read well and 2.2 did not: Mệnh holds Vũ Khúc + Thiên Phủ, so the self axis
opened on a star. Quan Lộc holds none, so the career axis opened on the definition of Quan Lộc. The
composition was identical; only which rule spoke first differed.

`FRAME_SCOPES` now sorts first in the key. **A frame may name the subject and may not draw the
conclusion** — the theme phrase is still built from every input including the frames, because "phong
cách làm việc" is the right vocabulary for a career headline, and ordering the *theme* by substance
instead put the career axis under *sắc thái của giai đoạn*, which is true of its Tràng Sinh stages
and a strange thing to call a career.

### 2. `conditions_vi` is entirely methodology, and both nodes rendered it

The axis node published `tensions = axis.tensions + axis.conditions`, and the palace node published
`conditions` straight into the page. Every sentence in a rule's `conditions_vi` explains *how to read
a palace* — "Sao ở Quan Lộc cho biết phong cách làm việc và môi trường hợp với đương số.", "Đọc theo
cung đang xét, không phải là đánh giá tốt xấu cho cả lá số." So the block headed *Mâu thuẫn / điều
kiện biểu hiện* delivered three real tensions followed by four lines of methodology.

`product_synthesis.is_methodology()` is a closed-list substring test, deliberately not a heuristic:
the failure that costs the most is dropping a real interpretation, so the filter can only recognise
sentences someone listed. It filters **whole blocks only** — a block is dropped when *every* sentence
in it is methodology. Dropping an individual sentence out of an approved paragraph would leave a
string that exists nowhere in the approved corpus, and checks 48/59 could no longer tell an edited
paragraph from an invented one; the strongest property this reading has would have been traded for a
tidier caveat.

### 3. V2 folded V1's chrome into the period readings

The period and year nodes composed `luanGiai + overview`. For a topic card V1's `overview` *is* the
reading; for a period it is the section's purpose line plus the pointer at the evidence below it —
"Mười năm bạn đang ở trong, và những cung mà cấu trúc giai đoạn này chạm tới." and "Các dữ kiện chi
tiết của phần này được trình bày trong phần Cơ sở luận giải bên dưới." V1 renders both as chrome;
only V2's fold made them read as the conclusion. The same fold put two palace *definitions* into 1.1,
the section a reader opens first, via `core_profile`'s blocks for palaces with nothing on them.

### 4. A period was a list of activated palaces, not a life phase

§17–§21 ask what a decade is *about*, what changed against the last one and where the next is going.
Two blocks were added, both from approved themes and both declared templates:

| Block | Node | What it answers |
| ----- | ---- | --------------- |
| `transition` | current đại vận | §19 — the decade before, this one, and the next, each as its **own synthesised theme** |
| `layers` | lưu niên | §20 — nền lá số → giai đoạn → năm, kept technically separate and shown in that order |

The transition is synthesised per decade rather than read off the timeline, because the timeline's
`theme` is V1's section blurb — the identical sentence for every decade on every chart. Built from
it, the transition compared three periods and reported that nothing had changed, which is §19's named
failure written out in full. Three syntheses, not twelve: the block is only built for the decade the
reader is in.

The year also had **no activated palaces at all** — the annual section publishes no activation list,
V1 falls back to the engine's `luuNien` focus plus its tam hợp, and V2 did not. Left alone the list
was empty on every chart, which reads as "nothing is emphasised this year" rather than as a missing
lookup.

### How integration is done without letting synthesis write

§4 forbids concatenation, and a deduplicated union of `positive_expression_vi` is concatenation by
construction. The fix cannot be "write better prose per chart", because a synthesis that may write
cannot be checked. So integration is done the only other way available: **by stating the relationship
between two approved facts, in a closed vocabulary, and only when the chart declared it.**

| Relationship | Licensed when | Sentence |
| ------------ | ------------- | -------- |
| reinforcement | two on-axis inputs declared the same dimension | `TPL_REINFORCED` |
| counterbalance | the chart declared both halves of an `OPPOSED_DIMENSIONS` pair | that pair's own sentence |
| condition of expression | an **on-axis** modifier fired | `TPL_MODIFIER_CONDITION`, attached to the base tendency rather than given its own paragraph |
| palace contribution | the axis assigned this palace a role | `TPL_PALACE_CONTRIBUTION` — §12's "why did this palace cause the axis conclusion?" |

`SYNTHESIS_TEMPLATES` publishes all four, and `reading_v2.structural_patterns()` includes them, so
checks 48 and 59 still assert the complement: every sentence is approved text or a declared template.
`AxisInterpretation` also carries §5's synthesis record as data — `base_tendency`, `thesis`,
`reinforcing`, `counterbalancing`, `conditions_of_expression`, `strength`, `watch_out`,
`deferred_subjects` — because auditing prose is guesswork and auditing those is arithmetic. None of it
is sent to the browser; rule ids belong in the review package, not on the wire.

### Verification — `python webapp\tools\fate_reader_reading_v2_content.py`

Writes `.reading_v2_content/`. Read `fixture_before_after.txt` first: it is the verbatim user-facing
text of all seven acceptance readings before and after, and **neither side is retyped** — the BEFORE
is exported by running the same tool against a tree extracted with `git archive HEAD`
(`--webapp <dir> --export <file>`), so a section cannot be reported as improved because someone
remembered it that way.

Fixture: nữ, 06/05/1987, 10:00, viewing 2026. §30's six binary criteria, QA only, never shown to a
reader:

| Section | 6/6 | Factors considered | in prose | deferred |
| ------- | --- | ------------------ | -------- | -------- |
| 1.1 Chân dung tổng thể | ✅ | 10 | 4 | 6 |
| 2.2 Sự nghiệp & xã hội | ✅ | 11 | 5 | 6 |
| 2.2.2 Chi tiết cung Quan Lộc | ✅ | 2 | 2 | 0 |
| 2.3 Tài chính & tài sản | ✅ | 7 | 4 | 3 |
| 2.4 Tình cảm & gia đình | ✅ | 14 | 7 | 7 |
| Đại vận hiện tại 33–42 | ✅ | 15 | 3 | 12 |
| Lưu niên 2026 | ✅ | 9 | 2 | 7 |

Generic-prose findings **0**, methodology leaks **0**, fact-list summaries **0**, cross-chart canary
**pass** over 14 diverse charts, semantic drift **0**.

**Two of the audits were wrong before the content was, and saying so matters more than the score.**
"Factors selected into synthesis" first counted whether a firing's *subject* appeared in the prose,
and scored the Quan Lộc drill-down at zero — the section that integrates its inputs most completely,
since its whole reading is the *meaning* of Suy and the words "Suy tại Quan Lộc" appear nowhere. §15
says in terms that "CONSIDERED does not require each term to appear in prose", so selection is
measured by contributed **text**. Likewise COHERENT required twenty words in the lead sentence and
failed the two sections whose lead is a clean one-line thesis, which is the shape THESIS_FIRST asks
for; it now asks whether the thesis is *argued*. An audit that rewards padding is worse than no audit.

**The flag stayed `OFF` through this pass.** It was the last content gate before it could be turned
on, and turning it on was a separate change — the one recorded in
[Which page the flag serves](#which-page-the-flag-serves-the-cutover), which also had to move the
routing, because turning the flag on alone left every reader on V1.

## Reading Structure V2 — the deep interpretation pass: `deep_interpretation.py`

The content acceptance above proved the reading was **coherent**. It did not make it **interesting**,
and those are different properties. A section that had passed every gate still read:

```
FACTS → one thesis → strengths → challenges.
```

Every sentence in that is approved and every one of them is true, and a reader finished it knowing a
list of traits. What a skilled reader supplies and that shape cannot is four things — *cơ chế* (why
does this arise), *tương tác* (how do several factors change each other), *mâu thuẫn / điều kiện*
(which two valid pulls disagree, and when each side shows) and *sự phát triển* (how the same
structure matures). `deep_interpretation.py` derives all four **from the firings that were already
approved**.

It is a synthesis layer, not a second interpretation layer: it never introduces a meaning, only a
**relationship between two meanings the chart already declared**. Canonical calculation, star
placement, brightness, Tứ Hóa, Tuần/Triệt, Mệnh/Thân/Cục, Tràng Sinh, `PatternMatch`, `PeriodRef`,
the Bát Tự canon and the interpretation rule registry are all untouched — the module is downstream
of everything the semantic snapshot covers, so drift is zero by construction rather than by test.

### What it may say, and the three things it may say it with

Every user-facing string is exactly one of:

| Source | Example |
| ------ | ------- |
| **Approved text**, verbatim from a `ProductRule` | `user_summary_vi`, `positive_expression_vi`, `risk_expression_vi` |
| **A declared template** in `DEEP_TEMPLATES` | `TPL_MECHANISM_PAIR`, `TPL_TENSION_WHEN_A`, `TPL_DEVELOPMENT` |
| **Per-pair copy** in `TENSION_DETAIL` | one closed table keyed by an opposed dimension pair |

`reading_v2.structural_patterns()` compiles `DEEP_TEMPLATES` alongside its own, so checks 48/59 —
"every sentence is approved text or a declared structural sentence" — cover this layer with no
change to what they assert. A sentence added here without its template fails them.

**The templates are deliberately distinctive.** A template like `"{a} — {b}"` compiles to a regex
matching almost anything, which would quietly widen what the layer is allowed to say while the guard
still reported green; each one carries a fixed recognisable stem instead (`Cơ chế phía sau:`,
`Căn cứ kỹ thuật — `, `Hai bên đều có căn cứ:`).

### Nothing is emitted unless the chart declared both sides

This is the rule that keeps §3's schema from being filled with invention:

- a **tension** needs both dimensions of an opposed pair, *and* a substantive (non-frame) factor
  naming each side. A `PALACE_DOMAIN` frame declares dimensions like any other rule and every chart
  has the same frames, so a tension resting on one would read identically on every chart ever built;
- a **development step** needs the same firing to have both a risk half and a positive half, because
  §19 requires development to derive from the two-sided reading of *one* structure rather than from
  invented growth stages;
- a **reinforcement** needs two distinct rule ids declaring the same dimension;
- a **period** may make an existing natal pull louder and may never introduce one — `for_period`
  intersects the period's dimensions with the natal set and reads nothing outside it.

### The closed vocabulary of interactions (§5)

| Type | Derived from |
| ---- | ------------ |
| `REINFORCES` | two distinct rules declaring the same dimension |
| `LIMITS` | the two halves of an opposed pair, each named by the factor that declared it |
| `CHANGES_EXPRESSION` | a modifier landing on a palace where a substantive firing sits |
| `CONDITIONS` | a modifier with nothing on its palace to attach to — it conditions the whole reading |
| `TENSION` | both halves of an opposed pair that also has approved detail copy |
| `REDIRECTS` | a firing reaching this axis from a palace the axis does not own |

Every record carries `supporting_rule_ids`, `supporting_claim_ids`, `affected_dimension` and `scope`
(§41). `check_fate_reader_deep_interpretation.py` asserts that no record cites a rule the chart never
fired, which is the mechanical form of "no free-form psychological invention".

### It is a separate block, and that is load-bearing

The synthesis is rendered as `body.chieuSau` ("Cơ chế, tương tác và mâu thuẫn"), **not** as more
paragraphs in `luanGiai`. Checks 23/25 of the V2 suite cap an axis or palace thesis at two paragraphs
precisely so integration cannot decay back into one paragraph per factor; appending the deep pass
there would have forced that cap to be relaxed to a number large enough to let the original failure
back in. The two blocks also answer different questions — *what does this say* and *why does it say
it* — so a reader can stop after the first without having been given a truncated version of the
second. `check 10` of the deep suite asserts the cap is still respected, so the two guards cannot be
traded against each other later.

`cards.deep()` gained `chieu_sau=`; `fate_reader_v2.js` renders it as prose (like `luanGiai`, not as
bullets — §35 rejects endless bullet lists); `user_pdf.py` writes it in the same position, because
the export's contract is that it *is* the reading and a block that renders on screen and vanishes
from the file is exactly the failure that function's guard exists to catch.

### Sections, and which part of the record each one takes

`DeepInterpretation.render(*sections)` exists because 1.1 and 1.6 read the same chart-wide record and
§22's "do not repeat 1.1" only holds if each takes the part that answers its own question. Unknown
section names raise rather than render nothing — a typo that silently emptied a block would remove
depth while every word-count check still passed.

| Section | Record | Parts taken |
| ------- | ------ | ----------- |
| 1.1 Chân dung tổng thể | `for_chart` | mechanism, relations, **one** tension, development, anchors |
| 1.2 Cơ chế bản thân | `for_axis(SELF)` | mechanism, relations, conditions, two sides |
| 1.3 Quan hệ với môi trường | `for_axis(CAREER)` | mechanism, relations, two sides |
| 1.5 Nhịp cuộc đời | `rhythm_lines` | consecutive decades compared by *theme* |
| 1.6 Mâu thuẫn | `for_chart` | **every** tension, in full |
| 2.1–2.5 axes | `for_axis` | the whole narrative |
| palace drill-downs | `for_palace` | the whole narrative, more technical (§29) |
| current đại vận, lưu niên | `for_period` | which natal tension the period makes louder, and the task that follows |

### Four defects this pass introduced, and what each of them cost to find

Worth recording because none was visible to any check that already existed, and three were found only
by reading the output:

1. **A template slot after a full stop.** `TPL_MECHANISM_PAIR` puts `{noun}` at the head of its
   second sentence and an axis noun is stored lower-case, producing "…(Suy tại Quan Lộc). cách bạn
   làm việc…". No word count, drift check or lint can see it; a reader sees nothing else.
   `_sentence_start` fixes it and deep-check 20 guards it.
2. **A theme spliced mid-sentence.** A decade theme is a *complete* approved sentence, terminal
   punctuation included, so `"…chuyển từ {from_theme} sang {to_theme}."` produced a broken sentence
   made entirely of approved text. Themes are now quoted after a colon.
3. **The same structure read twice.** §18's two-sided reading and §19's development path are built
   from the same two approved halves of a firing, so given the same firing they emit the same
   sentences in a different order a few lines apart. `_development(avoid=…)` takes a different
   structure; deep-check 18 guards it.
4. **One factor on both sides of a tension.** A Tràng Sinh stage can genuinely declare initiative and
   energy management at once, but naming it on both sides makes the sentence contradict itself rather
   than describe a pull. Side A keeps it and side B is named from what is left.

Two more were pre-existing and surfaced here: **`renderPalaceNode` never drew `payload.tensions`**, so
the one thing §29 asks a drill-down for beyond its own reading — its half of the axis's pull — was
built server-side and invisible on every chart; and `_rhythm_entries` read the palace off the timeline
entry, which does not carry one, so §31's comparison silently rendered nothing.

#### The same defect was in `_mechanism` the whole time, and only defect 4 was guarded

Defect 4 was fixed where it was noticed — `build_tensions` — and the identical fault sat one function
above it in `_mechanism`, unfixed and unguarded, from the pass that introduced the layer. It produced
the sentence its own template forbids:

> Cơ chế phía sau: một phần cấu trúc nhấn vào mức gắn bó **(Thân cư Phu Thê)**, phần khác nhấn vào
> cách ở trong quan hệ **(Thân cư Phu Thê)**.

`TPL_MECHANISM_PAIR`'s whole claim is that these are two *different parts* of the structure, so one
factor declaring both dimensions — which is ordinary, not exotic — renders a sentence that contradicts
itself rather than the chart. It was **236 offending sentences across the 12-chart canary**, on the
chart-wide nodes and palace drill-downs alike, and every existing guard passed on all of them: the
wording is an approved template, semantic drift is zero, the sentences vary across charts, and each one
reads as fluent Vietnamese. Nothing but the two bracket lists being equal gives it away.

`_mechanism` now applies exactly the rule `build_tensions` already did — side A keeps the shared factor,
side B must be carried by something else, and if nothing is left the two dimensions are one demand
wearing two names, so `TPL_MECHANISM_SINGLE` is the honest answer rather than a fallback. Side B is
re-read wider than the pair needs, so dropping the overlap falls through to that dimension's *next*
factor instead of losing a real pair.

**Deep-check 27 guards it, and its parsing is load-bearing.** A subject can itself carry brackets —
`Hóa Kỵ (Thiên Đồng) tại Mệnh` — so the check matches one level of nesting and splits the subject list
on top-level commas only. Read naively it finds the *inner* name and reports a star against the
transformation sitting on it as if they were one factor: four false alarms on sentences that were doing
exactly their job. A guard that cries wolf on the correct output is how the next real one gets waved
through.

### Verification

| Suite | Result |
| ----- | ------ |
| `check_fate_reader_reading_v2.py --grid 600` | 59/59, semantic drift 0, no invented prose |
| `check_fate_reader_deep_interpretation.py --charts 12` | 27/27 |
| `check_fate_reader.py` (engine) | pass |
| `check_fate_reader_user_reading.py` | 64/64 |
| `check_fate_reader_pdf_matches_page.py` | pass |
| `check_fate_reader_bazi_reading.py` | 33/33 |

`tools/fate_reader_deep_interpretation_package.py` writes the §44 BEFORE/AFTER package for the review
fixture (nữ, 06/05/1987, 10:00, năm 2026). BEFORE is not a stored snapshot — it is the same reading
with the deep block removed, built in the same process, so the diff is the pass and nothing else. All
15 §38 sections carry a synthesis block; 22 explicit interactions, 20 tensions and 16 development
steps on that chart.

**The flag stayed `OFF` through this pass too.** It changed what `READING_STRUCTURE_V2` says when
enabled; it did not enable it. The cutover that did is
[Which page the flag serves](#which-page-the-flag-serves-the-cutover).


---

## Độ phù hợp in `READING_STRUCTURE_V2` — a cutover leaves a capability behind, again

The owner asked for the comparison feature to be *turned back on*: comparing the chart they are
looking at against the charts they have saved, for compatibility. Nothing had been turned off.
`compare.py`, `cache.compare_reading`, `llm.compare_charts`, `llm.compare_charts_detail`, the
owner-scoped saved-chart store and all four routes — `GET /api/compare-targets`, `POST /api/compare`,
`POST /api/compare/detail`, `POST /api/saved` — were working the entire time, and `/fate_reader/config`
was reporting `save: true` in production throughout. The controls that called them lived in
`fate_reader/index.html`, and with `FATE_READER_READING_STRUCTURE_V2` on **nobody is served that
page**.

This is the same failure the doc already records repeatedly — saved profiles, the named loading
checklist, PDF export and email, and the V2 export restored alongside this change in #213 — and it
is worth stating as a rule rather than as one more anecdote:

> **A presentation cutover removes every capability whose only controls lived on the page it
> replaced, and no check that asks whether the endpoints work can see it.** `check_fate_reader.py`,
> the compare round trip and `/config` were all green for the whole outage.

There is a second, sharper edge to it here. The two previous restorations were made onto
`user_reading.html` while `USER_READING_UI` was the authoritative page; `READING_STRUCTURE_V2` then
became authoritative and moved the reader to `user_reading_v2.html` again. **Restoring a capability
onto the page that was served last week is the same bug with more work in it** — so the rule for the
next one is: read `FATE_READER_READING_STRUCTURE_V2` (or just fetch `/fate_reader/` and look at which
script it loads) *before* deciding where a control goes.

### What a reader gets back, and where

At the **foot of the reading**, after Phần 3 and before the *Phương pháp & nguồn* control — a chart
is compared once it has been read, not on the doorway.

| Block | Id | What it does |
| ----- | -- | ------------ |
| Sign-in prompt | `#frv2-match-signin` | Signed out. `target="_top"`, because Google refuses to render in the launcher's iframe |
| **So sánh với lá số đã lưu** | `#frv2-match-compare` | Picker of the reader's own saved charts, **So sánh**, and **Làm mới** |
| The wait | `#frv2-match-steps` | The named checklist — one entry per real request, same component as every other wait in the app |
| The result | `#frv2-match-result` | Verdict, the named harmonies/conflicts/notes, the AI narrative, and a disclosure that fetches the đại-vận deep reading |

**Saving is not repeated here**, and that is the thing to keep straight when reading this alongside
#212. Comparing needs charts in the account, and this work originally carried its own save control
because V2 had none. #212 landed first and gave the page **Hồ sơ đã lưu** plus a `#fru-save` block
under Khối 0, so the second control was deleted on the merge rather than kept: two places to name the
same chart is two places for a save to fail, and two readers of `/config` disagreeing about `save` is
how one of them silently stops appearing.

The two modules meet at exactly one point. `loadSavedList()` — which every save, rename, delete and
*back to the doorway* already calls — now also refreshes `state.compareTargets` and the picker. So no
saved-profile path has to know the comparison exists, and the picker cannot go stale after a rename.

### The decisions worth keeping

- **Three independent gates, in the order a reader meets them.** No database (`save` false on
  `/fate_reader/config`) hides the section outright; signed out shows only the sign-in prompt; signed
  in shows the picker. That is the platform's degradation rule applied to a capability.
- **The profile on screen is never offered against itself.** `state.savedId` — the saved-profile
  module's own record of which profile the reading came from — is excluded from the picker, because a
  chart compared with itself is a guaranteed, meaningless *"Rất hợp"*. Reading that flag rather than
  keeping a second one is what stops the two modules drifting.
- **The model is optional and only its own feature disappears without it.** `POST /api/compare`
  returns the deterministic breakdown with an empty `analysis` when luna is unconfigured, so the
  comparison still works; **Làm mới** and the deep-reading disclosure are offered only when a
  narrative actually arrived, because there is nothing to re-roll or go deeper into otherwise.
- **No percentage, and the client does not invent one.** The server returns a qualitative `verdict`
  chosen from which *classes* of signal are present (`compare._verdict`), with the named
  relationships under it. The old 5–98 score was removed for being an ungrounded weighting; nothing
  here reintroduces it.
- **The browser renders and never composes** — the V2 rule. Every sentence on screen is server text;
  `renderMatchText` splits on blank lines and does nothing else.
- **`frv2-match`, not `frv2-compare`.** `.frv2-compare` is already the Bát Tự comparison row inside a
  node, and two different things called "compare" on one page is how a later edit styles the wrong
  one.

### The comparison is two named steps, not one wait

The comparison shipped with its whole wait behind one line of text — *"Đang so sánh…"* on the button
and again underneath it — and the owner reported it as *"lâu quá, và không đi theo nguyên tắc loading
chúng ta đã thống nhất"*. Both halves of that are the same finding: it was the single spinner the
rest of this app was written to remove, in the worst place left for one.

**The two halves of a comparison cost wildly different amounts.** `compare.compare()` is pure Python
over two already-cast charts and answers in **0.4s**; the narrative is a luna call of several
seconds, plus a background warm of the deep reading. Bundled into one request, the reader waited for
the slow half in order to see the fast one, behind a line of text that could not say which half it
was on — so a comparison that was nearly done looked exactly like one that had not started.

So the page asks for them separately:

| Step | Request | What it is |
| ---- | ------- | ---------- |
| `Đối chiếu hai lá số` | `POST /api/compare` with `analysis: false` | The classical breakdown. On screen in ~0.4s |
| `Luận giải của AI` | `POST /api/compare/analysis` | The model's narrative, appended under it |

Four properties are the reason this is a checklist rather than two spinners in a row:

- **Every step stands for a real request.** Nothing advances on a timer, which is `makeSteps`'
  founding rule; the checklist is the same component and the same `.fru-steps*` stylesheet the
  reading load, each lazily-loaded node and the technical basis already use.
- **The narrative step is only named when it can happen.** `state.aiEnabled` comes from
  `/fate_reader/config` `ai`, and the server confirms it per request as `analysisAvailable`. With
  luna unconfigured the checklist is one entry, finishes, and takes itself away — rather than
  leaving an entry nothing will ever settle, which is a spinner the reader cannot tell is lying.
- **A failed narrative leaves the comparison standing.** The breakdown is already on screen and
  complete; the step fails, says so, and offers *Thử lại phần này* for that half alone. That is the
  platform's "a capability that is unavailable disables only itself" applied inside one panel.
- **The narrative route reports a model failure as `503` instead of an empty string.** `/api/compare`
  can swallow it because it still has a breakdown to return; `/api/compare/analysis` has nothing
  else, and a step that settles green with no narrative behind it is the fabricated progress again.

`/api/compare/analysis` recomputes the breakdown rather than accepting one from the browser — see
[the route reference](#get-apicompare-targets--post-apicompare) for why — and the narrative is keyed
in the same cache, so the split call and the old bundled one return byte-identical prose. The check
asserts exactly that, because two doors into one narrative that disagree is worse than one slow door.

### Verified

`python webapp\tools\check_fate_reader_compare.py` — the page **and** the routes, because either
half alone is what let this go unnoticed. Under `FATE_READER_READING_STRUCTURE_V2=1`: the V2 page is
served and carries every compare control plus the `#fru-save` panel the picker depends on, hidden on
first paint; signed out `/api/compare-targets` is `401`; then end to end against the real database
and ruleset — cast, save, listed as a target, compared (verdict *"Khá hợp"*, 3 named relationships),
1090 chars of narrative, 9492 chars of đại-vận deep reading — and an unknown target id is a `404`,
never somebody else's chart, on **both** compare routes. It also drives the split: the breakdown
alone answers in **0.41s** with the same verdict and no narrative, `analysisAvailable` matches
`llm.is_enabled()`, and `/api/compare/analysis` returns prose byte-identical to the bundled call (or
`503` when luna is off).

`python webapp\tools\check_fate_reader_compare_ui.py` — a real browser at **390×844**, asserting the
*visibility transitions* rather than the markup: absent on the doorway, present at the foot of the
reading (`compareDocumentPosition`), sign-in only while signed out, the picker once signed in (via a
forged Flask session cookie — Google's OAuth cannot be automated, and the cookie is the one
`/auth/callback` sets), a real save through **Lưu hồ sơ** which must both refresh the picker and drop
the profile it just created from it, a real comparison with a verdict on screen, every control ≥16px,
and no page errors. Since the split it also asserts the wait itself: the checklist names *Đối chiếu
hai lá số* and *Luận giải của AI* **up front** with only the first running, the verdict is on screen
while the second is still going, and the box is removed once the narrative lands and **Làm mới**
appears.

`python webapp\tools\check_fate_reader_loading.py http://localhost:9003` is re-run on the merged
tree, because the comparison now uses the same checklist component as the reading load and a
regression in one would be a regression in both: 0 findings.

#213's `check_fate_reader_v2_export_ui.py` is re-run on the merged tree too, because the two changes
share the foot of the same page and the same boot path: closed 50423 bytes, one axis open 55842,
collapsed back to 50423.

**No Python changed** *when this section was first written*. The two-step comparison above is the
exception and says so: it added `analysis` / `analysisAvailable` to `POST /api/compare` and the new
`POST /api/compare/analysis`. Calculation, interpretation, composition and every table are still
exactly what shipped before.

## Hỏi đáp với AI in `READING_STRUCTURE_V2` — the fourth capability the cutover left behind

The owner asked for the AI question box to be *put back*, below the reading and **before** the PDF
export, with a bigger text box, a control to enlarge it, and MasterBuilder's voice engine so a
question can be spoken instead of typed.

Nothing had been turned off. `POST /fate_reader/api/chat`, `llm.answer_question`,
`POST /fate_reader/api/voice`, `llm.format_dictation`, `POST /fate_reader/speech/token` and the
`ai` / `voice` flags on `/fate_reader/config` were all working the whole time, and are unchanged by
this work. The controls that called them lived in `fate_reader/index.html`, and with
`FATE_READER_READING_STRUCTURE_V2` on **nobody is served that page**.

That is the same failure as saved profiles (#212), the PDF export (#213) and the comparison (#214),
and this is its fourth instance, so the rule stated there stands with one more data point behind it:

> **A presentation cutover removes every capability whose only controls lived on the page it
> replaced, and no check that asks whether the endpoints work can see it.**

### What a reader gets back, and where

At the **foot of the reading**, after Phần 3 and the *Độ phù hợp* block, and **above** *Lưu lại &
chia sẻ*: you ask about a reading while it is still open, and you export once you are finished. The
ordering is the instruction, and `check_fate_reader_v2_chat_ui.py` asserts it with
`compareDocumentPosition` rather than trusting the markup.

| Block | Id | What it does |
| ----- | -- | ------------ |
| Section | `#frv2-chat` | Hidden unless `/fate_reader/config` reports `ai` **and** a chart is on screen |
| Log | `#frv2-chat-log` | The turns. Answers are split on blank lines into `<p>` written with `textContent` |
| Question box | `#frv2-chat-input` | A **textarea** (`rows="3"`, ≥ 5.5rem, 16px), not the one-line input V1 had |
| Enlarge | `#frv2-chat-expand` | Maximises the conversation into `#frv2-chat-fs` |
| Voice | `#frv2-chat-talk` | Hidden unless `/config` reports `voice`. Runs the shared dictation engine |
| Recording HUD | `#frv2-chat-wave`, `#frv2-chat-transcript` | The engine's waveform and live transcript |
| Status | `#frv2-chat-status` | One line, `role="status"` — the only announced surface |

### The decisions worth keeping

- **Two gates, not one.** The section is gated on `ai` and the microphone on `voice` (Speech *and*
  the model, because the transcript is tidied by the model before it is used). A deployment with the
  model but no Speech therefore shows a working chat with no microphone, rather than a microphone
  that can only fail. That is the platform degradation rule applied to one panel.
- **Speaking and typing put the same thing in the same box.** Dictation never sends. It fills the
  textarea, so a misheard word is visible and editable before anything reaches the model — a voice
  path that sent straight to `/api/chat` would make a mishearing unrecoverable. The fill goes through
  `execCommand("insertText")` over a full selection so it lands on the browser's **undo stack**: a
  dictation that overwrites a half-typed question is one ctrl/cmd-Z (or an iOS shake) from being
  restored, which assigning `value` would destroy.
- **A failed tidy keeps the words.** If `POST /api/voice` is unavailable the **raw transcript** goes
  into the box and the status says so. Losing a minute of speech because a formatter was down is the
  one outcome dictation must not have.
- **The maximised view moves the conversation; it does not clone it.** `#frv2-chat-group` — log,
  textarea, HUD and buttons — is physically re-parented into `#frv2-chat-fs` and put back on close,
  the same technique as MasterBuilder's full-screen instruction editor and for the same reason: a
  duplicate would need its own textarea, its own log and its own live dictation, and the two copies
  would disagree the moment either was used. The check asserts there is exactly **one**
  `#frv2-chat-input` in the document while maximised, and that what was being typed survives both
  directions.
- **The overlay reuses `.frv2-sheet`**, so it inherits the `--safe-top` / `--safe-bottom` insets that
  a fixed, full-screen surface has to own itself. It is also closed by `screen()`, so leaving the
  reading can never strand the conversation inside a hidden overlay.
- **A conversation belongs to one chart.** `renderReading` compares `exportKey()` with
  `state.chatKey` and resets the log and the history when it changes, so another person's questions —
  and their answers — cannot be carried into a new reading.
- **The model's answer is displayed, never executed** — and its `**bold**` is *rendered*, not shown.
  The model writes light markdown whether or not it is asked to, and a reader who was promised an
  easier read should not have to look past its punctuation. Each paragraph is built from
  `createTextNode` and `<strong>`, never `innerHTML`, so rendering emphasis costs nothing in safety;
  the check asserts no other element survives inside an answer **and** that no `**` pair is left on
  screen. An unbalanced run of markers is passed through untouched, because guessing where an
  unclosed emphasis was meant to end would silently restyle text the model did not mark.
- **Enter sends only where Enter is not the newline key.** On a coarse pointer the on-screen Enter
  *is* the new-line key and there is no Shift to hold, so there it types a line break and **Gửi**
  sends. A phone that submitted on Enter could not write the second line of a question at all.

### The voice engine is shared, not copied — `webapp/static/js/dictation.js`

"Toàn bộ engine voice to text lấy từ Master Builder" is implemented literally: MasterBuilder's
recogniser was **moved** to `webapp/static/js/dictation.js` and both apps now create a dictation on
it. Fate Reader did not grow a second copy, and MasterBuilder no longer holds a private one.

The reasoning is the platform's own, one layer up. `speech_pool.py` exists because four apps each
read `AZURE_SPEECH_KEY` themselves, so one dead resource silently took the voice out of all of them
and each reported it as a local failure. A browser-side copy per app has exactly that shape: the
AirPods handling, the token re-mint and the language identification would be fixed in one app and
stay broken in the others. V1's `fate_reader.js` already carried a partial, drifted copy of this
engine (no waveform, no live transcript, no headset preference), which is what that drift looks like.

Everything the engine learned expensively is now in force for both apps: the ~10-minute Azure token
**re-minted every 4 minutes** so a long dictation is not dropped mid-sentence; continuous
Vietnamese/English identification with the dominant language weighted by how much was said in each;
the headset preferred over the handset microphone and switched *during* a dictation; the scrolling
waveform (`WAVE_BAR_COUNT` 56, `WAVE_HISTORY_MS` 4000, `WAVE_FULL_SCALE_RMS` 0.25); and the interim
hypothesis shown live but never pushed into the finalised chunks. `masterbuilder.md` documents those
properties in full and remains their reference.

What the engine deliberately does **not** own: what the words are for (a task instruction there, a
question here), the copy on the button and in the status line, and whether the capability may be
offered at all. Each app passes its own `text()`, its own elements and its own `onFinal`.

### The guard — `tools/check_fate_reader_v2_chat_ui.py`

Playwright, dev-only, against a server with `FATE_READER_READING_STRUCTURE_V2=1` (and
`FATE_READER_NEW_FRAMEWORK=1`, or the overview answers `409 activePipeline: OLD_REPORT`). It drives
the real page: absent on the doorway, present at the foot and above the export, the box is a
`<textarea>` ≥16px and materially taller than a slot, a real question reaches `/api/chat` with the
chart and the history and renders as text, a follow-up carries the earlier turns, maximise moves the
one box and keeps its content, **every run of text in the maximised overlay clears 4.5:1 against the
colour actually painted behind it** (case 4b — see the section below), and — with Chromium's fake
audio device and `--use-fake-ui-for-media-stream` — pressing **Nói** mints a token, starts
recognition, raises the waveform and the transcript, and pressing it again stops cleanly.

`tools/check_masterbuilder_talk.py` is its twin on the other side of the shared engine, and asserts
the one thing a silent dictation must do there: report "no speech" **without** posting to
`/api/format`, so an empty transcript can never overwrite the instruction box.

Re-run on the merged tree: `check_fate_reader_v2_export_ui.py` (closed 54686 bytes, one axis open
59438, collapsed back to 54686), `check_masterbuilder_layout.py`, `check_masterbuilder_loading.py`
(0 requests reached the network) and `check_masterbuilder_paint.py` (loading screen on glass 1915ms
before the stylesheet) all pass.

**No Python changed.** No route, no model call, no schema and no calculation: this is a control
coming back onto the page a reader is actually served, and a recogniser moving one folder up.

## Speaking the birth date into the form — `birth_speech.py`

Filed in Vietnamese: *"Thêm tính năng nhập ngày, tháng và năm sinh bằng giọng nói khi người dùng tạo
lá số, tương tự chức năng voice picker trong tool hiện tại, để người dùng không phải nhập thủ công."*
Add voice entry for the birth day, month and year on the chart form, like the voice control already
in the tool, so nobody has to type it.

The form is six values — ngày, tháng, năm, giờ, phút, giới tính — and on a phone it is the slowest
part of getting a chart. Saying *"mùng 6 tháng 5 năm 1987, 10 giờ 30 sáng, nữ"* fills all six at
once.

### It runs on the same engine as Hỏi đáp, and that is the whole of the client

`#fru-voice` sits inside `#fru-form`, above Ngày, and creates a second `window.Dictation` on
`static/js/dictation.js` — the shared recogniser documented in the section above. Same waveform,
same live transcript, same token re-mint, same headset preference, and the HUD reuses the chat's
`.frv2-chat-wave` / `.frv2-chat-transcript` classes rather than declaring a second set of them: two
controls on one page drawn from two stylesheets is how one of them silently stops matching the
other. What differs is only `onFinal` — the words go to a parser instead of to the model.

Two behaviours are deliberate and neither is obvious:

- **It fills, it never submits.** The values land in the boxes with a brief `.fru-field-voiced`
  highlight and the reader presses *Lập lá số* themselves. A misheard digit that cast a chart on its
  own would be discovered one wrong reading later, which is far more expensive than one glance.
- **A field nobody mentioned is left alone.** Saying only *"năm 1990"* corrects the year and leaves
  a day already typed intact, so voice is a way to *edit* the form and not only to fill it from
  empty.

If the parse comes back with nothing, or with ngày/tháng/năm incomplete, the transcript panel stays
on screen and the status line names what is missing. Losing the words is the one outcome a
dictation feature must not have — the reader can always read what was heard and type the rest.

### Rules first, the model only for the gaps — and why that decides the capability flag

`birth_speech.parse()` reads the transcript deterministically (`parse_rules`) and asks luna
(`llm.parse_birth_speech`) **only** for the fields the rules could not see, merging its answer under
theirs — a regex that matched "tháng 5" saw the words, while a model that says 5 inferred them, so
when the two disagree the one that saw the words wins. `source` in the reply says which happened:
`rules`, `rules+llm`, `llm` or `none`.

That ordering is not a latency optimisation. Azure Speech transcribes Vietnamese dates as digits
almost all of the time, and a date is a closed, checkable shape — so the rules are right on the
ordinary sentence, cost nothing, and **keep working when luna is unconfigured or in outage**. Which
means Speech alone is enough for the feature, and folding it into the chat's `voice` flag (Speech
**and** the model) would hide a working control on a deployment that has no model. Hence a third
flag, reported beside the other two:

| `/fate_reader/config` | Needs | Gates |
| --------------------- | ----- | ----- |
| `voice` | Speech **and** luna | the Hỏi đáp microphone — its transcript is tidied by the model |
| `voiceBirth` | Speech alone | the birth form's microphone |
| `speechSdk` | Speech alone | the SDK bundle URL — **relaxed from "Speech and luna"** in the same change, because the form's control needs the recogniser without needing the model, and a control with no SDK to load is a control that cannot start |

### What the rules read, and the four things that are easy to get wrong

`parse_rules` is order-agnostic — the keywords disambiguate — and every value is dropped unless it
falls inside the form's own range, so a misheard "ngày 45" becomes an absent day rather than a
rejected form. Four cases were found by testing and each is load-bearing:

1. **`năm` is both "year" and "five".** In *"tháng năm năm một nghìn chín trăm tám mươi bảy"* the
   first `năm` is the month's value and only the second introduces the year. So `_after_keyword`
   walks **every** occurrence of a keyword, not the first, and accepts the first candidate that
   falls in the field's range.
2. **Each field bounds how many words its value may occupy** — a month is at most two ("mười hai"),
   a year up to eight ("một nghìn chín trăm tám mươi bảy"). Without that, a month read greedily
   swallows the year that follows it.
3. **`trăm` and `mươi` scale the digit immediately before them, not the running total.**
   `chín trăm tám mươi bảy` is 900 + 80 + 7; scaling the total instead turns 987 into 9080, which is
   silently out of range and therefore looks like "nothing was heard".
4. **The number-first hour.** In Vietnamese `10 giờ 30` is half past ten — the hour is the number
   *before* `giờ`, the opposite of every other field. Reading it keyword-first turns it into half
   past thirty. (V1's browser parser learned this too; this is the same rule, server-side.)

Both spoken year forms are handled: the digit run (`một chín tám bảy` → 1987, taken when the phrase
is nothing but unit words, which is the only case where it is unambiguous) and the compound
(`một nghìn chín trăm tám mươi bảy` → 1987). `mùng`/`mồng` introduce a day, including as
`ngày mùng một`; `sáng`/`chiều`/`tối` and am/pm are applied to a 12-hour reading; gender is matched
on whitespace rather than `\b`, because `\b` is ASCII word characters and a trailing diacritic
(the `ữ` in `nữ`) defeats it. English keeps a month-name/`M/D/Y` path of its own and the
Vietnamese day-first numeric read is skipped for it, so `5/6/1987` is June 5th in English and May
6th in Vietnamese rather than whichever branch ran first.

### The guard — `tools/check_fate_reader_v2_birth_voice.py`

Playwright, dev-only, against a server with `FATE_READER_READING_STRUCTURE_V2=1`. Every part of this
feature can pass its own test while the feature is dead — the parser has unit cases, the endpoint
answers a POST, the recogniser is the shared engine with its own checks — and the control can still
be wired to nothing, hidden behind the wrong flag, or writing into inputs that no longer exist. That
is exactly how the chat, the saved profiles, the PDF export and the comparison were each lost across
a cutover with every endpoint still green.

So it **speaks into the browser for real**: the check synthesizes *"Ngày 11 tháng 8 năm 1990."* with
the platform Speech pool (`speech_pool.synthesize`, 16 kHz 16-bit mono PCM) and launches Chromium
with `--use-file-for-fake-audio-capture`, so the page hears a genuine Vietnamese sentence, recognises
it through Azure, posts it to `/api/voice/birth` and fills the boxes. It then asserts ngày/tháng/năm
hold 11/8/1990, that **no** `/api/chart` went out and the page is still on the form.

The spoken date is deliberately **not** the form's default 6/5/1987, and the check asserts that
before it starts: speaking the value already in the boxes would let a completely dead control pass,
because the assertion would be comparing the defaults with themselves. With Speech unavailable the
fill case is skipped and the silent-device case runs instead — nothing posted, nothing written —
and with `voiceBirth: false` the check asserts the control is correctly *absent*.

One trap it walked into first: `onStatus` and the parse write to the same status node, so waiting
for "the status line has text" is satisfied by the engine's own "recognition stopped" message and
the form gets read before anything is filled. It waits for the `/api/voice/birth` request itself.

## The maximised Hỏi đáp was unreadable — a dark card under a light page's ink

Reported in Vietnamese, and the whole bug is in the sentence: *"Mục hỏi đáp với AI phóng lớn ra bị
vầy, không thấy gì cả"* — enlarge the AI Q&A and you cannot see anything at all. The screenshot
showed the overlay open, the reader's own questions perfectly crisp in their white bubbles, and the
answers between them simply **absent**.

They were not absent. They were rendered, correct, the right length, and **the same colour as the
card behind them**.

### The cause: a token that belongs to the other page

`.frv2-sheet-card` — the overlay's surface, shared by the maximised chat and the method sheet — was
painted from `--fr-bg` and `--fr-line`. Those are **V1's dark audit tokens**, defined in
`fate_reader.css` on a page `fate_reader_v2.css` is *never served with*. `user_reading_v2.html` is
the only template that loads this stylesheet, and it loads `fate_reader_user.css`, whose palette is
`--fru-*` and is declared on `.fru`, not `:root`.

So `--fr-bg` resolved to nothing and the hard-coded fallback won:

| | Before | After |
| - | ------ | ----- |
| Card background | `#14161a` (dark) | `#ffffff` |
| Answer text on it | `#16181d` — **1.02:1** | **17.76:1** |
| Section title on it | **1.02:1** | 17.76:1 |
| Reader's own question | 16.71:1 | 16.71:1 (unchanged) |

Two decimal places apart from its own background. The reader's questions survived because
`.frv2-chat-msg-me` carries its own light `--fru-bg-soft`, which is precisely why the overlay read
as *"working, with the answers missing"* rather than as a broken panel — and why it shipped.

### Why nothing caught it, and what now does

**An undefined custom property is not an error.** `var(--fr-bg, #14161a)` is perfectly valid CSS
that quietly means "dark" forever, so there is no console warning, no failed request, no exception
and no visual difference in any check that inspects the DOM instead of the pixels. Every existing
case in `check_fate_reader_v2_chat_ui.py` passed on the broken build — including case 4, which
proves the conversation was *moved* into the overlay. It was. You just could not read it.

So the guard gained **case 4b**: while maximised, it resolves each run of text against the colour
actually painted behind it — walking up ancestors to the first opaque background, because the answer
bubble has none of its own — and holds all four (answer, question, title, question box) to the
4.5:1 WCAG AA floor. Verified in both directions: it passes at 17.8:1, and with the old declaration
put back it fails with `the answer is 1.02:1 against its background` while every other case still
reports OK.

> **"It is in the DOM" is not "it can be read".** A presentation bug that leaves the markup correct
> is invisible to every structural assertion; only measuring the rendered colour can see it.

`.frv2-cta` was fixed in the same change and for the same reason. It is the method sheet's only
control, and its border came from that same undefined `--fr-line` — a white line that *looked*
right only because the card behind it was wrongly dark. Correcting the card without it would have
traded an unreadable close button for an invisible one.

The remaining `--fr-*` fallbacks elsewhere in `fate_reader_v2.css` are the same latent slip on
surfaces outside this one and are deliberately left alone here; the rule to apply when touching them
is simply that **this stylesheet has only ever been served to a light page, so `--fru-*` is its
palette.**

**No Python changed**, and no markup: two CSS declarations and one new browser assertion.

## Synthesis priority — what defines a domain, and what only modifies it (`synthesis_roles.py`)

The engine could identify the relevant factors and could not say what **job** each one performed. So
a secondary modifier could lead an interpretation while the structure that actually defines the
domain sat underneath it, or vanished.

The canary, on the reference fixture (nữ, 06/05/1987, 10h, viewing 2026): Quan Lộc holds **Tử Vi
(Vượng) + Thiên Tướng (Vượng)**, and the Career reading was led by *Suy tại Quan Lộc*, *Tử tại Thiên
Di* and *Bệnh tại Nô Bộc* — three Tràng Sinh stages — concluding "Công việc hợp giữ và tinh chỉnh
hơn là mở rộng gấp." The resident structure barely participated in the mechanism a reader was given.

### The cause: the engine only fires a resident-star rule for Mệnh

`PR_STAR_AT_MENH_<code>_v1` fires for Mệnh and for nothing else, so **outside Mệnh no firing carries
the resident chính tinh at all**. The ranker was not preferring a modifier over a core; there was no
core in front of it to prefer. Every attempt to fix this by re-weighting the ranking would have been
tuning a comparison against a candidate that was never in the list.

### The fix: a role, then a lead-eligibility gate

`synthesis_roles.py` gives every synthesis input one of nine roles — `DOMAIN_CORE`,
`STRUCTURAL_CORE`, `REINFORCER`, `COUNTERBALANCE`, `TRANSFORMATION_MODIFIER`, `EXPRESSION_MODIFIER`,
`TIMING_MODIFIER`, `CONTEXT`, `EVIDENCE_ONLY`. The role is **not** a good/bad score; it answers "what
job does this factor perform?", and it is derived from what the engine already publishes — rule
scope, firing kind, star kind, brightness, Tuần/Triệt, tứ hóa, Tràng Sinh — never from a written list
of star names. A list of names would have been doctrine smuggled in as code, and it would have gone
stale the moment a rule changed.

`domain_core_firings()` rebuilds the missing resident-core firing **from the same approved rule
content**, and `product_synthesis` injects it only when the provisional lead is not already a core.
That gate is what keeps this from becoming "main stars always win", which §10 of the brief
explicitly forbids:

- **Mệnh is untouched** — it already fires a core.
- **A VCD palace is untouched** — `domain_core_firings()` returns nothing, so nothing is invented.
- **A rule that genuinely redefines the domain can still lead**, carrying a named `lead_reason`.

Each axis and palace now stores the base-thesis contract — `base_structure`, `lead_role`,
`lead_reason` — so the thesis is derived from the base structure and the modifiers change it, rather
than a modifier being chosen first and the structure appended afterwards.

### It is also the *only* place a role is decided — and that took a second pass

Shipping the roles did not by itself make the codebase agree about them, because a second answer to
the same question was already in circulation: `ProductRule.is_modifier`. The two are not the same
question. `is_modifier` is **structural** — this firing carries `modifies` and cannot stand on its
own — while a role is **semantic**: does this factor define the domain, or only colour how it shows.
They differ for exactly two scopes: `NATAL_TU_HOA` and `TRANG_SINH_STAGE` stand alone structurally
(`PR_TRANG_SINH_DUONG_v1.is_modifier` is `False`) while being modifier roles.

`deep_interpretation` was asking the structural one and calling the answer "substantive", which is
how a section came to be built out of nothing but modifiers while looking complete from inside that
layer (see *Composition vs causal modification* above for what that cost). Both questions now live
here under names that cannot be confused:

| Ask | Function | Means |
| --- | -------- | ----- |
| structural | `is_attached(f)` | carries `modifies`; may not be published beside the others. `ATTACHED_SCOPES` records the scopes |
| semantic | `is_modifier_role(f)` | colours a domain rather than defining it — wider, by those two scopes |
| semantic | `is_evidential(f)` | says something about *this* chart; false for a frame, the Âm Dương profile and methodology |
| ordering | `evidential(firings)` | the evidential firings, **cores first** |

An import-time check refuses the one combination that would be a contradiction rather than the benign
asymmetry above — an attached scope that is not a modifier role — so the two can never drift into
disagreeing about direction. `deep_interpretation`, `product_synthesis`, `topic_narrative`,
`reading_v2` and `product_crosscheck` all ask by name; none re-derives.

`bind_domain_cores(chart, palaces, firings)` is the second half: it adds each palace's resident
`DOMAIN_CORE` to a section's firing set, and the deep layer calls it **before** deriving anything, so
a mechanism, a relation or a tension can no longer be composed for a palace whose defining structure
was never handed to it. `has_domain_core(chart, palaces)` is the matching question a check asks
instead of keeping a list of exempt sections.

Career and the Quan Lộc drill-down now read `base_structure = "Tử Vi (Vượng) + Thiên Tướng (Vượng)
tại Quan Lộc"`, `lead_role = DOMAIN_CORE`, and the old thesis appears where it belongs, as
*"Cách biểu hiện có điều kiện: công việc hợp giữ và tinh chỉnh hơn là mở rộng gấp."*

**Tật Ách is vô chính diệu and must stay that way.** It reports `base_structure` empty and
`lead_reason` "vô chính diệu — no resident chính tinh; read through borrowed stars and modifiers",
and its three conclusions (energy retention, stress accumulation, environment sensitivity) survive.
A hierarchy that forced a resident core everywhere would have destroyed the one palace that has none.

### The bug the brief did not predict

`synthesize_axis` sorted candidate leads by **palace order before rule specificity**, so injecting a
core at a non-first palace still lost to a modifier at an earlier one — the fix would have appeared
to work on the fixture and silently failed elsewhere. It was caught by the cross-chart sweep, not by
the fixture, at 7 offending charts. A `core_rank` term after the on-axis term fixes it while keeping
"wealth opens on Tài Bạch" true when the core is there.

### Verification — `python webapp\tools\check_fate_reader_synthesis_priority.py`

**26 checks**: every failure detector of §37 (a Tràng Sinh stage leading while a core exists,
brightness or Tuần/Triệt leading without a base tendency, tứ hóa floating without a target,
`PALACE_DOMAIN` leading over substance, a VCD palace given resident stars, one factor rendered as
two independent sides of a tension), the Career/Quan Lộc canary, the **composed-core canary** below,
the VCD Health non-regression, and a 30-chart sweep. That sweep is the part worth keeping:
**core-led 373, modifier-led 35, 0 of them unjustified**. Modifier-led is deliberately *not* required
to be zero — a modifier may lead, it may just never do so anonymously.

`fate_reader_priority_audit.py` writes the §36 per-section audit (base structure, every factor by
role, and `lead_reason`) so a reviewer can inspect **why** a thesis exists. Its output is build
output, not source, and is git-ignored.

**Semantic freeze holds.** `semanticSnapshotId` is bit-identical before and after, and PatternMatch,
PeriodRef, the canonical components, the rule registry and content ownership are unmoved: only the
downstream ordering changed. Regression: reading_v2 **83/83**, user_reading **64/64**,
deep_interpretation **26/26**, the engine invariance suite green.

## Two cores, composed — identity × embedding

A domain core and a structural core answer **different questions**, and the first pass treated them
as rivals for one slot:

| Role | Question | Example on the reference fixture |
| ---- | -------- | -------------------------------- |
| `DOMAIN_CORE` | what is this domain's intrinsic mechanism? | Phá Quân (Đắc) resident at Phu Thê |
| `STRUCTURAL_CORE` | how strongly, and in what way, is this domain embedded in the life? | Thân cư Phu Thê |

Neither outranks the other. When both are present they are **composed**:

```
DOMAIN IDENTITY  ×  STRUCTURAL EMBEDDING  →  PRIMARY THESIS
```

### The gate was asking the wrong question, and the cost was not an ordering

The rebuild gate above read *"is the provisional lead already a core?"* — and a `STRUCTURAL_CORE` in
the lead answered **yes**. So at Phu Thê the resident Phá Quân was never admitted to the candidate
set **at all**. This is worth stating precisely, because it is not the defect it looks like: the
domain core was not ranked second, it was absent. The drill-down told the reader that the marriage
palace is central to this life and never told them what kind of relationship mechanism the chart
carries — an answer to "how much does this matter" standing in for "what is it".

The gate now asks for a **domain** core. Both cores enter, and `SCOPE_PRIORITY` — which already puts
`SCOPE_STAR_AT_MENH` ahead of `SCOPE_THAN_CU` — composes them identity-first with the embedding
immediately after. On an axis, a `core_order` term inside the core band does the same job, because
otherwise the order fell out of *palace position* and an embedding on an earlier palace became the
thesis of a domain defined somewhere else.

    lead_role   : DOMAIN_CORE+STRUCTURAL_CORE
    lead_reason : domain core defines the mechanism; structural core sets how central it is in the life
    base        : Phá Quân (Đắc) tại Phu Thê
    embedding   : Thân cư Phu Thê

    Cung Phu Thê — bạn đời và quan hệ đôi lứa. Thiên về đổi mới và làm lại; cần một cái neo dài
    hạn để tích lũy không bị ngắt. Quan hệ bạn đời trở thành trục quan trọng, ảnh hưởng rõ tới các
    mặt khác. Cách biểu hiện có điều kiện: quan hệ gần đang ở nhịp bồi nền, chưa nên thúc quá nhanh.

`sr.COMPOSED_CORE` is a value of `lead_role`, never of a *firing's* role — no single factor is both
an identity and an embedding — so it sits outside `CORE_ROLES` and membership is tested with
`sr.is_core_lead()`. `structural_embedding` joins `base_structure` on the axis, palace and period
contracts, because the two answer different questions and a single field would have made them
compete again.

**A section is only reported as composed when it actually contains both halves.** The career axis
inherits Mệnh–Cục, a structural core sitting on Mệnh, which is off-axis for career and never reaches
the prose; labelling that a composition would have recorded a contract the reading does not honour
and excused the axis from naming a reason. The test therefore runs over the axis's *on-axis*
substantive inputs, and check 19 asserts the converse — that no section claims a composition it does
not contain.

Nothing anywhere names Phá Quân or Thân cư: any palace holding both a resident chính tinh and a
structural rule composes the same way, and Mệnh (chính tinh × Mệnh–Cục) now does.

## Period hierarchy — domain first, modifier second

A đại vận had the identical defect one layer down, and it was louder, because the current decade card
is on the arrival payload. The engine fires a resident-star rule only for Mệnh, so a decade running
on Điền Trạch had **no** `DOMAIN_CORE` among its inputs and the most specific thing left was the Tứ
Hóa sitting there. The card opened:

> Hóa khí này đưa thêm ma sát, sự dính mắc và chi phí công sức vào lĩnh vực mà nó rơi vào.

which tells a reader how a domain is modified before telling them which domain it is.

Both period paths now rebuild the resident core from the same approved content —
`product_synthesis.synthesize_period` (the period record) and `topic_narrative.plan_period` (the card
face; they are genuinely two paths and fixing one would have left the other) — and
`TPL_PERIOD_DOMAIN` states what the decade is about **in life terms** before anything else, using
`PALACE_FRAME`'s existing purpose copy rather than a second answer to "what is Điền Trạch about".
Timing and transformation modifiers are then demoted to conditions, exactly as on an axis.

    Giai đoạn hiện tại xoay quanh nhà cửa, chỗ ở và tài sản giữ lâu. Trọng tâm nghiêng về chiều tri
    thức và phân tích… Cách biểu hiện có điều kiện: lĩnh vực này có thêm chiều chuyên môn và uy tín…

`PeriodInterpretation` carries `domain_palace`, `base_structure`, `structural_embedding`,
`lead_role` and `lead_reason`, so a period's thesis is inspectable on the same contract as an axis's.

## 1.4 — the same flank, said twice (§23)

The engine approves a flank twice: once keyed on the palace (`… tạo thế giáp tại cung Thiên Di
(Ngọ)`) and once on the branch underneath it (`… giáp địa chi Ngọ`). Both are canonical, and 1.4
listed both — **six lines for three structures**, the second three adding nothing a reader can act
on.

`structure_gloss.palace_flank_index()` keys on the **star pair as well as the branch**, and
`restates_palace_flank()` names the palace whose line already said it. `user_reading._structure_claims`
drops the restatement from level 2. It is a duplicate *representation*, never a duplicate meaning:
both spellings stay in `trace.claimIds`, and the surviving line names the identical stars, geometry
and place. `restated_structures()` reports what was suppressed, because "we render this once" and
"we lost one" look identical from the outside.

`FLANK_AT_BRANCH_RESTATED` — the earlier, softer answer of labelling the duplicate — is kept, because
a branch flank whose palace twin is *not* in the same list is still a restatement worth wording as
one. That is a different case from a duplicate.

## 1.5 — a longitudinal synthesis, not a count (§24)

1.5 carried the number of đại vận, which one is current, one chrome line and the note. All true, and
none of it an answer to *what changes across these phases*.

`deep_interpretation.rhythm_arc()` takes the current phase plus the one either side — on the
reference chart the 23–32 → 33–42 → 43–52 the brief names — and states the movement: a head sentence
naming the three phases and the domain each is centred on, then one line per phase quoting that
phase's own approved theme after a colon. (After a colon, not spliced into the middle of a sentence:
a theme is a complete approved sentence, and `rhythm_lines` already documents what splicing does to
one.) Nothing is inferred about *why* a phase changes, which would be prediction.

Two details are load-bearing:

- **Each phase's theme is now its domain core**, because `_period_theme` reads
  `synthesize_period(...).summary` and that summary now comes from the rebuilt core. Before the
  period fix, every decade's "theme" was a Tràng Sinh sentence — *"Lĩnh vực này đang vào guồng…"* —
  so the comparison compared phases of a cycle rather than areas of a life.
- **The arc's head sentence is written ahead of the timeline chrome**, because `cards.collapse` keeps
  whole sentences from the front and drops them from the back. Behind the chrome it existed only in
  the opened body, which would have left the *glance* at 1.5 saying how many periods there are and
  nothing about what moves between them.

## §31 — "early" and "mature" were a claim nobody made

`_development` turned every structure's approved risk half into an *early expression* and its
positive half into a *mature* one, on every chart:

> Ở biểu hiện sớm, {subject} dễ nghiêng về: … Khi cấu trúc này được dùng chín hơn, …

Having the two halves does not license that. It is a claim about development over time, and no
approved rule on this ruleset makes one. `MATURATION_LICENSED_RULE_IDS` is the socket for a rule that
does — **empty today, and that emptiness is the finding** — and `maturation_licensed()` also accepts
a temporal layer that genuinely supports the transition (§31B). Absent both, `TPL_BALANCE_PATH` says
*Ở mặt dễ mất cân bằng … Ở mặt biểu hiện thuận …*: the two halves are two ways the structure
expresses, which is what the two halves are.

The word *trưởng thành* still appears once in the reading, inside `PR_YIN_YANG_*`'s own
`luan_giai_vi`. That is approved doctrine quoted verbatim, not language this layer composed, and the
audit counts the two things separately so one is never mistaken for the other.

## §34 — the export runs in the order the decades happen

The page is a timeline the reader taps, so the arrival payload carries the đại vận they are *in* plus
the year, and every other decade arrives as a `period-card` node opened off the track. Flattened in
payload order the PDF read **current đại vận → 2026 → 13–22 tuổi**: from the present, to the year,
then back into the reader's teens — confusing on a page you cannot tap.

`user_pdf.sections_v2` now merges the đại vận cards with the đại vận nodes, sorts them on their
section number, and writes 3.2 after all of them:

```
3.0 timeline → 3.1 Đại vận → 3.1.1 … 3.1.8 (current highlighted in place) → 3.2 Lưu niên → 3.3 Lưu nguyệt
```

Verified by extracting text from the rendered 50-page file, not just from the section model. Lazy
loading on the page is untouched — this is the export, where the only sensible order is chronological.
`_number_key` parses the number into a tuple of ints, because sorting the strings puts `3.1.10`
between `3.1.1` and `3.1.2` and lands the tenth decade in the reader's twenties.

## The §41/§42 review package — `fate_reader_synthesis_review_package.py`

Writes the twenty-one artifacts §41 names into `.synthesis_priority_package/` at the repo root
(build output, git-ignored): the per-section priority audits, the fixture before/after, the period
and annual audits, the duplicate-structure, life-rhythm, development-language and PDF-ordering
audits, the cross-chart sweep, the semantic diff, the regression results, `findings.json` and
`verdict.json`. Every artifact is **measured** by calling the shipped code paths, so a file that
disagrees with the product is a file that caught something.

`fate_reader_synthesis_screenshots.py` takes the §42 shots at **390px** against a running server and
captures, beside each image, the text the card is actually showing — a screenshot proves a layout;
the captured text is what proves the reading changed.

**A known failure is recorded rather than omitted**: `check_fate_reader_domain_projection.py` fails
with 49 unanchored lines on 2.5's health vocabulary. Measured identical on the parent commit through
a clean worktree, so it is pre-existing and outside this pass; it is in `findings.json`.

## 1.4 read bottom-up — the architecture tier, and an order that was an accident of ASCII

The instruction: *"hiện app đang bắt đầu quá nhiều từ các cấu trúc cục bộ như Kình–Đà giáp,
Khôi–Việt giáp, Không–Kiếp giáp, trong khi chưa giúp người dùng nhìn thấy kiến trúc chính tinh lớn
của toàn lá số"* — and read 1.4 as a hierarchy: **kiến trúc lớn → cấu trúc cục bộ → modifier**.

### The root cause is one `sort` key, and it was never a decision

1.4's order came from :func:`composition.CompositionContext.claims_for`:

```python
out.sort(key=lambda c: (c.kind, c.text_vi, c.claim_id))     # composition.py
```

`kind` is the **internal ontology enum name**, so the section was ordered alphabetically by an
identifier no reader will ever see:

```
DESCRIPTIVE_CONFIGURATION  <  FLANKED_BRANCH  <  PALACE_STATE  <  PATTERN  <  STAR_FAMILY  <  VOID_POSITION
```

`D` sorts first, so **every chart the app has ever produced opened 1.4 with a per-pair giáp
geometry**, and the branch-level restatement of that same giáp (`FLANKED_BRANCH`) came second. The
reference chart opened on *"Kình Dương – Đà La tạo thế giáp tại cung Thiên Di (Ngọ)"* and never said
what the chart is built out of. Nothing chose that; it fell out of the alphabet, which is also why
it was never going to correct itself.

The other half is that the whole-chart architecture **could not** appear. The two chính tinh sets
are `STAR_FAMILY`, which is `DIAGNOSTIC_ONLY` (`reportability.CONCEPT_OVERRIDES` and
`DEFAULT_BY_ONTOLOGY`), and `RELEVANCE_POLICY_S27` withholds standing approval from star families.
They are detected on every chart and filtered at `section4.py` and again at `composition.py`.

### Position, not presence — the constraint that shaped the whole design

`SAT_PHA_THAM_FAMILY`'s own registry note is the reason this is not simply "un-gate the star
families":

> *"Phát hiện quan trọng nhất của S2.5: một phép dò đúng trên MỌI lá số không phải một phép dò."*

Sát Phá Tham are in tam hợp on **every** chart by construction. "This chart has Sát Phá Tham" is
information-free, and an architecture block that announced it would be exactly the non-detector that
note warns about. What varies chart to chart — and what the brief actually asks for — is **where
each set sits**: which system holds Mệnh, which holds the Mệnh–Quan–Tài tam hợp, what answers from
Thiên Di, where Thân falls, and how far each set reaches across the board.

### `architecture.py` — a downstream read model, not a new detector

`MajorChartArchitecture` follows `foundation.NatalFoundationContext`'s shape: a frozen dataclass of
facets that hold **fact ids, never copied values**, built by a pure function over `chart`, uncached
(one pass over placement facts the snapshot already built; a separately-keyed cache is a second
thing that can disagree with the chart).

Four limits are load-bearing, and each answers a line of the brief:

| Limit | How it is enforced |
| ----- | ------------------ |
| Recreates no calculation | Placement from `canon.star_position_facts`; the tam hợp and xung chiếu are read off the palace objects, which already carry `tamHopPalaces` / `xungBranchName`. No geometry is re-derived. |
| Mints no membership | Sets are read from `patterns.DEFINITIONS` (the existing `_chinh_tinh_group` records), so a star cannot belong here to a set it does not belong to there. |
| Invents no fourth set | Liêm Trinh, Cự Môn and Thái Dương belong to no declared set. They are named individually with **no** set, and recorded in the `unassigned` facet. |
| Never says *cách* | Every rendering says **bộ** — a set of stars. The ontology classification is untouched: `STAR_FAMILY` stays `STAR_FAMILY`, still `DIAGNOSTIC_ONLY`, and nothing was reclassified to a named cách. |

It states no verdict, the same limit `structure_gloss` already works under: geometry and place. Its
`completeness` is `FACT_ONLY` on every chart, deliberately — every statement it supports is a
placement, and no placement carries a sourced *meaning* on this ruleset. `COMPLETE` would claim an
interpretation layer that does not exist.

One rendering subtlety worth keeping: a seat can hold one star that is in a set and one that is not
(Thái Âm – Thái Dương at Mệnh). The suffix is then *"có sao thuộc bộ …"* rather than *"thuộc bộ …"*,
because the shorter form quietly enrols Thái Dương in a set the registry never puts it in.

### The tiers replace the accident — `user_reading._STRUCTURE_TIER`

```
1  kiến trúc lớn      MajorChartArchitecture
2  cấu trúc cục bộ    PATTERN → STAR_FAMILY → PALACE_STATE → DESCRIPTIVE_CONFIGURATION
3  modifier           FLANKED_BRANCH → VOID_POSITION
```

The sort is **stable**, so within a tier the existing claim order is untouched: this changes what
leads 1.4 and removes nothing. Tứ Hóa, Tuần/Triệt, độ sáng, Tràng Sinh and Không/Kiếp keep exactly
the roles they had — brightness rides along on the star it belongs to, and Tuần/Triệt stay tier 3.

The architecture lines are prepended into the **same** `items` / `entries` the page, the payload and
the PDF all read, rather than shipped as a fourth parallel field, so the three surfaces cannot open
the section with different sentences. `patternOverview.architecture` carries them separately for
anything that wants the tier on its own.

> **This section is history from here to the end of the "Named configurations" table.** The tiering
> below is still exactly what runs, but the architecture tier no longer *opens* 1.4 — it is now the
> evidence under a synthesis. See [1.4 is a synthesis, not a
> catalogue](#14-is-a-synthesis-not-a-catalogue--architecture_synthesispy) for what a reader meets
> today.

### 1.4 before and after, on the reference chart (6/5/1987 10h, nữ)

```
BEFORE                                                     AFTER
1. Kình Dương – Đà La tạo thế giáp tại cung Thiên Di (Ngọ) 1. Cung Mệnh (Tý) do Thiên Phủ Miếu –
2. Thiên Khôi – Thiên Việt … tại cung Phu Thê (Tuất)          Vũ Khúc Vượng tọa thủ (thuộc bộ Tử Phủ Vũ Tướng).
3. Địa Không – Địa Kiếp … tại cung Nô Bộc (Tỵ)             2. Cùng tam hợp với Mệnh: Quan Lộc (Thìn) có Thiên
4. Kình Dương – Đà La giáp địa chi Ngọ                        Tướng Vượng – Tử Vi Vượng …; Tài Bạch (Thân) …
5. Thiên Khôi – Thiên Việt giáp địa chi Tuất               3. Đối diện qua xung chiếu là cung Thiên Di (Ngọ)
6. Địa Không – Địa Kiếp giáp địa chi Tỵ                       với Thất Sát Miếu (thuộc bộ Sát Phá Tham).
                                                           4. Thân cư Phu Thê (Tuất) với Phá Quân Đắc.
                                                           5. Trên toàn lá số, bộ Tử Phủ Vũ Tướng nằm
                                                              ở Mệnh và Quan Lộc.
                                                           6. Bộ Sát Phá Tham nằm ở Phúc Đức, Thiên
                                                              Di và Phu Thê.
                                                           7. Bộ Cơ Nguyệt Đồng Lương nằm ở Phụ Mẫu,
                                                              Điền Trạch, Nô Bộc và Huynh Đệ.
                                                           8–13. the six lines on the left, unchanged,
                                                              in tiers 2 and 3
```

The lede moved with it: *"Những bộ sao và thế giáp có mặt trên lá số này"* → *"Lá số này được dựng
trên những hệ chính tinh nào, rồi tới các cấu trúc và thế giáp có mặt."* (It moved once more in the
synthesis pass — see that section.)

#### One sentence per set, and the lint was right to insist

The reach originally shipped as a single line joining all three sets with semicolons. That is
**three or more semicolon-separated rows**, which is exactly the engine's plain-summary shape
`user_copy.is_technical_list` exists to keep out of a reader-facing level — and
`check_fate_reader_user_reading.py`'s check 42 caught it as `technical-list` in
`patternOverview.items[4]`, on all 60 charts of its sweep.

The lint was not being pedantic. The joined form read as a dump *of the board* rather than as a
sentence *about the chart*, which is the precise failure mode this whole section was being fixed
for. One sentence per set, with a Vietnamese `a, b và c` list rather than comma-joined fragments,
reads properly and passes: **0 unexplained hits**.

### 2.x gets context, and cannot become a second copy of 1.4

§3's rule — **one idea has one home** — decides the shape. 1.4 owns the architecture. An axis node
carries `architectureContext`: `MajorChartArchitecture.axis_line()` restricted to *that axis's own
palaces*, under its own label (`ARCHITECTURE_CONTEXT_TITLE`), kept **beside** the axis reading rather
than merged into it. Merging would put the same sentences under two owners and the layout audit
would be right to complain.

On the reference chart the five axes get exactly their own seats, and 2.5 correctly gets **nothing**
because no load-bearing seat lands on Tật Ách:

```
2.1  Mệnh có Thiên Phủ Miếu – Vũ Khúc Vượng.
2.2  Quan Lộc có Thiên Tướng Vượng – Tử Vi Vượng; Thiên Di có Thất Sát Miếu.
2.3  Tài Bạch có Liêm Trinh Vượng.
2.4  Phu Thê có Phá Quân Đắc.
2.5  (none)
```

### Named configurations deliberately **not** added

The brief named four candidates and said not to productionize doctrine without grounding. All four
were audited and **none was added**:

| Candidate | Finding | Decision |
| --------- | ------- | -------- |
| Cự Cơ | No V2 concept. The only rule touching Thiên Cơ + Cự Môn is `CO_CU_MAO_NATAL_KHOA_KY_TRIET_DIEN`, `DISABLED_PENDING_DOCTRINE` since 2026-08-18 for want of an edition-locked source | not added |
| Hỏa Tham | Zero occurrences anywhere in the codebase — not declared, not detected | not added |
| Lộc–Quyền giáp Mệnh | No flank concept. Nearest is `TAM_KY_GIA_HOI_FAMILY`, `PATTERN_FAMILY` / `STATUS_METADATA_ONLY`, never detectable; its children are `TRANSFORMATION_PATTERN`, which S2.6 forbids being `STATUS_ACTIVE` | not added |
| Quân Thần Khánh Hội | Zero occurrences anywhere | not added |

Adding any of them would have meant minting doctrine this ruleset has no source for, which is the
one thing `FR_CROSS_SOURCE_SYNTHESIS_2.1` exists to forbid.

### Semantic freeze holds, and it was measured rather than asserted

`semanticSnapshotId` and `provenanceHash` are **bit-identical** before and after on three charts,
checked by computing them on this tree and again with the change stashed:

```
(6,5,1987,10,nữ)    463fe46fbe7009b7 / 0a16e798eabf3520   identical
(14,2,1990,3,nam)   866a9ea753933519 / 0a16e798eabf3520   identical
(29,11,1975,23,nữ)  6ad8c580695876ee / 0a16e798eabf3520   identical
```

Nothing in the ontology, the registry, the detectors, `reportability` or the claim gates changed.
The whole change is downstream of the claim set.

### The guard — `tools/check_fate_reader_14_architecture.py`

Offline, no server and no model. Six charts, chosen so nothing can be true only of the canary: a
Mệnh held by each of the three sets, a vô chính diệu opposition, a Thân sitting on Mệnh. It prints
1.4 as a reader meets it and asserts the architecture tier leads, that it names the Mệnh **seat**
(position, not presence), that no line says *cách*, that no line carries a verdict word, that the
claim tiers are non-decreasing and no structure renders after a modifier, and that `completeness` is
`FACT_ONLY`.

Asserting the tiering directly is the point: an order that is an accident of ASCII drifts back the
moment an ontology type is added whose name happens to sort early, and nothing would notice.

### Regression

| Script | Result |
| ------ | ------ |
| `check_fate_reader_14_architecture.py` | **6/6 charts** — new |
| `check_fate_reader_user_reading.py` | **64/64**, and check 48's **60/60 charts clean** |
| `check_fate_reader_reading_v2.py` | **83/83** |
| `fate_reader_v2_semantic_freeze.py` | `SEMANTIC_FREEZE_HELD` — `semanticDrift 0`, `canonicalDrift 0` |
| `fate_reader_reading_v2_layout_audit.py` | `READING_V2_LAYOUT_READY_FOR_REVIEW`, 0 orphans, 0 numbering collisions, `patterns` still homed at 1.4 |
| `check_fate_reader_synthesis_priority.py` | 21/21 |
| `check_fate_reader_deep_interpretation.py` | 26/26 |
| `check_fate_reader.py` | passes with `FATE_READER_NEW_FRAMEWORK` **unset**, which is what it asserts |
| `check_fate_reader_board.py`, `fate_reader_priority_audit.py` | pass |
| `check_fate_reader_domain_projection.py` | fails — **and fails identically on baseline with this change stashed**. Pre-existing: *"most of 2.5 is written in health vocabulary :: 49 unanchored line(s) over 14 charts"*. Not touched here. |
| `fate_reader_claim_containment.py` | needs a `final_new_framework.pdf` produced by an earlier step; a missing input, not a result |
| `fate_reader_v2_cutover_acceptance.py` | needs a running server + Playwright; not run offline |

The layout audit is the one worth calling out, because it is what proves 2.x took **context** and
not content: `patterns` is still homed at 1.4 with `orphan: false`, and the audit reports **zero**
orphans and zero numbering collisions across the whole structure.

### Known gaps, recorded rather than closed

- **Three chính tinh belong to no declared set** (Liêm Trinh, Cự Môn, Thái Dương). They render by
  name with no set. Whether the product wants a fourth declared set — *Cự Nhật* is the usual
  candidate — is a doctrine decision with a source requirement, not a presentation one.
- **The architecture tier states placement only.** What a system holding Mệnh *means* still needs a
  named rule, and this ruleset has none — which is why `completeness` is `FACT_ONLY` and why 1.4's
  note (*"không phải xếp hạng hơn kém"*) is still exactly true.

---

## 1.4 is a synthesis, not a catalogue — `architecture_synthesis.py`

The pass above fixed 1.4's *order* and left its *genre* alone. A reader met seven true sentences
about which stars hold which seat, and finished the section knowing where the stars are and not what
the chart is **shaped like**. So 1.4 opened with a reading and the placement lines became its
evidence — and that pass, in turn, left two holes underneath the new shape. The bar is now four
questions a reader must be able to answer after 1.4:

> *"Xương sống của lá số tôi nằm ở đâu? Những phần nào của cuộc đời gắn chặt với nhau? Có lực lớn
> thứ hai hoặc mâu thuẫn đáng chú ý nào không? Điều gì app biết chắc, và điều gì app cố ý chưa
> kết luận?"*

Nothing was deleted at any step: every sentence 1.4 used to open with is still in the payload, in
full, under **Cơ sở kiến trúc**.

### The frame is geometry, and the backbone is the Mệnh trine

```
spine (near) = Mệnh, Quan Lộc, Tài Bạch     facing (far) = Thiên Di, Phu Thê, Phúc Đức
```

Not a choice and not a doctrine. Thiên Di is the palace opposed to Mệnh **by construction**, so its
tam hợp is opposed to Mệnh's member by member, and the two sets are the same palace *roles* on every
chart ever cast — verified identical across the whole probe set. What varies, and what the reading is
about, is which chính tinh systems hold each group and what the approved meanings on them converge
on. That is `architecture.py`'s founding principle restated: **position, not presence**.

The two groups are **not** peers. The spine is the backbone of every chart because Mệnh is where the
chart is read from; Thân is the second structural anchor; the facing trine is third. That order is
geometry and never moves.

### The four rules that keep it honest

**1. Prominence comes from position, never from how many rules exist.** The previous pass chose 1.4's
headline by comparing how many distinct rules had fired on each group and giving the heavier one the
sentence:

> ~~*"Phần đã luận được của lá số dồn về phía Mệnh – Quan Lộc – Tài Bạch…"*~~

That describes **the registry's coverage, not the chart**. Two charts with identical geometry would
have swapped headlines the day a rule was added to one palace. `LEAD_MIN_MARGIN`, `TPL_FRAME_WEIGHT`
and `TPL_FRAME_EVEN` are gone, and the check tool now fails on the strings `Phần đã luận được`,
`dồn về phía` and `sức nặng` so the sentence cannot come back in another shape. Rule counts are
evidence and confidence; they are never importance.

**2. A `STAR_FAMILY` name licenses nothing.** *Tử Phủ Vũ Tướng = quản trị* and *Sát Phá Tham = biến
động* are both doctrine, neither is in this ruleset, and a set name is evidence for exactly one
thing — where its stars sit. The derivation is therefore strictly one-way:

```
geometry says WHERE the approved meanings are   →   the approved meanings say WHAT
```

Every theme comes from `product_synthesis.DIMENSION_THEME`, keyed by a dimension an approved rule
actually declared **on a palace in that group**. Remove the rules and the synthesis empties out,
whatever the star sets are called.

**3. A modifier may modify an architecture. It may never define one.** This is the rule the previous
pass broke, and it broke it in the exact shape the brief names. `deep_interpretation._substantive`
drops brightness, Tuần/Triệt and vô chính diệu — but **Tràng Sinh and Tứ Hóa are not in
`pi.MODIFIER_SCOPES`**, because they are palace-scoped and carry a real topic, and that let them
build architecture-level theses on their own. On the reference chart the facing group's *entire*
theme was

> ~~*"Phía Thiên Di – Phu Thê – Phúc Đức lặp lại quanh sắc thái của giai đoạn, qua Dưỡng tại Phu Thê
> và Tử tại Thiên Di."*~~

— two Tràng Sinh stages and nothing else — and the chart's headline tension ran between *độ ổn định*
and *nhịp thay đổi* where the **whole** *nhịp thay đổi* half was Mộc Dục, Tuyệt and Tử. A reader was
being told the shape of their life from three stage markers.

So `ARCH_MODIFIER_SCOPES = {TRANG_SINH_STAGE, NATAL_TU_HOA}` is applied **on top of** `_substantive`
by `core_firings()`, and the thesis is selected from what survives. This is deliberately a
**1.4-local** definition and not an edit to `pi.MODIFIER_SCOPES`: a Tràng Sinh stage is a real,
publishable statement about the palace it fell on, and §2.x is right to read it. What it must not do
is decide what the whole chart is shaped like. Brightness is dropped from the frame sentences for the
same reason — `_seat_stars()` prints star names only, while the placement evidence underneath keeps
*Thiên Phủ Miếu – Vũ Khúc Vượng* in full.

The excluded firings are **named**, per group, in `trace.withheld`, so "we had no basis" and "we
forgot" cannot look alike.

**4. Symmetry is not owed to anybody.** The previous pass wrote a paragraph per group whether or not
the second had anything behind it. The approved ruleset attaches substantive meaning to Mệnh (via
`STAR_AT_MENH` and `MENH_CUC_RELATION`) and to Thân's palace (via `THAN_CU`) — measured across the
eight probe charts, the spine carries **2–3** core rules and the facing trine **0–1**. So on most
charts the facing trine has structural facts and no approved meaning at all, and the honest reading
is to name its chính tinh system and stop. Filling that space with modifiers is how rule 3 got broken.

`architecture_synthesis` is a third read model over two existing ones — `MajorChartArchitecture` for
the structure and `product_interpretation.evaluate` for the meanings — and introduces no meaning of
its own. `_substantive` is `deep_interpretation`'s, not a second copy: two definitions of "a rule
that says something about this chart" would eventually disagree about whether a theme exists.

### What "converge" and "pull" mean, precisely

| Term | Definition | Why that and not something looser |
| ---- | ---------- | --------------------------------- |
| **core** | a substantive firing whose scope is not in `ARCH_MODIFIER_SCOPES` | rule 3. A thesis about the shape of a life may not rest on a stage marker |
| **theme of a group** | a dimension at least `CONVERGENCE_MIN_RULES` = **2 distinct core rules** declared on that group's palaces | two *rules*, not two firings — the same rule landing twice is one fact said twice, and counting it would let a single rule manufacture a repetition |
| **backbone** | always the Mệnh tam hợp | rule 1. Positional, so it cannot move when the registry grows |
| **pull** | an `OPPOSED_DIMENSIONS` pair declared on **both** halves out of core, each half carried by ≥ `PULL_MIN_RULES` = **2** distinct rules, and each half holding ≥1 rule the other does not | all three clauses are load-bearing: without the first it is invented, without the second it is one firing, without the third it is a single rule declaring two opposed dimensions and being read as an argument with itself |

Ranking by supporting rules survives — but only *among pairs that have already qualified*, which is
why counting is admissible there and inadmissible for deciding which architecture leads.

**Tension is not mandatory, and on this ruleset most charts do not qualify: 1 of the 8 probe charts.**
That is the intended outcome. A pair that fails qualification is reported as such
(`TPL_PULL_UNQUALIFIED`) and recorded in `withheld`, never manufactured.

#### Where the pull sits has three shapes, not two

1.4 does **not** re-explain the tension — §1.6 owns what a tension *is* and how its two sides work
together. 1.4 owns the one thing §1.6 cannot say: **where in the frame each half sits**.

| Shape | When | Sentence |
| ----- | ---- | -------- |
| `split` | one half only on `near`, the other only on `far` | *"Hai đầu … rơi vào hai nhóm khác nhau"* |
| `inside` | both halves only on one group | *"Cả hai đầu đều nằm gọn trong nhóm …"* |
| `echo` | exactly one half on both groups | *"Phần {X} chỉ được nêu ở phía …, còn {Y} có mặt ở cả hai phía"* |
| `spread` | both halves on both groups | *"Cả hai đầu đều có mặt ở cả hai nhóm"* |

The first cut had only `split` and `inside`, and it labelled a chart whose two halves were each
declared on both groups as *"nằm gọn trong nhóm Mệnh – Quan Lộc – Tài Bạch"* — a sentence the evidence
printed directly beneath it plainly contradicted. Every combination is now enumerated, so there is no
residual case left to be silently wrong about.

The closing sentence is geometry, not behaviour: the two groups are in xung chiếu, so they are always
in each other's view. That is 1.4's own statement about coexistence and it is not 1.6's.

### Every composed sentence is a declared template

`ARCHITECTURE_TEMPLATES` is published through `reading_v2.structural_patterns()`, beside
`ps.SYNTHESIS_TEMPLATES` and `di.DEEP_TEMPLATES`, so checks 48/59 fail on any sentence that is
neither approved text nor one of them. Adding a sentence without adding its template fails the build.

### What the reader gets, on the reference chart (6/5/1987 10h, nữ)

**BEFORE** — 1.4's reading as the previous pass produced it, verbatim:

```
KẾT LUẬN LỚN
  Bộ khung lớn của lá số này là hai nhóm cung nằm đối nhau: Mệnh – Quan Lộc – Tài Bạch ở một phía,
    Thiên Di – Phu Thê – Phúc Đức ở phía kia.
  Phần đã luận được của lá số dồn về phía Mệnh – Quan Lộc – Tài Bạch, nơi cách dùng nguồn lực và độ
    ổn định không chỉ xuất hiện một lần mà lặp lại qua nhiều căn cứ khác nhau.

LUẬN GIẢI SÂU
  Phía Mệnh – Quan Lộc – Tài Bạch lặp lại quanh cách dùng nguồn lực và độ ổn định, qua Cục sinh
    Mệnh, Thiên Phủ và Vũ Khúc.
  Về chính tinh, Mệnh – Quan Lộc – Tài Bạch do bộ Tử Phủ Vũ Tướng giữ.
  Phía Thiên Di – Phu Thê – Phúc Đức lặp lại quanh sắc thái của giai đoạn, qua Dưỡng tại Phu Thê và
    Tử tại Thiên Di.
  Về chính tinh, Thiên Di – Phu Thê – Phúc Đức do bộ Sát Phá Tham giữ.
  Thân cư Phu Thê, tức đóng ở phía Thiên Di – Phu Thê – Phúc Đức chứ không ở phía Mệnh – Quan Lộc –
    Tài Bạch.

MÂU THUẪN / ĐỘNG LỰC CHÍNH
  Lực kéo lớn nhất trong bộ khung chạy giữa độ ổn định và nhịp thay đổi: độ ổn định được nêu ở Mệnh,
    nhịp thay đổi ở Mệnh, Tài Bạch và Thiên Di.
  Phần độ ổn định chỉ được nêu ở phía Mệnh – Quan Lộc – Tài Bạch, còn nhịp thay đổi có mặt ở cả hai
    phía, nên đầu kéo đó đến từ cả trong lẫn ngoài.
  Hai nhóm chiếu thẳng vào nhau qua trục Mệnh – Thiên Di, nên độ ổn định và nhịp thay đổi luôn nằm
    trong cùng một tầm nhìn chứ không thay phiên nhau.
```

Three things are wrong with it and none is visible from the prose: sentence 2 reports registry
coverage, the facing group's theme is two Tràng Sinh stages, and the whole *nhịp thay đổi* half of
the headline tension is Mộc Dục + Tuyệt + Tử.

**AFTER** — the same chart, verbatim:

```
KẾT LUẬN LỚN
  Xương sống của lá số này là trục Mệnh – Quan Lộc – Tài Bạch: Mệnh có Thiên Phủ – Vũ Khúc, Quan Lộc
    có Thiên Tướng – Tử Vi và Tài Bạch có Liêm Trinh.
  Ba cung ấy là con người và nội tâm – sự nghiệp và xã hội – tài chính và tài sản, nên điều đáng chú
    ý không nằm ở từng sao riêng lẻ mà ở chỗ ba phần ấy nằm trên cùng một trục.
  Thân cư Phu Thê, nằm ngoài trục ấy, nên trọng tâm cuộc đời không trùng hoàn toàn với phần lõi.

LUẬN GIẢI
  Về chính tinh, trục Mệnh – Quan Lộc – Tài Bạch do bộ Tử Phủ Vũ Tướng giữ.
  Những ý nghĩa đã được phép luận trên trục này lặp lại quanh cách dùng nguồn lực và độ ổn định, qua
    Cục sinh Mệnh, Thiên Phủ và Vũ Khúc.
  Vì trục ấy đi qua cả Quan Lộc và Tài Bạch, cách dùng nguồn lực và độ ổn định không dừng lại ở một
    nét tính cách: khi một phần đổi nhịp, hai phần còn lại thường khó đứng hoàn toàn bên ngoài.

LỰC THỨ HAI / MÂU THUẪN
  Phía đối diện trục ấy là Thiên Di – Phu Thê – Phúc Đức, do bộ Sát Phá Tham giữ.
  Phía này chưa có hướng nào được hai căn cứ khác nhau cùng nêu, nên ở đây chỉ ghi nhận cấu trúc chứ
    không luận thêm.
  Riêng Phu Thê — nơi Thân cư — là chỗ lá số được phép nói tới mức gắn bó, cách ở trong quan hệ và
    trọng tâm chú ý.

CÁC CẤU TRÚC ĐÁNG CHÚ Ý KHÁC
  the three thế giáp, unchanged, each with its explanatory sentence

CƠ SỞ KIẾN TRÚC
  the seven placement lines, unchanged and in full
```

The section got **shorter**, not longer: 11 reading sentences became 9, and the two that left were
the two that were not earned.

The approved meanings that produced it, and the rules behind them — **core only**:

| Group | Theme | Declared by |
| ----- | ----- | ----------- |
| Mệnh – Quan Lộc – Tài Bạch | cách dùng nguồn lực | Cục sinh Mệnh, Thiên Phủ, Vũ Khúc (3 core rules) |
| Mệnh – Quan Lộc – Tài Bạch | độ ổn định | Cục sinh Mệnh, Thiên Phủ (2) |
| Mệnh – Quan Lộc – Tài Bạch | cách ra quyết định | Thiên Phủ, Vũ Khúc (2) |
| Thiên Di – Phu Thê – Phúc Đức | *(none)* | the group's only core rule is Thân cư Phu Thê |

And what dropped out of the thesis when rule 3 was applied, with what it used to be doing:

| Excluded | Scope | Was carrying |
| -------- | ----- | ------------ |
| Mộc Dục tại Mệnh | `TRANG_SINH_STAGE` | the *nhịp thay đổi* half of the headline tension |
| Tuyệt tại Tài Bạch | `TRANG_SINH_STAGE` | the same half |
| Tử tại Thiên Di | `TRANG_SINH_STAGE` | the same half, **and** the facing group's whole theme |
| Dưỡng tại Phu Thê | `TRANG_SINH_STAGE` | the facing group's whole theme |
| Suy tại Quan Lộc, Lâm Quan tại Phúc Đức | `TRANG_SINH_STAGE` | nothing that reached the reader |

`DIM_STABILITY ↔ DIM_CHANGE` therefore no longer qualifies as a pull: `CHANGE` has **zero** core
support on this chart. The reference chart is now told, plainly, that its facing side has structural
facts and no thread — and the memorable line it actually earns is the one the geometry gives for
free: the core is a tight self–work–money axis, and Thân sits off it, in Phu Thê.

The single chart in the probe set that still earns a tension is 18/8/1966, where *cách biểu hiện*
(Thái Âm, Thái Dương) meets *ổn định bên trong* (Cục khắc Mệnh, Thái Âm, Thân cư Phúc Đức) — two
core rules a side, each with support the other lacks.

### Cross-chart check

Swept over 64 charts (1960–2005, four birth profiles per year) plus the 8 assertion charts and the
60-chart sweep inside `check_fate_reader_user_reading`:

| Property | Result |
| -------- | ------ |
| spine has a converged theme | 51/64 (79%) |
| a qualified tension was reported | 0/64 here, 1/8 in the assertion set (18/8/1966) |
| an opposed pair appeared and was **rejected** | 26/64 — each says so rather than going quiet |
| Thân sits off the spine | 16/64 |
| sentences that are not a declared template | **0** |
| modifier subjects carrying a thesis sentence | **0** |
| charts with an empty block | **0** |

A qualified tension being rare is the intended outcome, not a regression. The core ruleset gives a
chart 2–3 substantive rules on its spine, so two *opposed* dimensions each reaching two independent
rules genuinely is uncommon — 18/8/1966 qualifies because Mệnh holds two chính tinh, which is exactly
the extra support the rule is asking for. Before this pass every chart got a tension, because
`CHANGE` could be assembled out of whatever Tràng Sinh stages happened to land.

### What the agent deliberately did not conclude

Recorded in `trace.withheld` rather than left silent, because *"we had no basis"* and *"we forgot"*
look identical from the outside. The list grew this pass, and every addition is a claim that used to
be made:

- **every modifier excluded from thesis selection is named, per group, with its scope** — the
  reference chart records all six Tràng Sinh stages and the chart 29/11/1975 record includes its
  `NATAL_TU_HOA` firing. This is the deliverable that makes rule 3 auditable rather than trusted;
- a group with no dimension declared by two distinct **core** rules is given **no theme** and says so
  (`TPL_SPINE_SPARSE` / `TPL_FACING_SPARSE`) — chart 22/9/1995 is the case where even the *spine*
  has none, and it is told so rather than handed a theme built from its three Tràng Sinh stages;
- **no group is called the centre of gravity for carrying more rules** — that comparison no longer
  exists anywhere in the module;
- every dimension with only one core rule is listed as **not promoted**, by name;
- no `OPPOSED_DIMENSIONS` pair is reported unless both halves are declared out of core, with two
  distinct rules each and independent support on each side; a pair that appears and fails is reported
  as failing (`TPL_PULL_UNQUALIFIED`) rather than quietly dropped;
- Thân landing outside both groups is recorded, not forced onto a side;
- no named configuration was productionized — Cự Cơ, Hỏa Tham, Lộc–Quyền giáp Mệnh, Quân Thần Khánh
  Hội and Cự Nhật stay **not added**, and nothing new was minted for this pass;
- 1.4 states **where** a pull sits and stops. How its two sides work together is §1.6's, and
  duplicating it here would put one idea in two homes.

### 2.x got position, and stopped being a second inventory

`architectureContext` used to be `MajorChartArchitecture.axis_line()` — *"Theo kiến trúc chung của lá
số: Quan Lộc có Thiên Tướng – Tử Vi."* That repeated the stars 1.4 had just listed and answered no
question the axis had. It is now `architecture_synthesis.context_line()`, which answers the only
question §2.x needs answered: **is this axis on the chart's backbone, or on the trine facing it?**

```
2.1  Trục này bắc qua cả hai nhóm của bộ khung: Mệnh ở một phía, Phúc Đức ở phía kia.
```

One clause, no themes, no star names, no meaning — the themes are 1.4's and the meaning is the axis's
own reading directly above it. The guard asserts all three: a declared template, zero star names,
zero `DIMENSION_THEME` phrases.

**And it is now rendered.** The previous pass left it on the payload with nothing drawing it, which
this pass closes: `renderNode` paints it under the reading, and `user_pdf._node_rows` exports it, so
the screen and the file agree (`check_fate_reader_pdf_v2_matches_page.py` still reports ratio 1.000).

### One heading had to stop lying, and it exposed a weak check

1.4's second block is the local configurations, and `cards.deep()` printed **"Cơ chế, tương tác và
mâu thuẫn"** over them — telling a reader they were about to read an explanation and then handing
them an inventory. `deep()` now takes `chieu_sau_title`, and 1.4 passes `OTHER_STRUCTURES_TITLE`
("Các cấu trúc đáng chú ý khác").

That immediately failed check 59, which distinguished a *heading* from a *sentence* by counting
words: five or fewer was assumed to be a label. A guess dressed as a rule, and it broke on the first
heading that needed six — reporting a label this codebase ships as prose the presentation layer had
invented. It now matches against `cards.block_titles()`, a declared set, which is both correct and
**strictly stronger**: every long sentence that used to be skipped for being short is now checked.

### The synthesis record rides in `trace`

`ArchitectureSynthesis.to_dict()` carries dimension ids, rule ids and a side key.
`UserReading.reader_text` walks the whole payload **except** `trace`, precisely because that is where
ids are allowed to live — put the record one level up and check 9 reports `RESOURCE` as a string
shown to a reader, which it never is. That is not a workaround; it is the existing contract.

### Regression, re-run for this pass

| Script | Result |
| ------ | ------ |
| `check_fate_reader_14_architecture.py` | **8 charts, all checks pass** — rewritten for the new contract, including the doctrine assertion |
| `check_fate_reader_reading_v2.py` | **83/83** |
| `check_fate_reader_user_reading.py` | **64/64** |
| `check_fate_reader_deep_interpretation.py` | **27/27** |
| `check_fate_reader_synthesis_priority.py` | **26/26** |
| `check_fate_reader.py` | passes |
| `fate_reader_v2_semantic_freeze.py` | `SEMANTIC_FREEZE_HELD` — `semanticSnapshotId` still `463fe46fbe7009b7` |
| `check_fate_reader_pdf_v2_matches_page.py` | passes, ratio 1.000 |
| `check_fate_reader_v2_export_ui.py` | passes against a local server |
| `check_fate_reader_export.py` | passes |
| `fate_reader_reading_v2_layout_audit.py` | `semantic_drift: 0`, 0 orphans, `patterns` still homed at 1.4 |
| `check_fate_reader_domain_projection.py` | fails — **and fails byte-identically on baseline with this change stashed**. Pre-existing, untouched |

Canonical calculations, the ontology, `PatternMatch`, `PeriodRef` and the meaning of every
interpretation rule are unchanged: the whole pass is downstream of the claim set, which is why the
semantic snapshot does not move.

### Known gaps from this pass

- **`SideEvidence.systems` reads `reach`, so a group can legitimately be listed under two sets.** On
  a chart where one bộ occupies palaces in both groups the holder sentence says so for both, which is
  accurate and reads oddly. Naming a *dominant* holder would need a weighting rule nothing sources.
- **The pull is capped at one.** A chart declaring two well-supported pairs shows only the strongest.
  Showing both would put 1.4 back in competition with 1.6 rather than beside it.
- **`TPL_SIDE_HOLDERS` is the only sentence in the reading that names a bộ**, and it is placement.
  The guard checks that no line naming a declared set also says *cách*.

---

## Phần 2 — a "Chi tiết cung" is a mechanism, not a wall: `palace_mechanism.py`

`synthesize_palace` already decided *what* a palace says and `deep_interpretation` already derived
*how its factors relate*. Neither decided **what job each sentence does on the page**, so every one
of the twelve drill-downs arrived as two undifferentiated blocks: one paragraph of thesis, then ten
sentences of mechanism, interaction, tension, two-sidedness and technical anchor with nothing
separating them.

The cost is not length — it is that a reader cannot tell a **structure** from a **modifier**. The
canary, on the reference fixture: Quan Lộc holds Tử Vi (Vượng) + Thiên Tướng (Vượng), and its
mechanism paragraph opened

> Cơ chế phía sau: **Suy tại Quan Lộc** cùng nhấn vào cách giữ sức…

— a Tràng Sinh stage standing in front of the resident structure that defines the domain, with
**neither of them named anywhere in the drill-down**. The structure was in the reading; there was no
way to see that it was. The only place a star name appeared was `Đã tính cả: Suy tại Quan Lộc.`,
which says a factor was weighed and not what it did.

### The sections, and where each one comes from

`palace_mechanism.build()` re-partitions the *same* approved material into the order a reading
actually has. Nothing new is said; what changes is that each sentence arrives labelled with its job.

| Section | Source |
| ------- | ------ |
| Kết luận cung | the palace's own `summary` — the one carryable approved line |
| Cơ chế nền | `synthesis_roles.base_structure` as the anchor (**named, with brightness**), then each `DOMAIN_CORE` firing's `user_summary_vi` projected into the palace's domain, then the mechanism that leaves behind |
| Yếu tố hỗ trợ | `REINFORCES` relations, the cát tinh resident in the cung, then each `SUPPORT`-role auxiliary star's own meaning (`aux_stars`) |
| Yếu tố gây áp lực / đối trọng | `LIMITS` relations, the sát tinh resident in the cung, then each `PRESSURE`-role auxiliary star's own meaning |
| Cách cơ chế này biểu hiện | the `TRANSFORMATION` / `EXPRESSION` / `TIMING` modifiers — Tứ Hóa, độ sáng, Tuần/Triệt, Tràng Sinh — plus `CHANGES_EXPRESSION` and `CONDITIONS` relations, then the `MODIFIER`-role auxiliary stars |
| Bối cảnh ngoài cung | `architecture_synthesis.context_line` for this cung, plus `REDIRECTS`, plus the `CONTEXT_ONLY` stars stated as board facts |
| Mâu thuẫn chính | `deep.tensions` that declared **both** sides, plus the axis tension this palace is half of |
| Khi biểu hiện thuận / Khi mất cân bằng | `strengths` / `challenges`, capped at three |
| Nói gọn | one composed sentence, which of two templates depending on whether a counterweight exists |
| Cơ sở luận giải | the technical anchors, then each spoken star's **boundaries**, then the two withheld notes — last, so terminology never leads |

That order is the contract, and it is asserted rather than described: check 5 of
`check_fate_reader_aux_stars.py` walks every block title on 96 palace bodies and fails if the ranks
are not ascending. It is also exactly the order the brief asked for — **DOMAIN CORE → auxiliary
support / pressure → Tứ Hóa & modifiers → external context → compositional synthesis**.

### Three decisions that were tempting to get wrong

**A phụ tinh is named, grouped by the job it does, and — since `aux_stars.py` — given a meaning.**
This section used to say the opposite, and it was right at the time: the module named Thiên Khôi,
Địa Kiếp and Kình Dương, sorted them into the cát/hung columns `star_traits` publishes, and printed
`TPL_MINOR_STAR_NOTE` to say the ruleset had no meaning for any of them. That covered **78 of the
engine's 90 auxiliary stars**. See [The auxiliary-star interpretation registry](#the-auxiliary-star-interpretation-registry-aux_starspy)
below: the registry now holds one approved, already-projected meaning per star, and this module
renders it exactly as it renders a rule's `user_summary_vi` — it chooses *where* the line goes and
writes no astrology of its own. The note survives, reworded, and names only the stars still withheld,
because a blanket disclaimer over stars that *do* carry a meaning tells the reader to discount the
paragraph they just read.

**A star's job is not its column.** `cát` and `hung` decide which side of the cell §0.3 draws a name
on. They do not decide what the star does in a reading, and reading them as good and bad is the
flattening the registry was asked to remove. `stars_by_role()` groups by the registry's declared
role — Thiên Mã is cát and is a *modifier*, Thiên Diêu is hung and is a *modifier*, Thiên Thương is
hung and is a *fact about the board* — while `named_stars()` keeps reading from the published nature,
so the board and the body never disagree about a column. **No auxiliary role is a core role**, so a
phụ tinh cannot reach the block that defines the domain; `selftest()` asserts that against
`synthesis_roles.CORE_ROLES` and check 5 asserts it again on real charts.

**A dimension may only be named by something that declared one.** A `REINFORCES` relation *is*
"two factors declared the same dimension", so `TPL_SUPPORT_SYNTHESIS` may say the group reinforces
that chiều. A star name carries a nature and no dimension, so it gets `TPL_SUPPORT_NATURE`, which
reports the classification and stops. A star *meaning* carries dimensions of its own, declared in the
registry, which is why it is allowed to say what it says.

**The domain is the palace's, not the axis's.** `domain_projection` projects into one of **five
axes**, which is right for an axis card and too coarse here — Phu Thê and Tử Tức are both `FAMILY`,
so the same factor reached both in identical words and the two drill-downs differed only in their
heading. `{domain}` now comes from `PALACE_FRAME`: twelve distinct nouns, already written. A meaning
about *giữ* arrives as "nguồn tiền và cách bạn dùng nguồn lực" at Tài Bạch and "sức khỏe, áp lực và
chỗ thường hao trước" at Tật Ách. Check 86 asserts the result: no two palaces share a base mechanism
once their own names are stripped out.

### Vô chính diệu is a real answer, not a missing one

A VCD palace has no resident structure and a borrowed star is not one, so `Cơ chế nền` says exactly
that and the palace's own `VO_CHINH_DIEU` rule is read as **part of the base** rather than as a
modifier on one. The first draft left it in the modifier block, where it rendered as "Tật Ách vô
chính diệu **đi cùng cấu trúc này**" — pointing at a structure the sentence above had just said does
not exist. `TPL_MODIFIER_NO_CORE` and `TPL_CORE_VCD_MEANING` exist for that case alone. Check 85
asserts both halves: a resident chính tinh is always named with its brightness, and a VCD palace
never names one.

### One factor set, one definition

`product_synthesis.palace_firings()` is the rebuild of the missing resident `DOMAIN_CORE`, extracted
out of `synthesize_palace` so both composers read the identical set. Two copies would put a
structure in one section of the drill-down and not in the other — a bug that is invisible until
somebody reads both.

---

## The auxiliary-star interpretation registry: `aux_stars.py`

The engine places **110 star identities** on a natal board and, until this module, it had an approved
meaning for **26** of them. The gap was not hidden — `palace_mechanism` printed a sentence saying so
on almost every palace — but it was large, and it was the difference between a reading and an
inventory.

### What the engine actually places, asked of the engine

The inventory is **derived from the placement code**, never re-typed. `tuvi._support_star_branches`,
`tuvi._minor_star_branches` and the three ring lists are the single declaration; `SUPPORT_STAR_NAMES`
and `MINOR_STAR_NAMES` are `tuple(...)` of a call to those functions with canonical arguments, and
`tuvi.star_inventory()` publishes the result. That matters because a coverage audit against a
hand-copied list proves nothing: it drifts the first time a star is added in one place and not the
other, silently, in the direction that produces no error.

| Kind | Count | Where it comes from |
| ---- | ----- | ------------------- |
| chính tinh | 14 | `_TU_VI_SERIES` + `_THIEN_PHU_SERIES` |
| **phụ tinh — trợ / sát tinh** | **14** | `_support_star_branches` (Lộc Tồn … Thiên Mã) |
| **phụ tinh — the rest** | **40** | `_minor_star_branches` (Đào Hoa … Đường Phù) |
| **vòng Tràng Sinh** | **12** | `_TRANG_SINH` |
| **vòng Thái Tuế** | **12** | `_THAI_TUE` |
| **vòng Bác Sĩ** | **12** | `_BAC_SI` |
| tứ hóa labels | 4 | `_HOA_LABEL` |
| Tuần / Triệt | 2 | `_place_tuan_triet` |
| **auxiliary total** | **90** | `tuvi.AUX_STAR_NAMES` |

Lưu tinh (29 `L.` overlays for the viewing year) are the *same identities* on a different board and
are out of scope here, as đại vận and lưu niên are.

### Coverage, before and after

| | before | after |
| - | ------ | ----- |
| auxiliary stars with an explicit interpretation status | **12 / 90 (13 %)** | **90 / 90 (100 %)** |
| …carrying a readable meaning | 12 (the vòng Tràng Sinh, owned by `product_interpretation.TRANG_SINH_RULES`) | **81** — 69 written here, 12 still owned there |
| …deliberately withheld, each with a stated reason | 0 (78 were simply absent) | **9** |

Every one of the 90 carries exactly **one** of four statuses, and `audit()` computes them against
`tuvi.star_inventory()` rather than against the registry's own keys — an audit that asks the registry
what the registry covers can only ever answer 100 %.

| Status | Count | Meaning |
| ------ | ----- | ------- |
| `INTERPRETABLE` | 81 | a meaning exists and may be read into a palace |
| `CONTEXT_ONLY` | 4 | real and reportable, but a fact about the **board** rather than the person |
| `SOURCE_PENDING` | 4 | the doctrine this ruleset names does not settle what it means |
| `PRODUCT_DECISION_REQUIRED` | 1 | doctrine exists and the product declines to read it |

### The nine that are withheld, and why

| Star | Status | Why |
| ---- | ------ | --- |
| Thiên Thọ | `PRODUCT_DECISION_REQUIRED` | doctrine reads it as span of life. This product does not read span of life anywhere — `pi.FORBIDDEN_SUBJECTS` blocks the vocabulary outright — so the gap is a **decision**, and has to be visible as one rather than as a missing entry. |
| Thiên Tài | `SOURCE_PENDING` | placed from cung Mệnh + year branch; the named Vietnamese sources do not agree on its content. |
| Lưu Hà | `SOURCE_PENDING` | no settled reading in the named work. |
| Đường Phù | `SOURCE_PENDING` | sources differ and none is locked. |
| Đẩu Quân | `SOURCE_PENDING` | the **placement** is already a declared school split (`FR_AN_DAU_QUAN_v1.0` is `NEEDS_REVIEW`). Interpreting a star whose position is contested stacks one guess on another. |
| Thiên Thương | `CONTEXT_ONLY` | placed at `(menh - 7) % 12`, so it lands on **Nô Bộc on every chart ever built**. |
| Thiên Sứ | `CONTEXT_ONLY` | placed at `(menh - 5) % 12` — **Tật Ách on every chart**. |
| Thiên La | `CONTEXT_ONLY` | nailed to Thìn. |
| Địa Võng | `CONTEXT_ONLY` | nailed to Tuất. |

**The last four are the finding, not the omission.** None of them can distinguish one chart from
another, so a per-palace meaning for any of them would be a sentence that is true of everybody — the
most expensive kind of wrong, because it reads as insight. They are named, explained as a property of
the board (`TPL_AUX_BOARD_FACT`), and never given a personal reading.

### One meaning, twelve palaces — the projection, not a corpus

Ninety stars × twelve palaces is 1,080 paragraphs, and a corpus that size rots. So each star declares
**one atomic core meaning written in the placeholder voice** ("lĩnh vực này…") plus the
`product_interpretation` dimensions it speaks in, and the palace reading is derived in three steps:

1. an **axis override** (`by_axis`) when the generic reading is genuinely wrong in that domain — or
   `None`, which withholds it there;
2. otherwise `domain_projection.substitute_noun`, which swaps the placeholder for the axis's own noun;
3. either way, the palace's own frame noun from `product_synthesis.PALACE_FRAME` wraps it, so the
   twelve cung differ even where two share an axis.

`for_palace()` returns `None` — a real answer — for **eight** separate reasons, and `silence_reason()`
names which one applied (`aux_stars.SILENCE_REASONS`): the star is unregistered, its meaning is owned
elsewhere, its status does not speak, the axis declines it outright, every dimension it speaks in is
one the axis contract excludes, the projected sentence leaked another domain's vocabulary — or the
two v1.1 added: **doctrine states the star's reading for the other gender** (`SILENCE_GENDER`), and
**the proposition has no semantic permission to be here** (`SILENCE_NO_PERMISSION`). The palace body
reports each kind separately with `TPL_AUX_NOT_IN_DOMAIN` and `TPL_AUX_NOT_FOR_GENDER` rather than
falling silent.

The kinds of silence are kept apart deliberately, and the wording is the whole point: *withheld*
means the registry has no meaning for the star; *not in domain* means it has one and this palace
declines it; *not for gender* means the sources state it for the other chart. Reporting them as one
number would tell a reader "we know nothing about Văn Xương" when what is true is "we know what Văn
Xương means and it says nothing about health".

Địa Kiếp, read across the five palaces the brief named:

| Cung | Reading |
| ---- | ------- |
| Mệnh | Đời sống bên trong có chỗ hao: phần công sức bỏ ra hay rơi rớt trên đường trước khi tới đích |
| Quan Lộc | Công việc có chỗ hao: phần công sức bỏ ra hay rơi rớt trên đường trước khi tới đích |
| Tài Bạch | Tài chính có chỗ rò: phần làm ra hao bớt trên đường, và chỗ hao thường không nằm ở khoản lớn |
| Phu Thê | Quan hệ gần tốn phần vun đắp: công bỏ ra hay rơi rớt trước khi thành cái người kia nhận được |
| Tật Ách | Nền sức khỏe hao trước khi thấy: sức đi mất trên đường chứ không mất ở đích |

### v1.1 — the projection was the part that was wrong

`FR_AUX_STAR_PROVENANCE_AUDIT_v1` measured this registry rather than describing it, and its three
numbers are why `FR_AUX_STAR_REGISTRY_v1.1` exists. The full BEFORE/AFTER trace is
[`docs/aux_star_semantic_fidelity_v11.md`](docs/aux_star_semantic_fidelity_v11.md); the mechanism
changes are these four.

**1. An axis override now rewrites all three fields.** `core`, `favourable` and `difficult` were
projected by one code path, but only `core` carries a placeholder — so `substitute_noun` ran over the
two expressions and changed nothing, and **69 of 69 stars printed byte-identical expressions on all
five axes**. An axis override made it worse rather than better: it replaced `core` and left the
generic pair in place, so **Địa Kiếp @ Tật Ách**, hand-written for health, still printed a favourable
side nobody had ever read as a sentence about health. `AxisReading(core, favourable, difficult)` fixes
it, and an override that supplies only a core **withholds** the two expressions rather than letting
them inherit. 26 of 36 overrides now write their own pair; the other 10 withhold and say so.

**2. Noun substitution stopped being a licence.** `Quan Phù` means *quan phi, vướng cửa quan*, which
is faithful — and substituting the health noun into it printed *"Nền sức khỏe hay vướng giấy tờ, quy
định và lời ra tiếng vào"*. Nothing was locally wrong: doctrine, core, the substitution and
`dp.leaks()` all behaved exactly as written. The thing being projected was **a noun, not a
proposition**, and the leak guard could not see it — it is a 30-phrase vocabulary blocklist and
**45 of 45** noun-projected health cores passed it. `AuxStar.native_axes` is the missing permission:
it declares the axes a star's proposition natively speaks about, is checked **before** the
substitution rather than after, and cannot be evaded by rephrasing. 14 stars declare one; 17 axis
readings are withheld because of it.

**3. "Both sides, always" was manufacturing the sentences it was meant to prevent.** Six of the
eleven ungrounded clauses the audit found sat in the `favourable` of a sát tinh, and the cause was
structural: the constructor refused an `INTERPRETABLE` star that declared only one side, and the
sources give a sát tinh only one. The intent is kept — a cát tinh with no cost and a sát tinh with no
use are the same error — as a default that can be escaped exactly once, by writing
`one_sided_reason`. Six stars now publish one side with a stated reason, and all six are sát tinh:
Địa Không, Địa Kiếp, Kình Dương, Đà La, Kiếp Sát, Thiên Hư. `TPL_AUX_ONE_SIDE_*` renders the side and
the reason together, because a reader shown one face and no explanation supplies the other themselves.

**4. Doctrine's gender condition is applied.** The sources read **Cô Thần chiefly for a male chart and
Quả Tú for a female one**. Unlike miếu/hãm this needed no data the engine lacks — gender is an input
to every chart — so it was the one doctrinal condition dropped for no reason at all. An *unknown*
gender never silences anything: a caller with no chart in hand still sees every star, because silence
bought by an absent input is the worst kind.

**What v1.1 deliberately did not do.** No star added or removed (coverage stays 90/90), no Đại vận /
Lưu niên, no pairwise interaction rule, and **no miếu/hãm condition** — `tuvi.BRIGHTNESS_TABLE_ID`
holds the fourteen chính tinh only, so there is no canonical value to condition a phụ tinh on.
`BRIGHTNESS_DATA_UNAVAILABLE` states that as data and the four affected stars — Kình Dương, Đà La,
Hỏa Tinh, Linh Tinh — each carry it as a rendered boundary, so the reader meets the limit at the same
time as the sentence. `ROLES` also stays **global**: the five places where the sources genuinely read
a star differently by palace (Thiên Hình at Quan Lộc, Lộc Tồn at Mệnh, Đào Hoa, Thiên Mã, Cô Thần /
Quả Tú) are expressed through `by_axis`, which already existed for exactly that, rather than by giving
role five per-axis variants it has not earned — the audit measured role as predictable from the
cát/hung column in **59 of 69** stars.

### Both sides by default, one side with a reason

`AuxStar.__post_init__` refuses an `INTERPRETABLE` star that declares **neither** expression, and
refuses a star that declares only one **without saying why**. A benefic with no cost and a malefic
with no use are the same error; so is a malefic given a use the sources never gave it. The rendered
pair is one sentence (`TPL_AUX_BOTH_SIDES`) rather than two blocks, so a caller cannot render the
half it liked.

### Boundaries are data, and they are rendered

Every interpretable star declares the inferences it does **not** license, and they reach the page in
`Cơ sở luận giải`. A boundary a reader never sees is a boundary the reader supplies themselves,
wrongly. The four the brief named, verbatim from the registry:

- *Phục Binh nói về phần chưa lộ ra của hoàn cảnh, không suy ra việc bị phản bội.*
- *Địa Kiếp là điều kiện hao hụt của cách biểu hiện, không suy ra một biến cố sụp đổ đã định trước.*
- *Đào Hoa nói về sức hút và mức được chú ý, không suy ra một sự việc tình cảm nào.*
- *Thiên Mã nói về nhu cầu dịch chuyển và mức ưa đổi, không suy ra việc xuất ngoại hay chuyển chỗ ở.*

Note what they may not say. `pi.FORBIDDEN_SUBJECTS` blocks *phá sản*, *ly hôn* and *chẩn đoán* **even
inside a denial** — the list is blunt on purpose, and `sources.py` explains why — so a boundary has to
be phrased around the banned noun rather than negating it. `pi.FORBIDDEN_ABSOLUTES` blocks *chắc
chắn*, so the boundaries say "không suy ra" rather than "không chắc chắn". Both are enforced at
construction.

### Provenance: three fields, because they are three questions

`doctrine` says whether the star's **semantic field** is settled in the classical Vietnamese material
this ruleset names. `fidelity` says **how far the published sentence stands from that field**.
`authority` says who wrote the **sentence**, and for every star here that is
`PRODUCT_INTERPRETATION`: this app reduced the doctrine to a dimension vocabulary and phrased it.

`fidelity` is new in v1.1 and it exists because the audit proved `doctrine` was a constant wearing
the costume of data: **all 69 speaking stars declared `DOCTRINE_COMMON`**, while two of them — Ân
Quang and Thiên Quý — carried a `note` saying in terms that their meaning was product interpretation
added after S2.7 had *deliberately declined* to assign one. Only one of the two was machine-readable,
and it was the wrong one.

| Field | Values, over the 69 stars that publish a meaning |
| ----- | ------------------------------------------------ |
| `doctrine` | `DOCTRINE_COMMON` 62 · `DOCTRINE_CONTESTED` 3 · `DOCTRINE_NONE` 4 |
| `fidelity` | `SOURCE_SUPPORTED_SEMANTIC` 27 · `PRODUCT_ABSTRACTION_FROM_SOURCE` 34 · `PRODUCT_INTERPRETATION_ONLY` 7 · `SOURCE_PENDING` 1 |

The four fidelity levels are byte-identical to the audit's own labels, so the registry and the tool
that judges it cannot drift apart on spelling — and `check_judgement_matches_registry()` asserts
star-by-star that they say the same thing. They are **not a quality ranking**: a good
`PRODUCT_ABSTRACTION_FROM_SOURCE` is worth more to a reader than a timid
`SOURCE_SUPPORTED_SEMANTIC`. They say only what can be defended by pointing at a book.

One implication is enforced at construction, and it is the one that must hold: **a star may not
declare `SOURCE_SUPPORTED_SEMANTIC` unless its `doctrine` is `DOCTRINE_COMMON`** — you cannot restate
a semantic field the sources have not settled. Symmetrically, a star publishing on an unsettled basis
(`fidelity = SOURCE_PENDING`, which is Thiên Không alone) may not claim `DOCTRINE_COMMON`. Note that
`fidelity = SOURCE_PENDING` is a different statement from the *status* `SOURCE_PENDING`: the status
withholds the meaning entirely, the fidelity level says a meaning **is** being published on an
unsettled base.

**Nothing in this file is source-locked, and `provenance_audit()["sourceLocked"]` is asserted to be
`0`.** Two independent reasons, and either alone is sufficient: the placement records in `sources.py`
are all `SOURCE_PENDING` (the work is named, the page is not), and a placement source may never
license interpretation at all — `sources.assert_scope` raises `ScopeViolation` for exactly that
category error. Each speaking star still cites the engine placement record it stands on, so the
provenance chain is *where the star goes* → locked to a named work, pending a page; *what it means* →
this product, saying so.

### What it may not do

**No pairwise interaction rules were added — zero.** A rendered line names one star and speaks about
the palace's domain. It never says one star acts on another, and
`check_fate_reader_aux_stars.py` proves it by running **2,475 rendered lines** through
`causal_guard.claims(..., strict=True)`, the mode reserved for copy this codebase writes itself. The
distinction `causal_guard` exists to hold — compositional synthesis is free, doctrinal interaction
needs a named rule — is untouched.

That check earned its keep immediately. The first build rendered boundaries under the heading
**"Giới hạn luận giải"**, and `giải` is a `RESOLVES` verb; a boundary sentence already contains two
things the guard reads as factors — the star's own name, and the stage **Suy** hiding inside the
phrase *không suy ra* — so all **375** rendered boundaries became causal claims in strict mode while
the registry's own self-test, which did not know the heading, reported clean. The stem is now "Giới
hạn của cách đọc này", and the causal scan lives in `palace_mechanism.selftest()`, where the
templates are, rather than in the registry: a meaning is safe or unsafe **as rendered**, and the stem
is part of what is rendered.

### Verifying it

```powershell
cd webapp
python tools\check_fate_reader_aux_stars.py
```

Seven groups: coverage against the engine's inventory, provenance, projection across all twelve cung,
the causal guard, palace bodies on **8 charts × 12 cung** (12 of them vô chính diệu), role/column
agreement, and the "no star reads identically on two different axes" test. `aux_stars.selftest()` and
`palace_mechanism.selftest()` both run inside it, so the check suite is one command. The 60-chart
`check_fate_reader_reading_v2.py` sweep — including check 48, the semantic-drift test that every
collapsed sentence is approved text or a declared template — passes 87/87 with the registry live.

### Coverage was proved. Fidelity is a separate question, and it has its own audit

Everything above answers *is every star accounted for, and does its meaning reach every palace it is
licensed for*. It does not answer *is the sentence we publish the thing the doctrine says, and does
the twelve-palace projection still mean that by the time a reader sees it*. That second question is
not derivable from code, so it is answered by a reviewer and then **bound to the code it judged**:

```powershell
cd webapp
python tools\fate_reader_aux_star_provenance_audit.py
```

[`docs/aux_star_semantic_provenance_audit.md`](./docs/aux_star_semantic_provenance_audit.md) is the
readable form of the audit; the tool is the source of truth. It carries one provenance label per
published meaning — `SOURCE_SUPPORTED_SEMANTIC` 27, `PRODUCT_ABSTRACTION_FROM_SOURCE` 34,
`PRODUCT_INTERPRETATION_ONLY` 7, `SOURCE_PENDING` 1, over the **69** stars this registry wrote a
meaning for — asks the *registry* which stars those are rather than trusting its own list, and
**fingerprints every sentence it formed a verdict about**, so editing a meaning without re-reading
that star fails the run instead of leaving a stale verdict attached to changed text.

**That guard has now been exercised for real.** `FR_AUX_STAR_REGISTRY_v1.1` acted on the audit, every
fingerprint moved, and each changed star was re-read before a new digest was pasted — which is the
process, not a formality. Tam Thai's star-level label came *down* from
`PRODUCT_INTERPRETATION_ONLY` to `PRODUCT_ABSTRACTION_FROM_SOURCE` as a result, because the clause
that had earned it (*"hơn mức phần thực đang có"* — doctrine says **lift**, not **inflate**) was
removed.

Its findings were about the **projection layer, not the registry's meanings**, and v1.1 answered
them. `favourable` and `difficult` were byte-identical in all five axes for **69/69** stars because
only `core` carries a placeholder, and an axis override rewrote `core` alone — two thirds of every
auxiliary reading was unprojected; `AxisReading` now overrides all three and withholds what it does
not rewrite. `dp.leaks()` is a 30-phrase noun blocklist, which is why 45 cores reached the health
axis by noun substitution with **zero** flagged, including *"Nền sức khỏe hay vướng giấy tờ, quy định
và lời ra tiếng vào"* — a faithful reading of Quan Phù standing in a domain that cannot hold it;
`native_axes` is now checked before the substitution rather than after it. The eleven clause-level
findings of §8.2 were resolved — 6 retired, 4 rewritten, 1 withheld — and both halves of that decision
are kept: `aux_stars.RETIRED_CLAUSES` guards the fragments live, and
`RESOLVED_CLAUSE_FINDINGS` records why. `check_v11_remedies()` asserts each finding rather than
printing it, because a finding that only ever printed is a finding that can come back in silence.

Two findings are deliberately **not** acted on, and both are named in
[`docs/aux_star_semantic_fidelity_v11.md`](./docs/aux_star_semantic_fidelity_v11.md): the dimension
contract still excludes nothing on four of five axes (fixing it means writing new doctrine), and
Địa Không / Thiên Không / Tử Phù still share one `(dimensions, role)` cell (separating them is a
doctrine decision, not a mechanism change).

### "Not source-locked" was never "may not be read" — the publication policy audit

The sentence that keeps being inferred from this codebase is *"chưa source-lock đầy đủ thì không được
luận"*, and it is **wrong**. There is no `sourceLocked` boolean anywhere. The decision is
`claims.interpretation_publishable()`, which routes by *registry* and has three lanes: the
edition-locked one (`interpretation.publishable`), the **product-approved one**
(`product_interpretation.publishable`, which has no provenance check at all because a product
interpretation does not rest on an edition), and a synthesis fallback that is still purely
provenance-based.

The misreading is easy to come by and expensive: read `interpretation.py` alone and the app appears
able to speak about **4 of 14** chính tinh. Measured against the live registries it speaks about
**14 of 14**, because `PR_STAR_AT_MENH_*_v1` covers all of them — 63 of 63 product rules are `ACTIVE`
and publishable, against 4 of 14 in the source-locked lane and 4 `VERIFIED` sources out of 42. So
`SOURCE_PENDING ≠ UNPUBLISHABLE` is not a proposal; it is the behaviour already shipping. Provenance
stays honest while it happens: `PROVENANCE_PRODUCT_POLICY` ranks **below** `LOCKED` and the claim
takes the worst of its sources, so a product-approved sentence can never report as edition-locked.

[`docs/publication_policy_audit.md`](./docs/publication_policy_audit.md) is the full audit — what the
policy actually does, the three places source-lock is still broader than it needs to be, the four
places `SOURCE_PENDING` already publishes honestly, and the list of refusals that must stay. Tuần/Triệt
is the case worth knowing: `PR_TUAN_v1`/`PR_TRIET_v1` publish today as **modifiers** of the palace
they sit on, while `FR_TUAN_TRIET_INTERPRETATION_v1.0` stays `SOURCE_PENDING` and keeps refusing the
causal proposition — the same star, published as "conditions how this expresses" and withheld as
"acts on that". The audit also settled the auxiliary-star positional-strength question: it is **not**
blocked by source policy at all — `tuvi._BRIGHTNESS` held the 14 chính tinh only, so there was no
miếu/hãm data for a phụ tinh to be conditioned on, and the consequence was an *over*-claim (§6.1),
not a withheld reading. **That gap is now closed** — see the next section.

---

## Positional strength for phụ tinh: `aux_star_positional.py`

The audit above ended with a decision waiting for a human: *do we adopt a positional-strength table
for the auxiliary stars, and if so do we condition the four sát tinh on it?* Both were approved, and
this is what they turned into. Read
[`docs/aux_star_positional_strength_audit.md`](./docs/aux_star_positional_strength_audit.md) for the
full classification; this section is the shape of the code.

**It removes an over-claim; it does not add content.** Until now a chart with **Kình Dương at Dậu
(hãm)** printed *"quyết đoán, dám cắt phần thừa và dám chịu phần khó"* — the **miếu** reading —
because nothing in the pipeline knew the two cases differed. The `favourable` half of four sát tinh
was published unconditionally for a proposition doctrine grants conditionally. Conditioning it makes
the reading more cautious, which is why this is worth doing at all.

### Three modules, each keeping what it already owned

| Module | Adds |
| ------ | ---- |
| `tuvi.py` | Owns **three** độ sáng tables now: `VI_THAI_THU_LANG_v1.0` for the 14 chính tinh, `FR_AUX_POSITIONAL_STRENGTH_v1.0` (product-chosen, SOURCE_PENDING) for 4 sát tinh, and `VI_THAI_THU_LANG_AUX_v1.0` (PARTIALLY_VERIFIED, same work as the chính tinh table) for 6 more phụ tinh. Plus `_AUX_BRIGHTNESS`, `AUX_BRIGHTNESS_TABLE_FOR_STAR`, `aux_brightness_table_for()`, `_aux_brightness()`, `aux_brightness_table()`, `aux_brightness_variance()`, and `auxBrightness*` in the disclosed ruleset. `_place_support_stars` / `_place_minor_stars` pass a grade to `_add_star`, so `star["bright"]` is populated for a phụ tinh exactly as it always was for a chính tinh. |
| `aux_star_positional.py` | The classification of **all 90** stars and nothing else. Three states, five structural reasons, `audit()`, `selftest()`. |
| `aux_stars.py` | `AuxStar.by_state` — band → `(favourable, difficult)` — and `for_palace(name, palace, grade="")`. |
| `palace_mechanism.py` | `aux_star_grades()` reads the grade off the chart, and `TPL_AUX_BOTH_SIDES_STATE` names it in the rendered line. |

**No new scope, authority, rule family or framework.** The bands are
`product_interpretation.BRIGHTNESS_BANDS` — the same `STRONG / NEUTRAL / WEAK` the chính tinh
modifier uses — so there is no second vocabulary to keep in step.

### The tables: ten stars over two authorities, and the coverage is exact

`FR_AUX_POSITIONAL_STRENGTH_v1.0` is **product-chosen**, `reviewStatus = SOURCE_PENDING`, and is
deliberately **separate** from `VI_THAI_THU_LANG_v1.0`: folding a SOURCE_PENDING product table into
one pinned to an author and a work would downgrade the provenance of all 168 chính tinh cells to buy
four sát tinh a grade.

* **Kình Dương** (Lộc Tồn + 1) reaches exactly 8 branches, **Đà La** (Lộc Tồn − 1) the complementary
  8, and Lộc Tồn never sits at tứ mộ. The classical split — sáng at tứ mộ, hãm at tứ chính (Kình) /
  tứ sinh (Đà) — **partitions both reachable sets exactly**: 8/8 each, nothing left over and nothing
  inferred. That is the strongest adoption case in the lục sát.
* **Hỏa Tinh / Linh Tinh** reach all 12 and are graded by the branch's tam hợp cục against their own
  hỏa: hỏa cục miếu, mộc cục đắc, kim cục bình, thủy cục hãm. 12/12 each.

**`VI_THAI_THU_LANG_AUX_v1.0` (v1.1) grades six more, and is the better-sourced of the two.** It is
the *same work* the fourteen chính tinh are graded from — Vân Đằng Thái Thứ Lang, *Tử Vi Đẩu Số Tân
Biên*, §3 "Đặc tính các sao" — so độ sáng for chính tinh and phụ tinh now comes out of one book
rather than two. `reviewStatus = PARTIALLY_VERIFIED`: author, work and section are locked and the
entries were read verbatim; the printed edition and page are not, and it says so.

| Star | Đắc địa (everything else is hãm) | Entry |
| ---- | -------------------------------- | ----- |
| Địa Không, Địa Kiếp | Dần, Thân, Tỵ, Hợi | §3.21, one joint entry |
| Văn Xương, Văn Khúc | Thìn, Tuất, Sửu, Mùi, Tỵ, Hợi | §3.17, one joint entry |
| Thiên Hình | Dần, Thân, Mão, Dậu | §3.31 |
| Thiên Diêu | Dần, Mão, Dậu, Tuất | §3.32 — **its own table** |

**It is a two-band table because that is the source's own shape.** Every §3 entry reads "Đắc địa:
`<branches>`" then "Hãm địa: `<what follows>`" — the đắc branches are named and hãm is the
complement. Manufacturing Miếu, Vượng or Bình cells for these six would add precision the author did
not write. Đắc lands in `STRONG` and Hãm in `WEAK`, which is exactly the band pair `by_state` already
conditions on, so no new vocabulary appears anywhere.

`tuvi.AUX_BRIGHTNESS_TABLE_FOR_STAR` maps star → table id, because a cell is only as good as the
table it came from and nothing downstream should have to guess which of the two it is holding.

`FR_AUX_POSITIONAL_STRENGTH_ALT_v1.0` is the comparison column — **shown, never read**, exactly like
`_BRIGHTNESS_ALT_CELLS`, and surfaced per chart as `auxBrightnessVariance` (26 cells over the 8 check
charts). It is where the *losing* tables are kept: the Tỵ/Hợi-only reading of Không/Kiếp, the kim-cục
table for Xương, the thủy-cục table for Khúc, and the Trung Châu list for Hình. One tradition end to
end means a reading that lost is disclosed, never blended into a cell.

### 10 adopted, 0 contested, 80 not applicable — and how the contested eight resolved

The eight stars held back in v1.0 were held back because the method was wrong, not because the
sources were silent. Every recorded disagreement was a disagreement *between traditions*, found by
laying several schools' tables side by side. Those will never line up, and comparing cells across
schools can only produce a vote — which produces a table nobody wrote.

v1.1 asks one tradition instead, and three of the "school splits" dissolve on contact:

* **Không/Kiếp** — §3.21 is one entry with one list, all four tứ sinh. Same table for both stars, and
  the two-branch version is not this author's.
* **Xương/Khúc** — §3.17 is one entry with one six-branch list. It records each star's ngũ hành and
  still does not split the table, which answers "shared or per-element" directly.
* **Hình/Diêu** — the two rival lists were **never one star's**. Dần/Mão/Thân/Dậu is Thiên Hình's and
  Dần/Mão/Dậu/Tuất is Thiên Diêu's; they had been conflated. A per-cell vote between them would have
  produced a hybrid for one star and left the other one simply wrong.
* **Tả Phụ / Hữu Bật → `NOT_APPLICABLE`.** §3.19 grades them purely by their company — *"gặp nhiều
  sao tốt đẹp: làm cho tốt đẹp thêm"* — and names no branch at all. That is an answer, not a gap: in
  this tradition their strength **is** the strength of what they support, so an intrinsic table
  contradicts the reading it would belong to. The post-TTL "sáng ở tứ mộ" table is recorded in the
  audit doc and kept out of runtime.

Vietnamese doctrine grades độ sáng for the chính tinh, the lục sát and a short list of văn/hình
tinh; it does not grade Long Trì, Tam Thai or Bác Sĩ. Inventing cells for them would make the table
look complete and the reading fictional.

* **80 not applicable**, under five reasons: `NO_DOCTRINE` (40), `POSITION_IS_IDENTITY` (28, the vòng
  Thái Tuế and vòng Bác Sĩ plus Thiên La/Địa Võng/Thiên Thương/Thiên Sứ), `OWN_SCALE` (12 — vòng
  Tràng Sinh **is** a twelve-stage scale, so a second one double-counts), `NO_DISCRIMINATION` (7 —
  *"Đào Hoa cư tứ chính"* is a placement statement, not a grade) and `GRADED_OTHERWISE` (5 —
  Khôi/Việt are graded day/night, Thiên Mã by its company, and now Tả Phụ/Hữu Bật by theirs).

`hasDoctrine` is reported as ADOPTED ∪ CONTESTED = 10. A fourth count carrying the same information
would only be a way for two fields to disagree.

**Canonical drift, stated rather than hidden.** Choosing this authority exposes two places where the
shipped product-chosen table does *not* match it. Kình Dương and Đà La are graded **Miếu** at tứ mộ
where §3.14 says **Đắc** — the same cells, one grade name apart, and both fall in `STRONG`, so no
printed sentence changes. Hỏa Tinh and Linh Tinh are the real divergence: the shipped tam-hợp table
gives four bands, while §3.16 gives one contiguous đắc run (Dần, Mão, Thìn, Tỵ, Ngọ), which puts
Thìn on the opposite band. The four sát tinh stay on the product-chosen table by an explicit product
decision, so this is recorded, not repaired — see the audit doc §7.1 for the three ways forward.

### A grade conditions the expression and never the meaning

`core` is byte-identical at every band, and the check tool asserts it: Kình Dương at Thìn and Kình
Dương at Tý are the **same star**; what moves is how cleanly and at what cost the tendency comes out.
`AuxStar.__post_init__` refuses a band that declares only one of the two halves, exactly as it
refuses a one-sided INTERPRETABLE star — a `WEAK` band with only the cost left is precisely where
"Hãm = xấu" gets in, and it would look reasonable on the way in.

The rendered line carries the grade **and the caveat in the same sentence**:

> Ở vị trí này, Kình Dương ở mức Miếu — mức sáng nói về cách biểu hiện, không phải tốt hay xấu. Khi
> biểu hiện thuận, …; khi lệch, …

A caveat one line away is a caveat the eye skips.

### `product_interpretation.py:1687` is deliberately **not** loosened

The earlier audit proposed widening that loop so `PR_BRIGHTNESS_*` could attach to a phụ tinh firing.
It was not done. Those modifiers only fire alongside the firing they `modifies`, and those are
`PR_STAR_AT_MENH_*`, which exist for chính tinh only; reaching phụ tinh needs a new
`PR_AUX_STAR_AT_MENH_*` rule family. But auxiliary-star meaning already has an owner — `aux_stars.py`,
whose own docstring forbids "publishing a second answer for the same star". That family would be a
second owner, i.e. new architecture. The modifier mechanism that owns phụ tinh expression is
`aux_stars`, and the grade goes there.

### Verifying it

```powershell
cd webapp
python tools\check_fate_reader_aux_stars.py     # sections 7, 7b, 7c
```

On 8 real charts it proves: 90/90 classified; the table grades exactly the adopted set and exactly
the branches each adopted star can reach (a missing cell is a silent fallback, a surplus cell is
decoration that looks like doctrine); **0** adopted stars appear ungraded on a real chart; `core` is
constant across bands; each band yields a *different* expression pair; each band keeps both halves;
the **65** unadopted speaking stars read identically whether or not a grade is passed; and the
comparison column discloses at least one cell. Section 7c prints the BEFORE/AFTER rather than only
asserting it, because a reader being able to see the condition is the whole point.

### The four layers, and the one line that contradicted the chart

[`docs/four_layer_audit.md`](./docs/four_layer_audit.md) maps the app onto FACT → KNOWLEDGE →
REASONING → PRESENTATION and asks whether Layer 3 is locked too tight. It is not: **63 product rules
cover the whole product with no combination table at all** — no 14×12 star×palace, no 90×12
aux×palace, no star×hóa. `synthesis_roles.domain_core_firings` rebuilds the approved
`PR_STAR_AT_MENH_*` rule as the resident `DOMAIN_CORE` of *any* palace and `domain_projection` casts
it into that palace's axis, which is Layer 3 projecting a premise rather than a table enumerating
one. Seven of the eight cases audited were already correct, and `architecture_synthesis.py:42-50`
forbids deriving meaning from a star-family name in exactly the two examples anyone would try.

What the audit did find is sharper than a missing permission: `Firing.state_vi` hard-coded
`"{subject} thủ Mệnh."` for `SCOPE_STAR_AT_MENH` and never read `self.palace`. Since
`domain_core_firings` mints precisely that scope at other palaces, every rebuilt core announced
itself as sitting at Mệnh — **13 of 13 on one chart, 38 of 38 across three**, on a chart whose Mệnh
held a different star entirely. That is not a Layer 4 embellishment, it is a Layer 1 statement
contradicting the chart it describes. Nothing rendered it yet, which is exactly why it was worth
fixing at the source rather than in the consumer that would eventually have shipped it. The property
now reads `self.palace`, reusing the repo's existing `"… tại cung {palace}"` phrasing, and the drift
is provably zero: `evaluate()` only ever fires that scope at Mệnh, so every firing that reaches
`claims.py` takes the old branch and the product-claim fingerprints are byte-identical across three
charts.

One finding is deliberately left for a product decision — brightness fires at **Mệnh only (1 of
14)** even though every resident chính tinh carries a độ sáng and all three `PR_BRIGHTNESS_*` rules
are `ACTIVE`. Both premises are present and the composition is simply never formed, so Layer 3 is
genuinely under-permitted there; but granting it adds a modifier line at thirteen palaces on every
chart, and making the app say more is not what that audit was for. §5 of the audit records the exact
mechanism and the minimal patch.

---

## One factor set, one definition

`product_synthesis.palace_firings()` is the rebuild of the missing resident `DOMAIN_CORE`, extracted
out of `synthesize_palace` so both composers read the identical set. Two copies would put a
structure in one section of the drill-down and not in the other — a bug that is invisible until
somebody reads both.

### The body is ordered, and the flat keys stay

`cards.sections()` adds a `blocks` list — `{title, kind, items}` — and still fills `luanGiai`,
`chieuSau`, `matThuan`, `diemCanLuuY`, `noiGon`. Both are deliberate: the flat keys are what the
PDF writer, the review packages and the layout audit read (`luanGiai` *is* the audit's definition of
"primary interpretation content"), and emptying them would not fix those readers, it would make them
report a palace as having no content. Nothing is shown twice — `renderDeepBody`, `_deep_rows` and
`check_fate_reader_pdf_v2_matches_page` all branch on `blocks` and ignore the flat keys when it is
present. `kind` is safe to carry because `walk_strings` already skips that key, so a layout hint can
never be mistaken for a sentence somebody wrote.

### BEFORE / AFTER — Cung Quan Lộc, reference fixture

| | |
| - | - |
| **Before** | `Trong trục này, cung Quan Lộc là phần phong cách làm việc… Cơ chế phía sau: Suy tại Quan Lộc cùng nhấn vào cách giữ sức… Đã tính cả: Suy tại Quan Lộc.` |
| **After** | `Cơ chế nền` → **Cấu trúc nền của cung này là Tử Vi (Vượng) + Thiên Tướng (Vượng) tại Quan Lộc**, each projected into *công việc, sự nghiệp và vai trò xã hội*; `Yếu tố gây áp lực` → **Địa Kiếp, Thiên Diêu, Thiên Không, Thiên La, Phục Binh**; `Cách cơ chế này biểu hiện` → **Suy tại Quan Lộc**, now a modifier rather than the thesis |

### Regression, re-run for this pass

| Script | Result |
| ------ | ------ |
| `check_fate_reader_reading_v2.py` | **87/87** — 83 existing plus checks 84–87 for this pass |
| `check_fate_reader_user_reading.py` | **64/64** |
| `check_fate_reader_deep_interpretation.py` | **27/27** |
| `check_fate_reader_synthesis_priority.py` | **26/26** |
| `check_fate_reader_14_architecture.py` | passes, 8 charts |
| `fate_reader_v2_semantic_freeze.py` | `semanticSnapshotId` still `463fe46fbe7009b7` |
| `check_fate_reader_pdf_v2_matches_page.py` | passes, ratio 1.000 |
| `check_fate_reader_pdf_matches_page.py` | passes |
| `fate_reader_reading_v2_layout_audit.py` | `semantic_drift: 0`, 0 orphans |
| `check_fate_reader_domain_projection.py` | fails — **byte-identically on baseline with this change stashed**. Pre-existing, untouched |

The four new checks are the four properties this pass exists for, and each one fails *silently*
without them — the reading stays fluent and approved while ceasing to explain anything:

- **84** every drill-down arrives as ordered sections, in the declared order;
- **85** the resident chính tinh is named with its brightness, and never invented on a VCD palace;
- **86** no two palaces share a base mechanism once their names are removed;
- **87** no pressure factor is stated as a guaranteed event.

### Known gaps from this pass

- **No approved meaning exists for any phụ tinh, so the two star groups name and classify without
  explaining.** This is the one thing the brief asked for that the ruleset cannot currently support,
  and closing it is a *doctrine* decision — a rule set for the minor stars with a named source —
  not a presentation change. Deliberately not invented here.
- **`MAX_STARS_PER_GROUP` is 5 and the order is the engine's placement order**, not an
  impact ranking, because nothing sources one. A palace carrying more than five cát tinh shows the
  first five.
- **The period reading is untouched.** The same framework applied to đại vận / lưu niên is the
  obvious next step and was deliberately left for review first.

---

## Part 2 content acceptance — độ sáng that travels, and a rule read off its own axis

Four things were done in one round, and three of the four turned out to be the *same* defect wearing
different clothes: **a fact the engine had already computed was not reaching the sentence that needed
it.** None of them needed new doctrine, and that is the finding — the instinct on seeing a gap in a
reading is to reach for more Knowledge, and every time here the Knowledge was already present and
un-consulted.

### 1. PR #251 accepted, and merged with the retraction that was waiting for it

`FR_AUX_POSITIONAL_STRENGTH_v1.0` (`tuvi.py`) grades **four** of the ninety phụ tinh — Kình Dương,
Đà La, Hỏa Tinh, Linh Tinh — `SOURCE_PENDING` and deliberately **never `LOCKED`**, in a table
separate from the chính tinh one so adopting it cannot lower the provenance of the 168 cells already
pinned to a named work. Eight stars stay **contested** (Địa Không, Địa Kiếp, Văn Xương, Văn Khúc, Tả
Phụ, Hữu Bật, Thiên Hình, Thiên Diêu) and seventy-eight are `NOT_APPLICABLE` with a coded reason.

What made this more than a merge is that `main` had, independently, **withheld** those same four
stars' favourable half — `aux_stars.BRIGHTNESS_CONDITIONED` names the identical four — with a
`one_sided_reason` that says, in terms, *"the source grants it conditionally on miếu/hãm, and the
engine's brightness table only covers chính tinh"*. The PR supplies exactly that table. They are two
halves of one repair, and resolving them as one is why the BEFORE/AFTER now reads:

| Kình Dương @ Phúc Đức (Dậu, Hãm) | |
| - | - |
| BEFORE (thuận) | *(withheld — the condition could not be stated)* |
| AFTER (thuận) | chỗ vướng chỉ đúng phần cần rèn, và cách xử lý học được ở đây thường bền hơn |

Three decisions inside that merge are load-bearing:

- **Precedence is `written domain half > positional half > projected generic half`.** A hand-written
  `by_axis` sentence is never displaced by a projected one, and a grade never leaves Miếu and Hãm
  printing the *same* cost sentence — a grade that visibly changes nothing is worse than none.
- **`BRIGHTNESS_BOUNDARY` split in two.** The unconditional caveat is about the *chart*, so it is
  false the moment the chart carries a grade; `BRIGHTNESS_BOUNDARY_GRADED` replaces it whenever a
  grade is known. Keying that swap on "did the halves move" instead printed *"lá số ở đây chưa cho
  biết vị trí"* on charts that plainly did.
- **`RETIRED_CLAUSES` now reads `unconditional_text()`, not `all_text()`.** The provenance audit's
  §5.1 finding against these four was *"in vô điều kiện cho một mệnh đề mà nguồn chỉ cấp có điều
  kiện"* — the **condition**, not the clause, was what was missing. So a retired clause may return
  inside `by_state` and only there, and only for a star whose table was adopted. Rewording around the
  guard instead would have left it green while the same proposition came back under a synonym.

### 2. Độ sáng reaches every palace — a reasoning gap, not a doctrine gap

The FACT (`star.bright`) is on all twelve palaces; the Knowledge (`BRIGHTNESS_BANDS` plus three
`PR_BRIGHTNESS_*` rules) is written about *"thiên hướng của sao"* with **no reference to Mệnh
anywhere in it**. Only the firing was Mệnh-only, so Thái Dương Hãm at Tài Bạch was read in the exact
wording of Thái Dương Miếu.

`evaluate()` §25b fires the *same three rules* at every other palace that has a resident chính tinh,
attached to that palace's own `PR_PALACE_*` rule exactly as vô chính diệu (§26) and Tuần/Triệt (§24)
already are. No `14 × 12` rule family, no change to the canonical table, and Mệnh keeps modifying
`PR_STAR_AT_MENH_*` so a firing that read correctly all along is not silently re-anchored.

| | over 8 charts |
| - | - |
| chính tinh carrying a grade | 112 |
| BEFORE — read with that grade | **10 (8 %)** — Mệnh only |
| AFTER | **112 (100 %)** |

A vô chính diệu palace correctly gets **no** §25b firing — the star is not there — and what the
reader sees is the borrowed pair, which the engine already writes as `Thiên Đồng (Vượng)`. Verified
on 14 VCD palaces.

`check_fate_reader_brightness_propagation.py` also asserts the two properties that would let this
become a verdict: every band keeps **both** faces, and every brightness firing declares **no topic**,
so it is admitted only through the firing it modifies and can never become a paragraph of its own.

### 3. The real cause of the 49 unanchored lines in 2.5

Found by **attribution**, not by reading the sentences: `synthesis_roles.domain_core_firings()`
rebuilds `PR_STAR_AT_MENH_*` at non-Mệnh palaces so every domain can see its resident structure —
correct, and necessary — but those rules **declare a topic**, and `project_sentence` passes a
topic-declaring rule through **verbatim**. That short-circuit is right only while a rule is read
inside its own topic. Off its own axis it published a personality sentence unchanged:

> **2.5 Sức khỏe** — *"Giao tiếp linh hoạt, dễ tạo quan hệ rộng."*

So `_is_domain_agnostic` now asks *"is this rule speaking inside its own domain **here**"* rather
than *"did it declare a topic"*, and `project_sentence` gained `require_domain`: for a cross-axis
sentence, "the table had nothing and there is no placeholder" means **withhold**. That is not a
missing doctrine — it is declining to publish a sentence in a domain nobody wrote it for.

| | baseline | after |
| - | -: | -: |
| unanchored lines in 2.5 (14 charts) | **49** | **14** |
| distinct leading strengths | 7 | **10** |
| `nothing is withheld by accident` (§14) | passes | **passes** |

The identity path (`_project_one`) is deliberately **not** gated. `user_summary_vi` names the
*structure*, and a structure is the same structure in any domain — the same argument that lets độ
sáng travel. Gating it left Phu Thê with no identity at all, which check 16 correctly called worse.

### 4. What reading twenty charts found that no lint did

`fate_reader_part2_acceptance.py` tags every Part 2 palace with the cases it exercises and prints a
sample per case, so no case is represented only by whichever chart sorted first. All required cases
appear: 128 one-chính-tinh, 76 two-chính-tinh, 36 vô chính diệu, 88/68/37/21/66 Miếu/Vượng/Đắc/Bình/Hãm,
40 Tuần, 40 Triệt, 20 Thân cư, 20 of each Tứ Hóa, and all four positional stars at multiple states.

Three defects were visible only in the prose:

- **The same insight under two headings.** A `REL_CHANGES_EXPRESSION` relation restated the
  modifier's own meaning with the pair named — *"Cự Môn (Vượng) làm Thai ra ngoài theo kiểu khác —
  Thiên hướng của sao biểu hiện thẳng và rõ"* — directly beneath the line that had just said it.
  Layer 3 may derive it; Layer 4 does not need to tell it. Dropped when the payload is a meaning the
  block already carries.
- **Two domains named in one sentence.** *"Hữu Bật đặt vào **nhà cửa, chỗ ở và tài sản giữ lâu**:
  **Tài chính** thường xoay xở được…"* The axis subject is generic by design — one noun serves four
  palaces — which is fine for the family axis and wrong for **Điền Trạch**, **Nô Bộc** and **Thiên
  Di**. `dp.PALACE_SUBJECT` narrows the noun where the axis misnames the palace. No meaning changes.
- **A caveat that contradicted its own paragraph** — see `BRIGHTNESS_BOUNDARY` above.

### The performance finding, which was not the point but mattered

§25b's extra firings pushed V2 composition from **2.02 s to 3.82 s** and failed
`check_fate_reader_reading_v2` check 46 (`V2 ≤ V1`). The cause was pre-existing and merely exposed:
`_star_fact_id` and `_palace_fact_id` **rebuild the entire canonical fact list per lookup** —
7,471 + 2,687 rebuilds in one V2 build, about **9 of its 10 profiled seconds**. `evaluate()` now
indexes once per call and shadows the two helpers.

**V2 3.82 s → 0.47 s**, comfortably below the 2.02 s baseline. Proven answer-identical over four
charts: **0 firings removed**, 52 added, and every one of the 52 an off-Mệnh brightness firing.

### Regression, this round

| Script | Result |
| ------ | ------ |
| `check_fate_reader.py` | passes |
| `check_fate_reader_reading_v2.py` | **87/87** |
| `check_fate_reader_synthesis_priority.py` | **26/26** |
| `check_fate_reader_deep_interpretation.py` | **27/27** |
| `check_fate_reader_causal_guard.py` | **39/39** |
| `check_fate_reader_aux_stars.py` | PASS |
| `check_fate_reader_brightness_propagation.py` | PASS *(new)* |
| `check_fate_reader_domain_projection.py` | **`DOMAIN_INTERPRETATION_READY_FOR_REVIEW`** — was failing on baseline |
| `check_fate_reader_14_architecture.py`, `_user_reading`, `_board`, `_compare`, `_export` | pass |

### Knowledge gaps left open, deliberately

- **~~The eight contested phụ tinh keep no độ sáng table.~~ Closed in v1.1.** It did need a reviewer
  to choose a source, and that is exactly what happened: one tradition was named
  (`VI_THAI_THU_LANG_AUX_v1.0`) and read end to end. Six are now adopted from it; Tả Phụ and Hữu Bật
  are `NOT_APPLICABLE` because that tradition grades them by their company rather than by địa chi.
- **`FR_AUX_POSITIONAL_STRENGTH_v1.0` stays `SOURCE_PENDING`.** Source-locking it would be inventing
  a page number, which is worse than a declared gap. The newer auxiliary table reaches
  `PARTIALLY_VERIFIED` — author, work and section locked, edition and page not — and the two are
  **not merged**, because §3.16 of that work grades Hỏa Tinh and Linh Tinh differently from the
  shipped table. That divergence is recorded above rather than resolved quietly.
- **Hỏa Tinh and Linh Tinh keep their hand-written domain halves at the health, wealth and family
  axes, so their grade does not move those two sentences** (`conditioned` is False there). Writing
  4 stars × 5 axes × 3 bands of conditioned domain text is the corpus rot `aux_stars` refuses; the
  grade is still named in the boundary line. Declared, not hidden.
- **~~A hand-written `by_axis` sentence still uses the axis noun.~~ Fixed.** It was not a content
  decision after all. `substitute_noun` now narrows a *written-out* axis noun to the palace's own,
  for the three palaces `PALACE_SUBJECT` already covers, and `aux_stars._resolve` routes written
  readings through it. Văn Xương at Điền Trạch now reads *"Nhà cửa và tài sản giữ lâu đi bằng giấy
  tờ…"*, and Thiên Hình at Nô Bộc *"Quan hệ đồng sự…"* instead of *"Công việc…"*. Nineteen readings
  across nine stars were affected. No sentence was rewritten and no proposition moved: it is the
  same Layer 4 wording rule `PALACE_SUBJECT` was added for, which had only ever been applied to the
  *projected* half of the corpus. The leak filter is deliberately **not** run on written readings —
  blanking curated text on a vocabulary match would trade a domain-correct sentence for silence.
- **~~14 unanchored lines remain in 2.5.~~ Now 0**, and neither the threshold nor the findings were
  touched. All 14 were five distinct sentences, audited one at a time:
  - **Four were false positives** — genuine health prose the anchor list did not recognise. It had
    `sức`, `mệt`, `hao` but not `khỏe`, `chăm sóc`, `sinh hoạt` or `nếp sống`, all of which the
    health corpus actually writes. Those four anchors were added.
  - Bare `chăm` was **rejected** even though it looks like the obvious addition: it is a prefix of
    `chăm chỉ` (diligent), which is productivity vocabulary and precisely what §9 says a health card
    must not become. The one sentence that needed it was made unambiguous instead — *"cách chăm"* →
    *"cách chăm sóc"*, a wording fix rather than a widened test.
  - **One was a real defect**, and it was fixed at Layer 3 where it belonged: the `DIM_DECISION_STYLE`
    health practice line (*"Đặt sẵn một ngưỡng dừng khi còn tỉnh…"*) never named the body, unlike all
    sixteen of its siblings, so it read equally as spending or work discipline. It now says *"một
    ngưỡng dừng **cho sức**"*. The proposition — pre-commit the stopping point while you can still
    judge it — is unchanged; only the referent is explicit.
  The threshold stays at one line per chart. It was not lowered to zero: a chart may still
  legitimately produce a structural line, and pinning a measurement to today's corpus turns a
  property test into a snapshot.

## Part 3 content acceptance — a period that says what it does to the chart

Part 3 was structurally complete and semantically empty. Every đại vận had a reading, every reading
traced to an approved claim, all 87 `check_fate_reader_reading_v2.py` checks were green — and eight
decades read as eight restatements of the same natal chart. The root cause is one line of
composition, and it is worth naming precisely because nothing in the check suite could see it.

### The root cause: a period reading was the natal reading with its subject swapped

`topic_narrative._compose` builds a topic and a period through the *same* path. With `period=True`
exactly two things change:

1. the subject becomes *"Giai đoạn này"* / *"Năm nay"*;
2. the thesis becomes *"{subject} nhấn vào {theme names}."* instead of the natal `DIMENSION_THESIS`.

Everything else — `explanation`, `strengths`, `challenges`, `practical_expression`,
`summary_bullets` — is `rule.luan_giai_vi`, `positive_expression_vi`, `risk_expression_vi`,
`DIMENSION_DEPTH` and `DIMENSION_MANIFESTATION` **verbatim**. Those are statements about the
*person*. So a decade's body was the natal reading of the palaces it activates, and there was no
sentence anywhere in Part 3 saying what the decade *did* to the chart. That is not a Knowledge gap:
the facts were all on the record, and nothing consulted them.

Three consequences followed from the same shape, and a fourth was a plain bug:

| | Before |
| - | ------ |
| **3.0 was a list, not a trajectory** | Eight ticks, each with a theme synthesised from its own palace, and no statement relating any period to the one before it. `deep_interpretation.rhythm_arc` existed and was wired to **1.5** only. |
| **The current đại vận was not the deepest** | `is_current` added `chieuSau` and a transition block; `luanGiai`, `matThuan`, `diemCanLuuY` were produced identically for all eight. |
| **Lưu niên was a second horoscope** | `_current_year` calls the same `_period_blocks` on the year's palaces. The decade appeared only as the label *"Nằm trong giai đoạn 33–42 tuổi"*. |
| **The year's chiều sâu was the decade's, word for word** | `for_period(year_dims)` and `for_period(period_dims)` both intersect the *same* natal tensions and take the top two, so on the fixture the year's two `chieuSau` lines were byte-identical to the decade's. Two blocks, one sentence, and no check compares two different nodes. |

### The repair is a projection, and it introduces no doctrine

`deep_interpretation` is the layer whose contract is *"introduces no meaning — only a RELATIONSHIP
between two meanings the chart already declared"*, which is exactly the missing statement. Five
functions, all synthesis over facts already on the record:

| Function | Says |
| -------- | ---- |
| `period_projection` | what the period **brings forward** out of the natal chart, what **recedes**, and the domain that now carries it |
| `period_move` | one clause per tick — where this period stands in the sequence |
| `period_trajectory` | 3.0's own reading: the presented span as one movement, and where the reader is in it |
| `period_step` | how the current period differs from the one before and the one after |
| `year_in_period` | which part of the decade's emphasis the year continues, and what it adds |

Every one is an **intersection with `natal_dims`**, so a period can name only what the chart already
declared — the same gate `for_period` already applied to tensions. Nothing computes a boundary, an
age or a date; no named rule is required for the conclusion sentence, because the premises are FACT
plus approved Knowledge (`DIMENSION_THEME`, `PALACE_FRAME`) and the relation is stated, not asserted.

Four decisions inside it are load-bearing:

- **The projection reads the period's *published* themes, not its palace's dimensions.** Those are
  different sets — `plan_period` ranks over the whole activation triad — so a decade on Điền Trạch
  published *"nhấn vào chiều tri thức và phân tích và độ ma sát"* while its palace declared *quan hệ
  với môi trường*. Sourcing them separately put two statements about the same decade's emphasis side
  by side naming different things. Only the projection existing made that visible.
- **"What recedes" is measured against the period's whole activation scope**, not the two dimensions
  it leads with. A dimension the decade reaches through its tam phương has not gone quiet because it
  is not the headline, and saying it had would be false about the same chart.
- **The year is compared against the decade's scope too.** Against the headline pair alone, four
  charts in five came back *"the year does not continue the decade's line"* — true, negative, and
  the answer almost every year on almost every chart.
- **The projection is a node field, not two more `luanGiai` lines.** The reader meets the period's
  point above the natal evidence for it, and `luanGiai` stays approved rule prose, so check 77 ("no
  two đại vận are given the same reading") keeps comparing what it was written to compare.

`luanGiai` is now trimmed to **2 paragraphs for a period nobody is in and 3 for the current one** —
the only place depth is allowed to differ between periods, and the reason the current đại vận is
now genuinely the deepest rather than the same reading with a flag on it.

### BEFORE / AFTER, measured by `fate_reader_part3_acceptance.py`

Same tool, same charts, working tree versus `git stash`. Columns are per chart: trajectory lines in
3.0, ticks carrying a step line, periods carrying a projection, depth of the current period vs the
deepest other, comparison lines, year-layer lines, and whether the year's chiều sâu is the decade's.

| | 3.0 | move | proj | sâu(now) | sâu(khác) | so sánh | lớp năm | năm ≡ vận |
| - | - | - | - | - | - | - | - | - |
| **BEFORE** (5 charts) | 0 | 0 | 0 | 6–9 | 4 | 3 | 0 | 1 chart **YES** |
| **AFTER** (12 charts) | 2 | 8 | 8 | 15–17 | 6 | 6 | 1–3 | none |

21 faults over 5 charts before; **0 faults over 12 charts** after. The tool is a regression guard,
not just a report: `--strict` exits non-zero.

The fixture's current đại vận (33–42, Điền Trạch) now opens:

> Trọng tâm chuyển sang nhà cửa, chỗ ở và tài sản giữ lâu.
> Việc mười năm này làm với nguyên cục là đưa chiều tri thức và phân tích, độ ma sát lên trước —
> phần vốn đã có trong cấu trúc nền, không phải phần giai đoạn thêm vào.
> Đổi lại, cách ra quyết định và phong cách làm việc lùi xuống nền: vẫn còn nguyên trong lá số,
> nhưng mười năm này ít đọc qua phần đó hơn.
> Cùng một chiều tri thức và phân tích của nguyên cục, mười năm này cho nó biểu hiện chủ yếu qua
> nhà cửa, chỗ ở và tài sản giữ lâu — cùng một tính chất, khác chỗ hiện ra.

and its comparison block leads with the movement rather than three themes side by side:

> Khác với giai đoạn trước (23–32 tuổi, trọng tâm ở nền phúc đức…), giai đoạn này đưa trọng tâm về
> nhà cửa, chỗ ở và tài sản giữ lâu, nên cùng một nguyên cục được đọc qua một cửa khác.
> So với giai đoạn trước, phần mới được đưa lên trước là quan hệ với môi trường và độ ổn định.
> Giai đoạn kế (43–52 tuổi) chuyển trọng tâm sang công việc, sự nghiệp và vai trò xã hội, nên phần
> mà mười năm này làm nổi lên là một quãng có giới hạn chứ không phải nền cố định.

### What did not change, deliberately

- **Lưu nguyệt is still `LUU_NGUYET_NOT_READY`.** There is no deterministic monthly calculation, and
  filling the heading would be the one failure this section exists to prevent.
- **The UI and its lazy loading.** Three node fields (`projection`, `yearLayer`, `trajectory`) render
  through the blocks `layers` and `transition` already used; the arrival payload still ships one
  đại vận card, selecting another still costs one request, and the PDF exports the new blocks in the
  page's own order, so `check_fate_reader_pdf_v2_matches_page.py` stays exact.
- **No new architecture.** No period engine, no named configuration, no qualification table, no
  interaction matrix. Every sentence is a declared template in `DEEP_TEMPLATES`, so checks 48 and 59
  ("semantic drift = 0") cover them unchanged.
- **Part 2 was not touched.**

### Knowledge gaps this round did *not* close

- **`TENSION_DETAIL` does not cover every dimension pair**, so a period whose two loudest natal
  dimensions have no entry gets no `chiều sâu` at all. That is the honest behaviour and it is why
  the year's block is now frequently empty — the year genuinely adds nothing the decade is not
  already reaching. Closing it needs doctrine for the missing pairs, not code.
- **`PERIOD_PATTERN_RULES` is still empty** (§11), so no cách cục is completed across layers and a
  period still publishes structure rather than a verdict. Unchanged and deliberate.
- **A đại vận's own tứ hóa is carried as an activation record, never as a resident** (§10). The
  projection reads dimensions, so a decade whose only distinguishing factor is its transformation is
  read through the palace that transformation lands on rather than through the transformation
  itself. Naming it directly would need a period interpretation rule that does not exist.
