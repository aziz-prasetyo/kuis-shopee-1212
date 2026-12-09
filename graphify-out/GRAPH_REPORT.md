# Graph Report - kuis-shopee-1212  (2026-12-08)

## Corpus Check
- 27 files · ~170,847 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 3, .example 1, .ipynb 1)

## Summary
- 1346 nodes · 3559 edges · 94 communities (58 shown, 36 thin omitted)
- Extraction: 84% EXTRACTED · 16% INFERRED · 0% AMBIGUOUS · INFERRED: 580 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `8d31ec66`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap
- web_search.py
- frame_stability.py
- test_tier_first_math_word_phonetic_pun_override_and_escalated_grace
- re
- Any
- Image
- test_core.py
- evaluateQuestionLock
- .close
- sumopod_client.py
- run_probe_cheap_smart
- solve_cipher_deterministically
- math_solver.py
- get_model_caps
- _make_fake_response
- cli.py
- prompts.py
- get_model_spec
- build_sumopod_http_transport
- get_profile
- QuizSolver
- CallProgress
- ._solve_eco_smart
- benchmark.py
- main
- ._solve_tri_ensemble
- test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration
- crop_and_encode
- create_app
- get_model_spec
- tunnel.py
- scan_phonetic_puns
- test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle
- config.py
- Any
- server.py
- salvage_stream_buffer_vote
- numpy
- json
- test_phase2_single_flight_dedup_coalesces_concurrent_calls
- QuizEventBus
- test_concurrent_phase1_atomic_dedup_and_top_chrome_mask
- SumoPodClient
- parse_cli_args
- Async Python Patterns Details
- solver.py
- test_eco_smart_solo_hedge_verify_and_risky_dual_routing
- ocr_guard.py
- Python Design Patterns Skill
- Kuis Shopee 12.12 Project
- .solve_card_image
- classify_card_risk
- compute_visual_cache_key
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
- format_warmup_banner
- _InFlightHandle
- run_local.py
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
- extract_completion_parts
- question_has_embedded_graphic
- parse_user_info_balance
- test_tri_ensemble_early_lock_2_of_3_cancels_third
- has_valid_four_options
- test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release
- test_eco_smart_zero_overhead_and_adaptive_escalate
- test_niche_local_trivia_inapp_and_luna_uncertain_g35_escalate
- test_phase2_inflight_grace_1400ms_and_math_fast_handoff
- test_riddle_joke_deferral_prompt_and_both_profile_escalation
- test_tri_ensemble_multi_buffer_stream_partial_and_benchmark_summary

## God Nodes (most connected - your core abstractions)
1. `QuizSolver` - 128 edges
2. `SumoPodClient` - 119 edges
3. `reset_model_caps()` - 69 edges
4. `_make_dummy_jpeg_bytes()` - 64 edges
5. `extract_structured_card_ocr()` - 43 edges
6. `create_app()` - 43 edges
7. `_make_fake_response()` - 42 edges
8. `get_model_caps()` - 35 edges
9. `CallProgress` - 32 edges
10. `render_synthetic_shopee_screen()` - 32 edges

