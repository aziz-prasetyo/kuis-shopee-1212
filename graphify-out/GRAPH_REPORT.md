# Graph Report - kuis-shopee-1212  (2026-12-09)

## Corpus Check
- 28 files · ~185,900 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 3, .example 1, .ipynb 1)

## Summary
- 1496 nodes · 3986 edges · 77 communities (58 shown, 19 thin omitted)
- Extraction: 83% EXTRACTED · 17% INFERRED · 0% AMBIGUOUS · INFERRED: 669 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `ba15b9c8`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- benchmark.py
- Frontend UI & Frame Pipeline
- solve_cipher_deterministically
- screen_layout.py
- Synthetic UI Test Suite
- QuizSolver
- reset_model_caps
- Any
- Web Search & Snippets
- Search & Answer Guards
- re
- Frame Stability & Masking
- Model Capability Registry
- JSON & Stream Recovery
- Fake Response Test Helpers
- is_model_in_cooldown
- create_app
- Libtesseract OCR Pool
- CallProgress
- Flask Waitress Server App
- Quiz Prompt Templates
- Model Routing & Partner Grace
- Option Alignment Matcher
- run_local.py
- numpy
- ocr_guard.py
- test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap
- math_solver.py
- scan_phonetic_puns
- ._solve_tri_ensemble
- Config Profile Resolution
- classify_card_risk
- config.py
- test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot
- Pay-to-Win Arbiter Tests
- SSE Quiz Event Bus
- analyze_masked_card_frame
- resolve_transition_settle_ms
- Cheap-Smart Model Probe
- ._presolve_tri_ensemble
- test_riddle_pun_vs_state_scratchpad_determinism_and_stability
- solver.py
- ._presolve_eco_smart
- reset_model_caps
- Graphify Agent Instructions
- Async Python Skill Patterns
- Eco-Smart Hedge Routing Tests
- Tri-Ensemble Cancel Tests
- Python Architecture & Anti-Patterns
- Shopee Quiz Profiles & Calibration
- frame_stability.py
- server.py
- Wikimedia HTTP Test Doubles
- Python Resource Cleanup Patterns
- Pytest AAA Patterns
- classify_ocr_text
- Python Type Safety Protocols
- Tailwind Design System Docs
- Frontend Design Skill
- Python Configuration Settings
- Python Error Handling Patterns
- Python Performance Optimization
- extract_presearch_queries
- OCR Badge Shift Guard
- Python Project Structure Docs
- Flask Python Skill
- Python Code Style Standards
- Smart OCR Skill
- Quiz Assistant Package Root
- test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge
- detect_active_phone_viewport
- .complete_presolve
- .warmup_pool
- test_phase2_single_flight_dedup_coalesces_concurrent_calls
- test_multi_session_manifest_loading_and_grand_total_scoreboard

## God Nodes (most connected - your core abstractions)
1. `QuizSolver` - 133 edges
2. `SumoPodClient` - 126 edges
3. `reset_model_caps()` - 72 edges
4. `_make_dummy_jpeg_bytes()` - 66 edges
5. `create_app()` - 54 edges
6. `extract_structured_card_ocr()` - 46 edges
7. `_make_fake_response()` - 42 edges
8. `get_model_caps()` - 38 edges
9. `CallProgress` - 34 edges
10. `render_synthetic_shopee_screen()` - 34 edges

## Surprising Connections (you probably didn't know these)
- `_as_dict()` --indirect_call--> `model_dump()`  [INFERRED]
  src/quiz_assistant/sumopod_client.py → tests/test_core.py
