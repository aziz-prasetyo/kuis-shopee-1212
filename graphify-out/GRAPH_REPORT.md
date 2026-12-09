# Graph Report - kuis-shopee-1212  (2026-12-09)

## Corpus Check
- 27 files · ~174,957 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 3, .example 1, .ipynb 1)

## Summary
- 1369 nodes · 3635 edges · 89 communities (54 shown, 35 thin omitted)
- Extraction: 85% EXTRACTED · 15% INFERRED · 0% AMBIGUOUS · INFERRED: 558 edges (avg confidence: 0.89)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `d8413db0`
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
- .warmup_pool
- run_probe_cheap_smart
- solve_cipher_deterministically
- math_solver.py
- _InFlightHandle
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
- Any
- ._solve_tri_ensemble
- test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration
- crop_and_encode
- create_app
- CallProgress
- tunnel.py
- scan_phonetic_puns
- reset_model_caps
- config.py
- server.py
- run_local.py
- detect_riddle_joke
- numpy
- json
- test_phase2_single_flight_dedup_coalesces_concurrent_calls
- QuizEventBus
- is_colab
- SumoPodClient
- parse_cli_args
- Async Python Patterns Details
- solver.py
- test_eco_smart_solo_hedge_verify_and_risky_dual_routing
- is_answer_reveal_card
- Python Design Patterns Skill
- Kuis Shopee 12.12 Project
- .solve_card_image
- test_concurrent_phase1_atomic_dedup_and_top_chrome_mask
- ocr_guard.py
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
- test_latency_sla_early_salvage_ocr_reuse_and_fast_frontend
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
- ModelCapabilities
- test_warmup_pool_handles_read_timeout_and_partial_failures
- test_tri_ensemble_early_lock_2_of_3_cancels_third
- record_failover

## God Nodes (most connected - your core abstractions)
1. `QuizSolver` - 130 edges
2. `SumoPodClient` - 121 edges
3. `reset_model_caps()` - 71 edges
4. `_make_dummy_jpeg_bytes()` - 66 edges
5. `extract_structured_card_ocr()` - 46 edges
6. `create_app()` - 45 edges
7. `_make_fake_response()` - 42 edges
8. `get_model_caps()` - 37 edges
9. `render_synthetic_shopee_screen()` - 34 edges
10. `CallProgress` - 34 edges

## Surprising Connections (you probably didn't know these)
- `run_probe_cheap_smart()` --uses--> `CallProgress`  [INFERRED]
  scripts/probe_cheap_smart.py → src/quiz_assistant/sumopod_client.py
- `run_probe_cheap_smart()` --uses--> `SumoPodClient`  [INFERRED]
  scripts/probe_cheap_smart.py → src/quiz_assistant/sumopod_client.py
- `main()` --uses--> `QuizSolver`  [INFERRED]
  scripts/run_benchmark.py → src/quiz_assistant/solver.py
- `main()` --uses--> `SumoPodClient`  [INFERRED]
  scripts/run_benchmark.py → src/quiz_assistant/sumopod_client.py
- `main()` --uses--> `QuizSolver`  [INFERRED]
  scripts/run_local.py → src/quiz_assistant/solver.py

## Import Cycles
- None detected.

## Communities (89 total, 35 thin omitted)

### Community 0 - "test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap"
Cohesion: 0.13
Nodes (8): format_calibration_audit_lines(), format_cost_summary_line(), print_benchmark_table(), print_grand_total_scoreboard(), test_benchmark_cost_summary_handles_balances_and_none(), test_benchmark_summary_reports_hedge_counts(), test_grand_total_eco_smart_columns_and_calibration_audit(), test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap()

### Community 1 - "web_search.py"
Cohesion: 0.07
Nodes (20): _run_bg(), _clean_text(), filter_relevant_results(), format_compact_snippets(), _is_lyrics_or_music_query(), is_source_ssl_disabled(), _is_ssl_error(), _is_word_or_idiom_query() (+12 more)

### Community 2 - "frame_stability.py"
Cohesion: 0.09
Nodes (9): analyze_masked_card_frame(), _build_interior_masks(), grid_diff(), luma_grid_diff(), _mask_has_cells(), MaskedFrameStabilityTracker, min_shifted_grid_diff(), _to_rgb_image() (+1 more)

