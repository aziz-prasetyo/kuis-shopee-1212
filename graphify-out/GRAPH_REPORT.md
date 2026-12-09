# Graph Report - kuis-shopee-1212  (2026-12-09)

## Corpus Check
- 28 files · ~180,285 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 3, .example 1, .ipynb 1)

## Summary
- 1459 nodes · 3899 edges · 81 communities (60 shown, 21 thin omitted)
- Extraction: 85% EXTRACTED · 15% INFERRED · 0% AMBIGUOUS · INFERRED: 571 edges (avg confidence: 0.89)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `4cab8c48`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- get_profile
- Frontend UI & Frame Pipeline
- Deterministic Cipher Solver
- Shopee Screen Layout CV
- Synthetic UI Test Suite
- QuizSolver
- SumoPod Client & Pools
- Any
- Web Search & Snippets
- Search & Answer Guards
- re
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
- reset_model_caps
- ADB Auto-Clicker Engine
- ocr_guard.py
- test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap
- extract_presearch_queries
- Benchmark CLI & Runners
- ._solve_tri_ensemble
- Config Profile Resolution
- benchmark.py
- CLI Argument Parser
- HTTP/1.1 IPv4 Transport
- Pay-to-Win Arbiter Tests
- SSE Quiz Event Bus
- test_warmup_pool_handles_read_timeout_and_partial_failures
- io
- Cheap-Smart Model Probe
- is_answer_reveal_card
- Card Phase Detector
- Phonetic Pun Helper
- test_wordplay_seed_prewarm_and_compact_joke_caps
- Phase-1 Concurrent Dedup Tests
- Graphify Agent Instructions
- Async Python Skill Patterns
- Eco-Smart Hedge Routing Tests
- Tri-Ensemble Cancel Tests
- Python Architecture & Anti-Patterns
- Shopee Quiz Profiles & Calibration
- frame_stability.py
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
- salvage_early_buffer_commit
- OCR Badge Shift Guard
- Python Project Structure Docs
- Flask Python Skill
- Python Code Style Standards
- Smart OCR Skill
- Quiz Assistant Package Root
- json
- crop_and_encode
- _wrap_text_px
- server.py
- test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle
- default_benchmark_dir
- parse_user_info_balance
- test_phase2_single_flight_dedup_coalesces_concurrent_calls
- ._run_pun_tiebreaker
- test_multi_session_manifest_loading_and_grand_total_scoreboard

## God Nodes (most connected - your core abstractions)
1. `QuizSolver` - 131 edges
2. `SumoPodClient` - 124 edges
3. `reset_model_caps()` - 72 edges
4. `_make_dummy_jpeg_bytes()` - 66 edges
5. `create_app()` - 51 edges
6. `extract_structured_card_ocr()` - 46 edges
7. `_make_fake_response()` - 42 edges
8. `get_model_caps()` - 38 edges
9. `render_synthetic_shopee_screen()` - 34 edges
10. `CallProgress` - 34 edges

## Surprising Connections (you probably didn't know these)
- `_as_dict()` --indirect_call--> `model_dump()`  [INFERRED]
  src/quiz_assistant/sumopod_client.py → tests/test_core.py
- `run_probe_cheap_smart()` --uses--> `CallProgress`  [INFERRED]
  scripts/probe_cheap_smart.py → src/quiz_assistant/sumopod_client.py
- `run_probe_cheap_smart()` --uses--> `SumoPodClient`  [INFERRED]
  scripts/probe_cheap_smart.py → src/quiz_assistant/sumopod_client.py
- `main()` --uses--> `QuizSolver`  [INFERRED]
  scripts/run_benchmark.py → src/quiz_assistant/solver.py
- `main()` --uses--> `SumoPodClient`  [INFERRED]
  scripts/run_benchmark.py → src/quiz_assistant/sumopod_client.py

## Import Cycles
- None detected.

## Communities (81 total, 21 thin omitted)

### Community 0 - "get_profile"
Cohesion: 0.20
Nodes (12): discover_live_sessions(), _evaluate_items(), has_live_benchmark_data(), init_session_manifest(), _list_session_images(), run_dual_benchmark(), run_live_session(), run_live_sessions() (+4 more)

### Community 1 - "Frontend UI & Frame Pipeline"
Cohesion: 0.05
Nodes (71): analyzeCardFrame(), Main High-Contrast Answer Hero Card, appendTerminalLog(), applyOverlayBox(), Frontend Session & Card State Machine, connectEventStream() SSE Client, detectActivePhoneViewport(), detectWhiteCardBounds() (+63 more)

