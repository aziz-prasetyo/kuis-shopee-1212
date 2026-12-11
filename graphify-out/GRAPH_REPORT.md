# Graph Report - kuis-shopee-1212  (2026-12-11)

## Corpus Check
- 28 files · ~207,082 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 3, .example 1, .ipynb 1)

## Summary
- 1678 nodes · 4412 edges · 79 communities (60 shown, 19 thin omitted)
- Extraction: 84% EXTRACTED · 16% INFERRED · 0% AMBIGUOUS · INFERRED: 712 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `276e07e6`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- benchmark.py
- Frontend UI & Frame Pipeline
- re
- screen_layout.py
- Synthetic UI Test Suite
- get_model_caps
- extract_structured_card_ocr
- ._presolve_eco_smart
- Web Search & Snippets
- QuizEventBus
- server.py
- TwoPhaseCardStateMachine
- PersistentTesseract
- sumopod_client.py
- _make_fake_response
- SumoPodClient
- cli.py
- ocr_guard.py
- ModelRuntimeState
- extract_presearch_queries
- prompts.py
- ._solve_eco_smart
- compute_visual_cache_key
- test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified
- test_needs_math_vision_and_math_lock_confidence
- test_eco_smart_solo_hedge_verify_and_risky_dual_routing
- time
- test_tri_ensemble_early_lock_2_of_3_cancels_third
- ._run_phase2_solve
- ._solve_tri_ensemble
- test_tier_first_math_word_phonetic_pun_override_and_escalated_grace
- AdbClicker
- config.py
- test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot
- Pay-to-Win Arbiter Tests
- math_solver.py
- normalize_vision_jpeg
- _wrap_text_px
- _InFlightHandle
- solve_cipher_deterministically
- test_concurrent_phase1_atomic_dedup_and_top_chrome_mask
- test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge
- is_night_turbo_window
- reset_model_caps
- Graphify Agent Instructions
- Async Python Skill Patterns
- parse_cli_args
- PreSolveResult
- Python Architecture & Anti-Patterns
- Shopee Quiz Profiles & Calibration
- StructuredCardOCR
- test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap
- test_truncation_recovery_lowers_calibrated_confidence
- Python Resource Cleanup Patterns
- Pytest AAA Patterns
- CallProgress
- Python Type Safety Protocols
- Tailwind Design System Docs
- Frontend Design Skill
- Python Configuration Settings
- Python Error Handling Patterns
- Python Performance Optimization
- argparse
- test_dedupe_seats_vision_presolve_exclusion_playful_and_stray_tokens
- test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release
- Python Project Structure Docs
- Flask Python Skill
- Python Code Style Standards
- Smart OCR Skill
- Quiz Assistant Package Root
- .complete_quiz
- solver.py
- test_explicit_badge_no_shift_upward_retry_and_duplicate_option_gate
- test_wikimedia_html_stripping_and_user_agent
- .warmup_pool
- QuizSolver
- test_operator_geometry_and_vision_crop_encoding
- run_probe_cheap_smart

## God Nodes (most connected - your core abstractions)
1. `QuizSolver` - 146 edges
2. `SumoPodClient` - 140 edges
3. `reset_model_caps()` - 83 edges
4. `_make_dummy_jpeg_bytes()` - 74 edges
5. `create_app()` - 55 edges
6. `extract_structured_card_ocr()` - 51 edges
7. `get_model_caps()` - 47 edges
8. `_make_fake_response()` - 43 edges
9. `CallProgress` - 36 edges
10. `AdbClicker` - 36 edges

## Surprising Connections (you probably didn't know these)
- `_as_dict()` --indirect_call--> `model_dump()`  [INFERRED]
  src/quiz_assistant/sumopod_client.py → tests/test_core.py
