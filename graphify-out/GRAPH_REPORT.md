# Graph Report - kuis-shopee-1212  (2026-12-11)

## Corpus Check
- 28 files · ~208,905 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 3, .example 1, .ipynb 1)

## Summary
- 1697 nodes · 4449 edges · 80 communities (62 shown, 18 thin omitted)
- Extraction: 82% EXTRACTED · 18% INFERRED · 0% AMBIGUOUS · INFERRED: 801 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `d4c8ffe0`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- benchmark.py
- Frontend UI & Frame Pipeline
- .pre_solve_question
- screen_layout.py
- Synthetic UI Test Suite
- is_model_in_cooldown
- ocr_guard.py
- ._presolve_eco_smart
- Web Search & Snippets
- QuizEventBus
- _make_dummy_jpeg_bytes
- TwoPhaseCardStateMachine
- ._run_phase2_solve
- sumopod_client.py
- _make_fake_response
- QuizSolver
- cli.py
- _safe_ocr_crop
- sumopod_client.py
- test_wordplay_seed_prewarm_and_compact_joke_caps
- prompts.py
- ._solve_eco_smart
- .complete_presolve
- test_task1234_spectator_pill_adb_daemon_lite_presolve_and_ocr_crop
- test_needs_math_vision_and_math_lock_confidence
- test_eco_smart_solo_hedge_verify_and_risky_dual_routing
- time
- re
- scan_phonetic_puns
- ._solve_tri_ensemble
- test_tier_first_math_word_phonetic_pun_override_and_escalated_grace
- AdbClicker
- config.py
- test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot
- Pay-to-Win Arbiter Tests
- math_solver.py
- salvage_early_buffer_commit
- _wrap_text_px
- _math_consistency_fix
- solve_cipher_deterministically
- test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge
- solver.py
- is_night_turbo_window
- reset_model_caps
- Graphify Agent Instructions
- Async Python Skill Patterns
- parse_cli_args
- has_valid_four_options
- Python Architecture & Anti-Patterns
- Shopee Quiz Profiles & Calibration
- test_dedupe_seats_vision_presolve_exclusion_playful_and_stray_tokens
- test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap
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
- test_concurrent_phase1_atomic_dedup_and_top_chrome_mask
- Python Project Structure Docs
- Flask Python Skill
- Python Code Style Standards
- Smart OCR Skill
- Quiz Assistant Package Root
- SumoPodClient
- Any
- test_explicit_badge_no_shift_upward_retry_and_duplicate_option_gate
- test_wikimedia_html_stripping_and_user_agent
- test_operator_geometry_and_vision_crop_encoding
- match_presolve_to_options
- test_multi_session_manifest_loading_and_grand_total_scoreboard
- test_tri_ensemble_early_lock_2_of_3_cancels_third
- run_probe_cheap_smart
- test_warmup_pool_handles_read_timeout_and_partial_failures

## God Nodes (most connected - your core abstractions)
1. `QuizSolver` - 148 edges
2. `SumoPodClient` - 142 edges
3. `reset_model_caps()` - 85 edges
4. `_make_dummy_jpeg_bytes()` - 76 edges
5. `create_app()` - 55 edges
6. `extract_structured_card_ocr()` - 51 edges
7. `get_model_caps()` - 47 edges
8. `_make_fake_response()` - 43 edges
9. `CallProgress` - 36 edges
10. `AdbClicker` - 36 edges

## Surprising Connections (you probably didn't know these)
- `_as_dict()` --indirect_call--> `model_dump()`  [INFERRED]
  src/quiz_assistant/sumopod_client.py → tests/test_core.py
- `test_bidirectional_pun_promo_prewarm_anthropic_jpeg_presolve_typo_and_fraction_solver()` --uses--> `PreSolveResult`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/solver.py
- `test_block2_bicubic_upscale_and_token_overlap_presolve_match()` --uses--> `PreSolveResult`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/solver.py
- `test_numeric_unit_presolve_match_km_disambiguation()` --uses--> `PreSolveResult`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/solver.py
- `test_practice_all_4_key_positions_skip_presearch_joke_presolve_g35l_cd_and_cleaners()` --uses--> `PreSolveResult`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/solver.py

## Import Cycles
- None detected.

## Communities (80 total, 18 thin omitted)

