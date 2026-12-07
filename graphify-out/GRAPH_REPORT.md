# Graph Report - kuis-shopee-1212  (2026-12-08)

## Corpus Check
- 25 files · ~160,107 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 3, .example 1, .ipynb 1)

## Summary
- 1272 nodes · 3179 edges · 81 communities (53 shown, 28 thin omitted)
- Extraction: 82% EXTRACTED · 18% INFERRED · 0% AMBIGUOUS · INFERRED: 575 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `ecbe73a6`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- .pre_solve_question
- web_search.py
- frame_stability.py
- test_truncation_recovery_lowers_calibrated_confidence
- re
- Any
- Image
- test_core.py
- evaluateQuestionLock
- extract_structured_card_ocr
- ModelRuntimeState
- .complete_quiz
- solve_cipher_deterministically
- SumoPodClient
- get_model_caps
- _make_fake_response
- cli.py
- prompts.py
- ._presolve_eco_smart
- ._solve_eco_smart
- get_profile
- reset_model_caps
- config.py
- server.py
- benchmark.py
- .warmup_pool
- test_tier_first_math_word_phonetic_pun_override_and_escalated_grace
- test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration
- run_probe_cheap_smart
- create_app
- ocr_guard.py
- tunnel.py
- test_tri_ensemble_early_lock_2_of_3_cancels_third
- test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle
- config.py
- test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap
- _evaluate_items
- Any
- numpy
- json
- numpy
- QuizEventBus
- test_concurrent_phase1_atomic_dedup_and_top_chrome_mask
- test_warmup_pool_handles_read_timeout_and_partial_failures
- solver.py
- Async Python Patterns Details
- match_presolve_to_options
- test_eco_smart_solo_hedge_verify_and_risky_dual_routing
- detect_option_boxes
- enhance_card_for_vision
- Python Design Patterns Skill
- Kuis Shopee 12.12 Project
- .solve_card_image
- parse_user_info_balance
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
- question_has_embedded_graphic
- test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release
- Explicit Public APIs with __all__
- Flask Application Factory & Blueprints
- Python Code Style & Documentation Skill
- Smart OCR Skill (PaddleOCR)
- quiz-assistant
- initAudio
- resetMainAnswerCardToNeutral
- setAppMode
- syncManualSliders
- syncSettingsSummaryPills
- syncSpectatorControlUI
- updateQuestionCounterBadge
- is_answer_reveal_card

## God Nodes (most connected - your core abstractions)
1. `SumoPodClient` - 113 edges
2. `QuizSolver` - 79 edges
3. `reset_model_caps()` - 66 edges
4. `_make_dummy_jpeg_bytes()` - 61 edges
5. `extract_structured_card_ocr()` - 43 edges
6. `create_app()` - 42 edges
7. `_make_fake_response()` - 41 edges
8. `get_model_caps()` - 33 edges
9. `CallProgress` - 32 edges
10. `render_synthetic_shopee_screen()` - 32 edges

## Surprising Connections (you probably didn't know these)
- `test_classify_card_risk_excludes_objective_superlatives_and_flags_riddles()` --calls--> `classify_card_risk()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py
- `_spy_batch()` --calls--> `_safe_ocr_crop()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py
- `test_detect_card_phase_blocks_full_card_on_question_only_without_options()` --calls--> `detect_card_phase()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py
- `_as_dict()` --indirect_call--> `model_dump()`  [INFERRED]
  src/quiz_assistant/sumopod_client.py → tests/test_core.py
- `test_parse_quiz_response_variants()` --calls--> `parse_quiz_response()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/sumopod_client.py

## Import Cycles
- None detected.

## Communities (81 total, 28 thin omitted)

### Community 0 - ".pre_solve_question"
Cohesion: 0.14
Nodes (4): normalize_question_for_match(), normalize_question_key(), question_similarity(), token_containment()

