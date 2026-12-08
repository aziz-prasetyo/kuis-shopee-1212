# Graph Report - kuis-shopee-1212  (2026-12-08)

## Corpus Check
- 27 files · ~165,537 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 3, .example 1, .ipynb 1)

## Summary
- 1315 nodes · 3459 edges · 81 communities (55 shown, 26 thin omitted)
- Extraction: 82% EXTRACTED · 18% INFERRED · 0% AMBIGUOUS · INFERRED: 627 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `d7b010e8`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- print_benchmark_table
- web_search.py
- frame_stability.py
- solver.py
- extract_ocr_question_and_options
- Any
- Image
- test_core.py
- evaluateQuestionLock
- detect_card_phase
- sumopod_client.py
- run_probe_cheap_smart
- solve_cipher_deterministically
- test_tier_first_math_word_phonetic_pun_override_and_escalated_grace
- SumoPodClient
- _make_fake_response
- cli.py
- prompts.py
- get_model_spec
- CallProgress
- benchmark.py
- reset_model_caps
- _riddle_kind
- ._solve_eco_smart
- benchmark.py
- test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap
- ._solve_tri_ensemble
- test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration
- test_spectator_default_enabled_and_banner_ocr_stripping
- create_app
- re
- tunnel.py
- .warmup_pool
- build_sumopod_http_transport
- config.py
- ._run_phase2_solve
- test_wordplay_seed_prewarm_and_compact_joke_caps
- extract_partial_stream_answer
- numpy
- argparse
- test_phase2_single_flight_dedup_coalesces_concurrent_calls
- QuizEventBus
- test_concurrent_phase1_atomic_dedup_and_top_chrome_mask
- test_warmup_pool_handles_read_timeout_and_partial_failures
- _classify_punchline_mechanism
- Async Python Patterns Details
- PreSolveResult
- test_eco_smart_solo_hedge_verify_and_risky_dual_routing
- extract_structured_card_ocr
- Python Design Patterns Skill
- Kuis Shopee 12.12 Project
- .pre_solve_question
- ocr_guard.py
- test_fuzzy_containment_cache_tiny_crop_and_phase1_noise_guards
- test_wikimedia_html_stripping_and_user_agent
- Python Resource Management Details
- Python Testing Patterns Skill
- .solve_card_image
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
1. `QuizSolver` - 118 edges
2. `SumoPodClient` - 114 edges
3. `reset_model_caps()` - 66 edges
4. `_make_dummy_jpeg_bytes()` - 61 edges
5. `extract_structured_card_ocr()` - 43 edges
6. `create_app()` - 43 edges
7. `_make_fake_response()` - 41 edges
8. `get_model_caps()` - 35 edges
9. `CallProgress` - 32 edges
10. `render_synthetic_shopee_screen()` - 32 edges

## Surprising Connections (you probably didn't know these)
- `_as_dict()` --indirect_call--> `model_dump()`  [INFERRED]
  src/quiz_assistant/sumopod_client.py → tests/test_core.py
- `_with_header_and_chat_noise()` --calls--> `render_synthetic_shopee_screen()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/benchmark.py
- `test_cipher_solver_emoji_lyric_translation_joke_pop_culture_and_opt_dep()` --calls--> `solve_cipher_deterministically()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/cipher_solver.py
- `test_numeric_unit_presolve_match_km_disambiguation()` --uses--> `PreSolveResult`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/solver.py
- `test_presolve_cache_survives_cancel_other_and_matches_with_spectator_banner()` --uses--> `PreSolveResult`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/solver.py

## Import Cycles
- None detected.

## Communities (81 total, 26 thin omitted)

### Community 0 - "print_benchmark_table"
Cohesion: 0.29
Nodes (5): format_calibration_audit_lines(), format_cost_summary_line(), print_grand_total_scoreboard(), test_benchmark_cost_summary_handles_balances_and_none(), test_grand_total_eco_smart_columns_and_calibration_audit()

### Community 1 - "web_search.py"
Cohesion: 0.08
Nodes (20): _clean_text(), filter_relevant_results(), format_compact_snippets(), format_source_diag(), _is_lyrics_or_music_query(), is_source_ssl_disabled(), _is_ssl_error(), _is_word_or_idiom_query() (+12 more)

