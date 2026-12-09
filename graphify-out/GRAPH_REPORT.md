# Graph Report - kuis-shopee-1212  (2026-12-09)

## Corpus Check
- 27 files · ~172,939 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 3, .example 1, .ipynb 1)

## Summary
- 1350 nodes · 3578 edges · 87 communities (57 shown, 30 thin omitted)
- Extraction: 83% EXTRACTED · 17% INFERRED · 0% AMBIGUOUS · INFERRED: 600 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `684725bb`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap
- web_search.py
- frame_stability.py
- test_tier_first_math_word_phonetic_pun_override_and_escalated_grace
- re
- Any
- Image
- test_core.py
- evaluateQuestionLock
- .close
- sumopod_client.py
- run_probe_cheap_smart
- solve_cipher_deterministically
- math_solver.py
- Any
- _make_fake_response
- cli.py
- prompts.py
- ._presolve_eco_smart
- build_sumopod_http_transport
- get_profile
- test_riddle_pun_vs_state_scratchpad_determinism_and_stability
- CallProgress
- ._solve_eco_smart
- benchmark.py
- main
- ._solve_tri_ensemble
- test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration
- crop_and_encode
- create_app
- get_model_spec
- tunnel.py
- scan_phonetic_puns
- _classify_punchline_mechanism
- config.py
- _resolve_authority
- server.py
- salvage_stream_buffer_vote
- numpy
- json
- test_phase2_single_flight_dedup_coalesces_concurrent_calls
- QuizEventBus
- PreSolveResult
- SumoPodClient
- parse_cli_args
- Async Python Patterns Details
- _extract_norm_forms
- test_eco_smart_solo_hedge_verify_and_risky_dual_routing
- QuizSolver
- extract_structured_card_ocr
- Python Design Patterns Skill
- Kuis Shopee 12.12 Project
- .pre_solve_question
- test_tier_first_math_word_phonetic_pun_override_and_escalated_grace
- solver.py
- test_wikimedia_html_stripping_and_user_agent
- Python Resource Management Details
- Python Testing Patterns Skill
- .solve_card_image
- Python Type Safety Skill
- Tailwind Design System Details
- Frontend Design Skill
- Python Configuration Management Skill
- Python Error Handling Details
- Python Performance Optimization Details
- build_system_prompt
- test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap
- build_presolve_user_prompt
- Explicit Public APIs with __all__
- Flask Application Factory & Blueprints
- Python Code Style & Documentation Skill
- Smart OCR Skill (PaddleOCR)
- test_explicit_badge_no_shift_upward_retry_and_duplicate_option_gate
- quiz-assistant
- initAudio
- resetMainAnswerCardToNeutral
- setAppMode
- syncManualSliders
- syncSettingsSummaryPills
- syncSpectatorControlUI
- updateQuestionCounterBadge
- test_multi_session_manifest_loading_and_grand_total_scoreboard
- build_phonetic_scout_prompt
- build_wordplay_seeds_system_prompt
- .warmup_pool
- test_tri_ensemble_early_lock_2_of_3_cancels_third

## God Nodes (most connected - your core abstractions)
1. `QuizSolver` - 129 edges
2. `SumoPodClient` - 120 edges
3. `reset_model_caps()` - 70 edges
4. `_make_dummy_jpeg_bytes()` - 65 edges
5. `extract_structured_card_ocr()` - 44 edges
6. `create_app()` - 44 edges
7. `_make_fake_response()` - 42 edges
8. `get_model_caps()` - 37 edges
9. `render_synthetic_shopee_screen()` - 33 edges
10. `CallProgress` - 32 edges

## Surprising Connections (you probably didn't know these)
- `_as_dict()` --indirect_call--> `model_dump()`  [INFERRED]
  src/quiz_assistant/sumopod_client.py → tests/test_core.py