### Community 1 - "web_search.py"
Cohesion: 0.07
Nodes (20): _clean_text(), filter_relevant_results(), format_compact_snippets(), format_source_diag(), _is_lyrics_or_music_query(), is_source_ssl_disabled(), _is_ssl_error(), _is_word_or_idiom_query() (+12 more)

### Community 2 - "frame_stability.py"
Cohesion: 0.12
Nodes (5): analyze_masked_card_frame(), MaskedFrameStabilityTracker, _to_rgb_image(), TwoPhaseCardStateMachine, test_frontend_persistent_answer_display_and_blue_lock_waiting_state()

### Community 3 - "test_truncation_recovery_lowers_calibrated_confidence"
Cohesion: 0.50
Nodes (3): compute_calibrated_confidence(), test_confidence_calibration(), test_truncation_recovery_lowers_calibrated_confidence()

### Community 4 - "re"
Cohesion: 0.09
Nodes (23): classify_card_risk(), classify_non_quiz_screen(), _clean_ocr_lines(), detect_card_phase(), detect_emoji_visual_puzzle(), _detect_math_word_risk(), detect_riddle_joke(), extract_ocr_options() (+15 more)

### Community 5 - "Any"
Cohesion: 0.11
Nodes (21): _extract_balanced_json_object(), extract_partial_stream_answer(), _flatten_reasoning_text(), _normalize_aliases(), _normalize_alt_letter(), _normalize_idiom_variants(), _normalize_phonetic_scan(), _normalize_punchline_strength() (+13 more)

### Community 6 - "Image"
Cohesion: 0.12
Nodes (8): _clean_foreground_specks(), is_valid_ocr_crop(), OCRGuardEngine, _run_one(), _pad_white_border(), PersistentTesseract, _safe_ocr_crop(), test_safe_ocr_crop_rejects_tiny_strips_and_pads_white_border()

### Community 7 - "test_core.py"
Cohesion: 0.04
Nodes (35): render_synthetic_shopee_screen(), _build_synthetic_1080x2400_fixture(), _make_blurry_four_pill_card(), _render_answer_reveal_screen(), _render_question_only_screen(), test_answer_reveal_card_and_waiting_next_question_lifecycle(), test_black_bar_auto_trim_pillarbox_letterbox_and_ui_hook(), test_blue_selection_vs_answer_key_reveal_and_pill_stillness() (+27 more)

### Community 8 - "evaluateQuestionLock"
Cohesion: 0.07
Nodes (34): analyzeCardFrame, applyOverlayBox, detectActivePhoneViewport, detectWhiteCardBounds, _drawZoneBox, enterWaitingNextQuestion, evaluateOptionsRevealLock, evaluateQuestionLock (+26 more)

### Community 9 - "extract_structured_card_ocr"
Cohesion: 0.14
Nodes (11): encode_vision_card(), extract_high_contrast_text(), extract_structured_card_ocr(), get_ocr_engine(), measure_card_dark_p5(), _prepare_ocr_grayscale(), _recognize_with_optional_psm(), run_local_ocr_guard() (+3 more)

### Community 10 - "ModelRuntimeState"
Cohesion: 0.11
Nodes (14): is_default_thinking_model(), _as_dict(), _default_caps_for_model(), extract_completion_parts(), _get_field(), get_model_state_snapshot(), ModelCapabilities, ModelRuntimeState (+6 more)

### Community 11 - ".complete_quiz"
Cohesion: 0.17
Nodes (5): build_wordplay_seeds_system_prompt(), degrade_model_caps_on_400(), extract_status_code(), _parse_web_search_query(), record_success()

### Community 12 - "solve_cipher_deterministically"
Cohesion: 0.14
Nodes (11): atbash_transform(), caesar_transform(), CipherResult, decode_a1z26(), decode_morse(), deduce_pair_rule(), extract_acrostic(), _match_decoded_to_options() (+3 more)

