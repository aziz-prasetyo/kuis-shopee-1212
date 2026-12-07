# Graph Report - kuis-shopee-1212  (2026-12-07)

## Corpus Check
- 24 files · ~149,055 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 4 file(s) not represented in the graph (top: (none) 2, .example 1, .ipynb 1)

## Summary
- 1182 nodes · 3098 edges · 84 communities (52 shown, 32 thin omitted)
- Extraction: 83% EXTRACTED · 17% INFERRED · 0% AMBIGUOUS · INFERRED: 528 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `bf046aae`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- .solve_card_image
- web_search.py
- frame_stability.py
- QuizSolver
- extract_structured_card_ocr
- Any
- Image
- test_core.py
- evaluateQuestionLock
- ocr_guard.py
- ModelRuntimeState
- SumoPodClient
- Any
- CallProgress
- solver.py
- _make_fake_response
- cli.py
- prompts.py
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
- extract_completion_parts
- run_probe_cheap_smart
- tunnel.py
- test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle
- resolve_force_ipv4
- os
- test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap
- _evaluate_items
- Any
- numpy
- json
- PreSolveResult
- test_wordplay_seed_prewarm_and_compact_joke_caps
- test_concurrent_phase1_atomic_dedup_and_top_chrome_mask
- detect_riddle_joke
- _log_pun_scan
- Async Python Patterns Details
- test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release
- test_eco_smart_solo_hedge_verify_and_risky_dual_routing
- test_tri_ensemble_early_lock_2_of_3_cancels_third
- .warmup_pool
- Python Design Patterns Skill
- Kuis Shopee 12.12 Project
- _InFlightHandle
- compute_calibrated_confidence
- test_phase2_single_flight_dedup_coalesces_concurrent_calls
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
- ModelCapabilities
- quiz-assistant
- initAudio
- resetMainAnswerCardToNeutral
- setAppMode
- syncManualSliders
- syncSettingsSummaryPills
- syncSpectatorControlUI
- updateQuestionCounterBadge
- test_riddle_lateral_routing_eco_qwen_g35_and_punchline_tiebreak
- is_default_thinking_model

## God Nodes (most connected - your core abstractions)
1. `QuizSolver` - 103 edges
2. `SumoPodClient` - 102 edges
3. `reset_model_caps()` - 58 edges
4. `_make_dummy_jpeg_bytes()` - 56 edges
5. `extract_structured_card_ocr()` - 45 edges
6. `_make_fake_response()` - 38 edges
7. `get_model_caps()` - 32 edges
8. `CallProgress` - 32 edges
9. `render_synthetic_shopee_screen()` - 32 edges
10. `create_app()` - 31 edges

## Surprising Connections (you probably didn't know these)
- `test_numeric_unit_presolve_match_km_disambiguation()` --uses--> `PreSolveResult`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/solver.py
- `test_persistent_tesseract_close_is_idempotent()` --uses--> `PersistentTesseract`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py
- `test_question_has_embedded_graphic_and_text_first_auto_vision_fallback()` --uses--> `StructuredCardOCR`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py
- `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap()` --uses--> `StructuredCardOCR`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py
- `test_tier_first_math_word_phonetic_pun_override_and_escalated_grace()` --uses--> `StructuredCardOCR`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py

## Import Cycles
- None detected.

## Communities (84 total, 32 thin omitted)

### Community 0 - ".solve_card_image"
Cohesion: 0.09
Nodes (11): normalize_search_mode(), is_clean_phase1_question_text(), is_option_dependent_question(), strip_card_boilerplate(), strip_spectator_banner_text(), extract_ocr_last_resort_answer(), normalize_question_for_match(), normalize_question_key() (+3 more)

### Community 1 - "web_search.py"
Cohesion: 0.08
Nodes (19): _clean_text(), filter_relevant_results(), format_compact_snippets(), _is_lyrics_or_music_query(), is_source_ssl_disabled(), _is_ssl_error(), _is_word_or_idiom_query(), _rank_and_dedup() (+11 more)