- `test_persistent_tesseract_close_is_idempotent()` --uses--> `PersistentTesseract`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py
- `test_question_has_embedded_graphic_and_text_first_auto_vision_fallback()` --uses--> `StructuredCardOCR`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py
- `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap()` --uses--> `StructuredCardOCR`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py
- `test_tier_first_math_word_phonetic_pun_override_and_escalated_grace()` --uses--> `StructuredCardOCR`  [INFERRED]
  tests/test_core.py → src/quiz_assistant/ocr_guard.py

## Import Cycles
- None detected.

## Communities (87 total, 30 thin omitted)

### Community 0 - "test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap"
Cohesion: 0.20
Nodes (7): format_calibration_audit_lines(), format_cost_summary_line(), print_benchmark_table(), print_grand_total_scoreboard(), test_benchmark_cost_summary_handles_balances_and_none(), test_benchmark_summary_reports_hedge_counts(), test_grand_total_eco_smart_columns_and_calibration_audit()

### Community 1 - "web_search.py"
Cohesion: 0.08
Nodes (20): _run_bg(), _clean_text(), filter_relevant_results(), format_compact_snippets(), _is_lyrics_or_music_query(), is_source_ssl_disabled(), _is_ssl_error(), _is_word_or_idiom_query() (+12 more)

### Community 2 - "frame_stability.py"
Cohesion: 0.08
Nodes (11): resolve_transition_settle_ms(), analyze_masked_card_frame(), _build_interior_masks(), grid_diff(), luma_grid_diff(), _mask_has_cells(), MaskedFrameStabilityTracker, min_shifted_grid_diff() (+3 more)

### Community 3 - "test_tier_first_math_word_phonetic_pun_override_and_escalated_grace"
Cohesion: 0.21
Nodes (4): find_bilingual_phonetic_pun_matches(), find_bilingual_phonetic_pun_scored(), normalize_english_to_id_phonetic(), _normalize_id_option_word()

### Community 4 - "re"
Cohesion: 0.07
Nodes (28): classify_card_risk(), classify_non_quiz_screen(), _clean_leading_option_artifacts(), detect_card_phase(), detect_emoji_visual_puzzle(), detect_riddle_joke(), extract_ocr_options(), extract_ocr_question_and_options() (+20 more)

### Community 5 - "Any"
Cohesion: 0.14
Nodes (17): extract_partial_stream_answer(), _flatten_reasoning_text(), _normalize_aliases(), _normalize_alt_letter(), _normalize_idiom_variants(), _normalize_phonetic_scan(), _normalize_punchline_strength(), _normalize_punchline_type() (+9 more)

### Community 6 - "Image"
Cohesion: 0.09
Nodes (13): _clean_foreground_specks(), get_ocr_engine(), OCRGuardEngine, _run_one(), _pad_white_border(), PersistentTesseract, _prepare_spectator_ocr_gray(), _safe_ocr_crop() (+5 more)

### Community 7 - "test_core.py"
Cohesion: 0.04
Nodes (32): render_synthetic_shopee_screen(), _build_synthetic_1080x2400_fixture(), _make_blurry_four_pill_card(), _render_answer_reveal_screen(), _render_question_only_screen(), test_answer_reveal_card_and_waiting_next_question_lifecycle(), test_black_bar_auto_trim_pillarbox_letterbox_and_ui_hook(), test_blue_selection_vs_answer_key_reveal_and_pill_stillness() (+24 more)

### Community 8 - "evaluateQuestionLock"
Cohesion: 0.07
Nodes (34): analyzeCardFrame, applyOverlayBox, detectActivePhoneViewport, detectWhiteCardBounds, _drawZoneBox, enterWaitingNextQuestion, evaluateOptionsRevealLock, evaluateQuestionLock (+26 more)

### Community 9 - ".close"
Cohesion: 0.04
Nodes (41): compute_calibrated_confidence(), reset_model_caps(), _make_dummy_jpeg_bytes(), test_cipher_solver_emoji_lyric_translation_joke_pop_culture_and_opt_dep(), test_cli_warmup_banner_no_leakage_and_local_url_auth(), test_confidence_calibration(), test_dynamic_card_snapping_hm_scoping_and_antistall_watchdogs(), test_eco_smart_zero_overhead_and_adaptive_escalate() (+33 more)