### Community 2 - "Deterministic Cipher Solver"
Cohesion: 0.06
Nodes (31): atbash_transform(), caesar_transform(), CipherResult, decode_a1z26(), decode_morse(), deduce_pair_rule(), extract_acrostic(), _match_decoded_to_options() (+23 more)

### Community 3 - "Shopee Screen Layout CV"
Cohesion: 0.09
Nodes (24): LayoutCalibration, is_answer_reveal_visual(), classify_visual_screen_state(), count_visual_option_rows(), crop_to_active_phone_viewport(), detect_active_phone_viewport(), detect_option_boxes(), detect_post_quiz_summary_visual() (+16 more)

### Community 4 - "Synthetic UI Test Suite"
Cohesion: 0.05
Nodes (30): render_synthetic_shopee_screen(), _build_synthetic_1080x2400_fixture(), _make_blurry_four_pill_card(), _render_answer_reveal_screen(), _render_question_only_screen(), test_answer_reveal_card_and_waiting_next_question_lifecycle(), test_black_bar_auto_trim_pillarbox_letterbox_and_ui_hook(), test_blue_selection_vs_answer_key_reveal_and_pill_stillness() (+22 more)

### Community 5 - "QuizSolver"
Cohesion: 0.07
Nodes (24): QuizSolver, _make_dummy_jpeg_bytes(), test_balance_calculation_and_flask_routes(), test_cipher_solver_emoji_lyric_translation_joke_pop_culture_and_opt_dep(), test_eco_smart_zero_err_ocr_fallback_when_all_models_fail(), test_emergency_rescue_promotes_high_logic_over_low_guess_survivor(), test_joke_arbitration_blocks_low_guess_plus_fast_backup_over_g35(), test_joke_partner_grace_5800ms_ceiling_and_2800ms_zero_byte_backup() (+16 more)

### Community 6 - "SumoPod Client & Pools"
Cohesion: 0.08
Nodes (28): SumoPodClient, _loop(), test_active_cv_mask_gate_opt_a_anchor_no_tools_haiku_floor_and_dynamic_phase_dot(), test_bidirectional_pun_promo_prewarm_anthropic_jpeg_presolve_typo_and_fraction_solver(), test_cli_warmup_banner_no_leakage_and_local_url_auth(), test_client_keepalive_heartbeat_and_pool(), test_consistent_low_effort_across_turn1_and_turn2(), test_dashscope_param_mutual_exclusion_starvation_guard_and_joke_hedge_fresh_socket() (+20 more)

### Community 7 - "Any"
Cohesion: 0.10
Nodes (13): _classify_punchline_mechanism(), _collect_bidirectional_pun_ctx(), _compute_auto_phonetic_pun(), _eco_verifier_for_risk(), extract_ocr_last_resort_answer(), _extract_positive_phonetic_hits(), _log_pun_scan(), _maybe_apply_phonetic_pun_override() (+5 more)

### Community 8 - "Web Search & Snippets"
Cohesion: 0.08
Nodes (20): _run_bg(), _clean_text(), filter_relevant_results(), format_compact_snippets(), _is_lyrics_or_music_query(), is_source_ssl_disabled(), _is_ssl_error(), _is_word_or_idiom_query() (+12 more)

### Community 9 - "Search & Answer Guards"
Cohesion: 0.07
Nodes (13): normalize_search_mode(), is_lyric_fill_in_blank(), is_option_dependent_question(), is_standalone_presolvable_riddle(), strip_spectator_banner_text(), calibrate_confidence(), normalize_question_for_match(), normalize_question_key() (+5 more)

### Community 10 - "re"
Cohesion: 0.08
Nodes (22): classify_card_risk(), classify_ocr_text(), _clean_leading_option_artifacts(), _clean_ocr_lines(), detect_emoji_visual_puzzle(), _detect_leading_option_badge(), _detect_math_word_risk(), detect_riddle_joke() (+14 more)

### Community 11 - "Frame Stability & Masking"
Cohesion: 0.13
Nodes (4): analyze_masked_card_frame(), MaskedFrameStabilityTracker, _to_rgb_image(), TwoPhaseCardStateMachine

### Community 12 - "Model Capability Registry"
Cohesion: 0.10
Nodes (15): model_supports_vision(), _as_dict(), _default_caps_for_model(), extract_completion_parts(), _get_field(), get_model_state_snapshot(), ModelCapabilities, ModelRuntimeState (+7 more)

