# Graph Report - kuis-shopee-1212  (2026-12-07)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 1153 nodes · 2985 edges · 82 communities (57 shown, 25 thin omitted)
- Extraction: 85% EXTRACTED · 15% INFERRED · 0% AMBIGUOUS · INFERRED: 442 edges (avg confidence: 0.89)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `bf046aae`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- .solve_card_image
- web_search.py
- frame_stability.py
- reset_model_caps
- re
- Any
- Image
- test_core.py
- evaluateQuestionLock
- ocr_guard.py
- sumopod_client.py
- QuizSolver
- Any
- CallProgress
- solver.py
- _make_fake_response
- cli.py
- prompts.py
- ._solve_eco_smart
- ._solve_tri_ensemble
- get_profile
- SumoPodClient
- config.py
- create_app
- render_synthetic_shopee_screen
- numpy
- test_tier_first_math_word_phonetic_pun_override_and_escalated_grace
- test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration
- test_riddle_pun_vs_state_scratchpad_determinism_and_stability
- io
- run_probe_cheap_smart
- tunnel.py
- detect_card_phase
- resolve_force_ipv4
- os
- benchmark.py
- _evaluate_items
- Any
- detect_option_boxes
- json
- PreSolveResult
- get_model_caps
- test_concurrent_phase1_atomic_dedup_and_top_chrome_mask
- _render_answer_reveal_screen
- _log_pun_scan
- Async Python Patterns Details
- parse_user_info_balance
- test_eco_smart_solo_hedge_verify_and_risky_dual_routing
- test_tri_ensemble_early_lock_2_of_3_cancels_third
- test_warmup_pool_handles_read_timeout_and_partial_failures
- Python Design Patterns Skill
- Kuis Shopee 12.12 Project
- _InFlightHandle
- test_fuzzy_containment_cache_tiny_crop_and_phase1_noise_guards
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
- CLAUDE.md Graphify Rules
- quiz-assistant
- initAudio
- resetMainAnswerCardToNeutral
- setAppMode
- syncManualSliders
- syncSettingsSummaryPills
- syncSpectatorControlUI
- updateQuestionCounterBadge

## God Nodes (most connected - your core abstractions)
1. `QuizSolver` - 103 edges
2. `SumoPodClient` - 101 edges
3. `reset_model_caps()` - 58 edges
4. `_make_dummy_jpeg_bytes()` - 56 edges
5. `extract_structured_card_ocr()` - 42 edges
6. `_make_fake_response()` - 38 edges
7. `CallProgress` - 32 edges
8. `render_synthetic_shopee_screen()` - 32 edges
9. `get_model_caps()` - 31 edges
10. `create_app()` - 31 edges

## Surprising Connections (you probably didn't know these)
- `main()` --uses--> `QuizSolver`  [INFERRED]
  scripts/run_benchmark.py → src/quiz_assistant/solver.py
- `main()` --uses--> `QuizSolver`  [INFERRED]
  scripts/run_local.py → src/quiz_assistant/solver.py
- `test_answer_reveal_card_and_waiting_next_question_lifecycle()` --uses--> `QuizSolver`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/solver.py
- `test_balance_calculation_and_flask_routes()` --uses--> `QuizSolver`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/solver.py
- `test_blue_selection_vs_answer_key_reveal_and_pill_stillness()` --uses--> `QuizSolver`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/solver.py

## Import Cycles
- None detected.

## Communities (82 total, 25 thin omitted)

### Community 0 - ".solve_card_image"
Cohesion: 0.07
Nodes (15): normalize_search_mode(), extract_presearch_queries(), extract_quoted_spans(), is_option_dependent_question(), should_presearch(), strip_ready_phase_lines(), strip_spectator_banner_text(), calibrate_confidence() (+7 more)

### Community 1 - "web_search.py"
Cohesion: 0.07
Nodes (20): _clean_text(), filter_relevant_results(), format_compact_snippets(), format_source_diag(), _is_lyrics_or_music_query(), is_source_ssl_disabled(), _is_ssl_error(), _is_word_or_idiom_query() (+12 more)

### Community 2 - "frame_stability.py"
Cohesion: 0.10
Nodes (9): analyze_masked_card_frame(), _build_interior_masks(), grid_diff(), luma_grid_diff(), _mask_has_cells(), MaskedFrameStabilityTracker, min_shifted_grid_diff(), _to_rgb_image() (+1 more)