### Community 3 - "test_tier_first_math_word_phonetic_pun_override_and_escalated_grace"
Cohesion: 0.13
Nodes (5): find_bilingual_phonetic_pun_matches(), find_bilingual_phonetic_pun_scored(), normalize_english_to_id_phonetic(), _normalize_id_option_word(), test_tier_first_math_word_phonetic_pun_override_and_escalated_grace()

### Community 4 - "re"
Cohesion: 0.07
Nodes (26): classify_card_risk(), classify_ocr_text(), _clean_leading_option_artifacts(), _clean_ocr_lines(), detect_card_phase(), detect_emoji_visual_puzzle(), detect_lang_profile(), detect_tts_lang() (+18 more)

### Community 5 - "sumopod_client.py"
Cohesion: 0.10
Nodes (26): _extract_balanced_json_object(), _extract_numeric_field(), extract_partial_stream_answer(), _flatten_reasoning_text(), _normalize_aliases(), _normalize_alt_letter(), _normalize_idiom_variants(), _normalize_phonetic_scan() (+18 more)

### Community 6 - "Image"
Cohesion: 0.09
Nodes (13): _clean_foreground_specks(), get_ocr_engine(), has_tesseract(), OCRGuardEngine, _run_one(), _pad_white_border(), PersistentTesseract, _prepare_spectator_ocr_gray() (+5 more)

### Community 7 - "test_core.py"
Cohesion: 0.05
Nodes (29): render_synthetic_shopee_screen(), _build_synthetic_1080x2400_fixture(), _make_blurry_four_pill_card(), _render_question_only_screen(), test_black_bar_auto_trim_pillarbox_letterbox_and_ui_hook(), test_early_return_quorum_cuts_off_slow_ddgs(), test_expanded_option_dependent_deferral_and_solved_dedup(), _full_create() (+21 more)

### Community 8 - "evaluateQuestionLock"
Cohesion: 0.07
Nodes (34): analyzeCardFrame, applyOverlayBox, detectActivePhoneViewport, detectWhiteCardBounds, _drawZoneBox, enterWaitingNextQuestion, evaluateOptionsRevealLock, evaluateQuestionLock (+26 more)

### Community 9 - "QuizSolver"
Cohesion: 0.07
Nodes (22): QuizSolver, _make_dummy_jpeg_bytes(), _render_answer_reveal_screen(), test_answer_reveal_card_and_waiting_next_question_lifecycle(), test_blue_selection_vs_answer_key_reveal_and_pill_stillness(), test_cipher_solver_emoji_lyric_translation_joke_pop_culture_and_opt_dep(), test_eco_smart_zero_overhead_and_adaptive_escalate(), test_emergency_rescue_promotes_high_logic_over_low_guess_survivor() (+14 more)

### Community 11 - "run_probe_cheap_smart"
Cohesion: 0.26
Nodes (6): _estimate_card_cost(), fetch_live_model_ids(), load_cheap_smart_cards(), main(), resolve_live_model_id(), run_probe_cheap_smart()

### Community 12 - "solve_cipher_deterministically"
Cohesion: 0.14
Nodes (11): atbash_transform(), caesar_transform(), CipherResult, decode_a1z26(), decode_morse(), deduce_pair_rule(), extract_acrostic(), _match_decoded_to_options() (+3 more)

### Community 13 - "math_solver.py"
Cohesion: 0.24
Nodes (12): _fmt_num(), _match_value_to_options(), MathVerificationResult, _parse_id_number(), _solve_fencepost(), _solve_geometry(), _solve_linear_mixture(), solve_math_word_deterministically() (+4 more)

### Community 15 - "_make_fake_response"
Cohesion: 0.09
Nodes (34): _make_fake_response(), _make_status_error(), test_alt_reason_guaranteed_and_clean_verified_eco_single(), _side_eff(), test_anthropic_and_multi_provider_request_shaping_and_balanced_json(), _side_effect(), test_balance_calculation_and_flask_routes(), test_eco_smart_circuit_breaker_and_cooldown_fallback() (+26 more)

