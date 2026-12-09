# Graph Report - kuis-shopee-1212  (2026-12-09)

## Corpus Check
- 28 files · ~190,201 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 3, .example 1, .ipynb 1)

## Summary
- 1532 nodes · 4058 edges · 79 communities (59 shown, 20 thin omitted)
- Extraction: 83% EXTRACTED · 17% INFERRED · 0% AMBIGUOUS · INFERRED: 671 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `8d945854`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- benchmark.py
- Frontend UI & Frame Pipeline
- re
- numpy
- Synthetic UI Test Suite
- _make_dummy_jpeg_bytes
- .pre_solve_question
- reset_model_caps
- Web Search & Snippets
- .solve_card_image
- detect_card_phase
- frame_stability.py
- sumopod_client.py
- JSON & Stream Recovery
- Fake Response Test Helpers
- get_model_spec
- AdbClicker
- Libtesseract OCR Pool
- CallProgress
- Flask Waitress Server App
- Quiz Prompt Templates
- Model Routing & Partner Grace
- Option Alignment Matcher
- run_local.py
- create_app
- ocr_guard.py
- test_eco_smart_solo_hedge_verify_and_risky_dual_routing
- test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge
- clear_blok_soal_ocr_cache
- ._solve_tri_ensemble
- Config Profile Resolution
- classify_card_risk
- config.py
- test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot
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
- ._presolve_tri_ensemble
- Python Architecture & Anti-Patterns
- Shopee Quiz Profiles & Calibration
- print_grand_total_scoreboard
- get_model_caps
- QuizSolver
- Python Resource Cleanup Patterns
- Pytest AAA Patterns
- _classify_punchline_mechanism
- Python Type Safety Protocols
- Tailwind Design System Docs
- Frontend Design Skill
- Python Configuration Settings
- Python Error Handling Patterns
- Python Performance Optimization
- _InFlightHandle
- extract_ocr_question_and_options
- test_multi_session_manifest_loading_and_grand_total_scoreboard
- Python Project Structure Docs
- Flask Python Skill
- Python Code Style Standards
- Smart OCR Skill
- Quiz Assistant Package Root
- server.py
- extract_presearch_queries
- test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle
- is_answer_reveal_card
- test_wikimedia_html_stripping_and_user_agent
- test_warmup_pool_handles_read_timeout_and_partial_failures
- test_explicit_badge_no_shift_upward_retry_and_duplicate_option_gate

## God Nodes (most connected - your core abstractions)
1. `QuizSolver` - 135 edges
2. `SumoPodClient` - 128 edges
3. `reset_model_caps()` - 72 edges
4. `_make_dummy_jpeg_bytes()` - 66 edges
5. `create_app()` - 55 edges
6. `extract_structured_card_ocr()` - 46 edges
7. `_make_fake_response()` - 42 edges
8. `get_model_caps()` - 39 edges
9. `AdbClicker` - 34 edges
10. `CallProgress` - 34 edges

## Surprising Connections (you probably didn't know these)
- `test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot()` --uses--> `AdbClicker`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/adb_clicker.py
- `test_fast_adb_monkey_reason_first_acrostic_practice_cv_and_stacked_ui()` --uses--> `AdbClicker`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/adb_clicker.py
- `test_persistent_tesseract_close_is_idempotent()` --uses--> `PersistentTesseract`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py
- `test_question_has_embedded_graphic_and_text_first_auto_vision_fallback()` --uses--> `StructuredCardOCR`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py
- `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap()` --uses--> `StructuredCardOCR`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py

## Import Cycles
- None detected.

## Communities (79 total, 20 thin omitted)

### Community 0 - "benchmark.py"
Cohesion: 0.08
Nodes (28): compute_stability_report(), crop_and_encode(), default_benchmark_dir(), detect_white_card_bounds_py(), discover_live_sessions(), _evaluate_items(), _extract_raw_card_and_vision_jpeg(), has_live_benchmark_data() (+20 more)

