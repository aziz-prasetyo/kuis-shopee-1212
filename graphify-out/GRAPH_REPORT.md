# Graph Report - kuis-shopee-1212  (2026-12-08)

## Corpus Check
- 27 files · ~166,501 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 3, .example 1, .ipynb 1)

## Summary
- 1320 nodes · 3476 edges · 81 communities (54 shown, 27 thin omitted)
- Extraction: 82% EXTRACTED · 18% INFERRED · 0% AMBIGUOUS · INFERRED: 642 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `ae422819`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- print_benchmark_table
- web_search.py
- frame_stability.py
- test_tier_first_math_word_phonetic_pun_override_and_escalated_grace
- re
- Any
- Image
- test_core.py
- evaluateQuestionLock
- reset_model_caps
- sumopod_client.py
- run_probe_cheap_smart
- solve_cipher_deterministically
- math_solver.py
- SumoPodClient
- _make_fake_response
- cli.py
- prompts.py
- get_model_spec
- build_sumopod_http_transport
- benchmark.py
- QuizSolver
- CallProgress
- ._solve_eco_smart
- benchmark.py
- test_riddle_pun_vs_state_scratchpad_determinism_and_stability
- ._solve_tri_ensemble
- test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration
- crop_and_encode
- create_app
- .complete_presolve
- tunnel.py
- scan_phonetic_puns
- test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle
- config.py
- _log_pun_scan
- question_has_embedded_graphic
- Any
- numpy
- argparse
- test_phase2_single_flight_dedup_coalesces_concurrent_calls
- QuizEventBus
- test_concurrent_phase1_atomic_dedup_and_top_chrome_mask
- test_warmup_pool_handles_read_timeout_and_partial_failures
- test_eco_smart_zero_overhead_and_adaptive_escalate
- Async Python Patterns Details
- PreSolveResult
- test_eco_smart_solo_hedge_verify_and_risky_dual_routing
- extract_structured_card_ocr
- Python Design Patterns Skill
- Kuis Shopee 12.12 Project
- .solve_card_image
- ocr_guard.py
- test_riddle_joke_deferral_prompt_and_both_profile_escalation
- test_wikimedia_html_stripping_and_user_agent
- Python Resource Management Details
- Python Testing Patterns Skill
- extract_presearch_queries
- Python Type Safety Skill
- Tailwind Design System Details
- Frontend Design Skill
- Python Configuration Management Skill
- Python Error Handling Details
- Python Performance Optimization Details
- Explicit Public APIs with __all__
- Flask Application Factory & Blueprints
- Python Code Style & Documentation Skill
- Smart OCR Skill (PaddleOCR)
- test_explicit_badge_no_shift_upward_retry_and_duplicate_option_gate
- quiz-assistant
- initAudio
- resetMainAnswerCardToNeutral
- setAppMode
- syncManualSliders
- syncSettingsSummaryPills
- syncSpectatorControlUI
- updateQuestionCounterBadge
- test_multi_session_manifest_loading_and_grand_total_scoreboard
- test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release

## God Nodes (most connected - your core abstractions)
1. `QuizSolver` - 122 edges
2. `SumoPodClient` - 115 edges
3. `reset_model_caps()` - 67 edges
4. `_make_dummy_jpeg_bytes()` - 62 edges
5. `create_app()` - 43 edges
6. `extract_structured_card_ocr()` - 43 edges
7. `_make_fake_response()` - 42 edges
8. `get_model_caps()` - 35 edges
9. `CallProgress` - 32 edges
10. `render_synthetic_shopee_screen()` - 32 edges

## Surprising Connections (you probably didn't know these)
- `_as_dict()` --indirect_call--> `model_dump()`  [INFERRED]
  src/quiz_assistant/sumopod_client.py → tests/test_core.py
- `test_overhaul_pun_math_rescue_morse_and_1stage_settle()` --calls--> `normalize_en_to_id_phonetic()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/pun_matcher.py
- `test_overhaul_pun_math_rescue_morse_and_1stage_settle()` --calls--> `scan_phonetic_puns()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/pun_matcher.py
- `test_numeric_unit_presolve_match_km_disambiguation()` --uses--> `PreSolveResult`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/solver.py
- `test_presolve_cache_survives_cancel_other_and_matches_with_spectator_banner()` --uses--> `PreSolveResult`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/solver.py

## Import Cycles
- None detected.

## Communities (81 total, 27 thin omitted)