### Community 0 - "benchmark.py"
Cohesion: 0.06
Nodes (35): compute_stability_report(), crop_and_encode(), default_benchmark_dir(), detect_white_card_bounds_py(), discover_live_sessions(), _evaluate_items(), _extract_raw_card_and_vision_jpeg(), format_calibration_audit_lines() (+27 more)

### Community 1 - "Frontend UI & Frame Pipeline"
Cohesion: 0.05
Nodes (71): analyzeCardFrame(), Main High-Contrast Answer Hero Card, appendTerminalLog(), applyOverlayBox(), Frontend Session & Card State Machine, connectEventStream() SSE Client, detectActivePhoneViewport(), detectWhiteCardBounds() (+63 more)

### Community 2 - ".pre_solve_question"
Cohesion: 0.10
Nodes (9): normalize_search_mode(), is_lyric_fill_in_blank(), is_option_dependent_question(), is_standalone_presolvable_riddle(), strip_spectator_banner_text(), normalize_question_for_match(), question_similarity(), token_containment() (+1 more)

### Community 3 - "screen_layout.py"
Cohesion: 0.06
Nodes (31): LayoutCalibration, classify_visual_screen_state(), count_visual_option_rows(), crop_to_active_phone_viewport(), detect_active_phone_viewport(), detect_active_phone_viewport_with_frame(), detect_option_boxes(), detect_post_quiz_summary_visual() (+23 more)

### Community 4 - "Synthetic UI Test Suite"
Cohesion: 0.04
Nodes (34): render_synthetic_shopee_screen(), _make_blurry_four_pill_card(), _render_answer_reveal_screen(), _render_question_only_screen(), test_answer_reveal_card_and_waiting_next_question_lifecycle(), test_black_bar_auto_trim_pillarbox_letterbox_and_ui_hook(), test_blue_selection_vs_answer_key_reveal_and_pill_stillness(), test_chromatic_confetti_masking_and_bleed_strip() (+26 more)

### Community 5 - "is_model_in_cooldown"
Cohesion: 0.14
Nodes (14): _clamp_presolve_reason(), PreSolveResult, _usable(), _failed(), _usable_v(), _usable(), _esc_healthy(), _p2w_healthy() (+6 more)

### Community 6 - "ocr_guard.py"
Cohesion: 0.05
Nodes (37): _cache_question_block_ocr(), _classify_operator_patch(), _correct_arithmetic_operators(), detect_embedded_graphic(), encode_vision_card(), encode_vision_question_crop(), enhance_card_for_vision(), ensure_vit_resolution() (+29 more)

### Community 7 - "._presolve_eco_smart"
Cohesion: 0.10
Nodes (9): get_model_spec(), _presolve_answers_equivalent(), _PreSolveCacheEntry, _role_prof(), _finalize(), _find_agreement(), _stop_pending(), _format_two_votes() (+1 more)

### Community 8 - "Web Search & Snippets"
Cohesion: 0.07
Nodes (20): _run_bg(), _clean_text(), filter_relevant_results(), format_compact_snippets(), _is_lyrics_or_music_query(), is_source_ssl_disabled(), _is_ssl_error(), _is_word_or_idiom_query() (+12 more)

### Community 9 - "QuizEventBus"
Cohesion: 0.12
Nodes (3): QuizEventBus, serve_app(), _StdoutEventTee

### Community 10 - "_make_dummy_jpeg_bytes"
Cohesion: 0.10
Nodes (18): compute_calibrated_confidence(), _make_dummy_jpeg_bytes(), test_confidence_calibration(), test_consistent_low_effort_across_turn1_and_turn2(), test_g35_cold_socket_wordplay_seeds_and_punchline_strength_tiebreak(), test_sanitize_single_letter_reasoning(), test_search_mode_always_and_off(), test_spectator_force_stop_start_and_active_isolation() (+10 more)

### Community 11 - "TwoPhaseCardStateMachine"
Cohesion: 0.09
Nodes (9): analyze_masked_card_frame(), _build_interior_masks(), grid_diff(), luma_grid_diff(), _mask_has_cells(), MaskedFrameStabilityTracker, min_shifted_grid_diff(), _to_rgb_image() (+1 more)

