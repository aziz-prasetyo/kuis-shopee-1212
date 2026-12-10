# Graph Report - kuis-shopee-1212  (2026-12-10)

## Corpus Check
- 28 files · ~193,912 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 3, .example 1, .ipynb 1)

## Summary
- 1566 nodes · 4116 edges · 90 communities (61 shown, 29 thin omitted)
- Extraction: 84% EXTRACTED · 16% INFERRED · 0% AMBIGUOUS · INFERRED: 679 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `ace72cb0`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- get_profile
- Frontend UI & Frame Pipeline
- scan_phonetic_puns
- screen_layout.py
- Synthetic UI Test Suite
- QuizSolver
- extract_structured_card_ocr
- reset_model_caps
- Web Search & Snippets
- .solve_card_image
- ocr_guard.py
- TwoPhaseCardStateMachine
- ModelRuntimeState
- JSON & Stream Recovery
- Fake Response Test Helpers
- solver.py
- test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified
- Libtesseract OCR Pool
- CallProgress
- Flask Waitress Server App
- Quiz Prompt Templates
- Model Routing & Partner Grace
- PreSolveResult
- run_local.py
- create_app
- Image
- test_eco_smart_solo_hedge_verify_and_risky_dual_routing
- AdbClicker
- clear_blok_soal_ocr_cache
- ._solve_tri_ensemble
- Config Profile Resolution
- config.py
- resolve_force_ipv4
- Pay-to-Win Arbiter Tests
- SSE Quiz Event Bus
- run_probe_cheap_smart
- benchmark.py
- test_riddle_pun_vs_state_scratchpad_determinism_and_stability
- solve_cipher_deterministically
- json
- resolve_transition_settle_ms
- test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap
- SumoPodClient
- Graphify Agent Instructions
- Async Python Skill Patterns
- math_solver.py
- ._presolve_eco_smart
- Python Architecture & Anti-Patterns
- Shopee Quiz Profiles & Calibration
- print_grand_total_scoreboard
- test_task1234_spectator_pill_adb_daemon_lite_presolve_and_ocr_crop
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
- detect_option_boxes
- crop_and_encode
- test_multi_session_manifest_loading_and_grand_total_scoreboard
- Python Project Structure Docs
- Flask Python Skill
- Python Code Style Standards
- Smart OCR Skill
- Quiz Assistant Package Root
- analyze_masked_card_frame
- classify_card_risk
- adb_clicker.py
- is_answer_reveal_visual
- test_wikimedia_html_stripping_and_user_agent
- test_warmup_pool_handles_read_timeout_and_partial_failures
- test_explicit_badge_no_shift_upward_retry_and_duplicate_option_gate
- test_fuzzy_containment_cache_tiny_crop_and_phase1_noise_guards
- _measure_patch_dark_p5
- load_api_key
- detect_active_phone_viewport_with_frame
- test_phase2_single_flight_dedup_coalesces_concurrent_calls
- test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release
- count_visual_option_rows
- question_has_embedded_graphic

## God Nodes (most connected - your core abstractions)
1. `QuizSolver` - 136 edges
2. `SumoPodClient` - 129 edges
3. `reset_model_caps()` - 73 edges
4. `_make_dummy_jpeg_bytes()` - 66 edges
5. `create_app()` - 55 edges
6. `extract_structured_card_ocr()` - 47 edges
7. `_make_fake_response()` - 42 edges
8. `get_model_caps()` - 39 edges
9. `AdbClicker` - 38 edges
10. `CallProgress` - 34 edges

## Surprising Connections (you probably didn't know these)
- `_as_dict()` --indirect_call--> `model_dump()`  [INFERRED]
  src/quiz_assistant/sumopod_client.py → tests/test_core.py
