# Graph Report - kuis-shopee-1212  (2026-12-09)

## Corpus Check
- 28 files · ~187,304 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 3, .example 1, .ipynb 1)

## Summary
- 1502 nodes · 3804 edges · 76 communities (60 shown, 16 thin omitted)
- Extraction: 83% EXTRACTED · 17% INFERRED · 0% AMBIGUOUS · INFERRED: 632 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `a3d65df3`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- get_profile
- Frontend UI & Frame Pipeline
- re
- numpy
- Synthetic UI Test Suite
- SumoPodClient
- get_model_caps
- Any
- Web Search & Snippets
- Search & Answer Guards
- extract_structured_card_ocr
- frame_stability.py
- Model Capability Registry
- JSON & Stream Recovery
- Fake Response Test Helpers
- ._presolve_eco_smart
- create_app
- Libtesseract OCR Pool
- CallProgress
- Flask Waitress Server App
- Quiz Prompt Templates
- Model Routing & Partner Grace
- Option Alignment Matcher
- run_local.py
- create_app
- ocr_guard.py
- test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap
- render_synthetic_shopee_screen
- extract_ocr_question_and_options
- ._solve_tri_ensemble
- Config Profile Resolution
- classify_card_risk
- config.py
- test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot
- Pay-to-Win Arbiter Tests
- SSE Quiz Event Bus
- benchmark.py
- resolve_transition_settle_ms
- Cheap-Smart Model Probe
- _evaluate_items
- json
- ._run_phase2_solve
- Any
- reset_model_caps
- Graphify Agent Instructions
- Async Python Skill Patterns
- _make_status_error
- test_tri_ensemble_early_lock_2_of_3_cancels_third
- Python Architecture & Anti-Patterns
- Shopee Quiz Profiles & Calibration
- _find_interior_emoji_component
- server.py
- test_concurrent_phase1_atomic_dedup_and_top_chrome_mask
- Python Resource Cleanup Patterns
- Pytest AAA Patterns
- .warmup_pool
- Python Type Safety Protocols
- Tailwind Design System Docs
- Frontend Design Skill
- Python Configuration Settings
- Python Error Handling Patterns
- Python Performance Optimization
- QuizSolver
- extract_presearch_queries
- _build_synthetic_1080x2400_fixture
- Python Project Structure Docs
- Flask Python Skill
- Python Code Style Standards
- Smart OCR Skill
- Quiz Assistant Package Root
- test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle
- ModelCapabilities
- .complete_presolve
- test_warmup_pool_handles_read_timeout_and_partial_failures
- test_phase2_single_flight_dedup_coalesces_concurrent_calls

## God Nodes (most connected - your core abstractions)
1. `SumoPodClient` - 126 edges
2. `QuizSolver` - 91 edges
3. `reset_model_caps()` - 72 edges
4. `_make_dummy_jpeg_bytes()` - 66 edges
5. `create_app()` - 54 edges
6. `extract_structured_card_ocr()` - 46 edges
7. `_make_fake_response()` - 42 edges
8. `get_model_caps()` - 38 edges
9. `CallProgress` - 34 edges
10. `render_synthetic_shopee_screen()` - 34 edges