### Community 16 - "cli.py"
Cohesion: 0.12
Nodes (8): build_local_url(), format_warmup_banner(), _is_addr_in_use(), _is_wsl_env(), main(), open_browser_best_effort(), resolve_bind_port(), _sanitize_status_codes()

### Community 17 - "prompts.py"
Cohesion: 0.11
Nodes (14): _append_archetype_addenda(), build_ocr_fallback_user_prompt(), build_phonetic_scout_prompt(), build_presolve_system_prompt(), build_presolve_user_prompt(), build_system_prompt(), build_text_quiz_user_prompt(), build_vision_user_prompt() (+6 more)

### Community 18 - "get_model_caps"
Cohesion: 0.08
Nodes (12): _eco_verifier_for_risk(), _preferred_gemini_flash(), _presolve_answers_equivalent(), _PreSolveCacheEntry, _format_two(), _usable(), _finalize(), _find_agreement() (+4 more)

### Community 20 - "get_profile"
Cohesion: 0.17
Nodes (11): default_benchmark_dir(), discover_live_sessions(), has_live_benchmark_data(), init_session_manifest(), _list_session_images(), resolve_session_dir(), run_dual_benchmark(), run_live_session() (+3 more)

### Community 21 - "test_riddle_pun_vs_state_scratchpad_determinism_and_stability"
Cohesion: 0.17
Nodes (6): build_riddle_lateral_system_prompt(), test_night_turbo_manual_toggle_vision_exclusion_and_fallback_warning(), test_riddle_pun_vs_state_scratchpad_determinism_and_stability(), _kw_side(), test_wordplay_seed_prewarm_and_compact_joke_caps(), _mock_quiz()

### Community 22 - "CallProgress"
Cohesion: 0.15
Nodes (4): build_wordplay_seeds_system_prompt(), _branch_b_diag(), record_call_start(), record_success()

### Community 23 - "._solve_eco_smart"
Cohesion: 0.07
Nodes (25): get_model_spec(), _compute_dynamic_partner_grace(), _is_gemini_pro_flash(), _role_prof(), _apply_joke_caps(), _arbitrate_risky_survivor(), _drop_pending_partners(), _format_two_votes() (+17 more)

### Community 24 - "benchmark.py"
Cohesion: 0.16
Nodes (5): _draw_padlock_icon(), _load_font(), resolve_live_card_path(), _resolve_sans_font_path(), _wrap_text_px()

### Community 25 - "Any"
Cohesion: 0.24
Nodes (5): compute_stability_report(), print_stability_report(), run_set_b(), run_smoke_test(), _summarize_dry_run_rows()

### Community 26 - "._solve_tri_ensemble"
Cohesion: 0.11
Nodes (20): _classify_punchline_mechanism(), _extract_positive_phonetic_hits(), _maybe_apply_phonetic_pun_override(), _phonetic_scan_matches_letter(), _cancel_pending(), _finalize_result(), _find_majority(), _format_votes() (+12 more)

### Community 28 - "crop_and_encode"
Cohesion: 0.17
Nodes (8): crop_and_encode(), detect_white_card_bounds_py(), _evaluate_items(), _extract_raw_card_and_vision_jpeg(), _render_sunburst_bg(), render_card_zones_overlay(), StructuredCardOCR, test_white_card_cropper_active_and_spectator()

### Community 29 - "create_app"
Cohesion: 0.13
Nodes (20): is_night_turbo_window(), create_app(), balance(), cancel_requests(), config_endpoint(), control_spectator(), _emit_route_log(), events_stream() (+12 more)

### Community 30 - "CallProgress"
Cohesion: 0.16
Nodes (6): _as_dict(), CallProgress, extract_completion_parts(), _get_field(), _normalize_tool_calls(), model_dump()

### Community 31 - "tunnel.py"
Cohesion: 0.18
Nodes (5): ensure_cloudflared(), _next_retry_delay(), _read_log_tail(), run_cloudflare_tunnel(), _start_tunnel_once()