### Community 13 - "JSON & Stream Recovery"
Cohesion: 0.14
Nodes (17): extract_partial_stream_answer(), _flatten_reasoning_text(), _normalize_aliases(), _normalize_alt_letter(), _normalize_idiom_variants(), _normalize_phonetic_scan(), _normalize_punchline_strength(), _normalize_punchline_type() (+9 more)

### Community 14 - "Fake Response Test Helpers"
Cohesion: 0.10
Nodes (33): _make_fake_response(), model_dump(), _make_status_error(), test_alt_reason_guaranteed_and_clean_verified_eco_single(), _side_eff(), test_anthropic_and_multi_provider_request_shaping_and_balanced_json(), _side_effect(), test_eco_smart_circuit_breaker_and_cooldown_fallback() (+25 more)

### Community 15 - "Confidence & PreSolve Cache"
Cohesion: 0.10
Nodes (11): _PreSolveCacheEntry, _format_two(), _usable(), _finalize(), _stop_pending(), _usable(), _maybe_launch_fast_backup(), _p2w_healthy() (+3 more)

### Community 16 - "Flask Server & ADB API"
Cohesion: 0.13
Nodes (24): is_night_turbo_window(), create_app(), adb_status(), adb_tap(), balance(), cancel_requests(), config_endpoint(), control_spectator() (+16 more)

### Community 17 - "Libtesseract OCR Pool"
Cohesion: 0.10
Nodes (12): _clean_foreground_specks(), get_ocr_engine(), is_valid_ocr_crop(), OCRGuardEngine, _run_one(), _pad_white_border(), PersistentTesseract, _safe_ocr_crop() (+4 more)

### Community 18 - "Wordplay Seeds & Telemetry"
Cohesion: 0.13
Nodes (4): build_wordplay_seeds_system_prompt(), CallProgress, degrade_model_caps_on_400(), record_success()

### Community 19 - "Flask Waitress Server App"
Cohesion: 0.09
Nodes (10): build_local_url(), format_warmup_banner(), _is_addr_in_use(), _is_wsl_env(), main(), open_browser_best_effort(), resolve_bind_port(), _sanitize_status_codes() (+2 more)

### Community 20 - "Quiz Prompt Templates"
Cohesion: 0.09
Nodes (16): _append_archetype_addenda(), build_ocr_fallback_user_prompt(), build_phonetic_scout_prompt(), build_presolve_system_prompt(), build_presolve_user_prompt(), build_riddle_lateral_system_prompt(), build_system_prompt(), build_text_quiz_user_prompt() (+8 more)

### Community 21 - "Model Routing & Partner Grace"
Cohesion: 0.09
Nodes (21): get_model_spec(), is_default_thinking_model(), _compute_dynamic_partner_grace(), _is_gemini_pro_flash(), _role_prof(), _apply_joke_caps(), _arbitrate_risky_survivor(), _branch_b_diag() (+13 more)

### Community 22 - "Option Alignment Matcher"
Cohesion: 0.07
Nodes (21): clear_blok_soal_ocr_cache(), extract_question_number(), _canonical_num_token(), _distinctive_content_tokens(), _extract_norm_forms(), _has_concrete_work_title(), match_presolve_to_options(), MatchResult (+13 more)

### Community 23 - "reset_model_caps"
Cohesion: 0.07
Nodes (12): reset_model_caps(), test_eco_smart_zero_overhead_and_adaptive_escalate(), test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release(), test_footer_alignment_universal_stall_breaker_text_fallback_stopwords_and_autolock(), test_latency_sla_early_salvage_ocr_reuse_and_fast_frontend(), test_phase2_inflight_grace_1400ms_and_math_fast_handoff(), test_ready_no_question_blank_card_blocker_and_chrome_strip(), test_riddle_joke_deferral_prompt_and_both_profile_escalation() (+4 more)

### Community 24 - "ADB Auto-Clicker Engine"
Cohesion: 0.14
Nodes (4): AdbClicker, get_adb_status(), get_default_adb_clicker(), tap_option()

### Community 25 - "ocr_guard.py"
Cohesion: 0.06
Nodes (15): _cache_blok_soal_ocr(), compute_visual_cache_key(), detect_embedded_graphic(), detect_lang_profile(), detect_tts_lang(), _find_interior_emoji_component(), has_tesseract(), is_joke_riddle() (+7 more)

