# Graph Report - kuis-shopee-1212  (2026-12-09)

## Corpus Check
- 28 files · ~188,877 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 3, .example 1, .ipynb 1)

## Summary
- 1528 nodes · 4042 edges · 75 communities (56 shown, 19 thin omitted)
- Extraction: 83% EXTRACTED · 17% INFERRED · 0% AMBIGUOUS · INFERRED: 700 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `a131512b`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- get_profile
- Frontend UI & Frame Pipeline
- re
- numpy
- Synthetic UI Test Suite
- QuizSolver
- encode_vision_card
- Any
- Web Search & Snippets
- Search & Answer Guards
- detect_card_phase
- frame_stability.py
- sumopod_client.py
- JSON & Stream Recovery
- Fake Response Test Helpers
- ._presolve_eco_smart
- AdbClicker
- Libtesseract OCR Pool
- CallProgress
- Flask Waitress Server App
- Quiz Prompt Templates
- Model Routing & Partner Grace
- Option Alignment Matcher
- run_local.py
- create_app
- extract_structured_card_ocr
- test_eco_smart_solo_hedge_verify_and_risky_dual_routing
- test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge
- ocr_guard.py
- ._solve_tri_ensemble
- Config Profile Resolution
- classify_card_risk
- config.py
- test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot
- Pay-to-Win Arbiter Tests
- SSE Quiz Event Bus
- io
- benchmark.py
- test_wordplay_seed_prewarm_and_compact_joke_caps
- crop_and_encode
- json
- resolve_transition_settle_ms
- adb_clicker.py
- SumoPodClient
- Graphify Agent Instructions
- Async Python Skill Patterns
- test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release
- test_tri_ensemble_early_lock_2_of_3_cancels_third
- Python Architecture & Anti-Patterns
- Shopee Quiz Profiles & Calibration
- test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap
- Any
- test_concurrent_phase1_atomic_dedup_and_top_chrome_mask
- Python Resource Cleanup Patterns
- Pytest AAA Patterns
- test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified
- Python Type Safety Protocols
- Tailwind Design System Docs
- Frontend Design Skill
- Python Configuration Settings
- Python Error Handling Patterns
- Python Performance Optimization
- _InFlightHandle
- extract_completion_parts
- test_multi_session_manifest_loading_and_grand_total_scoreboard
- Python Project Structure Docs
- Flask Python Skill
- Python Code Style Standards
- Smart OCR Skill
- Quiz Assistant Package Root
- test_niche_local_trivia_inapp_and_luna_uncertain_g35_escalate
- test_wikimedia_html_stripping_and_user_agent
- test_warmup_pool_handles_read_timeout_and_partial_failures
- test_phase2_single_flight_dedup_coalesces_concurrent_calls

## God Nodes (most connected - your core abstractions)
1. `QuizSolver` - 134 edges
2. `SumoPodClient` - 127 edges
3. `reset_model_caps()` - 72 edges
4. `_make_dummy_jpeg_bytes()` - 66 edges
5. `create_app()` - 54 edges
6. `extract_structured_card_ocr()` - 46 edges
7. `_make_fake_response()` - 42 edges
8. `get_model_caps()` - 38 edges
9. `AdbClicker` - 34 edges
10. `CallProgress` - 34 edges

## Surprising Connections (you probably didn't know these)
- `test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot()` --uses--> `AdbClicker`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/adb_clicker.py
- `test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified()` --uses--> `AdbClicker`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/adb_clicker.py
- `test_fast_adb_monkey_reason_first_acrostic_practice_cv_and_stacked_ui()` --uses--> `AdbClicker`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/adb_clicker.py
- `test_windows_adb_exec_bypass_broken_pipe_shutdown_and_ui_badge()` --uses--> `AdbClicker`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/adb_clicker.py
- `test_bidirectional_pun_promo_prewarm_anthropic_jpeg_presolve_typo_and_fraction_solver()` --uses--> `PreSolveResult`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/solver.py

## Import Cycles
- None detected.

## Communities (75 total, 19 thin omitted)

### Community 0 - "get_profile"
Cohesion: 0.16
Nodes (12): default_benchmark_dir(), discover_live_sessions(), has_live_benchmark_data(), init_session_manifest(), _list_session_images(), load_live_session_items(), resolve_session_dir(), run_dual_benchmark() (+4 more)

