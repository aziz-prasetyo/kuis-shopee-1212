# Graph Report - kuis-shopee-1212  (2026-12-09)

## Corpus Check
- 45 files · ~180,285 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 1459 nodes · 3830 edges · 71 communities (55 shown, 16 thin omitted)
- Extraction: 86% EXTRACTED · 14% INFERRED · 0% AMBIGUOUS · INFERRED: 553 edges (avg confidence: 0.89)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Core Utilities & Test Fixtures
- Frontend UI & Frame Pipeline
- Deterministic Cipher Solver
- Shopee Screen Layout CV
- Synthetic UI Test Suite
- QuizSolver Orchestrator Core
- SumoPod Client & Pools
- Bidirectional Pun Arbitration
- Web Search & Snippets
- Search & Answer Guards
- Vision & OCR Strip Prep
- Frame Stability & Masking
- Model Capability Registry
- JSON & Stream Recovery
- Fake Response Test Helpers
- Confidence & PreSolve Cache
- Flask Server & ADB API
- Libtesseract OCR Pool
- Wordplay Seeds & Telemetry
- Flask Waitress Server App
- Quiz Prompt Templates
- Model Routing & Partner Grace
- Option Alignment Matcher
- Eco-Smart Emergency Tests
- ADB Auto-Clicker Engine
- BLOK SOAL Reuse & Visual
- System Prompt & Early Salvage
- Card Risk Classifier
- Benchmark CLI & Runners
- Tri-Ensemble Coordinator
- Config Profile Resolution
- Riddle & Joke Detection
- CLI Argument Parser
- HTTP/1.1 IPv4 Transport
- Pay-to-Win Arbiter Tests
- SSE Quiz Event Bus
- Balance & Pool Warmup
- Stall Cooldown & Fast Backup
- Cheap-Smart Model Probe
- Badge & Option OCR Cleanup
- Card Phase Detector
- Phonetic Pun Helper
- Riddle Lateral Prompt & Tests
- Phase-1 Concurrent Dedup Tests
- Graphify Agent Instructions
- Async Python Skill Patterns
- Eco-Smart Hedge Routing Tests
- Tri-Ensemble Cancel Tests
- Python Architecture & Anti-Patterns
- Shopee Quiz Profiles & Calibration
- In-Flight Cancel Handle
- Sibling Abort & Exact Pun
- Wikimedia HTTP Test Doubles
- Python Resource Cleanup Patterns
- Pytest AAA Patterns
- Calibrated Confidence Helper
- Python Type Safety Protocols
- Tailwind Design System Docs
- Frontend Design Skill
- Python Configuration Settings
- Python Error Handling Patterns
- Python Performance Optimization
- OCR Badge Shift Guard
- Python Project Structure Docs
- Flask Python Skill
- Python Code Style Standards
- Smart OCR Skill
- Quiz Assistant Package Root

## God Nodes (most connected - your core abstractions)
1. `QuizSolver` - 131 edges
2. `SumoPodClient` - 124 edges
3. `reset_model_caps()` - 72 edges
4. `_make_dummy_jpeg_bytes()` - 66 edges
5. `create_app()` - 51 edges
6. `extract_structured_card_ocr()` - 46 edges
7. `_make_fake_response()` - 42 edges
8. `get_model_caps()` - 38 edges
9. `CallProgress` - 34 edges
10. `parse_quiz_response()` - 29 edges

## Surprising Connections (you probably didn't know these)
- `run_probe_cheap_smart()` --uses--> `CallProgress`  [INFERRED]
  scripts/probe_cheap_smart.py → src/quiz_assistant/sumopod_client.py
- `run_probe_cheap_smart()` --uses--> `SumoPodClient`  [INFERRED]
  scripts/probe_cheap_smart.py → src/quiz_assistant/sumopod_client.py
- `main()` --uses--> `QuizSolver`  [INFERRED]
  scripts/run_benchmark.py → src/quiz_assistant/solver.py
- `main()` --uses--> `SumoPodClient`  [INFERRED]
  scripts/run_benchmark.py → src/quiz_assistant/sumopod_client.py
- `main()` --uses--> `QuizSolver`  [INFERRED]
  scripts/run_local.py → src/quiz_assistant/solver.py

## Import Cycles
- None detected.

## Communities (71 total, 16 thin omitted)

