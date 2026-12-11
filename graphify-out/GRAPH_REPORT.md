# Graph Report - kuis-shopee-1212  (2026-12-11)

## Corpus Check
- 28 files · ~194,543 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 3, .example 1, .ipynb 1)

## Summary
- 1577 nodes · 3929 edges · 83 communities (62 shown, 21 thin omitted)
- Extraction: 83% EXTRACTED · 17% INFERRED · 0% AMBIGUOUS · INFERRED: 655 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `9c0c19c2`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- get_profile
- Frontend UI & Frame Pipeline
- test_tri_ensemble_early_lock_2_of_3_cancels_third
- screen_layout.py
- Synthetic UI Test Suite
- QuizSolver
- ocr_guard.py
- SumoPodClient
- Web Search & Snippets
- .solve_card_image
- detect_card_phase
- TwoPhaseCardStateMachine
- sumopod_client.py
- JSON & Stream Recovery
- _make_fake_response
- _resolve_authority
- tunnel.py
- Libtesseract OCR Pool
- CallProgress
- Flask Waitress Server App
- Quiz Prompt Templates
- Model Routing & Partner Grace
- solver.py
- test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified
- create_app
- encode_vision_card
- test_eco_smart_solo_hedge_verify_and_risky_dual_routing
- extract_structured_card_ocr
- main
- ._solve_tri_ensemble
- test_tier_first_math_word_phonetic_pun_override_and_escalated_grace
- .tap_option
- server.py
- resolve_force_ipv4
- Pay-to-Win Arbiter Tests
- SSE Quiz Event Bus
- run_probe_cheap_smart
- benchmark.py
- server.py
- solve_cipher_deterministically
- .warmup_pool
- CallProgress
- test_latency_sla_early_salvage_ocr_reuse_and_fast_frontend
- reset_model_caps
- Graphify Agent Instructions
- Async Python Skill Patterns
- math_solver.py
- get_model_spec
- Python Architecture & Anti-Patterns
- Shopee Quiz Profiles & Calibration
- print_grand_total_scoreboard
- scan_phonetic_puns
- test_concurrent_phase1_atomic_dedup_and_top_chrome_mask
- Python Resource Cleanup Patterns
- Pytest AAA Patterns
- numpy
- Python Type Safety Protocols
- Tailwind Design System Docs
- Frontend Design Skill
- Python Configuration Settings
- Python Error Handling Patterns
- Python Performance Optimization
- test_fast_adb_monkey_reason_first_acrostic_practice_cv_and_stacked_ui
- crop_and_encode
- test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot
- Python Project Structure Docs
- Flask Python Skill
- Python Code Style Standards
- Smart OCR Skill
- Quiz Assistant Package Root
- resolve_transition_settle_ms
- extract_presearch_queries
- test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap
- test_phase2_single_flight_dedup_coalesces_concurrent_calls
- calibrate_confidence
- test_wikimedia_html_stripping_and_user_agent
- test_warmup_pool_handles_read_timeout_and_partial_failures
- test_truncation_recovery_lowers_calibrated_confidence
- test_explicit_badge_no_shift_upward_retry_and_duplicate_option_gate
- run_local.py
- json

## God Nodes (most connected - your core abstractions)
1. `SumoPodClient` - 128 edges
2. `QuizSolver` - 91 edges
3. `reset_model_caps()` - 73 edges
4. `_make_dummy_jpeg_bytes()` - 66 edges
5. `create_app()` - 55 edges
6. `extract_structured_card_ocr()` - 47 edges
7. `_make_fake_response()` - 42 edges
8. `get_model_caps()` - 39 edges
9. `AdbClicker` - 36 edges
10. `CallProgress` - 34 edges

## Surprising Connections (you probably didn't know these)
- `_as_dict()` --indirect_call--> `model_dump()`  [INFERRED]
  src/quiz_assistant/sumopod_client.py → tests/test_core.py
- `_with_header_and_chat_noise()` --calls--> `render_synthetic_shopee_screen()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/benchmark.py
- `test_parse_quiz_response_variants()` --calls--> `parse_quiz_response()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/sumopod_client.py
- `test_extract_completion_parts_defensive()` --calls--> `extract_completion_parts()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/sumopod_client.py
- `test_isolated_capability_degradation_on_400()` --calls--> `get_model_caps()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/sumopod_client.py

