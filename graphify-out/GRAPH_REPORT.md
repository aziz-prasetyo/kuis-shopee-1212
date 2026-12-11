# Graph Report - kuis-shopee-1212  (2026-12-11)

## Corpus Check
- 28 files · ~194,342 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 3, .example 1, .ipynb 1)

## Summary
- 1575 nodes · 3932 edges · 80 communities (58 shown, 22 thin omitted)
- Extraction: 83% EXTRACTED · 17% INFERRED · 0% AMBIGUOUS · INFERRED: 660 edges (avg confidence: 0.86)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `c8f549b8`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- get_profile
- Frontend UI & Frame Pipeline
- test_tri_ensemble_early_lock_2_of_3_cancels_third
- screen_layout.py
- Synthetic UI Test Suite
- _make_dummy_jpeg_bytes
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
- _make_status_error
- AdbClicker
- Any
- ._solve_tri_ensemble
- is_answer_reveal_card
- server.py
- resolve_force_ipv4
- Pay-to-Win Arbiter Tests
- SSE Quiz Event Bus
- run_probe_cheap_smart
- benchmark.py
- server.py
- re
- .warmup_pool
- test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle
- render_synthetic_shopee_screen
- reset_model_caps
- Graphify Agent Instructions
- Async Python Skill Patterns
- extract_completion_parts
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
- parse_user_info_balance
- crop_and_encode
- test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot
- Python Project Structure Docs
- Flask Python Skill
- Python Code Style Standards
- Smart OCR Skill
- Quiz Assistant Package Root
- classify_card_risk
- test_wikimedia_html_stripping_and_user_agent
- test_warmup_pool_handles_read_timeout_and_partial_failures
- run_local.py
- load_api_key
- tap_option
- json

## God Nodes (most connected - your core abstractions)
1. `SumoPodClient` - 128 edges
2. `QuizSolver` - 91 edges
3. `reset_model_caps()` - 73 edges
4. `_make_dummy_jpeg_bytes()` - 66 edges
5. `create_app()` - 55 edges
6. `extract_structured_card_ocr()` - 47 edges
7. `_make_fake_response()` - 42 edges
8. `AdbClicker` - 41 edges
9. `get_model_caps()` - 39 edges
10. `CallProgress` - 34 edges

## Surprising Connections (you probably didn't know these)
- `test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot()` --uses--> `AdbClicker`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/adb_clicker.py
- `test_adb_devices_timeout_sanitized_and_status_not_flooded()` --uses--> `AdbClicker`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/adb_clicker.py
- `test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified()` --uses--> `AdbClicker`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/adb_clicker.py
- `test_fast_adb_monkey_reason_first_acrostic_practice_cv_and_stacked_ui()` --uses--> `AdbClicker`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/adb_clicker.py
- `test_task1234_spectator_pill_adb_daemon_lite_presolve_and_ocr_crop()` --uses--> `AdbClicker`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/adb_clicker.py

## Import Cycles
- None detected.

## Communities (80 total, 22 thin omitted)

### Community 0 - "get_profile"
Cohesion: 0.17
Nodes (11): default_benchmark_dir(), discover_live_sessions(), has_live_benchmark_data(), init_session_manifest(), _list_session_images(), resolve_session_dir(), run_dual_benchmark(), run_live_session() (+3 more)

### Community 1 - "Frontend UI & Frame Pipeline"
Cohesion: 0.05
Nodes (71): analyzeCardFrame(), Main High-Contrast Answer Hero Card, appendTerminalLog(), applyOverlayBox(), Frontend Session & Card State Machine, connectEventStream() SSE Client, detectActivePhoneViewport(), detectWhiteCardBounds() (+63 more)

### Community 2 - "test_tri_ensemble_early_lock_2_of_3_cancels_third"
Cohesion: 0.17
Nodes (8): test_anthropic_and_multi_provider_request_shaping_and_balanced_json(), _side_effect(), test_isolated_capability_degradation_on_400(), _side_effect(), test_tri_ensemble_early_lock_2_of_3_cancels_third(), _side_effect(), test_tri_ensemble_tie_breaker_majority(), _side_effect()

### Community 3 - "screen_layout.py"
Cohesion: 0.08
Nodes (27): LayoutCalibration, classify_visual_screen_state(), count_visual_option_rows(), crop_to_active_phone_viewport(), detect_active_phone_viewport(), detect_active_phone_viewport_with_frame(), detect_option_boxes(), detect_post_quiz_summary_visual() (+19 more)