### Community 2 - "frame_stability.py"
Cohesion: 0.09
Nodes (9): analyze_masked_card_frame(), _build_interior_masks(), grid_diff(), luma_grid_diff(), _mask_has_cells(), MaskedFrameStabilityTracker, min_shifted_grid_diff(), _to_rgb_image() (+1 more)

### Community 3 - "QuizSolver"
Cohesion: 0.09
Nodes (9): QuizSolver, test_eco_smart_zero_overhead_and_adaptive_escalate(), test_expanded_option_dependent_deferral_and_solved_dedup(), _full_create(), test_phase2_inflight_grace_1400ms_and_math_fast_handoff(), test_riddle_joke_deferral_prompt_and_both_profile_escalation(), test_tri_ensemble_multi_buffer_stream_partial_and_benchmark_summary(), _slow_partial() (+1 more)

### Community 4 - "extract_structured_card_ocr"
Cohesion: 0.08
Nodes (25): classify_card_risk(), classify_non_quiz_screen(), classify_ocr_text(), _clean_ocr_lines(), detect_card_phase(), _detect_leading_option_badge(), _detect_math_word_risk(), extract_ocr_options() (+17 more)

### Community 5 - "Any"
Cohesion: 0.12
Nodes (23): _extract_balanced_json_object(), extract_partial_stream_answer(), _flatten_reasoning_text(), _normalize_aliases(), _normalize_alt_letter(), _normalize_idiom_variants(), _normalize_phonetic_scan(), _normalize_punchline_strength() (+15 more)

### Community 6 - "Image"
Cohesion: 0.10
Nodes (12): _clean_foreground_specks(), get_ocr_engine(), is_valid_ocr_crop(), OCRGuardEngine, _run_one(), _pad_white_border(), PersistentTesseract, _safe_ocr_crop() (+4 more)

### Community 7 - "test_core.py"
Cohesion: 0.04
Nodes (30): render_synthetic_shopee_screen(), _build_synthetic_1080x2400_fixture(), _make_blurry_four_pill_card(), _render_answer_reveal_screen(), _render_question_only_screen(), test_answer_reveal_card_and_waiting_next_question_lifecycle(), test_black_bar_auto_trim_pillarbox_letterbox_and_ui_hook(), test_blue_selection_vs_answer_key_reveal_and_pill_stillness() (+22 more)

### Community 8 - "evaluateQuestionLock"
Cohesion: 0.07
Nodes (34): analyzeCardFrame, applyOverlayBox, detectActivePhoneViewport, detectWhiteCardBounds, _drawZoneBox, enterWaitingNextQuestion, evaluateOptionsRevealLock, evaluateQuestionLock (+26 more)

### Community 9 - "ocr_guard.py"
Cohesion: 0.07
Nodes (15): compute_visual_cache_key(), crop_to_active_phone_viewport(), detect_active_phone_viewport(), detect_lang_profile(), encode_vision_card(), enhance_card_for_vision(), ensure_vit_resolution(), extract_high_contrast_text() (+7 more)

### Community 10 - "ModelRuntimeState"
Cohesion: 0.20
Nodes (5): get_model_state_snapshot(), ModelRuntimeState, record_call_start(), record_failover(), record_hedge()

### Community 11 - "SumoPodClient"
Cohesion: 0.13
Nodes (19): SumoPodClient, test_cli_warmup_banner_no_leakage_and_local_url_auth(), test_client_keepalive_heartbeat_and_pool(), test_dashscope_param_mutual_exclusion_starvation_guard_and_joke_hedge_fresh_socket(), test_default_thinking_min_max_tokens_and_empty_content_stream_partial_recovery(), test_dynamic_card_snapping_hm_scoping_and_antistall_watchdogs(), test_emergency_rescue_promotes_high_logic_over_low_guess_survivor(), test_epistemic_calibrate_confidence_and_temperature_400_degrade() (+11 more)

