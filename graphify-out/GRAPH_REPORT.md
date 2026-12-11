# Graph Report - kuis-shopee-1212  (2026-12-11)

## Corpus Check
- 28 files · ~197,684 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 3, .example 1, .ipynb 1)

## Summary
- 1604 nodes · 4215 edges · 87 communities (61 shown, 26 thin omitted)
- Extraction: 84% EXTRACTED · 16% INFERRED · 0% AMBIGUOUS · INFERRED: 665 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `0eccd858`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- get_profile
- Frontend UI & Frame Pipeline
- test_tri_ensemble_early_lock_2_of_3_cancels_third
- screen_layout.py
- Synthetic UI Test Suite
- reset_model_caps
- ocr_guard.py
- get_model_caps
- Web Search & Snippets
- .solve_card_image
- re
- TwoPhaseCardStateMachine
- ModelRuntimeState
- JSON & Stream Recovery
- _make_fake_response
- Any
- tunnel.py
- Libtesseract OCR Pool
- SumoPodClient
- Flask Waitress Server App
- Quiz Prompt Templates
- ._solve_eco_smart
- solver.py
- test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified
- create_app
- measure_card_dark_p5
- .pre_solve_question
- normalize_question_for_match
- run_local.py
- ._solve_tri_ensemble
- test_tier_first_math_word_phonetic_pun_override_and_escalated_grace
- config.py
- resolve_force_ipv4
- Pay-to-Win Arbiter Tests
- extract_status_code
- run_probe_cheap_smart
- benchmark.py
- adb_clicker.py
- solve_cipher_deterministically
- .warmup_pool
- ._collect_stream_parts
- CallProgress
- QuizSolver
- Graphify Agent Instructions
- Async Python Skill Patterns
- math_solver.py
- get_model_spec
- Python Architecture & Anti-Patterns
- Shopee Quiz Profiles & Calibration
- test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle
- PreSolveResult
- test_concurrent_phase1_atomic_dedup_and_top_chrome_mask
- Python Resource Cleanup Patterns
- Pytest AAA Patterns
- arithmetic_mismatch_needs_vision
- Python Type Safety Protocols
- Tailwind Design System Docs
- Frontend Design Skill
- Python Configuration Settings
- Python Error Handling Patterns
- Python Performance Optimization
- test_dedupe_seats_vision_presolve_exclusion_playful_and_stray_tokens
- crop_and_encode
- test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release
- Python Project Structure Docs
- Flask Python Skill
- Python Code Style Standards
- Smart OCR Skill
- Quiz Assistant Package Root
- extract_presearch_queries
- test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap
- test_phase2_single_flight_dedup_coalesces_concurrent_calls
- _riddle_kind
- test_wikimedia_html_stripping_and_user_agent
- test_warmup_pool_handles_read_timeout_and_partial_failures
- ModelCapabilities
- test_explicit_badge_no_shift_upward_retry_and_duplicate_option_gate
- test_multi_session_manifest_loading_and_grand_total_scoreboard
- test_two_phase_inflight_grace_and_cancellation
- record_call_start
- record_failover
- json
- AdbClicker

## God Nodes (most connected - your core abstractions)
1. `QuizSolver` - 139 edges
2. `SumoPodClient` - 131 edges
3. `reset_model_caps()` - 74 edges
4. `_make_dummy_jpeg_bytes()` - 67 edges
5. `create_app()` - 55 edges
6. `extract_structured_card_ocr()` - 49 edges
7. `get_model_caps()` - 45 edges
8. `_make_fake_response()` - 42 edges
9. `CallProgress` - 36 edges
10. `AdbClicker` - 36 edges