- `_spy_batch()` --calls--> `_safe_ocr_crop()`  [EXTRACTED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py
- `test_persistent_tesseract_close_is_idempotent()` --uses--> `PersistentTesseract`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py
- `test_question_has_embedded_graphic_and_text_first_auto_vision_fallback()` --uses--> `StructuredCardOCR`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py
- `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap()` --uses--> `StructuredCardOCR`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py

## Import Cycles
- None detected.

## Communities (79 total, 19 thin omitted)

### Community 0 - "benchmark.py"
Cohesion: 0.06
Nodes (33): compute_stability_report(), crop_and_encode(), default_benchmark_dir(), detect_white_card_bounds_py(), discover_live_sessions(), _evaluate_items(), _extract_raw_card_and_vision_jpeg(), format_calibration_audit_lines() (+25 more)

### Community 1 - "Frontend UI & Frame Pipeline"
Cohesion: 0.05
Nodes (71): analyzeCardFrame(), Main High-Contrast Answer Hero Card, appendTerminalLog(), applyOverlayBox(), Frontend Session & Card State Machine, connectEventStream() SSE Client, detectActivePhoneViewport(), detectWhiteCardBounds() (+63 more)

### Community 2 - "re"
Cohesion: 0.06
Nodes (27): classify_card_risk(), classify_non_quiz_screen(), _clean_leading_option_artifacts(), clean_ocr_edge_artifacts(), detect_card_phase(), detect_emoji_visual_puzzle(), detect_exclusion_cue(), _detect_math_word_risk() (+19 more)

### Community 3 - "screen_layout.py"
Cohesion: 0.06
Nodes (31): LayoutCalibration, classify_visual_screen_state(), count_visual_option_rows(), crop_to_active_phone_viewport(), detect_active_phone_viewport(), detect_active_phone_viewport_with_frame(), detect_option_boxes(), detect_post_quiz_summary_visual() (+23 more)

### Community 4 - "Synthetic UI Test Suite"
Cohesion: 0.04
Nodes (34): render_synthetic_shopee_screen(), _make_blurry_four_pill_card(), _render_answer_reveal_screen(), _render_question_only_screen(), test_answer_reveal_card_and_waiting_next_question_lifecycle(), test_black_bar_auto_trim_pillarbox_letterbox_and_ui_hook(), test_blue_selection_vs_answer_key_reveal_and_pill_stillness(), test_chromatic_confetti_masking_and_bleed_strip() (+26 more)

### Community 5 - "get_model_caps"
Cohesion: 0.10
Nodes (10): _usable(), _failed(), _usable_v(), _usable(), _esc_healthy(), _p2w_healthy(), get_model_caps(), is_model_in_cooldown() (+2 more)

### Community 6 - "extract_structured_card_ocr"
Cohesion: 0.09
Nodes (16): _cache_question_block_ocr(), classify_ocr_text(), _clean_ocr_lines(), _detect_leading_option_badge(), encode_vision_card(), extract_high_contrast_text(), extract_structured_card_ocr(), get_ocr_engine() (+8 more)

### Community 7 - "._presolve_eco_smart"
Cohesion: 0.07
Nodes (12): calibrate_confidence(), _clamp_presolve_reason(), _eco_verifier_for_risk(), _has_concrete_work_title(), _norm_math_number_token(), _preferred_gemini_flash(), _presolve_answers_equivalent(), _PreSolveCacheEntry (+4 more)

### Community 8 - "Web Search & Snippets"
Cohesion: 0.07
Nodes (20): _run_bg(), _clean_text(), filter_relevant_results(), format_compact_snippets(), _is_lyrics_or_music_query(), is_source_ssl_disabled(), _is_ssl_error(), _is_word_or_idiom_query() (+12 more)

### Community 11 - "TwoPhaseCardStateMachine"
Cohesion: 0.09
Nodes (9): analyze_masked_card_frame(), _build_interior_masks(), grid_diff(), luma_grid_diff(), _mask_has_cells(), MaskedFrameStabilityTracker, min_shifted_grid_diff(), _to_rgb_image() (+1 more)

### Community 12 - "PersistentTesseract"
Cohesion: 0.24
Nodes (3): PersistentTesseract, test_persistent_tesseract_close_is_idempotent(), test_safe_ocr_crop_rejects_tiny_strips_and_pads_white_border()

### Community 13 - "sumopod_client.py"
Cohesion: 0.10
Nodes (26): _extract_balanced_json_object(), _extract_numeric_field(), extract_partial_stream_answer(), _flatten_reasoning_text(), _normalize_aliases(), _normalize_alt_letter(), _normalize_idiom_variants(), _normalize_phonetic_scan() (+18 more)

### Community 14 - "_make_fake_response"
Cohesion: 0.08
Nodes (39): _make_fake_response(), model_dump(), _make_status_error(), test_alt_reason_guaranteed_and_clean_verified_eco_single(), _side_eff(), test_anthropic_and_multi_provider_request_shaping_and_balanced_json(), _side_effect(), test_balance_calculation_and_flask_routes() (+31 more)

### Community 15 - "SumoPodClient"
Cohesion: 0.08
Nodes (24): SumoPodClient, _loop(), test_active_cv_mask_gate_opt_a_anchor_no_tools_haiku_floor_and_dynamic_phase_dot(), test_bidirectional_pun_promo_prewarm_anthropic_jpeg_presolve_typo_and_fraction_solver(), test_cipher_solver_emoji_lyric_translation_joke_pop_culture_and_opt_dep(), test_cli_warmup_banner_no_leakage_and_local_url_auth(), test_client_keepalive_heartbeat_and_pool(), test_dashscope_param_mutual_exclusion_starvation_guard_and_joke_hedge_fresh_socket() (+16 more)

### Community 16 - "cli.py"
Cohesion: 0.09
Nodes (10): build_local_url(), format_warmup_banner(), _is_addr_in_use(), _is_wsl_env(), main(), open_browser_best_effort(), resolve_bind_port(), _sanitize_status_codes() (+2 more)

### Community 17 - "ocr_guard.py"
Cohesion: 0.06
Nodes (30): _classify_operator_patch(), _clean_foreground_specks(), _correct_arithmetic_operators(), detect_embedded_graphic(), encode_vision_question_crop(), enhance_card_for_vision(), _estimate_question_lines(), _find_dark_inline_blob() (+22 more)

### Community 18 - "ModelRuntimeState"
Cohesion: 0.12
Nodes (8): model_supports_vision(), _default_caps_for_model(), get_model_state_snapshot(), ModelCapabilities, ModelRuntimeState, record_call_start(), record_failover(), record_hedge()

### Community 19 - "extract_presearch_queries"
Cohesion: 0.38
Nodes (4): extract_presearch_queries(), extract_quoted_spans(), should_presearch(), test_multiline_ocr_quote_extraction()

### Community 20 - "prompts.py"
Cohesion: 0.08
Nodes (19): _append_archetype_addenda(), build_ocr_fallback_user_prompt(), build_presolve_system_prompt(), build_presolve_user_prompt(), build_riddle_lateral_system_prompt(), build_text_quiz_user_prompt(), build_vision_user_prompt(), build_wordplay_seeds_user_prompt() (+11 more)

### Community 21 - "._solve_eco_smart"
Cohesion: 0.08
Nodes (22): get_model_spec(), is_default_thinking_model(), _compute_dynamic_partner_grace(), _is_gemini_pro_flash(), _format_two(), _role_prof(), _abort_branch_b_all(), _apply_joke_caps() (+14 more)

### Community 22 - "compute_visual_cache_key"
Cohesion: 0.33
Nodes (3): compute_visual_cache_key(), detect_tts_lang(), test_visual_dhash_timer_invariance_and_ocr_classifier()

### Community 23 - "test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified"
Cohesion: 0.11
Nodes (3): _fake_popen(), test_task1234_spectator_pill_adb_daemon_lite_presolve_and_ocr_crop(), test_windows_adb_exec_bypass_broken_pipe_shutdown_and_ui_badge()

### Community 24 - "test_needs_math_vision_and_math_lock_confidence"
Cohesion: 0.29
Nodes (3): test_ambiguous_math_vision_presolve_and_sequential_assembly(), _fake_math_vision(), test_needs_math_vision_and_math_lock_confidence()

### Community 26 - "time"
Cohesion: 0.14
Nodes (7): main(), _pick_free_port(), resolve_profile_key(), _next_retry_delay(), _read_log_tail(), run_cloudflare_tunnel(), _start_tunnel_once()

### Community 28 - "._run_phase2_solve"
Cohesion: 0.06
Nodes (16): normalize_search_mode(), is_lyric_fill_in_blank(), is_option_dependent_question(), is_standalone_presolvable_riddle(), strip_spectator_banner_text(), _collect_bidirectional_pun_ctx(), _compute_auto_phonetic_pun(), extract_ocr_last_resort_answer() (+8 more)

### Community 29 - "._solve_tri_ensemble"
Cohesion: 0.12
Nodes (20): _classify_punchline_mechanism(), _cancel_pending(), _consume_done(), _finalize_result(), _find_majority(), _format_votes(), _get_pun_auto(), _is_weak_joke_vote() (+12 more)

### Community 30 - "test_tier_first_math_word_phonetic_pun_override_and_escalated_grace"
Cohesion: 0.21
Nodes (4): find_bilingual_phonetic_pun_matches(), find_bilingual_phonetic_pun_scored(), normalize_english_to_id_phonetic(), _normalize_id_option_word()

### Community 31 - "AdbClicker"
Cohesion: 0.07
Nodes (4): AdbClicker, get_adb_status(), get_default_adb_clicker(), _resolve_monkey_port()

### Community 32 - "config.py"
Cohesion: 0.17
Nodes (5): model_supports_thinking(), resolve_force_ipv4(), _resolve_hard_deadline_sec(), resolve_option_settle_ms(), resolve_transition_settle_ms()

### Community 33 - "test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot"
Cohesion: 0.13
Nodes (3): build_sumopod_http_transport(), SoftDeadlineExceeded, test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot()

### Community 35 - "math_solver.py"
Cohesion: 0.14
Nodes (18): _fmt_num(), _match_value_to_options(), MathVerificationResult, _parse_id_number(), _parse_id_word_number(), _plain_number_at(), _solve_buy_get_free(), _solve_fencepost() (+10 more)

### Community 36 - "normalize_vision_jpeg"
Cohesion: 0.50
Nodes (3): ensure_vit_resolution(), normalize_vision_jpeg(), test_deepseek_vit_resolution_alignment()

### Community 37 - "_wrap_text_px"
Cohesion: 0.22
Nodes (4): _draw_padlock_icon(), _load_font(), _resolve_sans_font_path(), _wrap_text_px()

### Community 39 - "solve_cipher_deterministically"
Cohesion: 0.06
Nodes (20): atbash_transform(), caesar_transform(), CipherResult, decode_a1z26(), decode_morse(), deduce_pair_rule(), extract_acrostic(), _match_decoded_to_options() (+12 more)

### Community 40 - "test_concurrent_phase1_atomic_dedup_and_top_chrome_mask"
Cohesion: 0.22
Nodes (4): test_concurrent_phase1_atomic_dedup_and_top_chrome_mask(), test_fuzzy_presolve_matching_and_concurrent_phase1_dedup(), _slow_presolve(), test_presolve_excludes_q4_eco_hedge_and_phase2_cancels_active()

### Community 42 - "is_night_turbo_window"
Cohesion: 0.11
Nodes (27): tap_option(), is_night_turbo_window(), create_app(), adb_status(), adb_tap(), balance(), cancel_requests(), config_endpoint() (+19 more)

### Community 43 - "reset_model_caps"
Cohesion: 0.05
Nodes (27): reset_model_caps(), _make_dummy_jpeg_bytes(), test_eco_smart_zero_overhead_and_adaptive_escalate(), test_footer_alignment_universal_stall_breaker_text_fallback_stopwords_and_autolock(), test_joke_arbitration_blocks_low_guess_plus_fast_backup_over_g35(), test_joke_safety_hedge_at_4s_rescue_and_authority_preference(), test_math_reasoning_escalate_excludes_dropped_and_respects_budget(), _setup() (+19 more)

### Community 44 - "Graphify Agent Instructions"
Cohesion: 0.33
Nodes (7): graphify-out/graph.json, graphify-out/GRAPH_REPORT.md, graphify, graphify CLI Commands, graphify-out/ Knowledge Graph, Subagent Graph-First Rule, graphify-out/wiki/index.md

### Community 45 - "Async Python Skill Patterns"
Cohesion: 0.33
Nodes (6): AsyncDatabaseConnection, Async Python Patterns Details, WebSocketServer, Coroutines and Tasks, Async Python Patterns Skill, asyncio Event Loop

### Community 46 - "parse_cli_args"
Cohesion: 0.29
Nodes (3): build_parser(), parse_cli_args(), test_cli_arg_parsing_env_defaults_and_clamping()

### Community 47 - "PreSolveResult"
Cohesion: 0.24
Nodes (7): match_presolve_to_options(), MatchResult, PreSolveResult, test_block2_bicubic_upscale_and_token_overlap_presolve_match(), test_match_presolve_to_options_and_guards(), _ps(), test_numeric_unit_presolve_match_km_disambiguation()

### Community 48 - "Python Architecture & Anti-Patterns"
Cohesion: 0.40
Nodes (5): Python Anti-Patterns Review Checklist, Python Anti-Patterns Checklist Skill, Python Design Patterns Details, Python Design Patterns Skill, KISS, SRP, Composition Over Inheritance

### Community 49 - "Shopee Quiz Profiles & Calibration"
Cohesion: 0.40
Nodes (5): eco_smart Quiz Profile, Epistemic Confidence Calibration, Kuis Shopee 12.12 Project, pay_to_win Quiz Profile, Python Package Dependencies

### Community 51 - "test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap"
Cohesion: 0.08
Nodes (9): build_system_prompt(), test_default_json_object_and_prompt_cache_stability(), test_latency_sla_early_salvage_ocr_reuse_and_fast_frontend(), test_proactive_presearch_and_1_turn_vision(), _vision_once(), test_reason_first_schema_and_partial_extraction(), test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap(), test_tier_first_math_word_phonetic_pun_override_and_escalated_grace() (+1 more)

### Community 52 - "test_truncation_recovery_lowers_calibrated_confidence"
Cohesion: 0.50
Nodes (3): compute_calibrated_confidence(), test_confidence_calibration(), test_truncation_recovery_lowers_calibrated_confidence()

### Community 53 - "Python Resource Cleanup Patterns"
Cohesion: 0.50
Nodes (4): Python Resource Management Details, ExitStack and AsyncExitStack, Context Managers (__enter__/__exit__), Python Resource Management Skill

### Community 54 - "Pytest AAA Patterns"
Cohesion: 0.67
Nodes (4): Python Testing Advanced Patterns, Python Testing Patterns Details, Arrange-Act-Assert (AAA) Pattern, Python Testing Patterns Skill

### Community 55 - "CallProgress"
Cohesion: 0.12
Nodes (6): _as_dict(), CallProgress, extract_completion_parts(), _get_field(), _normalize_tool_calls(), test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle()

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

### Community 62 - "argparse"
Cohesion: 0.19
Nodes (3): build_standalone_notebook(), main(), main()

### Community 71 - ".complete_quiz"
Cohesion: 0.13
Nodes (7): build_math_vision_presolve_user_prompt(), build_vision_presolve_user_prompt(), build_wordplay_seeds_system_prompt(), degrade_model_caps_on_400(), extract_status_code(), _parse_web_search_query(), record_success()

### Community 73 - "solver.py"
Cohesion: 0.05
Nodes (25): build_exclusion_search_query(), clear_question_block_ocr_cache(), detect_lang_profile(), extract_question_number(), build_phonetic_scout_prompt(), arithmetic_mismatch_needs_vision(), _canonical_num_token(), _derive_math_value_from_reason() (+17 more)

### Community 77 - ".warmup_pool"
Cohesion: 0.20
Nodes (3): test_adb_devices_timeout_sanitized_and_status_not_flooded(), test_warmup_pool_handles_read_timeout_and_partial_failures(), _raise_timeout()

### Community 78 - "QuizSolver"
Cohesion: 0.07
Nodes (8): QuizSolver, test_partner_grace_holds_for_reasoning_partner_on_uncertain_lite(), test_phase2_single_flight_dedup_coalesces_concurrent_calls(), test_practice_all_4_key_positions_skip_presearch_joke_presolve_g35l_cd_and_cleaners(), test_riddle_joke_deferral_prompt_and_both_profile_escalation(), test_streaming_chunks_and_partial_zero_err_resolution(), _slow_partial_stream(), test_two_phase_inflight_grace_and_cancellation()

### Community 86 - "run_probe_cheap_smart"
Cohesion: 0.24
Nodes (6): _estimate_card_cost(), fetch_live_model_ids(), load_cheap_smart_cards(), main(), resolve_live_model_id(), run_probe_cheap_smart()

## Knowledge Gaps
- **44 isolated node(s):** `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks`, `asyncio Event Loop`, `Python Anti-Patterns Review Checklist` (+39 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 722 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **19 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `QuizSolver` connect `QuizSolver` to `benchmark.py`, `Synthetic UI Test Suite`, `get_model_caps`, `._presolve_eco_smart`, `Web Search & Snippets`, `server.py`, `_make_fake_response`, `SumoPodClient`, `cli.py`, `prompts.py`, `._solve_eco_smart`, `test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified`, `test_needs_math_vision_and_math_lock_confidence`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `time`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`, `._run_phase2_solve`, `._solve_tri_ensemble`, `test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot`, `Pay-to-Win Arbiter Tests`, `_InFlightHandle`, `solve_cipher_deterministically`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge`, `is_night_turbo_window`, `reset_model_caps`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `CallProgress`, `argparse`, `test_dedupe_seats_vision_presolve_exclusion_playful_and_stray_tokens`, `test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release`, `solver.py`?**
  _High betweenness centrality (0.125) - this node is a cross-community bridge._
- **Are the 95 inferred relationships involving `QuizSolver` (e.g. with `main()` and `main()`) actually correct?**
  _`QuizSolver` has 95 INFERRED edges - model-reasoned connections that need verification._
- **What connects `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks` to the rest of the system?**
  _44 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `benchmark.py` be split into smaller, more focused modules?**
  _Cohesion score 0.0649692712906058 - nodes in this community are weakly interconnected._
- **Why does `SumoPodClient` connect `SumoPodClient` to `screen_layout.py`, `Synthetic UI Test Suite`, `get_model_caps`, `server.py`, `sumopod_client.py`, `_make_fake_response`, `cli.py`, `prompts.py`, `test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified`, `test_needs_math_vision_and_math_lock_confidence`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `time`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`, `._run_phase2_solve`, `test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot`, `Pay-to-Win Arbiter Tests`, `solve_cipher_deterministically`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge`, `is_night_turbo_window`, `reset_model_caps`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `test_truncation_recovery_lowers_calibrated_confidence`, `CallProgress`, `argparse`, `test_dedupe_seats_vision_presolve_exclusion_playful_and_stray_tokens`, `test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release`, `.complete_quiz`, `solver.py`, `.warmup_pool`, `QuizSolver`, `run_probe_cheap_smart`?**
  _High betweenness centrality (0.065) - this node is a cross-community bridge._
- **Are the 107 inferred relationships involving `SumoPodClient` (e.g. with `run_probe_cheap_smart()` and `main()`) actually correct?**
  _`SumoPodClient` has 107 INFERRED edges - model-reasoned connections that need verification._
- **Should `Frontend UI & Frame Pipeline` be split into smaller, more focused modules?**
  _Cohesion score 0.05246913580246913 - nodes in this community are weakly interconnected._