### Community 1 - "Frontend UI & Frame Pipeline"
Cohesion: 0.05
Nodes (71): analyzeCardFrame(), Main High-Contrast Answer Hero Card, appendTerminalLog(), applyOverlayBox(), Frontend Session & Card State Machine, connectEventStream() SSE Client, detectActivePhoneViewport(), detectWhiteCardBounds() (+63 more)

### Community 2 - "re"
Cohesion: 0.05
Nodes (36): atbash_transform(), caesar_transform(), CipherResult, decode_a1z26(), decode_morse(), deduce_pair_rule(), extract_acrostic(), _match_decoded_to_options() (+28 more)

### Community 3 - "numpy"
Cohesion: 0.08
Nodes (25): LayoutCalibration, is_answer_reveal_visual(), classify_visual_screen_state(), count_visual_option_rows(), crop_to_active_phone_viewport(), detect_active_phone_viewport(), detect_active_phone_viewport_with_frame(), detect_option_boxes() (+17 more)

### Community 4 - "Synthetic UI Test Suite"
Cohesion: 0.03
Nodes (39): render_synthetic_shopee_screen(), compute_calibrated_confidence(), _build_synthetic_1080x2400_fixture(), _make_blurry_four_pill_card(), _render_answer_reveal_screen(), _render_question_only_screen(), test_answer_reveal_card_and_waiting_next_question_lifecycle(), test_black_bar_auto_trim_pillarbox_letterbox_and_ui_hook() (+31 more)

### Community 5 - "QuizSolver"
Cohesion: 0.06
Nodes (23): QuizSolver, _make_dummy_jpeg_bytes(), test_eco_smart_zero_overhead_and_adaptive_escalate(), test_emergency_rescue_promotes_high_logic_over_low_guess_survivor(), test_footer_alignment_universal_stall_breaker_text_fallback_stopwords_and_autolock(), test_joke_arbitration_blocks_low_guess_plus_fast_backup_over_g35(), test_joke_partner_grace_5800ms_ceiling_and_2800ms_zero_byte_backup(), test_joke_safety_hedge_at_4s_rescue_and_authority_preference() (+15 more)

### Community 6 - "encode_vision_card"
Cohesion: 0.22
Nodes (6): encode_vision_card(), enhance_card_for_vision(), ensure_vit_resolution(), normalize_vision_jpeg(), _stretch_card_levels_arr(), test_deepseek_vit_resolution_alignment()

### Community 7 - "Any"
Cohesion: 0.17
Nodes (7): _collect_bidirectional_pun_ctx(), _compute_auto_phonetic_pun(), _extract_positive_phonetic_hits(), _log_pun_scan(), _maybe_apply_phonetic_pun_override(), _phonetic_scan_matches_letter(), _has_unique_phonetic_corroboration()

### Community 8 - "Web Search & Snippets"
Cohesion: 0.06
Nodes (26): _estimate_card_cost(), fetch_live_model_ids(), load_cheap_smart_cards(), main(), resolve_live_model_id(), run_probe_cheap_smart(), _run_bg(), _clean_text() (+18 more)

### Community 9 - "Search & Answer Guards"
Cohesion: 0.07
Nodes (12): normalize_search_mode(), is_lyric_fill_in_blank(), is_option_dependent_question(), is_standalone_presolvable_riddle(), strip_spectator_banner_text(), extract_ocr_last_resort_answer(), format_options_line(), normalize_question_for_match() (+4 more)

### Community 10 - "detect_card_phase"
Cohesion: 0.09
Nodes (18): classify_non_quiz_screen(), _clean_leading_option_artifacts(), detect_card_phase(), extract_ocr_question_and_options(), is_answer_reveal_card(), is_clean_phase1_question_text(), _is_math_expr_question_text(), normalize_ocr_whitespace() (+10 more)

### Community 11 - "frame_stability.py"
Cohesion: 0.13
Nodes (4): analyze_masked_card_frame(), MaskedFrameStabilityTracker, _to_rgb_image(), TwoPhaseCardStateMachine

### Community 12 - "sumopod_client.py"
Cohesion: 0.09
Nodes (14): model_supports_vision(), build_wordplay_seeds_system_prompt(), _default_caps_for_model(), _extract_numeric_field(), get_model_state_snapshot(), ModelCapabilities, ModelRuntimeState, parse_answer_text() (+6 more)

### Community 13 - "JSON & Stream Recovery"
Cohesion: 0.10
Nodes (23): _extract_balanced_json_object(), extract_partial_stream_answer(), _flatten_reasoning_text(), _normalize_aliases(), _normalize_alt_letter(), _normalize_idiom_variants(), _normalize_phonetic_scan(), _normalize_punchline_strength() (+15 more)

