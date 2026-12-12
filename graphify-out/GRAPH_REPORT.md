# Graph Report - kuis-shopee-1212  (2026-12-12)

## Corpus Check
- 28 files · ~212,299 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 3, .example 1, .ipynb 1)

## Summary
- 1697 nodes · 4227 edges · 80 communities (58 shown, 22 thin omitted)
- Extraction: 83% EXTRACTED · 17% INFERRED · 0% AMBIGUOUS · INFERRED: 713 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `3810f69e`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- benchmark.py
- Frontend UI & Frame Pipeline
- QuizSolver
- screen_layout.py
- test_core.py
- is_model_in_cooldown
- ocr_guard.py
- ._presolve_eco_smart
- Web Search & Snippets
- QuizEventBus
- test_resolve_authority_no_nameerror_and_vision_hold_releases_on_streaming_partner
- TwoPhaseCardStateMachine
- .warmup_pool
- sumopod_client.py
- _make_fake_response
- _make_dummy_jpeg_bytes
- cli.py
- _safe_ocr_crop
- sumopod_client.py
- scan_indonesian_pun_candidates
- prompts.py
- ._solve_eco_smart
- SumoPodClient
- test_task1234_spectator_pill_adb_daemon_lite_presolve_and_ocr_crop
- test_needs_math_vision_and_math_lock_confidence
- test_eco_smart_solo_hedge_verify_and_risky_dual_routing
- time
- re
- extract_presearch_queries
- test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap
- compute_visual_cache_key
- AdbClicker
- config.py
- test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot
- Pay-to-Win Arbiter Tests
- math_solver.py
- salvage_early_buffer_commit
- render_synthetic_shopee_screen
- run_local.py
- solve_cipher_deterministically
- test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge
- phonetics.py
- is_night_turbo_window
- reset_model_caps
- Graphify Agent Instructions
- Async Python Skill Patterns
- parse_cli_args
- _classify_operator_patch
- Python Architecture & Anti-Patterns
- Shopee Quiz Profiles & Calibration
- test_tool_call_loop_executes_once_and_returns_json
- test_tier_first_math_word_phonetic_pun_override_and_escalated_grace
- argparse
- Python Resource Cleanup Patterns
- Pytest AAA Patterns
- CallProgress
- Python Type Safety Protocols
- Tailwind Design System Docs
- Frontend Design Skill
- Python Configuration Settings
- Python Error Handling Patterns
- Python Performance Optimization
- test_tri_ensemble_multi_buffer_stream_partial_and_benchmark_summary
- test_presolve_excludes_q4_eco_hedge_and_phase2_cancels_active
- Python Project Structure Docs
- Flask Python Skill
- Python Code Style Standards
- Smart OCR Skill
- Quiz Assistant Package Root
- get_profile
- solver.py
- test_explicit_badge_no_shift_upward_retry_and_duplicate_option_gate
- test_wikimedia_html_stripping_and_user_agent
- match_presolve_to_options
- test_multi_session_manifest_loading_and_grand_total_scoreboard
- test_tri_ensemble_early_lock_2_of_3_cancels_third
- run_probe_cheap_smart
- test_warmup_pool_handles_read_timeout_and_partial_failures

## God Nodes (most connected - your core abstractions)
1. `SumoPodClient` - 140 edges
2. `QuizSolver` - 93 edges
3. `reset_model_caps()` - 85 edges
4. `_make_dummy_jpeg_bytes()` - 76 edges
5. `create_app()` - 55 edges
6. `extract_structured_card_ocr()` - 51 edges
7. `get_model_caps()` - 47 edges
8. `_make_fake_response()` - 43 edges
9. `AdbClicker` - 36 edges
10. `CallProgress` - 36 edges

## Surprising Connections (you probably didn't know these)
- `_as_dict()` --indirect_call--> `model_dump()`  [INFERRED]
  src/quiz_assistant/sumopod_client.py → tests/test_core.py