## Import Cycles
- None detected.

## Communities (83 total, 21 thin omitted)

### Community 0 - "get_profile"
Cohesion: 0.15
Nodes (16): default_benchmark_dir(), discover_live_sessions(), _evaluate_items(), has_live_benchmark_data(), _list_session_images(), print_benchmark_table(), resolve_session_dir(), run_dual_benchmark() (+8 more)

### Community 1 - "Frontend UI & Frame Pipeline"
Cohesion: 0.05
Nodes (71): analyzeCardFrame(), Main High-Contrast Answer Hero Card, appendTerminalLog(), applyOverlayBox(), Frontend Session & Card State Machine, connectEventStream() SSE Client, detectActivePhoneViewport(), detectWhiteCardBounds() (+63 more)

### Community 2 - "test_tri_ensemble_early_lock_2_of_3_cancels_third"
Cohesion: 0.17
Nodes (8): test_anthropic_and_multi_provider_request_shaping_and_balanced_json(), _side_effect(), test_isolated_capability_degradation_on_400(), _side_effect(), test_tri_ensemble_early_lock_2_of_3_cancels_third(), _side_effect(), test_tri_ensemble_tie_breaker_majority(), _side_effect()

### Community 3 - "screen_layout.py"
Cohesion: 0.07
Nodes (29): LayoutCalibration, is_answer_reveal_visual(), classify_visual_screen_state(), count_visual_option_rows(), crop_to_active_phone_viewport(), detect_active_phone_viewport(), detect_active_phone_viewport_with_frame(), detect_option_boxes() (+21 more)

### Community 4 - "Synthetic UI Test Suite"
Cohesion: 0.04
Nodes (31): render_synthetic_shopee_screen(), _build_synthetic_1080x2400_fixture(), _make_blurry_four_pill_card(), _render_answer_reveal_screen(), _render_question_only_screen(), test_answer_reveal_card_and_waiting_next_question_lifecycle(), test_black_bar_auto_trim_pillarbox_letterbox_and_ui_hook(), test_blue_selection_vs_answer_key_reveal_and_pill_stillness() (+23 more)

### Community 5 - "QuizSolver"
Cohesion: 0.07
Nodes (13): QuizSolver, test_balance_calculation_and_flask_routes(), test_expanded_option_dependent_deferral_and_solved_dedup(), _full_create(), test_proactive_presearch_and_1_turn_vision(), _vision_once(), test_riddle_joke_deferral_prompt_and_both_profile_escalation(), test_sse_events_endpoint_and_redesigned_ui_invariants() (+5 more)

### Community 6 - "ocr_guard.py"
Cohesion: 0.06
Nodes (17): _cache_question_block_ocr(), compute_visual_cache_key(), detect_embedded_graphic(), detect_lang_profile(), detect_riddle_joke(), detect_tts_lang(), _find_interior_emoji_component(), has_tesseract() (+9 more)

### Community 7 - "SumoPodClient"
Cohesion: 0.09
Nodes (25): create_app(), balance(), get_model_caps(), SumoPodClient, test_active_cv_mask_gate_opt_a_anchor_no_tools_haiku_floor_and_dynamic_phase_dot(), _capture_p2w_riddle(), test_cli_warmup_banner_no_leakage_and_local_url_auth(), test_client_keepalive_heartbeat_and_pool() (+17 more)

### Community 8 - "Web Search & Snippets"
Cohesion: 0.08
Nodes (19): _clean_text(), filter_relevant_results(), format_compact_snippets(), _is_lyrics_or_music_query(), is_source_ssl_disabled(), _is_ssl_error(), _is_word_or_idiom_query(), _rank_and_dedup() (+11 more)

### Community 9 - ".solve_card_image"
Cohesion: 0.07
Nodes (12): normalize_search_mode(), is_lyric_fill_in_blank(), is_option_dependent_question(), is_standalone_presolvable_riddle(), strip_spectator_banner_text(), extract_ocr_last_resort_answer(), format_options_line(), normalize_question_for_match() (+4 more)

### Community 10 - "detect_card_phase"
Cohesion: 0.08
Nodes (23): classify_card_risk(), classify_non_quiz_screen(), _clean_leading_option_artifacts(), clean_ocr_edge_artifacts(), detect_card_phase(), detect_emoji_visual_puzzle(), _detect_math_word_risk(), extract_ocr_options() (+15 more)