### Community 1 - "Frontend UI & Frame Pipeline"
Cohesion: 0.05
Nodes (71): analyzeCardFrame(), Main High-Contrast Answer Hero Card, appendTerminalLog(), applyOverlayBox(), Frontend Session & Card State Machine, connectEventStream() SSE Client, detectActivePhoneViewport(), detectWhiteCardBounds() (+63 more)

### Community 2 - "re"
Cohesion: 0.10
Nodes (14): _detect_math_word_risk(), has_valid_four_options(), find_bilingual_phonetic_pun_matches(), find_bilingual_phonetic_pun_scored(), normalize_english_to_id_phonetic(), _normalize_id_option_word(), _extract_content_tokens(), generate_reverse_phonetic_forms() (+6 more)

### Community 3 - "numpy"
Cohesion: 0.07
Nodes (31): LayoutCalibration, is_answer_reveal_visual(), classify_visual_screen_state(), count_visual_option_rows(), crop_to_active_phone_viewport(), detect_active_phone_viewport(), detect_active_phone_viewport_with_frame(), detect_option_boxes() (+23 more)

### Community 4 - "Synthetic UI Test Suite"
Cohesion: 0.04
Nodes (30): render_synthetic_shopee_screen(), _make_blurry_four_pill_card(), _render_answer_reveal_screen(), _render_question_only_screen(), test_answer_reveal_card_and_waiting_next_question_lifecycle(), test_black_bar_auto_trim_pillarbox_letterbox_and_ui_hook(), test_blue_selection_vs_answer_key_reveal_and_pill_stillness(), test_early_return_quorum_cuts_off_slow_ddgs() (+22 more)

### Community 5 - "_make_dummy_jpeg_bytes"
Cohesion: 0.09
Nodes (13): _make_dummy_jpeg_bytes(), test_emergency_rescue_promotes_high_logic_over_low_guess_survivor(), test_footer_alignment_universal_stall_breaker_text_fallback_stopwords_and_autolock(), test_joke_partner_grace_5800ms_ceiling_and_2800ms_zero_byte_backup(), test_joke_safety_hedge_at_4s_rescue_and_authority_preference(), test_niche_local_trivia_inapp_and_luna_uncertain_g35_escalate(), test_pay_to_win_stall_rescue_fires_with_partial_bytes_and_grace_cap(), test_phase2_inflight_grace_1400ms_and_math_fast_handoff() (+5 more)

### Community 6 - ".pre_solve_question"
Cohesion: 0.09
Nodes (8): normalize_search_mode(), is_lyric_fill_in_blank(), is_standalone_presolvable_riddle(), strip_spectator_banner_text(), normalize_question_for_match(), _PreSolveCacheEntry, question_similarity(), token_containment()

### Community 7 - "reset_model_caps"
Cohesion: 0.08
Nodes (15): compute_calibrated_confidence(), reset_model_caps(), test_cipher_solver_emoji_lyric_translation_joke_pop_culture_and_opt_dep(), test_confidence_calibration(), test_eco_smart_zero_overhead_and_adaptive_escalate(), test_joke_arbitration_blocks_low_guess_plus_fast_backup_over_g35(), test_novel_archetypes_detection_routing_presearch_and_zero_leakage(), test_ready_no_question_blank_card_blocker_and_chrome_strip() (+7 more)

### Community 8 - "Web Search & Snippets"
Cohesion: 0.08
Nodes (20): _run_bg(), _clean_text(), filter_relevant_results(), format_compact_snippets(), _is_lyrics_or_music_query(), is_source_ssl_disabled(), _is_ssl_error(), _is_word_or_idiom_query() (+12 more)

### Community 9 - ".solve_card_image"
Cohesion: 0.08
Nodes (9): _collect_bidirectional_pun_ctx(), extract_ocr_last_resort_answer(), _extract_positive_phonetic_hits(), format_options_line(), _log_pun_scan(), _maybe_apply_phonetic_pun_override(), normalize_question_key(), _phonetic_scan_matches_letter() (+1 more)