### Community 0 - "print_benchmark_table"
Cohesion: 0.33
Nodes (4): format_calibration_audit_lines(), format_cost_summary_line(), print_grand_total_scoreboard(), test_benchmark_cost_summary_handles_balances_and_none()

### Community 1 - "web_search.py"
Cohesion: 0.08
Nodes (19): _clean_text(), filter_relevant_results(), format_compact_snippets(), _is_lyrics_or_music_query(), is_source_ssl_disabled(), _is_ssl_error(), _is_word_or_idiom_query(), _rank_and_dedup() (+11 more)

### Community 2 - "frame_stability.py"
Cohesion: 0.09
Nodes (9): analyze_masked_card_frame(), _build_interior_masks(), grid_diff(), luma_grid_diff(), _mask_has_cells(), MaskedFrameStabilityTracker, min_shifted_grid_diff(), _to_rgb_image() (+1 more)

### Community 3 - "test_tier_first_math_word_phonetic_pun_override_and_escalated_grace"
Cohesion: 0.13
Nodes (5): find_bilingual_phonetic_pun_matches(), find_bilingual_phonetic_pun_scored(), normalize_english_to_id_phonetic(), _normalize_id_option_word(), test_tier_first_math_word_phonetic_pun_override_and_escalated_grace()

### Community 4 - "re"
Cohesion: 0.09
Nodes (22): classify_card_risk(), classify_non_quiz_screen(), _clean_leading_option_artifacts(), detect_card_phase(), detect_emoji_visual_puzzle(), _detect_math_word_risk(), extract_ocr_options(), extract_ocr_question_and_options() (+14 more)

### Community 5 - "Any"
Cohesion: 0.10
Nodes (19): _extract_balanced_json_object(), _flatten_reasoning_text(), _normalize_aliases(), _normalize_alt_letter(), _normalize_idiom_variants(), _normalize_phonetic_scan(), _normalize_punchline_strength(), _normalize_punchline_type() (+11 more)

### Community 6 - "Image"
Cohesion: 0.08
Nodes (15): _clean_foreground_specks(), get_ocr_engine(), has_tesseract(), is_answer_reveal_card(), is_valid_ocr_crop(), _needs_multiline_psm(), OCRGuardEngine, _run_one() (+7 more)

### Community 7 - "test_core.py"
Cohesion: 0.04
Nodes (32): render_synthetic_shopee_screen(), _build_synthetic_1080x2400_fixture(), _make_blurry_four_pill_card(), _render_answer_reveal_screen(), _render_question_only_screen(), test_answer_reveal_card_and_waiting_next_question_lifecycle(), test_black_bar_auto_trim_pillarbox_letterbox_and_ui_hook(), test_blue_selection_vs_answer_key_reveal_and_pill_stillness() (+24 more)

### Community 8 - "evaluateQuestionLock"
Cohesion: 0.07
Nodes (34): analyzeCardFrame, applyOverlayBox, detectActivePhoneViewport, detectWhiteCardBounds, _drawZoneBox, enterWaitingNextQuestion, evaluateOptionsRevealLock, evaluateQuestionLock (+26 more)

### Community 9 - "reset_model_caps"
Cohesion: 0.09
Nodes (27): reset_model_caps(), _make_dummy_jpeg_bytes(), test_anthropic_and_multi_provider_request_shaping_and_balanced_json(), test_cipher_solver_emoji_lyric_translation_joke_pop_culture_and_opt_dep(), test_consistent_low_effort_across_turn1_and_turn2(), test_default_json_object_and_prompt_cache_stability(), test_footer_alignment_universal_stall_breaker_text_fallback_stopwords_and_autolock(), test_g35_cold_socket_wordplay_seeds_and_punchline_strength_tiebreak() (+19 more)

### Community 10 - "sumopod_client.py"
Cohesion: 0.10
Nodes (13): model_supports_thinking(), model_supports_vision(), _default_caps_for_model(), _extract_numeric_field(), get_model_state_snapshot(), ModelCapabilities, ModelRuntimeState, parse_answer_text() (+5 more)

### Community 11 - "run_probe_cheap_smart"
Cohesion: 0.18
Nodes (7): _estimate_card_cost(), fetch_live_model_ids(), load_cheap_smart_cards(), main(), resolve_live_model_id(), run_probe_cheap_smart(), resolve_live_card_path()