### Community 2 - "frame_stability.py"
Cohesion: 0.09
Nodes (9): analyze_masked_card_frame(), _build_interior_masks(), grid_diff(), luma_grid_diff(), _mask_has_cells(), MaskedFrameStabilityTracker, min_shifted_grid_diff(), _to_rgb_image() (+1 more)

### Community 3 - "solver.py"
Cohesion: 0.11
Nodes (8): compute_visual_cache_key(), detect_lang_profile(), detect_tts_lang(), find_bilingual_phonetic_pun_matches(), find_bilingual_phonetic_pun_scored(), normalize_english_to_id_phonetic(), _normalize_id_option_word(), test_visual_dhash_timer_invariance_and_ocr_classifier()

### Community 4 - "extract_ocr_question_and_options"
Cohesion: 0.20
Nodes (8): classify_non_quiz_screen(), _clean_leading_option_artifacts(), extract_ocr_question_and_options(), normalize_ocr_whitespace(), _strip_repeated_option_badge(), _strip_selected_badge_text(), test_classify_card_risk_and_ocr_question_extraction(), test_leading_option_artifact_cleanup_preserves_signed_numbers()

### Community 5 - "Any"
Cohesion: 0.13
Nodes (19): _extract_balanced_json_object(), _flatten_reasoning_text(), _normalize_aliases(), _normalize_alt_letter(), _normalize_idiom_variants(), _normalize_phonetic_scan(), _normalize_punchline_strength(), _normalize_punchline_type() (+11 more)

### Community 6 - "Image"
Cohesion: 0.10
Nodes (10): _clean_foreground_specks(), is_valid_ocr_crop(), OCRGuardEngine, _run_one(), _pad_white_border(), PersistentTesseract, _safe_ocr_crop(), test_safe_ocr_crop_eliminates_tiny_and_border_hairline_strips() (+2 more)

### Community 7 - "test_core.py"
Cohesion: 0.05
Nodes (27): render_synthetic_shopee_screen(), compute_calibrated_confidence(), _make_blurry_four_pill_card(), _render_answer_reveal_screen(), _render_question_only_screen(), test_answer_reveal_card_and_waiting_next_question_lifecycle(), test_black_bar_auto_trim_pillarbox_letterbox_and_ui_hook(), test_blue_selection_vs_answer_key_reveal_and_pill_stillness() (+19 more)

### Community 8 - "evaluateQuestionLock"
Cohesion: 0.07
Nodes (34): analyzeCardFrame, applyOverlayBox, detectActivePhoneViewport, detectWhiteCardBounds, _drawZoneBox, enterWaitingNextQuestion, evaluateOptionsRevealLock, evaluateQuestionLock (+26 more)

### Community 9 - "detect_card_phase"
Cohesion: 0.19
Nodes (8): detect_card_phase(), is_clean_phase1_question_text(), _is_math_expr_question_text(), strip_card_boilerplate(), strip_ready_phase_lines(), _strip_ready_phase_multiline(), test_detect_card_phase_and_vision_fallback(), test_detect_card_phase_blocks_full_card_on_question_only_without_options()

### Community 10 - "sumopod_client.py"
Cohesion: 0.08
Nodes (19): is_default_thinking_model(), model_supports_thinking(), model_supports_vision(), build_wordplay_seeds_system_prompt(), _as_dict(), _default_caps_for_model(), degrade_model_caps_on_400(), extract_completion_parts() (+11 more)

### Community 11 - "run_probe_cheap_smart"
Cohesion: 0.26
Nodes (6): _estimate_card_cost(), fetch_live_model_ids(), load_cheap_smart_cards(), main(), resolve_live_model_id(), run_probe_cheap_smart()

### Community 12 - "solve_cipher_deterministically"
Cohesion: 0.07
Nodes (29): atbash_transform(), caesar_transform(), CipherResult, decode_a1z26(), decode_morse(), deduce_pair_rule(), extract_acrostic(), _match_decoded_to_options() (+21 more)

### Community 13 - "test_tier_first_math_word_phonetic_pun_override_and_escalated_grace"
Cohesion: 0.18
Nodes (3): render_card_zones_overlay(), StructuredCardOCR, test_tier_first_math_word_phonetic_pun_override_and_escalated_grace()