## Surprising Connections (you probably didn't know these)
- `test_overhaul_pun_math_rescue_morse_and_1stage_settle()` --calls--> `solve_math_word_deterministically()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/math_solver.py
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

## Communities (94 total, 36 thin omitted)

### Community 0 - "test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap"
Cohesion: 0.13
Nodes (8): format_calibration_audit_lines(), format_cost_summary_line(), print_benchmark_table(), print_grand_total_scoreboard(), test_benchmark_cost_summary_handles_balances_and_none(), test_benchmark_summary_reports_hedge_counts(), test_grand_total_eco_smart_columns_and_calibration_audit(), test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap()

### Community 1 - "web_search.py"
Cohesion: 0.07
Nodes (20): _run_bg(), _clean_text(), filter_relevant_results(), format_compact_snippets(), _is_lyrics_or_music_query(), is_source_ssl_disabled(), _is_ssl_error(), _is_word_or_idiom_query() (+12 more)

### Community 2 - "frame_stability.py"
Cohesion: 0.09
Nodes (10): resolve_transition_settle_ms(), analyze_masked_card_frame(), _build_interior_masks(), grid_diff(), luma_grid_diff(), _mask_has_cells(), MaskedFrameStabilityTracker, min_shifted_grid_diff() (+2 more)

### Community 3 - "test_tier_first_math_word_phonetic_pun_override_and_escalated_grace"
Cohesion: 0.21
Nodes (4): find_bilingual_phonetic_pun_matches(), find_bilingual_phonetic_pun_scored(), normalize_english_to_id_phonetic(), _normalize_id_option_word()

### Community 4 - "re"
Cohesion: 0.13
Nodes (15): classify_non_quiz_screen(), _clean_leading_option_artifacts(), detect_card_phase(), extract_ocr_question_and_options(), is_clean_phase1_question_text(), _is_math_expr_question_text(), normalize_ocr_whitespace(), strip_card_boilerplate() (+7 more)

### Community 5 - "Any"
Cohesion: 0.14
Nodes (17): extract_partial_stream_answer(), _flatten_reasoning_text(), _normalize_aliases(), _normalize_alt_letter(), _normalize_idiom_variants(), _normalize_phonetic_scan(), _normalize_punchline_strength(), _normalize_punchline_type() (+9 more)

### Community 6 - "Image"
Cohesion: 0.10
Nodes (11): _clean_foreground_specks(), is_valid_ocr_crop(), OCRGuardEngine, _run_one(), _pad_white_border(), PersistentTesseract, _safe_ocr_crop(), test_persistent_tesseract_close_is_idempotent() (+3 more)

### Community 7 - "test_core.py"
Cohesion: 0.04
Nodes (29): render_synthetic_shopee_screen(), compute_calibrated_confidence(), _make_blurry_four_pill_card(), _render_answer_reveal_screen(), _render_question_only_screen(), test_answer_reveal_card_and_waiting_next_question_lifecycle(), test_black_bar_auto_trim_pillarbox_letterbox_and_ui_hook(), test_blue_selection_vs_answer_key_reveal_and_pill_stillness() (+21 more)

### Community 8 - "evaluateQuestionLock"
Cohesion: 0.07
Nodes (34): analyzeCardFrame, applyOverlayBox, detectActivePhoneViewport, detectWhiteCardBounds, _drawZoneBox, enterWaitingNextQuestion, evaluateOptionsRevealLock, evaluateQuestionLock (+26 more)

### Community 9 - ".close"
Cohesion: 0.07
Nodes (40): degrade_model_caps_on_400(), reset_model_caps(), _make_dummy_jpeg_bytes(), test_anthropic_and_multi_provider_request_shaping_and_balanced_json(), test_bidirectional_pun_promo_prewarm_anthropic_jpeg_presolve_typo_and_fraction_solver(), test_cipher_solver_emoji_lyric_translation_joke_pop_culture_and_opt_dep(), test_consistent_low_effort_across_turn1_and_turn2(), test_dashscope_param_mutual_exclusion_starvation_guard_and_joke_hedge_fresh_socket() (+32 more)

### Community 10 - "sumopod_client.py"
Cohesion: 0.14
Nodes (8): build_wordplay_seeds_system_prompt(), ModelRuntimeState, parse_answer_text(), _parse_web_search_query(), record_call_start(), record_failover(), record_hedge(), record_success()

### Community 11 - "run_probe_cheap_smart"
Cohesion: 0.26
Nodes (6): _estimate_card_cost(), fetch_live_model_ids(), load_cheap_smart_cards(), main(), resolve_live_model_id(), run_probe_cheap_smart()

### Community 12 - "solve_cipher_deterministically"
Cohesion: 0.13
Nodes (11): atbash_transform(), caesar_transform(), CipherResult, decode_a1z26(), decode_morse(), deduce_pair_rule(), extract_acrostic(), _match_decoded_to_options() (+3 more)

### Community 13 - "math_solver.py"
Cohesion: 0.24
Nodes (12): _fmt_num(), _match_value_to_options(), MathVerificationResult, _parse_id_number(), _solve_fencepost(), _solve_geometry(), _solve_linear_mixture(), solve_math_word_deterministically() (+4 more)

### Community 14 - "get_model_caps"
Cohesion: 0.11
Nodes (8): model_supports_thinking(), _usable(), get_model_caps(), is_model_in_cooldown(), ModelCapabilities, test_g35_thinking_budget_and_joke_max_tokens_floor(), test_overhaul_pun_math_rescue_morse_and_1stage_settle(), test_vision_calls_enforce_max_tokens_floor_and_capped_thinking()

### Community 15 - "_make_fake_response"
Cohesion: 0.11
Nodes (29): _make_fake_response(), _make_status_error(), test_alt_reason_guaranteed_and_clean_verified_eco_single(), _side_eff(), _side_effect(), test_eco_smart_circuit_breaker_and_cooldown_fallback(), _fake_pool_create(), test_eco_smart_zero_err_ocr_fallback_when_all_models_fail() (+21 more)

### Community 16 - "cli.py"
Cohesion: 0.12
Nodes (7): build_local_url(), _is_addr_in_use(), _is_wsl_env(), main(), open_browser_best_effort(), resolve_bind_port(), ensure_cloudflared()

### Community 17 - "prompts.py"
Cohesion: 0.07
Nodes (18): _append_archetype_addenda(), build_ocr_fallback_user_prompt(), build_phonetic_scout_prompt(), build_presolve_system_prompt(), build_presolve_user_prompt(), build_riddle_lateral_system_prompt(), build_system_prompt(), build_text_quiz_user_prompt() (+10 more)

### Community 18 - "get_model_spec"
Cohesion: 0.09
Nodes (7): _eco_verifier_for_risk(), _preferred_gemini_flash(), _presolve_answers_equivalent(), _PreSolveCacheEntry, _finalize(), _find_agreement(), _stop_pending()

### Community 20 - "get_profile"
Cohesion: 0.15
Nodes (15): default_benchmark_dir(), discover_live_sessions(), _evaluate_items(), has_live_benchmark_data(), init_session_manifest(), _list_session_images(), resolve_session_dir(), run_dual_benchmark() (+7 more)

### Community 21 - "QuizSolver"
Cohesion: 0.11
Nodes (14): create_app(), QuizSolver, test_balance_calculation_and_flask_routes(), test_cli_warmup_banner_no_leakage_and_local_url_auth(), test_frontend_persistent_answer_display_and_blue_lock_waiting_state(), test_night_turbo_manual_toggle_vision_exclusion_and_fallback_warning(), test_spectator_default_enabled_and_banner_ocr_stripping(), test_spectator_force_stop_start_and_active_isolation() (+6 more)

### Community 23 - "._solve_eco_smart"
Cohesion: 0.16
Nodes (12): _is_gemini_pro_flash(), _format_two(), _apply_joke_caps(), _drop_pending_partners(), _handle_risky_done(), _harvest_scout_idioms(), _maybe_launch_risky_emergency(), _role_profile() (+4 more)

### Community 24 - "benchmark.py"
Cohesion: 0.13
Nodes (7): _draw_padlock_icon(), _load_font(), resolve_live_card_path(), _resolve_sans_font_path(), _wrap_text_px(), render_card_zones_overlay(), StructuredCardOCR

### Community 25 - "main"
Cohesion: 0.40
Nodes (3): main(), compute_stability_report(), print_stability_report()

### Community 26 - "._solve_tri_ensemble"
Cohesion: 0.12
Nodes (18): _classify_punchline_mechanism(), _cancel_pending(), _consume_done(), _finalize_result(), _find_majority(), _format_votes(), _is_weak_joke_vote(), _launch_slot() (+10 more)

### Community 28 - "crop_and_encode"
Cohesion: 0.24
Nodes (5): crop_and_encode(), detect_white_card_bounds_py(), _extract_raw_card_and_vision_jpeg(), _render_sunburst_bg(), test_white_card_cropper_active_and_spectator()

### Community 29 - "create_app"
Cohesion: 0.11
Nodes (19): is_night_turbo_window(), balance(), cancel_requests(), config_endpoint(), control_spectator(), _emit_route_log(), events_stream(), _format_sse() (+11 more)

### Community 30 - "get_model_spec"
Cohesion: 0.18
Nodes (7): get_model_spec(), is_default_thinking_model(), model_supports_vision(), _role_prof(), _format_two_votes(), _default_caps_for_model(), get_model_state_snapshot()

### Community 31 - "tunnel.py"
Cohesion: 0.18
Nodes (5): resolve_profile_key(), _next_retry_delay(), _read_log_tail(), run_cloudflare_tunnel(), _start_tunnel_once()

### Community 32 - "scan_phonetic_puns"
Cohesion: 0.22
Nodes (7): _extract_content_tokens(), generate_reverse_phonetic_forms(), _iter_option_parts(), normalize_en_to_id_phonetic(), _phonetic_similarity(), scan_phonetic_puns(), _weighted_edit_distance()

### Community 34 - "config.py"
Cohesion: 0.14
Nodes (3): is_colab(), resolve_force_ipv4(), resolve_option_settle_ms()

### Community 35 - "Any"
Cohesion: 0.14
Nodes (10): _collect_bidirectional_pun_ctx(), _compute_auto_phonetic_pun(), _extract_positive_phonetic_hits(), _log_pun_scan(), _maybe_apply_phonetic_pun_override(), _merge_epistemic_fields(), _phonetic_scan_matches_letter(), _has_unique_phonetic_corroboration() (+2 more)

### Community 37 - "salvage_stream_buffer_vote"
Cohesion: 0.32
Nodes (4): _extract_balanced_json_object(), parse_wordplay_seeds_response(), salvage_stream_buffer_vote(), _strip_markdown_fences()

### Community 38 - "numpy"
Cohesion: 0.08
Nodes (28): LayoutCalibration, classify_visual_screen_state(), count_visual_option_rows(), crop_to_active_phone_viewport(), detect_active_phone_viewport(), detect_option_boxes(), detect_post_quiz_summary_visual(), detect_question_box() (+20 more)

### Community 39 - "json"
Cohesion: 0.24
Nodes (4): build_standalone_notebook(), main(), load_live_session_cards(), load_live_session_items()

### Community 42 - "test_concurrent_phase1_atomic_dedup_and_top_chrome_mask"
Cohesion: 0.22
Nodes (4): test_concurrent_phase1_atomic_dedup_and_top_chrome_mask(), test_fuzzy_presolve_matching_and_concurrent_phase1_dedup(), _slow_presolve(), test_presolve_excludes_q4_eco_hedge_and_phase2_cancels_active()

### Community 43 - "SumoPodClient"
Cohesion: 0.07
Nodes (9): SumoPodClient, _loop(), test_client_keepalive_heartbeat_and_pool(), test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge(), test_emergency_rescue_promotes_high_logic_over_low_guess_survivor(), test_force_ipv4_config_and_sumopod_transport_init(), test_joke_partner_grace_5800ms_ceiling_and_2800ms_zero_byte_backup(), test_two_phase_inflight_grace_and_cancellation() (+1 more)

### Community 44 - "parse_cli_args"
Cohesion: 0.29
Nodes (3): build_parser(), parse_cli_args(), test_cli_arg_parsing_env_defaults_and_clamping()

### Community 45 - "Async Python Patterns Details"
Cohesion: 0.33
Nodes (6): AsyncDatabaseConnection, Async Python Patterns Details, WebSocketServer, Coroutines and Tasks, Async Python Patterns Skill, asyncio Event Loop

### Community 46 - "solver.py"
Cohesion: 0.07
Nodes (21): extract_question_number(), _canonical_num_token(), _distinctive_content_tokens(), _extract_norm_forms(), extract_ocr_last_resort_answer(), format_options_line(), _has_concrete_work_title(), match_presolve_to_options() (+13 more)

### Community 49 - "ocr_guard.py"
Cohesion: 0.08
Nodes (22): classify_ocr_text(), _clean_ocr_lines(), encode_vision_card(), enhance_card_for_vision(), ensure_vit_resolution(), extract_high_contrast_text(), extract_structured_card_ocr(), get_ocr_engine() (+14 more)

### Community 50 - "Python Design Patterns Skill"
Cohesion: 0.40
Nodes (5): Python Anti-Patterns Review Checklist, Python Anti-Patterns Checklist Skill, Python Design Patterns Details, Python Design Patterns Skill, KISS, SRP, Composition Over Inheritance

### Community 51 - "Kuis Shopee 12.12 Project"
Cohesion: 0.40
Nodes (5): eco_smart Quiz Profile, Epistemic Confidence Calibration, Kuis Shopee 12.12 Project, pay_to_win Quiz Profile, Python Package Dependencies

### Community 52 - ".solve_card_image"
Cohesion: 0.08
Nodes (10): normalize_search_mode(), is_option_dependent_question(), strip_spectator_banner_text(), calibrate_confidence(), normalize_question_for_match(), normalize_question_key(), question_similarity(), _riddle_kind() (+2 more)

### Community 53 - "classify_card_risk"
Cohesion: 0.14
Nodes (8): classify_card_risk(), detect_emoji_visual_puzzle(), _detect_math_word_risk(), detect_riddle_joke(), extract_ocr_options(), is_joke_riddle(), test_classify_card_risk_and_ocr_question_extraction(), test_classify_card_risk_excludes_objective_superlatives_and_flags_riddles()

### Community 54 - "compute_visual_cache_key"
Cohesion: 0.25
Nodes (4): compute_visual_cache_key(), detect_lang_profile(), detect_tts_lang(), test_visual_dhash_timer_invariance_and_ocr_classifier()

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

### Community 83 - "extract_completion_parts"
Cohesion: 0.38
Nodes (6): _as_dict(), extract_completion_parts(), _get_field(), _normalize_tool_calls(), model_dump(), test_extract_completion_parts_defensive()

### Community 84 - "question_has_embedded_graphic"
Cohesion: 0.33
Nodes (3): detect_embedded_graphic(), question_has_embedded_graphic(), question_has_emoji_clusters()

### Community 85 - "parse_user_info_balance"
Cohesion: 0.33
Nodes (3): _extract_numeric_field(), parse_user_info_balance(), _ping()

## Knowledge Gaps
- **54 isolated node(s):** `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks`, `asyncio Event Loop`, `Python Anti-Patterns Review Checklist` (+49 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 573 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **36 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `QuizSolver` connect `QuizSolver` to `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `web_search.py`, `test_core.py`, `.close`, `get_model_caps`, `_make_fake_response`, `cli.py`, `prompts.py`, `get_model_spec`, `get_profile`, `CallProgress`, `._solve_eco_smart`, `benchmark.py`, `main`, `._solve_tri_ensemble`, `test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration`, `create_app`, `get_model_spec`, `test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle`, `Any`, `server.py`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `SumoPodClient`, `solver.py`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `.pre_solve_cache_lock`, `.solve_card_image`, `_InFlightHandle`, `run_local.py`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`, `test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release`, `test_eco_smart_zero_overhead_and_adaptive_escalate`, `test_niche_local_trivia_inapp_and_luna_uncertain_g35_escalate`, `test_phase2_inflight_grace_1400ms_and_math_fast_handoff`, `test_riddle_joke_deferral_prompt_and_both_profile_escalation`, `test_tri_ensemble_multi_buffer_stream_partial_and_benchmark_summary`?**
  _High betweenness centrality (0.126) - this node is a cross-community bridge._
- **Are the 79 inferred relationships involving `QuizSolver` (e.g. with `main()` and `main()`) actually correct?**
  _`QuizSolver` has 79 INFERRED edges - model-reasoned connections that need verification._
- **What connects `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks` to the rest of the system?**
  _54 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap` be split into smaller, more focused modules?**
  _Cohesion score 0.1323529411764706 - nodes in this community are weakly interconnected._
