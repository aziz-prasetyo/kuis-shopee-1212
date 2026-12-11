# Graph Report - kuis-shopee-1212  (2026-12-11)

## Corpus Check
- 28 files · ~199,915 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 3, .example 1, .ipynb 1)

## Summary
- 1622 nodes · 4052 edges · 79 communities (57 shown, 22 thin omitted)
- Extraction: 84% EXTRACTED · 16% INFERRED · 0% AMBIGUOUS · INFERRED: 665 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `a2cd76a4`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- benchmark.py
- Frontend UI & Frame Pipeline
- QuizEventBus
- screen_layout.py
- Synthetic UI Test Suite
- reset_model_caps
- measure_card_dark_p5
- ._presolve_eco_smart
- Web Search & Snippets
- _find_interior_emoji_component
- ocr_guard.py
- TwoPhaseCardStateMachine
- frame_stability.py
- JSON & Stream Recovery
- _make_fake_response
- _compute_auto_phonetic_pun
- tunnel.py
- Libtesseract OCR Pool
- .complete_quiz
- Flask Waitress Server App
- Quiz Prompt Templates
- ._solve_eco_smart
- solver.py
- test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified
- create_app
- test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot
- .solve_card_image
- compute_visual_cache_key
- test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap
- ._solve_tri_ensemble
- test_tier_first_math_word_phonetic_pun_override_and_escalated_grace
- AdbClicker
- main
- build_sumopod_http_transport
- Pay-to-Win Arbiter Tests
- test_concurrent_phase1_atomic_dedup_and_top_chrome_mask
- run_probe_cheap_smart
- _wrap_text_px
- test_eco_smart_solo_hedge_verify_and_risky_dual_routing
- solve_cipher_deterministically
- parse_user_info_balance
- ModelRuntimeState
- CallProgress
- QuizSolver
- Graphify Agent Instructions
- Async Python Skill Patterns
- test_tri_ensemble_early_lock_2_of_3_cancels_third
- PreSolveResult
- Python Architecture & Anti-Patterns
- Shopee Quiz Profiles & Calibration
- test_truncation_recovery_lowers_calibrated_confidence
- _InFlightHandle
- test_warmup_pool_handles_read_timeout_and_partial_failures
- Python Resource Cleanup Patterns
- Pytest AAA Patterns
- test_dedupe_seats_vision_presolve_exclusion_playful_and_stray_tokens
- Python Type Safety Protocols
- Tailwind Design System Docs
- Frontend Design Skill
- Python Configuration Settings
- Python Error Handling Patterns
- Python Performance Optimization
- test_explicit_badge_no_shift_upward_retry_and_duplicate_option_gate
- test_night_turbo_manual_toggle_vision_exclusion_and_fallback_warning
- test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release
- Python Project Structure Docs
- Flask Python Skill
- Python Code Style Standards
- Smart OCR Skill
- Quiz Assistant Package Root
- test_streaming_chunks_and_partial_zero_err_resolution
- test_tool_call_loop_executes_once_and_returns_json
- test_phase2_single_flight_dedup_coalesces_concurrent_calls
- test_wikimedia_html_stripping_and_user_agent
- .warmup_pool
- server.py

## God Nodes (most connected - your core abstractions)
1. `SumoPodClient` - 131 edges
2. `QuizSolver` - 93 edges
3. `reset_model_caps()` - 75 edges
4. `_make_dummy_jpeg_bytes()` - 68 edges
5. `create_app()` - 55 edges
6. `extract_structured_card_ocr()` - 50 edges
7. `get_model_caps()` - 45 edges
8. `_make_fake_response()` - 42 edges
9. `AdbClicker` - 36 edges
10. `CallProgress` - 36 edges