### Community 32 - "scan_phonetic_puns"
Cohesion: 0.13
Nodes (12): _extract_content_tokens(), generate_reverse_phonetic_forms(), _iter_option_parts(), normalize_en_to_id_phonetic(), _phonetic_similarity(), scan_phonetic_puns(), _weighted_edit_distance(), _collect_bidirectional_pun_ctx() (+4 more)

### Community 33 - "reset_model_caps"
Cohesion: 0.08
Nodes (12): reset_model_caps(), test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release(), test_footer_alignment_universal_stall_breaker_text_fallback_stopwords_and_autolock(), test_joke_safety_hedge_at_4s_rescue_and_authority_preference(), test_ready_no_question_blank_card_blocker_and_chrome_strip(), test_riddle_joke_deferral_prompt_and_both_profile_escalation(), test_riddle_lateral_routing_eco_qwen_g35_and_punchline_tiebreak(), test_sse_events_endpoint_and_redesigned_ui_invariants() (+4 more)

### Community 34 - "config.py"
Cohesion: 0.14
Nodes (6): is_default_thinking_model(), model_supports_thinking(), model_supports_vision(), resolve_force_ipv4(), _resolve_hard_deadline_sec(), resolve_option_settle_ms()

### Community 36 - "run_local.py"
Cohesion: 0.20
Nodes (4): main(), main(), _pick_free_port(), load_api_key()

### Community 38 - "numpy"
Cohesion: 0.09
Nodes (24): LayoutCalibration, is_answer_reveal_visual(), classify_visual_screen_state(), count_visual_option_rows(), crop_to_active_phone_viewport(), detect_active_phone_viewport(), detect_option_boxes(), detect_post_quiz_summary_visual() (+16 more)

### Community 39 - "json"
Cohesion: 0.24
Nodes (4): build_standalone_notebook(), main(), load_live_session_cards(), load_live_session_items()

### Community 43 - "SumoPodClient"
Cohesion: 0.10
Nodes (28): degrade_model_caps_on_400(), SumoPodClient, test_active_cv_mask_gate_opt_a_anchor_no_tools_haiku_floor_and_dynamic_phase_dot(), test_bidirectional_pun_promo_prewarm_anthropic_jpeg_presolve_typo_and_fraction_solver(), test_cli_warmup_banner_no_leakage_and_local_url_auth(), test_client_keepalive_heartbeat_and_pool(), test_consistent_low_effort_across_turn1_and_turn2(), test_dashscope_param_mutual_exclusion_starvation_guard_and_joke_hedge_fresh_socket() (+20 more)

### Community 44 - "parse_cli_args"
Cohesion: 0.22
Nodes (4): build_parser(), parse_cli_args(), resolve_profile_key(), test_cli_arg_parsing_env_defaults_and_clamping()

### Community 45 - "Async Python Patterns Details"
Cohesion: 0.33
Nodes (6): AsyncDatabaseConnection, Async Python Patterns Details, WebSocketServer, Coroutines and Tasks, Async Python Patterns Skill, asyncio Event Loop

### Community 46 - "solver.py"
Cohesion: 0.07
Nodes (22): _detect_math_word_risk(), extract_question_number(), calibrate_confidence(), _canonical_num_token(), _distinctive_content_tokens(), _extract_norm_forms(), _has_concrete_work_title(), match_presolve_to_options() (+14 more)

### Community 49 - "is_answer_reveal_card"
Cohesion: 0.40
Nodes (3): classify_non_quiz_screen(), is_answer_reveal_card(), test_post_quiz_ended_blue_summary_card_and_chrome_cues()

### Community 50 - "Python Design Patterns Skill"
Cohesion: 0.40
Nodes (5): Python Anti-Patterns Review Checklist, Python Anti-Patterns Checklist Skill, Python Design Patterns Details, Python Design Patterns Skill, KISS, SRP, Composition Over Inheritance

### Community 51 - "Kuis Shopee 12.12 Project"
Cohesion: 0.40
Nodes (5): eco_smart Quiz Profile, Epistemic Confidence Calibration, Kuis Shopee 12.12 Project, pay_to_win Quiz Profile, Python Package Dependencies

### Community 52 - ".solve_card_image"
Cohesion: 0.07
Nodes (11): normalize_search_mode(), is_option_dependent_question(), strip_spectator_banner_text(), extract_ocr_last_resort_answer(), format_options_line(), normalize_question_for_match(), normalize_question_key(), question_similarity() (+3 more)