### Community 4 - "Synthetic UI Test Suite"
Cohesion: 0.04
Nodes (18): compute_calibrated_confidence(), _build_synthetic_1080x2400_fixture(), _make_blurry_four_pill_card(), test_confidence_calibration(), test_detect_card_phase_and_vision_fallback(), test_early_return_quorum_cuts_off_slow_ddgs(), test_explicit_badge_no_shift_upward_retry_and_duplicate_option_gate(), test_lyric_quorum_does_not_cutoff_slow_web_ddgs_when_lrclib_empty() (+10 more)

### Community 5 - "_make_dummy_jpeg_bytes"
Cohesion: 0.08
Nodes (16): _make_dummy_jpeg_bytes(), test_balance_calculation_and_flask_routes(), test_bidirectional_pun_promo_prewarm_anthropic_jpeg_presolve_typo_and_fraction_solver(), test_cipher_solver_emoji_lyric_translation_joke_pop_culture_and_opt_dep(), test_emergency_rescue_promotes_high_logic_over_low_guess_survivor(), test_joke_partner_grace_5800ms_ceiling_and_2800ms_zero_byte_backup(), test_pay_to_win_stall_rescue_fires_with_partial_bytes_and_grace_cap(), test_phase2_inflight_grace_1400ms_and_math_fast_handoff() (+8 more)

### Community 6 - "ocr_guard.py"
Cohesion: 0.07
Nodes (21): _cache_question_block_ocr(), classify_ocr_text(), _clean_ocr_lines(), compute_visual_cache_key(), detect_lang_profile(), _detect_leading_option_badge(), extract_high_contrast_text(), extract_structured_card_ocr() (+13 more)

### Community 7 - "SumoPodClient"
Cohesion: 0.06
Nodes (24): get_model_caps(), SumoPodClient, test_active_cv_mask_gate_opt_a_anchor_no_tools_haiku_floor_and_dynamic_phase_dot(), _capture_p2w_riddle(), test_cli_warmup_banner_no_leakage_and_local_url_auth(), test_client_keepalive_heartbeat_and_pool(), test_dashscope_param_mutual_exclusion_starvation_guard_and_joke_hedge_fresh_socket(), test_default_thinking_min_max_tokens_and_empty_content_stream_partial_recovery() (+16 more)

### Community 8 - "Web Search & Snippets"
Cohesion: 0.08
Nodes (20): _run_bg(), _clean_text(), filter_relevant_results(), format_compact_snippets(), _is_lyrics_or_music_query(), is_source_ssl_disabled(), _is_ssl_error(), _is_word_or_idiom_query() (+12 more)

### Community 9 - ".solve_card_image"
Cohesion: 0.07
Nodes (9): normalize_search_mode(), strip_ready_phase_lines(), extract_ocr_last_resort_answer(), format_options_line(), normalize_question_for_match(), normalize_question_key(), question_similarity(), QuizSolver (+1 more)

### Community 10 - "detect_card_phase"
Cohesion: 0.09
Nodes (16): classify_non_quiz_screen(), _clean_leading_option_artifacts(), clean_ocr_edge_artifacts(), detect_card_phase(), extract_ocr_question_and_options(), is_clean_phase1_question_text(), _is_math_expr_question_text(), normalize_ocr_whitespace() (+8 more)

### Community 11 - "TwoPhaseCardStateMachine"
Cohesion: 0.12
Nodes (5): analyze_masked_card_frame(), MaskedFrameStabilityTracker, _to_rgb_image(), TwoPhaseCardStateMachine, test_frontend_persistent_answer_display_and_blue_lock_waiting_state()

### Community 12 - "sumopod_client.py"
Cohesion: 0.08
Nodes (15): is_default_thinking_model(), model_supports_thinking(), model_supports_vision(), _default_caps_for_model(), degrade_model_caps_on_400(), get_model_state_snapshot(), ModelCapabilities, ModelRuntimeState (+7 more)

### Community 13 - "JSON & Stream Recovery"
Cohesion: 0.10
Nodes (22): _extract_balanced_json_object(), extract_partial_stream_answer(), _flatten_reasoning_text(), _normalize_aliases(), _normalize_alt_letter(), _normalize_idiom_variants(), _normalize_phonetic_scan(), _normalize_punchline_strength() (+14 more)