### Community 10 - "sumopod_client.py"
Cohesion: 0.10
Nodes (15): model_supports_thinking(), model_supports_vision(), _as_dict(), _default_caps_for_model(), extract_completion_parts(), _get_field(), get_model_state_snapshot(), ModelCapabilities (+7 more)

### Community 11 - "run_probe_cheap_smart"
Cohesion: 0.20
Nodes (7): _estimate_card_cost(), fetch_live_model_ids(), load_cheap_smart_cards(), main(), resolve_live_model_id(), run_probe_cheap_smart(), resolve_live_card_path()

### Community 12 - "solve_cipher_deterministically"
Cohesion: 0.08
Nodes (18): atbash_transform(), caesar_transform(), CipherResult, decode_a1z26(), decode_morse(), deduce_pair_rule(), extract_acrostic(), _match_decoded_to_options() (+10 more)

### Community 13 - "math_solver.py"
Cohesion: 0.24
Nodes (12): _fmt_num(), _match_value_to_options(), MathVerificationResult, _parse_id_number(), _solve_fencepost(), _solve_geometry(), _solve_linear_mixture(), solve_math_word_deterministically() (+4 more)

### Community 15 - "_make_fake_response"
Cohesion: 0.09
Nodes (36): _make_fake_response(), model_dump(), _make_status_error(), test_alt_reason_guaranteed_and_clean_verified_eco_single(), _side_eff(), test_anthropic_and_multi_provider_request_shaping_and_balanced_json(), _side_effect(), test_balance_calculation_and_flask_routes() (+28 more)

### Community 16 - "cli.py"
Cohesion: 0.10
Nodes (9): build_local_url(), format_warmup_banner(), _is_addr_in_use(), _is_wsl_env(), main(), open_browser_best_effort(), resolve_bind_port(), _sanitize_status_codes() (+1 more)

### Community 17 - "prompts.py"
Cohesion: 0.19
Nodes (7): _append_archetype_addenda(), build_ocr_fallback_user_prompt(), build_text_quiz_user_prompt(), build_vision_user_prompt(), build_wordplay_seeds_user_prompt(), format_wordplay_seeds_line(), _normalize_riddle_mode()

### Community 18 - "._presolve_eco_smart"
Cohesion: 0.10
Nodes (7): calibrate_confidence(), _eco_verifier_for_risk(), _preferred_gemini_flash(), _PreSolveCacheEntry, _usable(), _riddle_kind(), is_model_in_cooldown()

### Community 20 - "get_profile"
Cohesion: 0.17
Nodes (14): default_benchmark_dir(), discover_live_sessions(), _evaluate_items(), has_live_benchmark_data(), _list_session_images(), resolve_session_dir(), run_dual_benchmark(), run_live_session() (+6 more)

### Community 21 - "test_riddle_pun_vs_state_scratchpad_determinism_and_stability"
Cohesion: 0.17
Nodes (6): build_riddle_lateral_system_prompt(), test_night_turbo_manual_toggle_vision_exclusion_and_fallback_warning(), test_riddle_pun_vs_state_scratchpad_determinism_and_stability(), _kw_side(), test_wordplay_seed_prewarm_and_compact_joke_caps(), _mock_quiz()

### Community 22 - "CallProgress"
Cohesion: 0.12
Nodes (3): _InFlightHandle, CallProgress, test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle()

### Community 23 - "._solve_eco_smart"
Cohesion: 0.15
Nodes (12): _has_concrete_work_title(), _is_gemini_pro_flash(), _format_two(), _apply_joke_caps(), _branch_b_diag(), _drop_pending_partners(), _handle_risky_done(), _harvest_scout_idioms() (+4 more)