### Community 13 - "SumoPodClient"
Cohesion: 0.07
Nodes (16): SumoPodClient, test_cli_warmup_banner_no_leakage_and_local_url_auth(), test_client_keepalive_heartbeat_and_pool(), test_dynamic_card_snapping_hm_scoping_and_antistall_watchdogs(), test_emergency_rescue_promotes_high_logic_over_low_guess_survivor(), test_force_ipv4_config_and_sumopod_transport_init(), test_g35_cold_socket_wordplay_seeds_and_punchline_strength_tiebreak(), test_joke_partner_grace_5800ms_ceiling_and_2800ms_zero_byte_backup() (+8 more)

### Community 14 - "get_model_caps"
Cohesion: 0.14
Nodes (13): get_model_caps(), test_anthropic_and_multi_provider_request_shaping_and_balanced_json(), _side_effect(), test_dashscope_param_mutual_exclusion_starvation_guard_and_joke_hedge_fresh_socket(), test_default_thinking_min_max_tokens_and_empty_content_stream_partial_recovery(), test_epistemic_calibrate_confidence_and_temperature_400_degrade(), test_g35_thinking_budget_and_joke_max_tokens_floor(), test_isolated_capability_degradation_on_400() (+5 more)

### Community 15 - "_make_fake_response"
Cohesion: 0.10
Nodes (30): _make_fake_response(), _make_status_error(), test_alt_reason_guaranteed_and_clean_verified_eco_single(), _side_eff(), test_balance_calculation_and_flask_routes(), test_eco_smart_circuit_breaker_and_cooldown_fallback(), test_eco_smart_zero_err_ocr_fallback_when_all_models_fail(), test_extract_completion_parts_defensive() (+22 more)

### Community 16 - "cli.py"
Cohesion: 0.12
Nodes (8): build_local_url(), format_warmup_banner(), _is_addr_in_use(), _is_wsl_env(), main(), open_browser_best_effort(), resolve_bind_port(), _sanitize_status_codes()

### Community 17 - "prompts.py"
Cohesion: 0.09
Nodes (17): _append_archetype_addenda(), build_ocr_fallback_user_prompt(), build_presolve_system_prompt(), build_presolve_user_prompt(), build_riddle_lateral_system_prompt(), build_system_prompt(), build_text_quiz_user_prompt(), build_vision_user_prompt() (+9 more)

### Community 18 - "._presolve_eco_smart"
Cohesion: 0.09
Nodes (10): calibrate_confidence(), _has_concrete_work_title(), _PreSolveCacheEntry, _format_two(), _role_prof(), _usable(), _finalize(), _stop_pending() (+2 more)

### Community 19 - "._solve_eco_smart"
Cohesion: 0.05
Nodes (32): get_model_spec(), _InFlightHandle, _is_gemini_pro_flash(), _apply_joke_caps(), _branch_b_diag(), _drop_pending_partners(), _format_two_votes(), _handle_risky_done() (+24 more)

### Community 20 - "get_profile"
Cohesion: 0.17
Nodes (11): default_benchmark_dir(), discover_live_sessions(), has_live_benchmark_data(), init_session_manifest(), _list_session_images(), resolve_session_dir(), run_dual_benchmark(), run_live_session() (+3 more)

### Community 21 - "reset_model_caps"
Cohesion: 0.06
Nodes (29): reset_model_caps(), _make_dummy_jpeg_bytes(), test_cipher_solver_emoji_lyric_translation_joke_pop_culture_and_opt_dep(), test_consistent_low_effort_across_turn1_and_turn2(), test_default_json_object_and_prompt_cache_stability(), test_eco_smart_zero_overhead_and_adaptive_escalate(), test_joke_arbitration_blocks_low_guess_plus_fast_backup_over_g35(), test_joke_safety_hedge_at_4s_rescue_and_authority_preference() (+21 more)

