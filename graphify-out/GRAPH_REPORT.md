# Graph Report - kuis-shopee-1212  (2026-12-11)

## Corpus Check
- 28 files · ~199,915 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 3, .example 1, .ipynb 1)

## Summary
- 1622 nodes · 4258 edges · 78 communities (55 shown, 23 thin omitted)
- Extraction: 84% EXTRACTED · 16% INFERRED · 0% AMBIGUOUS · INFERRED: 695 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `c2f25628`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- benchmark.py
- Frontend UI & Frame Pipeline
- QuizEventBus
- screen_layout.py
- Synthetic UI Test Suite
- test_riddle_pun_vs_state_scratchpad_determinism_and_stability
- extract_structured_card_ocr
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
- SumoPodClient
- Flask Waitress Server App
- Quiz Prompt Templates
- ._solve_eco_smart
- solver.py
- test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified
- create_app
- test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot
- .solve_card_image
- compute_visual_cache_key
- print_grand_total_scoreboard
- ._solve_tri_ensemble
- test_tier_first_math_word_phonetic_pun_override_and_escalated_grace
- AdbClicker
- config.py
- build_sumopod_http_transport
- Pay-to-Win Arbiter Tests
- math_solver.py
- run_probe_cheap_smart
- _wrap_text_px
- test_eco_smart_solo_hedge_verify_and_risky_dual_routing
- solve_cipher_deterministically
- parse_user_info_balance
- sumopod_client.py
- CallProgress
- QuizSolver
- Graphify Agent Instructions
- Async Python Skill Patterns
- scan_phonetic_puns
- PreSolveResult
- Python Architecture & Anti-Patterns
- Shopee Quiz Profiles & Calibration
- salvage_stream_buffer_vote
- _InFlightHandle
- test_adb_devices_timeout_sanitized_and_status_not_flooded
- Python Resource Cleanup Patterns
- Pytest AAA Patterns
- test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle
- Python Type Safety Protocols
- Tailwind Design System Docs
- Frontend Design Skill
- Python Configuration Settings
- Python Error Handling Patterns
- Python Performance Optimization
- test_operator_geometry_and_vision_crop_encoding
- clear_question_block_ocr_cache
- test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release
- Python Project Structure Docs
- Flask Python Skill
- Python Code Style Standards
- Smart OCR Skill
- Quiz Assistant Package Root
- test_explicit_badge_no_shift_upward_retry_and_duplicate_option_gate
- test_multi_session_manifest_loading_and_grand_total_scoreboard
- test_phase2_single_flight_dedup_coalesces_concurrent_calls
- test_wikimedia_html_stripping_and_user_agent
- .warmup_pool
- json

## God Nodes (most connected - your core abstractions)
1. `QuizSolver` - 140 edges
2. `SumoPodClient` - 132 edges
3. `reset_model_caps()` - 75 edges
4. `_make_dummy_jpeg_bytes()` - 68 edges
5. `create_app()` - 55 edges
6. `extract_structured_card_ocr()` - 50 edges
7. `get_model_caps()` - 45 edges
8. `_make_fake_response()` - 42 edges
9. `CallProgress` - 36 edges
10. `AdbClicker` - 36 edges

## Surprising Connections (you probably didn't know these)
- `_as_dict()` --indirect_call--> `model_dump()`  [INFERRED]
  src/quiz_assistant/sumopod_client.py → tests/test_core.py