### Community 12 - "._run_phase2_solve"
Cohesion: 0.07
Nodes (11): arithmetic_mismatch_needs_vision(), calibrate_confidence(), format_options_line(), has_arithmetic_operator(), _InFlightHandle, _is_arithmetic_question(), normalize_question_key(), _resolve_backup_fields() (+3 more)

### Community 13 - "sumopod_client.py"
Cohesion: 0.11
Nodes (25): _as_dict(), extract_completion_parts(), _extract_numeric_field(), extract_partial_stream_answer(), _flatten_reasoning_text(), _get_field(), _normalize_aliases(), _normalize_alt_letter() (+17 more)

### Community 14 - "_make_fake_response"
Cohesion: 0.09
Nodes (35): _make_fake_response(), model_dump(), _make_status_error(), test_alt_reason_guaranteed_and_clean_verified_eco_single(), _side_eff(), test_anthropic_and_multi_provider_request_shaping_and_balanced_json(), _side_effect(), test_balance_calculation_and_flask_routes() (+27 more)

### Community 15 - "QuizSolver"
Cohesion: 0.06
Nodes (10): QuizSolver, test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release(), test_niche_local_trivia_inapp_and_luna_uncertain_g35_escalate(), test_partner_grace_holds_for_reasoning_partner_on_uncertain_lite(), test_phase2_single_flight_dedup_coalesces_concurrent_calls(), test_practice_all_4_key_positions_skip_presearch_joke_presolve_g35l_cd_and_cleaners(), test_sequential_digit_math_fix_and_self_doubt_cap(), test_tri_ensemble_multi_buffer_stream_partial_and_benchmark_summary() (+2 more)

### Community 16 - "cli.py"
Cohesion: 0.09
Nodes (10): build_local_url(), format_warmup_banner(), _is_addr_in_use(), _is_wsl_env(), main(), open_browser_best_effort(), resolve_bind_port(), _sanitize_status_codes() (+2 more)

### Community 17 - "_safe_ocr_crop"
Cohesion: 0.10
Nodes (11): _clean_foreground_specks(), get_ocr_engine(), has_tesseract(), OCRGuardEngine, _run_one(), _pad_white_border(), PersistentTesseract, _safe_ocr_crop() (+3 more)

### Community 18 - "sumopod_client.py"
Cohesion: 0.11
Nodes (9): model_supports_vision(), _default_caps_for_model(), get_model_state_snapshot(), ModelCapabilities, ModelRuntimeState, record_call_start(), record_failover(), record_hedge() (+1 more)

### Community 19 - "test_wordplay_seed_prewarm_and_compact_joke_caps"
Cohesion: 0.40
Nodes (3): test_night_turbo_manual_toggle_vision_exclusion_and_fallback_warning(), test_wordplay_seed_prewarm_and_compact_joke_caps(), _mock_quiz()

### Community 20 - "prompts.py"
Cohesion: 0.08
Nodes (18): _append_archetype_addenda(), build_ocr_fallback_user_prompt(), build_phonetic_scout_prompt(), build_presolve_system_prompt(), build_presolve_user_prompt(), build_riddle_lateral_system_prompt(), build_text_quiz_user_prompt(), build_vision_presolve_user_prompt() (+10 more)

### Community 21 - "._solve_eco_smart"
Cohesion: 0.10
Nodes (18): _compute_dynamic_partner_grace(), _has_concrete_work_title(), _is_gemini_pro_flash(), _format_two(), _abort_branch_b_all(), _apply_joke_caps(), _arbitrate_risky_survivor(), _branch_b_diag() (+10 more)

### Community 22 - ".complete_presolve"
Cohesion: 0.15
Nodes (4): build_math_vision_presolve_user_prompt(), build_wordplay_seeds_system_prompt(), degrade_model_caps_on_400(), record_success()

### Community 23 - "test_task1234_spectator_pill_adb_daemon_lite_presolve_and_ocr_crop"
Cohesion: 0.07
Nodes (4): test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified(), _fake_popen(), test_task1234_spectator_pill_adb_daemon_lite_presolve_and_ocr_crop(), test_windows_adb_exec_bypass_broken_pipe_shutdown_and_ui_badge()

### Community 24 - "test_needs_math_vision_and_math_lock_confidence"
Cohesion: 0.29
Nodes (3): test_ambiguous_math_vision_presolve_and_sequential_assembly(), _fake_math_vision(), test_needs_math_vision_and_math_lock_confidence()