### Community 3 - "reset_model_caps"
Cohesion: 0.07
Nodes (20): reset_model_caps(), _make_dummy_jpeg_bytes(), test_answer_reveal_card_and_waiting_next_question_lifecycle(), test_blue_selection_vs_answer_key_reveal_and_pill_stillness(), test_eco_smart_zero_overhead_and_adaptive_escalate(), test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release(), test_joke_safety_hedge_at_4s_rescue_and_authority_preference(), test_phase2_inflight_grace_1400ms_and_math_fast_handoff() (+12 more)

### Community 4 - "re"
Cohesion: 0.10
Nodes (19): classify_non_quiz_screen(), classify_ocr_text(), _clean_ocr_lines(), crop_to_active_phone_viewport(), _detect_leading_option_badge(), extract_high_contrast_text(), extract_ocr_options(), extract_ocr_question_and_options() (+11 more)

### Community 5 - "Any"
Cohesion: 0.11
Nodes (22): _cancel_pending(), _extract_balanced_json_object(), extract_partial_stream_answer(), _flatten_reasoning_text(), _normalize_aliases(), _normalize_alt_letter(), _normalize_idiom_variants(), _normalize_phonetic_scan() (+14 more)

### Community 6 - "Image"
Cohesion: 0.10
Nodes (11): _clean_foreground_specks(), is_valid_ocr_crop(), OCRGuardEngine, _run_one(), _pad_white_border(), PersistentTesseract, _safe_ocr_crop(), test_persistent_tesseract_close_is_idempotent() (+3 more)

### Community 7 - "test_core.py"
Cohesion: 0.06
Nodes (10): compute_calibrated_confidence(), test_confidence_calibration(), test_early_return_quorum_cuts_off_slow_ddgs(), test_lyric_quorum_does_not_cutoff_slow_web_ddgs_when_lrclib_empty(), test_lyric_quorum_waits_for_web_source(), test_mode_aware_mask_timer_active_explain_and_spectator(), test_truncation_recovery_lowers_calibrated_confidence(), test_web_search_captures_ddgs_error_diagnostics() (+2 more)

### Community 8 - "evaluateQuestionLock"
Cohesion: 0.07
Nodes (34): analyzeCardFrame, applyOverlayBox, detectActivePhoneViewport, detectWhiteCardBounds, _drawZoneBox, enterWaitingNextQuestion, evaluateOptionsRevealLock, evaluateQuestionLock (+26 more)

### Community 9 - "ocr_guard.py"
Cohesion: 0.08
Nodes (14): classify_card_risk(), compute_visual_cache_key(), detect_lang_profile(), _detect_math_word_risk(), detect_riddle_joke(), detect_tts_lang(), has_tesseract(), is_joke_riddle() (+6 more)

### Community 10 - "sumopod_client.py"
Cohesion: 0.09
Nodes (17): build_riddle_lateral_system_prompt(), build_wordplay_seeds_system_prompt(), _as_dict(), _default_caps_for_model(), degrade_model_caps_on_400(), extract_completion_parts(), _get_field(), get_model_state_snapshot() (+9 more)

### Community 11 - "QuizSolver"
Cohesion: 0.09
Nodes (17): QuizSolver, test_cli_warmup_banner_no_leakage_and_local_url_auth(), test_dynamic_card_snapping_hm_scoping_and_antistall_watchdogs(), test_emergency_rescue_promotes_high_logic_over_low_guess_survivor(), test_expanded_option_dependent_deferral_and_solved_dedup(), _full_create(), test_frontend_persistent_answer_display_and_blue_lock_waiting_state(), test_joke_partner_grace_5800ms_ceiling_and_2800ms_zero_byte_backup() (+9 more)

### Community 12 - "Any"
Cohesion: 0.10
Nodes (9): _eco_verifier_for_risk(), _presolve_answers_equivalent(), _PreSolveCacheEntry, _role_prof(), _usable(), _finalize(), _find_agreement(), _stop_pending() (+1 more)

### Community 13 - "CallProgress"
Cohesion: 0.11
Nodes (3): CallProgress, record_success(), test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle()

### Community 14 - "solver.py"
Cohesion: 0.09
Nodes (13): _canonical_num_token(), _classify_punchline_mechanism(), _distinctive_content_tokens(), _extract_norm_forms(), extract_ocr_last_resort_answer(), format_options_line(), _merge_epistemic_fields(), _parse_spelled_number() (+5 more)

