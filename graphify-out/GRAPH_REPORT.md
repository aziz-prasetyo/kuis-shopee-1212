# Graph Report - kuis-shopee-1212  (2026-12-07)

## Corpus Check
- 24 files · ~151,960 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 4 file(s) not represented in the graph (top: (none) 2, .example 1, .ipynb 1)

## Summary
- 1195 nodes · 3139 edges · 85 communities (53 shown, 32 thin omitted)
- Extraction: 83% EXTRACTED · 17% INFERRED · 0% AMBIGUOUS · INFERRED: 524 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `b980e155`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- .pre_solve_question
- web_search.py
- frame_stability.py
- QuizSolver
- ocr_guard.py
- Any
- Image
- test_core.py
- evaluateQuestionLock
- encode_vision_card
- .complete_presolve
- SumoPodClient
- _riddle_kind
- CallProgress
- solver.py
- _make_fake_response
- cli.py
- run_probe_cheap_smart
- ._solve_eco_smart
- ._solve_tri_ensemble
- get_profile
- reset_model_caps
- config.py
- create_app
- benchmark.py
- detect_white_card_bbox
- test_tier_first_math_word_phonetic_pun_override_and_escalated_grace
- test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration
- extract_presearch_queries
- create_app
- test_riddle_pun_vs_state_scratchpad_determinism_and_stability
- tunnel.py
- test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle
- resolve_force_ipv4
- os
- print_grand_total_scoreboard
- _evaluate_items
- get_profile
- numpy
- json
- PreSolveResult
- test_wordplay_seed_prewarm_and_compact_joke_caps
- test_concurrent_phase1_atomic_dedup_and_top_chrome_mask
- detect_riddle_joke
- Any
- Async Python Patterns Details
- compute_visual_cache_key
- test_eco_smart_solo_hedge_verify_and_risky_dual_routing
- classify_card_risk
- .warmup_pool
- Python Design Patterns Skill
- Kuis Shopee 12.12 Project
- .solve_card_image
- config.py
- format_warmup_banner
- test_wikimedia_html_stripping_and_user_agent
- Python Resource Management Details
- Python Testing Patterns Skill
- is_colab
- Python Type Safety Skill
- Tailwind Design System Details
- Frontend Design Skill
- Python Configuration Management Skill
- Python Error Handling Details
- Python Performance Optimization Details
- test_explicit_badge_no_shift_upward_retry_and_duplicate_option_gate
- test_multi_session_manifest_loading_and_grand_total_scoreboard
- Explicit Public APIs with __all__
- Flask Application Factory & Blueprints
- Python Code Style & Documentation Skill
- Smart OCR Skill (PaddleOCR)
- print_stability_report
- quiz-assistant
- initAudio
- resetMainAnswerCardToNeutral
- setAppMode
- syncManualSliders
- syncSettingsSummaryPills
- syncSpectatorControlUI
- updateQuestionCounterBadge
- detect_active_phone_viewport
- is_answer_reveal_visual
- _preprocess_ocr_strip

## God Nodes (most connected - your core abstractions)
1. `QuizSolver` - 105 edges
2. `SumoPodClient` - 104 edges
3. `reset_model_caps()` - 60 edges
4. `_make_dummy_jpeg_bytes()` - 58 edges
5. `extract_structured_card_ocr()` - 45 edges
6. `_make_fake_response()` - 38 edges
7. `get_model_caps()` - 32 edges
8. `CallProgress` - 32 edges
9. `render_synthetic_shopee_screen()` - 32 edges
10. `create_app()` - 31 edges

## Surprising Connections (you probably didn't know these)
- `_as_dict()` --indirect_call--> `model_dump()`  [INFERRED]
  src/quiz_assistant/sumopod_client.py → tests/test_core.py
