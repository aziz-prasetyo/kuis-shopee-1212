# Graph Report - kuis-shopee-1212  (2026-12-09)

## Corpus Check
- 27 files · ~174,957 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 3, .example 1, .ipynb 1)

## Summary
- 1369 nodes · 3635 edges · 86 communities (59 shown, 27 thin omitted)
- Extraction: 83% EXTRACTED · 17% INFERRED · 0% AMBIGUOUS · INFERRED: 609 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `aa155cef`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap
- web_search.py
- frame_stability.py
- test_tier_first_math_word_phonetic_pun_override_and_escalated_grace
- re
- sumopod_client.py
- Image
- test_core.py
- evaluateQuestionLock
- QuizSolver
- Any
- run_probe_cheap_smart
- solve_cipher_deterministically
- math_solver.py
- ._run_phase2_solve
- _make_fake_response
- cli.py
- prompts.py
- get_model_caps
- test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle
- get_profile
- test_riddle_pun_vs_state_scratchpad_determinism_and_stability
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
- reset_model_caps
- config.py
- Any
- run_local.py
- classify_card_risk
- numpy
- json
- test_phase2_single_flight_dedup_coalesces_concurrent_calls
- QuizEventBus
- _prepare_ocr_grayscale
- SumoPodClient
- parse_cli_args
- Async Python Patterns Details
- solver.py
- test_eco_smart_solo_hedge_verify_and_risky_dual_routing
- Image
- Python Design Patterns Skill
- Kuis Shopee 12.12 Project
- .pre_solve_question
- test_concurrent_phase1_atomic_dedup_and_top_chrome_mask
- ocr_guard.py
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
- build_system_prompt
- test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge
- test_truncation_recovery_lowers_calibrated_confidence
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
- clear_blok_soal_ocr_cache
- test_warmup_pool_handles_read_timeout_and_partial_failures
- test_tri_ensemble_early_lock_2_of_3_cancels_third

## God Nodes (most connected - your core abstractions)
1. `QuizSolver` - 130 edges
2. `SumoPodClient` - 121 edges
3. `reset_model_caps()` - 71 edges
4. `_make_dummy_jpeg_bytes()` - 66 edges
5. `extract_structured_card_ocr()` - 46 edges
6. `create_app()` - 45 edges
7. `_make_fake_response()` - 42 edges
8. `get_model_caps()` - 37 edges
9. `CallProgress` - 34 edges
10. `render_synthetic_shopee_screen()` - 34 edges