- `test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot()` --uses--> `AdbClicker`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/adb_clicker.py
- `test_fast_adb_monkey_reason_first_acrostic_practice_cv_and_stacked_ui()` --uses--> `AdbClicker`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/adb_clicker.py
- `test_overhaul_pun_math_rescue_morse_and_1stage_settle()` --calls--> `decode_morse()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/cipher_solver.py
- `test_cipher_solver_emoji_lyric_translation_joke_pop_culture_and_opt_dep()` --calls--> `solve_cipher_deterministically()`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/cipher_solver.py

## Import Cycles
- None detected.

## Communities (77 total, 19 thin omitted)

### Community 0 - "benchmark.py"
Cohesion: 0.05
Nodes (39): build_standalone_notebook(), main(), compute_stability_report(), crop_and_encode(), default_benchmark_dir(), detect_white_card_bounds_py(), discover_live_sessions(), _draw_padlock_icon() (+31 more)

### Community 1 - "Frontend UI & Frame Pipeline"
Cohesion: 0.05
Nodes (71): analyzeCardFrame(), Main High-Contrast Answer Hero Card, appendTerminalLog(), applyOverlayBox(), Frontend Session & Card State Machine, connectEventStream() SSE Client, detectActivePhoneViewport(), detectWhiteCardBounds() (+63 more)

### Community 2 - "solve_cipher_deterministically"
Cohesion: 0.07
Nodes (12): atbash_transform(), caesar_transform(), CipherResult, decode_a1z26(), decode_morse(), deduce_pair_rule(), extract_acrostic(), _match_decoded_to_options() (+4 more)

### Community 3 - "screen_layout.py"
Cohesion: 0.14
Nodes (15): LayoutCalibration, classify_visual_screen_state(), count_visual_option_rows(), crop_to_active_phone_viewport(), detect_post_quiz_summary_visual(), detect_practice_background(), detect_spectator_lock_pill(), detect_white_card_bbox() (+7 more)

### Community 4 - "Synthetic UI Test Suite"
Cohesion: 0.04
Nodes (37): render_synthetic_shopee_screen(), compute_calibrated_confidence(), _build_synthetic_1080x2400_fixture(), _make_blurry_four_pill_card(), _render_answer_reveal_screen(), _render_question_only_screen(), test_answer_reveal_card_and_waiting_next_question_lifecycle(), test_black_bar_auto_trim_pillarbox_letterbox_and_ui_hook() (+29 more)

### Community 5 - "QuizSolver"
Cohesion: 0.07
Nodes (21): QuizSolver, _make_dummy_jpeg_bytes(), test_balance_calculation_and_flask_routes(), test_cipher_solver_emoji_lyric_translation_joke_pop_culture_and_opt_dep(), test_eco_smart_zero_overhead_and_adaptive_escalate(), test_emergency_rescue_promotes_high_logic_over_low_guess_survivor(), test_footer_alignment_universal_stall_breaker_text_fallback_stopwords_and_autolock(), test_joke_arbitration_blocks_low_guess_plus_fast_backup_over_g35() (+13 more)

### Community 6 - "reset_model_caps"
Cohesion: 0.08
Nodes (31): get_model_caps(), SumoPodClient, test_active_cv_mask_gate_opt_a_anchor_no_tools_haiku_floor_and_dynamic_phase_dot(), _capture_p2w_riddle(), test_bidirectional_pun_promo_prewarm_anthropic_jpeg_presolve_typo_and_fraction_solver(), test_cli_warmup_banner_no_leakage_and_local_url_auth(), test_client_keepalive_heartbeat_and_pool(), test_consistent_low_effort_across_turn1_and_turn2() (+23 more)

### Community 7 - "Any"
Cohesion: 0.13
Nodes (10): _classify_punchline_mechanism(), _collect_bidirectional_pun_ctx(), _compute_auto_phonetic_pun(), _extract_positive_phonetic_hits(), _log_pun_scan(), _maybe_apply_phonetic_pun_override(), _merge_epistemic_fields(), _phonetic_scan_matches_letter() (+2 more)

### Community 8 - "Web Search & Snippets"
Cohesion: 0.07
Nodes (20): _run_bg(), _clean_text(), filter_relevant_results(), format_compact_snippets(), _is_lyrics_or_music_query(), is_source_ssl_disabled(), _is_ssl_error(), _is_word_or_idiom_query() (+12 more)

### Community 9 - "Search & Answer Guards"
Cohesion: 0.08
Nodes (12): normalize_search_mode(), is_lyric_fill_in_blank(), is_option_dependent_question(), is_standalone_presolvable_riddle(), strip_spectator_banner_text(), calibrate_confidence(), normalize_question_for_match(), normalize_question_key() (+4 more)

### Community 10 - "re"
Cohesion: 0.09
Nodes (25): classify_non_quiz_screen(), _clean_leading_option_artifacts(), _clean_ocr_lines(), detect_card_phase(), _detect_leading_option_badge(), extract_high_contrast_text(), extract_ocr_question_and_options(), extract_structured_card_ocr() (+17 more)

### Community 12 - "Model Capability Registry"
Cohesion: 0.12
Nodes (8): model_supports_vision(), _default_caps_for_model(), get_model_state_snapshot(), ModelCapabilities, ModelRuntimeState, record_call_start(), record_failover(), record_hedge()

### Community 13 - "JSON & Stream Recovery"
Cohesion: 0.11
Nodes (24): _extract_balanced_json_object(), extract_partial_stream_answer(), _flatten_reasoning_text(), _normalize_aliases(), _normalize_alt_letter(), _normalize_idiom_variants(), _normalize_phonetic_scan(), _normalize_punchline_strength() (+16 more)

### Community 14 - "Fake Response Test Helpers"
Cohesion: 0.11
Nodes (31): _make_fake_response(), model_dump(), _make_status_error(), test_alt_reason_guaranteed_and_clean_verified_eco_single(), _side_eff(), test_anthropic_and_multi_provider_request_shaping_and_balanced_json(), _side_effect(), test_eco_smart_circuit_breaker_and_cooldown_fallback() (+23 more)

### Community 15 - "is_model_in_cooldown"
Cohesion: 0.16
Nodes (6): _PreSolveCacheEntry, _usable(), _usable(), _maybe_launch_fast_backup(), _p2w_healthy(), is_model_in_cooldown()

### Community 16 - "create_app"
Cohesion: 0.05
Nodes (31): AdbClicker, get_adb_status(), get_default_adb_clicker(), _resolve_monkey_port(), tap_option(), is_night_turbo_window(), create_app(), adb_status() (+23 more)

### Community 17 - "Libtesseract OCR Pool"
Cohesion: 0.11
Nodes (9): _clean_foreground_specks(), OCRGuardEngine, _run_one(), _pad_white_border(), PersistentTesseract, _safe_ocr_crop(), test_safe_ocr_crop_eliminates_tiny_and_border_hairline_strips(), _spy_batch() (+1 more)

### Community 18 - "CallProgress"
Cohesion: 0.09
Nodes (7): _InFlightHandle, _as_dict(), CallProgress, extract_completion_parts(), _get_field(), _normalize_tool_calls(), test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle()

### Community 19 - "Flask Waitress Server App"
Cohesion: 0.12
Nodes (8): build_local_url(), format_warmup_banner(), _is_addr_in_use(), _is_wsl_env(), main(), open_browser_best_effort(), resolve_bind_port(), _sanitize_status_codes()

### Community 20 - "Quiz Prompt Templates"
Cohesion: 0.12
Nodes (12): _append_archetype_addenda(), build_ocr_fallback_user_prompt(), build_phonetic_scout_prompt(), build_presolve_system_prompt(), build_presolve_user_prompt(), build_text_quiz_user_prompt(), build_vision_user_prompt(), build_wordplay_seeds_user_prompt() (+4 more)

### Community 21 - "Model Routing & Partner Grace"
Cohesion: 0.10
Nodes (17): get_model_spec(), _compute_dynamic_partner_grace(), _role_prof(), _arbitrate_risky_survivor(), _branch_b_diag(), _drop_pending_partners(), _format_two_votes(), _handle_risky_done() (+9 more)

### Community 22 - "Option Alignment Matcher"
Cohesion: 0.11
Nodes (14): _canonical_num_token(), _distinctive_content_tokens(), _extract_norm_forms(), match_presolve_to_options(), MatchResult, _parse_spelled_number(), PreSolveResult, _qty_compatible() (+6 more)

### Community 23 - "run_local.py"
Cohesion: 0.20
Nodes (4): main(), main(), _pick_free_port(), load_api_key()

### Community 24 - "numpy"
Cohesion: 0.16
Nodes (9): detect_option_boxes(), detect_question_box(), _measure_patch_dark_p5(), _project_option_slots_from_highlight(), _select_four_consistent_boxes(), test_bottom_anchored_option_boxes_stable_during_selection(), test_mask_timer_bottom_strictly_above_question_first_ink(), test_options_top_bounds_active_spectator_and_mask_penonton_clearance() (+1 more)

### Community 25 - "ocr_guard.py"
Cohesion: 0.06
Nodes (24): _cache_blok_soal_ocr(), clear_blok_soal_ocr_cache(), compute_visual_cache_key(), detect_embedded_graphic(), encode_vision_card(), enhance_card_for_vision(), ensure_vit_resolution(), extract_question_number() (+16 more)

### Community 26 - "test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap"
Cohesion: 0.09
Nodes (7): build_system_prompt(), test_latency_sla_early_salvage_ocr_reuse_and_fast_frontend(), test_proactive_presearch_and_1_turn_vision(), _vision_once(), test_reason_first_schema_and_partial_extraction(), test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap(), test_tier_first_math_word_phonetic_pun_override_and_escalated_grace()

### Community 27 - "math_solver.py"
Cohesion: 0.24
Nodes (12): _fmt_num(), _match_value_to_options(), MathVerificationResult, _parse_id_number(), _solve_fencepost(), _solve_geometry(), _solve_linear_mixture(), solve_math_word_deterministically() (+4 more)

### Community 28 - "scan_phonetic_puns"
Cohesion: 0.20
Nodes (8): _extract_content_tokens(), generate_reverse_phonetic_forms(), _iter_option_parts(), normalize_en_to_id_phonetic(), _phonetic_similarity(), scan_phonetic_puns(), _weighted_edit_distance(), _has_unique_phonetic_corroboration()

### Community 29 - "._solve_tri_ensemble"
Cohesion: 0.20
Nodes (14): _cancel_pending(), _finalize_result(), _find_majority(), _format_votes(), _get_pun_auto(), _is_weak_joke_vote(), _launch_slot(), _maybe_launch_arbiter() (+6 more)

### Community 30 - "Config Profile Resolution"
Cohesion: 0.17
Nodes (5): ensure_cloudflared(), _next_retry_delay(), _read_log_tail(), run_cloudflare_tunnel(), _start_tunnel_once()

### Community 31 - "classify_card_risk"
Cohesion: 0.11
Nodes (10): classify_card_risk(), detect_emoji_visual_puzzle(), _detect_math_word_risk(), detect_riddle_joke(), extract_ocr_options(), is_joke_riddle(), render_card_zones_overlay(), StructuredCardOCR (+2 more)

### Community 32 - "config.py"
Cohesion: 0.13
Nodes (6): is_default_thinking_model(), model_supports_thinking(), resolve_force_ipv4(), _resolve_hard_deadline_sec(), resolve_option_settle_ms(), resolve_transition_settle_ms()

### Community 33 - "test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot"
Cohesion: 0.13
Nodes (3): build_sumopod_http_transport(), SoftDeadlineExceeded, test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot()

### Community 36 - "analyze_masked_card_frame"
Cohesion: 0.23
Nodes (3): analyze_masked_card_frame(), MaskedFrameStabilityTracker, _to_rgb_image()

### Community 37 - "resolve_transition_settle_ms"
Cohesion: 0.22
Nodes (4): build_parser(), parse_cli_args(), resolve_profile_key(), test_cli_arg_parsing_env_defaults_and_clamping()

### Community 38 - "Cheap-Smart Model Probe"
Cohesion: 0.23
Nodes (6): _estimate_card_cost(), fetch_live_model_ids(), load_cheap_smart_cards(), main(), resolve_live_model_id(), run_probe_cheap_smart()

### Community 39 - "._presolve_tri_ensemble"
Cohesion: 0.18
Nodes (6): _is_gemini_pro_flash(), _presolve_answers_equivalent(), _finalize(), _find_agreement(), _stop_pending(), _apply_joke_caps()

### Community 40 - "test_riddle_pun_vs_state_scratchpad_determinism_and_stability"
Cohesion: 0.18
Nodes (5): build_riddle_lateral_system_prompt(), test_night_turbo_manual_toggle_vision_exclusion_and_fallback_warning(), test_riddle_pun_vs_state_scratchpad_determinism_and_stability(), test_wordplay_seed_prewarm_and_compact_joke_caps(), _mock_quiz()

### Community 41 - "solver.py"
Cohesion: 0.08
Nodes (10): find_bilingual_phonetic_pun_matches(), find_bilingual_phonetic_pun_scored(), normalize_english_to_id_phonetic(), _normalize_id_option_word(), extract_ocr_last_resort_answer(), format_options_line(), _has_concrete_work_title(), _resolve_backup_fields() (+2 more)

### Community 42 - "._presolve_eco_smart"
Cohesion: 0.22
Nodes (3): _eco_verifier_for_risk(), _preferred_gemini_flash(), _format_two()

### Community 43 - "reset_model_caps"
Cohesion: 0.07
Nodes (14): reset_model_caps(), test_concurrent_phase1_atomic_dedup_and_top_chrome_mask(), test_eco_smart_zero_err_ocr_fallback_when_all_models_fail(), test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release(), test_fuzzy_presolve_matching_and_concurrent_phase1_dedup(), _slow_presolve(), test_joke_safety_hedge_at_4s_rescue_and_authority_preference(), test_niche_local_trivia_inapp_and_luna_uncertain_g35_escalate() (+6 more)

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

### Community 50 - "frame_stability.py"
Cohesion: 0.22
Nodes (5): _build_interior_masks(), grid_diff(), luma_grid_diff(), _mask_has_cells(), min_shifted_grid_diff()

### Community 53 - "Python Resource Cleanup Patterns"
Cohesion: 0.50
Nodes (4): Python Resource Management Details, ExitStack and AsyncExitStack, Context Managers (__enter__/__exit__), Python Resource Management Skill

### Community 54 - "Pytest AAA Patterns"
Cohesion: 0.67
Nodes (4): Python Testing Advanced Patterns, Python Testing Patterns Details, Arrange-Act-Assert (AAA) Pattern, Python Testing Patterns Skill

### Community 55 - "classify_ocr_text"
Cohesion: 0.29
Nodes (4): classify_ocr_text(), detect_lang_profile(), detect_tts_lang(), test_visual_dhash_timer_invariance_and_ocr_classifier()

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

### Community 63 - "extract_presearch_queries"
Cohesion: 0.38
Nodes (4): extract_presearch_queries(), extract_quoted_spans(), should_presearch(), test_multiline_ocr_quote_extraction()

### Community 75 - ".complete_presolve"
Cohesion: 0.18
Nodes (4): build_wordplay_seeds_system_prompt(), degrade_model_caps_on_400(), extract_status_code(), record_success()

### Community 77 - ".warmup_pool"
Cohesion: 0.13
Nodes (5): _extract_numeric_field(), parse_user_info_balance(), _loop(), _ping(), test_warmup_pool_handles_read_timeout_and_partial_failures()

## Knowledge Gaps
- **44 isolated node(s):** `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks`, `asyncio Event Loop`, `Python Anti-Patterns Review Checklist` (+39 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 619 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **19 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `QuizSolver` connect `QuizSolver` to `benchmark.py`, `solve_cipher_deterministically`, `Synthetic UI Test Suite`, `reset_model_caps`, `Any`, `Web Search & Snippets`, `Search & Answer Guards`, `re`, `Fake Response Test Helpers`, `is_model_in_cooldown`, `create_app`, `CallProgress`, `Flask Waitress Server App`, `Model Routing & Partner Grace`, `run_local.py`, `ocr_guard.py`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `._solve_tri_ensemble`, `test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot`, `Pay-to-Win Arbiter Tests`, `._presolve_tri_ensemble`, `test_riddle_pun_vs_state_scratchpad_determinism_and_stability`, `solver.py`, `._presolve_eco_smart`, `reset_model_caps`, `Eco-Smart Hedge Routing Tests`, `Tri-Ensemble Cancel Tests`, `server.py`, `PreSolve Cache Lock Helper`, `test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`?**
  _High betweenness centrality (0.094) - this node is a cross-community bridge._
- **Are the 84 inferred relationships involving `QuizSolver` (e.g. with `main()` and `main()`) actually correct?**
  _`QuizSolver` has 84 INFERRED edges - model-reasoned connections that need verification._
- **What connects `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks` to the rest of the system?**
  _44 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `benchmark.py` be split into smaller, more focused modules?**
  _Cohesion score 0.050200803212851405 - nodes in this community are weakly interconnected._
- **Why does `SumoPodClient` connect `reset_model_caps` to `solve_cipher_deterministically`, `Synthetic UI Test Suite`, `QuizSolver`, `Search & Answer Guards`, `re`, `JSON & Stream Recovery`, `Fake Response Test Helpers`, `create_app`, `CallProgress`, `Flask Waitress Server App`, `run_local.py`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot`, `Pay-to-Win Arbiter Tests`, `Cheap-Smart Model Probe`, `test_riddle_pun_vs_state_scratchpad_determinism_and_stability`, `solver.py`, `reset_model_caps`, `Eco-Smart Hedge Routing Tests`, `Tri-Ensemble Cancel Tests`, `server.py`, `test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge`, `.complete_presolve`, `.warmup_pool`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`?**
  _High betweenness centrality (0.075) - this node is a cross-community bridge._
- **Are the 95 inferred relationships involving `SumoPodClient` (e.g. with `run_probe_cheap_smart()` and `main()`) actually correct?**
  _`SumoPodClient` has 95 INFERRED edges - model-reasoned connections that need verification._
- **Should `Frontend UI & Frame Pipeline` be split into smaller, more focused modules?**
  _Cohesion score 0.05246913580246913 - nodes in this community are weakly interconnected._