### Community 22 - "config.py"
Cohesion: 0.20
Nodes (4): main(), main(), _pick_free_port(), load_api_key()

### Community 24 - "benchmark.py"
Cohesion: 0.16
Nodes (5): _draw_padlock_icon(), _load_font(), resolve_live_card_path(), _resolve_sans_font_path(), _wrap_text_px()

### Community 26 - "test_tier_first_math_word_phonetic_pun_override_and_escalated_grace"
Cohesion: 0.13
Nodes (5): find_bilingual_phonetic_pun_matches(), find_bilingual_phonetic_pun_scored(), normalize_english_to_id_phonetic(), _normalize_id_option_word(), test_tier_first_math_word_phonetic_pun_override_and_escalated_grace()

### Community 28 - "run_probe_cheap_smart"
Cohesion: 0.23
Nodes (6): _estimate_card_cost(), fetch_live_model_ids(), load_cheap_smart_cards(), main(), resolve_live_model_id(), run_probe_cheap_smart()

### Community 29 - "create_app"
Cohesion: 0.15
Nodes (20): is_night_turbo_window(), create_app(), balance(), cancel_requests(), config_endpoint(), control_spectator(), _emit_route_log(), events_stream() (+12 more)

### Community 30 - "ocr_guard.py"
Cohesion: 0.08
Nodes (11): classify_ocr_text(), _clean_leading_option_artifacts(), compute_visual_cache_key(), _detect_leading_option_badge(), is_joke_riddle(), _prepare_spectator_ocr_gray(), _preprocess_ocr_strip(), _strip_repeated_option_badge() (+3 more)

### Community 31 - "tunnel.py"
Cohesion: 0.18
Nodes (5): ensure_cloudflared(), _next_retry_delay(), _read_log_tail(), run_cloudflare_tunnel(), _start_tunnel_once()

### Community 34 - "config.py"
Cohesion: 0.14
Nodes (6): build_parser(), parse_cli_args(), resolve_force_ipv4(), resolve_profile_key(), resolve_transition_settle_ms(), test_cli_arg_parsing_env_defaults_and_clamping()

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
Cohesion: 0.11
Nodes (19): LayoutCalibration, classify_visual_screen_state(), count_visual_option_rows(), crop_to_active_phone_viewport(), detect_active_phone_viewport(), detect_post_quiz_summary_visual(), detect_question_box(), detect_spectator_lock_pill() (+11 more)

### Community 39 - "json"
Cohesion: 0.24
Nodes (4): build_standalone_notebook(), main(), load_live_session_cards(), load_live_session_items()

### Community 40 - "numpy"
Cohesion: 0.20
Nodes (6): _build_interior_masks(), grid_diff(), luma_grid_diff(), _mask_has_cells(), min_shifted_grid_diff(), _needs_multiline_psm()

### Community 42 - "test_concurrent_phase1_atomic_dedup_and_top_chrome_mask"
Cohesion: 0.22
Nodes (4): test_concurrent_phase1_atomic_dedup_and_top_chrome_mask(), test_fuzzy_presolve_matching_and_concurrent_phase1_dedup(), _slow_presolve(), test_presolve_excludes_q4_eco_hedge_and_phase2_cancels_active()

### Community 44 - "solver.py"
Cohesion: 0.08
Nodes (18): normalize_search_mode(), extract_question_number(), has_tesseract(), has_valid_four_options(), _classify_punchline_mechanism(), _compute_auto_phonetic_pun(), _eco_verifier_for_risk(), extract_ocr_last_resort_answer() (+10 more)

### Community 45 - "Async Python Patterns Details"
Cohesion: 0.33
Nodes (6): AsyncDatabaseConnection, Async Python Patterns Details, WebSocketServer, Coroutines and Tasks, Async Python Patterns Skill, asyncio Event Loop