### Community 12 - "Any"
Cohesion: 0.08
Nodes (12): calibrate_confidence(), _eco_verifier_for_risk(), _has_concrete_work_title(), _presolve_answers_equivalent(), _PreSolveCacheEntry, _format_two(), _usable(), _finalize() (+4 more)

### Community 13 - "CallProgress"
Cohesion: 0.12
Nodes (5): build_wordplay_seeds_system_prompt(), _branch_b_diag(), CallProgress, degrade_model_caps_on_400(), record_success()

### Community 14 - "solver.py"
Cohesion: 0.08
Nodes (15): detect_tts_lang(), has_tesseract(), _canonical_num_token(), _classify_punchline_mechanism(), _distinctive_content_tokens(), _extract_norm_forms(), format_options_line(), _merge_epistemic_fields() (+7 more)

### Community 15 - "_make_fake_response"
Cohesion: 0.11
Nodes (28): _make_fake_response(), _make_status_error(), _side_effect(), test_balance_calculation_and_flask_routes(), test_eco_smart_circuit_breaker_and_cooldown_fallback(), test_eco_smart_zero_err_ocr_fallback_when_all_models_fail(), test_fuzzy_containment_cache_tiny_crop_and_phase1_noise_guards(), _fake_create() (+20 more)

### Community 16 - "cli.py"
Cohesion: 0.12
Nodes (8): build_local_url(), format_warmup_banner(), _is_addr_in_use(), _is_wsl_env(), main(), open_browser_best_effort(), resolve_bind_port(), _sanitize_status_codes()

### Community 17 - "prompts.py"
Cohesion: 0.10
Nodes (15): _append_archetype_addenda(), build_ocr_fallback_user_prompt(), build_presolve_system_prompt(), build_presolve_user_prompt(), build_system_prompt(), build_text_quiz_user_prompt(), build_vision_user_prompt(), build_wordplay_seeds_user_prompt() (+7 more)

### Community 18 - "._solve_eco_smart"
Cohesion: 0.16
Nodes (13): get_model_spec(), _role_prof(), _drop_pending_partners(), _format_two_votes(), _handle_risky_done(), _maybe_launch_risky_emergency(), _resolve_authority(), _role_profile() (+5 more)

### Community 19 - "._solve_tri_ensemble"
Cohesion: 0.12
Nodes (17): _compute_auto_phonetic_pun(), _cancel_pending(), _consume_done(), _finalize_result(), _find_majority(), _format_votes(), _get_pun_auto(), _launch_slot() (+9 more)

### Community 20 - "get_profile"
Cohesion: 0.17
Nodes (11): default_benchmark_dir(), discover_live_sessions(), has_live_benchmark_data(), init_session_manifest(), _list_session_images(), resolve_session_dir(), run_dual_benchmark(), run_live_session() (+3 more)

### Community 21 - "reset_model_caps"
Cohesion: 0.10
Nodes (23): reset_model_caps(), _make_dummy_jpeg_bytes(), test_anthropic_and_multi_provider_request_shaping_and_balanced_json(), test_consistent_low_effort_across_turn1_and_turn2(), test_default_json_object_and_prompt_cache_stability(), test_g35_cold_socket_wordplay_seeds_and_punchline_strength_tiebreak(), test_isolated_capability_degradation_on_400(), test_joke_safety_hedge_at_4s_rescue_and_authority_preference() (+15 more)

### Community 22 - "config.py"
Cohesion: 0.20
Nodes (4): main(), main(), _pick_free_port(), load_api_key()

### Community 23 - "create_app"
Cohesion: 0.14
Nodes (9): create_app(), balance(), cancel_requests(), control_spectator(), _is_authorized(), solve(), warmup(), _decode_binary_image() (+1 more)

### Community 24 - "benchmark.py"
Cohesion: 0.16
Nodes (5): _draw_padlock_icon(), _load_font(), resolve_live_card_path(), _resolve_sans_font_path(), _wrap_text_px()