## Surprising Connections (you probably didn't know these)
- `test_benchmark_summary_reports_hedge_counts()` --calls--> `print_benchmark_table()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/benchmark.py
- `test_classify_card_risk_excludes_objective_superlatives_and_flags_riddles()` --calls--> `classify_card_risk()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py
- `_with_header_and_chat_noise()` --calls--> `render_synthetic_shopee_screen()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/benchmark.py
- `test_is_option_dependent_question()` --calls--> `is_option_dependent_question()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py
- `test_detect_card_phase_blocks_full_card_on_question_only_without_options()` --calls--> `detect_card_phase()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py

## Import Cycles
- None detected.

## Communities (79 total, 22 thin omitted)

### Community 0 - "benchmark.py"
Cohesion: 0.09
Nodes (24): crop_and_encode(), default_benchmark_dir(), detect_white_card_bounds_py(), discover_live_sessions(), _evaluate_items(), _extract_raw_card_and_vision_jpeg(), has_live_benchmark_data(), init_session_manifest() (+16 more)

### Community 1 - "Frontend UI & Frame Pipeline"
Cohesion: 0.05
Nodes (71): analyzeCardFrame(), Main High-Contrast Answer Hero Card, appendTerminalLog(), applyOverlayBox(), Frontend Session & Card State Machine, connectEventStream() SSE Client, detectActivePhoneViewport(), detectWhiteCardBounds() (+63 more)

### Community 3 - "screen_layout.py"
Cohesion: 0.08
Nodes (26): LayoutCalibration, is_answer_reveal_card(), is_answer_reveal_visual(), classify_visual_screen_state(), count_visual_option_rows(), crop_to_active_phone_viewport(), detect_active_phone_viewport(), detect_active_phone_viewport_with_frame() (+18 more)

### Community 4 - "Synthetic UI Test Suite"
Cohesion: 0.03
Nodes (38): render_synthetic_shopee_screen(), _build_synthetic_1080x2400_fixture(), _make_blurry_four_pill_card(), _render_question_only_screen(), test_benchmark_summary_reports_hedge_counts(), test_black_bar_auto_trim_pillarbox_letterbox_and_ui_hook(), test_bottom_anchored_option_boxes_stable_during_selection(), test_classify_card_risk_excludes_objective_superlatives_and_flags_riddles() (+30 more)

### Community 5 - "reset_model_caps"
Cohesion: 0.14
Nodes (14): model_supports_vision(), _default_caps_for_model(), degrade_model_caps_on_400(), get_model_caps(), ModelCapabilities, reset_model_caps(), test_active_cv_mask_gate_opt_a_anchor_no_tools_haiku_floor_and_dynamic_phase_dot(), _capture_p2w_riddle() (+6 more)

### Community 6 - "measure_card_dark_p5"
Cohesion: 0.18
Nodes (7): encode_vision_card(), enhance_card_for_vision(), ensure_vit_resolution(), measure_card_dark_p5(), normalize_vision_jpeg(), _stretch_card_levels_arr(), test_deepseek_vit_resolution_alignment()

### Community 7 - "._presolve_eco_smart"
Cohesion: 0.08
Nodes (10): calibrate_confidence(), _eco_verifier_for_risk(), _has_concrete_work_title(), _preferred_gemini_flash(), _PreSolveCacheEntry, _format_two(), _role_prof(), _finalize() (+2 more)

### Community 8 - "Web Search & Snippets"
Cohesion: 0.06
Nodes (26): extract_presearch_queries(), extract_quoted_spans(), should_presearch(), _run_bg(), _clean_text(), filter_relevant_results(), format_compact_snippets(), _is_lyrics_or_music_query() (+18 more)

### Community 9 - "_find_interior_emoji_component"
Cohesion: 0.11
Nodes (9): _classify_operator_patch(), _correct_arithmetic_operators(), detect_embedded_graphic(), _find_dark_inline_blob(), _find_interior_emoji_component(), _label_ink_components(), question_has_embedded_graphic(), question_has_emoji_clusters() (+1 more)

### Community 10 - "ocr_guard.py"
Cohesion: 0.06
Nodes (36): _cache_question_block_ocr(), classify_card_risk(), classify_non_quiz_screen(), classify_ocr_text(), _clean_leading_option_artifacts(), clean_ocr_edge_artifacts(), _clean_ocr_lines(), detect_card_phase() (+28 more)

### Community 11 - "TwoPhaseCardStateMachine"
Cohesion: 0.10
Nodes (11): analyze_masked_card_frame(), MaskedFrameStabilityTracker, TwoPhaseCardStateMachine, _render_answer_reveal_screen(), test_answer_reveal_card_and_waiting_next_question_lifecycle(), test_blue_selection_vs_answer_key_reveal_and_pill_stillness(), test_expanded_option_dependent_deferral_and_solved_dedup(), _full_create() (+3 more)

### Community 12 - "frame_stability.py"
Cohesion: 0.16
Nodes (7): _build_interior_masks(), grid_diff(), luma_grid_diff(), _mask_has_cells(), min_shifted_grid_diff(), _to_rgb_image(), encode_vision_question_crop()

### Community 13 - "JSON & Stream Recovery"
Cohesion: 0.10
Nodes (29): _as_dict(), _extract_balanced_json_object(), extract_completion_parts(), extract_partial_stream_answer(), _flatten_reasoning_text(), _get_field(), _normalize_aliases(), _normalize_alt_letter() (+21 more)

### Community 14 - "_make_fake_response"
Cohesion: 0.09
Nodes (34): _make_fake_response(), _make_status_error(), test_alt_reason_guaranteed_and_clean_verified_eco_single(), _side_eff(), test_anthropic_and_multi_provider_request_shaping_and_balanced_json(), _side_effect(), test_consistent_low_effort_across_turn1_and_turn2(), test_eco_smart_circuit_breaker_and_cooldown_fallback() (+26 more)

### Community 15 - "_compute_auto_phonetic_pun"
Cohesion: 0.18
Nodes (6): _collect_bidirectional_pun_ctx(), _compute_auto_phonetic_pun(), _extract_positive_phonetic_hits(), _log_pun_scan(), _maybe_apply_phonetic_pun_override(), _phonetic_scan_matches_letter()

### Community 16 - "tunnel.py"
Cohesion: 0.13
Nodes (8): main(), _pick_free_port(), resolve_profile_key(), ensure_cloudflared(), _next_retry_delay(), _read_log_tail(), run_cloudflare_tunnel(), _start_tunnel_once()

### Community 17 - "Libtesseract OCR Pool"
Cohesion: 0.07
Nodes (16): _clean_foreground_specks(), find_option_badge_right_x(), _is_dense_or_arithmetic_question(), is_valid_ocr_crop(), _lookup_reusable_question_block_ocr(), _needs_multiline_psm(), OCRGuardEngine, _run_one() (+8 more)

### Community 18 - ".complete_quiz"
Cohesion: 0.13
Nodes (5): build_vision_presolve_user_prompt(), build_wordplay_seeds_system_prompt(), extract_status_code(), _parse_web_search_query(), record_success()

### Community 19 - "Flask Waitress Server App"
Cohesion: 0.08
Nodes (12): build_local_url(), build_parser(), format_warmup_banner(), _is_addr_in_use(), _is_wsl_env(), main(), open_browser_best_effort(), parse_cli_args() (+4 more)

### Community 20 - "Quiz Prompt Templates"
Cohesion: 0.08
Nodes (19): is_default_thinking_model(), model_supports_thinking(), _append_archetype_addenda(), build_ocr_fallback_user_prompt(), build_phonetic_scout_prompt(), build_presolve_system_prompt(), build_presolve_user_prompt(), build_riddle_lateral_system_prompt() (+11 more)

### Community 21 - "._solve_eco_smart"
Cohesion: 0.09
Nodes (22): _compute_dynamic_partner_grace(), _is_gemini_pro_flash(), _usable(), _usable(), _abort_branch_b_all(), _apply_joke_caps(), _arbitrate_risky_survivor(), _drop_pending_partners() (+14 more)

### Community 22 - "solver.py"
Cohesion: 0.06
Nodes (20): normalize_search_mode(), build_exclusion_search_query(), clear_question_block_ocr_cache(), extract_question_number(), arithmetic_mismatch_needs_vision(), _canonical_num_token(), _distinctive_content_tokens(), _extract_norm_forms() (+12 more)

### Community 23 - "test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified"
Cohesion: 0.07
Nodes (4): test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified(), _fake_popen(), test_task1234_spectator_pill_adb_daemon_lite_presolve_and_ocr_crop(), test_windows_adb_exec_bypass_broken_pipe_shutdown_and_ui_badge()

### Community 24 - "create_app"
Cohesion: 0.08
Nodes (28): tap_option(), is_night_turbo_window(), create_app(), adb_status(), adb_tap(), balance(), cancel_requests(), config_endpoint() (+20 more)

### Community 25 - "test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot"
Cohesion: 0.18
Nodes (3): salvage_early_buffer_commit(), test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot(), test_latency_sla_early_salvage_ocr_reuse_and_fast_frontend()

### Community 26 - ".solve_card_image"
Cohesion: 0.06
Nodes (16): is_clean_phase1_question_text(), is_lyric_fill_in_blank(), is_option_dependent_question(), is_standalone_presolvable_riddle(), strip_card_boilerplate(), strip_ready_phase_lines(), strip_spectator_banner_text(), extract_ocr_last_resort_answer() (+8 more)

### Community 27 - "compute_visual_cache_key"
Cohesion: 0.25
Nodes (4): compute_visual_cache_key(), detect_lang_profile(), detect_tts_lang(), test_visual_dhash_timer_invariance_and_ocr_classifier()

### Community 28 - "test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap"
Cohesion: 0.12
Nodes (8): format_calibration_audit_lines(), format_cost_summary_line(), print_grand_total_scoreboard(), render_card_zones_overlay(), StructuredCardOCR, test_benchmark_cost_summary_handles_balances_and_none(), test_grand_total_eco_smart_columns_and_calibration_audit(), test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap()

### Community 29 - "._solve_tri_ensemble"
Cohesion: 0.12
Nodes (20): get_model_spec(), _classify_punchline_mechanism(), _cancel_pending(), _consume_done(), _finalize_result(), _find_majority(), _format_votes(), _get_pun_auto() (+12 more)

### Community 30 - "test_tier_first_math_word_phonetic_pun_override_and_escalated_grace"
Cohesion: 0.13
Nodes (5): find_bilingual_phonetic_pun_matches(), find_bilingual_phonetic_pun_scored(), normalize_english_to_id_phonetic(), _normalize_id_option_word(), test_tier_first_math_word_phonetic_pun_override_and_escalated_grace()

### Community 31 - "AdbClicker"
Cohesion: 0.07
Nodes (4): AdbClicker, get_adb_status(), get_default_adb_clicker(), _resolve_monkey_port()

### Community 32 - "main"
Cohesion: 0.20
Nodes (4): main(), compute_stability_report(), print_stability_report(), load_api_key()

### Community 33 - "build_sumopod_http_transport"
Cohesion: 0.18
Nodes (3): resolve_force_ipv4(), build_sumopod_http_transport(), test_force_ipv4_config_and_sumopod_transport_init()

### Community 35 - "test_concurrent_phase1_atomic_dedup_and_top_chrome_mask"
Cohesion: 0.25
Nodes (3): test_concurrent_phase1_atomic_dedup_and_top_chrome_mask(), _slow_presolve(), test_presolve_excludes_q4_eco_hedge_and_phase2_cancels_active()

### Community 36 - "run_probe_cheap_smart"
Cohesion: 0.20
Nodes (7): _estimate_card_cost(), fetch_live_model_ids(), load_cheap_smart_cards(), main(), resolve_live_model_id(), run_probe_cheap_smart(), resolve_live_card_path()

### Community 37 - "_wrap_text_px"
Cohesion: 0.22
Nodes (4): _draw_padlock_icon(), _load_font(), _resolve_sans_font_path(), _wrap_text_px()

### Community 39 - "solve_cipher_deterministically"
Cohesion: 0.06
Nodes (31): atbash_transform(), caesar_transform(), CipherResult, decode_a1z26(), decode_morse(), deduce_pair_rule(), extract_acrostic(), _match_decoded_to_options() (+23 more)

### Community 40 - "parse_user_info_balance"
Cohesion: 0.29
Nodes (4): _extract_numeric_field(), parse_user_info_balance(), _ping(), test_balance_calculation_and_flask_routes()

### Community 41 - "ModelRuntimeState"
Cohesion: 0.20
Nodes (5): get_model_state_snapshot(), ModelRuntimeState, record_call_start(), record_failover(), record_hedge()

### Community 42 - "CallProgress"
Cohesion: 0.10
Nodes (4): _branch_b_diag(), CallProgress, SoftDeadlineExceeded, test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle()

### Community 43 - "QuizSolver"
Cohesion: 0.03
Nodes (41): SumoPodClient, _make_dummy_jpeg_bytes(), test_cipher_solver_emoji_lyric_translation_joke_pop_culture_and_opt_dep(), test_cli_warmup_banner_no_leakage_and_local_url_auth(), test_client_keepalive_heartbeat_and_pool(), test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge(), test_dynamic_card_snapping_hm_scoping_and_antistall_watchdogs(), test_eco_smart_zero_overhead_and_adaptive_escalate() (+33 more)

### Community 44 - "Graphify Agent Instructions"
Cohesion: 0.33
Nodes (7): graphify-out/graph.json, graphify-out/GRAPH_REPORT.md, graphify, graphify CLI Commands, graphify-out/ Knowledge Graph, Subagent Graph-First Rule, graphify-out/wiki/index.md

### Community 45 - "Async Python Skill Patterns"
Cohesion: 0.33
Nodes (6): AsyncDatabaseConnection, Async Python Patterns Details, WebSocketServer, Coroutines and Tasks, Async Python Patterns Skill, asyncio Event Loop

### Community 47 - "PreSolveResult"
Cohesion: 0.18
Nodes (8): match_presolve_to_options(), MatchResult, PreSolveResult, _failed(), _usable_v(), test_block2_bicubic_upscale_and_token_overlap_presolve_match(), test_match_presolve_to_options_and_guards(), _ps()

### Community 48 - "Python Architecture & Anti-Patterns"
Cohesion: 0.40
Nodes (5): Python Anti-Patterns Review Checklist, Python Anti-Patterns Checklist Skill, Python Design Patterns Details, Python Design Patterns Skill, KISS, SRP, Composition Over Inheritance

### Community 49 - "Shopee Quiz Profiles & Calibration"
Cohesion: 0.40
Nodes (5): eco_smart Quiz Profile, Epistemic Confidence Calibration, Kuis Shopee 12.12 Project, pay_to_win Quiz Profile, Python Package Dependencies

### Community 50 - "test_truncation_recovery_lowers_calibrated_confidence"
Cohesion: 0.50
Nodes (3): compute_calibrated_confidence(), test_confidence_calibration(), test_truncation_recovery_lowers_calibrated_confidence()

### Community 52 - "test_warmup_pool_handles_read_timeout_and_partial_failures"
Cohesion: 0.20
Nodes (3): test_adb_devices_timeout_sanitized_and_status_not_flooded(), test_warmup_pool_handles_read_timeout_and_partial_failures(), _raise_timeout()

### Community 53 - "Python Resource Cleanup Patterns"
Cohesion: 0.50
Nodes (4): Python Resource Management Details, ExitStack and AsyncExitStack, Context Managers (__enter__/__exit__), Python Resource Management Skill

### Community 54 - "Pytest AAA Patterns"
Cohesion: 0.67
Nodes (4): Python Testing Advanced Patterns, Python Testing Patterns Details, Arrange-Act-Assert (AAA) Pattern, Python Testing Patterns Skill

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

### Community 86 - "server.py"
Cohesion: 0.09
Nodes (5): build_standalone_notebook(), main(), _resolve_hard_deadline_sec(), resolve_option_settle_ms(), serve_app()

## Knowledge Gaps
- **44 isolated node(s):** `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks`, `asyncio Event Loop`, `Python Anti-Patterns Review Checklist` (+39 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 695 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **22 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `QuizSolver` connect `.solve_card_image` to `benchmark.py`, `Synthetic UI Test Suite`, `._presolve_eco_smart`, `Web Search & Snippets`, `ocr_guard.py`, `TwoPhaseCardStateMachine`, `_make_fake_response`, `tunnel.py`, `Flask Waitress Server App`, `Quiz Prompt Templates`, `._solve_eco_smart`, `solver.py`, `create_app`, `test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot`, `._solve_tri_ensemble`, `main`, `parse_user_info_balance`, `CallProgress`, `QuizSolver`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`, `PreSolveResult`, `_InFlightHandle`, `.pre_solve_cache_lock`, `test_streaming_chunks_and_partial_zero_err_resolution`, `.cancel_inflight`, `server.py`?**
  _High betweenness centrality (0.113) - this node is a cross-community bridge._