### Community 53 - "test_concurrent_phase1_atomic_dedup_and_top_chrome_mask"
Cohesion: 0.22
Nodes (4): test_concurrent_phase1_atomic_dedup_and_top_chrome_mask(), test_fuzzy_presolve_matching_and_concurrent_phase1_dedup(), _slow_presolve(), test_presolve_excludes_q4_eco_hedge_and_phase2_cancels_active()

### Community 54 - "ocr_guard.py"
Cohesion: 0.07
Nodes (23): _cache_blok_soal_ocr(), compute_visual_cache_key(), detect_embedded_graphic(), _detect_leading_option_badge(), encode_vision_card(), enhance_card_for_vision(), ensure_vit_resolution(), extract_high_contrast_text() (+15 more)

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

### Community 67 - "test_truncation_recovery_lowers_calibrated_confidence"
Cohesion: 0.50
Nodes (3): compute_calibrated_confidence(), test_confidence_calibration(), test_truncation_recovery_lowers_calibrated_confidence()

## Knowledge Gaps
- **54 isolated node(s):** `quiz-assistant`, `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks`, `asyncio Event Loop` (+49 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 582 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **35 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `QuizSolver` connect `QuizSolver` to `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `web_search.py`, `test_tier_first_math_word_phonetic_pun_override_and_escalated_grace`, `test_core.py`, `_InFlightHandle`, `_make_fake_response`, `cli.py`, `get_model_caps`, `test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle`, `get_profile`, `test_riddle_pun_vs_state_scratchpad_determinism_and_stability`, `._solve_eco_smart`, `benchmark.py`, `Any`, `._solve_tri_ensemble`, `test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration`, `crop_and_encode`, `create_app`, `CallProgress`, `scan_phonetic_puns`, `reset_model_caps`, `server.py`, `run_local.py`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`, `SumoPodClient`, `solver.py`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `.pre_solve_cache_lock`, `.solve_card_image`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `test_latency_sla_early_salvage_ocr_reuse_and_fast_frontend`, `test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge`, `clear_blok_soal_ocr_cache`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`?**
  _High betweenness centrality (0.101) - this node is a cross-community bridge._
- **Are the 81 inferred relationships involving `QuizSolver` (e.g. with `main()` and `main()`) actually correct?**
  _`QuizSolver` has 81 INFERRED edges - model-reasoned connections that need verification._
- **What connects `quiz-assistant`, `AsyncDatabaseConnection`, `WebSocketServer` to the rest of the system?**
  _54 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap` be split into smaller, more focused modules?**
  _Cohesion score 0.1323529411764706 - nodes in this community are weakly interconnected._
- **Why does `SumoPodClient` connect `SumoPodClient` to `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `test_tier_first_math_word_phonetic_pun_override_and_escalated_grace`, `sumopod_client.py`, `test_core.py`, `QuizSolver`, `.warmup_pool`, `run_probe_cheap_smart`, `_make_fake_response`, `cli.py`, `test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle`, `test_riddle_pun_vs_state_scratchpad_determinism_and_stability`, `CallProgress`, `test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration`, `create_app`, `CallProgress`, `scan_phonetic_puns`, `reset_model_caps`, `server.py`, `run_local.py`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`, `solver.py`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `.solve_card_image`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `test_latency_sla_early_salvage_ocr_reuse_and_fast_frontend`, `test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge`, `test_truncation_recovery_lowers_calibrated_confidence`, `test_warmup_pool_handles_read_timeout_and_partial_failures`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`, `.set_event_hook`?**
  _High betweenness centrality (0.060) - this node is a cross-community bridge._
- **Are the 92 inferred relationships involving `SumoPodClient` (e.g. with `run_probe_cheap_smart()` and `main()`) actually correct?**
  _`SumoPodClient` has 92 INFERRED edges - model-reasoned connections that need verification._
- **Should `web_search.py` be split into smaller, more focused modules?**
  _Cohesion score 0.07171717171717172 - nodes in this community are weakly interconnected._