### Community 10 - "detect_card_phase"
Cohesion: 0.13
Nodes (12): clean_ocr_edge_artifacts(), detect_card_phase(), is_clean_phase1_question_text(), _is_math_expr_question_text(), is_option_dependent_question(), normalize_ocr_whitespace(), strip_card_boilerplate(), strip_ready_phase_lines() (+4 more)

### Community 11 - "frame_stability.py"
Cohesion: 0.10
Nodes (9): analyze_masked_card_frame(), _build_interior_masks(), grid_diff(), luma_grid_diff(), _mask_has_cells(), MaskedFrameStabilityTracker, min_shifted_grid_diff(), _to_rgb_image() (+1 more)

### Community 12 - "sumopod_client.py"
Cohesion: 0.09
Nodes (18): model_supports_vision(), _as_dict(), _default_caps_for_model(), extract_completion_parts(), _extract_numeric_field(), _get_field(), get_model_state_snapshot(), ModelCapabilities (+10 more)

### Community 13 - "JSON & Stream Recovery"
Cohesion: 0.11
Nodes (22): _extract_balanced_json_object(), extract_partial_stream_answer(), _flatten_reasoning_text(), _normalize_aliases(), _normalize_alt_letter(), _normalize_idiom_variants(), _normalize_phonetic_scan(), _normalize_punchline_strength() (+14 more)

### Community 14 - "Fake Response Test Helpers"
Cohesion: 0.08
Nodes (35): _make_fake_response(), _make_status_error(), test_alt_reason_guaranteed_and_clean_verified_eco_single(), _side_eff(), test_anthropic_and_multi_provider_request_shaping_and_balanced_json(), _side_effect(), test_balance_calculation_and_flask_routes(), test_eco_smart_circuit_breaker_and_cooldown_fallback() (+27 more)

### Community 15 - "get_model_spec"
Cohesion: 0.16
Nodes (6): get_model_spec(), _eco_verifier_for_risk(), _preferred_gemini_flash(), _role_prof(), _role_profile(), _riddle_kind()

### Community 16 - "AdbClicker"
Cohesion: 0.05
Nodes (8): AdbClicker, get_adb_status(), get_default_adb_clicker(), _resolve_monkey_port(), tap_option(), test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified(), _fake_popen(), test_windows_adb_exec_bypass_broken_pipe_shutdown_and_ui_badge()

### Community 17 - "Libtesseract OCR Pool"
Cohesion: 0.10
Nodes (11): _clean_foreground_specks(), get_ocr_engine(), OCRGuardEngine, _run_one(), _pad_white_border(), PersistentTesseract, _safe_ocr_crop(), test_persistent_tesseract_close_is_idempotent() (+3 more)

### Community 18 - "CallProgress"
Cohesion: 0.13
Nodes (3): _branch_b_diag(), CallProgress, record_success()

### Community 19 - "Flask Waitress Server App"
Cohesion: 0.10
Nodes (9): build_local_url(), format_warmup_banner(), _is_addr_in_use(), _is_wsl_env(), main(), open_browser_best_effort(), resolve_bind_port(), _sanitize_status_codes() (+1 more)

### Community 20 - "Quiz Prompt Templates"
Cohesion: 0.11
Nodes (13): _append_archetype_addenda(), build_ocr_fallback_user_prompt(), build_phonetic_scout_prompt(), build_presolve_system_prompt(), build_presolve_user_prompt(), build_text_quiz_user_prompt(), build_vision_user_prompt(), build_wordplay_seeds_system_prompt() (+5 more)

### Community 21 - "Model Routing & Partner Grace"
Cohesion: 0.13
Nodes (15): _compute_dynamic_partner_grace(), _is_gemini_pro_flash(), _format_two(), _apply_joke_caps(), _arbitrate_risky_survivor(), _drop_pending_partners(), _format_two_votes(), _handle_risky_done() (+7 more)