### Community 14 - "Fake Response Test Helpers"
Cohesion: 0.10
Nodes (34): _make_fake_response(), _make_status_error(), test_alt_reason_guaranteed_and_clean_verified_eco_single(), _side_eff(), test_anthropic_and_multi_provider_request_shaping_and_balanced_json(), _side_effect(), test_balance_calculation_and_flask_routes(), test_eco_smart_circuit_breaker_and_cooldown_fallback() (+26 more)

### Community 15 - "._presolve_eco_smart"
Cohesion: 0.08
Nodes (10): calibrate_confidence(), _eco_verifier_for_risk(), _has_concrete_work_title(), _preferred_gemini_flash(), _presolve_answers_equivalent(), _PreSolveCacheEntry, _finalize(), _find_agreement() (+2 more)

### Community 17 - "Libtesseract OCR Pool"
Cohesion: 0.10
Nodes (11): _clean_foreground_specks(), get_ocr_engine(), is_valid_ocr_crop(), OCRGuardEngine, _run_one(), _pad_white_border(), PersistentTesseract, _safe_ocr_crop() (+3 more)

### Community 18 - "CallProgress"
Cohesion: 0.10
Nodes (4): CallProgress, degrade_model_caps_on_400(), record_success(), test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle()

### Community 19 - "Flask Waitress Server App"
Cohesion: 0.11
Nodes (8): build_local_url(), format_warmup_banner(), _is_addr_in_use(), _is_wsl_env(), main(), open_browser_best_effort(), resolve_bind_port(), _sanitize_status_codes()

### Community 20 - "Quiz Prompt Templates"
Cohesion: 0.09
Nodes (16): _append_archetype_addenda(), build_ocr_fallback_user_prompt(), build_phonetic_scout_prompt(), build_presolve_system_prompt(), build_presolve_user_prompt(), build_riddle_lateral_system_prompt(), build_system_prompt(), build_text_quiz_user_prompt() (+8 more)

### Community 21 - "Model Routing & Partner Grace"
Cohesion: 0.08
Nodes (21): get_model_spec(), _compute_dynamic_partner_grace(), _is_gemini_pro_flash(), _format_two(), _role_prof(), _abort_branch_b_all(), _apply_joke_caps(), _arbitrate_risky_survivor() (+13 more)

### Community 22 - "Option Alignment Matcher"
Cohesion: 0.06
Nodes (23): detect_tts_lang(), extract_question_number(), has_tesseract(), _canonical_num_token(), _distinctive_content_tokens(), _extract_norm_forms(), match_presolve_to_options(), MatchResult (+15 more)

### Community 24 - "create_app"
Cohesion: 0.08
Nodes (27): is_night_turbo_window(), create_app(), adb_status(), adb_tap(), balance(), cancel_requests(), config_endpoint(), control_spectator() (+19 more)

### Community 25 - "extract_structured_card_ocr"
Cohesion: 0.11
Nodes (13): _cache_blok_soal_ocr(), classify_ocr_text(), _clean_ocr_lines(), _detect_leading_option_badge(), extract_high_contrast_text(), extract_structured_card_ocr(), has_valid_four_options(), measure_card_dark_p5() (+5 more)

### Community 28 - "ocr_guard.py"
Cohesion: 0.07
Nodes (13): clear_blok_soal_ocr_cache(), compute_visual_cache_key(), detect_embedded_graphic(), detect_lang_profile(), _find_interior_emoji_component(), is_joke_riddle(), _lookup_reusable_blok_soal_ocr(), _needs_multiline_psm() (+5 more)

### Community 29 - "._solve_tri_ensemble"
Cohesion: 0.12
Nodes (22): _classify_punchline_mechanism(), _usable(), _usable(), _cancel_pending(), _consume_done(), _finalize_result(), _find_majority(), _format_votes() (+14 more)

### Community 30 - "Config Profile Resolution"
Cohesion: 0.17
Nodes (6): resolve_profile_key(), ensure_cloudflared(), _next_retry_delay(), _read_log_tail(), run_cloudflare_tunnel(), _start_tunnel_once()

### Community 31 - "classify_card_risk"
Cohesion: 0.12
Nodes (10): classify_card_risk(), detect_emoji_visual_puzzle(), _detect_math_word_risk(), detect_riddle_joke(), extract_ocr_options(), extract_presearch_queries(), extract_quoted_spans(), should_presearch() (+2 more)