### Community 26 - "test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap"
Cohesion: 0.13
Nodes (8): format_calibration_audit_lines(), format_cost_summary_line(), print_benchmark_table(), print_grand_total_scoreboard(), test_benchmark_cost_summary_handles_balances_and_none(), test_benchmark_summary_reports_hedge_counts(), test_grand_total_eco_smart_columns_and_calibration_audit(), test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap()

### Community 27 - "extract_presearch_queries"
Cohesion: 0.28
Nodes (4): extract_presearch_queries(), extract_quoted_spans(), should_presearch(), test_multiline_ocr_quote_extraction()

### Community 28 - "Benchmark CLI & Runners"
Cohesion: 0.17
Nodes (4): main(), main(), _pick_free_port(), load_api_key()

### Community 29 - "._solve_tri_ensemble"
Cohesion: 0.14
Nodes (15): _InFlightHandle, _cancel_pending(), _finalize_result(), _find_majority(), _format_votes(), _get_pun_auto(), _is_weak_joke_vote(), _launch_slot() (+7 more)

### Community 30 - "Config Profile Resolution"
Cohesion: 0.18
Nodes (5): resolve_profile_key(), _next_retry_delay(), _read_log_tail(), run_cloudflare_tunnel(), _start_tunnel_once()

### Community 31 - "benchmark.py"
Cohesion: 0.16
Nodes (5): compute_stability_report(), print_stability_report(), resolve_live_card_path(), render_card_zones_overlay(), StructuredCardOCR

### Community 32 - "CLI Argument Parser"
Cohesion: 0.11
Nodes (8): build_parser(), parse_cli_args(), model_supports_thinking(), resolve_force_ipv4(), _resolve_hard_deadline_sec(), resolve_option_settle_ms(), resolve_transition_settle_ms(), test_cli_arg_parsing_env_defaults_and_clamping()

### Community 33 - "HTTP/1.1 IPv4 Transport"
Cohesion: 0.14
Nodes (3): build_sumopod_http_transport(), SoftDeadlineExceeded, test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot()

### Community 37 - "io"
Cohesion: 0.18
Nodes (7): encode_vision_card(), enhance_card_for_vision(), ensure_vit_resolution(), measure_card_dark_p5(), normalize_vision_jpeg(), _stretch_card_levels_arr(), test_deepseek_vit_resolution_alignment()

### Community 38 - "Cheap-Smart Model Probe"
Cohesion: 0.23
Nodes (6): _estimate_card_cost(), fetch_live_model_ids(), load_cheap_smart_cards(), main(), resolve_live_model_id(), run_probe_cheap_smart()

### Community 39 - "is_answer_reveal_card"
Cohesion: 0.40
Nodes (3): classify_non_quiz_screen(), is_answer_reveal_card(), test_post_quiz_ended_blue_summary_card_and_chrome_cues()

### Community 40 - "Card Phase Detector"
Cohesion: 0.17
Nodes (9): detect_card_phase(), is_clean_phase1_question_text(), _is_math_expr_question_text(), normalize_ocr_whitespace(), strip_card_boilerplate(), strip_ready_phase_lines(), _strip_ready_phase_multiline(), test_detect_card_phase_and_vision_fallback() (+1 more)

### Community 41 - "Phonetic Pun Helper"
Cohesion: 0.13
Nodes (5): find_bilingual_phonetic_pun_matches(), find_bilingual_phonetic_pun_scored(), normalize_english_to_id_phonetic(), _normalize_id_option_word(), test_tier_first_math_word_phonetic_pun_override_and_escalated_grace()

### Community 42 - "test_wordplay_seed_prewarm_and_compact_joke_caps"
Cohesion: 0.40
Nodes (3): test_night_turbo_manual_toggle_vision_exclusion_and_fallback_warning(), test_wordplay_seed_prewarm_and_compact_joke_caps(), _mock_quiz()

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

### Community 50 - "frame_stability.py"
Cohesion: 0.22
Nodes (5): _build_interior_masks(), grid_diff(), luma_grid_diff(), _mask_has_cells(), min_shifted_grid_diff()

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

### Community 63 - "salvage_early_buffer_commit"
Cohesion: 0.19
Nodes (6): _extract_balanced_json_object(), parse_wordplay_seeds_response(), salvage_early_buffer_commit(), salvage_stream_buffer_vote(), _strip_markdown_fences(), test_next_gen_model_stack_runtime_fallbacks_and_wordplay_seeds_keys()