### Community 24 - "benchmark.py"
Cohesion: 0.16
Nodes (5): _draw_padlock_icon(), _load_font(), _resolve_sans_font_path(), _wrap_text_px(), render_card_zones_overlay()

### Community 25 - "main"
Cohesion: 0.29
Nodes (4): main(), compute_stability_report(), init_session_manifest(), print_stability_report()

### Community 26 - "._solve_tri_ensemble"
Cohesion: 0.21
Nodes (9): _cancel_pending(), _consume_done(), _launch_slot(), _maybe_launch_arbiter(), _maybe_launch_fast_backup(), _submit_slot(), extract_status_code(), is_transient_error() (+1 more)

### Community 28 - "crop_and_encode"
Cohesion: 0.18
Nodes (7): crop_and_encode(), detect_white_card_bounds_py(), _extract_raw_card_and_vision_jpeg(), load_live_session_cards(), load_live_session_items(), _render_sunburst_bg(), test_white_card_cropper_active_and_spectator()

### Community 29 - "create_app"
Cohesion: 0.18
Nodes (19): is_night_turbo_window(), create_app(), balance(), cancel_requests(), config_endpoint(), control_spectator(), _emit_route_log(), events_stream() (+11 more)

### Community 30 - "get_model_spec"
Cohesion: 0.29
Nodes (4): get_model_spec(), is_default_thinking_model(), _role_prof(), _role_profile()

### Community 31 - "tunnel.py"
Cohesion: 0.15
Nodes (7): main(), _pick_free_port(), resolve_profile_key(), _next_retry_delay(), _read_log_tail(), run_cloudflare_tunnel(), _start_tunnel_once()

### Community 32 - "scan_phonetic_puns"
Cohesion: 0.24
Nodes (6): scan_phonetic_puns(), _collect_bidirectional_pun_ctx(), _compute_auto_phonetic_pun(), _log_pun_scan(), _has_unique_phonetic_corroboration(), _get_pun_auto()

### Community 33 - "_classify_punchline_mechanism"
Cohesion: 0.24
Nodes (8): _classify_punchline_mechanism(), _find_majority(), _is_weak_joke_vote(), _priority_key(), _select_weighted_winner(), _joke_seat_rank(), _reasoning_detects_phonetic_pun(), _reasoning_identifies_punchline()

### Community 34 - "config.py"
Cohesion: 0.19
Nodes (4): is_colab(), load_api_key(), resolve_force_ipv4(), resolve_option_settle_ms()

### Community 35 - "_resolve_authority"
Cohesion: 0.20
Nodes (8): _extract_positive_phonetic_hits(), _maybe_apply_phonetic_pun_override(), _merge_epistemic_fields(), _phonetic_scan_matches_letter(), _format_two_votes(), _resolve_authority(), _finalize_result(), _format_votes()

### Community 37 - "salvage_stream_buffer_vote"
Cohesion: 0.24
Nodes (5): _extract_balanced_json_object(), parse_wordplay_seeds_response(), salvage_stream_buffer_vote(), _strip_markdown_fences(), test_next_gen_model_stack_runtime_fallbacks_and_wordplay_seeds_keys()

### Community 38 - "numpy"
Cohesion: 0.09
Nodes (24): LayoutCalibration, is_answer_reveal_visual(), classify_visual_screen_state(), count_visual_option_rows(), crop_to_active_phone_viewport(), detect_active_phone_viewport(), detect_option_boxes(), detect_post_quiz_summary_visual() (+16 more)

### Community 42 - "PreSolveResult"
Cohesion: 0.27
Nodes (7): match_presolve_to_options(), MatchResult, PreSolveResult, test_block2_bicubic_upscale_and_token_overlap_presolve_match(), test_match_presolve_to_options_and_guards(), _ps(), test_numeric_unit_presolve_match_km_disambiguation()