- **Why does `SumoPodClient` connect `SumoPodClient` to `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `test_core.py`, `.close`, `sumopod_client.py`, `run_probe_cheap_smart`, `get_model_caps`, `_make_fake_response`, `cli.py`, `prompts.py`, `build_sumopod_http_transport`, `QuizSolver`, `CallProgress`, `main`, `test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration`, `test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle`, `server.py`, `numpy`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `solver.py`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `.solve_card_image`, `run_local.py`, `parse_user_info_balance`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`, `test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release`, `test_eco_smart_zero_overhead_and_adaptive_escalate`, `test_niche_local_trivia_inapp_and_luna_uncertain_g35_escalate`, `test_phase2_inflight_grace_1400ms_and_math_fast_handoff`, `test_riddle_joke_deferral_prompt_and_both_profile_escalation`, `test_tri_ensemble_multi_buffer_stream_partial_and_benchmark_summary`?**
  _High betweenness centrality (0.098) - this node is a cross-community bridge._
- **Are the 90 inferred relationships involving `SumoPodClient` (e.g. with `run_probe_cheap_smart()` and `main()`) actually correct?**
  _`SumoPodClient` has 90 INFERRED edges - model-reasoned connections that need verification._
- **Should `web_search.py` be split into smaller, more focused modules?**
  _Cohesion score 0.07399577167019028 - nodes in this community are weakly interconnected._