- `_with_header_and_chat_noise()` --calls--> `render_synthetic_shopee_screen()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/benchmark.py
- `test_persistent_tesseract_close_is_idempotent()` --uses--> `PersistentTesseract`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py
- `test_question_has_embedded_graphic_and_text_first_auto_vision_fallback()` --uses--> `StructuredCardOCR`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py
- `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap()` --uses--> `StructuredCardOCR`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py

## Import Cycles
- None detected.

## Communities (85 total, 32 thin omitted)

### Community 0 - ".pre_solve_question"
Cohesion: 0.10
Nodes (9): normalize_search_mode(), resolve_profile_key(), is_option_dependent_question(), strip_ready_phase_lines(), strip_spectator_banner_text(), normalize_question_for_match(), question_similarity(), token_containment() (+1 more)

### Community 1 - "web_search.py"
Cohesion: 0.08
Nodes (19): _clean_text(), filter_relevant_results(), format_compact_snippets(), _is_lyrics_or_music_query(), is_source_ssl_disabled(), _is_ssl_error(), _is_word_or_idiom_query(), _rank_and_dedup() (+11 more)

### Community 2 - "frame_stability.py"
Cohesion: 0.09
Nodes (9): analyze_masked_card_frame(), _build_interior_masks(), grid_diff(), luma_grid_diff(), _mask_has_cells(), MaskedFrameStabilityTracker, min_shifted_grid_diff(), _to_rgb_image() (+1 more)

### Community 3 - "QuizSolver"
Cohesion: 0.07
Nodes (8): QuizSolver, test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release(), test_joke_safety_hedge_at_4s_rescue_and_authority_preference(), test_phase2_inflight_grace_1400ms_and_math_fast_handoff(), test_phase2_single_flight_dedup_coalesces_concurrent_calls(), test_riddle_joke_deferral_prompt_and_both_profile_escalation(), test_tri_ensemble_multi_buffer_stream_partial_and_benchmark_summary(), _slow_partial()

### Community 4 - "ocr_guard.py"
Cohesion: 0.08
Nodes (25): classify_non_quiz_screen(), classify_ocr_text(), _clean_leading_option_artifacts(), _clean_ocr_lines(), crop_to_active_phone_viewport(), detect_card_phase(), _detect_leading_option_badge(), _detect_math_word_risk() (+17 more)

### Community 5 - "Any"
Cohesion: 0.09
Nodes (28): _as_dict(), _extract_balanced_json_object(), extract_completion_parts(), _extract_numeric_field(), extract_partial_stream_answer(), _flatten_reasoning_text(), _get_field(), _normalize_aliases() (+20 more)

### Community 6 - "Image"
Cohesion: 0.08
Nodes (15): _clean_foreground_specks(), get_ocr_engine(), has_tesseract(), is_valid_ocr_crop(), _needs_multiline_psm(), OCRGuardEngine, _run_one(), _pad_white_border() (+7 more)

### Community 7 - "test_core.py"
Cohesion: 0.05
Nodes (30): render_synthetic_shopee_screen(), _build_synthetic_1080x2400_fixture(), _make_blurry_four_pill_card(), _render_answer_reveal_screen(), _render_question_only_screen(), test_answer_reveal_card_and_waiting_next_question_lifecycle(), test_black_bar_auto_trim_pillarbox_letterbox_and_ui_hook(), test_blue_selection_vs_answer_key_reveal_and_pill_stillness() (+22 more)

### Community 8 - "evaluateQuestionLock"
Cohesion: 0.07
Nodes (34): analyzeCardFrame, applyOverlayBox, detectActivePhoneViewport, detectWhiteCardBounds, _drawZoneBox, enterWaitingNextQuestion, evaluateOptionsRevealLock, evaluateQuestionLock (+26 more)

### Community 9 - "encode_vision_card"
Cohesion: 0.22
Nodes (6): encode_vision_card(), enhance_card_for_vision(), ensure_vit_resolution(), normalize_vision_jpeg(), _stretch_card_levels_arr(), test_deepseek_vit_resolution_alignment()

### Community 10 - ".complete_presolve"
Cohesion: 0.09
Nodes (10): build_wordplay_seeds_system_prompt(), _default_caps_for_model(), degrade_model_caps_on_400(), get_model_state_snapshot(), ModelCapabilities, ModelRuntimeState, record_call_start(), record_failover() (+2 more)

### Community 11 - "SumoPodClient"
Cohesion: 0.13
Nodes (20): get_model_caps(), SumoPodClient, test_client_keepalive_heartbeat_and_pool(), test_dashscope_param_mutual_exclusion_starvation_guard_and_joke_hedge_fresh_socket(), test_default_thinking_min_max_tokens_and_empty_content_stream_partial_recovery(), test_dynamic_card_snapping_hm_scoping_and_antistall_watchdogs(), test_emergency_rescue_promotes_high_logic_over_low_guess_survivor(), test_epistemic_calibrate_confidence_and_temperature_400_degrade() (+12 more)

### Community 12 - "_riddle_kind"
Cohesion: 0.25
Nodes (4): calibrate_confidence(), _eco_verifier_for_risk(), _has_concrete_work_title(), _riddle_kind()

### Community 14 - "solver.py"
Cohesion: 0.09
Nodes (14): _canonical_num_token(), compute_calibrated_confidence(), _distinctive_content_tokens(), _extract_norm_forms(), extract_ocr_last_resort_answer(), format_options_line(), _parse_spelled_number(), _presolve_answers_equivalent() (+6 more)

### Community 15 - "_make_fake_response"
Cohesion: 0.09
Nodes (30): _make_fake_response(), model_dump(), _make_status_error(), _side_effect(), test_eco_smart_circuit_breaker_and_cooldown_fallback(), test_extract_completion_parts_defensive(), test_fuzzy_containment_cache_tiny_crop_and_phase1_noise_guards(), _fake_create() (+22 more)

### Community 16 - "cli.py"
Cohesion: 0.15
Nodes (6): build_local_url(), _is_addr_in_use(), _is_wsl_env(), main(), open_browser_best_effort(), resolve_bind_port()

### Community 17 - "run_probe_cheap_smart"
Cohesion: 0.09
Nodes (17): _estimate_card_cost(), fetch_live_model_ids(), load_cheap_smart_cards(), main(), resolve_live_model_id(), run_probe_cheap_smart(), _append_archetype_addenda(), build_ocr_fallback_user_prompt() (+9 more)

### Community 18 - "._solve_eco_smart"
Cohesion: 0.08
Nodes (18): get_model_spec(), is_default_thinking_model(), _format_two(), _role_prof(), _usable(), _finalize(), _find_agreement(), _stop_pending() (+10 more)

### Community 19 - "._solve_tri_ensemble"
Cohesion: 0.14
Nodes (17): _consume_done(), _finalize_result(), _find_majority(), _format_votes(), _get_pun_auto(), _is_weak_joke_vote(), _launch_slot(), _maybe_launch_arbiter() (+9 more)

### Community 20 - "get_profile"
Cohesion: 0.21
Nodes (9): main(), default_benchmark_dir(), discover_live_sessions(), has_live_benchmark_data(), init_session_manifest(), _list_session_images(), resolve_session_dir(), run_dual_benchmark() (+1 more)

### Community 21 - "reset_model_caps"
Cohesion: 0.09
Nodes (23): reset_model_caps(), _make_dummy_jpeg_bytes(), test_anthropic_and_multi_provider_request_shaping_and_balanced_json(), test_consistent_low_effort_across_turn1_and_turn2(), test_default_json_object_and_prompt_cache_stability(), test_eco_smart_zero_err_ocr_fallback_when_all_models_fail(), test_eco_smart_zero_overhead_and_adaptive_escalate(), test_g35_cold_socket_wordplay_seeds_and_punchline_strength_tiebreak() (+15 more)

### Community 23 - "create_app"
Cohesion: 0.20
Nodes (3): solve(), _decode_binary_image(), serve_app()

### Community 24 - "benchmark.py"
Cohesion: 0.16
Nodes (5): _draw_padlock_icon(), _load_font(), resolve_live_card_path(), _resolve_sans_font_path(), _wrap_text_px()

### Community 25 - "detect_white_card_bbox"
Cohesion: 0.21
Nodes (7): detect_white_card_bbox(), measure_card_dark_p5(), _measure_patch_dark_p5(), _prepare_ocr_grayscale(), _prepare_spectator_ocr_gray(), _measure_patch_dark_p5(), test_spectator_vs_active_upper_stats_detection()

### Community 26 - "test_tier_first_math_word_phonetic_pun_override_and_escalated_grace"
Cohesion: 0.12
Nodes (5): find_bilingual_phonetic_pun_matches(), find_bilingual_phonetic_pun_scored(), normalize_english_to_id_phonetic(), _normalize_id_option_word(), test_tier_first_math_word_phonetic_pun_override_and_escalated_grace()

### Community 28 - "extract_presearch_queries"
Cohesion: 0.38
Nodes (4): extract_presearch_queries(), extract_quoted_spans(), should_presearch(), test_multiline_ocr_quote_extraction()

### Community 29 - "create_app"
Cohesion: 0.13
Nodes (13): create_app(), balance(), cancel_requests(), control_spectator(), _is_authorized(), warmup(), test_balance_calculation_and_flask_routes(), test_cli_warmup_banner_no_leakage_and_local_url_auth() (+5 more)

### Community 30 - "test_riddle_pun_vs_state_scratchpad_determinism_and_stability"
Cohesion: 0.12
Nodes (7): build_system_prompt(), test_proactive_presearch_and_1_turn_vision(), _vision_once(), test_reason_first_schema_and_partial_extraction(), test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap(), test_riddle_pun_vs_state_scratchpad_determinism_and_stability(), _kw_side()

### Community 31 - "tunnel.py"
Cohesion: 0.16
Nodes (5): ensure_cloudflared(), _next_retry_delay(), _read_log_tail(), run_cloudflare_tunnel(), _start_tunnel_once()

### Community 32 - "test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle"
Cohesion: 0.20
Nodes (3): _cancel_pending(), salvage_stream_buffer_vote(), test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle()

### Community 34 - "os"
Cohesion: 0.22
Nodes (4): build_parser(), parse_cli_args(), resolve_transition_settle_ms(), test_cli_arg_parsing_env_defaults_and_clamping()

### Community 35 - "print_grand_total_scoreboard"
Cohesion: 0.29
Nodes (5): format_calibration_audit_lines(), format_cost_summary_line(), print_grand_total_scoreboard(), test_benchmark_cost_summary_handles_balances_and_none(), test_grand_total_eco_smart_columns_and_calibration_audit()

### Community 36 - "_evaluate_items"
Cohesion: 0.15
Nodes (8): crop_and_encode(), detect_white_card_bounds_py(), _extract_raw_card_and_vision_jpeg(), load_live_session_cards(), load_live_session_items(), _render_sunburst_bg(), run_smoke_test(), test_white_card_cropper_active_and_spectator()

### Community 37 - "get_profile"
Cohesion: 0.26
Nodes (8): _evaluate_items(), print_benchmark_table(), run_live_session(), run_set_a(), run_set_b(), _summarize_dry_run_rows(), get_profile(), test_benchmark_summary_reports_hedge_counts()

### Community 38 - "numpy"
Cohesion: 0.10
Nodes (22): LayoutCalibration, classify_visual_screen_state(), count_visual_option_rows(), crop_to_active_phone_viewport(), detect_active_phone_viewport(), detect_option_boxes(), detect_post_quiz_summary_visual(), detect_question_box() (+14 more)

### Community 40 - "PreSolveResult"
Cohesion: 0.27
Nodes (7): match_presolve_to_options(), MatchResult, PreSolveResult, test_block2_bicubic_upscale_and_token_overlap_presolve_match(), test_match_presolve_to_options_and_guards(), _ps(), test_numeric_unit_presolve_match_km_disambiguation()

### Community 42 - "test_concurrent_phase1_atomic_dedup_and_top_chrome_mask"
Cohesion: 0.22
Nodes (4): test_concurrent_phase1_atomic_dedup_and_top_chrome_mask(), test_fuzzy_presolve_matching_and_concurrent_phase1_dedup(), _slow_presolve(), test_presolve_excludes_q4_eco_hedge_and_phase2_cancels_active()

### Community 44 - "Any"
Cohesion: 0.20
Nodes (8): _classify_punchline_mechanism(), _compute_auto_phonetic_pun(), _extract_positive_phonetic_hits(), _log_pun_scan(), _maybe_apply_phonetic_pun_override(), _merge_epistemic_fields(), _phonetic_scan_matches_letter(), _resolve_authority()

### Community 45 - "Async Python Patterns Details"
Cohesion: 0.33
Nodes (6): AsyncDatabaseConnection, Async Python Patterns Details, WebSocketServer, Coroutines and Tasks, Async Python Patterns Skill, asyncio Event Loop

### Community 46 - "compute_visual_cache_key"
Cohesion: 0.25
Nodes (4): compute_visual_cache_key(), detect_lang_profile(), detect_tts_lang(), test_visual_dhash_timer_invariance_and_ocr_classifier()

### Community 48 - "classify_card_risk"
Cohesion: 0.25
Nodes (5): classify_card_risk(), render_card_zones_overlay(), StructuredCardOCR, test_classify_card_risk_and_ocr_question_extraction(), test_classify_card_risk_excludes_objective_superlatives_and_flags_riddles()

### Community 49 - ".warmup_pool"
Cohesion: 0.18
Nodes (3): _loop(), _ping(), test_warmup_pool_handles_read_timeout_and_partial_failures()

### Community 50 - "Python Design Patterns Skill"
Cohesion: 0.40
Nodes (5): Python Anti-Patterns Review Checklist, Python Anti-Patterns Checklist Skill, Python Design Patterns Details, Python Design Patterns Skill, KISS, SRP, Composition Over Inheritance

### Community 51 - "Kuis Shopee 12.12 Project"
Cohesion: 0.40
Nodes (5): eco_smart Quiz Profile, Epistemic Confidence Calibration, Kuis Shopee 12.12 Project, pay_to_win Quiz Profile, Python Package Dependencies

### Community 52 - ".solve_card_image"
Cohesion: 0.14
Nodes (3): _InFlightHandle, normalize_question_key(), format_source_diag()

### Community 56 - "Python Resource Management Details"
Cohesion: 0.50
Nodes (4): Python Resource Management Details, ExitStack and AsyncExitStack, Context Managers (__enter__/__exit__), Python Resource Management Skill

### Community 57 - "Python Testing Patterns Skill"
Cohesion: 0.67
Nodes (4): Python Testing Advanced Patterns, Python Testing Patterns Details, Arrange-Act-Assert (AAA) Pattern, Python Testing Patterns Skill

### Community 59 - "Python Type Safety Skill"
Cohesion: 0.67
Nodes (3): Python Type Safety Details, Structural Typing with Protocols, Python Type Safety Skill

### Community 60 - "Tailwind Design System Details"
Cohesion: 0.67
Nodes (3): Tailwind Design System Advanced Patterns, Tailwind Design System Details, Tailwind Design System (v4) Skill

### Community 61 - "Frontend Design Skill"
Cohesion: 0.67
Nodes (3): Apache License 2.0, Frontend Design Skill, Intentional Typography & Visual Hierarchy

### Community 62 - "Python Configuration Management Skill"
Cohesion: 0.67
Nodes (3): Python Configuration Details, Python Configuration Management Skill, Pydantic BaseSettings

### Community 63 - "Python Error Handling Details"
Cohesion: 0.67
Nodes (3): BatchResult, Python Error Handling Details, Python Error Handling Skill

### Community 64 - "Python Performance Optimization Details"
Cohesion: 0.67
Nodes (3): Python Performance Optimization Advanced Reference, Python Performance Optimization Details, Python Performance Optimization Skill

## Knowledge Gaps
- **54 isolated node(s):** `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks`, `asyncio Event Loop`, `Python Anti-Patterns Review Checklist` (+49 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 524 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **32 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `QuizSolver` connect `QuizSolver` to `.pre_solve_question`, `test_core.py`, `SumoPodClient`, `CallProgress`, `solver.py`, `_make_fake_response`, `cli.py`, `._solve_eco_smart`, `._solve_tri_ensemble`, `get_profile`, `reset_model_caps`, `config.py`, `create_app`, `benchmark.py`, `test_tier_first_math_word_phonetic_pun_override_and_escalated_grace`, `test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration`, `create_app`, `test_riddle_pun_vs_state_scratchpad_determinism_and_stability`, `test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle`, `_evaluate_items`, `get_profile`, `test_wordplay_seed_prewarm_and_compact_joke_caps`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `.solve_card_image`, `.pre_solve_cache_lock`?**
  _High betweenness centrality (0.108) - this node is a cross-community bridge._
- **Are the 70 inferred relationships involving `QuizSolver` (e.g. with `main()` and `main()`) actually correct?**
  _`QuizSolver` has 70 INFERRED edges - model-reasoned connections that need verification._
- **What connects `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks` to the rest of the system?**
  _54 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `.pre_solve_question` be split into smaller, more focused modules?**
  _Cohesion score 0.09852216748768473 - nodes in this community are weakly interconnected._
- **Why does `SumoPodClient` connect `SumoPodClient` to `QuizSolver`, `Any`, `test_core.py`, `.complete_presolve`, `CallProgress`, `solver.py`, `_make_fake_response`, `cli.py`, `run_probe_cheap_smart`, `get_profile`, `reset_model_caps`, `config.py`, `create_app`, `test_tier_first_math_word_phonetic_pun_override_and_escalated_grace`, `test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration`, `create_app`, `test_riddle_pun_vs_state_scratchpad_determinism_and_stability`, `test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle`, `resolve_force_ipv4`, `test_wordplay_seed_prewarm_and_compact_joke_caps`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `.warmup_pool`, `.solve_card_image`?**
  _High betweenness centrality (0.057) - this node is a cross-community bridge._
- **Are the 80 inferred relationships involving `SumoPodClient` (e.g. with `run_probe_cheap_smart()` and `main()`) actually correct?**
  _`SumoPodClient` has 80 INFERRED edges - model-reasoned connections that need verification._
- **Should `web_search.py` be split into smaller, more focused modules?**
  _Cohesion score 0.08048780487804878 - nodes in this community are weakly interconnected._