## Surprising Connections (you probably didn't know these)
- `_with_header_and_chat_noise()` --calls--> `render_synthetic_shopee_screen()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/benchmark.py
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

## Communities (86 total, 27 thin omitted)

### Community 0 - "test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap"
Cohesion: 0.13
Nodes (8): format_calibration_audit_lines(), format_cost_summary_line(), print_benchmark_table(), print_grand_total_scoreboard(), test_benchmark_cost_summary_handles_balances_and_none(), test_benchmark_summary_reports_hedge_counts(), test_grand_total_eco_smart_columns_and_calibration_audit(), test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap()

### Community 1 - "web_search.py"
Cohesion: 0.07
Nodes (21): _run_bg(), _clean_text(), filter_relevant_results(), format_compact_snippets(), format_source_diag(), _is_lyrics_or_music_query(), is_source_ssl_disabled(), _is_ssl_error() (+13 more)

### Community 2 - "frame_stability.py"
Cohesion: 0.09
Nodes (9): analyze_masked_card_frame(), _build_interior_masks(), grid_diff(), luma_grid_diff(), _mask_has_cells(), MaskedFrameStabilityTracker, min_shifted_grid_diff(), _to_rgb_image() (+1 more)

### Community 3 - "test_tier_first_math_word_phonetic_pun_override_and_escalated_grace"
Cohesion: 0.13
Nodes (5): find_bilingual_phonetic_pun_matches(), find_bilingual_phonetic_pun_scored(), normalize_english_to_id_phonetic(), _normalize_id_option_word(), test_tier_first_math_word_phonetic_pun_override_and_escalated_grace()

### Community 4 - "re"
Cohesion: 0.08
Nodes (28): classify_non_quiz_screen(), classify_ocr_text(), _clean_leading_option_artifacts(), _clean_ocr_lines(), detect_card_phase(), _detect_leading_option_badge(), extract_high_contrast_text(), extract_ocr_options() (+20 more)

### Community 5 - "sumopod_client.py"
Cohesion: 0.10
Nodes (23): _extract_balanced_json_object(), _flatten_reasoning_text(), _normalize_aliases(), _normalize_alt_letter(), _normalize_idiom_variants(), _normalize_phonetic_scan(), _normalize_punchline_strength(), _normalize_punchline_type() (+15 more)

### Community 6 - "Image"
Cohesion: 0.10
Nodes (12): _clean_foreground_specks(), get_ocr_engine(), is_valid_ocr_crop(), OCRGuardEngine, _run_one(), _pad_white_border(), PersistentTesseract, _safe_ocr_crop() (+4 more)

### Community 7 - "test_core.py"
Cohesion: 0.05
Nodes (31): render_synthetic_shopee_screen(), _build_synthetic_1080x2400_fixture(), _make_blurry_four_pill_card(), _render_answer_reveal_screen(), _render_question_only_screen(), test_answer_reveal_card_and_waiting_next_question_lifecycle(), test_black_bar_auto_trim_pillarbox_letterbox_and_ui_hook(), test_blue_selection_vs_answer_key_reveal_and_pill_stillness() (+23 more)

### Community 8 - "evaluateQuestionLock"
Cohesion: 0.07
Nodes (34): analyzeCardFrame, applyOverlayBox, detectActivePhoneViewport, detectWhiteCardBounds, _drawZoneBox, enterWaitingNextQuestion, evaluateOptionsRevealLock, evaluateQuestionLock (+26 more)

### Community 9 - "QuizSolver"
Cohesion: 0.07
Nodes (22): QuizSolver, _make_dummy_jpeg_bytes(), test_cipher_solver_emoji_lyric_translation_joke_pop_culture_and_opt_dep(), test_eco_smart_zero_overhead_and_adaptive_escalate(), test_emergency_rescue_promotes_high_logic_over_low_guess_survivor(), test_footer_alignment_universal_stall_breaker_text_fallback_stopwords_and_autolock(), test_joke_arbitration_blocks_low_guess_plus_fast_backup_over_g35(), test_joke_partner_grace_5800ms_ceiling_and_2800ms_zero_byte_backup() (+14 more)

### Community 10 - "Any"
Cohesion: 0.13
Nodes (10): _as_dict(), extract_completion_parts(), _extract_numeric_field(), _get_field(), ModelCapabilities, _normalize_tool_calls(), parse_user_info_balance(), _loop() (+2 more)

### Community 11 - "run_probe_cheap_smart"
Cohesion: 0.26
Nodes (6): _estimate_card_cost(), fetch_live_model_ids(), load_cheap_smart_cards(), main(), resolve_live_model_id(), run_probe_cheap_smart()

### Community 12 - "solve_cipher_deterministically"
Cohesion: 0.14
Nodes (11): atbash_transform(), caesar_transform(), CipherResult, decode_a1z26(), decode_morse(), deduce_pair_rule(), extract_acrostic(), _match_decoded_to_options() (+3 more)

### Community 13 - "math_solver.py"
Cohesion: 0.24
Nodes (12): _fmt_num(), _match_value_to_options(), MathVerificationResult, _parse_id_number(), _solve_fencepost(), _solve_geometry(), _solve_linear_mixture(), solve_math_word_deterministically() (+4 more)

### Community 14 - "._run_phase2_solve"
Cohesion: 0.10
Nodes (6): _detect_math_word_risk(), extract_ocr_last_resort_answer(), format_options_line(), _InFlightHandle, _resolve_backup_fields(), _resolve_backup_reason()

### Community 15 - "_make_fake_response"
Cohesion: 0.11
Nodes (28): _make_fake_response(), _make_status_error(), test_alt_reason_guaranteed_and_clean_verified_eco_single(), _side_eff(), _side_effect(), test_balance_calculation_and_flask_routes(), test_eco_smart_circuit_breaker_and_cooldown_fallback(), _fake_pool_create() (+20 more)

### Community 16 - "cli.py"
Cohesion: 0.12
Nodes (8): build_local_url(), format_warmup_banner(), _is_addr_in_use(), _is_wsl_env(), main(), open_browser_best_effort(), resolve_bind_port(), _sanitize_status_codes()

### Community 17 - "prompts.py"
Cohesion: 0.11
Nodes (13): _append_archetype_addenda(), build_ocr_fallback_user_prompt(), build_phonetic_scout_prompt(), build_presolve_system_prompt(), build_presolve_user_prompt(), build_text_quiz_user_prompt(), build_vision_user_prompt(), build_wordplay_seeds_system_prompt() (+5 more)

### Community 18 - "get_model_caps"
Cohesion: 0.07
Nodes (13): calibrate_confidence(), _eco_verifier_for_risk(), _has_concrete_work_title(), _preferred_gemini_flash(), _PreSolveCacheEntry, _format_two(), _usable(), _finalize() (+5 more)

### Community 20 - "get_profile"
Cohesion: 0.13
Nodes (16): default_benchmark_dir(), discover_live_sessions(), _evaluate_items(), has_live_benchmark_data(), init_session_manifest(), _list_session_images(), resolve_live_card_path(), resolve_session_dir() (+8 more)

### Community 21 - "test_riddle_pun_vs_state_scratchpad_determinism_and_stability"
Cohesion: 0.17
Nodes (6): build_riddle_lateral_system_prompt(), test_night_turbo_manual_toggle_vision_exclusion_and_fallback_warning(), test_riddle_pun_vs_state_scratchpad_determinism_and_stability(), _kw_side(), test_wordplay_seed_prewarm_and_compact_joke_caps(), _mock_quiz()

### Community 22 - "CallProgress"
Cohesion: 0.12
Nodes (4): _branch_b_diag(), CallProgress, record_call_start(), record_success()

### Community 23 - "._solve_eco_smart"
Cohesion: 0.14
Nodes (15): _compute_dynamic_partner_grace(), _is_gemini_pro_flash(), _apply_joke_caps(), _arbitrate_risky_survivor(), _drop_pending_partners(), _handle_risky_done(), _harvest_scout_idioms(), _has_unique_phonetic_corroboration() (+7 more)

### Community 24 - "benchmark.py"
Cohesion: 0.22
Nodes (4): _draw_padlock_icon(), _load_font(), _resolve_sans_font_path(), _wrap_text_px()

### Community 26 - "._solve_tri_ensemble"
Cohesion: 0.12
Nodes (20): _classify_punchline_mechanism(), _cancel_pending(), _consume_done(), _finalize_result(), _find_majority(), _format_votes(), _get_pun_auto(), _is_weak_joke_vote() (+12 more)

### Community 28 - "crop_and_encode"
Cohesion: 0.15
Nodes (8): crop_and_encode(), detect_white_card_bounds_py(), _extract_raw_card_and_vision_jpeg(), load_live_session_cards(), load_live_session_items(), _render_sunburst_bg(), run_smoke_test(), test_white_card_cropper_active_and_spectator()

### Community 29 - "create_app"
Cohesion: 0.12
Nodes (20): is_night_turbo_window(), create_app(), balance(), cancel_requests(), config_endpoint(), control_spectator(), _emit_route_log(), events_stream() (+12 more)

### Community 30 - "get_model_spec"
Cohesion: 0.20
Nodes (7): get_model_spec(), _role_prof(), _format_two_votes(), _default_caps_for_model(), get_model_state_snapshot(), ModelRuntimeState, record_hedge()

### Community 31 - "tunnel.py"
Cohesion: 0.16
Nodes (6): resolve_profile_key(), ensure_cloudflared(), _next_retry_delay(), _read_log_tail(), run_cloudflare_tunnel(), _start_tunnel_once()

### Community 32 - "scan_phonetic_puns"
Cohesion: 0.21
Nodes (8): _extract_content_tokens(), generate_reverse_phonetic_forms(), _iter_option_parts(), normalize_en_to_id_phonetic(), _phonetic_similarity(), scan_phonetic_puns(), _weighted_edit_distance(), test_overhaul_pun_math_rescue_morse_and_1stage_settle()

### Community 33 - "reset_model_caps"
Cohesion: 0.07
Nodes (12): reset_model_caps(), test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release(), test_latency_sla_early_salvage_ocr_reuse_and_fast_frontend(), test_niche_local_trivia_inapp_and_luna_uncertain_g35_escalate(), test_phase2_inflight_grace_1400ms_and_math_fast_handoff(), test_ready_no_question_blank_card_blocker_and_chrome_strip(), test_riddle_lateral_routing_eco_qwen_g35_and_punchline_tiebreak(), test_sse_events_endpoint_and_redesigned_ui_invariants() (+4 more)

### Community 34 - "config.py"
Cohesion: 0.11
Nodes (7): is_default_thinking_model(), model_supports_thinking(), model_supports_vision(), resolve_force_ipv4(), _resolve_hard_deadline_sec(), resolve_option_settle_ms(), resolve_transition_settle_ms()

### Community 35 - "Any"
Cohesion: 0.16
Nodes (8): _collect_bidirectional_pun_ctx(), _compute_auto_phonetic_pun(), _extract_positive_phonetic_hits(), _log_pun_scan(), _maybe_apply_phonetic_pun_override(), _merge_epistemic_fields(), _phonetic_scan_matches_letter(), _resolve_authority()

### Community 36 - "run_local.py"
Cohesion: 0.20
Nodes (4): main(), main(), _pick_free_port(), load_api_key()

### Community 37 - "classify_card_risk"
Cohesion: 0.14
Nodes (8): classify_card_risk(), detect_emoji_visual_puzzle(), detect_riddle_joke(), is_joke_riddle(), render_card_zones_overlay(), StructuredCardOCR, test_classify_card_risk_and_ocr_question_extraction(), test_classify_card_risk_excludes_objective_superlatives_and_flags_riddles()

### Community 38 - "numpy"
Cohesion: 0.10
Nodes (23): LayoutCalibration, is_answer_reveal_visual(), classify_visual_screen_state(), count_visual_option_rows(), crop_to_active_phone_viewport(), detect_active_phone_viewport(), detect_option_boxes(), detect_post_quiz_summary_visual() (+15 more)

### Community 39 - "json"
Cohesion: 0.19
Nodes (3): build_standalone_notebook(), main(), serve_app()

### Community 42 - "_prepare_ocr_grayscale"
Cohesion: 0.25
Nodes (4): measure_card_dark_p5(), _prepare_ocr_grayscale(), _prepare_spectator_ocr_gray(), _measure_patch_dark_p5()

### Community 43 - "SumoPodClient"
Cohesion: 0.08
Nodes (33): degrade_model_caps_on_400(), SumoPodClient, test_active_cv_mask_gate_opt_a_anchor_no_tools_haiku_floor_and_dynamic_phase_dot(), test_anthropic_and_multi_provider_request_shaping_and_balanced_json(), test_bidirectional_pun_promo_prewarm_anthropic_jpeg_presolve_typo_and_fraction_solver(), test_cli_warmup_banner_no_leakage_and_local_url_auth(), test_client_keepalive_heartbeat_and_pool(), test_consistent_low_effort_across_turn1_and_turn2() (+25 more)

### Community 44 - "parse_cli_args"
Cohesion: 0.29
Nodes (3): build_parser(), parse_cli_args(), test_cli_arg_parsing_env_defaults_and_clamping()

### Community 45 - "Async Python Patterns Details"
Cohesion: 0.33
Nodes (6): AsyncDatabaseConnection, Async Python Patterns Details, WebSocketServer, Coroutines and Tasks, Async Python Patterns Skill, asyncio Event Loop

### Community 46 - "solver.py"
Cohesion: 0.11
Nodes (16): _canonical_num_token(), _distinctive_content_tokens(), _extract_norm_forms(), match_presolve_to_options(), MatchResult, _parse_spelled_number(), _presolve_answers_equivalent(), PreSolveResult (+8 more)

### Community 49 - "Image"
Cohesion: 0.14
Nodes (8): _cache_blok_soal_ocr(), detect_embedded_graphic(), _find_interior_emoji_component(), is_answer_reveal_card(), _lookup_reusable_blok_soal_ocr(), _needs_multiline_psm(), question_has_embedded_graphic(), question_has_emoji_clusters()

### Community 50 - "Python Design Patterns Skill"
Cohesion: 0.40
Nodes (5): Python Anti-Patterns Review Checklist, Python Anti-Patterns Checklist Skill, Python Design Patterns Details, Python Design Patterns Skill, KISS, SRP, Composition Over Inheritance

### Community 51 - "Kuis Shopee 12.12 Project"
Cohesion: 0.40
Nodes (5): eco_smart Quiz Profile, Epistemic Confidence Calibration, Kuis Shopee 12.12 Project, pay_to_win Quiz Profile, Python Package Dependencies

### Community 52 - ".pre_solve_question"
Cohesion: 0.13
Nodes (5): strip_spectator_banner_text(), normalize_question_for_match(), normalize_question_key(), question_similarity(), token_containment()

### Community 53 - "test_concurrent_phase1_atomic_dedup_and_top_chrome_mask"
Cohesion: 0.22
Nodes (4): test_concurrent_phase1_atomic_dedup_and_top_chrome_mask(), test_fuzzy_presolve_matching_and_concurrent_phase1_dedup(), _slow_presolve(), test_presolve_excludes_q4_eco_hedge_and_phase2_cancels_active()

### Community 54 - "ocr_guard.py"
Cohesion: 0.09
Nodes (12): compute_visual_cache_key(), detect_lang_profile(), detect_tts_lang(), encode_vision_card(), enhance_card_for_vision(), ensure_vit_resolution(), has_tesseract(), normalize_vision_jpeg() (+4 more)

### Community 56 - "Python Resource Management Details"
Cohesion: 0.50
Nodes (4): Python Resource Management Details, ExitStack and AsyncExitStack, Context Managers (__enter__/__exit__), Python Resource Management Skill

### Community 57 - "Python Testing Patterns Skill"
Cohesion: 0.67
Nodes (4): Python Testing Advanced Patterns, Python Testing Patterns Details, Arrange-Act-Assert (AAA) Pattern, Python Testing Patterns Skill

### Community 58 - ".solve_card_image"
Cohesion: 0.14
Nodes (6): normalize_search_mode(), extract_presearch_queries(), extract_question_number(), extract_quoted_spans(), should_presearch(), test_multiline_ocr_quote_extraction()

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

### Community 65 - "build_system_prompt"
Cohesion: 0.29
Nodes (4): build_system_prompt(), extract_partial_stream_answer(), _recover_from_reasoning(), test_reason_first_schema_and_partial_extraction()

### Community 67 - "test_truncation_recovery_lowers_calibrated_confidence"
Cohesion: 0.50
Nodes (3): compute_calibrated_confidence(), test_confidence_calibration(), test_truncation_recovery_lowers_calibrated_confidence()

## Knowledge Gaps
- **54 isolated node(s):** `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks`, `asyncio Event Loop`, `Python Anti-Patterns Review Checklist` (+49 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 582 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **27 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `QuizSolver` connect `QuizSolver` to `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `test_tier_first_math_word_phonetic_pun_override_and_escalated_grace`, `test_core.py`, `._run_phase2_solve`, `_make_fake_response`, `cli.py`, `get_model_caps`, `test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle`, `get_profile`, `test_riddle_pun_vs_state_scratchpad_determinism_and_stability`, `CallProgress`, `._solve_eco_smart`, `._solve_tri_ensemble`, `test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration`, `crop_and_encode`, `create_app`, `scan_phonetic_puns`, `reset_model_caps`, `Any`, `run_local.py`, `json`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`, `SumoPodClient`, `solver.py`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `.pre_solve_cache_lock`, `.pre_solve_question`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `.solve_card_image`, `test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge`, `clear_blok_soal_ocr_cache`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`?**
  _High betweenness centrality (0.110) - this node is a cross-community bridge._