### Community 25 - "detect_white_card_bbox"
Cohesion: 0.22
Nodes (6): detect_white_card_bbox(), measure_card_dark_p5(), _measure_patch_dark_p5(), _prepare_ocr_grayscale(), _prepare_spectator_ocr_gray(), test_spectator_vs_active_upper_stats_detection()

### Community 26 - "test_tier_first_math_word_phonetic_pun_override_and_escalated_grace"
Cohesion: 0.13
Nodes (5): find_bilingual_phonetic_pun_matches(), find_bilingual_phonetic_pun_scored(), normalize_english_to_id_phonetic(), _normalize_id_option_word(), test_tier_first_math_word_phonetic_pun_override_and_escalated_grace()

### Community 28 - "extract_presearch_queries"
Cohesion: 0.38
Nodes (4): extract_presearch_queries(), extract_quoted_spans(), should_presearch(), test_multiline_ocr_quote_extraction()

### Community 29 - "extract_completion_parts"
Cohesion: 0.38
Nodes (6): _as_dict(), extract_completion_parts(), _get_field(), _normalize_tool_calls(), model_dump(), test_extract_completion_parts_defensive()

### Community 30 - "run_probe_cheap_smart"
Cohesion: 0.21
Nodes (6): _estimate_card_cost(), fetch_live_model_ids(), load_cheap_smart_cards(), main(), resolve_live_model_id(), run_probe_cheap_smart()

### Community 31 - "tunnel.py"
Cohesion: 0.16
Nodes (6): resolve_profile_key(), ensure_cloudflared(), _next_retry_delay(), _read_log_tail(), run_cloudflare_tunnel(), _start_tunnel_once()

### Community 34 - "os"
Cohesion: 0.15
Nodes (5): build_parser(), parse_cli_args(), resolve_force_ipv4(), resolve_transition_settle_ms(), test_cli_arg_parsing_env_defaults_and_clamping()

### Community 35 - "test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap"
Cohesion: 0.13
Nodes (8): format_calibration_audit_lines(), format_cost_summary_line(), print_benchmark_table(), print_grand_total_scoreboard(), test_benchmark_cost_summary_handles_balances_and_none(), test_benchmark_summary_reports_hedge_counts(), test_grand_total_eco_smart_columns_and_calibration_audit(), test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap()

### Community 36 - "_evaluate_items"
Cohesion: 0.17
Nodes (8): crop_and_encode(), detect_white_card_bounds_py(), _evaluate_items(), _extract_raw_card_and_vision_jpeg(), _render_sunburst_bg(), render_card_zones_overlay(), StructuredCardOCR, test_white_card_cropper_active_and_spectator()

### Community 37 - "Any"
Cohesion: 0.24
Nodes (5): compute_stability_report(), print_stability_report(), run_set_b(), run_smoke_test(), _summarize_dry_run_rows()

### Community 38 - "numpy"
Cohesion: 0.09
Nodes (23): LayoutCalibration, is_answer_reveal_card(), is_answer_reveal_visual(), classify_visual_screen_state(), count_visual_option_rows(), crop_to_active_phone_viewport(), detect_active_phone_viewport(), detect_option_boxes() (+15 more)

### Community 39 - "json"
Cohesion: 0.24
Nodes (4): build_standalone_notebook(), main(), load_live_session_cards(), load_live_session_items()

### Community 40 - "PreSolveResult"
Cohesion: 0.31
Nodes (6): match_presolve_to_options(), MatchResult, PreSolveResult, test_block2_bicubic_upscale_and_token_overlap_presolve_match(), test_match_presolve_to_options_and_guards(), _ps()

### Community 42 - "test_concurrent_phase1_atomic_dedup_and_top_chrome_mask"
Cohesion: 0.22
Nodes (4): test_concurrent_phase1_atomic_dedup_and_top_chrome_mask(), test_fuzzy_presolve_matching_and_concurrent_phase1_dedup(), _slow_presolve(), test_presolve_excludes_q4_eco_hedge_and_phase2_cancels_active()