### Community 32 - "config.py"
Cohesion: 0.12
Nodes (8): main(), is_colab(), is_default_thinking_model(), load_api_key(), model_supports_thinking(), resolve_force_ipv4(), _resolve_hard_deadline_sec(), resolve_option_settle_ms()

### Community 33 - "test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot"
Cohesion: 0.13
Nodes (3): build_sumopod_http_transport(), SoftDeadlineExceeded, test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot()

### Community 35 - "SSE Quiz Event Bus"
Cohesion: 0.12
Nodes (3): QuizEventBus, serve_app(), _StdoutEventTee

### Community 36 - "io"
Cohesion: 0.20
Nodes (5): _build_interior_masks(), grid_diff(), luma_grid_diff(), _mask_has_cells(), min_shifted_grid_diff()

### Community 37 - "benchmark.py"
Cohesion: 0.16
Nodes (5): _draw_padlock_icon(), _load_font(), resolve_live_card_path(), _resolve_sans_font_path(), _wrap_text_px()

### Community 38 - "test_wordplay_seed_prewarm_and_compact_joke_caps"
Cohesion: 0.40
Nodes (3): test_night_turbo_manual_toggle_vision_exclusion_and_fallback_warning(), test_wordplay_seed_prewarm_and_compact_joke_caps(), _mock_quiz()

### Community 39 - "crop_and_encode"
Cohesion: 0.13
Nodes (10): crop_and_encode(), detect_white_card_bounds_py(), _evaluate_items(), _extract_raw_card_and_vision_jpeg(), load_live_session_cards(), _render_sunburst_bg(), run_smoke_test(), render_card_zones_overlay() (+2 more)

### Community 41 - "resolve_transition_settle_ms"
Cohesion: 0.20
Nodes (4): build_parser(), parse_cli_args(), resolve_transition_settle_ms(), test_cli_arg_parsing_env_defaults_and_clamping()

### Community 42 - "adb_clicker.py"
Cohesion: 0.24
Nodes (4): get_adb_status(), get_default_adb_clicker(), _resolve_monkey_port(), tap_option()

### Community 43 - "SumoPodClient"
Cohesion: 0.09
Nodes (33): reset_model_caps(), SumoPodClient, test_active_cv_mask_gate_opt_a_anchor_no_tools_haiku_floor_and_dynamic_phase_dot(), test_bidirectional_pun_promo_prewarm_anthropic_jpeg_presolve_typo_and_fraction_solver(), test_cipher_solver_emoji_lyric_translation_joke_pop_culture_and_opt_dep(), test_client_keepalive_heartbeat_and_pool(), test_consistent_low_effort_across_turn1_and_turn2(), test_dashscope_param_mutual_exclusion_starvation_guard_and_joke_hedge_fresh_socket() (+25 more)

### Community 44 - "Graphify Agent Instructions"
Cohesion: 0.33
Nodes (7): graphify-out/graph.json, graphify-out/GRAPH_REPORT.md, graphify, graphify CLI Commands, graphify-out/ Knowledge Graph, Subagent Graph-First Rule, graphify-out/wiki/index.md

### Community 45 - "Async Python Skill Patterns"
Cohesion: 0.33
Nodes (6): AsyncDatabaseConnection, Async Python Patterns Details, WebSocketServer, Coroutines and Tasks, Async Python Patterns Skill, asyncio Event Loop

### Community 48 - "Python Architecture & Anti-Patterns"
Cohesion: 0.40
Nodes (5): Python Anti-Patterns Review Checklist, Python Anti-Patterns Checklist Skill, Python Design Patterns Details, Python Design Patterns Skill, KISS, SRP, Composition Over Inheritance

### Community 49 - "Shopee Quiz Profiles & Calibration"
Cohesion: 0.40
Nodes (5): eco_smart Quiz Profile, Epistemic Confidence Calibration, Kuis Shopee 12.12 Project, pay_to_win Quiz Profile, Python Package Dependencies

### Community 50 - "test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap"
Cohesion: 0.13
Nodes (8): format_calibration_audit_lines(), format_cost_summary_line(), print_benchmark_table(), print_grand_total_scoreboard(), test_benchmark_cost_summary_handles_balances_and_none(), test_benchmark_summary_reports_hedge_counts(), test_grand_total_eco_smart_columns_and_calibration_audit(), test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap()

### Community 51 - "Any"
Cohesion: 0.32
Nodes (4): compute_stability_report(), print_stability_report(), run_set_b(), _summarize_dry_run_rows()