### Community 22 - "Option Alignment Matcher"
Cohesion: 0.06
Nodes (25): compute_visual_cache_key(), detect_lang_profile(), detect_tts_lang(), extract_question_number(), has_tesseract(), calibrate_confidence(), _canonical_num_token(), _distinctive_content_tokens() (+17 more)

### Community 23 - "run_local.py"
Cohesion: 0.36
Nodes (3): main(), _pick_free_port(), load_api_key()

### Community 24 - "create_app"
Cohesion: 0.08
Nodes (27): is_night_turbo_window(), create_app(), adb_status(), adb_tap(), balance(), cancel_requests(), config_endpoint(), control_spectator() (+19 more)

### Community 25 - "ocr_guard.py"
Cohesion: 0.07
Nodes (26): _cache_blok_soal_ocr(), classify_ocr_text(), _clean_ocr_lines(), detect_embedded_graphic(), _detect_leading_option_badge(), encode_vision_card(), enhance_card_for_vision(), ensure_vit_resolution() (+18 more)

### Community 29 - "._solve_tri_ensemble"
Cohesion: 0.21
Nodes (11): _cancel_pending(), _consume_done(), _finalize_result(), _format_votes(), _get_pun_auto(), _launch_slot(), _maybe_launch_arbiter(), _submit_slot() (+3 more)

### Community 30 - "Config Profile Resolution"
Cohesion: 0.16
Nodes (5): ensure_cloudflared(), _next_retry_delay(), _read_log_tail(), run_cloudflare_tunnel(), _start_tunnel_once()

### Community 31 - "classify_card_risk"
Cohesion: 0.13
Nodes (8): classify_card_risk(), detect_emoji_visual_puzzle(), detect_riddle_joke(), extract_ocr_options(), is_joke_riddle(), render_card_zones_overlay(), StructuredCardOCR, test_classify_card_risk_excludes_objective_superlatives_and_flags_riddles()

### Community 32 - "config.py"
Cohesion: 0.18
Nodes (3): model_supports_thinking(), resolve_force_ipv4(), _resolve_hard_deadline_sec()

### Community 33 - "test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot"
Cohesion: 0.13
Nodes (3): build_sumopod_http_transport(), SoftDeadlineExceeded, test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot()

### Community 36 - "run_probe_cheap_smart"
Cohesion: 0.23
Nodes (6): _estimate_card_cost(), fetch_live_model_ids(), load_cheap_smart_cards(), main(), resolve_live_model_id(), run_probe_cheap_smart()

### Community 37 - "benchmark.py"
Cohesion: 0.22
Nodes (4): _draw_padlock_icon(), _load_font(), _resolve_sans_font_path(), _wrap_text_px()

### Community 38 - "test_riddle_pun_vs_state_scratchpad_determinism_and_stability"
Cohesion: 0.17
Nodes (6): build_riddle_lateral_system_prompt(), test_night_turbo_manual_toggle_vision_exclusion_and_fallback_warning(), test_riddle_pun_vs_state_scratchpad_determinism_and_stability(), _kw_side(), test_wordplay_seed_prewarm_and_compact_joke_caps(), _mock_quiz()

### Community 39 - "solve_cipher_deterministically"
Cohesion: 0.14
Nodes (12): atbash_transform(), caesar_transform(), CipherResult, decode_a1z26(), decode_morse(), deduce_pair_rule(), extract_acrostic(), _match_decoded_to_options() (+4 more)

### Community 40 - "json"
Cohesion: 0.19
Nodes (3): build_standalone_notebook(), main(), main()

### Community 41 - "resolve_transition_settle_ms"
Cohesion: 0.17
Nodes (5): build_parser(), parse_cli_args(), resolve_profile_key(), resolve_transition_settle_ms(), test_cli_arg_parsing_env_defaults_and_clamping()

### Community 42 - "test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap"
Cohesion: 0.09
Nodes (8): build_system_prompt(), test_default_json_object_and_prompt_cache_stability(), test_latency_sla_early_salvage_ocr_reuse_and_fast_frontend(), test_proactive_presearch_and_1_turn_vision(), _vision_once(), test_reason_first_schema_and_partial_extraction(), test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap(), test_tier_first_math_word_phonetic_pun_override_and_escalated_grace()