- `test_parse_quiz_response_variants()` --calls--> `parse_quiz_response()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/sumopod_client.py
- `test_benchmark_summary_reports_hedge_counts()` --calls--> `print_benchmark_table()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/benchmark.py
- `test_classify_card_risk_excludes_objective_superlatives_and_flags_riddles()` --calls--> `classify_card_risk()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py
- `_with_header_and_chat_noise()` --calls--> `render_synthetic_shopee_screen()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/benchmark.py

## Import Cycles
- None detected.

## Communities (80 total, 22 thin omitted)

### Community 0 - "benchmark.py"
Cohesion: 0.08
Nodes (29): compute_stability_report(), crop_and_encode(), default_benchmark_dir(), discover_live_sessions(), _evaluate_items(), _extract_raw_card_and_vision_jpeg(), format_calibration_audit_lines(), format_cost_summary_line() (+21 more)

### Community 1 - "Frontend UI & Frame Pipeline"
Cohesion: 0.05
Nodes (71): analyzeCardFrame(), Main High-Contrast Answer Hero Card, appendTerminalLog(), applyOverlayBox(), Frontend Session & Card State Machine, connectEventStream() SSE Client, detectActivePhoneViewport(), detectWhiteCardBounds() (+63 more)

### Community 2 - "QuizSolver"
Cohesion: 0.06
Nodes (16): normalize_search_mode(), has_tesseract(), is_lyric_fill_in_blank(), is_option_dependent_question(), is_standalone_presolvable_riddle(), strip_spectator_banner_text(), extract_ocr_last_resort_answer(), format_options_line() (+8 more)

### Community 3 - "screen_layout.py"
Cohesion: 0.07
Nodes (28): LayoutCalibration, is_answer_reveal_card(), is_answer_reveal_visual(), classify_visual_screen_state(), count_visual_option_rows(), crop_to_active_phone_viewport(), detect_active_phone_viewport(), detect_active_phone_viewport_with_frame() (+20 more)

### Community 4 - "test_core.py"
Cohesion: 0.03
Nodes (31): _build_synthetic_1080x2400_fixture(), test_backup_letter_parsing_backup_option_and_overlay_ui(), test_benchmark_summary_reports_hedge_counts(), test_bottom_anchored_option_boxes_stable_during_selection(), test_chromatic_confetti_masking_and_bleed_strip(), test_classify_card_risk_excludes_objective_superlatives_and_flags_riddles(), test_cli_arg_parsing_env_defaults_and_clamping(), test_client_keepalive_heartbeat_and_pool() (+23 more)

### Community 5 - "is_model_in_cooldown"
Cohesion: 0.19
Nodes (10): _clamp_presolve_reason(), _usable(), _usable_v(), _usable(), _esc_healthy(), _p2w_healthy(), get_model_caps(), is_model_in_cooldown() (+2 more)

### Community 6 - "ocr_guard.py"
Cohesion: 0.05
Nodes (37): _cache_question_block_ocr(), classify_ocr_text(), _clean_ocr_lines(), _correct_arithmetic_operators(), detect_embedded_graphic(), _detect_leading_option_badge(), encode_vision_card(), encode_vision_question_crop() (+29 more)

### Community 7 - "._presolve_eco_smart"
Cohesion: 0.08
Nodes (11): calibrate_confidence(), _eco_verifier_for_risk(), _has_concrete_work_title(), _preferred_gemini_flash(), _presolve_answers_equivalent(), _PreSolveCacheEntry, _format_two(), _finalize() (+3 more)

### Community 8 - "Web Search & Snippets"
Cohesion: 0.08
Nodes (20): _run_bg(), _clean_text(), filter_relevant_results(), format_compact_snippets(), _is_lyrics_or_music_query(), is_source_ssl_disabled(), _is_ssl_error(), _is_word_or_idiom_query() (+12 more)