- `_with_header_and_chat_noise()` --calls--> `render_synthetic_shopee_screen()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/benchmark.py
- `test_bidirectional_pun_promo_prewarm_anthropic_jpeg_presolve_typo_and_fraction_solver()` --uses--> `PreSolveResult`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/solver.py
- `test_numeric_unit_presolve_match_km_disambiguation()` --uses--> `PreSolveResult`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/solver.py
- `test_practice_all_4_key_positions_skip_presearch_joke_presolve_g35l_cd_and_cleaners()` --uses--> `PreSolveResult`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/solver.py

## Import Cycles
- None detected.

## Communities (90 total, 29 thin omitted)

### Community 0 - "get_profile"
Cohesion: 0.14
Nodes (17): main(), default_benchmark_dir(), discover_live_sessions(), _evaluate_items(), has_live_benchmark_data(), init_session_manifest(), _list_session_images(), load_live_session_cards() (+9 more)

### Community 1 - "Frontend UI & Frame Pipeline"
Cohesion: 0.05
Nodes (71): analyzeCardFrame(), Main High-Contrast Answer Hero Card, appendTerminalLog(), applyOverlayBox(), Frontend Session & Card State Machine, connectEventStream() SSE Client, detectActivePhoneViewport(), detectWhiteCardBounds() (+63 more)

### Community 2 - "scan_phonetic_puns"
Cohesion: 0.22
Nodes (7): _extract_content_tokens(), generate_reverse_phonetic_forms(), _iter_option_parts(), normalize_en_to_id_phonetic(), _phonetic_similarity(), scan_phonetic_puns(), _weighted_edit_distance()

### Community 3 - "screen_layout.py"
Cohesion: 0.14
Nodes (14): LayoutCalibration, classify_visual_screen_state(), crop_to_active_phone_viewport(), detect_active_phone_viewport(), detect_post_quiz_summary_visual(), detect_practice_background(), detect_spectator_lock_pill(), detect_white_card_bbox() (+6 more)

### Community 4 - "Synthetic UI Test Suite"
Cohesion: 0.04
Nodes (31): render_synthetic_shopee_screen(), _build_synthetic_1080x2400_fixture(), _make_blurry_four_pill_card(), _render_answer_reveal_screen(), _render_question_only_screen(), test_answer_reveal_card_and_waiting_next_question_lifecycle(), test_black_bar_auto_trim_pillarbox_letterbox_and_ui_hook(), test_blue_selection_vs_answer_key_reveal_and_pill_stillness() (+23 more)

### Community 5 - "QuizSolver"
Cohesion: 0.06
Nodes (35): QuizSolver, _make_dummy_jpeg_bytes(), test_cipher_solver_emoji_lyric_translation_joke_pop_culture_and_opt_dep(), test_cli_warmup_banner_no_leakage_and_local_url_auth(), test_dynamic_card_snapping_hm_scoping_and_antistall_watchdogs(), test_eco_smart_zero_overhead_and_adaptive_escalate(), test_emergency_rescue_promotes_high_logic_over_low_guess_survivor(), test_expanded_option_dependent_deferral_and_solved_dedup() (+27 more)

### Community 6 - "extract_structured_card_ocr"
Cohesion: 0.13
Nodes (11): _cache_blok_soal_ocr(), classify_ocr_text(), extract_high_contrast_text(), extract_structured_card_ocr(), get_ocr_engine(), _lookup_reusable_blok_soal_ocr(), _prepare_ocr_grayscale(), _recognize_with_optional_psm() (+3 more)

### Community 7 - "reset_model_caps"
Cohesion: 0.12
Nodes (17): _default_caps_for_model(), degrade_model_caps_on_400(), get_model_caps(), ModelCapabilities, reset_model_caps(), test_active_cv_mask_gate_opt_a_anchor_no_tools_haiku_floor_and_dynamic_phase_dot(), _capture_p2w_riddle(), test_bidirectional_pun_promo_prewarm_anthropic_jpeg_presolve_typo_and_fraction_solver() (+9 more)

### Community 8 - "Web Search & Snippets"
Cohesion: 0.08
Nodes (20): _run_bg(), _clean_text(), filter_relevant_results(), format_compact_snippets(), _is_lyrics_or_music_query(), is_source_ssl_disabled(), _is_ssl_error(), _is_word_or_idiom_query() (+12 more)

### Community 9 - ".solve_card_image"
Cohesion: 0.08
Nodes (8): normalize_search_mode(), calibrate_confidence(), normalize_question_for_match(), normalize_question_key(), question_similarity(), _resolve_backup_fields(), _riddle_kind(), format_source_diag()

### Community 10 - "ocr_guard.py"
Cohesion: 0.07
Nodes (29): classify_non_quiz_screen(), _clean_leading_option_artifacts(), clean_ocr_edge_artifacts(), _clean_ocr_lines(), detect_card_phase(), detect_emoji_visual_puzzle(), detect_lang_profile(), _detect_leading_option_badge() (+21 more)

### Community 12 - "ModelRuntimeState"
Cohesion: 0.17
Nodes (6): get_model_state_snapshot(), ModelRuntimeState, record_call_start(), record_failover(), record_hedge(), record_success()

### Community 13 - "JSON & Stream Recovery"
Cohesion: 0.09
Nodes (29): _as_dict(), _extract_balanced_json_object(), extract_completion_parts(), _extract_numeric_field(), extract_partial_stream_answer(), _flatten_reasoning_text(), _get_field(), _normalize_aliases() (+21 more)

### Community 14 - "Fake Response Test Helpers"
Cohesion: 0.09
Nodes (31): _make_fake_response(), model_dump(), _make_status_error(), test_alt_reason_guaranteed_and_clean_verified_eco_single(), _side_eff(), test_anthropic_and_multi_provider_request_shaping_and_balanced_json(), _side_effect(), test_balance_calculation_and_flask_routes() (+23 more)

### Community 15 - "solver.py"
Cohesion: 0.07
Nodes (22): compute_visual_cache_key(), extract_question_number(), has_tesseract(), arithmetic_mismatch_needs_vision(), _collect_bidirectional_pun_ctx(), _compute_auto_phonetic_pun(), _eco_verifier_for_risk(), extract_ocr_last_resort_answer() (+14 more)

### Community 16 - "test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified"
Cohesion: 0.12
Nodes (5): _usable(), _maybe_launch_fast_backup(), _p2w_healthy(), is_model_in_cooldown(), test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified()

### Community 17 - "Libtesseract OCR Pool"
Cohesion: 0.09
Nodes (13): _clean_foreground_specks(), is_valid_ocr_crop(), OCRGuardEngine, _run_one(), _pad_white_border(), PersistentTesseract, _prepare_spectator_ocr_gray(), _safe_ocr_crop() (+5 more)

### Community 18 - "CallProgress"
Cohesion: 0.10
Nodes (4): _InFlightHandle, CallProgress, SoftDeadlineExceeded, test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle()

### Community 19 - "Flask Waitress Server App"
Cohesion: 0.12
Nodes (8): build_local_url(), format_warmup_banner(), _is_addr_in_use(), _is_wsl_env(), main(), open_browser_best_effort(), resolve_bind_port(), _sanitize_status_codes()

### Community 20 - "Quiz Prompt Templates"
Cohesion: 0.06
Nodes (16): find_bilingual_phonetic_pun_matches(), find_bilingual_phonetic_pun_scored(), normalize_english_to_id_phonetic(), _normalize_id_option_word(), _append_archetype_addenda(), build_ocr_fallback_user_prompt(), build_phonetic_scout_prompt(), build_presolve_user_prompt() (+8 more)

### Community 21 - "Model Routing & Partner Grace"
Cohesion: 0.09
Nodes (18): get_model_spec(), is_default_thinking_model(), _compute_dynamic_partner_grace(), _abort_branch_b_all(), _apply_joke_caps(), _arbitrate_risky_survivor(), _branch_b_diag(), _drop_pending_partners() (+10 more)

### Community 22 - "PreSolveResult"
Cohesion: 0.11
Nodes (14): _canonical_num_token(), _distinctive_content_tokens(), _extract_norm_forms(), match_presolve_to_options(), MatchResult, _parse_spelled_number(), PreSolveResult, _qty_compatible() (+6 more)

### Community 24 - "create_app"
Cohesion: 0.12
Nodes (26): is_night_turbo_window(), create_app(), adb_status(), adb_tap(), balance(), cancel_requests(), config_endpoint(), control_spectator() (+18 more)

### Community 25 - "Image"
Cohesion: 0.10
Nodes (13): detect_embedded_graphic(), encode_vision_card(), enhance_card_for_vision(), ensure_vit_resolution(), _find_interior_emoji_component(), find_option_badge_right_x(), measure_card_dark_p5(), _needs_multiline_psm() (+5 more)

### Community 29 - "._solve_tri_ensemble"
Cohesion: 0.11
Nodes (21): _classify_punchline_mechanism(), _cancel_pending(), _consume_done(), _finalize_result(), _find_majority(), _format_votes(), _get_pun_auto(), _is_weak_joke_vote() (+13 more)

### Community 30 - "Config Profile Resolution"
Cohesion: 0.17
Nodes (6): resolve_profile_key(), ensure_cloudflared(), _next_retry_delay(), _read_log_tail(), run_cloudflare_tunnel(), _start_tunnel_once()

### Community 32 - "config.py"
Cohesion: 0.14
Nodes (5): model_supports_thinking(), model_supports_vision(), _resolve_hard_deadline_sec(), resolve_option_settle_ms(), resolve_transition_settle_ms()

### Community 35 - "SSE Quiz Event Bus"
Cohesion: 0.12
Nodes (3): QuizEventBus, serve_app(), _StdoutEventTee

### Community 36 - "run_probe_cheap_smart"
Cohesion: 0.24
Nodes (6): _estimate_card_cost(), fetch_live_model_ids(), load_cheap_smart_cards(), main(), resolve_live_model_id(), run_probe_cheap_smart()

### Community 37 - "benchmark.py"
Cohesion: 0.11
Nodes (9): compute_stability_report(), _draw_padlock_icon(), _load_font(), print_stability_report(), resolve_live_card_path(), _resolve_sans_font_path(), _wrap_text_px(), render_card_zones_overlay() (+1 more)

### Community 38 - "test_riddle_pun_vs_state_scratchpad_determinism_and_stability"
Cohesion: 0.17
Nodes (6): build_riddle_lateral_system_prompt(), test_night_turbo_manual_toggle_vision_exclusion_and_fallback_warning(), test_riddle_pun_vs_state_scratchpad_determinism_and_stability(), _kw_side(), test_wordplay_seed_prewarm_and_compact_joke_caps(), _mock_quiz()

### Community 39 - "solve_cipher_deterministically"
Cohesion: 0.08
Nodes (12): atbash_transform(), caesar_transform(), CipherResult, decode_a1z26(), decode_morse(), deduce_pair_rule(), extract_acrostic(), _match_decoded_to_options() (+4 more)

### Community 41 - "resolve_transition_settle_ms"
Cohesion: 0.29
Nodes (3): build_parser(), parse_cli_args(), test_cli_arg_parsing_env_defaults_and_clamping()

### Community 42 - "test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap"
Cohesion: 0.10
Nodes (9): build_presolve_system_prompt(), build_system_prompt(), test_default_json_object_and_prompt_cache_stability(), test_latency_sla_early_salvage_ocr_reuse_and_fast_frontend(), test_proactive_presearch_and_1_turn_vision(), _vision_once(), test_reason_first_schema_and_partial_extraction(), test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap() (+1 more)

### Community 43 - "SumoPodClient"
Cohesion: 0.07
Nodes (15): SumoPodClient, test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot(), test_client_keepalive_heartbeat_and_pool(), test_consistent_low_effort_across_turn1_and_turn2(), test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge(), test_force_ipv4_config_and_sumopod_transport_init(), test_next_gen_model_stack_runtime_fallbacks_and_wordplay_seeds_keys(), _side_fb() (+7 more)

### Community 44 - "Graphify Agent Instructions"
Cohesion: 0.33
Nodes (7): graphify-out/graph.json, graphify-out/GRAPH_REPORT.md, graphify, graphify CLI Commands, graphify-out/ Knowledge Graph, Subagent Graph-First Rule, graphify-out/wiki/index.md

### Community 45 - "Async Python Skill Patterns"
Cohesion: 0.33
Nodes (6): AsyncDatabaseConnection, Async Python Patterns Details, WebSocketServer, Coroutines and Tasks, Async Python Patterns Skill, asyncio Event Loop

### Community 46 - "math_solver.py"
Cohesion: 0.24
Nodes (12): _fmt_num(), _match_value_to_options(), MathVerificationResult, _parse_id_number(), _solve_fencepost(), _solve_geometry(), _solve_linear_mixture(), solve_math_word_deterministically() (+4 more)

### Community 47 - "._presolve_eco_smart"
Cohesion: 0.11
Nodes (7): _presolve_answers_equivalent(), _PreSolveCacheEntry, _format_two(), _role_prof(), _finalize(), _find_agreement(), _stop_pending()

### Community 48 - "Python Architecture & Anti-Patterns"
Cohesion: 0.40
Nodes (5): Python Anti-Patterns Review Checklist, Python Anti-Patterns Checklist Skill, Python Design Patterns Details, Python Design Patterns Skill, KISS, SRP, Composition Over Inheritance

### Community 49 - "Shopee Quiz Profiles & Calibration"
Cohesion: 0.40
Nodes (5): eco_smart Quiz Profile, Epistemic Confidence Calibration, Kuis Shopee 12.12 Project, pay_to_win Quiz Profile, Python Package Dependencies

### Community 50 - "print_grand_total_scoreboard"
Cohesion: 0.20
Nodes (7): format_calibration_audit_lines(), format_cost_summary_line(), print_benchmark_table(), print_grand_total_scoreboard(), test_benchmark_cost_summary_handles_balances_and_none(), test_benchmark_summary_reports_hedge_counts(), test_grand_total_eco_smart_columns_and_calibration_audit()

### Community 51 - "test_task1234_spectator_pill_adb_daemon_lite_presolve_and_ocr_crop"
Cohesion: 0.11
Nodes (3): _fake_popen(), test_task1234_spectator_pill_adb_daemon_lite_presolve_and_ocr_crop(), test_windows_adb_exec_bypass_broken_pipe_shutdown_and_ui_badge()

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
Cohesion: 0.24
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

### Community 62 - "detect_option_boxes"
Cohesion: 0.15
Nodes (8): detect_option_boxes(), detect_question_box(), _project_option_slots_from_highlight(), _select_four_consistent_boxes(), test_bottom_anchored_option_boxes_stable_during_selection(), test_mask_timer_bottom_strictly_above_question_first_ink(), test_options_top_bounds_active_spectator_and_mask_penonton_clearance(), test_timer_ring_and_blue_bar_enclosed_in_mask_timer()

### Community 63 - "crop_and_encode"
Cohesion: 0.20
Nodes (6): crop_and_encode(), detect_white_card_bounds_py(), _extract_raw_card_and_vision_jpeg(), _render_sunburst_bg(), run_smoke_test(), test_white_card_cropper_active_and_spectator()

### Community 71 - "analyze_masked_card_frame"
Cohesion: 0.23
Nodes (3): analyze_masked_card_frame(), MaskedFrameStabilityTracker, _to_rgb_image()

### Community 72 - "classify_card_risk"
Cohesion: 0.15
Nodes (9): classify_card_risk(), _detect_math_word_risk(), extract_ocr_options(), extract_presearch_queries(), extract_quoted_spans(), should_presearch(), test_classify_card_risk_and_ocr_question_extraction(), test_classify_card_risk_excludes_objective_superlatives_and_flags_riddles() (+1 more)

### Community 73 - "adb_clicker.py"
Cohesion: 0.24
Nodes (4): get_adb_status(), get_default_adb_clicker(), _resolve_monkey_port(), tap_option()

### Community 77 - "test_warmup_pool_handles_read_timeout_and_partial_failures"
Cohesion: 0.18
Nodes (3): _loop(), _ping(), test_warmup_pool_handles_read_timeout_and_partial_failures()

### Community 79 - "test_fuzzy_containment_cache_tiny_crop_and_phase1_noise_guards"
Cohesion: 0.19
Nodes (8): compute_calibrated_confidence(), test_confidence_calibration(), test_fuzzy_containment_cache_tiny_crop_and_phase1_noise_guards(), _fake_create(), test_truncation_recovery_lowers_calibrated_confidence(), test_two_phase_end_to_end_both_profiles(), _fake_create(), _flask_create()

### Community 81 - "_measure_patch_dark_p5"
Cohesion: 0.29
Nodes (3): detect_spectator_pill_in_band(), _measure_patch_dark_p5(), _spectator_grey_pill_runs()

## Knowledge Gaps
- **44 isolated node(s):** `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks`, `asyncio Event Loop`, `Python Anti-Patterns Review Checklist` (+39 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 664 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **29 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `QuizSolver` connect `QuizSolver` to `get_profile`, `Synthetic UI Test Suite`, `reset_model_caps`, `.solve_card_image`, `Fake Response Test Helpers`, `solver.py`, `test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified`, `CallProgress`, `Flask Waitress Server App`, `Quiz Prompt Templates`, `Model Routing & Partner Grace`, `run_local.py`, `create_app`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `clear_blok_soal_ocr_cache`, `._solve_tri_ensemble`, `Pay-to-Win Arbiter Tests`, `SSE Quiz Event Bus`, `benchmark.py`, `test_riddle_pun_vs_state_scratchpad_determinism_and_stability`, `solve_cipher_deterministically`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `SumoPodClient`, `._presolve_eco_smart`, `test_task1234_spectator_pill_adb_daemon_lite_presolve_and_ocr_crop`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `crop_and_encode`, `.pre_solve_cache_lock`, `test_fuzzy_containment_cache_tiny_crop_and_phase1_noise_guards`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`, `test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release`?**
  _High betweenness centrality (0.126) - this node is a cross-community bridge._