### Community 71 - "json"
Cohesion: 0.24
Nodes (4): build_standalone_notebook(), main(), load_live_session_cards(), load_live_session_items()

### Community 72 - "crop_and_encode"
Cohesion: 0.20
Nodes (6): crop_and_encode(), detect_white_card_bounds_py(), _extract_raw_card_and_vision_jpeg(), _render_sunburst_bg(), run_smoke_test(), test_white_card_cropper_active_and_spectator()

### Community 73 - "_wrap_text_px"
Cohesion: 0.22
Nodes (4): _draw_padlock_icon(), _load_font(), _resolve_sans_font_path(), _wrap_text_px()

### Community 76 - "default_benchmark_dir"
Cohesion: 0.33
Nodes (3): default_benchmark_dir(), resolve_session_dir(), is_colab()

## Knowledge Gaps
- **44 isolated node(s):** `quiz-assistant`, `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks`, `asyncio Event Loop` (+39 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 601 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **21 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `QuizSolver` connect `QuizSolver` to `get_profile`, `Deterministic Cipher Solver`, `Synthetic UI Test Suite`, `SumoPod Client & Pools`, `Any`, `Search & Answer Guards`, `Fake Response Test Helpers`, `Confidence & PreSolve Cache`, `Flask Server & ADB API`, `Wordplay Seeds & Telemetry`, `Flask Waitress Server App`, `Quiz Prompt Templates`, `Model Routing & Partner Grace`, `Option Alignment Matcher`, `reset_model_caps`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `extract_presearch_queries`, `Benchmark CLI & Runners`, `._solve_tri_ensemble`, `benchmark.py`, `HTTP/1.1 IPv4 Transport`, `Pay-to-Win Arbiter Tests`, `Phonetic Pun Helper`, `test_wordplay_seed_prewarm_and_compact_joke_caps`, `Phase-1 Concurrent Dedup Tests`, `Eco-Smart Hedge Routing Tests`, `Tri-Ensemble Cancel Tests`, `Sibling Abort & Exact Pun`, `PreSolve Cache Lock Helper`, `crop_and_encode`, `server.py`, `test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`, `._run_pun_tiebreaker`?**
  _High betweenness centrality (0.105) - this node is a cross-community bridge._
- **Are the 82 inferred relationships involving `QuizSolver` (e.g. with `main()` and `main()`) actually correct?**
  _`QuizSolver` has 82 INFERRED edges - model-reasoned connections that need verification._
- **What connects `quiz-assistant`, `AsyncDatabaseConnection`, `WebSocketServer` to the rest of the system?**
  _44 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Frontend UI & Frame Pipeline` be split into smaller, more focused modules?**
  _Cohesion score 0.05246913580246913 - nodes in this community are weakly interconnected._
- **Why does `SumoPodClient` connect `SumoPod Client & Pools` to `Deterministic Cipher Solver`, `Synthetic UI Test Suite`, `QuizSolver`, `Search & Answer Guards`, `Model Capability Registry`, `Fake Response Test Helpers`, `Flask Server & ADB API`, `Wordplay Seeds & Telemetry`, `Flask Waitress Server App`, `Quiz Prompt Templates`, `Option Alignment Matcher`, `reset_model_caps`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `Benchmark CLI & Runners`, `HTTP/1.1 IPv4 Transport`, `Pay-to-Win Arbiter Tests`, `test_warmup_pool_handles_read_timeout_and_partial_failures`, `Cheap-Smart Model Probe`, `Phonetic Pun Helper`, `test_wordplay_seed_prewarm_and_compact_joke_caps`, `Phase-1 Concurrent Dedup Tests`, `Eco-Smart Hedge Routing Tests`, `Tri-Ensemble Cancel Tests`, `Sibling Abort & Exact Pun`, `Calibrated Confidence Helper`, `salvage_early_buffer_commit`, `server.py`, `test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle`, `parse_user_info_balance`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`?**
  _High betweenness centrality (0.053) - this node is a cross-community bridge._
- **Are the 93 inferred relationships involving `SumoPodClient` (e.g. with `run_probe_cheap_smart()` and `main()`) actually correct?**
  _`SumoPodClient` has 93 INFERRED edges - model-reasoned connections that need verification._
- **Should `Deterministic Cipher Solver` be split into smaller, more focused modules?**
  _Cohesion score 0.06428571428571428 - nodes in this community are weakly interconnected._