### Community 46 - "match_presolve_to_options"
Cohesion: 0.10
Nodes (15): _canonical_num_token(), _distinctive_content_tokens(), _extract_norm_forms(), match_presolve_to_options(), MatchResult, _parse_spelled_number(), _presolve_answers_equivalent(), PreSolveResult (+7 more)

### Community 48 - "detect_option_boxes"
Cohesion: 0.18
Nodes (6): detect_option_boxes(), _measure_patch_dark_p5(), _project_option_slots_from_highlight(), _select_four_consistent_boxes(), test_bottom_anchored_option_boxes_stable_during_selection(), test_options_top_bounds_active_spectator_and_mask_penonton_clearance()

### Community 49 - "enhance_card_for_vision"
Cohesion: 0.25
Nodes (5): enhance_card_for_vision(), ensure_vit_resolution(), normalize_vision_jpeg(), _stretch_card_levels_arr(), test_deepseek_vit_resolution_alignment()

### Community 50 - "Python Design Patterns Skill"
Cohesion: 0.40
Nodes (5): Python Anti-Patterns Review Checklist, Python Anti-Patterns Checklist Skill, Python Design Patterns Details, Python Design Patterns Skill, KISS, SRP, Composition Over Inheritance

### Community 51 - "Kuis Shopee 12.12 Project"
Cohesion: 0.40
Nodes (5): eco_smart Quiz Profile, Epistemic Confidence Calibration, Kuis Shopee 12.12 Project, pay_to_win Quiz Profile, Python Package Dependencies

### Community 52 - ".solve_card_image"
Cohesion: 0.09
Nodes (5): detect_lang_profile(), detect_tts_lang(), should_presearch(), QuizSolver, _resolve_backup_fields()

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
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 547 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **28 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `SumoPodClient` connect `SumoPodClient` to `frame_stability.py`, `test_truncation_recovery_lowers_calibrated_confidence`, `Any`, `test_core.py`, `ModelRuntimeState`, `.complete_quiz`, `get_model_caps`, `_make_fake_response`, `cli.py`, `prompts.py`, `._solve_eco_smart`, `reset_model_caps`, `config.py`, `server.py`, `.warmup_pool`, `test_tier_first_math_word_phonetic_pun_override_and_escalated_grace`, `test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration`, `run_probe_cheap_smart`, `create_app`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`, `test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `numpy`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `test_warmup_pool_handles_read_timeout_and_partial_failures`, `solver.py`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `.solve_card_image`, `parse_user_info_balance`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`, `test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release`?**
  _High betweenness centrality (0.097) - this node is a cross-community bridge._
- **Are the 86 inferred relationships involving `SumoPodClient` (e.g. with `run_probe_cheap_smart()` and `main()`) actually correct?**
  _`SumoPodClient` has 86 INFERRED edges - model-reasoned connections that need verification._
- **What connects `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks` to the rest of the system?**
  _54 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `.pre_solve_question` be split into smaller, more focused modules?**
  _Cohesion score 0.1437908496732026 - nodes in this community are weakly interconnected._
- **Why does `QuizSolver` connect `.solve_card_image` to `.pre_solve_question`, `frame_stability.py`, `re`, `test_core.py`, `SumoPodClient`, `get_model_caps`, `_make_fake_response`, `cli.py`, `prompts.py`, `._presolve_eco_smart`, `._solve_eco_smart`, `get_profile`, `reset_model_caps`, `config.py`, `server.py`, `benchmark.py`, `create_app`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`, `_evaluate_items`, `Any`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `solver.py`?**
  _High betweenness centrality (0.091) - this node is a cross-community bridge._
- **Are the 39 inferred relationships involving `QuizSolver` (e.g. with `main()` and `main()`) actually correct?**
  _`QuizSolver` has 39 INFERRED edges - model-reasoned connections that need verification._
- **Should `web_search.py` be split into smaller, more focused modules?**
  _Cohesion score 0.07399577167019028 - nodes in this community are weakly interconnected._