### Community 26 - "time"
Cohesion: 0.15
Nodes (7): main(), _pick_free_port(), resolve_profile_key(), _next_retry_delay(), _read_log_tail(), run_cloudflare_tunnel(), _start_tunnel_once()

### Community 27 - "re"
Cohesion: 0.07
Nodes (27): classify_card_risk(), classify_non_quiz_screen(), _clean_leading_option_artifacts(), clean_ocr_edge_artifacts(), _clean_ocr_lines(), detect_card_phase(), detect_emoji_visual_puzzle(), detect_exclusion_cue() (+19 more)

### Community 28 - "scan_phonetic_puns"
Cohesion: 0.22
Nodes (7): _extract_content_tokens(), generate_reverse_phonetic_forms(), _iter_option_parts(), normalize_en_to_id_phonetic(), _phonetic_similarity(), scan_phonetic_puns(), _weighted_edit_distance()

### Community 29 - "._solve_tri_ensemble"
Cohesion: 0.11
Nodes (21): _classify_punchline_mechanism(), _cancel_pending(), _consume_done(), _finalize_result(), _find_majority(), _format_votes(), _get_pun_auto(), _is_weak_joke_vote() (+13 more)

### Community 30 - "test_tier_first_math_word_phonetic_pun_override_and_escalated_grace"
Cohesion: 0.21
Nodes (4): find_bilingual_phonetic_pun_matches(), find_bilingual_phonetic_pun_scored(), normalize_english_to_id_phonetic(), _normalize_id_option_word()

### Community 31 - "AdbClicker"
Cohesion: 0.07
Nodes (4): AdbClicker, get_adb_status(), get_default_adb_clicker(), _resolve_monkey_port()

### Community 32 - "config.py"
Cohesion: 0.15
Nodes (6): is_default_thinking_model(), model_supports_thinking(), resolve_force_ipv4(), _resolve_hard_deadline_sec(), resolve_option_settle_ms(), resolve_transition_settle_ms()

### Community 35 - "math_solver.py"
Cohesion: 0.14
Nodes (18): _fmt_num(), _match_value_to_options(), MathVerificationResult, _parse_id_number(), _parse_id_word_number(), _plain_number_at(), _solve_buy_get_free(), _solve_fencepost() (+10 more)

### Community 36 - "salvage_early_buffer_commit"
Cohesion: 0.19
Nodes (6): _extract_balanced_json_object(), parse_wordplay_seeds_response(), salvage_early_buffer_commit(), salvage_stream_buffer_vote(), _strip_markdown_fences(), test_next_gen_model_stack_runtime_fallbacks_and_wordplay_seeds_keys()

### Community 37 - "_wrap_text_px"
Cohesion: 0.22
Nodes (4): _draw_padlock_icon(), _load_font(), _resolve_sans_font_path(), _wrap_text_px()

### Community 38 - "_math_consistency_fix"
Cohesion: 0.25
Nodes (4): _derive_math_value_from_reason(), _math_consistency_fix(), _norm_math_number_token(), _strip_contradictory_reason_tail()

### Community 39 - "solve_cipher_deterministically"
Cohesion: 0.07
Nodes (12): atbash_transform(), caesar_transform(), CipherResult, decode_a1z26(), decode_morse(), deduce_pair_rule(), extract_acrostic(), _match_decoded_to_options() (+4 more)

### Community 41 - "solver.py"
Cohesion: 0.07
Nodes (14): build_exclusion_search_query(), classify_ocr_text(), clear_question_block_ocr_cache(), compute_visual_cache_key(), detect_lang_profile(), detect_tts_lang(), extract_presearch_queries(), extract_question_number() (+6 more)

### Community 42 - "is_night_turbo_window"
Cohesion: 0.11
Nodes (27): tap_option(), is_night_turbo_window(), create_app(), adb_status(), adb_tap(), balance(), cancel_requests(), config_endpoint() (+19 more)

### Community 43 - "reset_model_caps"
Cohesion: 0.06
Nodes (15): reset_model_caps(), test_eco_smart_zero_overhead_and_adaptive_escalate(), test_eco_vision_qwen_pair_and_grace_hold_release(), test_footer_alignment_universal_stall_breaker_text_fallback_stopwords_and_autolock(), test_joke_safety_hedge_at_4s_rescue_and_authority_preference(), test_math_reasoning_escalate_excludes_dropped_and_respects_budget(), _setup(), test_phase2_inflight_grace_1400ms_and_math_fast_handoff() (+7 more)