- **Are the 87 inferred relationships involving `QuizSolver` (e.g. with `main()` and `main()`) actually correct?**
  _`QuizSolver` has 87 INFERRED edges - model-reasoned connections that need verification._
- **What connects `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks` to the rest of the system?**
  _44 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `get_profile` be split into smaller, more focused modules?**
  _Cohesion score 0.13709677419354838 - nodes in this community are weakly interconnected._
- **Why does `SumoPodClient` connect `SumoPodClient` to `get_profile`, `Synthetic UI Test Suite`, `QuizSolver`, `reset_model_caps`, `.solve_card_image`, `JSON & Stream Recovery`, `Fake Response Test Helpers`, `solver.py`, `test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified`, `CallProgress`, `Flask Waitress Server App`, `Quiz Prompt Templates`, `run_local.py`, `create_app`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `resolve_force_ipv4`, `Pay-to-Win Arbiter Tests`, `SSE Quiz Event Bus`, `run_probe_cheap_smart`, `test_riddle_pun_vs_state_scratchpad_determinism_and_stability`, `solve_cipher_deterministically`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `test_task1234_spectator_pill_adb_daemon_lite_presolve_and_ocr_crop`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `test_warmup_pool_handles_read_timeout_and_partial_failures`, `test_fuzzy_containment_cache_tiny_crop_and_phase1_noise_guards`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`, `test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release`?**
  _High betweenness centrality (0.064) - this node is a cross-community bridge._
- **Are the 98 inferred relationships involving `SumoPodClient` (e.g. with `run_probe_cheap_smart()` and `main()`) actually correct?**
  _`SumoPodClient` has 98 INFERRED edges - model-reasoned connections that need verification._
- **Should `Frontend UI & Frame Pipeline` be split into smaller, more focused modules?**
  _Cohesion score 0.05246913580246913 - nodes in this community are weakly interconnected._