### Community 52 - "test_concurrent_phase1_atomic_dedup_and_top_chrome_mask"
Cohesion: 0.22
Nodes (4): test_concurrent_phase1_atomic_dedup_and_top_chrome_mask(), test_fuzzy_presolve_matching_and_concurrent_phase1_dedup(), _slow_presolve(), test_presolve_excludes_q4_eco_hedge_and_phase2_cancels_active()

### Community 53 - "Python Resource Cleanup Patterns"
Cohesion: 0.50
Nodes (4): Python Resource Management Details, ExitStack and AsyncExitStack, Context Managers (__enter__/__exit__), Python Resource Management Skill

### Community 54 - "Pytest AAA Patterns"
Cohesion: 0.67
Nodes (4): Python Testing Advanced Patterns, Python Testing Patterns Details, Arrange-Act-Assert (AAA) Pattern, Python Testing Patterns Skill

### Community 55 - "test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified"
Cohesion: 0.12
Nodes (3): test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified(), _fake_popen(), test_windows_adb_exec_bypass_broken_pipe_shutdown_and_ui_badge()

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

### Community 63 - "extract_completion_parts"
Cohesion: 0.38
Nodes (6): _as_dict(), extract_completion_parts(), _get_field(), _normalize_tool_calls(), model_dump(), test_extract_completion_parts_defensive()

### Community 77 - "test_warmup_pool_handles_read_timeout_and_partial_failures"
Cohesion: 0.18
Nodes (3): _loop(), _ping(), test_warmup_pool_handles_read_timeout_and_partial_failures()

## Knowledge Gaps
- **44 isolated node(s):** `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks`, `asyncio Event Loop`, `Python Anti-Patterns Review Checklist` (+39 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 640 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **19 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `QuizSolver` connect `QuizSolver` to `get_profile`, `re`, `Synthetic UI Test Suite`, `Search & Answer Guards`, `Fake Response Test Helpers`, `._presolve_eco_smart`, `CallProgress`, `Flask Waitress Server App`, `Quiz Prompt Templates`, `Model Routing & Partner Grace`, `Option Alignment Matcher`, `run_local.py`, `create_app`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge`, `ocr_guard.py`, `._solve_tri_ensemble`, `config.py`, `test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot`, `Pay-to-Win Arbiter Tests`, `SSE Quiz Event Bus`, `benchmark.py`, `test_wordplay_seed_prewarm_and_compact_joke_caps`, `crop_and_encode`, `SumoPodClient`, `test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `Any`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified`, `_InFlightHandle`, `test_niche_local_trivia_inapp_and_luna_uncertain_g35_escalate`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`?**
  _High betweenness centrality (0.108) - this node is a cross-community bridge._
- **Are the 85 inferred relationships involving `QuizSolver` (e.g. with `main()` and `main()`) actually correct?**
  _`QuizSolver` has 85 INFERRED edges - model-reasoned connections that need verification._
- **What connects `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks` to the rest of the system?**
  _44 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Frontend UI & Frame Pipeline` be split into smaller, more focused modules?**
  _Cohesion score 0.05246913580246913 - nodes in this community are weakly interconnected._
- **Why does `SumoPodClient` connect `SumoPodClient` to `re`, `Synthetic UI Test Suite`, `QuizSolver`, `Web Search & Snippets`, `Search & Answer Guards`, `sumopod_client.py`, `JSON & Stream Recovery`, `Fake Response Test Helpers`, `CallProgress`, `Flask Waitress Server App`, `Quiz Prompt Templates`, `Option Alignment Matcher`, `run_local.py`, `create_app`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge`, `config.py`, `test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot`, `Pay-to-Win Arbiter Tests`, `SSE Quiz Event Bus`, `test_wordplay_seed_prewarm_and_compact_joke_caps`, `test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified`, `test_niche_local_trivia_inapp_and_luna_uncertain_g35_escalate`, `test_warmup_pool_handles_read_timeout_and_partial_failures`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`?**
  _High betweenness centrality (0.082) - this node is a cross-community bridge._
- **Are the 96 inferred relationships involving `SumoPodClient` (e.g. with `run_probe_cheap_smart()` and `main()`) actually correct?**
  _`SumoPodClient` has 96 INFERRED edges - model-reasoned connections that need verification._
- **Should `re` be split into smaller, more focused modules?**
  _Cohesion score 0.05157894736842105 - nodes in this community are weakly interconnected._