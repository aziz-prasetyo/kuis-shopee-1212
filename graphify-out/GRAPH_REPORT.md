# Graph Report - kuis-shopee-1212  (2026-12-08)

## Corpus Check
- 25 files · ~160,648 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 3, .example 1, .ipynb 1)

## Summary
- 1274 nodes · 3184 edges · 80 communities (55 shown, 25 thin omitted)
- Extraction: 82% EXTRACTED · 18% INFERRED · 0% AMBIGUOUS · INFERRED: 575 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `0ee2ec6b`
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
- QuizSolver
- ModelRuntimeState
- get_model_caps
- solve_cipher_deterministically
- reset_model_caps
- test_tri_ensemble_early_lock_2_of_3_cancels_third
- _make_fake_response
- cli.py
- prompts.py
- ._presolve_eco_smart
- CallProgress
- get_profile
- SumoPodClient
- config.py
- ._solve_eco_smart
- benchmark.py
- .warmup_pool
- ._solve_tri_ensemble
- test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration
- run_probe_cheap_smart
- create_app
- ocr_guard.py
- tunnel.py
- classify_card_risk
- test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle
- server.py
- test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap
- _evaluate_items
- benchmark.py
- numpy
- json
- resolve_profile_key
- QuizEventBus
- test_concurrent_phase1_atomic_dedup_and_top_chrome_mask
- test_warmup_pool_handles_read_timeout_and_partial_failures
- _log_pun_scan
- Async Python Patterns Details
- match_presolve_to_options
- _make_status_error
- default_benchmark_dir
- enhance_card_for_vision
- Python Design Patterns Skill
- Kuis Shopee 12.12 Project
- .solve_card_image
- test_explicit_badge_no_shift_upward_retry_and_duplicate_option_gate
- test_phase2_single_flight_dedup_coalesces_concurrent_calls
- test_wikimedia_html_stripping_and_user_agent
- Python Resource Management Details
- Python Testing Patterns Skill
- load_api_key
- Python Type Safety Skill
- Tailwind Design System Details
- Frontend Design Skill
- Python Configuration Management Skill
- Python Error Handling Details
- Python Performance Optimization Details
- test_multi_session_manifest_loading_and_grand_total_scoreboard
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
6. `create_app()` - 43 edges
7. `_make_fake_response()` - 41 edges
8. `get_model_caps()` - 33 edges
9. `CallProgress` - 32 edges
10. `render_synthetic_shopee_screen()` - 32 edges

## Surprising Connections (you probably didn't know these)
- `_with_header_and_chat_noise()` --calls--> `render_synthetic_shopee_screen()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/benchmark.py
- `_as_dict()` --indirect_call--> `model_dump()`  [INFERRED]
  src/quiz_assistant/sumopod_client.py → tests/test_core.py
- `test_parse_quiz_response_variants()` --calls--> `parse_quiz_response()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/sumopod_client.py
- `test_extract_completion_parts_defensive()` --calls--> `extract_completion_parts()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/sumopod_client.py
- `test_isolated_capability_degradation_on_400()` --calls--> `get_model_caps()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/sumopod_client.py

## Import Cycles
- None detected.

## Communities (80 total, 25 thin omitted)

### Community 0 - ".pre_solve_question"
Cohesion: 0.11
Nodes (10): normalize_search_mode(), is_clean_phase1_question_text(), strip_card_boilerplate(), strip_ready_phase_lines(), strip_spectator_banner_text(), normalize_question_for_match(), question_similarity(), token_containment() (+2 more)

### Community 1 - "web_search.py"
Cohesion: 0.08
Nodes (20): _clean_text(), filter_relevant_results(), format_compact_snippets(), format_source_diag(), _is_lyrics_or_music_query(), is_source_ssl_disabled(), _is_ssl_error(), _is_word_or_idiom_query() (+12 more)

### Community 2 - "frame_stability.py"
Cohesion: 0.09
Nodes (8): _build_interior_masks(), grid_diff(), luma_grid_diff(), _mask_has_cells(), MaskedFrameStabilityTracker, min_shifted_grid_diff(), _to_rgb_image(), TwoPhaseCardStateMachine