### Community 43 - "SumoPodClient"
Cohesion: 0.07
Nodes (24): degrade_model_caps_on_400(), get_model_caps(), record_success(), SumoPodClient, test_active_cv_mask_gate_opt_a_anchor_no_tools_haiku_floor_and_dynamic_phase_dot(), _capture_p2w_riddle(), test_bidirectional_pun_promo_prewarm_anthropic_jpeg_presolve_typo_and_fraction_solver(), test_client_keepalive_heartbeat_and_pool() (+16 more)

### Community 44 - "parse_cli_args"
Cohesion: 0.29
Nodes (3): build_parser(), parse_cli_args(), test_cli_arg_parsing_env_defaults_and_clamping()

### Community 45 - "Async Python Patterns Details"
Cohesion: 0.33
Nodes (6): AsyncDatabaseConnection, Async Python Patterns Details, WebSocketServer, Coroutines and Tasks, Async Python Patterns Skill, asyncio Event Loop

### Community 46 - "_extract_norm_forms"
Cohesion: 0.14
Nodes (9): _canonical_num_token(), _distinctive_content_tokens(), _extract_norm_forms(), _parse_spelled_number(), _presolve_answers_equivalent(), _qty_compatible(), _find_agreement(), _score_candidate_vs_option() (+1 more)

### Community 48 - "QuizSolver"
Cohesion: 0.10
Nodes (3): QuizSolver, _finalize(), _stop_pending()

### Community 49 - "extract_structured_card_ocr"
Cohesion: 0.09
Nodes (20): _clean_ocr_lines(), detect_embedded_graphic(), encode_vision_card(), enhance_card_for_vision(), ensure_vit_resolution(), extract_high_contrast_text(), extract_structured_card_ocr(), _find_interior_emoji_component() (+12 more)

### Community 50 - "Python Design Patterns Skill"
Cohesion: 0.40
Nodes (5): Python Anti-Patterns Review Checklist, Python Anti-Patterns Checklist Skill, Python Design Patterns Details, Python Design Patterns Skill, KISS, SRP, Composition Over Inheritance

### Community 51 - "Kuis Shopee 12.12 Project"
Cohesion: 0.40
Nodes (5): eco_smart Quiz Profile, Epistemic Confidence Calibration, Kuis Shopee 12.12 Project, pay_to_win Quiz Profile, Python Package Dependencies

### Community 52 - ".pre_solve_question"
Cohesion: 0.13
Nodes (4): normalize_search_mode(), normalize_question_for_match(), question_similarity(), token_containment()

### Community 54 - "solver.py"
Cohesion: 0.08
Nodes (13): classify_ocr_text(), compute_visual_cache_key(), detect_lang_profile(), _detect_leading_option_badge(), _detect_math_word_risk(), detect_tts_lang(), extract_question_number(), has_tesseract() (+5 more)

### Community 56 - "Python Resource Management Details"
Cohesion: 0.50
Nodes (4): Python Resource Management Details, ExitStack and AsyncExitStack, Context Managers (__enter__/__exit__), Python Resource Management Skill

### Community 57 - "Python Testing Patterns Skill"
Cohesion: 0.67
Nodes (4): Python Testing Advanced Patterns, Python Testing Patterns Details, Arrange-Act-Assert (AAA) Pattern, Python Testing Patterns Skill

### Community 58 - ".solve_card_image"
Cohesion: 0.12
Nodes (7): extract_presearch_queries(), should_presearch(), normalize_question_key(), _resolve_backup_fields(), _resolve_backup_reason(), format_source_diag(), test_multiline_ocr_quote_extraction()

### Community 59 - "Python Type Safety Skill"
Cohesion: 0.67
Nodes (3): Python Type Safety Details, Structural Typing with Protocols, Python Type Safety Skill

### Community 60 - "Tailwind Design System Details"
Cohesion: 0.67
Nodes (3): Tailwind Design System Advanced Patterns, Tailwind Design System Details, Tailwind Design System (v4) Skill

### Community 61 - "Frontend Design Skill"
Cohesion: 0.67
Nodes (3): Apache License 2.0, Frontend Design Skill, Intentional Typography & Visual Hierarchy