### Community 9 - "QuizEventBus"
Cohesion: 0.11
Nodes (4): resolve_option_settle_ms(), QuizEventBus, serve_app(), _StdoutEventTee

### Community 11 - "TwoPhaseCardStateMachine"
Cohesion: 0.07
Nodes (15): analyze_masked_card_frame(), _build_interior_masks(), grid_diff(), luma_grid_diff(), _mask_has_cells(), MaskedFrameStabilityTracker, min_shifted_grid_diff(), _to_rgb_image() (+7 more)

### Community 12 - ".warmup_pool"
Cohesion: 0.20
Nodes (4): _extract_numeric_field(), parse_user_info_balance(), _loop(), _ping()

### Community 13 - "sumopod_client.py"
Cohesion: 0.11
Nodes (27): _as_dict(), _extract_balanced_json_object(), extract_completion_parts(), extract_partial_stream_answer(), _flatten_reasoning_text(), _get_field(), _normalize_aliases(), _normalize_alt_letter() (+19 more)

### Community 14 - "_make_fake_response"
Cohesion: 0.09
Nodes (36): _make_fake_response(), model_dump(), _make_status_error(), test_alt_reason_guaranteed_and_clean_verified_eco_single(), _side_eff(), test_anthropic_and_multi_provider_request_shaping_and_balanced_json(), _side_effect(), test_balance_calculation_and_flask_routes() (+28 more)

### Community 15 - "_make_dummy_jpeg_bytes"
Cohesion: 0.05
Nodes (19): _make_dummy_jpeg_bytes(), test_dashscope_param_mutual_exclusion_starvation_guard_and_joke_hedge_fresh_socket(), test_dedupe_seats_vision_presolve_exclusion_playful_and_stray_tokens(), test_eco_vision_qwen_pair_and_grace_hold_release(), test_emergency_rescue_promotes_high_logic_over_low_guess_survivor(), test_g35_cold_socket_wordplay_seeds_and_punchline_strength_tiebreak(), test_joke_arbitration_blocks_low_guess_plus_fast_backup_over_g35(), test_joke_partner_grace_5800ms_ceiling_and_2800ms_zero_byte_backup() (+11 more)

### Community 16 - "cli.py"
Cohesion: 0.12
Nodes (8): build_local_url(), format_warmup_banner(), _is_addr_in_use(), _is_wsl_env(), main(), open_browser_best_effort(), resolve_bind_port(), _sanitize_status_codes()

### Community 17 - "_safe_ocr_crop"
Cohesion: 0.11
Nodes (9): _clean_foreground_specks(), OCRGuardEngine, _run_one(), _pad_white_border(), PersistentTesseract, _safe_ocr_crop(), test_safe_ocr_crop_eliminates_tiny_and_border_hairline_strips(), _spy_batch() (+1 more)

### Community 18 - "sumopod_client.py"
Cohesion: 0.12
Nodes (8): model_supports_vision(), _default_caps_for_model(), get_model_state_snapshot(), ModelCapabilities, ModelRuntimeState, record_call_start(), record_failover(), record_hedge()

### Community 20 - "prompts.py"
Cohesion: 0.06
Nodes (26): _append_archetype_addenda(), build_math_vision_presolve_user_prompt(), build_ocr_fallback_user_prompt(), build_phonetic_scout_prompt(), build_presolve_system_prompt(), build_presolve_user_prompt(), build_riddle_lateral_system_prompt(), build_system_prompt() (+18 more)

### Community 21 - "._solve_eco_smart"
Cohesion: 0.07
Nodes (33): get_model_spec(), _compute_dynamic_partner_grace(), _InFlightHandle, _is_gemini_pro_flash(), _role_prof(), _abort_branch_b_all(), _apply_joke_caps(), _arbitrate_risky_survivor() (+25 more)