### Community 4 - "re"
Cohesion: 0.08
Nodes (26): classify_non_quiz_screen(), classify_ocr_text(), _clean_leading_option_artifacts(), _clean_ocr_lines(), detect_card_phase(), _detect_leading_option_badge(), encode_vision_card(), extract_high_contrast_text() (+18 more)

### Community 5 - "Any"
Cohesion: 0.10
Nodes (25): _cancel_pending(), _extract_balanced_json_object(), _extract_numeric_field(), extract_partial_stream_answer(), _flatten_reasoning_text(), _normalize_aliases(), _normalize_alt_letter(), _normalize_idiom_variants() (+17 more)

### Community 6 - "Image"
Cohesion: 0.10
Nodes (11): _clean_foreground_specks(), get_ocr_engine(), is_valid_ocr_crop(), OCRGuardEngine, _run_one(), _pad_white_border(), PersistentTesseract, _safe_ocr_crop() (+3 more)

### Community 7 - "test_core.py"
Cohesion: 0.05
Nodes (27): render_synthetic_shopee_screen(), _build_synthetic_1080x2400_fixture(), _make_blurry_four_pill_card(), _render_answer_reveal_screen(), _render_question_only_screen(), test_black_bar_auto_trim_pillarbox_letterbox_and_ui_hook(), test_blue_selection_vs_answer_key_reveal_and_pill_stillness(), test_detect_card_phase_and_vision_fallback() (+19 more)

### Community 8 - "evaluateQuestionLock"
Cohesion: 0.07
Nodes (34): analyzeCardFrame, applyOverlayBox, detectActivePhoneViewport, detectWhiteCardBounds, _drawZoneBox, enterWaitingNextQuestion, evaluateOptionsRevealLock, evaluateQuestionLock (+26 more)

### Community 9 - "QuizSolver"
Cohesion: 0.06
Nodes (18): analyze_masked_card_frame(), QuizSolver, test_answer_reveal_card_and_waiting_next_question_lifecycle(), test_balance_calculation_and_flask_routes(), test_cli_warmup_banner_no_leakage_and_local_url_auth(), test_expanded_option_dependent_deferral_and_solved_dedup(), _full_create(), test_frontend_persistent_answer_display_and_blue_lock_waiting_state() (+10 more)

### Community 10 - "ModelRuntimeState"
Cohesion: 0.25
Nodes (4): ModelRuntimeState, record_call_start(), record_failover(), record_hedge()

### Community 11 - "get_model_caps"
Cohesion: 0.09
Nodes (13): get_model_spec(), is_default_thinking_model(), build_wordplay_seeds_system_prompt(), _usable(), _default_caps_for_model(), degrade_model_caps_on_400(), get_model_caps(), get_model_state_snapshot() (+5 more)

### Community 12 - "solve_cipher_deterministically"
Cohesion: 0.14
Nodes (11): atbash_transform(), caesar_transform(), CipherResult, decode_a1z26(), decode_morse(), deduce_pair_rule(), extract_acrostic(), _match_decoded_to_options() (+3 more)

### Community 13 - "reset_model_caps"
Cohesion: 0.08
Nodes (10): reset_model_caps(), test_default_thinking_min_max_tokens_and_empty_content_stream_partial_recovery(), test_eco_smart_zero_overhead_and_adaptive_escalate(), test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release(), test_joke_safety_hedge_at_4s_rescue_and_authority_preference(), test_phase2_inflight_grace_1400ms_and_math_fast_handoff(), test_riddle_lateral_routing_eco_qwen_g35_and_punchline_tiebreak(), test_strict_two_profiles_and_invalid_profile_raises() (+2 more)

### Community 14 - "test_tri_ensemble_early_lock_2_of_3_cancels_third"
Cohesion: 0.17
Nodes (8): test_anthropic_and_multi_provider_request_shaping_and_balanced_json(), _side_effect(), test_isolated_capability_degradation_on_400(), _side_effect(), test_tri_ensemble_early_lock_2_of_3_cancels_third(), _side_effect(), test_tri_ensemble_tie_breaker_majority(), _side_effect()