### Community 44 - "Graphify Agent Instructions"
Cohesion: 0.33
Nodes (7): graphify-out/graph.json, graphify-out/GRAPH_REPORT.md, graphify, graphify CLI Commands, graphify-out/ Knowledge Graph, Subagent Graph-First Rule, graphify-out/wiki/index.md

### Community 45 - "Async Python Skill Patterns"
Cohesion: 0.33
Nodes (6): AsyncDatabaseConnection, Async Python Patterns Details, WebSocketServer, Coroutines and Tasks, Async Python Patterns Skill, asyncio Event Loop

### Community 46 - "parse_cli_args"
Cohesion: 0.29
Nodes (3): build_parser(), parse_cli_args(), test_cli_arg_parsing_env_defaults_and_clamping()

### Community 48 - "Python Architecture & Anti-Patterns"
Cohesion: 0.40
Nodes (5): Python Anti-Patterns Review Checklist, Python Anti-Patterns Checklist Skill, Python Design Patterns Details, Python Design Patterns Skill, KISS, SRP, Composition Over Inheritance

### Community 49 - "Shopee Quiz Profiles & Calibration"
Cohesion: 0.40
Nodes (5): eco_smart Quiz Profile, Epistemic Confidence Calibration, Kuis Shopee 12.12 Project, pay_to_win Quiz Profile, Python Package Dependencies

### Community 51 - "test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap"
Cohesion: 0.07
Nodes (11): build_system_prompt(), cfg_profile_eco(), test_default_json_object_and_prompt_cache_stability(), test_latency_sla_early_salvage_ocr_reuse_and_fast_frontend(), test_native_language_prompts_pun_caps_math_guard_and_salvage(), test_proactive_presearch_and_1_turn_vision(), _vision_once(), test_reason_first_schema_and_partial_extraction() (+3 more)

### Community 52 - "argparse"
Cohesion: 0.14
Nodes (4): build_standalone_notebook(), main(), main(), load_api_key()

### Community 53 - "Python Resource Cleanup Patterns"
Cohesion: 0.50
Nodes (4): Python Resource Management Details, ExitStack and AsyncExitStack, Context Managers (__enter__/__exit__), Python Resource Management Skill

### Community 54 - "Pytest AAA Patterns"
Cohesion: 0.67
Nodes (4): Python Testing Advanced Patterns, Python Testing Patterns Details, Arrange-Act-Assert (AAA) Pattern, Python Testing Patterns Skill

### Community 55 - "CallProgress"
Cohesion: 0.12
Nodes (3): CallProgress, SoftDeadlineExceeded, test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle()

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

### Community 64 - "test_concurrent_phase1_atomic_dedup_and_top_chrome_mask"
Cohesion: 0.22
Nodes (4): test_concurrent_phase1_atomic_dedup_and_top_chrome_mask(), test_fuzzy_presolve_matching_and_concurrent_phase1_dedup(), _slow_presolve(), test_presolve_excludes_q4_eco_hedge_and_phase2_cancels_active()

### Community 71 - "SumoPodClient"
Cohesion: 0.08
Nodes (25): SumoPodClient, _loop(), test_active_cv_mask_gate_opt_a_anchor_no_tools_haiku_floor_and_dynamic_phase_dot(), test_bidirectional_pun_promo_prewarm_anthropic_jpeg_presolve_typo_and_fraction_solver(), test_cipher_solver_emoji_lyric_translation_joke_pop_culture_and_opt_dep(), test_cli_warmup_banner_no_leakage_and_local_url_auth(), test_client_keepalive_heartbeat_and_pool(), test_dashscope_param_mutual_exclusion_starvation_guard_and_joke_hedge_fresh_socket() (+17 more)

### Community 73 - "Any"
Cohesion: 0.10
Nodes (12): _collect_bidirectional_pun_ctx(), _compute_auto_phonetic_pun(), _eco_verifier_for_risk(), extract_ocr_last_resort_answer(), _extract_positive_phonetic_hits(), _log_pun_scan(), _maybe_apply_phonetic_pun_override(), _merge_epistemic_fields() (+4 more)