- `_with_header_and_chat_noise()` --calls--> `render_synthetic_shopee_screen()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/benchmark.py
- `test_persistent_tesseract_close_is_idempotent()` --uses--> `PersistentTesseract`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py
- `test_question_has_embedded_graphic_and_text_first_auto_vision_fallback()` --uses--> `StructuredCardOCR`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py
- `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap()` --uses--> `StructuredCardOCR`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py

## Import Cycles
- None detected.

## Communities (78 total, 23 thin omitted)

### Community 0 - "benchmark.py"
Cohesion: 0.08
Nodes (30): main(), compute_stability_report(), crop_and_encode(), default_benchmark_dir(), detect_white_card_bounds_py(), discover_live_sessions(), _evaluate_items(), _extract_raw_card_and_vision_jpeg() (+22 more)

### Community 1 - "Frontend UI & Frame Pipeline"
Cohesion: 0.05
Nodes (71): analyzeCardFrame(), Main High-Contrast Answer Hero Card, appendTerminalLog(), applyOverlayBox(), Frontend Session & Card State Machine, connectEventStream() SSE Client, detectActivePhoneViewport(), detectWhiteCardBounds() (+63 more)

### Community 3 - "screen_layout.py"
Cohesion: 0.07
Nodes (28): LayoutCalibration, is_answer_reveal_visual(), classify_visual_screen_state(), count_visual_option_rows(), crop_to_active_phone_viewport(), detect_active_phone_viewport(), detect_active_phone_viewport_with_frame(), detect_option_boxes() (+20 more)

### Community 4 - "Synthetic UI Test Suite"
Cohesion: 0.04
Nodes (38): render_synthetic_shopee_screen(), compute_calibrated_confidence(), _build_synthetic_1080x2400_fixture(), _make_blurry_four_pill_card(), _render_answer_reveal_screen(), _render_question_only_screen(), test_answer_reveal_card_and_waiting_next_question_lifecycle(), test_black_bar_auto_trim_pillarbox_letterbox_and_ui_hook() (+30 more)

### Community 5 - "test_riddle_pun_vs_state_scratchpad_determinism_and_stability"
Cohesion: 0.10
Nodes (8): build_riddle_lateral_system_prompt(), build_system_prompt(), test_default_json_object_and_prompt_cache_stability(), test_latency_sla_early_salvage_ocr_reuse_and_fast_frontend(), test_reason_first_schema_and_partial_extraction(), test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap(), test_riddle_pun_vs_state_scratchpad_determinism_and_stability(), _kw_side()

### Community 6 - "extract_structured_card_ocr"
Cohesion: 0.07
Nodes (24): _cache_question_block_ocr(), classify_ocr_text(), _correct_arithmetic_operators(), detect_embedded_graphic(), encode_vision_card(), encode_vision_question_crop(), enhance_card_for_vision(), ensure_vit_resolution() (+16 more)

### Community 7 - "._presolve_eco_smart"
Cohesion: 0.09
Nodes (15): _eco_verifier_for_risk(), _preferred_gemini_flash(), _presolve_answers_equivalent(), _usable(), _usable_v(), _format_two(), _usable(), _finalize() (+7 more)

### Community 8 - "Web Search & Snippets"
Cohesion: 0.07
Nodes (20): _run_bg(), _clean_text(), filter_relevant_results(), format_compact_snippets(), _is_lyrics_or_music_query(), is_source_ssl_disabled(), _is_ssl_error(), _is_word_or_idiom_query() (+12 more)

### Community 9 - "_find_interior_emoji_component"
Cohesion: 0.17
Nodes (6): _classify_operator_patch(), _find_dark_inline_blob(), _find_interior_emoji_component(), _label_ink_components(), question_has_embedded_graphic(), question_has_emoji_clusters()

### Community 10 - "ocr_guard.py"
Cohesion: 0.06
Nodes (33): build_exclusion_search_query(), classify_card_risk(), classify_non_quiz_screen(), _clean_leading_option_artifacts(), clean_ocr_edge_artifacts(), _clean_ocr_lines(), detect_card_phase(), detect_emoji_visual_puzzle() (+25 more)

### Community 11 - "TwoPhaseCardStateMachine"
Cohesion: 0.13
Nodes (4): analyze_masked_card_frame(), MaskedFrameStabilityTracker, _to_rgb_image(), TwoPhaseCardStateMachine

### Community 12 - "frame_stability.py"
Cohesion: 0.22
Nodes (5): _build_interior_masks(), grid_diff(), luma_grid_diff(), _mask_has_cells(), min_shifted_grid_diff()

### Community 13 - "JSON & Stream Recovery"
Cohesion: 0.14
Nodes (17): extract_partial_stream_answer(), _flatten_reasoning_text(), _normalize_aliases(), _normalize_alt_letter(), _normalize_idiom_variants(), _normalize_phonetic_scan(), _normalize_punchline_strength(), _normalize_punchline_type() (+9 more)

### Community 14 - "_make_fake_response"
Cohesion: 0.07
Nodes (38): _make_fake_response(), model_dump(), _make_status_error(), test_alt_reason_guaranteed_and_clean_verified_eco_single(), _side_eff(), test_anthropic_and_multi_provider_request_shaping_and_balanced_json(), _side_effect(), test_balance_calculation_and_flask_routes() (+30 more)

### Community 15 - "_compute_auto_phonetic_pun"
Cohesion: 0.29
Nodes (4): _collect_bidirectional_pun_ctx(), _compute_auto_phonetic_pun(), _log_pun_scan(), _has_unique_phonetic_corroboration()

### Community 16 - "tunnel.py"
Cohesion: 0.13
Nodes (8): main(), _pick_free_port(), resolve_profile_key(), ensure_cloudflared(), _next_retry_delay(), _read_log_tail(), run_cloudflare_tunnel(), _start_tunnel_once()

### Community 17 - "Libtesseract OCR Pool"
Cohesion: 0.08
Nodes (15): _clean_foreground_specks(), get_ocr_engine(), has_tesseract(), is_valid_ocr_crop(), OCRGuardEngine, _run_one(), _pad_white_border(), PersistentTesseract (+7 more)

### Community 18 - "SumoPodClient"
Cohesion: 0.07
Nodes (24): degrade_model_caps_on_400(), get_model_caps(), record_success(), SumoPodClient, test_active_cv_mask_gate_opt_a_anchor_no_tools_haiku_floor_and_dynamic_phase_dot(), _capture_p2w_riddle(), test_bidirectional_pun_promo_prewarm_anthropic_jpeg_presolve_typo_and_fraction_solver(), test_consistent_low_effort_across_turn1_and_turn2() (+16 more)

### Community 19 - "Flask Waitress Server App"
Cohesion: 0.09
Nodes (10): build_local_url(), format_warmup_banner(), _is_addr_in_use(), _is_wsl_env(), main(), open_browser_best_effort(), resolve_bind_port(), _sanitize_status_codes() (+2 more)

### Community 20 - "Quiz Prompt Templates"
Cohesion: 0.10
Nodes (14): _append_archetype_addenda(), build_ocr_fallback_user_prompt(), build_phonetic_scout_prompt(), build_presolve_system_prompt(), build_presolve_user_prompt(), build_text_quiz_user_prompt(), build_vision_presolve_user_prompt(), build_vision_user_prompt() (+6 more)

### Community 21 - "._solve_eco_smart"
Cohesion: 0.11
Nodes (17): get_model_spec(), _compute_dynamic_partner_grace(), _is_gemini_pro_flash(), _role_prof(), _abort_branch_b_all(), _apply_joke_caps(), _arbitrate_risky_survivor(), _drop_pending_partners() (+9 more)

### Community 22 - "solver.py"
Cohesion: 0.07
Nodes (18): _detect_math_word_risk(), detect_playful_superlative_riddle(), extract_question_number(), arithmetic_mismatch_needs_vision(), _canonical_num_token(), _distinctive_content_tokens(), _extract_norm_forms(), format_options_line() (+10 more)

### Community 23 - "test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified"
Cohesion: 0.07
Nodes (4): test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified(), _fake_popen(), test_task1234_spectator_pill_adb_daemon_lite_presolve_and_ocr_crop(), test_windows_adb_exec_bypass_broken_pipe_shutdown_and_ui_badge()

### Community 24 - "create_app"
Cohesion: 0.12
Nodes (27): tap_option(), is_night_turbo_window(), create_app(), adb_status(), adb_tap(), balance(), cancel_requests(), config_endpoint() (+19 more)

### Community 25 - "test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot"
Cohesion: 0.20
Nodes (3): salvage_early_buffer_commit(), SoftDeadlineExceeded, test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot()

### Community 26 - ".solve_card_image"
Cohesion: 0.07
Nodes (16): normalize_search_mode(), is_clean_phase1_question_text(), is_lyric_fill_in_blank(), is_option_dependent_question(), is_standalone_presolvable_riddle(), strip_card_boilerplate(), strip_spectator_banner_text(), extract_ocr_last_resort_answer() (+8 more)

### Community 27 - "compute_visual_cache_key"
Cohesion: 0.25
Nodes (4): compute_visual_cache_key(), detect_lang_profile(), detect_tts_lang(), test_visual_dhash_timer_invariance_and_ocr_classifier()

### Community 28 - "print_grand_total_scoreboard"
Cohesion: 0.29
Nodes (5): format_calibration_audit_lines(), format_cost_summary_line(), print_grand_total_scoreboard(), test_benchmark_cost_summary_handles_balances_and_none(), test_grand_total_eco_smart_columns_and_calibration_audit()

### Community 29 - "._solve_tri_ensemble"
Cohesion: 0.11
Nodes (20): _classify_punchline_mechanism(), _cancel_pending(), _consume_done(), _finalize_result(), _find_majority(), _format_votes(), _get_pun_auto(), _is_weak_joke_vote() (+12 more)

### Community 30 - "test_tier_first_math_word_phonetic_pun_override_and_escalated_grace"
Cohesion: 0.13
Nodes (5): find_bilingual_phonetic_pun_matches(), find_bilingual_phonetic_pun_scored(), normalize_english_to_id_phonetic(), _normalize_id_option_word(), test_tier_first_math_word_phonetic_pun_override_and_escalated_grace()

### Community 31 - "AdbClicker"
Cohesion: 0.07
Nodes (4): AdbClicker, get_adb_status(), get_default_adb_clicker(), _resolve_monkey_port()

### Community 32 - "config.py"
Cohesion: 0.11
Nodes (7): build_parser(), parse_cli_args(), resolve_force_ipv4(), _resolve_hard_deadline_sec(), resolve_option_settle_ms(), resolve_transition_settle_ms(), test_cli_arg_parsing_env_defaults_and_clamping()

### Community 35 - "math_solver.py"
Cohesion: 0.24
Nodes (12): _fmt_num(), _match_value_to_options(), MathVerificationResult, _parse_id_number(), _solve_fencepost(), _solve_geometry(), _solve_linear_mixture(), solve_math_word_deterministically() (+4 more)

### Community 36 - "run_probe_cheap_smart"
Cohesion: 0.21
Nodes (7): _estimate_card_cost(), fetch_live_model_ids(), load_cheap_smart_cards(), main(), resolve_live_model_id(), run_probe_cheap_smart(), resolve_live_card_path()

### Community 37 - "_wrap_text_px"
Cohesion: 0.22
Nodes (4): _draw_padlock_icon(), _load_font(), _resolve_sans_font_path(), _wrap_text_px()

### Community 39 - "solve_cipher_deterministically"
Cohesion: 0.08
Nodes (12): atbash_transform(), caesar_transform(), CipherResult, decode_a1z26(), decode_morse(), deduce_pair_rule(), extract_acrostic(), _match_decoded_to_options() (+4 more)

### Community 40 - "parse_user_info_balance"
Cohesion: 0.33
Nodes (3): _extract_numeric_field(), parse_user_info_balance(), _ping()

### Community 41 - "sumopod_client.py"
Cohesion: 0.09
Nodes (16): is_default_thinking_model(), model_supports_thinking(), model_supports_vision(), _as_dict(), _default_caps_for_model(), extract_completion_parts(), _get_field(), get_model_state_snapshot() (+8 more)

### Community 43 - "QuizSolver"
Cohesion: 0.05
Nodes (47): QuizSolver, reset_model_caps(), _make_dummy_jpeg_bytes(), test_cipher_solver_emoji_lyric_translation_joke_pop_culture_and_opt_dep(), test_concurrent_phase1_atomic_dedup_and_top_chrome_mask(), test_dynamic_card_snapping_hm_scoping_and_antistall_watchdogs(), test_eco_smart_zero_overhead_and_adaptive_escalate(), test_emergency_rescue_promotes_high_logic_over_low_guess_survivor() (+39 more)

### Community 44 - "Graphify Agent Instructions"
Cohesion: 0.33
Nodes (7): graphify-out/graph.json, graphify-out/GRAPH_REPORT.md, graphify, graphify CLI Commands, graphify-out/ Knowledge Graph, Subagent Graph-First Rule, graphify-out/wiki/index.md

### Community 45 - "Async Python Skill Patterns"
Cohesion: 0.33
Nodes (6): AsyncDatabaseConnection, Async Python Patterns Details, WebSocketServer, Coroutines and Tasks, Async Python Patterns Skill, asyncio Event Loop

### Community 46 - "scan_phonetic_puns"
Cohesion: 0.22
Nodes (7): _extract_content_tokens(), generate_reverse_phonetic_forms(), _iter_option_parts(), normalize_en_to_id_phonetic(), _phonetic_similarity(), scan_phonetic_puns(), _weighted_edit_distance()

### Community 47 - "PreSolveResult"
Cohesion: 0.10
Nodes (11): calibrate_confidence(), _has_concrete_work_title(), match_presolve_to_options(), MatchResult, _PreSolveCacheEntry, PreSolveResult, _failed(), test_block2_bicubic_upscale_and_token_overlap_presolve_match() (+3 more)

### Community 48 - "Python Architecture & Anti-Patterns"
Cohesion: 0.40
Nodes (5): Python Anti-Patterns Review Checklist, Python Anti-Patterns Checklist Skill, Python Design Patterns Details, Python Design Patterns Skill, KISS, SRP, Composition Over Inheritance

### Community 49 - "Shopee Quiz Profiles & Calibration"
Cohesion: 0.40
Nodes (5): eco_smart Quiz Profile, Epistemic Confidence Calibration, Kuis Shopee 12.12 Project, pay_to_win Quiz Profile, Python Package Dependencies

### Community 50 - "salvage_stream_buffer_vote"
Cohesion: 0.32
Nodes (4): _extract_balanced_json_object(), parse_wordplay_seeds_response(), salvage_stream_buffer_vote(), _strip_markdown_fences()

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

### Community 77 - ".warmup_pool"
Cohesion: 0.18
Nodes (3): _loop(), test_client_keepalive_heartbeat_and_pool(), test_warmup_pool_handles_read_timeout_and_partial_failures()

## Knowledge Gaps
- **44 isolated node(s):** `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks`, `asyncio Event Loop`, `Python Anti-Patterns Review Checklist` (+39 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 693 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **23 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `QuizSolver` connect `QuizSolver` to `benchmark.py`, `Synthetic UI Test Suite`, `test_riddle_pun_vs_state_scratchpad_determinism_and_stability`, `._presolve_eco_smart`, `Web Search & Snippets`, `_make_fake_response`, `tunnel.py`, `SumoPodClient`, `Flask Waitress Server App`, `._solve_eco_smart`, `solver.py`, `test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified`, `create_app`, `test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot`, `.solve_card_image`, `._solve_tri_ensemble`, `test_tier_first_math_word_phonetic_pun_override_and_escalated_grace`, `Pay-to-Win Arbiter Tests`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `solve_cipher_deterministically`, `CallProgress`, `PreSolveResult`, `_InFlightHandle`, `test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle`, `clear_question_block_ocr_cache`, `test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release`, `.pre_solve_cache_lock`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`?**
  _High betweenness centrality (0.109) - this node is a cross-community bridge._