### Community 15 - "_make_fake_response"
Cohesion: 0.12
Nodes (22): _make_fake_response(), test_alt_reason_guaranteed_and_clean_verified_eco_single(), _side_eff(), test_consistent_low_effort_across_turn1_and_turn2(), test_default_json_object_and_prompt_cache_stability(), test_extract_completion_parts_defensive(), test_pay_to_win_text_first_vision_400_fallback_riddle_cap_and_zero_guard(), _force_luna_fallback() (+14 more)

### Community 16 - "cli.py"
Cohesion: 0.12
Nodes (8): build_local_url(), format_warmup_banner(), _is_addr_in_use(), _is_wsl_env(), main(), open_browser_best_effort(), resolve_bind_port(), _sanitize_status_codes()

### Community 17 - "prompts.py"
Cohesion: 0.05
Nodes (23): find_bilingual_phonetic_pun_matches(), find_bilingual_phonetic_pun_scored(), normalize_english_to_id_phonetic(), _normalize_id_option_word(), _append_archetype_addenda(), build_ocr_fallback_user_prompt(), build_presolve_system_prompt(), build_presolve_user_prompt() (+15 more)

### Community 18 - "._presolve_eco_smart"
Cohesion: 0.08
Nodes (12): calibrate_confidence(), _eco_verifier_for_risk(), _has_concrete_work_title(), _preferred_gemini_flash(), _presolve_answers_equivalent(), _PreSolveCacheEntry, _format_two(), _role_prof() (+4 more)

### Community 19 - "CallProgress"
Cohesion: 0.09
Nodes (8): _InFlightHandle, _as_dict(), CallProgress, extract_completion_parts(), _get_field(), _normalize_tool_calls(), model_dump(), test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle()

### Community 20 - "get_profile"
Cohesion: 0.20
Nodes (12): discover_live_sessions(), _evaluate_items(), has_live_benchmark_data(), init_session_manifest(), _list_session_images(), run_dual_benchmark(), run_live_session(), run_live_sessions() (+4 more)

### Community 21 - "SumoPodClient"
Cohesion: 0.07
Nodes (27): SumoPodClient, _make_dummy_jpeg_bytes(), test_cipher_solver_emoji_lyric_translation_joke_pop_culture_and_opt_dep(), test_client_keepalive_heartbeat_and_pool(), test_dashscope_param_mutual_exclusion_starvation_guard_and_joke_hedge_fresh_socket(), test_dynamic_card_snapping_hm_scoping_and_antistall_watchdogs(), test_emergency_rescue_promotes_high_logic_over_low_guess_survivor(), test_force_ipv4_config_and_sumopod_transport_init() (+19 more)

### Community 22 - "config.py"
Cohesion: 0.21
Nodes (3): main(), main(), _pick_free_port()

### Community 23 - "._solve_eco_smart"
Cohesion: 0.13
Nodes (16): _is_gemini_pro_flash(), _apply_joke_caps(), _branch_b_diag(), _drop_pending_partners(), _format_two_votes(), _handle_risky_done(), _maybe_launch_risky_emergency(), _resolve_authority() (+8 more)

### Community 24 - "benchmark.py"
Cohesion: 0.22
Nodes (4): _draw_padlock_icon(), _load_font(), _resolve_sans_font_path(), _wrap_text_px()

### Community 26 - "._solve_tri_ensemble"
Cohesion: 0.16
Nodes (15): _classify_punchline_mechanism(), _finalize_result(), _find_majority(), _format_votes(), _get_pun_auto(), _is_weak_joke_vote(), _launch_slot(), _maybe_launch_arbiter() (+7 more)

### Community 28 - "run_probe_cheap_smart"
Cohesion: 0.24
Nodes (6): _estimate_card_cost(), fetch_live_model_ids(), load_cheap_smart_cards(), main(), resolve_live_model_id(), run_probe_cheap_smart()