### Community 22 - "SumoPodClient"
Cohesion: 0.09
Nodes (9): is_default_thinking_model(), model_supports_thinking(), degrade_model_caps_on_400(), extract_status_code(), record_success(), SumoPodClient, test_bidirectional_pun_promo_prewarm_anthropic_jpeg_presolve_typo_and_fraction_solver(), test_epistemic_calibrate_confidence_and_temperature_400_degrade() (+1 more)

### Community 23 - "test_task1234_spectator_pill_adb_daemon_lite_presolve_and_ocr_crop"
Cohesion: 0.07
Nodes (4): test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified(), _fake_popen(), test_task1234_spectator_pill_adb_daemon_lite_presolve_and_ocr_crop(), test_windows_adb_exec_bypass_broken_pipe_shutdown_and_ui_badge()

### Community 24 - "test_needs_math_vision_and_math_lock_confidence"
Cohesion: 0.29
Nodes (3): test_ambiguous_math_vision_presolve_and_sequential_assembly(), _fake_math_vision(), test_needs_math_vision_and_math_lock_confidence()

### Community 26 - "time"
Cohesion: 0.16
Nodes (5): ensure_cloudflared(), _next_retry_delay(), _read_log_tail(), run_cloudflare_tunnel(), _start_tunnel_once()

### Community 27 - "re"
Cohesion: 0.06
Nodes (26): build_exclusion_search_query(), classify_card_risk(), classify_non_quiz_screen(), _clean_leading_option_artifacts(), clean_ocr_edge_artifacts(), detect_card_phase(), detect_emoji_visual_puzzle(), detect_exclusion_cue() (+18 more)

### Community 28 - "extract_presearch_queries"
Cohesion: 0.24
Nodes (7): extract_presearch_queries(), extract_quoted_spans(), should_presearch(), test_multiline_ocr_quote_extraction(), test_novel_archetypes_detection_routing_presearch_and_zero_leakage(), test_proactive_presearch_and_1_turn_vision(), _vision_once()

### Community 29 - "test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap"
Cohesion: 0.20
Nodes (3): render_card_zones_overlay(), StructuredCardOCR, test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap()

### Community 30 - "compute_visual_cache_key"
Cohesion: 0.25
Nodes (4): compute_visual_cache_key(), detect_lang_profile(), detect_tts_lang(), test_visual_dhash_timer_invariance_and_ocr_classifier()

### Community 31 - "AdbClicker"
Cohesion: 0.07
Nodes (4): AdbClicker, get_adb_status(), get_default_adb_clicker(), _resolve_monkey_port()

### Community 33 - "test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot"
Cohesion: 0.23
Nodes (3): resolve_force_ipv4(), build_sumopod_http_transport(), test_force_ipv4_config_and_sumopod_transport_init()

### Community 35 - "math_solver.py"
Cohesion: 0.14
Nodes (18): _fmt_num(), _match_value_to_options(), MathVerificationResult, _parse_id_number(), _parse_id_word_number(), _plain_number_at(), _solve_buy_get_free(), _solve_fencepost() (+10 more)

### Community 36 - "salvage_early_buffer_commit"
Cohesion: 0.18
Nodes (3): salvage_early_buffer_commit(), test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot(), test_latency_sla_early_salvage_ocr_reuse_and_fast_frontend()

### Community 37 - "render_synthetic_shopee_screen"
Cohesion: 0.06
Nodes (24): detect_white_card_bounds_py(), _draw_padlock_icon(), _load_font(), render_synthetic_shopee_screen(), _resolve_sans_font_path(), _wrap_text_px(), _make_blurry_four_pill_card(), _render_answer_reveal_screen() (+16 more)

### Community 39 - "solve_cipher_deterministically"
Cohesion: 0.06
Nodes (20): atbash_transform(), caesar_transform(), CipherResult, decode_a1z26(), decode_morse(), deduce_pair_rule(), extract_acrostic(), _match_decoded_to_options() (+12 more)