## Surprising Connections (you probably didn't know these)
- `test_persistent_tesseract_close_is_idempotent()` --uses--> `PersistentTesseract`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py
- `test_question_has_embedded_graphic_and_text_first_auto_vision_fallback()` --uses--> `StructuredCardOCR`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py
- `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap()` --uses--> `StructuredCardOCR`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py
- `test_tier_first_math_word_phonetic_pun_override_and_escalated_grace()` --uses--> `StructuredCardOCR`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py
- `test_blue_selection_vs_answer_key_reveal_and_pill_stillness()` --calls--> `is_answer_reveal_visual()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py

## Import Cycles
- None detected.

## Communities (87 total, 26 thin omitted)

### Community 0 - "get_profile"
Cohesion: 0.15
Nodes (16): default_benchmark_dir(), discover_live_sessions(), _evaluate_items(), has_live_benchmark_data(), _list_session_images(), print_benchmark_table(), resolve_session_dir(), run_dual_benchmark() (+8 more)

### Community 1 - "Frontend UI & Frame Pipeline"
Cohesion: 0.05
Nodes (71): analyzeCardFrame(), Main High-Contrast Answer Hero Card, appendTerminalLog(), applyOverlayBox(), Frontend Session & Card State Machine, connectEventStream() SSE Client, detectActivePhoneViewport(), detectWhiteCardBounds() (+63 more)

### Community 3 - "screen_layout.py"
Cohesion: 0.07
Nodes (30): LayoutCalibration, is_answer_reveal_visual(), classify_visual_screen_state(), count_visual_option_rows(), crop_to_active_phone_viewport(), detect_active_phone_viewport(), detect_active_phone_viewport_with_frame(), detect_option_boxes() (+22 more)

### Community 4 - "Synthetic UI Test Suite"
Cohesion: 0.03
Nodes (40): render_synthetic_shopee_screen(), compute_calibrated_confidence(), _build_synthetic_1080x2400_fixture(), _make_blurry_four_pill_card(), _render_answer_reveal_screen(), _render_question_only_screen(), test_active_cv_mask_gate_opt_a_anchor_no_tools_haiku_floor_and_dynamic_phase_dot(), test_answer_reveal_card_and_waiting_next_question_lifecycle() (+32 more)

### Community 5 - "reset_model_caps"
Cohesion: 0.09
Nodes (28): reset_model_caps(), _make_dummy_jpeg_bytes(), test_anthropic_and_multi_provider_request_shaping_and_balanced_json(), test_consistent_low_effort_across_turn1_and_turn2(), test_default_json_object_and_prompt_cache_stability(), test_footer_alignment_universal_stall_breaker_text_fallback_stopwords_and_autolock(), test_g35_cold_socket_wordplay_seeds_and_punchline_strength_tiebreak(), test_isolated_capability_degradation_on_400() (+20 more)

### Community 6 - "ocr_guard.py"
Cohesion: 0.05
Nodes (22): build_exclusion_search_query(), _cache_question_block_ocr(), classify_card_risk(), compute_visual_cache_key(), detect_emoji_visual_puzzle(), detect_exclusion_cue(), detect_lang_profile(), _detect_math_word_risk() (+14 more)

### Community 7 - "get_model_caps"
Cohesion: 0.20
Nodes (9): _usable(), _usable_v(), _usable(), _usable(), _maybe_launch_fast_backup(), _p2w_healthy(), get_model_caps(), is_model_in_cooldown() (+1 more)

### Community 8 - "Web Search & Snippets"
Cohesion: 0.08
Nodes (20): _run_bg(), _clean_text(), filter_relevant_results(), format_compact_snippets(), _is_lyrics_or_music_query(), is_source_ssl_disabled(), _is_ssl_error(), _is_word_or_idiom_query() (+12 more)

### Community 9 - ".solve_card_image"
Cohesion: 0.10
Nodes (6): detect_tts_lang(), has_tesseract(), question_has_embedded_graphic(), format_options_line(), _resolve_backup_fields(), format_source_diag()

### Community 10 - "re"
Cohesion: 0.07
Nodes (26): classify_non_quiz_screen(), classify_ocr_text(), _clean_leading_option_artifacts(), clean_ocr_edge_artifacts(), _clean_ocr_lines(), detect_card_phase(), _detect_leading_option_badge(), encode_vision_card() (+18 more)

### Community 11 - "TwoPhaseCardStateMachine"
Cohesion: 0.09
Nodes (10): resolve_transition_settle_ms(), analyze_masked_card_frame(), _build_interior_masks(), grid_diff(), luma_grid_diff(), _mask_has_cells(), MaskedFrameStabilityTracker, min_shifted_grid_diff() (+2 more)

### Community 12 - "ModelRuntimeState"
Cohesion: 0.33
Nodes (3): ModelRuntimeState, record_hedge(), record_transient_error()

### Community 13 - "JSON & Stream Recovery"
Cohesion: 0.11
Nodes (26): _extract_balanced_json_object(), _extract_numeric_field(), extract_partial_stream_answer(), _flatten_reasoning_text(), _normalize_aliases(), _normalize_alt_letter(), _normalize_idiom_variants(), _normalize_phonetic_scan() (+18 more)

### Community 14 - "_make_fake_response"
Cohesion: 0.08
Nodes (34): _make_fake_response(), _make_status_error(), test_alt_reason_guaranteed_and_clean_verified_eco_single(), _side_eff(), _side_effect(), test_balance_calculation_and_flask_routes(), test_eco_smart_circuit_breaker_and_cooldown_fallback(), _fake_pool_create() (+26 more)

### Community 15 - "Any"
Cohesion: 0.14
Nodes (8): _collect_bidirectional_pun_ctx(), _compute_auto_phonetic_pun(), extract_ocr_last_resort_answer(), _extract_positive_phonetic_hits(), _log_pun_scan(), _maybe_apply_phonetic_pun_override(), _merge_epistemic_fields(), _phonetic_scan_matches_letter()

### Community 16 - "tunnel.py"
Cohesion: 0.19
Nodes (5): ensure_cloudflared(), _next_retry_delay(), _read_log_tail(), run_cloudflare_tunnel(), _start_tunnel_once()

### Community 17 - "Libtesseract OCR Pool"
Cohesion: 0.08
Nodes (16): _clean_foreground_specks(), detect_embedded_graphic(), _find_interior_emoji_component(), find_option_badge_right_x(), is_valid_ocr_crop(), OCRGuardEngine, _run_one(), _pad_white_border() (+8 more)

### Community 18 - "SumoPodClient"
Cohesion: 0.10
Nodes (11): degrade_model_caps_on_400(), record_success(), SumoPodClient, test_bidirectional_pun_promo_prewarm_anthropic_jpeg_presolve_typo_and_fraction_solver(), test_client_keepalive_heartbeat_and_pool(), test_dashscope_param_mutual_exclusion_starvation_guard_and_joke_hedge_fresh_socket(), test_default_thinking_min_max_tokens_and_empty_content_stream_partial_recovery(), test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge() (+3 more)

### Community 19 - "Flask Waitress Server App"
Cohesion: 0.09
Nodes (11): build_local_url(), build_parser(), format_warmup_banner(), _is_addr_in_use(), _is_wsl_env(), main(), open_browser_best_effort(), parse_cli_args() (+3 more)

### Community 20 - "Quiz Prompt Templates"
Cohesion: 0.07
Nodes (20): _append_archetype_addenda(), build_ocr_fallback_user_prompt(), build_phonetic_scout_prompt(), build_presolve_system_prompt(), build_presolve_user_prompt(), build_riddle_lateral_system_prompt(), build_system_prompt(), build_text_quiz_user_prompt() (+12 more)

### Community 21 - "._solve_eco_smart"
Cohesion: 0.13
Nodes (15): _compute_dynamic_partner_grace(), _is_gemini_pro_flash(), _apply_joke_caps(), _arbitrate_risky_survivor(), _branch_b_diag(), _drop_pending_partners(), _format_two_votes(), _handle_risky_done() (+7 more)

### Community 22 - "solver.py"
Cohesion: 0.09
Nodes (15): clear_question_block_ocr_cache(), extract_question_number(), _canonical_num_token(), _distinctive_content_tokens(), _extract_norm_forms(), match_presolve_to_options(), MatchResult, _parse_spelled_number() (+7 more)

### Community 23 - "test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified"
Cohesion: 0.07
Nodes (4): test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified(), _fake_popen(), test_task1234_spectator_pill_adb_daemon_lite_presolve_and_ocr_crop(), test_windows_adb_exec_bypass_broken_pipe_shutdown_and_ui_badge()

### Community 24 - "create_app"
Cohesion: 0.06
Nodes (30): is_night_turbo_window(), resolve_option_settle_ms(), create_app(), adb_status(), adb_tap(), balance(), cancel_requests(), config_endpoint() (+22 more)

### Community 25 - "measure_card_dark_p5"
Cohesion: 0.20
Nodes (6): enhance_card_for_vision(), ensure_vit_resolution(), measure_card_dark_p5(), normalize_vision_jpeg(), _stretch_card_levels_arr(), test_deepseek_vit_resolution_alignment()

### Community 26 - ".pre_solve_question"
Cohesion: 0.10
Nodes (11): normalize_search_mode(), resolve_profile_key(), is_clean_phase1_question_text(), is_lyric_fill_in_blank(), is_option_dependent_question(), is_standalone_presolvable_riddle(), strip_card_boilerplate(), strip_ready_phase_lines() (+3 more)

### Community 27 - "normalize_question_for_match"
Cohesion: 0.17
Nodes (3): normalize_question_for_match(), question_similarity(), token_containment()

### Community 28 - "run_local.py"
Cohesion: 0.15
Nodes (6): main(), main(), _pick_free_port(), compute_stability_report(), print_stability_report(), load_api_key()

### Community 29 - "._solve_tri_ensemble"
Cohesion: 0.16
Nodes (15): _classify_punchline_mechanism(), _finalize_result(), _find_majority(), _format_votes(), _get_pun_auto(), _is_weak_joke_vote(), _launch_slot(), _maybe_launch_arbiter() (+7 more)

### Community 30 - "test_tier_first_math_word_phonetic_pun_override_and_escalated_grace"
Cohesion: 0.12
Nodes (5): find_bilingual_phonetic_pun_matches(), find_bilingual_phonetic_pun_scored(), normalize_english_to_id_phonetic(), _normalize_id_option_word(), test_tier_first_math_word_phonetic_pun_override_and_escalated_grace()

### Community 32 - "config.py"
Cohesion: 0.12
Nodes (5): is_colab(), is_default_thinking_model(), model_supports_thinking(), model_supports_vision(), _resolve_hard_deadline_sec()

### Community 33 - "resolve_force_ipv4"
Cohesion: 0.14
Nodes (3): resolve_force_ipv4(), build_sumopod_http_transport(), test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot()

### Community 35 - "extract_status_code"
Cohesion: 0.21
Nodes (5): _abort_branch_b_all(), _cancel_pending(), _consume_done(), extract_status_code(), is_transient_error()

### Community 36 - "run_probe_cheap_smart"
Cohesion: 0.20
Nodes (7): _estimate_card_cost(), fetch_live_model_ids(), load_cheap_smart_cards(), main(), resolve_live_model_id(), run_probe_cheap_smart(), resolve_live_card_path()

### Community 37 - "benchmark.py"
Cohesion: 0.11
Nodes (9): _draw_padlock_icon(), format_calibration_audit_lines(), format_cost_summary_line(), _load_font(), print_grand_total_scoreboard(), _resolve_sans_font_path(), _wrap_text_px(), render_card_zones_overlay() (+1 more)

### Community 38 - "adb_clicker.py"
Cohesion: 0.24
Nodes (4): get_adb_status(), get_default_adb_clicker(), _resolve_monkey_port(), tap_option()

### Community 39 - "solve_cipher_deterministically"
Cohesion: 0.06
Nodes (20): atbash_transform(), caesar_transform(), CipherResult, decode_a1z26(), decode_morse(), deduce_pair_rule(), extract_acrostic(), _match_decoded_to_options() (+12 more)

### Community 41 - "._collect_stream_parts"
Cohesion: 0.17
Nodes (6): _as_dict(), extract_completion_parts(), _get_field(), _normalize_tool_calls(), SoftDeadlineExceeded, model_dump()

### Community 43 - "QuizSolver"
Cohesion: 0.06
Nodes (24): QuizSolver, test_cipher_solver_emoji_lyric_translation_joke_pop_culture_and_opt_dep(), test_cli_warmup_banner_no_leakage_and_local_url_auth(), test_dynamic_card_snapping_hm_scoping_and_antistall_watchdogs(), test_eco_smart_zero_overhead_and_adaptive_escalate(), test_emergency_rescue_promotes_high_logic_over_low_guess_survivor(), test_force_ipv4_config_and_sumopod_transport_init(), test_joke_arbitration_blocks_low_guess_plus_fast_backup_over_g35() (+16 more)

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
Cohesion: 0.10
Nodes (9): get_model_spec(), _PreSolveCacheEntry, _format_two(), _role_prof(), _finalize(), _stop_pending(), _role_profile(), _default_caps_for_model() (+1 more)

### Community 48 - "Python Architecture & Anti-Patterns"
Cohesion: 0.40
Nodes (5): Python Anti-Patterns Review Checklist, Python Anti-Patterns Checklist Skill, Python Design Patterns Details, Python Design Patterns Skill, KISS, SRP, Composition Over Inheritance

### Community 49 - "Shopee Quiz Profiles & Calibration"
Cohesion: 0.40
Nodes (5): eco_smart Quiz Profile, Epistemic Confidence Calibration, Kuis Shopee 12.12 Project, pay_to_win Quiz Profile, Python Package Dependencies

### Community 51 - "PreSolveResult"
Cohesion: 0.40
Nodes (5): PreSolveResult, _failed(), test_match_presolve_to_options_and_guards(), _ps(), test_numeric_unit_presolve_match_km_disambiguation()

### Community 52 - "test_concurrent_phase1_atomic_dedup_and_top_chrome_mask"
Cohesion: 0.22
Nodes (4): test_concurrent_phase1_atomic_dedup_and_top_chrome_mask(), test_fuzzy_presolve_matching_and_concurrent_phase1_dedup(), _slow_presolve(), test_presolve_excludes_q4_eco_hedge_and_phase2_cancels_active()

### Community 53 - "Python Resource Cleanup Patterns"
Cohesion: 0.50
Nodes (4): Python Resource Management Details, ExitStack and AsyncExitStack, Context Managers (__enter__/__exit__), Python Resource Management Skill

### Community 54 - "Pytest AAA Patterns"
Cohesion: 0.67
Nodes (4): Python Testing Advanced Patterns, Python Testing Patterns Details, Arrange-Act-Assert (AAA) Pattern, Python Testing Patterns Skill

### Community 55 - "arithmetic_mismatch_needs_vision"
Cohesion: 0.40
Nodes (3): arithmetic_mismatch_needs_vision(), has_arithmetic_operator(), _is_arithmetic_question()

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
Cohesion: 0.16
Nodes (7): crop_and_encode(), detect_white_card_bounds_py(), _extract_raw_card_and_vision_jpeg(), init_session_manifest(), _render_sunburst_bg(), run_smoke_test(), test_white_card_cropper_active_and_spectator()

### Community 72 - "extract_presearch_queries"
Cohesion: 0.28
Nodes (4): extract_presearch_queries(), extract_quoted_spans(), should_presearch(), test_multiline_ocr_quote_extraction()

### Community 75 - "_riddle_kind"
Cohesion: 0.20
Nodes (5): calibrate_confidence(), _eco_verifier_for_risk(), _has_concrete_work_title(), _preferred_gemini_flash(), _riddle_kind()

### Community 77 - "test_warmup_pool_handles_read_timeout_and_partial_failures"
Cohesion: 0.20
Nodes (3): test_adb_devices_timeout_sanitized_and_status_not_flooded(), test_warmup_pool_handles_read_timeout_and_partial_failures(), _raise_timeout()

### Community 86 - "json"
Cohesion: 0.24
Nodes (4): build_standalone_notebook(), main(), load_live_session_cards(), load_live_session_items()

## Knowledge Gaps
- **44 isolated node(s):** `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks`, `asyncio Event Loop`, `Python Anti-Patterns Review Checklist` (+39 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 683 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **26 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `QuizSolver` connect `QuizSolver` to `get_profile`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`, `Synthetic UI Test Suite`, `reset_model_caps`, `get_model_caps`, `.solve_card_image`, `_make_fake_response`, `Any`, `SumoPodClient`, `Flask Waitress Server App`, `Quiz Prompt Templates`, `._solve_eco_smart`, `solver.py`, `test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified`, `create_app`, `.pre_solve_question`, `normalize_question_for_match`, `run_local.py`, `._solve_tri_ensemble`, `test_tier_first_math_word_phonetic_pun_override_and_escalated_grace`, `resolve_force_ipv4`, `Pay-to-Win Arbiter Tests`, `extract_status_code`, `benchmark.py`, `solve_cipher_deterministically`, `CallProgress`, `get_model_spec`, `test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `test_dedupe_seats_vision_presolve_exclusion_playful_and_stray_tokens`, `crop_and_encode`, `test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release`, `.pre_solve_cache_lock`, `extract_presearch_queries`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`, `test_two_phase_inflight_grace_and_cancellation`?**
  _High betweenness centrality (0.110) - this node is a cross-community bridge._
- **Are the 88 inferred relationships involving `QuizSolver` (e.g. with `main()` and `main()`) actually correct?**
  _`QuizSolver` has 88 INFERRED edges - model-reasoned connections that need verification._
- **What connects `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks` to the rest of the system?**
  _44 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Frontend UI & Frame Pipeline` be split into smaller, more focused modules?**
  _Cohesion score 0.05246913580246913 - nodes in this community are weakly interconnected._
- **Why does `AdbClicker` connect `AdbClicker` to `create_app`, `resolve_force_ipv4`, `adb_clicker.py`, `.tap_option`?**
  _High betweenness centrality (0.071) - this node is a cross-community bridge._
- **Are the 99 inferred relationships involving `SumoPodClient` (e.g. with `run_probe_cheap_smart()` and `main()`) actually correct?**
  _`SumoPodClient` has 99 INFERRED edges - model-reasoned connections that need verification._
- **Should `screen_layout.py` be split into smaller, more focused modules?**
  _Cohesion score 0.07139079851930195 - nodes in this community are weakly interconnected._