### Community 29 - "create_app"
Cohesion: 0.12
Nodes (20): is_night_turbo_window(), create_app(), balance(), cancel_requests(), config_endpoint(), control_spectator(), _emit_route_log(), events_stream() (+12 more)

### Community 30 - "ocr_guard.py"
Cohesion: 0.08
Nodes (11): compute_visual_cache_key(), detect_lang_profile(), _detect_math_word_risk(), detect_tts_lang(), has_tesseract(), _needs_multiline_psm(), _prepare_spectator_ocr_gray(), _preprocess_ocr_strip() (+3 more)

### Community 31 - "tunnel.py"
Cohesion: 0.18
Nodes (5): ensure_cloudflared(), _next_retry_delay(), _read_log_tail(), run_cloudflare_tunnel(), _start_tunnel_once()

### Community 32 - "classify_card_risk"
Cohesion: 0.13
Nodes (10): classify_card_risk(), detect_emoji_visual_puzzle(), detect_riddle_joke(), extract_presearch_queries(), extract_quoted_spans(), is_joke_riddle(), should_presearch(), test_classify_card_risk_and_ocr_question_extraction() (+2 more)

### Community 34 - "server.py"
Cohesion: 0.13
Nodes (4): resolve_force_ipv4(), resolve_option_settle_ms(), resolve_transition_settle_ms(), serve_app()

### Community 35 - "test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap"
Cohesion: 0.13
Nodes (8): format_calibration_audit_lines(), format_cost_summary_line(), print_benchmark_table(), print_grand_total_scoreboard(), test_benchmark_cost_summary_handles_balances_and_none(), test_benchmark_summary_reports_hedge_counts(), test_grand_total_eco_smart_columns_and_calibration_audit(), test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap()

### Community 36 - "_evaluate_items"
Cohesion: 0.20
Nodes (6): crop_and_encode(), detect_white_card_bounds_py(), _extract_raw_card_and_vision_jpeg(), _render_sunburst_bg(), run_smoke_test(), test_white_card_cropper_active_and_spectator()

### Community 37 - "benchmark.py"
Cohesion: 0.16
Nodes (5): compute_stability_report(), print_stability_report(), resolve_live_card_path(), render_card_zones_overlay(), StructuredCardOCR

### Community 38 - "numpy"
Cohesion: 0.09
Nodes (24): LayoutCalibration, classify_visual_screen_state(), count_visual_option_rows(), crop_to_active_phone_viewport(), detect_active_phone_viewport(), detect_option_boxes(), detect_post_quiz_summary_visual(), detect_question_box() (+16 more)

### Community 39 - "json"
Cohesion: 0.24
Nodes (4): build_standalone_notebook(), main(), load_live_session_cards(), load_live_session_items()

### Community 40 - "resolve_profile_key"
Cohesion: 0.22
Nodes (4): build_parser(), parse_cli_args(), resolve_profile_key(), test_cli_arg_parsing_env_defaults_and_clamping()

### Community 42 - "test_concurrent_phase1_atomic_dedup_and_top_chrome_mask"
Cohesion: 0.22
Nodes (4): test_concurrent_phase1_atomic_dedup_and_top_chrome_mask(), test_fuzzy_presolve_matching_and_concurrent_phase1_dedup(), _slow_presolve(), test_presolve_excludes_q4_eco_hedge_and_phase2_cancels_active()

### Community 44 - "_log_pun_scan"
Cohesion: 0.29
Nodes (4): _extract_positive_phonetic_hits(), _log_pun_scan(), _maybe_apply_phonetic_pun_override(), _phonetic_scan_matches_letter()

### Community 45 - "Async Python Patterns Details"
Cohesion: 0.33
Nodes (6): AsyncDatabaseConnection, Async Python Patterns Details, WebSocketServer, Coroutines and Tasks, Async Python Patterns Skill, asyncio Event Loop

### Community 46 - "match_presolve_to_options"
Cohesion: 0.10
Nodes (15): extract_question_number(), _canonical_num_token(), _distinctive_content_tokens(), _extract_norm_forms(), format_options_line(), match_presolve_to_options(), MatchResult, _parse_spelled_number() (+7 more)