### Community 41 - "phonetics.py"
Cohesion: 0.21
Nodes (4): find_bilingual_phonetic_pun_matches(), find_bilingual_phonetic_pun_scored(), normalize_english_to_id_phonetic(), _normalize_id_option_word()

### Community 42 - "is_night_turbo_window"
Cohesion: 0.10
Nodes (30): tap_option(), is_night_turbo_window(), create_app(), adb_status(), adb_tap(), balance(), cancel_requests(), config_endpoint() (+22 more)

### Community 43 - "reset_model_caps"
Cohesion: 0.05
Nodes (18): reset_model_caps(), test_cipher_solver_emoji_lyric_translation_joke_pop_culture_and_opt_dep(), test_default_thinking_min_max_tokens_and_empty_content_stream_partial_recovery(), test_eco_smart_zero_overhead_and_adaptive_escalate(), test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release(), test_footer_alignment_universal_stall_breaker_text_fallback_stopwords_and_autolock(), test_math_reasoning_escalate_excludes_dropped_and_respects_budget(), _setup() (+10 more)

### Community 44 - "Graphify Agent Instructions"
Cohesion: 0.33
Nodes (7): graphify-out/graph.json, graphify-out/GRAPH_REPORT.md, graphify, graphify CLI Commands, graphify-out/ Knowledge Graph, Subagent Graph-First Rule, graphify-out/wiki/index.md

### Community 45 - "Async Python Skill Patterns"
Cohesion: 0.33
Nodes (6): AsyncDatabaseConnection, Async Python Patterns Details, WebSocketServer, Coroutines and Tasks, Async Python Patterns Skill, asyncio Event Loop

### Community 46 - "parse_cli_args"
Cohesion: 0.20
Nodes (4): build_parser(), parse_cli_args(), resolve_profile_key(), resolve_transition_settle_ms()

### Community 47 - "_classify_operator_patch"
Cohesion: 0.33
Nodes (3): _classify_operator_patch(), _find_dark_inline_blob(), _label_ink_components()

### Community 48 - "Python Architecture & Anti-Patterns"
Cohesion: 0.40
Nodes (5): Python Anti-Patterns Review Checklist, Python Anti-Patterns Checklist Skill, Python Design Patterns Details, Python Design Patterns Skill, KISS, SRP, Composition Over Inheritance

### Community 49 - "Shopee Quiz Profiles & Calibration"
Cohesion: 0.40
Nodes (5): eco_smart Quiz Profile, Epistemic Confidence Calibration, Kuis Shopee 12.12 Project, pay_to_win Quiz Profile, Python Package Dependencies

### Community 52 - "argparse"
Cohesion: 0.19
Nodes (3): build_standalone_notebook(), main(), main()

### Community 53 - "Python Resource Cleanup Patterns"
Cohesion: 0.50
Nodes (4): Python Resource Management Details, ExitStack and AsyncExitStack, Context Managers (__enter__/__exit__), Python Resource Management Skill

### Community 54 - "Pytest AAA Patterns"
Cohesion: 0.67
Nodes (4): Python Testing Advanced Patterns, Python Testing Patterns Details, Arrange-Act-Assert (AAA) Pattern, Python Testing Patterns Skill

### Community 55 - "CallProgress"
Cohesion: 0.11
Nodes (4): _branch_b_diag(), CallProgress, SoftDeadlineExceeded, test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle()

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

### Community 71 - "get_profile"
Cohesion: 0.17
Nodes (8): get_profile(), compute_calibrated_confidence(), test_confidence_calibration(), test_search_mode_always_and_off(), test_streaming_chunks_and_partial_zero_err_resolution(), _slow_partial_stream(), test_tool_call_loop_budget_cutoff(), test_truncation_recovery_lowers_calibrated_confidence()