### Community 14 - "_make_fake_response"
Cohesion: 0.08
Nodes (28): _make_fake_response(), test_alt_reason_guaranteed_and_clean_verified_eco_single(), _side_eff(), test_consistent_low_effort_across_turn1_and_turn2(), test_eco_smart_circuit_breaker_and_cooldown_fallback(), _fake_pool_create(), test_extract_completion_parts_defensive(), test_fuzzy_containment_cache_tiny_crop_and_phase1_noise_guards() (+20 more)

### Community 15 - "_resolve_authority"
Cohesion: 0.09
Nodes (20): _classify_punchline_mechanism(), _collect_bidirectional_pun_ctx(), _compute_auto_phonetic_pun(), _extract_positive_phonetic_hits(), _log_pun_scan(), _maybe_apply_phonetic_pun_override(), _merge_epistemic_fields(), _phonetic_scan_matches_letter() (+12 more)

### Community 16 - "tunnel.py"
Cohesion: 0.17
Nodes (5): ensure_cloudflared(), _next_retry_delay(), _read_log_tail(), run_cloudflare_tunnel(), _start_tunnel_once()

### Community 17 - "Libtesseract OCR Pool"
Cohesion: 0.07
Nodes (17): _clean_foreground_specks(), detect_embedded_graphic(), _find_interior_emoji_component(), find_option_badge_right_x(), get_ocr_engine(), is_valid_ocr_crop(), OCRGuardEngine, _run_one() (+9 more)

### Community 18 - "CallProgress"
Cohesion: 0.09
Nodes (5): build_wordplay_seeds_system_prompt(), _InFlightHandle, _branch_b_diag(), CallProgress, _parse_web_search_query()

### Community 19 - "Flask Waitress Server App"
Cohesion: 0.12
Nodes (8): build_local_url(), format_warmup_banner(), _is_addr_in_use(), _is_wsl_env(), main(), open_browser_best_effort(), resolve_bind_port(), _sanitize_status_codes()

### Community 20 - "Quiz Prompt Templates"
Cohesion: 0.08
Nodes (18): _append_archetype_addenda(), build_ocr_fallback_user_prompt(), build_phonetic_scout_prompt(), build_presolve_system_prompt(), build_presolve_user_prompt(), build_riddle_lateral_system_prompt(), build_system_prompt(), build_text_quiz_user_prompt() (+10 more)

### Community 21 - "Model Routing & Partner Grace"
Cohesion: 0.08
Nodes (22): get_model_spec(), calibrate_confidence(), _compute_dynamic_partner_grace(), _eco_verifier_for_risk(), _has_concrete_work_title(), _is_gemini_pro_flash(), _preferred_gemini_flash(), _format_two() (+14 more)

### Community 22 - "solver.py"
Cohesion: 0.06
Nodes (23): clear_question_block_ocr_cache(), detect_tts_lang(), extract_question_number(), has_tesseract(), arithmetic_mismatch_needs_vision(), _canonical_num_token(), _distinctive_content_tokens(), _extract_norm_forms() (+15 more)

### Community 23 - "test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified"
Cohesion: 0.12
Nodes (3): test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified(), _fake_popen(), test_windows_adb_exec_bypass_broken_pipe_shutdown_and_ui_badge()

### Community 24 - "create_app"
Cohesion: 0.08
Nodes (27): is_night_turbo_window(), create_app(), adb_status(), adb_tap(), balance(), cancel_requests(), config_endpoint(), control_spectator() (+19 more)

### Community 25 - "encode_vision_card"
Cohesion: 0.22
Nodes (6): encode_vision_card(), enhance_card_for_vision(), ensure_vit_resolution(), normalize_vision_jpeg(), _stretch_card_levels_arr(), test_deepseek_vit_resolution_alignment()

### Community 26 - "_make_status_error"
Cohesion: 0.12
Nodes (12): _make_status_error(), test_eco_smart_solo_hedge_verify_and_risky_dual_routing(), _rsk_v400_complete(), test_eco_smart_zero_err_ocr_fallback_when_all_models_fail(), test_next_gen_model_stack_runtime_fallbacks_and_wordplay_seeds_keys(), _side_fb(), _kw_side(), test_streaming_chunks_and_partial_zero_err_resolution() (+4 more)