## Surprising Connections (you probably didn't know these)
- `test_spectator_vs_active_upper_stats_detection()` --calls--> `detect_white_card_bbox()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/screen_layout.py
- `test_bottom_anchored_option_boxes_stable_during_selection()` --calls--> `detect_option_boxes()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/screen_layout.py
- `test_mask_timer_bottom_strictly_above_question_first_ink()` --calls--> `detect_question_box()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/screen_layout.py
- `test_timer_ring_and_blue_bar_enclosed_in_mask_timer()` --calls--> `detect_question_box()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/screen_layout.py
- `test_color_agnostic_has_visible_options_spectator_grey_vs_siap_siap()` --calls--> `count_visual_option_rows()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/screen_layout.py

## Import Cycles
- None detected.

## Communities (76 total, 16 thin omitted)

### Community 0 - "get_profile"
Cohesion: 0.16
Nodes (12): default_benchmark_dir(), discover_live_sessions(), has_live_benchmark_data(), init_session_manifest(), _list_session_images(), resolve_session_dir(), run_dual_benchmark(), run_live_session() (+4 more)

### Community 1 - "Frontend UI & Frame Pipeline"
Cohesion: 0.05
Nodes (71): analyzeCardFrame(), Main High-Contrast Answer Hero Card, appendTerminalLog(), applyOverlayBox(), Frontend Session & Card State Machine, connectEventStream() SSE Client, detectActivePhoneViewport(), detectWhiteCardBounds() (+63 more)

### Community 2 - "re"
Cohesion: 0.05
Nodes (36): atbash_transform(), caesar_transform(), CipherResult, decode_a1z26(), decode_morse(), deduce_pair_rule(), extract_acrostic(), _match_decoded_to_options() (+28 more)

### Community 3 - "numpy"
Cohesion: 0.09
Nodes (21): LayoutCalibration, is_answer_reveal_visual(), classify_visual_screen_state(), count_visual_option_rows(), crop_to_active_phone_viewport(), detect_active_phone_viewport(), detect_active_phone_viewport_with_frame(), detect_option_boxes() (+13 more)

### Community 4 - "Synthetic UI Test Suite"
Cohesion: 0.03
Nodes (28): compute_calibrated_confidence(), _render_answer_reveal_screen(), test_answer_reveal_card_and_waiting_next_question_lifecycle(), test_backup_letter_parsing_opsi_cadangan_and_overlay_ui(), test_benchmark_summary_reports_hedge_counts(), test_bottom_anchored_option_boxes_stable_during_selection(), test_classify_card_risk_and_ocr_question_extraction(), test_classify_card_risk_excludes_objective_superlatives_and_flags_riddles() (+20 more)

### Community 5 - "SumoPodClient"
Cohesion: 0.05
Nodes (29): SumoPodClient, _make_dummy_jpeg_bytes(), test_cli_warmup_banner_no_leakage_and_local_url_auth(), test_client_keepalive_heartbeat_and_pool(), test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge(), test_dynamic_card_snapping_hm_scoping_and_antistall_watchdogs(), test_eco_smart_zero_overhead_and_adaptive_escalate(), test_emergency_rescue_promotes_high_logic_over_low_guess_survivor() (+21 more)

### Community 6 - "get_model_caps"
Cohesion: 0.15
Nodes (12): _default_caps_for_model(), degrade_model_caps_on_400(), get_model_caps(), test_active_cv_mask_gate_opt_a_anchor_no_tools_haiku_floor_and_dynamic_phase_dot(), _capture_p2w_riddle(), test_bidirectional_pun_promo_prewarm_anthropic_jpeg_presolve_typo_and_fraction_solver(), test_dashscope_param_mutual_exclusion_starvation_guard_and_joke_hedge_fresh_socket(), test_default_thinking_min_max_tokens_and_empty_content_stream_partial_recovery() (+4 more)

### Community 7 - "Any"
Cohesion: 0.14
Nodes (11): _classify_punchline_mechanism(), _collect_bidirectional_pun_ctx(), _compute_auto_phonetic_pun(), extract_ocr_last_resort_answer(), _extract_positive_phonetic_hits(), _log_pun_scan(), _maybe_apply_phonetic_pun_override(), _merge_epistemic_fields() (+3 more)

### Community 8 - "Web Search & Snippets"
Cohesion: 0.08
Nodes (20): _run_bg(), _clean_text(), filter_relevant_results(), format_compact_snippets(), _is_lyrics_or_music_query(), is_source_ssl_disabled(), _is_ssl_error(), _is_word_or_idiom_query() (+12 more)

### Community 9 - "Search & Answer Guards"
Cohesion: 0.09
Nodes (12): normalize_search_mode(), is_clean_phase1_question_text(), is_lyric_fill_in_blank(), is_option_dependent_question(), is_standalone_presolvable_riddle(), strip_card_boilerplate(), strip_spectator_banner_text(), normalize_question_for_match() (+4 more)

### Community 10 - "extract_structured_card_ocr"
Cohesion: 0.09
Nodes (21): _cache_blok_soal_ocr(), _clean_ocr_lines(), detect_card_phase(), detect_embedded_graphic(), encode_vision_card(), enhance_card_for_vision(), extract_high_contrast_text(), extract_structured_card_ocr() (+13 more)

### Community 11 - "frame_stability.py"
Cohesion: 0.09
Nodes (12): analyze_masked_card_frame(), _build_interior_masks(), grid_diff(), luma_grid_diff(), _mask_has_cells(), MaskedFrameStabilityTracker, min_shifted_grid_diff(), _to_rgb_image() (+4 more)

### Community 12 - "Model Capability Registry"
Cohesion: 0.20
Nodes (5): get_model_state_snapshot(), ModelRuntimeState, record_call_start(), record_failover(), record_hedge()

### Community 13 - "JSON & Stream Recovery"
Cohesion: 0.10
Nodes (23): _extract_balanced_json_object(), _extract_numeric_field(), extract_partial_stream_answer(), _flatten_reasoning_text(), _normalize_aliases(), _normalize_alt_letter(), _normalize_idiom_variants(), _normalize_phonetic_scan() (+15 more)

### Community 14 - "Fake Response Test Helpers"
Cohesion: 0.10
Nodes (25): _make_fake_response(), test_alt_reason_guaranteed_and_clean_verified_eco_single(), _side_eff(), test_balance_calculation_and_flask_routes(), test_consistent_low_effort_across_turn1_and_turn2(), test_eco_smart_circuit_breaker_and_cooldown_fallback(), _fake_pool_create(), _fake_create() (+17 more)

### Community 15 - "._presolve_eco_smart"
Cohesion: 0.08
Nodes (12): _eco_verifier_for_risk(), _is_gemini_pro_flash(), _preferred_gemini_flash(), _presolve_answers_equivalent(), _PreSolveCacheEntry, _usable(), _finalize(), _find_agreement() (+4 more)

### Community 16 - "create_app"
Cohesion: 0.09
Nodes (5): AdbClicker, get_adb_status(), get_default_adb_clicker(), _resolve_monkey_port(), tap_option()

### Community 17 - "Libtesseract OCR Pool"
Cohesion: 0.08
Nodes (14): _clean_foreground_specks(), get_ocr_engine(), has_tesseract(), is_valid_ocr_crop(), OCRGuardEngine, _run_one(), _pad_white_border(), PersistentTesseract (+6 more)

### Community 18 - "CallProgress"
Cohesion: 0.09
Nodes (10): _InFlightHandle, _as_dict(), CallProgress, extract_completion_parts(), _get_field(), _normalize_tool_calls(), SoftDeadlineExceeded, model_dump() (+2 more)

### Community 19 - "Flask Waitress Server App"
Cohesion: 0.12
Nodes (8): build_local_url(), format_warmup_banner(), _is_addr_in_use(), _is_wsl_env(), main(), open_browser_best_effort(), resolve_bind_port(), _sanitize_status_codes()

### Community 20 - "Quiz Prompt Templates"
Cohesion: 0.09
Nodes (15): model_supports_thinking(), _append_archetype_addenda(), build_ocr_fallback_user_prompt(), build_phonetic_scout_prompt(), build_presolve_system_prompt(), build_presolve_user_prompt(), build_riddle_lateral_system_prompt(), build_text_quiz_user_prompt() (+7 more)

### Community 21 - "Model Routing & Partner Grace"
Cohesion: 0.09
Nodes (20): get_model_spec(), is_default_thinking_model(), _compute_dynamic_partner_grace(), _format_two(), _role_prof(), _apply_joke_caps(), _arbitrate_risky_survivor(), _branch_b_diag() (+12 more)

### Community 22 - "Option Alignment Matcher"
Cohesion: 0.08
Nodes (18): detect_tts_lang(), extract_question_number(), _canonical_num_token(), _distinctive_content_tokens(), _extract_norm_forms(), _has_concrete_work_title(), match_presolve_to_options(), MatchResult (+10 more)

### Community 23 - "run_local.py"
Cohesion: 0.19
Nodes (4): main(), main(), _pick_free_port(), resolve_profile_key()

### Community 24 - "create_app"
Cohesion: 0.08
Nodes (27): is_night_turbo_window(), create_app(), adb_status(), adb_tap(), balance(), cancel_requests(), config_endpoint(), control_spectator() (+19 more)

### Community 25 - "ocr_guard.py"
Cohesion: 0.09
Nodes (11): classify_ocr_text(), compute_visual_cache_key(), _detect_leading_option_badge(), ensure_vit_resolution(), has_valid_four_options(), is_joke_riddle(), _is_math_expr_question_text(), normalize_vision_jpeg() (+3 more)

### Community 26 - "test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap"
Cohesion: 0.11
Nodes (7): build_system_prompt(), test_default_json_object_and_prompt_cache_stability(), test_latency_sla_early_salvage_ocr_reuse_and_fast_frontend(), test_reason_first_schema_and_partial_extraction(), test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap(), test_riddle_pun_vs_state_scratchpad_determinism_and_stability(), _kw_side()

### Community 27 - "render_synthetic_shopee_screen"
Cohesion: 0.10
Nodes (14): _draw_padlock_icon(), _load_font(), render_synthetic_shopee_screen(), _resolve_sans_font_path(), _wrap_text_px(), _render_question_only_screen(), test_black_bar_auto_trim_pillarbox_letterbox_and_ui_hook(), test_mixed_jpg_png_loading_and_dry_run_crops_dump() (+6 more)

### Community 28 - "extract_ocr_question_and_options"
Cohesion: 0.14
Nodes (12): classify_non_quiz_screen(), _clean_leading_option_artifacts(), extract_ocr_question_and_options(), is_answer_reveal_card(), normalize_ocr_whitespace(), _strip_repeated_option_badge(), _strip_selected_badge_text(), is_answer_reveal_visual() (+4 more)

### Community 29 - "._solve_tri_ensemble"
Cohesion: 0.15
Nodes (18): _cancel_pending(), _consume_done(), _finalize_result(), _find_majority(), _format_votes(), _get_pun_auto(), _is_weak_joke_vote(), _launch_slot() (+10 more)

### Community 30 - "Config Profile Resolution"
Cohesion: 0.16
Nodes (5): ensure_cloudflared(), _next_retry_delay(), _read_log_tail(), run_cloudflare_tunnel(), _start_tunnel_once()

### Community 31 - "classify_card_risk"
Cohesion: 0.20
Nodes (5): classify_card_risk(), detect_emoji_visual_puzzle(), _detect_math_word_risk(), detect_riddle_joke(), extract_ocr_options()

### Community 33 - "test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot"
Cohesion: 0.18
Nodes (3): resolve_force_ipv4(), build_sumopod_http_transport(), test_force_ipv4_config_and_sumopod_transport_init()

### Community 36 - "benchmark.py"
Cohesion: 0.19
Nodes (5): format_calibration_audit_lines(), format_cost_summary_line(), print_grand_total_scoreboard(), resolve_live_card_path(), test_benchmark_cost_summary_handles_balances_and_none()

### Community 37 - "resolve_transition_settle_ms"
Cohesion: 0.20
Nodes (4): build_parser(), parse_cli_args(), _resolve_hard_deadline_sec(), resolve_transition_settle_ms()

### Community 38 - "Cheap-Smart Model Probe"
Cohesion: 0.23
Nodes (6): _estimate_card_cost(), fetch_live_model_ids(), load_cheap_smart_cards(), main(), resolve_live_model_id(), run_probe_cheap_smart()

### Community 39 - "_evaluate_items"
Cohesion: 0.19
Nodes (7): crop_and_encode(), detect_white_card_bounds_py(), _evaluate_items(), _extract_raw_card_and_vision_jpeg(), _render_sunburst_bg(), run_smoke_test(), test_white_card_cropper_active_and_spectator()

### Community 40 - "json"
Cohesion: 0.24
Nodes (4): build_standalone_notebook(), main(), load_live_session_cards(), load_live_session_items()

### Community 41 - "._run_phase2_solve"
Cohesion: 0.11
Nodes (6): detect_lang_profile(), calibrate_confidence(), format_options_line(), normalize_question_key(), _riddle_kind(), format_source_diag()

### Community 42 - "Any"
Cohesion: 0.24
Nodes (6): compute_stability_report(), print_benchmark_table(), print_stability_report(), run_set_b(), _summarize_dry_run_rows(), test_grand_total_eco_smart_columns_and_calibration_audit()

### Community 43 - "reset_model_caps"
Cohesion: 0.07
Nodes (14): reset_model_caps(), test_cipher_solver_emoji_lyric_translation_joke_pop_culture_and_opt_dep(), test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release(), test_footer_alignment_universal_stall_breaker_text_fallback_stopwords_and_autolock(), test_joke_arbitration_blocks_low_guess_plus_fast_backup_over_g35(), test_joke_safety_hedge_at_4s_rescue_and_authority_preference(), test_riddle_joke_deferral_prompt_and_both_profile_escalation(), test_sse_events_endpoint_and_redesigned_ui_invariants() (+6 more)

### Community 44 - "Graphify Agent Instructions"
Cohesion: 0.33
Nodes (7): graphify-out/graph.json, graphify-out/GRAPH_REPORT.md, graphify, graphify CLI Commands, graphify-out/ Knowledge Graph, Subagent Graph-First Rule, graphify-out/wiki/index.md

### Community 45 - "Async Python Skill Patterns"
Cohesion: 0.33
Nodes (6): AsyncDatabaseConnection, Async Python Patterns Details, WebSocketServer, Coroutines and Tasks, Async Python Patterns Skill, asyncio Event Loop

### Community 46 - "_make_status_error"
Cohesion: 0.12
Nodes (11): _make_status_error(), test_eco_smart_solo_hedge_verify_and_risky_dual_routing(), _rsk_v400_complete(), test_eco_smart_zero_err_ocr_fallback_when_all_models_fail(), _side_fb(), _q4_vision_400(), test_streaming_chunks_and_partial_zero_err_resolution(), _slow_partial_stream() (+3 more)

### Community 47 - "test_tri_ensemble_early_lock_2_of_3_cancels_third"
Cohesion: 0.17
Nodes (8): test_anthropic_and_multi_provider_request_shaping_and_balanced_json(), _side_effect(), test_isolated_capability_degradation_on_400(), _side_effect(), test_tri_ensemble_early_lock_2_of_3_cancels_third(), _side_effect(), test_tri_ensemble_tie_breaker_majority(), _side_effect()

### Community 48 - "Python Architecture & Anti-Patterns"
Cohesion: 0.40
Nodes (5): Python Anti-Patterns Review Checklist, Python Anti-Patterns Checklist Skill, Python Design Patterns Details, Python Design Patterns Skill, KISS, SRP, Composition Over Inheritance

### Community 49 - "Shopee Quiz Profiles & Calibration"
Cohesion: 0.40
Nodes (5): eco_smart Quiz Profile, Epistemic Confidence Calibration, Kuis Shopee 12.12 Project, pay_to_win Quiz Profile, Python Package Dependencies

### Community 50 - "_find_interior_emoji_component"
Cohesion: 0.25
Nodes (4): _find_interior_emoji_component(), question_has_embedded_graphic(), question_has_emoji_clusters(), test_question_has_embedded_graphic_and_text_first_auto_vision_fallback()

### Community 52 - "test_concurrent_phase1_atomic_dedup_and_top_chrome_mask"
Cohesion: 0.25
Nodes (3): test_concurrent_phase1_atomic_dedup_and_top_chrome_mask(), _slow_presolve(), test_presolve_excludes_q4_eco_hedge_and_phase2_cancels_active()

### Community 53 - "Python Resource Cleanup Patterns"
Cohesion: 0.50
Nodes (4): Python Resource Management Details, ExitStack and AsyncExitStack, Context Managers (__enter__/__exit__), Python Resource Management Skill

### Community 54 - "Pytest AAA Patterns"
Cohesion: 0.67
Nodes (4): Python Testing Advanced Patterns, Python Testing Patterns Details, Arrange-Act-Assert (AAA) Pattern, Python Testing Patterns Skill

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

### Community 63 - "extract_presearch_queries"
Cohesion: 0.27
Nodes (5): extract_presearch_queries(), extract_quoted_spans(), should_presearch(), test_multiline_ocr_quote_extraction(), test_proactive_presearch_and_1_turn_vision()

### Community 64 - "_build_synthetic_1080x2400_fixture"
Cohesion: 0.29
Nodes (4): _build_synthetic_1080x2400_fixture(), _make_blurry_four_pill_card(), test_stage0b_pure_app_spectator_low_contrast_and_multiline_options(), test_zero_gap_flex_stack_geometry_and_reveal_stability()

### Community 75 - ".complete_presolve"
Cohesion: 0.16
Nodes (3): build_wordplay_seeds_system_prompt(), _parse_web_search_query(), record_success()

## Knowledge Gaps
- **44 isolated node(s):** `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks`, `asyncio Event Loop`, `Python Anti-Patterns Review Checklist` (+39 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 624 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **16 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `SumoPodClient` connect `SumoPodClient` to `re`, `numpy`, `Synthetic UI Test Suite`, `get_model_caps`, `Search & Answer Guards`, `extract_structured_card_ocr`, `frame_stability.py`, `JSON & Stream Recovery`, `Fake Response Test Helpers`, `CallProgress`, `Flask Waitress Server App`, `Quiz Prompt Templates`, `Option Alignment Matcher`, `run_local.py`, `create_app`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `render_synthetic_shopee_screen`, `extract_ocr_question_and_options`, `test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot`, `Pay-to-Win Arbiter Tests`, `Cheap-Smart Model Probe`, `._run_phase2_solve`, `reset_model_caps`, `_make_status_error`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`, `_find_interior_emoji_component`, `server.py`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `.warmup_pool`, `QuizSolver`, `extract_presearch_queries`, `test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle`, `.complete_presolve`, `test_warmup_pool_handles_read_timeout_and_partial_failures`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`?**
  _High betweenness centrality (0.114) - this node is a cross-community bridge._
- **Are the 95 inferred relationships involving `SumoPodClient` (e.g. with `run_probe_cheap_smart()` and `main()`) actually correct?**
  _`SumoPodClient` has 95 INFERRED edges - model-reasoned connections that need verification._
- **What connects `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks` to the rest of the system?**
  _44 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Frontend UI & Frame Pipeline` be split into smaller, more focused modules?**
  _Cohesion score 0.05246913580246913 - nodes in this community are weakly interconnected._
- **Why does `QuizSolver` connect `QuizSolver` to `get_profile`, `Synthetic UI Test Suite`, `SumoPodClient`, `Search & Answer Guards`, `extract_structured_card_ocr`, `frame_stability.py`, `Fake Response Test Helpers`, `._presolve_eco_smart`, `CallProgress`, `Flask Waitress Server App`, `Model Routing & Partner Grace`, `Option Alignment Matcher`, `run_local.py`, `create_app`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `render_synthetic_shopee_screen`, `._solve_tri_ensemble`, `benchmark.py`, `_evaluate_items`, `._run_phase2_solve`, `Any`, `reset_model_caps`, `_make_status_error`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`, `server.py`, `extract_presearch_queries`?**
  _High betweenness centrality (0.077) - this node is a cross-community bridge._
- **Are the 42 inferred relationships involving `QuizSolver` (e.g. with `main()` and `main()`) actually correct?**
  _`QuizSolver` has 42 INFERRED edges - model-reasoned connections that need verification._
- **Should `re` be split into smaller, more focused modules?**
  _Cohesion score 0.05157894736842105 - nodes in this community are weakly interconnected._