### Community 82 - "match_presolve_to_options"
Cohesion: 0.12
Nodes (10): _canonical_num_token(), _distinctive_content_tokens(), _extract_norm_forms(), match_presolve_to_options(), MatchResult, _parse_spelled_number(), _qty_compatible(), _score_candidate_vs_option() (+2 more)

### Community 86 - "run_probe_cheap_smart"
Cohesion: 0.23
Nodes (6): _estimate_card_cost(), fetch_live_model_ids(), load_cheap_smart_cards(), main(), resolve_live_model_id(), run_probe_cheap_smart()

### Community 88 - "test_warmup_pool_handles_read_timeout_and_partial_failures"
Cohesion: 0.20
Nodes (3): test_adb_devices_timeout_sanitized_and_status_not_flooded(), test_warmup_pool_handles_read_timeout_and_partial_failures(), _raise_timeout()

## Knowledge Gaps
- **44 isolated node(s):** `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks`, `asyncio Event Loop`, `Python Anti-Patterns Review Checklist` (+39 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 734 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **18 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `QuizSolver` connect `QuizSolver` to `benchmark.py`, `.pre_solve_question`, `Synthetic UI Test Suite`, `is_model_in_cooldown`, `._presolve_eco_smart`, `Web Search & Snippets`, `QuizEventBus`, `_make_dummy_jpeg_bytes`, `._run_phase2_solve`, `_make_fake_response`, `cli.py`, `test_wordplay_seed_prewarm_and_compact_joke_caps`, `prompts.py`, `._solve_eco_smart`, `test_task1234_spectator_pill_adb_daemon_lite_presolve_and_ocr_crop`, `test_needs_math_vision_and_math_lock_confidence`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `time`, `._solve_tri_ensemble`, `test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot`, `Pay-to-Win Arbiter Tests`, `solve_cipher_deterministically`, `test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge`, `solver.py`, `is_night_turbo_window`, `reset_model_caps`, `test_dedupe_seats_vision_presolve_exclusion_playful_and_stray_tokens`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `argparse`, `CallProgress`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `SumoPodClient`, `Any`, `.pre_solve_cache_lock`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`?**
  _High betweenness centrality (0.123) - this node is a cross-community bridge._
- **Are the 97 inferred relationships involving `QuizSolver` (e.g. with `main()` and `main()`) actually correct?**
  _`QuizSolver` has 97 INFERRED edges - model-reasoned connections that need verification._
- **What connects `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks` to the rest of the system?**
  _44 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `benchmark.py` be split into smaller, more focused modules?**
  _Cohesion score 0.061569416498993966 - nodes in this community are weakly interconnected._
- **Why does `SumoPodClient` connect `SumoPodClient` to `screen_layout.py`, `Synthetic UI Test Suite`, `QuizEventBus`, `_make_dummy_jpeg_bytes`, `._run_phase2_solve`, `sumopod_client.py`, `_make_fake_response`, `QuizSolver`, `cli.py`, `test_wordplay_seed_prewarm_and_compact_joke_caps`, `prompts.py`, `.complete_presolve`, `test_task1234_spectator_pill_adb_daemon_lite_presolve_and_ocr_crop`, `test_needs_math_vision_and_math_lock_confidence`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `time`, `test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot`, `Pay-to-Win Arbiter Tests`, `salvage_early_buffer_commit`, `solve_cipher_deterministically`, `test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge`, `solver.py`, `is_night_turbo_window`, `reset_model_caps`, `test_dedupe_seats_vision_presolve_exclusion_playful_and_stray_tokens`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `argparse`, `CallProgress`, `test_concurrent_phase1_atomic_dedup_and_top_chrome_mask`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`, `run_probe_cheap_smart`, `test_warmup_pool_handles_read_timeout_and_partial_failures`?**
  _High betweenness centrality (0.081) - this node is a cross-community bridge._
- **Are the 109 inferred relationships involving `SumoPodClient` (e.g. with `run_probe_cheap_smart()` and `main()`) actually correct?**
  _`SumoPodClient` has 109 INFERRED edges - model-reasoned connections that need verification._
- **Should `Frontend UI & Frame Pipeline` be split into smaller, more focused modules?**
  _Cohesion score 0.05246913580246913 - nodes in this community are weakly interconnected._