### Community 44 - "_log_pun_scan"
Cohesion: 0.29
Nodes (4): _extract_positive_phonetic_hits(), _log_pun_scan(), _maybe_apply_phonetic_pun_override(), _phonetic_scan_matches_letter()

### Community 45 - "Async Python Patterns Details"
Cohesion: 0.33
Nodes (6): AsyncDatabaseConnection, Async Python Patterns Details, WebSocketServer, Coroutines and Tasks, Async Python Patterns Skill, asyncio Event Loop

### Community 49 - ".warmup_pool"
Cohesion: 0.13
Nodes (5): _extract_numeric_field(), parse_user_info_balance(), _loop(), _ping(), test_warmup_pool_handles_read_timeout_and_partial_failures()

### Community 50 - "Python Design Patterns Skill"
Cohesion: 0.40
Nodes (5): Python Anti-Patterns Review Checklist, Python Anti-Patterns Checklist Skill, Python Design Patterns Details, Python Design Patterns Skill, KISS, SRP, Composition Over Inheritance

### Community 51 - "Kuis Shopee 12.12 Project"
Cohesion: 0.40
Nodes (5): eco_smart Quiz Profile, Epistemic Confidence Calibration, Kuis Shopee 12.12 Project, pay_to_win Quiz Profile, Python Package Dependencies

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
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 519 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **32 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `QuizSolver` connect `QuizSolver` to `.solve_card_image`, `test_core.py`, `SumoPodClient`, `Any`, `CallProgress`, `solver.py`, `_make_fake_response`, `cli.py`, `prompts.py`, `._solve_eco_smart`, `._solve_tri_ensemble`, `get_profile`, `reset_model_caps`, `config.py`, `create_app`, `benchmark.py`, `test_tier_first_math_word_phonetic_pun_override_and_escalated_grace`, `test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration`, `test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `_evaluate_items`, `Any`, `test_wordplay_seed_prewarm_and_compact_joke_caps`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`, `_InFlightHandle`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`, `.pre_solve_cache_lock`, `test_riddle_lateral_routing_eco_qwen_g35_and_punchline_tiebreak`?**
  _High betweenness centrality (0.092) - this node is a cross-community bridge._
- **Are the 68 inferred relationships involving `QuizSolver` (e.g. with `main()` and `main()`) actually correct?**
  _`QuizSolver` has 68 INFERRED edges - model-reasoned connections that need verification._
- **What connects `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks` to the rest of the system?**
  _54 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `.solve_card_image` be split into smaller, more focused modules?**
  _Cohesion score 0.08668076109936575 - nodes in this community are weakly interconnected._
- **Why does `SumoPodClient` connect `SumoPodClient` to `.solve_card_image`, `QuizSolver`, `Any`, `test_core.py`, `CallProgress`, `solver.py`, `_make_fake_response`, `cli.py`, `prompts.py`, `reset_model_caps`, `config.py`, `create_app`, `test_tier_first_math_word_phonetic_pun_override_and_escalated_grace`, `test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration`, `run_probe_cheap_smart`, `test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle`, `resolve_force_ipv4`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `test_wordplay_seed_prewarm_and_compact_joke_caps`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`, `.warmup_pool`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`, `test_riddle_lateral_routing_eco_qwen_g35_and_punchline_tiebreak`?**
  _High betweenness centrality (0.069) - this node is a cross-community bridge._
- **Are the 78 inferred relationships involving `SumoPodClient` (e.g. with `run_probe_cheap_smart()` and `main()`) actually correct?**
  _`SumoPodClient` has 78 INFERRED edges - model-reasoned connections that need verification._
- **Should `web_search.py` be split into smaller, more focused modules?**
  _Cohesion score 0.07781649245063879 - nodes in this community are weakly interconnected._