### Community 15 - "_make_fake_response"
Cohesion: 0.12
Nodes (26): _make_fake_response(), _make_status_error(), test_anthropic_and_multi_provider_request_shaping_and_balanced_json(), _side_effect(), test_balance_calculation_and_flask_routes(), test_eco_smart_circuit_breaker_and_cooldown_fallback(), test_eco_smart_zero_err_ocr_fallback_when_all_models_fail(), test_extract_completion_parts_defensive() (+18 more)

### Community 16 - "cli.py"
Cohesion: 0.11
Nodes (8): build_local_url(), format_warmup_banner(), _is_addr_in_use(), _is_wsl_env(), main(), open_browser_best_effort(), resolve_bind_port(), _sanitize_status_codes()

### Community 17 - "prompts.py"
Cohesion: 0.14
Nodes (11): _append_archetype_addenda(), build_ocr_fallback_user_prompt(), build_presolve_system_prompt(), build_presolve_user_prompt(), build_text_quiz_user_prompt(), build_vision_user_prompt(), build_wordplay_seeds_user_prompt(), format_wordplay_seeds_line() (+3 more)

### Community 18 - "._solve_eco_smart"
Cohesion: 0.13
Nodes (14): get_model_spec(), is_default_thinking_model(), _has_concrete_work_title(), _format_two(), _branch_b_diag(), _drop_pending_partners(), _format_two_votes(), _handle_risky_done() (+6 more)

### Community 19 - "._solve_tri_ensemble"
Cohesion: 0.13
Nodes (16): _compute_auto_phonetic_pun(), _consume_done(), _finalize_result(), _find_majority(), _format_votes(), _get_pun_auto(), _launch_slot(), _maybe_launch_arbiter() (+8 more)

### Community 20 - "get_profile"
Cohesion: 0.16
Nodes (12): default_benchmark_dir(), discover_live_sessions(), has_live_benchmark_data(), init_session_manifest(), _list_session_images(), load_live_session_items(), resolve_session_dir(), run_dual_benchmark() (+4 more)

### Community 21 - "SumoPodClient"
Cohesion: 0.13
Nodes (12): SumoPodClient, _loop(), test_client_keepalive_heartbeat_and_pool(), test_consistent_low_effort_across_turn1_and_turn2(), test_g35_cold_socket_wordplay_seeds_and_punchline_strength_tiebreak(), test_search_mode_always_and_off(), test_streaming_chunks_and_partial_zero_err_resolution(), _slow_partial_stream() (+4 more)

### Community 22 - "config.py"
Cohesion: 0.15
Nodes (5): main(), main(), _pick_free_port(), load_api_key(), resolve_profile_key()

### Community 23 - "create_app"
Cohesion: 0.14
Nodes (9): create_app(), balance(), cancel_requests(), control_spectator(), _is_authorized(), solve(), warmup(), _decode_binary_image() (+1 more)

### Community 24 - "render_synthetic_shopee_screen"
Cohesion: 0.11
Nodes (13): _draw_padlock_icon(), _load_font(), render_synthetic_shopee_screen(), _resolve_sans_font_path(), _wrap_text_px(), test_black_bar_auto_trim_pillarbox_letterbox_and_ui_hook(), test_mixed_jpg_png_loading_and_dry_run_crops_dump(), test_spectator_contrast_stretch_and_ocr_chrome_stripping() (+5 more)

### Community 25 - "numpy"
Cohesion: 0.12
Nodes (10): detect_post_quiz_summary_visual(), detect_white_card_bbox(), is_answer_reveal_card(), is_answer_reveal_visual(), measure_card_dark_p5(), _measure_patch_dark_p5(), _needs_multiline_psm(), _prepare_spectator_ocr_gray() (+2 more)

### Community 26 - "test_tier_first_math_word_phonetic_pun_override_and_escalated_grace"
Cohesion: 0.13
Nodes (5): find_bilingual_phonetic_pun_matches(), find_bilingual_phonetic_pun_scored(), normalize_english_to_id_phonetic(), _normalize_id_option_word(), test_tier_first_math_word_phonetic_pun_override_and_escalated_grace()

### Community 28 - "test_riddle_pun_vs_state_scratchpad_determinism_and_stability"
Cohesion: 0.12
Nodes (8): build_system_prompt(), test_default_json_object_and_prompt_cache_stability(), test_proactive_presearch_and_1_turn_vision(), _vision_once(), test_reason_first_schema_and_partial_extraction(), test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap(), test_riddle_pun_vs_state_scratchpad_determinism_and_stability(), _kw_side()