### Community 47 - "_make_status_error"
Cohesion: 0.11
Nodes (13): _make_status_error(), test_eco_smart_circuit_breaker_and_cooldown_fallback(), test_eco_smart_solo_hedge_verify_and_risky_dual_routing(), _rsk_v400_complete(), test_eco_smart_zero_err_ocr_fallback_when_all_models_fail(), test_next_gen_model_stack_runtime_fallbacks_and_wordplay_seeds_keys(), _side_fb(), _kw_side() (+5 more)

### Community 48 - "default_benchmark_dir"
Cohesion: 0.33
Nodes (3): default_benchmark_dir(), resolve_session_dir(), is_colab()

### Community 49 - "enhance_card_for_vision"
Cohesion: 0.20
Nodes (6): enhance_card_for_vision(), ensure_vit_resolution(), measure_card_dark_p5(), normalize_vision_jpeg(), _stretch_card_levels_arr(), test_deepseek_vit_resolution_alignment()

### Community 50 - "Python Design Patterns Skill"
Cohesion: 0.40
Nodes (5): Python Anti-Patterns Review Checklist, Python Anti-Patterns Checklist Skill, Python Design Patterns Details, Python Design Patterns Skill, KISS, SRP, Composition Over Inheritance

### Community 51 - "Kuis Shopee 12.12 Project"
Cohesion: 0.40
Nodes (5): eco_smart Quiz Profile, Epistemic Confidence Calibration, Kuis Shopee 12.12 Project, pay_to_win Quiz Profile, Python Package Dependencies

### Community 52 - ".solve_card_image"
Cohesion: 0.12
Nodes (5): extract_ocr_last_resort_answer(), _merge_epistemic_fields(), normalize_question_key(), _resolve_backup_fields(), _resolve_backup_reason()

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
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 548 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **25 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `SumoPodClient` connect `SumoPodClient` to `.pre_solve_question`, `Any`, `test_core.py`, `QuizSolver`, `get_model_caps`, `reset_model_caps`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`, `_make_fake_response`, `cli.py`, `prompts.py`, `CallProgress`, `config.py`, `.warmup_pool`, `test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration`, `run_probe_cheap_smart`, `create_app`, `test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle`, `server.py`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `numpy`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `test_warmup_pool_handles_read_timeout_and_partial_failures`, `match_presolve_to_options`, `_make_status_error`, `.solve_card_image`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`?**
  _High betweenness centrality (0.121) - this node is a cross-community bridge._
- **Are the 86 inferred relationships involving `SumoPodClient` (e.g. with `run_probe_cheap_smart()` and `main()`) actually correct?**
  _`SumoPodClient` has 86 INFERRED edges - model-reasoned connections that need verification._
- **What connects `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks` to the rest of the system?**
  _54 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `.pre_solve_question` be split into smaller, more focused modules?**
  _Cohesion score 0.10846560846560846 - nodes in this community are weakly interconnected._
- **Why does `QuizSolver` connect `QuizSolver` to `.pre_solve_question`, `test_core.py`, `get_model_caps`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`, `_make_fake_response`, `cli.py`, `prompts.py`, `._presolve_eco_smart`, `CallProgress`, `get_profile`, `SumoPodClient`, `config.py`, `._solve_eco_smart`, `._solve_tri_ensemble`, `create_app`, `server.py`, `_evaluate_items`, `benchmark.py`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `match_presolve_to_options`, `_make_status_error`, `.solve_card_image`?**
  _High betweenness centrality (0.094) - this node is a cross-community bridge._
- **Are the 39 inferred relationships involving `QuizSolver` (e.g. with `main()` and `main()`) actually correct?**
  _`QuizSolver` has 39 INFERRED edges - model-reasoned connections that need verification._
- **Should `web_search.py` be split into smaller, more focused modules?**
  _Cohesion score 0.07716701902748414 - nodes in this community are weakly interconnected._