### Community 14 - "SumoPodClient"
Cohesion: 0.08
Nodes (25): SumoPodClient, test_cli_warmup_banner_no_leakage_and_local_url_auth(), test_client_keepalive_heartbeat_and_pool(), test_consistent_low_effort_across_turn1_and_turn2(), test_default_json_object_and_prompt_cache_stability(), test_default_thinking_min_max_tokens_and_empty_content_stream_partial_recovery(), test_dynamic_card_snapping_hm_scoping_and_antistall_watchdogs(), test_emergency_rescue_promotes_high_logic_over_low_guess_survivor() (+17 more)

### Community 15 - "_make_fake_response"
Cohesion: 0.09
Nodes (31): _make_fake_response(), model_dump(), _make_status_error(), test_alt_reason_guaranteed_and_clean_verified_eco_single(), _side_eff(), test_anthropic_and_multi_provider_request_shaping_and_balanced_json(), _side_effect(), test_balance_calculation_and_flask_routes() (+23 more)

### Community 16 - "cli.py"
Cohesion: 0.08
Nodes (13): build_local_url(), build_parser(), format_warmup_banner(), _is_addr_in_use(), _is_wsl_env(), main(), open_browser_best_effort(), parse_cli_args() (+5 more)

### Community 17 - "prompts.py"
Cohesion: 0.09
Nodes (15): _append_archetype_addenda(), build_ocr_fallback_user_prompt(), build_phonetic_scout_prompt(), build_presolve_system_prompt(), build_presolve_user_prompt(), build_system_prompt(), build_text_quiz_user_prompt(), build_vision_user_prompt() (+7 more)

### Community 18 - "get_model_spec"
Cohesion: 0.10
Nodes (9): get_model_spec(), _presolve_answers_equivalent(), _format_two(), _role_prof(), _usable(), _finalize(), _find_agreement(), _stop_pending() (+1 more)

### Community 19 - "CallProgress"
Cohesion: 0.10
Nodes (3): CallProgress, test_force_ipv4_config_and_sumopod_transport_init(), test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle()

### Community 20 - "benchmark.py"
Cohesion: 0.09
Nodes (25): crop_and_encode(), default_benchmark_dir(), detect_white_card_bounds_py(), discover_live_sessions(), _evaluate_items(), _extract_raw_card_and_vision_jpeg(), has_live_benchmark_data(), init_session_manifest() (+17 more)

### Community 21 - "reset_model_caps"
Cohesion: 0.06
Nodes (33): QuizSolver, reset_model_caps(), _make_dummy_jpeg_bytes(), test_cipher_solver_emoji_lyric_translation_joke_pop_culture_and_opt_dep(), test_dashscope_param_mutual_exclusion_starvation_guard_and_joke_hedge_fresh_socket(), test_eco_smart_zero_overhead_and_adaptive_escalate(), test_epistemic_calibrate_confidence_and_temperature_400_degrade(), test_expanded_option_dependent_deferral_and_solved_dedup() (+25 more)

### Community 22 - "_riddle_kind"
Cohesion: 0.20
Nodes (5): calibrate_confidence(), _eco_verifier_for_risk(), _has_concrete_work_title(), _preferred_gemini_flash(), _riddle_kind()

### Community 23 - "._solve_eco_smart"
Cohesion: 0.13
Nodes (15): _compute_auto_phonetic_pun(), _is_gemini_pro_flash(), _merge_epistemic_fields(), _apply_joke_caps(), _branch_b_diag(), _drop_pending_partners(), _format_two_votes(), _handle_risky_done() (+7 more)

### Community 24 - "benchmark.py"
Cohesion: 0.22
Nodes (4): _draw_padlock_icon(), _load_font(), _resolve_sans_font_path(), _wrap_text_px()

### Community 26 - "._solve_tri_ensemble"
Cohesion: 0.13
Nodes (19): _cancel_pending(), _consume_done(), _finalize_result(), _find_majority(), _format_votes(), _get_pun_auto(), _is_weak_joke_vote(), _launch_slot() (+11 more)

### Community 28 - "test_spectator_default_enabled_and_banner_ocr_stripping"
Cohesion: 0.40
Nodes (3): classify_ocr_text(), has_tesseract(), test_spectator_default_enabled_and_banner_ocr_stripping()

### Community 29 - "create_app"
Cohesion: 0.12
Nodes (20): is_night_turbo_window(), create_app(), balance(), cancel_requests(), config_endpoint(), control_spectator(), _emit_route_log(), events_stream() (+12 more)