### Community 29 - "io"
Cohesion: 0.15
Nodes (7): detect_active_phone_viewport(), encode_vision_card(), enhance_card_for_vision(), ensure_vit_resolution(), normalize_vision_jpeg(), _stretch_card_levels_arr(), test_deepseek_vit_resolution_alignment()

### Community 30 - "run_probe_cheap_smart"
Cohesion: 0.21
Nodes (6): _estimate_card_cost(), fetch_live_model_ids(), load_cheap_smart_cards(), main(), resolve_live_model_id(), run_probe_cheap_smart()

### Community 31 - "tunnel.py"
Cohesion: 0.21
Nodes (4): _next_retry_delay(), _read_log_tail(), run_cloudflare_tunnel(), _start_tunnel_once()

### Community 32 - "detect_card_phase"
Cohesion: 0.15
Nodes (8): count_visual_option_rows(), detect_card_phase(), is_clean_phase1_question_text(), _is_math_expr_question_text(), _recognize_with_optional_psm(), strip_card_boilerplate(), test_color_agnostic_has_visible_options_spectator_grey_vs_siap_siap(), test_detect_card_phase_blocks_full_card_on_question_only_without_options()

### Community 33 - "resolve_force_ipv4"
Cohesion: 0.22
Nodes (3): resolve_force_ipv4(), build_sumopod_http_transport(), test_force_ipv4_config_and_sumopod_transport_init()

### Community 34 - "os"
Cohesion: 0.17
Nodes (5): build_parser(), parse_cli_args(), resolve_transition_settle_ms(), ensure_cloudflared(), test_cli_arg_parsing_env_defaults_and_clamping()

### Community 35 - "benchmark.py"
Cohesion: 0.19
Nodes (5): format_calibration_audit_lines(), format_cost_summary_line(), print_grand_total_scoreboard(), resolve_live_card_path(), test_benchmark_cost_summary_handles_balances_and_none()

### Community 36 - "_evaluate_items"
Cohesion: 0.19
Nodes (7): crop_and_encode(), detect_white_card_bounds_py(), _evaluate_items(), _extract_raw_card_and_vision_jpeg(), _render_sunburst_bg(), run_smoke_test(), test_white_card_cropper_active_and_spectator()

### Community 37 - "Any"
Cohesion: 0.21
Nodes (7): compute_stability_report(), print_benchmark_table(), print_stability_report(), run_set_b(), _summarize_dry_run_rows(), test_benchmark_summary_reports_hedge_counts(), test_grand_total_eco_smart_columns_and_calibration_audit()

### Community 38 - "detect_option_boxes"
Cohesion: 0.17
Nodes (8): detect_option_boxes(), detect_question_box(), _project_option_slots_from_highlight(), _select_four_consistent_boxes(), test_bottom_anchored_option_boxes_stable_during_selection(), test_mask_timer_bottom_strictly_above_question_first_ink(), test_options_top_bounds_active_spectator_and_mask_penonton_clearance(), test_timer_ring_and_blue_bar_enclosed_in_mask_timer()

### Community 39 - "json"
Cohesion: 0.29
Nodes (3): build_standalone_notebook(), main(), load_live_session_cards()

### Community 40 - "PreSolveResult"
Cohesion: 0.27
Nodes (7): match_presolve_to_options(), MatchResult, PreSolveResult, test_block2_bicubic_upscale_and_token_overlap_presolve_match(), test_match_presolve_to_options_and_guards(), _ps(), test_numeric_unit_presolve_match_km_disambiguation()

### Community 41 - "get_model_caps"
Cohesion: 0.29
Nodes (7): get_model_caps(), test_dashscope_param_mutual_exclusion_starvation_guard_and_joke_hedge_fresh_socket(), test_default_thinking_min_max_tokens_and_empty_content_stream_partial_recovery(), test_epistemic_calibrate_confidence_and_temperature_400_degrade(), test_g35_thinking_budget_and_joke_max_tokens_floor(), test_strict_two_profiles_and_invalid_profile_raises(), test_vision_calls_enforce_max_tokens_floor_and_capped_thinking()

### Community 42 - "test_concurrent_phase1_atomic_dedup_and_top_chrome_mask"
Cohesion: 0.22
Nodes (4): test_concurrent_phase1_atomic_dedup_and_top_chrome_mask(), test_fuzzy_presolve_matching_and_concurrent_phase1_dedup(), _slow_presolve(), test_presolve_excludes_q4_eco_hedge_and_phase2_cancels_active()