### Community 43 - "SumoPodClient"
Cohesion: 0.07
Nodes (30): is_default_thinking_model(), degrade_model_caps_on_400(), SumoPodClient, _loop(), test_active_cv_mask_gate_opt_a_anchor_no_tools_haiku_floor_and_dynamic_phase_dot(), test_bidirectional_pun_promo_prewarm_anthropic_jpeg_presolve_typo_and_fraction_solver(), test_cli_warmup_banner_no_leakage_and_local_url_auth(), test_client_keepalive_heartbeat_and_pool() (+22 more)

### Community 44 - "Graphify Agent Instructions"
Cohesion: 0.33
Nodes (7): graphify-out/graph.json, graphify-out/GRAPH_REPORT.md, graphify, graphify CLI Commands, graphify-out/ Knowledge Graph, Subagent Graph-First Rule, graphify-out/wiki/index.md

### Community 45 - "Async Python Skill Patterns"
Cohesion: 0.33
Nodes (6): AsyncDatabaseConnection, Async Python Patterns Details, WebSocketServer, Coroutines and Tasks, Async Python Patterns Skill, asyncio Event Loop

### Community 46 - "math_solver.py"
Cohesion: 0.24
Nodes (12): _fmt_num(), _match_value_to_options(), MathVerificationResult, _parse_id_number(), _solve_fencepost(), _solve_geometry(), _solve_linear_mixture(), solve_math_word_deterministically() (+4 more)

### Community 47 - "._presolve_tri_ensemble"
Cohesion: 0.16
Nodes (5): _presolve_answers_equivalent(), _finalize(), _find_agreement(), _stop_pending(), _abort_branch_b_all()

### Community 48 - "Python Architecture & Anti-Patterns"
Cohesion: 0.40
Nodes (5): Python Anti-Patterns Review Checklist, Python Anti-Patterns Checklist Skill, Python Design Patterns Details, Python Design Patterns Skill, KISS, SRP, Composition Over Inheritance

### Community 49 - "Shopee Quiz Profiles & Calibration"
Cohesion: 0.40
Nodes (5): eco_smart Quiz Profile, Epistemic Confidence Calibration, Kuis Shopee 12.12 Project, pay_to_win Quiz Profile, Python Package Dependencies

### Community 50 - "print_grand_total_scoreboard"
Cohesion: 0.29
Nodes (5): format_calibration_audit_lines(), format_cost_summary_line(), print_grand_total_scoreboard(), test_benchmark_cost_summary_handles_balances_and_none(), test_grand_total_eco_smart_columns_and_calibration_audit()

### Community 51 - "get_model_caps"
Cohesion: 0.29
Nodes (7): _usable(), _usable(), _maybe_launch_fast_backup(), _p2w_healthy(), get_model_caps(), is_model_in_cooldown(), _capture_p2w_riddle()

### Community 52 - "QuizSolver"
Cohesion: 0.07
Nodes (10): QuizSolver, test_concurrent_phase1_atomic_dedup_and_top_chrome_mask(), test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release(), test_fuzzy_presolve_matching_and_concurrent_phase1_dedup(), _slow_presolve(), test_phase2_single_flight_dedup_coalesces_concurrent_calls(), test_practice_all_4_key_positions_skip_presearch_joke_presolve_g35l_cd_and_cleaners(), test_presolve_excludes_q4_eco_hedge_and_phase2_cancels_active() (+2 more)

### Community 53 - "Python Resource Cleanup Patterns"
Cohesion: 0.50
Nodes (4): Python Resource Management Details, ExitStack and AsyncExitStack, Context Managers (__enter__/__exit__), Python Resource Management Skill