### Community 12 - "solve_cipher_deterministically"
Cohesion: 0.14
Nodes (11): atbash_transform(), caesar_transform(), CipherResult, decode_a1z26(), decode_morse(), deduce_pair_rule(), extract_acrostic(), _match_decoded_to_options() (+3 more)

### Community 13 - "math_solver.py"
Cohesion: 0.26
Nodes (11): _fmt_num(), _match_value_to_options(), MathVerificationResult, _parse_id_number(), _solve_fencepost(), _solve_geometry(), _solve_linear_mixture(), solve_math_word_deterministically() (+3 more)

### Community 14 - "SumoPodClient"
Cohesion: 0.11
Nodes (22): get_model_caps(), SumoPodClient, test_cli_warmup_banner_no_leakage_and_local_url_auth(), test_client_keepalive_heartbeat_and_pool(), test_dashscope_param_mutual_exclusion_starvation_guard_and_joke_hedge_fresh_socket(), test_default_thinking_min_max_tokens_and_empty_content_stream_partial_recovery(), test_dynamic_card_snapping_hm_scoping_and_antistall_watchdogs(), test_emergency_rescue_promotes_high_logic_over_low_guess_survivor() (+14 more)

### Community 15 - "_make_fake_response"
Cohesion: 0.09
Nodes (32): _make_fake_response(), model_dump(), _make_status_error(), test_alt_reason_guaranteed_and_clean_verified_eco_single(), _side_eff(), _side_effect(), test_balance_calculation_and_flask_routes(), test_eco_smart_circuit_breaker_and_cooldown_fallback() (+24 more)

### Community 16 - "cli.py"
Cohesion: 0.10
Nodes (9): build_local_url(), format_warmup_banner(), _is_addr_in_use(), _is_wsl_env(), main(), open_browser_best_effort(), resolve_bind_port(), _sanitize_status_codes() (+1 more)

### Community 17 - "prompts.py"
Cohesion: 0.10
Nodes (15): _append_archetype_addenda(), build_ocr_fallback_user_prompt(), build_phonetic_scout_prompt(), build_presolve_system_prompt(), build_presolve_user_prompt(), build_riddle_lateral_system_prompt(), build_text_quiz_user_prompt(), build_vision_user_prompt() (+7 more)

### Community 18 - "get_model_spec"
Cohesion: 0.08
Nodes (12): calibrate_confidence(), _eco_verifier_for_risk(), _has_concrete_work_title(), _preferred_gemini_flash(), _presolve_answers_equivalent(), _format_two(), _usable(), _finalize() (+4 more)

### Community 20 - "benchmark.py"
Cohesion: 0.11
Nodes (22): main(), compute_stability_report(), default_benchmark_dir(), discover_live_sessions(), _evaluate_items(), has_live_benchmark_data(), init_session_manifest(), _list_session_images() (+14 more)

### Community 21 - "QuizSolver"
Cohesion: 0.07
Nodes (10): QuizSolver, test_joke_safety_hedge_at_4s_rescue_and_authority_preference(), test_niche_local_trivia_inapp_and_luna_uncertain_g35_escalate(), test_phase2_inflight_grace_1400ms_and_math_fast_handoff(), test_riddle_lateral_routing_eco_qwen_g35_and_punchline_tiebreak(), test_tri_ensemble_early_lock_2_of_3_cancels_third(), _side_effect(), test_tri_ensemble_multi_buffer_stream_partial_and_benchmark_summary() (+2 more)

### Community 22 - "CallProgress"
Cohesion: 0.15
Nodes (3): _InFlightHandle, _PreSolveCacheEntry, CallProgress

### Community 23 - "._solve_eco_smart"
Cohesion: 0.10
Nodes (17): get_model_spec(), is_default_thinking_model(), _is_gemini_pro_flash(), _role_prof(), _apply_joke_caps(), _branch_b_diag(), _drop_pending_partners(), _format_two_votes() (+9 more)

### Community 24 - "benchmark.py"
Cohesion: 0.22
Nodes (4): _draw_padlock_icon(), _load_font(), _resolve_sans_font_path(), _wrap_text_px()

### Community 25 - "test_riddle_pun_vs_state_scratchpad_determinism_and_stability"
Cohesion: 0.12
Nodes (7): build_system_prompt(), test_proactive_presearch_and_1_turn_vision(), _vision_once(), test_reason_first_schema_and_partial_extraction(), test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap(), test_riddle_pun_vs_state_scratchpad_determinism_and_stability(), _kw_side()