- **Are the 89 inferred relationships involving `QuizSolver` (e.g. with `main()` and `main()`) actually correct?**
  _`QuizSolver` has 89 INFERRED edges - model-reasoned connections that need verification._
- **What connects `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks` to the rest of the system?**
  _44 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `benchmark.py` be split into smaller, more focused modules?**
  _Cohesion score 0.07540983606557378 - nodes in this community are weakly interconnected._
- **Why does `SumoPodClient` connect `SumoPodClient` to `benchmark.py`, `Synthetic UI Test Suite`, `test_riddle_pun_vs_state_scratchpad_determinism_and_stability`, `_make_fake_response`, `tunnel.py`, `Flask Waitress Server App`, `solver.py`, `test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified`, `create_app`, `test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot`, `.solve_card_image`, `test_tier_first_math_word_phonetic_pun_override_and_escalated_grace`, `build_sumopod_http_transport`, `Pay-to-Win Arbiter Tests`, `run_probe_cheap_smart`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `solve_cipher_deterministically`, `parse_user_info_balance`, `sumopod_client.py`, `CallProgress`, `QuizSolver`, `test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle`, `test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`, `.warmup_pool`?**
  _High betweenness centrality (0.096) - this node is a cross-community bridge._
- **Are the 100 inferred relationships involving `SumoPodClient` (e.g. with `run_probe_cheap_smart()` and `main()`) actually correct?**
  _`SumoPodClient` has 100 INFERRED edges - model-reasoned connections that need verification._
- **Should `Frontend UI & Frame Pipeline` be split into smaller, more focused modules?**
  _Cohesion score 0.05246913580246913 - nodes in this community are weakly interconnected._