### Community 0 - "Core Utilities & Test Fixtures"
Cohesion: 0.05
Nodes (36): build_standalone_notebook(), main(), compute_stability_report(), crop_and_encode(), default_benchmark_dir(), detect_white_card_bounds_py(), discover_live_sessions(), _draw_padlock_icon() (+28 more)

### Community 1 - "Frontend UI & Frame Pipeline"
Cohesion: 0.05
Nodes (71): analyzeCardFrame(), Main High-Contrast Answer Hero Card, appendTerminalLog(), applyOverlayBox(), Frontend Session & Card State Machine, connectEventStream() SSE Client, detectActivePhoneViewport(), detectWhiteCardBounds() (+63 more)

### Community 2 - "Deterministic Cipher Solver"
Cohesion: 0.06
Nodes (31): atbash_transform(), caesar_transform(), CipherResult, decode_a1z26(), decode_morse(), deduce_pair_rule(), extract_acrostic(), _match_decoded_to_options() (+23 more)

### Community 3 - "Shopee Screen Layout CV"
Cohesion: 0.08
Nodes (29): LayoutCalibration, classify_visual_screen_state(), count_visual_option_rows(), crop_to_active_phone_viewport(), detect_active_phone_viewport(), detect_option_boxes(), detect_post_quiz_summary_visual(), detect_question_box() (+21 more)

### Community 4 - "Synthetic UI Test Suite"
Cohesion: 0.04
Nodes (15): _make_blurry_four_pill_card(), _render_answer_reveal_screen(), _render_question_only_screen(), test_answer_reveal_card_and_waiting_next_question_lifecycle(), test_blue_selection_vs_answer_key_reveal_and_pill_stillness(), test_early_return_quorum_cuts_off_slow_ddgs(), test_lyric_quorum_does_not_cutoff_slow_web_ddgs_when_lrclib_empty(), test_lyric_quorum_waits_for_web_source() (+7 more)

### Community 5 - "QuizSolver Orchestrator Core"
Cohesion: 0.05
Nodes (22): QuizSolver, reset_model_caps(), test_cipher_solver_emoji_lyric_translation_joke_pop_culture_and_opt_dep(), test_cli_warmup_banner_no_leakage_and_local_url_auth(), test_eco_smart_zero_overhead_and_adaptive_escalate(), test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release(), test_footer_alignment_universal_stall_breaker_text_fallback_stopwords_and_autolock(), test_niche_local_trivia_inapp_and_luna_uncertain_g35_escalate() (+14 more)

### Community 6 - "SumoPod Client & Pools"
Cohesion: 0.09
Nodes (29): degrade_model_caps_on_400(), SumoPodClient, test_active_cv_mask_gate_opt_a_anchor_no_tools_haiku_floor_and_dynamic_phase_dot(), test_anthropic_and_multi_provider_request_shaping_and_balanced_json(), test_bidirectional_pun_promo_prewarm_anthropic_jpeg_presolve_typo_and_fraction_solver(), test_client_keepalive_heartbeat_and_pool(), test_consistent_low_effort_across_turn1_and_turn2(), test_dashscope_param_mutual_exclusion_starvation_guard_and_joke_hedge_fresh_socket() (+21 more)

### Community 7 - "Bidirectional Pun Arbitration"
Cohesion: 0.07
Nodes (20): _classify_punchline_mechanism(), _collect_bidirectional_pun_ctx(), _compute_auto_phonetic_pun(), extract_ocr_last_resort_answer(), _extract_positive_phonetic_hits(), format_options_line(), _log_pun_scan(), _maybe_apply_phonetic_pun_override() (+12 more)

### Community 8 - "Web Search & Snippets"
Cohesion: 0.08
Nodes (20): _clean_text(), filter_relevant_results(), format_compact_snippets(), format_source_diag(), _is_lyrics_or_music_query(), is_source_ssl_disabled(), _is_ssl_error(), _is_word_or_idiom_query() (+12 more)

### Community 9 - "Search & Answer Guards"
Cohesion: 0.07
Nodes (14): normalize_search_mode(), extract_question_number(), has_tesseract(), is_answer_reveal_card(), is_answer_reveal_visual(), is_lyric_fill_in_blank(), is_option_dependent_question(), is_standalone_presolvable_riddle() (+6 more)