### Community 26 - "._solve_tri_ensemble"
Cohesion: 0.11
Nodes (20): _classify_punchline_mechanism(), _compute_auto_phonetic_pun(), _cancel_pending(), _consume_done(), _finalize_result(), _find_majority(), _format_votes(), _get_pun_auto() (+12 more)

### Community 28 - "crop_and_encode"
Cohesion: 0.18
Nodes (7): crop_and_encode(), detect_white_card_bounds_py(), _extract_raw_card_and_vision_jpeg(), load_live_session_cards(), load_live_session_items(), _render_sunburst_bg(), test_white_card_cropper_active_and_spectator()

### Community 29 - "create_app"
Cohesion: 0.12
Nodes (20): is_night_turbo_window(), create_app(), balance(), cancel_requests(), config_endpoint(), control_spectator(), _emit_route_log(), events_stream() (+12 more)

### Community 30 - ".complete_presolve"
Cohesion: 0.22
Nodes (3): build_wordplay_seeds_system_prompt(), degrade_model_caps_on_400(), record_success()

### Community 31 - "tunnel.py"
Cohesion: 0.14
Nodes (7): main(), _pick_free_port(), ensure_cloudflared(), _next_retry_delay(), _read_log_tail(), run_cloudflare_tunnel(), _start_tunnel_once()

### Community 32 - "scan_phonetic_puns"
Cohesion: 0.24
Nodes (6): _extract_content_tokens(), _iter_option_parts(), normalize_en_to_id_phonetic(), _phonetic_similarity(), scan_phonetic_puns(), _weighted_edit_distance()

### Community 34 - "config.py"
Cohesion: 0.12
Nodes (7): parse_cli_args(), load_api_key(), resolve_force_ipv4(), resolve_option_settle_ms(), resolve_profile_key(), resolve_transition_settle_ms(), test_cli_arg_parsing_env_defaults_and_clamping()

### Community 35 - "_log_pun_scan"
Cohesion: 0.29
Nodes (4): _extract_positive_phonetic_hits(), _log_pun_scan(), _maybe_apply_phonetic_pun_override(), _phonetic_scan_matches_letter()

### Community 37 - "Any"
Cohesion: 0.16
Nodes (6): _as_dict(), extract_completion_parts(), extract_partial_stream_answer(), _get_field(), _normalize_tool_calls(), _recover_from_reasoning()

### Community 38 - "numpy"
Cohesion: 0.09
Nodes (24): LayoutCalibration, is_answer_reveal_visual(), classify_visual_screen_state(), count_visual_option_rows(), crop_to_active_phone_viewport(), detect_active_phone_viewport(), detect_option_boxes(), detect_post_quiz_summary_visual() (+16 more)

### Community 39 - "argparse"
Cohesion: 0.16
Nodes (3): build_standalone_notebook(), main(), build_parser()

### Community 42 - "test_concurrent_phase1_atomic_dedup_and_top_chrome_mask"
Cohesion: 0.22
Nodes (4): test_concurrent_phase1_atomic_dedup_and_top_chrome_mask(), test_fuzzy_presolve_matching_and_concurrent_phase1_dedup(), _slow_presolve(), test_presolve_excludes_q4_eco_hedge_and_phase2_cancels_active()

### Community 43 - "test_warmup_pool_handles_read_timeout_and_partial_failures"
Cohesion: 0.18
Nodes (3): _loop(), _ping(), test_warmup_pool_handles_read_timeout_and_partial_failures()

### Community 45 - "Async Python Patterns Details"
Cohesion: 0.33
Nodes (6): AsyncDatabaseConnection, Async Python Patterns Details, WebSocketServer, Coroutines and Tasks, Async Python Patterns Skill, asyncio Event Loop

### Community 46 - "PreSolveResult"
Cohesion: 0.07
Nodes (21): extract_question_number(), _canonical_num_token(), compute_calibrated_confidence(), _distinctive_content_tokens(), _extract_norm_forms(), match_presolve_to_options(), MatchResult, _merge_epistemic_fields() (+13 more)

### Community 49 - "extract_structured_card_ocr"
Cohesion: 0.13
Nodes (12): classify_ocr_text(), _clean_ocr_lines(), _detect_leading_option_badge(), encode_vision_card(), extract_high_contrast_text(), extract_structured_card_ocr(), has_valid_four_options(), measure_card_dark_p5() (+4 more)