### Community 11 - "TwoPhaseCardStateMachine"
Cohesion: 0.13
Nodes (4): analyze_masked_card_frame(), MaskedFrameStabilityTracker, _to_rgb_image(), TwoPhaseCardStateMachine

### Community 12 - "sumopod_client.py"
Cohesion: 0.11
Nodes (9): model_supports_vision(), _default_caps_for_model(), get_model_state_snapshot(), ModelCapabilities, ModelRuntimeState, record_call_start(), record_failover(), record_hedge() (+1 more)

### Community 13 - "JSON & Stream Recovery"
Cohesion: 0.10
Nodes (26): _extract_balanced_json_object(), _extract_numeric_field(), extract_partial_stream_answer(), _flatten_reasoning_text(), _normalize_aliases(), _normalize_alt_letter(), _normalize_idiom_variants(), _normalize_phonetic_scan() (+18 more)

### Community 14 - "_make_fake_response"
Cohesion: 0.10
Nodes (31): _make_fake_response(), model_dump(), _make_status_error(), test_alt_reason_guaranteed_and_clean_verified_eco_single(), _side_eff(), test_consistent_low_effort_across_turn1_and_turn2(), test_default_json_object_and_prompt_cache_stability(), test_eco_smart_circuit_breaker_and_cooldown_fallback() (+23 more)

### Community 15 - "_resolve_authority"
Cohesion: 0.15
Nodes (9): _collect_bidirectional_pun_ctx(), _compute_auto_phonetic_pun(), _extract_positive_phonetic_hits(), _log_pun_scan(), _maybe_apply_phonetic_pun_override(), _merge_epistemic_fields(), _phonetic_scan_matches_letter(), _has_unique_phonetic_corroboration() (+1 more)

### Community 16 - "tunnel.py"
Cohesion: 0.13
Nodes (7): _resolve_monkey_port(), resolve_profile_key(), ensure_cloudflared(), _next_retry_delay(), _read_log_tail(), run_cloudflare_tunnel(), _start_tunnel_once()

### Community 17 - "Libtesseract OCR Pool"
Cohesion: 0.09
Nodes (13): _clean_foreground_specks(), find_option_badge_right_x(), get_ocr_engine(), is_valid_ocr_crop(), OCRGuardEngine, _run_one(), _pad_white_border(), PersistentTesseract (+5 more)

### Community 18 - "CallProgress"
Cohesion: 0.13
Nodes (5): build_wordplay_seeds_system_prompt(), _branch_b_diag(), degrade_model_caps_on_400(), _parse_web_search_query(), record_success()

### Community 19 - "Flask Waitress Server App"
Cohesion: 0.12
Nodes (8): build_local_url(), format_warmup_banner(), _is_addr_in_use(), _is_wsl_env(), main(), open_browser_best_effort(), resolve_bind_port(), _sanitize_status_codes()

### Community 20 - "Quiz Prompt Templates"
Cohesion: 0.08
Nodes (19): is_default_thinking_model(), model_supports_thinking(), _append_archetype_addenda(), build_ocr_fallback_user_prompt(), build_presolve_system_prompt(), build_presolve_user_prompt(), build_riddle_lateral_system_prompt(), build_system_prompt() (+11 more)

### Community 21 - "Model Routing & Partner Grace"
Cohesion: 0.11
Nodes (15): _compute_dynamic_partner_grace(), _is_gemini_pro_flash(), _abort_branch_b_all(), _apply_joke_caps(), _arbitrate_risky_survivor(), _drop_pending_partners(), _handle_risky_done(), _harvest_scout_idioms() (+7 more)

### Community 22 - "solver.py"
Cohesion: 0.06
Nodes (24): clear_question_block_ocr_cache(), extract_question_number(), build_phonetic_scout_prompt(), arithmetic_mismatch_needs_vision(), _canonical_num_token(), _distinctive_content_tokens(), _extract_norm_forms(), has_arithmetic_operator() (+16 more)

### Community 23 - "test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified"
Cohesion: 0.07
Nodes (4): test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified(), _fake_popen(), test_task1234_spectator_pill_adb_daemon_lite_presolve_and_ocr_crop(), test_windows_adb_exec_bypass_broken_pipe_shutdown_and_ui_badge()