### Community 10 - "Vision & OCR Strip Prep"
Cohesion: 0.09
Nodes (19): _cache_blok_soal_ocr(), classify_ocr_text(), encode_vision_card(), enhance_card_for_vision(), ensure_vit_resolution(), extract_high_contrast_text(), extract_structured_card_ocr(), get_ocr_engine() (+11 more)

### Community 11 - "Frame Stability & Masking"
Cohesion: 0.09
Nodes (9): analyze_masked_card_frame(), _build_interior_masks(), grid_diff(), luma_grid_diff(), _mask_has_cells(), MaskedFrameStabilityTracker, min_shifted_grid_diff(), _to_rgb_image() (+1 more)

### Community 12 - "Model Capability Registry"
Cohesion: 0.08
Nodes (19): is_default_thinking_model(), model_supports_thinking(), model_supports_vision(), _as_dict(), _default_caps_for_model(), extract_completion_parts(), _get_field(), get_model_state_snapshot() (+11 more)

### Community 13 - "JSON & Stream Recovery"
Cohesion: 0.12
Nodes (21): _extract_balanced_json_object(), extract_partial_stream_answer(), _flatten_reasoning_text(), _normalize_aliases(), _normalize_alt_letter(), _normalize_idiom_variants(), _normalize_phonetic_scan(), _normalize_punchline_strength() (+13 more)

### Community 14 - "Fake Response Test Helpers"
Cohesion: 0.10
Nodes (29): _make_fake_response(), _make_status_error(), test_alt_reason_guaranteed_and_clean_verified_eco_single(), _side_eff(), _side_effect(), test_balance_calculation_and_flask_routes(), test_eco_smart_circuit_breaker_and_cooldown_fallback(), _fake_pool_create() (+21 more)

### Community 15 - "Confidence & PreSolve Cache"
Cohesion: 0.08
Nodes (8): calibrate_confidence(), _eco_verifier_for_risk(), _has_concrete_work_title(), _preferred_gemini_flash(), _PreSolveCacheEntry, _finalize(), _stop_pending(), _riddle_kind()

### Community 16 - "Flask Server & ADB API"
Cohesion: 0.14
Nodes (23): is_night_turbo_window(), create_app(), adb_status(), adb_tap(), balance(), cancel_requests(), config_endpoint(), control_spectator() (+15 more)

### Community 17 - "Libtesseract OCR Pool"
Cohesion: 0.11
Nodes (10): _clean_foreground_specks(), OCRGuardEngine, _run_one(), _pad_white_border(), PersistentTesseract, _safe_ocr_crop(), test_persistent_tesseract_close_is_idempotent(), test_safe_ocr_crop_eliminates_tiny_and_border_hairline_strips() (+2 more)

### Community 18 - "Wordplay Seeds & Telemetry"
Cohesion: 0.10
Nodes (4): build_wordplay_seeds_system_prompt(), _branch_b_diag(), CallProgress, test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle()

### Community 19 - "Flask Waitress Server App"
Cohesion: 0.10
Nodes (9): build_local_url(), format_warmup_banner(), _is_addr_in_use(), _is_wsl_env(), main(), open_browser_best_effort(), resolve_bind_port(), _sanitize_status_codes() (+1 more)

### Community 20 - "Quiz Prompt Templates"
Cohesion: 0.12
Nodes (12): _append_archetype_addenda(), build_ocr_fallback_user_prompt(), build_phonetic_scout_prompt(), build_presolve_system_prompt(), build_presolve_user_prompt(), build_text_quiz_user_prompt(), build_vision_user_prompt(), build_wordplay_seeds_user_prompt() (+4 more)

### Community 21 - "Model Routing & Partner Grace"
Cohesion: 0.13
Nodes (17): get_model_spec(), _compute_dynamic_partner_grace(), _is_gemini_pro_flash(), _format_two(), _role_prof(), _apply_joke_caps(), _arbitrate_risky_survivor(), _drop_pending_partners() (+9 more)

### Community 22 - "Option Alignment Matcher"
Cohesion: 0.10
Nodes (16): _canonical_num_token(), _distinctive_content_tokens(), _extract_norm_forms(), match_presolve_to_options(), MatchResult, _parse_spelled_number(), _presolve_answers_equivalent(), PreSolveResult (+8 more)