### Community 50 - "Python Design Patterns Skill"
Cohesion: 0.40
Nodes (5): Python Anti-Patterns Review Checklist, Python Anti-Patterns Checklist Skill, Python Design Patterns Details, Python Design Patterns Skill, KISS, SRP, Composition Over Inheritance

### Community 51 - "Kuis Shopee 12.12 Project"
Cohesion: 0.40
Nodes (5): eco_smart Quiz Profile, Epistemic Confidence Calibration, Kuis Shopee 12.12 Project, pay_to_win Quiz Profile, Python Package Dependencies

### Community 52 - ".solve_card_image"
Cohesion: 0.08
Nodes (10): normalize_search_mode(), is_option_dependent_question(), strip_spectator_banner_text(), extract_ocr_last_resort_answer(), format_options_line(), normalize_question_for_match(), normalize_question_key(), question_similarity() (+2 more)

### Community 53 - "ocr_guard.py"
Cohesion: 0.08
Nodes (14): compute_visual_cache_key(), detect_lang_profile(), detect_riddle_joke(), detect_tts_lang(), enhance_card_for_vision(), ensure_vit_resolution(), is_joke_riddle(), normalize_vision_jpeg() (+6 more)

### Community 56 - "Python Resource Management Details"
Cohesion: 0.50
Nodes (4): Python Resource Management Details, ExitStack and AsyncExitStack, Context Managers (__enter__/__exit__), Python Resource Management Skill

### Community 57 - "Python Testing Patterns Skill"
Cohesion: 0.67
Nodes (4): Python Testing Advanced Patterns, Python Testing Patterns Details, Arrange-Act-Assert (AAA) Pattern, Python Testing Patterns Skill

### Community 58 - "extract_presearch_queries"
Cohesion: 0.38
Nodes (4): extract_presearch_queries(), extract_quoted_spans(), should_presearch(), test_multiline_ocr_quote_extraction()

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
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 562 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **27 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `QuizSolver` connect `QuizSolver` to `test_tier_first_math_word_phonetic_pun_override_and_escalated_grace`, `test_core.py`, `reset_model_caps`, `SumoPodClient`, `_make_fake_response`, `cli.py`, `prompts.py`, `get_model_spec`, `benchmark.py`, `CallProgress`, `._solve_eco_smart`, `test_riddle_pun_vs_state_scratchpad_determinism_and_stability`, `._solve_tri_ensemble`, `test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration`, `create_app`, `tunnel.py`, `test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle`, `config.py`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `test_eco_smart_zero_overhead_and_adaptive_escalate`, `PreSolveResult`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `.pre_solve_cache_lock`, `.solve_card_image`, `test_riddle_joke_deferral_prompt_and_both_profile_escalation`, `test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release`?**
  _High betweenness centrality (0.109) - this node is a cross-community bridge._
- **Are the 77 inferred relationships involving `QuizSolver` (e.g. with `main()` and `main()`) actually correct?**
  _`QuizSolver` has 77 INFERRED edges - model-reasoned connections that need verification._
- **What connects `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks` to the rest of the system?**
  _54 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `web_search.py` be split into smaller, more focused modules?**
  _Cohesion score 0.08048780487804878 - nodes in this community are weakly interconnected._
- **Why does `SumoPodClient` connect `SumoPodClient` to `test_tier_first_math_word_phonetic_pun_override_and_escalated_grace`, `test_core.py`, `reset_model_caps`, `sumopod_client.py`, `run_probe_cheap_smart`, `_make_fake_response`, `cli.py`, `prompts.py`, `build_sumopod_http_transport`, `benchmark.py`, `QuizSolver`, `test_riddle_pun_vs_state_scratchpad_determinism_and_stability`, `test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration`, `create_app`, `.complete_presolve`, `tunnel.py`, `test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle`, `config.py`, `Any`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `test_warmup_pool_handles_read_timeout_and_partial_failures`, `test_eco_smart_zero_overhead_and_adaptive_escalate`, `PreSolveResult`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `.solve_card_image`, `test_riddle_joke_deferral_prompt_and_both_profile_escalation`, `test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release`?**
  _High betweenness centrality (0.058) - this node is a cross-community bridge._
- **Are the 88 inferred relationships involving `SumoPodClient` (e.g. with `run_probe_cheap_smart()` and `main()`) actually correct?**
  _`SumoPodClient` has 88 INFERRED edges - model-reasoned connections that need verification._
- **Should `frame_stability.py` be split into smaller, more focused modules?**
  _Cohesion score 0.0931174089068826 - nodes in this community are weakly interconnected._