### Community 24 - "create_app"
Cohesion: 0.13
Nodes (24): is_night_turbo_window(), adb_status(), adb_tap(), cancel_requests(), config_endpoint(), control_spectator(), _emit_route_log(), events_stream() (+16 more)

### Community 25 - "encode_vision_card"
Cohesion: 0.22
Nodes (6): encode_vision_card(), enhance_card_for_vision(), ensure_vit_resolution(), normalize_vision_jpeg(), _stretch_card_levels_arr(), test_deepseek_vit_resolution_alignment()

### Community 27 - "extract_structured_card_ocr"
Cohesion: 0.14
Nodes (11): classify_ocr_text(), _clean_ocr_lines(), _detect_leading_option_badge(), extract_high_contrast_text(), extract_structured_card_ocr(), has_valid_four_options(), measure_card_dark_p5(), _prepare_ocr_grayscale() (+3 more)

### Community 28 - "main"
Cohesion: 0.29
Nodes (4): main(), compute_stability_report(), init_session_manifest(), print_stability_report()

### Community 29 - "._solve_tri_ensemble"
Cohesion: 0.11
Nodes (17): _classify_punchline_mechanism(), _InFlightHandle, _cancel_pending(), _finalize_result(), _find_majority(), _format_votes(), _get_pun_auto(), _is_weak_joke_vote() (+9 more)

### Community 30 - "test_tier_first_math_word_phonetic_pun_override_and_escalated_grace"
Cohesion: 0.13
Nodes (5): find_bilingual_phonetic_pun_matches(), find_bilingual_phonetic_pun_scored(), normalize_english_to_id_phonetic(), _normalize_id_option_word(), test_tier_first_math_word_phonetic_pun_override_and_escalated_grace()

### Community 32 - "server.py"
Cohesion: 0.17
Nodes (5): is_colab(), load_api_key(), resolve_force_ipv4(), _resolve_hard_deadline_sec(), resolve_option_settle_ms()

### Community 36 - "run_probe_cheap_smart"
Cohesion: 0.14
Nodes (7): _estimate_card_cost(), fetch_live_model_ids(), load_cheap_smart_cards(), main(), resolve_live_model_id(), run_probe_cheap_smart(), resolve_live_card_path()

### Community 37 - "benchmark.py"
Cohesion: 0.19
Nodes (4): _draw_padlock_icon(), _load_font(), _resolve_sans_font_path(), _wrap_text_px()

### Community 38 - "server.py"
Cohesion: 0.18
Nodes (4): get_adb_status(), get_default_adb_clicker(), tap_option(), serve_app()

### Community 39 - "solve_cipher_deterministically"
Cohesion: 0.13
Nodes (11): atbash_transform(), caesar_transform(), CipherResult, decode_a1z26(), decode_morse(), deduce_pair_rule(), extract_acrostic(), _match_decoded_to_options() (+3 more)

### Community 41 - "CallProgress"
Cohesion: 0.10
Nodes (7): _as_dict(), CallProgress, extract_completion_parts(), _get_field(), _normalize_tool_calls(), SoftDeadlineExceeded, test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle()

### Community 43 - "reset_model_caps"
Cohesion: 0.05
Nodes (29): reset_model_caps(), _make_dummy_jpeg_bytes(), test_bidirectional_pun_promo_prewarm_anthropic_jpeg_presolve_typo_and_fraction_solver(), test_cipher_solver_emoji_lyric_translation_joke_pop_culture_and_opt_dep(), test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge(), test_eco_smart_zero_overhead_and_adaptive_escalate(), test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release(), test_emergency_rescue_promotes_high_logic_over_low_guess_survivor() (+21 more)

### Community 44 - "Graphify Agent Instructions"
Cohesion: 0.33
Nodes (7): graphify-out/graph.json, graphify-out/GRAPH_REPORT.md, graphify, graphify CLI Commands, graphify-out/ Knowledge Graph, Subagent Graph-First Rule, graphify-out/wiki/index.md

### Community 45 - "Async Python Skill Patterns"
Cohesion: 0.33
Nodes (6): AsyncDatabaseConnection, Async Python Patterns Details, WebSocketServer, Coroutines and Tasks, Async Python Patterns Skill, asyncio Event Loop