### Community 23 - "Eco-Smart Emergency Tests"
Cohesion: 0.08
Nodes (15): _make_dummy_jpeg_bytes(), test_emergency_rescue_promotes_high_logic_over_low_guess_survivor(), test_expanded_option_dependent_deferral_and_solved_dedup(), _full_create(), test_joke_arbitration_blocks_low_guess_plus_fast_backup_over_g35(), test_joke_partner_grace_5800ms_ceiling_and_2800ms_zero_byte_backup(), test_joke_safety_hedge_at_4s_rescue_and_authority_preference(), test_novel_archetypes_detection_routing_presearch_and_zero_leakage() (+7 more)

### Community 24 - "ADB Auto-Clicker Engine"
Cohesion: 0.14
Nodes (4): AdbClicker, get_adb_status(), get_default_adb_clicker(), tap_option()

### Community 25 - "BLOK SOAL Reuse & Visual"
Cohesion: 0.11
Nodes (9): clear_blok_soal_ocr_cache(), compute_visual_cache_key(), detect_embedded_graphic(), detect_lang_profile(), detect_tts_lang(), _find_interior_emoji_component(), question_has_embedded_graphic(), question_has_emoji_clusters() (+1 more)

### Community 26 - "System Prompt & Early Salvage"
Cohesion: 0.09
Nodes (8): build_system_prompt(), test_default_json_object_and_prompt_cache_stability(), test_latency_sla_early_salvage_ocr_reuse_and_fast_frontend(), test_proactive_presearch_and_1_turn_vision(), _vision_once(), test_reason_first_schema_and_partial_extraction(), test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap(), test_tier_first_math_word_phonetic_pun_override_and_escalated_grace()

### Community 27 - "Card Risk Classifier"
Cohesion: 0.13
Nodes (12): classify_card_risk(), _clean_ocr_lines(), detect_emoji_visual_puzzle(), _detect_leading_option_badge(), _detect_math_word_risk(), extract_ocr_options(), extract_presearch_queries(), extract_quoted_spans() (+4 more)

### Community 28 - "Benchmark CLI & Runners"
Cohesion: 0.15
Nodes (5): main(), main(), _pick_free_port(), load_api_key(), _decode_binary_image()

### Community 29 - "Tri-Ensemble Coordinator"
Cohesion: 0.15
Nodes (13): _cancel_pending(), _consume_done(), _find_majority(), _format_votes(), _is_weak_joke_vote(), _launch_slot(), _maybe_launch_arbiter(), _submit_slot() (+5 more)

### Community 30 - "Config Profile Resolution"
Cohesion: 0.15
Nodes (6): resolve_profile_key(), ensure_cloudflared(), _next_retry_delay(), _read_log_tail(), run_cloudflare_tunnel(), _start_tunnel_once()

### Community 31 - "Riddle & Joke Detection"
Cohesion: 0.12
Nodes (7): detect_riddle_joke(), is_joke_riddle(), _prepare_spectator_ocr_gray(), _preprocess_ocr_strip(), render_card_zones_overlay(), _stretch_card_levels_arr(), StructuredCardOCR

### Community 32 - "CLI Argument Parser"
Cohesion: 0.13
Nodes (6): build_parser(), parse_cli_args(), resolve_force_ipv4(), _resolve_hard_deadline_sec(), resolve_option_settle_ms(), resolve_transition_settle_ms()

### Community 33 - "HTTP/1.1 IPv4 Transport"
Cohesion: 0.14
Nodes (3): build_sumopod_http_transport(), SoftDeadlineExceeded, test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot()

### Community 36 - "Balance & Pool Warmup"
Cohesion: 0.12
Nodes (5): _extract_numeric_field(), parse_user_info_balance(), _loop(), _ping(), test_warmup_pool_handles_read_timeout_and_partial_failures()

### Community 37 - "Stall Cooldown & Fast Backup"
Cohesion: 0.22
Nodes (7): _usable(), _usable(), _maybe_launch_fast_backup(), _p2w_healthy(), get_model_caps(), is_model_in_cooldown(), _capture_p2w_riddle()

### Community 38 - "Cheap-Smart Model Probe"
Cohesion: 0.21
Nodes (6): _estimate_card_cost(), fetch_live_model_ids(), load_cheap_smart_cards(), main(), resolve_live_model_id(), run_probe_cheap_smart()