- **Are the 81 inferred relationships involving `QuizSolver` (e.g. with `main()` and `main()`) actually correct?**
  _`QuizSolver` has 81 INFERRED edges - model-reasoned connections that need verification._
- **What connects `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks` to the rest of the system?**
  _54 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap` be split into smaller, more focused modules?**
  _Cohesion score 0.1323529411764706 - nodes in this community are weakly interconnected._
- **Why does `SumoPodClient` connect `SumoPodClient` to `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `test_tier_first_math_word_phonetic_pun_override_and_escalated_grace`, `sumopod_client.py`, `test_core.py`, `QuizSolver`, `Any`, `run_probe_cheap_smart`, `_make_fake_response`, `cli.py`, `test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle`, `test_riddle_pun_vs_state_scratchpad_determinism_and_stability`, `CallProgress`, `test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration`, `create_app`, `scan_phonetic_puns`, `reset_model_caps`, `run_local.py`, `json`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`, `solver.py`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge`, `test_truncation_recovery_lowers_calibrated_confidence`, `test_warmup_pool_handles_read_timeout_and_partial_failures`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`?**
  _High betweenness centrality (0.079) - this node is a cross-community bridge._
- **Are the 92 inferred relationships involving `SumoPodClient` (e.g. with `run_probe_cheap_smart()` and `main()`) actually correct?**
  _`SumoPodClient` has 92 INFERRED edges - model-reasoned connections that need verification._
- **Should `web_search.py` be split into smaller, more focused modules?**
  _Cohesion score 0.07171717171717172 - nodes in this community are weakly interconnected._