### Community 62 - "Python Configuration Management Skill"
Cohesion: 0.67
Nodes (3): Python Configuration Details, Python Configuration Management Skill, Pydantic BaseSettings

### Community 63 - "Python Error Handling Details"
Cohesion: 0.67
Nodes (3): BatchResult, Python Error Handling Details, Python Error Handling Skill

### Community 64 - "Python Performance Optimization Details"
Cohesion: 0.67
Nodes (3): Python Performance Optimization Advanced Reference, Python Performance Optimization Details, Python Performance Optimization Skill

### Community 65 - "build_system_prompt"
Cohesion: 0.33
Nodes (4): build_presolve_system_prompt(), build_system_prompt(), test_reason_first_schema_and_partial_extraction(), test_zero_leakage_prompt_audit()

### Community 85 - ".warmup_pool"
Cohesion: 0.13
Nodes (5): _extract_numeric_field(), parse_user_info_balance(), _loop(), _ping(), test_warmup_pool_handles_read_timeout_and_partial_failures()

## Knowledge Gaps
- **54 isolated node(s):** `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks`, `asyncio Event Loop`, `Python Anti-Patterns Review Checklist` (+49 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 574 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **30 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `QuizSolver` connect `QuizSolver` to `frame_stability.py`, `test_core.py`, `.close`, `solve_cipher_deterministically`, `Any`, `_make_fake_response`, `cli.py`, `._presolve_eco_smart`, `get_profile`, `test_riddle_pun_vs_state_scratchpad_determinism_and_stability`, `CallProgress`, `._solve_eco_smart`, `benchmark.py`, `main`, `._solve_tri_ensemble`, `test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration`, `create_app`, `tunnel.py`, `server.py`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`, `SumoPodClient`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `extract_structured_card_ocr`, `.pre_solve_question`, `test_tier_first_math_word_phonetic_pun_override_and_escalated_grace`, `solver.py`, `.solve_card_image`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`?**
  _High betweenness centrality (0.115) - this node is a cross-community bridge._
- **Are the 80 inferred relationships involving `QuizSolver` (e.g. with `main()` and `main()`) actually correct?**
  _`QuizSolver` has 80 INFERRED edges - model-reasoned connections that need verification._
- **What connects `AsyncDatabaseConnection`, `WebSocketServer`, `Coroutines and Tasks` to the rest of the system?**
  _54 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `web_search.py` be split into smaller, more focused modules?**
  _Cohesion score 0.07862679955703211 - nodes in this community are weakly interconnected._
- **Why does `SumoPodClient` connect `SumoPodClient` to `frame_stability.py`, `test_core.py`, `.close`, `sumopod_client.py`, `run_probe_cheap_smart`, `solve_cipher_deterministically`, `_make_fake_response`, `cli.py`, `build_sumopod_http_transport`, `test_riddle_pun_vs_state_scratchpad_determinism_and_stability`, `CallProgress`, `main`, `test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration`, `create_app`, `tunnel.py`, `server.py`, `salvage_stream_buffer_vote`, `test_phase2_single_flight_dedup_coalesces_concurrent_calls`, `test_eco_smart_solo_hedge_verify_and_risky_dual_routing`, `QuizSolver`, `extract_structured_card_ocr`, `test_tier_first_math_word_phonetic_pun_override_and_escalated_grace`, `solver.py`, `.solve_card_image`, `test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap`, `.warmup_pool`, `test_tri_ensemble_early_lock_2_of_3_cancels_third`?**
  _High betweenness centrality (0.076) - this node is a cross-community bridge._
- **Are the 91 inferred relationships involving `SumoPodClient` (e.g. with `run_probe_cheap_smart()` and `main()`) actually correct?**
  _`SumoPodClient` has 91 INFERRED edges - model-reasoned connections that need verification._
- **Should `frame_stability.py` be split into smaller, more focused modules?**
  _Cohesion score 0.07878787878787878 - nodes in this community are weakly interconnected._