### Community 30 - "re"
Cohesion: 0.17
Nodes (9): classify_card_risk(), detect_emoji_visual_puzzle(), _detect_math_word_risk(), detect_riddle_joke(), extract_ocr_options(), is_option_dependent_question(), strip_spectator_banner_text(), test_classify_card_risk_excludes_objective_superlatives_and_flags_riddles() (+1 more)

### Community 31 - "tunnel.py"
Cohesion: 0.15
Nodes (7): main(), _pick_free_port(), resolve_profile_key(), _next_retry_delay(), _read_log_tail(), run_cloudflare_tunnel(), _start_tunnel_once()

### Community 32 - ".warmup_pool"
Cohesion: 0.20
Nodes (4): _extract_numeric_field(), parse_user_info_balance(), _loop(), _ping()

### Community 34 - "config.py"
Cohesion: 0.11
Nodes (6): is_colab(), load_api_key(), normalize_search_mode(), resolve_force_ipv4(), resolve_option_settle_ms(), resolve_transition_settle_ms()

### Community 35 - "._run_phase2_solve"
Cohesion: 0.09
Nodes (9): extract_ocr_last_resort_answer(), _extract_positive_phonetic_hits(), format_options_line(), _InFlightHandle, _log_pun_scan(), _maybe_apply_phonetic_pun_override(), _phonetic_scan_matches_letter(), _resolve_backup_fields() (+1 more)

### Community 36 - "test_wordplay_seed_prewarm_and_compact_joke_caps"
Cohesion: 0.40
Nodes (3): build_riddle_lateral_system_prompt(), test_wordplay_seed_prewarm_and_compact_joke_caps(), _mock_quiz()

### Community 37 - "extract_partial_stream_answer"
Cohesion: 0.40
Nodes (3): extract_partial_stream_answer(), _recover_from_reasoning(), test_reason_first_schema_and_partial_extraction()

### Community 38 - "numpy"
Cohesion: 0.08
Nodes (28): LayoutCalibration, classify_visual_screen_state(), count_visual_option_rows(), crop_to_active_phone_viewport(), detect_active_phone_viewport(), detect_option_boxes(), detect_post_quiz_summary_visual(), detect_question_box() (+20 more)

### Community 39 - "argparse"
Cohesion: 0.14
Nodes (5): build_standalone_notebook(), main(), main(), compute_stability_report(), print_stability_report()

### Community 42 - "test_concurrent_phase1_atomic_dedup_and_top_chrome_mask"
Cohesion: 0.22
Nodes (4): test_concurrent_phase1_atomic_dedup_and_top_chrome_mask(), test_fuzzy_presolve_matching_and_concurrent_phase1_dedup(), _slow_presolve(), test_presolve_excludes_q4_eco_hedge_and_phase2_cancels_active()

### Community 45 - "Async Python Patterns Details"
Cohesion: 0.33
Nodes (6): AsyncDatabaseConnection, Async Python Patterns Details, WebSocketServer, Coroutines and Tasks, Async Python Patterns Skill, asyncio Event Loop

### Community 46 - "PreSolveResult"
Cohesion: 0.11
Nodes (14): _canonical_num_token(), _distinctive_content_tokens(), _extract_norm_forms(), match_presolve_to_options(), MatchResult, _parse_spelled_number(), PreSolveResult, _qty_compatible() (+6 more)

### Community 49 - "extract_structured_card_ocr"
Cohesion: 0.12
Nodes (15): _clean_ocr_lines(), encode_vision_card(), enhance_card_for_vision(), ensure_vit_resolution(), extract_high_contrast_text(), extract_structured_card_ocr(), get_ocr_engine(), measure_card_dark_p5() (+7 more)

### Community 50 - "Python Design Patterns Skill"
Cohesion: 0.40
Nodes (5): Python Anti-Patterns Review Checklist, Python Anti-Patterns Checklist Skill, Python Design Patterns Details, Python Design Patterns Skill, KISS, SRP, Composition Over Inheritance

### Community 51 - "Kuis Shopee 12.12 Project"
Cohesion: 0.40
Nodes (5): eco_smart Quiz Profile, Epistemic Confidence Calibration, Kuis Shopee 12.12 Project, pay_to_win Quiz Profile, Python Package Dependencies