### Community 73 - "solver.py"
Cohesion: 0.05
Nodes (35): clear_question_block_ocr_cache(), extract_question_number(), arithmetic_mismatch_needs_vision(), _canonical_num_token(), _classify_punchline_mechanism(), _collect_bidirectional_pun_ctx(), _compute_auto_phonetic_pun(), _derive_math_value_from_reason() (+27 more)

### Community 82 - "match_presolve_to_options"
Cohesion: 0.22
Nodes (7): match_presolve_to_options(), MatchResult, PreSolveResult, _failed(), test_block2_bicubic_upscale_and_token_overlap_presolve_match(), test_match_presolve_to_options_and_guards(), _ps()

### Community 86 - "run_probe_cheap_smart"
Cohesion: 0.23
Nodes (6): _estimate_card_cost(), fetch_live_model_ids(), load_cheap_smart_cards(), main(), resolve_live_model_id(), run_probe_cheap_smart()

### Community 88 - "test_warmup_pool_handles_read_timeout_and_partial_failures"
Cohesion: 0.20
Nodes (3): test_adb_devices_timeout_sanitized_and_status_not_flooded(), test_warmup_pool_handles_read_timeout_and_partial_failures(), _raise_timeout()

## Knowledge Gaps
- **44 isolated node(s):** `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks`, `asyncio Event Loop`, `Python Anti-Patterns Review Checklist` (+39 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 735 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **22 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `SumoPodClient` connect `SumoPodClient` to `QuizSolver`, `screen_layout.py`, `test_core.py`, `is_model_in_cooldown`, `ocr_guard.py`, `QuizEventBus`, `test_resolve_authority_no_nameerror_and_vision_hold_releases_on_streaming_partner`, `TwoPhaseCardStateMachine`, `.warmup_pool`, `sumopod_client.py`, `_make_fake_response`, `_make_dummy_jpeg_bytes`, `cli.py`, `prompts.py`, `test_task1234_spectator_pill_adb_daemon_lite_presolve_and_ocr_crop`, `test_needs_math_vision_and_math_lock_confidence`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `re`, `extract_presearch_queries`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot`, `Pay-to-Win Arbiter Tests`, `salvage_early_buffer_commit`, `render_synthetic_shopee_screen`, `run_local.py`, `solve_cipher_deterministically`, `test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge`, `is_night_turbo_window`, `reset_model_caps`, `test_tool_call_loop_executes_once_and_returns_json`, `test_tier_first_math_word_phonetic_pun_override_and_escalated_grace`, `argparse`, `CallProgress`, `test_tri_ensemble_multi_buffer_stream_partial_and_benchmark_summary`, `test_presolve_excludes_q4_eco_hedge_and_phase2_cancels_active`, `get_profile`, `solver.py`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`, `run_probe_cheap_smart`, `test_warmup_pool_handles_read_timeout_and_partial_failures`?**
  _High betweenness centrality (0.113) - this node is a cross-community bridge._
- **Are the 108 inferred relationships involving `SumoPodClient` (e.g. with `run_probe_cheap_smart()` and `main()`) actually correct?**
  _`SumoPodClient` has 108 INFERRED edges - model-reasoned connections that need verification._
- **What connects `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks` to the rest of the system?**
  _44 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `benchmark.py` be split into smaller, more focused modules?**
  _Cohesion score 0.07514124293785311 - nodes in this community are weakly interconnected._
- **Why does `AdbClicker` connect `AdbClicker` to `QuizEventBus`, `time`, `is_night_turbo_window`, `salvage_early_buffer_commit`?**
  _High betweenness centrality (0.081) - this node is a cross-community bridge._
- **Are the 42 inferred relationships involving `QuizSolver` (e.g. with `main()` and `main()`) actually correct?**
  _`QuizSolver` has 42 INFERRED edges - model-reasoned connections that need verification._
- **Should `Frontend UI & Frame Pipeline` be split into smaller, more focused modules?**
  _Cohesion score 0.05246913580246913 - nodes in this community are weakly interconnected._