### Community 28 - "Any"
Cohesion: 0.24
Nodes (5): compute_stability_report(), print_stability_report(), run_set_b(), run_smoke_test(), _summarize_dry_run_rows()

### Community 29 - "._solve_tri_ensemble"
Cohesion: 0.15
Nodes (13): _usable(), _usable(), _cancel_pending(), _consume_done(), _launch_slot(), _maybe_launch_arbiter(), _maybe_launch_fast_backup(), _p2w_healthy() (+5 more)

### Community 32 - "server.py"
Cohesion: 0.14
Nodes (7): parse_cli_args(), resolve_force_ipv4(), _resolve_hard_deadline_sec(), resolve_option_settle_ms(), resolve_profile_key(), resolve_transition_settle_ms(), test_cli_arg_parsing_env_defaults_and_clamping()

### Community 36 - "run_probe_cheap_smart"
Cohesion: 0.23
Nodes (6): _estimate_card_cost(), fetch_live_model_ids(), load_cheap_smart_cards(), main(), resolve_live_model_id(), run_probe_cheap_smart()

### Community 37 - "benchmark.py"
Cohesion: 0.16
Nodes (5): _draw_padlock_icon(), _load_font(), resolve_live_card_path(), _resolve_sans_font_path(), _wrap_text_px()

### Community 39 - "re"
Cohesion: 0.05
Nodes (36): atbash_transform(), caesar_transform(), CipherResult, decode_a1z26(), decode_morse(), deduce_pair_rule(), extract_acrostic(), _match_decoded_to_options() (+28 more)

### Community 42 - "render_synthetic_shopee_screen"
Cohesion: 0.08
Nodes (21): render_synthetic_shopee_screen(), _render_answer_reveal_screen(), _render_question_only_screen(), test_answer_reveal_card_and_waiting_next_question_lifecycle(), test_black_bar_auto_trim_pillarbox_letterbox_and_ui_hook(), test_blue_selection_vs_answer_key_reveal_and_pill_stillness(), test_expanded_option_dependent_deferral_and_solved_dedup(), _full_create() (+13 more)

### Community 43 - "reset_model_caps"
Cohesion: 0.07
Nodes (14): reset_model_caps(), test_default_json_object_and_prompt_cache_stability(), test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge(), test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release(), test_footer_alignment_universal_stall_breaker_text_fallback_stopwords_and_autolock(), test_joke_arbitration_blocks_low_guess_plus_fast_backup_over_g35(), test_joke_safety_hedge_at_4s_rescue_and_authority_preference(), test_niche_local_trivia_inapp_and_luna_uncertain_g35_escalate() (+6 more)

### Community 44 - "Graphify Agent Instructions"
Cohesion: 0.33
Nodes (7): graphify-out/graph.json, graphify-out/GRAPH_REPORT.md, graphify, graphify CLI Commands, graphify-out/ Knowledge Graph, Subagent Graph-First Rule, graphify-out/wiki/index.md

### Community 45 - "Async Python Skill Patterns"
Cohesion: 0.33
Nodes (6): AsyncDatabaseConnection, Async Python Patterns Details, WebSocketServer, Coroutines and Tasks, Async Python Patterns Skill, asyncio Event Loop

### Community 46 - "extract_completion_parts"
Cohesion: 0.47
Nodes (5): _as_dict(), extract_completion_parts(), _get_field(), _normalize_tool_calls(), model_dump()

### Community 47 - "._presolve_eco_smart"
Cohesion: 0.14
Nodes (5): _presolve_answers_equivalent(), _PreSolveCacheEntry, _finalize(), _find_agreement(), _stop_pending()

### Community 48 - "Python Architecture & Anti-Patterns"
Cohesion: 0.40
Nodes (5): Python Anti-Patterns Review Checklist, Python Anti-Patterns Checklist Skill, Python Design Patterns Details, Python Design Patterns Skill, KISS, SRP, Composition Over Inheritance

### Community 49 - "Shopee Quiz Profiles & Calibration"
Cohesion: 0.40
Nodes (5): eco_smart Quiz Profile, Epistemic Confidence Calibration, Kuis Shopee 12.12 Project, pay_to_win Quiz Profile, Python Package Dependencies