### Community 39 - "Badge & Option OCR Cleanup"
Cohesion: 0.18
Nodes (9): classify_non_quiz_screen(), _clean_leading_option_artifacts(), extract_ocr_question_and_options(), normalize_ocr_whitespace(), _strip_repeated_option_badge(), _strip_selected_badge_text(), test_classify_card_risk_and_ocr_question_extraction(), test_leading_option_artifact_cleanup_preserves_signed_numbers() (+1 more)

### Community 40 - "Card Phase Detector"
Cohesion: 0.19
Nodes (8): detect_card_phase(), is_clean_phase1_question_text(), _is_math_expr_question_text(), strip_card_boilerplate(), strip_ready_phase_lines(), _strip_ready_phase_multiline(), test_detect_card_phase_and_vision_fallback(), test_detect_card_phase_blocks_full_card_on_question_only_without_options()

### Community 41 - "Phonetic Pun Helper"
Cohesion: 0.21
Nodes (4): find_bilingual_phonetic_pun_matches(), find_bilingual_phonetic_pun_scored(), normalize_english_to_id_phonetic(), _normalize_id_option_word()

### Community 42 - "Riddle Lateral Prompt & Tests"
Cohesion: 0.17
Nodes (6): build_riddle_lateral_system_prompt(), test_night_turbo_manual_toggle_vision_exclusion_and_fallback_warning(), test_riddle_pun_vs_state_scratchpad_determinism_and_stability(), _kw_side(), test_wordplay_seed_prewarm_and_compact_joke_caps(), _mock_quiz()

### Community 43 - "Phase-1 Concurrent Dedup Tests"
Cohesion: 0.22
Nodes (4): test_concurrent_phase1_atomic_dedup_and_top_chrome_mask(), test_fuzzy_presolve_matching_and_concurrent_phase1_dedup(), _slow_presolve(), test_presolve_excludes_q4_eco_hedge_and_phase2_cancels_active()

### Community 44 - "Graphify Agent Instructions"
Cohesion: 0.33
Nodes (7): graphify-out/graph.json, graphify-out/GRAPH_REPORT.md, graphify, graphify CLI Commands, graphify-out/ Knowledge Graph, Subagent Graph-First Rule, graphify-out/wiki/index.md

### Community 45 - "Async Python Skill Patterns"
Cohesion: 0.33
Nodes (6): AsyncDatabaseConnection, Async Python Patterns Details, WebSocketServer, Coroutines and Tasks, Async Python Patterns Skill, asyncio Event Loop

### Community 48 - "Python Architecture & Anti-Patterns"
Cohesion: 0.40
Nodes (5): Python Anti-Patterns Review Checklist, Python Anti-Patterns Checklist Skill, Python Design Patterns Details, Python Design Patterns Skill, KISS, SRP, Composition Over Inheritance

### Community 49 - "Shopee Quiz Profiles & Calibration"
Cohesion: 0.40
Nodes (5): eco_smart Quiz Profile, Epistemic Confidence Calibration, Kuis Shopee 12.12 Project, pay_to_win Quiz Profile, Python Package Dependencies

### Community 53 - "Python Resource Cleanup Patterns"
Cohesion: 0.50
Nodes (4): Python Resource Management Details, ExitStack and AsyncExitStack, Context Managers (__enter__/__exit__), Python Resource Management Skill

### Community 54 - "Pytest AAA Patterns"
Cohesion: 0.67
Nodes (4): Python Testing Advanced Patterns, Python Testing Patterns Details, Arrange-Act-Assert (AAA) Pattern, Python Testing Patterns Skill

### Community 55 - "Calibrated Confidence Helper"
Cohesion: 0.50
Nodes (3): compute_calibrated_confidence(), test_confidence_calibration(), test_truncation_recovery_lowers_calibrated_confidence()

### Community 56 - "Python Type Safety Protocols"
Cohesion: 0.67
Nodes (3): Python Type Safety Details, Structural Typing with Protocols, Python Type Safety Skill

### Community 57 - "Tailwind Design System Docs"
Cohesion: 0.67
Nodes (3): Tailwind Design System Advanced Patterns, Tailwind Design System Details, Tailwind Design System (v4) Skill