### Community 43 - "_render_answer_reveal_screen"
Cohesion: 0.25
Nodes (4): _make_blurry_four_pill_card(), _render_answer_reveal_screen(), _render_question_only_screen(), test_detect_card_phase_and_vision_fallback()

### Community 44 - "_log_pun_scan"
Cohesion: 0.29
Nodes (4): _extract_positive_phonetic_hits(), _log_pun_scan(), _maybe_apply_phonetic_pun_override(), _phonetic_scan_matches_letter()

### Community 45 - "Async Python Patterns Details"
Cohesion: 0.33
Nodes (6): AsyncDatabaseConnection, Async Python Patterns Details, WebSocketServer, Coroutines and Tasks, Async Python Patterns Skill, asyncio Event Loop

### Community 46 - "parse_user_info_balance"
Cohesion: 0.33
Nodes (3): _extract_numeric_field(), parse_user_info_balance(), _ping()

### Community 50 - "Python Design Patterns Skill"
Cohesion: 0.40
Nodes (5): Python Anti-Patterns Review Checklist, Python Anti-Patterns Checklist Skill, Python Design Patterns Details, Python Design Patterns Skill, KISS, SRP, Composition Over Inheritance

### Community 51 - "Kuis Shopee 12.12 Project"
Cohesion: 0.40
Nodes (5): eco_smart Quiz Profile, Epistemic Confidence Calibration, Kuis Shopee 12.12 Project, pay_to_win Quiz Profile, Python Package Dependencies

### Community 53 - "test_fuzzy_containment_cache_tiny_crop_and_phase1_noise_guards"
Cohesion: 0.40
Nodes (5): test_fuzzy_containment_cache_tiny_crop_and_phase1_noise_guards(), _fake_create(), test_two_phase_end_to_end_both_profiles(), _fake_create(), _flask_create()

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
- **55 isolated node(s):** `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks`, `asyncio Event Loop`, `Python Anti-Patterns Review Checklist` (+50 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 506 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **25 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `QuizSolver` connect `QuizSolver` to `.solve_card_image`, `reset_model_caps`, `Any`, `CallProgress`, `solver.py`, `_make_fake_response`, `cli.py`, `._solve_eco_smart`, `._solve_tri_ensemble`, `get_profile`, `SumoPodClient`, `config.py`, `create_app`, `test_tier_first_math_word_phonetic_pun_override_and_escalated_grace`, `test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration`, `test_riddle_pun_vs_state_scratchpad_determinism_and_stability`, `benchmark.py`, `_evaluate_items`, `Any`, `get_model_caps`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`, `_InFlightHandle`, `test_fuzzy_containment_cache_tiny_crop_and_phase1_noise_guards`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`, `.pre_solve_cache_lock`?**
  _High betweenness centrality (0.122) - this node is a cross-community bridge._
- **Are the 68 inferred relationships involving `QuizSolver` (e.g. with `main()` and `main()`) actually correct?**
  _`QuizSolver` has 68 INFERRED edges - model-reasoned connections that need verification._
- **What connects `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks` to the rest of the system?**
  _55 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `.solve_card_image` be split into smaller, more focused modules?**
  _Cohesion score 0.07102040816326531 - nodes in this community are weakly interconnected._
- **Why does `SumoPodClient` connect `SumoPodClient` to `.solve_card_image`, `reset_model_caps`, `test_core.py`, `sumopod_client.py`, `QuizSolver`, `CallProgress`, `solver.py`, `_make_fake_response`, `cli.py`, `config.py`, `create_app`, `test_tier_first_math_word_phonetic_pun_override_and_escalated_grace`, `test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration`, `test_riddle_pun_vs_state_scratchpad_determinism_and_stability`, `run_probe_cheap_smart`, `resolve_force_ipv4`, `get_model_caps`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `parse_user_info_balance`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`, `test_warmup_pool_handles_read_timeout_and_partial_failures`, `test_fuzzy_containment_cache_tiny_crop_and_phase1_noise_guards`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`?**
  _High betweenness centrality (0.077) - this node is a cross-community bridge._
- **Are the 77 inferred relationships involving `SumoPodClient` (e.g. with `run_probe_cheap_smart()` and `main()`) actually correct?**
  _`SumoPodClient` has 77 INFERRED edges - model-reasoned connections that need verification._
- **Should `web_search.py` be split into smaller, more focused modules?**
  _Cohesion score 0.07399577167019028 - nodes in this community are weakly interconnected._