### Community 50 - "print_grand_total_scoreboard"
Cohesion: 0.13
Nodes (8): format_calibration_audit_lines(), format_cost_summary_line(), print_benchmark_table(), print_grand_total_scoreboard(), test_benchmark_cost_summary_handles_balances_and_none(), test_benchmark_summary_reports_hedge_counts(), test_grand_total_eco_smart_columns_and_calibration_audit(), test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap()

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
Cohesion: 0.17
Nodes (8): crop_and_encode(), detect_white_card_bounds_py(), _evaluate_items(), _extract_raw_card_and_vision_jpeg(), _render_sunburst_bg(), render_card_zones_overlay(), StructuredCardOCR, test_white_card_cropper_active_and_spectator()

### Community 72 - "classify_card_risk"
Cohesion: 0.09
Nodes (15): classify_card_risk(), detect_emoji_visual_puzzle(), _detect_math_word_risk(), detect_riddle_joke(), extract_ocr_options(), extract_presearch_queries(), extract_quoted_spans(), is_lyric_fill_in_blank() (+7 more)

### Community 77 - "test_warmup_pool_handles_read_timeout_and_partial_failures"
Cohesion: 0.20
Nodes (3): test_adb_devices_timeout_sanitized_and_status_not_flooded(), test_warmup_pool_handles_read_timeout_and_partial_failures(), _raise_timeout()

### Community 80 - "run_local.py"
Cohesion: 0.15
Nodes (5): main(), main(), _pick_free_port(), build_parser(), load_api_key()

### Community 85 - "tap_option"
Cohesion: 0.29
Nodes (3): get_adb_status(), get_default_adb_clicker(), tap_option()

### Community 86 - "json"
Cohesion: 0.24
Nodes (4): build_standalone_notebook(), main(), load_live_session_cards(), load_live_session_items()

## Knowledge Gaps
- **44 isolated node(s):** `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks`, `asyncio Event Loop`, `Python Anti-Patterns Review Checklist` (+39 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 671 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **22 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `SumoPodClient` connect `SumoPodClient` to `test_tri_ensemble_early_lock_2_of_3_cancels_third`, `screen_layout.py`, `Synthetic UI Test Suite`, `_make_dummy_jpeg_bytes`, `.solve_card_image`, `TwoPhaseCardStateMachine`, `sumopod_client.py`, `JSON & Stream Recovery`, `_make_fake_response`, `CallProgress`, `Flask Waitress Server App`, `Quiz Prompt Templates`, `solver.py`, `create_app`, `_make_status_error`, `resolve_force_ipv4`, `Pay-to-Win Arbiter Tests`, `run_probe_cheap_smart`, `server.py`, `re`, `.warmup_pool`, `test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle`, `render_synthetic_shopee_screen`, `reset_model_caps`, `print_grand_total_scoreboard`, `test_task1234_spectator_pill_adb_daemon_lite_presolve_and_ocr_crop`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `parse_user_info_balance`, `test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot`, `test_warmup_pool_handles_read_timeout_and_partial_failures`, `run_local.py`?**
  _High betweenness centrality (0.107) - this node is a cross-community bridge._
- **Are the 97 inferred relationships involving `SumoPodClient` (e.g. with `run_probe_cheap_smart()` and `main()`) actually correct?**
  _`SumoPodClient` has 97 INFERRED edges - model-reasoned connections that need verification._
- **What connects `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks` to the rest of the system?**
  _44 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Frontend UI & Frame Pipeline` be split into smaller, more focused modules?**
  _Cohesion score 0.05246913580246913 - nodes in this community are weakly interconnected._
- **Why does `AdbClicker` connect `AdbClicker` to `test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot`, `server.py`, `test_warmup_pool_handles_read_timeout_and_partial_failures`, `tunnel.py`, `test_task1234_spectator_pill_adb_daemon_lite_presolve_and_ocr_crop`, `test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified`, `tap_option`, `._probe_monkey_bridge`, `create_app`, `.tap_option`?**
  _High betweenness centrality (0.064) - this node is a cross-community bridge._
- **Are the 42 inferred relationships involving `QuizSolver` (e.g. with `main()` and `main()`) actually correct?**
  _`QuizSolver` has 42 INFERRED edges - model-reasoned connections that need verification._
- **Should `screen_layout.py` be split into smaller, more focused modules?**
  _Cohesion score 0.07832080200501253 - nodes in this community are weakly interconnected._