- **Are the 99 inferred relationships involving `SumoPodClient` (e.g. with `run_probe_cheap_smart()` and `main()`) actually correct?**
  _`SumoPodClient` has 99 INFERRED edges - model-reasoned connections that need verification._
- **What connects `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks` to the rest of the system?**
  _44 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `benchmark.py` be split into smaller, more focused modules?**
  _Cohesion score 0.09411764705882353 - nodes in this community are weakly interconnected._
- **Why does `SumoPodClient` connect `QuizSolver` to `screen_layout.py`, `Synthetic UI Test Suite`, `reset_model_caps`, `Web Search & Snippets`, `ocr_guard.py`, `TwoPhaseCardStateMachine`, `JSON & Stream Recovery`, `_make_fake_response`, `tunnel.py`, `.complete_quiz`, `Flask Waitress Server App`, `Quiz Prompt Templates`, `solver.py`, `test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified`, `create_app`, `test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot`, `.solve_card_image`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `test_tier_first_math_word_phonetic_pun_override_and_escalated_grace`, `main`, `build_sumopod_http_transport`, `Pay-to-Win Arbiter Tests`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `run_probe_cheap_smart`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `solve_cipher_deterministically`, `parse_user_info_balance`, `CallProgress`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`, `test_truncation_recovery_lowers_calibrated_confidence`, `test_warmup_pool_handles_read_timeout_and_partial_failures`, `test_dedupe_seats_vision_presolve_exclusion_playful_and_stray_tokens`, `test_night_turbo_manual_toggle_vision_exclusion_and_fallback_warning`, `test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release`, `test_streaming_chunks_and_partial_zero_err_resolution`, `test_tool_call_loop_executes_once_and_returns_json`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`, `.warmup_pool`, `server.py`?**
  _High betweenness centrality (0.102) - this node is a cross-community bridge._
- **Are the 42 inferred relationships involving `QuizSolver` (e.g. with `main()` and `main()`) actually correct?**
  _`QuizSolver` has 42 INFERRED edges - model-reasoned connections that need verification._
- **Should `Frontend UI & Frame Pipeline` be split into smaller, more focused modules?**
  _Cohesion score 0.05246913580246913 - nodes in this community are weakly interconnected._