### Community 46 - "math_solver.py"
Cohesion: 0.24
Nodes (12): _fmt_num(), _match_value_to_options(), MathVerificationResult, _parse_id_number(), _solve_fencepost(), _solve_geometry(), _solve_linear_mixture(), solve_math_word_deterministically() (+4 more)

### Community 47 - "get_model_spec"
Cohesion: 0.08
Nodes (16): get_model_spec(), _eco_verifier_for_risk(), _preferred_gemini_flash(), _PreSolveCacheEntry, _format_two(), _role_prof(), _usable(), _finalize() (+8 more)

### Community 48 - "Python Architecture & Anti-Patterns"
Cohesion: 0.40
Nodes (5): Python Anti-Patterns Review Checklist, Python Anti-Patterns Checklist Skill, Python Design Patterns Details, Python Design Patterns Skill, KISS, SRP, Composition Over Inheritance

### Community 49 - "Shopee Quiz Profiles & Calibration"
Cohesion: 0.40
Nodes (5): eco_smart Quiz Profile, Epistemic Confidence Calibration, Kuis Shopee 12.12 Project, pay_to_win Quiz Profile, Python Package Dependencies

### Community 50 - "print_grand_total_scoreboard"
Cohesion: 0.29
Nodes (5): format_calibration_audit_lines(), format_cost_summary_line(), print_grand_total_scoreboard(), test_benchmark_cost_summary_handles_balances_and_none(), test_grand_total_eco_smart_columns_and_calibration_audit()

### Community 51 - "scan_phonetic_puns"
Cohesion: 0.21
Nodes (8): _extract_content_tokens(), generate_reverse_phonetic_forms(), _iter_option_parts(), normalize_en_to_id_phonetic(), _phonetic_similarity(), scan_phonetic_puns(), _weighted_edit_distance(), test_overhaul_pun_math_rescue_morse_and_1stage_settle()

### Community 52 - "test_concurrent_phase1_atomic_dedup_and_top_chrome_mask"
Cohesion: 0.22
Nodes (4): test_concurrent_phase1_atomic_dedup_and_top_chrome_mask(), test_fuzzy_presolve_matching_and_concurrent_phase1_dedup(), _slow_presolve(), test_presolve_excludes_q4_eco_hedge_and_phase2_cancels_active()

### Community 53 - "Python Resource Cleanup Patterns"
Cohesion: 0.50
Nodes (4): Python Resource Management Details, ExitStack and AsyncExitStack, Context Managers (__enter__/__exit__), Python Resource Management Skill

### Community 54 - "Pytest AAA Patterns"
Cohesion: 0.67
Nodes (4): Python Testing Advanced Patterns, Python Testing Patterns Details, Arrange-Act-Assert (AAA) Pattern, Python Testing Patterns Skill

### Community 55 - "numpy"
Cohesion: 0.22
Nodes (5): _build_interior_masks(), grid_diff(), luma_grid_diff(), _mask_has_cells(), min_shifted_grid_diff()

### Community 56 - "Python Type Safety Protocols"
Cohesion: 0.67
Nodes (3): Python Type Safety Details, Structural Typing with Protocols, Python Type Safety Skill

### Community 57 - "Tailwind Design System Docs"
Cohesion: 0.67
Nodes (3): Tailwind Design System Advanced Patterns, Tailwind Design System Details, Tailwind Design System (v4) Skill

### Community 58 - "Frontend Design Skill"
Cohesion: 0.67
Nodes (3): Apache License 2.0, Frontend Design Skill, Intentional Typography & Visual Hierarchy

### Community 59 - "Python Configuration Settings"
Cohesion: 0.67
Nodes (3): Python Configuration Details, Python Configuration Management Skill, Pydantic BaseSettings

### Community 60 - "Python Error Handling Patterns"
Cohesion: 0.67
Nodes (3): BatchResult, Python Error Handling Details, Python Error Handling Skill

### Community 61 - "Python Performance Optimization"
Cohesion: 0.67
Nodes (3): Python Performance Optimization Advanced Reference, Python Performance Optimization Details, Python Performance Optimization Skill

### Community 63 - "crop_and_encode"
Cohesion: 0.24
Nodes (5): crop_and_encode(), detect_white_card_bounds_py(), _extract_raw_card_and_vision_jpeg(), _render_sunburst_bg(), test_white_card_cropper_active_and_spectator()