### Community 58 - "Frontend Design Skill"
Cohesion: 0.67
Nodes (3): Apache License 2.0, Frontend Design Skill, Intentional Typography & Visual Hierarchy

### Community 59 - "Python Configuration Settings"
Cohesion: 0.67
Nodes (3): Python Configuration Details, Python Configuration Management Skill, Pydantic BaseSettings

### Community 60 - "Python Error Handling Patterns"
Cohesion: 0.67
Nodes (3): BatchResult, Python Error Handling Details, Python Error Handling Skill

### Community 61 - "Python Performance Optimization"
Cohesion: 0.67
Nodes (3): Python Performance Optimization Advanced Reference, Python Performance Optimization Details, Python Performance Optimization Skill

## Knowledge Gaps
- **44 isolated node(s):** `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks`, `asyncio Event Loop`, `Python Anti-Patterns Review Checklist` (+39 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 612 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **16 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `QuizSolver` connect `QuizSolver Orchestrator Core` to `Core Utilities & Test Fixtures`, `Deterministic Cipher Solver`, `Synthetic UI Test Suite`, `SumoPod Client & Pools`, `Bidirectional Pun Arbitration`, `Search & Answer Guards`, `Vision & OCR Strip Prep`, `Fake Response Test Helpers`, `Confidence & PreSolve Cache`, `Flask Server & ADB API`, `Wordplay Seeds & Telemetry`, `Flask Waitress Server App`, `Model Routing & Partner Grace`, `Eco-Smart Emergency Tests`, `BLOK SOAL Reuse & Visual`, `System Prompt & Early Salvage`, `Benchmark CLI & Runners`, `Tri-Ensemble Coordinator`, `HTTP/1.1 IPv4 Transport`, `Pay-to-Win Arbiter Tests`, `Stall Cooldown & Fast Backup`, `Riddle Lateral Prompt & Tests`, `Phase-1 Concurrent Dedup Tests`, `Eco-Smart Hedge Routing Tests`, `Tri-Ensemble Cancel Tests`, `In-Flight Cancel Handle`, `Sibling Abort & Exact Pun`, `PreSolve Cache Lock Helper`, `Zero-Byte Hedge Threshold`?**
  _High betweenness centrality (0.104) - this node is a cross-community bridge._
- **Are the 82 inferred relationships involving `QuizSolver` (e.g. with `main()` and `main()`) actually correct?**
  _`QuizSolver` has 82 INFERRED edges - model-reasoned connections that need verification._
- **What connects `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks` to the rest of the system?**
  _44 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Core Utilities & Test Fixtures` be split into smaller, more focused modules?**
  _Cohesion score 0.050980392156862744 - nodes in this community are weakly interconnected._
- **Why does `SumoPodClient` connect `SumoPod Client & Pools` to `Deterministic Cipher Solver`, `Shopee Screen Layout CV`, `Synthetic UI Test Suite`, `QuizSolver Orchestrator Core`, `Vision & OCR Strip Prep`, `Model Capability Registry`, `Fake Response Test Helpers`, `Flask Server & ADB API`, `Wordplay Seeds & Telemetry`, `Flask Waitress Server App`, `Eco-Smart Emergency Tests`, `BLOK SOAL Reuse & Visual`, `System Prompt & Early Salvage`, `Benchmark CLI & Runners`, `HTTP/1.1 IPv4 Transport`, `Pay-to-Win Arbiter Tests`, `Balance & Pool Warmup`, `Stall Cooldown & Fast Backup`, `Cheap-Smart Model Probe`, `Riddle Lateral Prompt & Tests`, `Phase-1 Concurrent Dedup Tests`, `Eco-Smart Hedge Routing Tests`, `Tri-Ensemble Cancel Tests`, `Sibling Abort & Exact Pun`, `Calibrated Confidence Helper`?**
  _High betweenness centrality (0.055) - this node is a cross-community bridge._
- **Are the 93 inferred relationships involving `SumoPodClient` (e.g. with `run_probe_cheap_smart()` and `main()`) actually correct?**
  _`SumoPodClient` has 93 INFERRED edges - model-reasoned connections that need verification._
- **Should `Frontend UI & Frame Pipeline` be split into smaller, more focused modules?**
  _Cohesion score 0.05246913580246913 - nodes in this community are weakly interconnected._