### Community 54 - "Pytest AAA Patterns"
Cohesion: 0.67
Nodes (4): Python Testing Advanced Patterns, Python Testing Patterns Details, Arrange-Act-Assert (AAA) Pattern, Python Testing Patterns Skill

### Community 55 - "_classify_punchline_mechanism"
Cohesion: 0.24
Nodes (8): _classify_punchline_mechanism(), _find_majority(), _is_weak_joke_vote(), _priority_key(), _select_weighted_winner(), _joke_seat_rank(), _reasoning_detects_phonetic_pun(), _reasoning_identifies_punchline()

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

### Community 63 - "extract_ocr_question_and_options"
Cohesion: 0.27
Nodes (6): _clean_leading_option_artifacts(), extract_ocr_question_and_options(), _strip_repeated_option_badge(), _strip_selected_badge_text(), test_classify_card_risk_and_ocr_question_extraction(), test_leading_option_artifact_cleanup_preserves_signed_numbers()

### Community 72 - "extract_presearch_queries"
Cohesion: 0.28
Nodes (4): extract_presearch_queries(), extract_quoted_spans(), should_presearch(), test_multiline_ocr_quote_extraction()

## Knowledge Gaps
- **44 isolated node(s):** `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks`, `asyncio Event Loop`, `Python Anti-Patterns Review Checklist` (+39 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 641 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **20 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `QuizSolver` connect `QuizSolver` to `benchmark.py`, `Synthetic UI Test Suite`, `_make_dummy_jpeg_bytes`, `.pre_solve_question`, `reset_model_caps`, `.solve_card_image`, `Fake Response Test Helpers`, `get_model_spec`, `AdbClicker`, `CallProgress`, `Flask Waitress Server App`, `Model Routing & Partner Grace`, `Option Alignment Matcher`, `run_local.py`, `create_app`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge`, `clear_blok_soal_ocr_cache`, `._solve_tri_ensemble`, `test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot`, `Pay-to-Win Arbiter Tests`, `test_riddle_pun_vs_state_scratchpad_determinism_and_stability`, `solve_cipher_deterministically`, `json`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `SumoPodClient`, `._presolve_tri_ensemble`, `get_model_caps`, `_InFlightHandle`, `server.py`, `extract_presearch_queries`, `test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle`, `.pre_solve_cache_lock`?**
  _High betweenness centrality (0.097) - this node is a cross-community bridge._
- **Are the 86 inferred relationships involving `QuizSolver` (e.g. with `main()` and `main()`) actually correct?**
  _`QuizSolver` has 86 INFERRED edges - model-reasoned connections that need verification._
- **What connects `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks` to the rest of the system?**
  _44 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `benchmark.py` be split into smaller, more focused modules?**
  _Cohesion score 0.07570621468926554 - nodes in this community are weakly interconnected._
- **Why does `SumoPodClient` connect `SumoPodClient` to `numpy`, `Synthetic UI Test Suite`, `_make_dummy_jpeg_bytes`, `reset_model_caps`, `.solve_card_image`, `sumopod_client.py`, `Fake Response Test Helpers`, `AdbClicker`, `CallProgress`, `Flask Waitress Server App`, `Option Alignment Matcher`, `run_local.py`, `create_app`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge`, `test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot`, `Pay-to-Win Arbiter Tests`, `run_probe_cheap_smart`, `test_riddle_pun_vs_state_scratchpad_determinism_and_stability`, `solve_cipher_deterministically`, `json`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `QuizSolver`, `server.py`, `test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle`, `test_warmup_pool_handles_read_timeout_and_partial_failures`?**
  _High betweenness centrality (0.071) - this node is a cross-community bridge._
- **Are the 97 inferred relationships involving `SumoPodClient` (e.g. with `run_probe_cheap_smart()` and `main()`) actually correct?**
  _`SumoPodClient` has 97 INFERRED edges - model-reasoned connections that need verification._
- **Should `Frontend UI & Frame Pipeline` be split into smaller, more focused modules?**
  _Cohesion score 0.05246913580246913 - nodes in this community are weakly interconnected._