### Community 71 - "resolve_transition_settle_ms"
Cohesion: 0.20
Nodes (4): build_parser(), parse_cli_args(), resolve_transition_settle_ms(), test_cli_arg_parsing_env_defaults_and_clamping()

### Community 72 - "extract_presearch_queries"
Cohesion: 0.24
Nodes (5): extract_presearch_queries(), extract_quoted_spans(), should_presearch(), _run_bg(), test_multiline_ocr_quote_extraction()

### Community 73 - "test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap"
Cohesion: 0.20
Nodes (3): render_card_zones_overlay(), StructuredCardOCR, test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap()

### Community 77 - "test_warmup_pool_handles_read_timeout_and_partial_failures"
Cohesion: 0.20
Nodes (3): test_adb_devices_timeout_sanitized_and_status_not_flooded(), test_warmup_pool_handles_read_timeout_and_partial_failures(), _raise_timeout()

### Community 78 - "test_truncation_recovery_lowers_calibrated_confidence"
Cohesion: 0.50
Nodes (3): compute_calibrated_confidence(), test_confidence_calibration(), test_truncation_recovery_lowers_calibrated_confidence()

### Community 86 - "json"
Cohesion: 0.24
Nodes (4): build_standalone_notebook(), main(), load_live_session_cards(), load_live_session_items()

## Knowledge Gaps
- **44 isolated node(s):** `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks`, `asyncio Event Loop`, `Python Anti-Patterns Review Checklist` (+39 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 672 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **21 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `SumoPodClient` connect `SumoPodClient` to `test_tri_ensemble_early_lock_2_of_3_cancels_third`, `screen_layout.py`, `Synthetic UI Test Suite`, `QuizSolver`, `.solve_card_image`, `JSON & Stream Recovery`, `_make_fake_response`, `CallProgress`, `Flask Waitress Server App`, `Quiz Prompt Templates`, `solver.py`, `test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `main`, `test_tier_first_math_word_phonetic_pun_override_and_escalated_grace`, `resolve_force_ipv4`, `Pay-to-Win Arbiter Tests`, `run_probe_cheap_smart`, `server.py`, `.warmup_pool`, `CallProgress`, `test_latency_sla_early_salvage_ocr_reuse_and_fast_frontend`, `reset_model_caps`, `scan_phonetic_puns`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `test_fast_adb_monkey_reason_first_acrostic_practice_cv_and_stacked_ui`, `test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`, `test_warmup_pool_handles_read_timeout_and_partial_failures`, `test_truncation_recovery_lowers_calibrated_confidence`, `run_local.py`?**
  _High betweenness centrality (0.116) - this node is a cross-community bridge._
- **Are the 97 inferred relationships involving `SumoPodClient` (e.g. with `run_probe_cheap_smart()` and `main()`) actually correct?**
  _`SumoPodClient` has 97 INFERRED edges - model-reasoned connections that need verification._
- **What connects `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks` to the rest of the system?**
  _44 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `get_profile` be split into smaller, more focused modules?**
  _Cohesion score 0.1471264367816092 - nodes in this community are weakly interconnected._
- **Why does `QuizSolver` connect `QuizSolver` to `get_profile`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`, `Synthetic UI Test Suite`, `SumoPodClient`, `.solve_card_image`, `_make_fake_response`, `Flask Waitress Server App`, `Quiz Prompt Templates`, `Model Routing & Partner Grace`, `solver.py`, `create_app`, `main`, `._solve_tri_ensemble`, `benchmark.py`, `server.py`, `CallProgress`, `reset_model_caps`, `get_model_spec`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `test_fast_adb_monkey_reason_first_acrostic_practice_cv_and_stacked_ui`, `test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot`, `extract_presearch_queries`, `run_local.py`?**
  _High betweenness centrality (0.083) - this node is a cross-community bridge._
- **Are the 42 inferred relationships involving `QuizSolver` (e.g. with `main()` and `main()`) actually correct?**
  _`QuizSolver` has 42 INFERRED edges - model-reasoned connections that need verification._
- **Should `Frontend UI & Frame Pipeline` be split into smaller, more focused modules?**
  _Cohesion score 0.05246913580246913 - nodes in this community are weakly interconnected._