### Community 52 - ".pre_solve_question"
Cohesion: 0.11
Nodes (5): normalize_question_for_match(), normalize_question_key(), _PreSolveCacheEntry, question_similarity(), token_containment()

### Community 53 - "ocr_guard.py"
Cohesion: 0.12
Nodes (6): _detect_leading_option_badge(), has_valid_four_options(), is_joke_riddle(), _prepare_spectator_ocr_gray(), _preprocess_ocr_strip(), _stretch_card_levels_arr()

### Community 54 - "test_fuzzy_containment_cache_tiny_crop_and_phase1_noise_guards"
Cohesion: 0.40
Nodes (5): test_fuzzy_containment_cache_tiny_crop_and_phase1_noise_guards(), _fake_create(), test_two_phase_end_to_end_both_profiles(), _fake_create(), _flask_create()

### Community 56 - "Python Resource Management Details"
Cohesion: 0.50
Nodes (4): Python Resource Management Details, ExitStack and AsyncExitStack, Context Managers (__enter__/__exit__), Python Resource Management Skill

### Community 57 - "Python Testing Patterns Skill"
Cohesion: 0.67
Nodes (4): Python Testing Advanced Patterns, Python Testing Patterns Details, Arrange-Act-Assert (AAA) Pattern, Python Testing Patterns Skill

### Community 58 - ".solve_card_image"
Cohesion: 0.13
Nodes (9): extract_presearch_queries(), extract_question_number(), extract_quoted_spans(), is_answer_reveal_card(), is_answer_reveal_visual(), question_has_embedded_graphic(), question_has_emoji_clusters(), should_presearch() (+1 more)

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
- **26 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `QuizSolver` connect `reset_model_caps` to `solver.py`, `test_core.py`, `solve_cipher_deterministically`, `test_tier_first_math_word_phonetic_pun_override_and_escalated_grace`, `SumoPodClient`, `_make_fake_response`, `cli.py`, `prompts.py`, `get_model_spec`, `CallProgress`, `benchmark.py`, `._solve_eco_smart`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `._solve_tri_ensemble`, `test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration`, `test_spectator_default_enabled_and_banner_ocr_stripping`, `create_app`, `tunnel.py`, `config.py`, `._run_phase2_solve`, `test_wordplay_seed_prewarm_and_compact_joke_caps`, `argparse`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `.pre_solve_cache_lock`, `.pre_solve_question`, `test_fuzzy_containment_cache_tiny_crop_and_phase1_noise_guards`, `.solve_card_image`, `test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release`?**
  _High betweenness centrality (0.113) - this node is a cross-community bridge._
- **Are the 76 inferred relationships involving `QuizSolver` (e.g. with `main()` and `main()`) actually correct?**
  _`QuizSolver` has 76 INFERRED edges - model-reasoned connections that need verification._
- **What connects `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks` to the rest of the system?**
  _54 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `web_search.py` be split into smaller, more focused modules?**
  _Cohesion score 0.07641196013289037 - nodes in this community are weakly interconnected._
- **Why does `SumoPodClient` connect `SumoPodClient` to `solver.py`, `test_core.py`, `sumopod_client.py`, `run_probe_cheap_smart`, `solve_cipher_deterministically`, `test_tier_first_math_word_phonetic_pun_override_and_escalated_grace`, `_make_fake_response`, `cli.py`, `prompts.py`, `CallProgress`, `reset_model_caps`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration`, `test_spectator_default_enabled_and_banner_ocr_stripping`, `create_app`, `tunnel.py`, `.warmup_pool`, `config.py`, `test_wordplay_seed_prewarm_and_compact_joke_caps`, `numpy`, `argparse`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `test_warmup_pool_handles_read_timeout_and_partial_failures`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `test_fuzzy_containment_cache_tiny_crop_and_phase1_noise_guards`, `test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release`?**
  _High betweenness centrality (0.060) - this node is a cross-community bridge._
- **Are the 87 inferred relationships involving `SumoPodClient` (e.g. with `run_probe_cheap_smart()` and `main()`) actually correct?**
  _`SumoPodClient` has 87 INFERRED edges - model-reasoned connections that need verification._
- **Should `frame_stability.py` be split into smaller, more focused modules?**
  _Cohesion score 0.08858858858858859 - nodes in this community are weakly interconnected._