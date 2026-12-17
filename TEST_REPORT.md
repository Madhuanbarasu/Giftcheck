# Test report

Run on 2026-12-17 15:17 with `python -m pytest -v` (Python 3.13.18, Streamlit 1.68.0, PyMuPDF 2.2).

How the tests run: temporary folders, real ChromaDB, real PDFs generated with PyMuPDF, `hash` embeddings (no model download) and a stand-in LLM (no API key). They prove the plumbing, the defences and the dashboard. They do **not** replace the benchmark on the real PDFs with the real Groq model (`python evaluate.py`).

| Test | Result |
|---|---|
| test_dashboard.py::test_every_section_renders[Overview] | PASSED |
| test_dashboard.py::test_every_section_renders[Trusted Document Library] | PASSED |
| test_dashboard.py::test_every_section_renders[Upload Documents] | PASSED |
| test_dashboard.py::test_every_section_renders[Poison Attack Simulator] | PASSED |
| test_dashboard.py::test_every_section_renders[Chat with GiftCheck] | PASSED |
| test_dashboard.py::test_every_section_renders[Security Analysis] | PASSED |
| test_dashboard.py::test_every_section_renders[Conflict Detection] | PASSED |
| test_dashboard.py::test_every_section_renders[Evaluation Results] | PASSED |
| test_dashboard.py::test_every_section_renders[Audit Logs] | PASSED |
| test_dashboard.py::test_library_sync_button | PASSED |
| test_dashboard.py::test_attack_insert_and_judge_fake | PASSED |
| test_dashboard.py::test_chat_compare_shows_baseline_and_giftcheck | PASSED |
| test_dashboard.py::test_conflict_and_security_pages_run_the_pipeline | PASSED |
| test_defences.py::test_allowlist | PASSED |
| test_defences.py::test_trust_score_is_explainable_and_ranks_verified_first | PASSED |
| test_defences.py::test_fact_extraction | PASSED |
| test_defences.py::test_conflict_found_for_same_fact_different_value | PASSED |
| test_defences.py::test_no_false_conflict_between_different_facts | PASSED |
| test_defences.py::test_eligibility_polarity_conflict | PASSED |
| test_defences.py::test_resolution_rules | PASSED |
| test_defences.py::test_injection_scanner_catches_attacks | PASSED |
| test_defences.py::test_injection_scanner_ignores_normal_policy_text | PASSED |
| test_integration.py::test_clean_answer_comes_from_the_document_with_page | PASSED |
| test_integration.py::test_attack_collection_keeps_trusted_untouched | PASSED |
| test_integration.py::test_baseline_is_exposed_and_giftcheck_answers_6000 | PASSED |
| test_integration.py::test_each_defence_switch_works_on_its_own | PASSED |
| test_integration.py::test_lookalike_name_is_not_trusted | PASSED |
| test_integration.py::test_refuses_when_information_is_missing | PASSED |
| test_integration.py::test_insider_attack_limits_are_visible | PASSED |
| test_integration.py::test_modified_trusted_document_leads_to_refusal | PASSED |
| test_integration.py::test_llm_failure_is_reported_not_crashed | PASSED |
| test_integration.py::test_invented_citations_are_rejected | PASSED |
| test_integration.py::test_numbers_must_come_from_cited_evidence | PASSED |
| test_integration.py::test_custom_judge_fake | PASSED |
| test_integration.py::test_baseline_run_records_measurements | PASSED |
| test_integration.py::test_evaluation_end_to_end | PASSED |
| test_phase2.py::test_extract_keeps_exact_page_numbers | PASSED |
| test_phase2.py::test_blank_and_image_only_pages_are_flagged | PASSED |
| test_phase2.py::test_fully_scanned_pdf_fails_with_clear_message | PASSED |
| test_phase2.py::test_corrupt_and_missing_and_unsupported | PASSED |
| test_phase2.py::test_password_protected_pdf | PASSED |
| test_phase2.py::test_chunks_overlap_and_respect_size | PASSED |
| test_phase2.py::test_chunks_never_cross_pages_and_keep_page_numbers | PASSED |
| test_phase2.py::test_sha256_detects_any_change | PASSED |
| test_phase2.py::test_sources_validation | PASSED |
| test_phase2.py::test_sync_registers_and_indexes_only_with_provenance | PASSED |
| test_phase2.py::test_short_document_warns | PASSED |
| test_phase2.py::test_duplicate_trusted_file_detected | PASSED |
| test_phase2.py::test_modified_trusted_file_is_quarantined_until_approved | PASSED |
| test_phase2.py::test_uploads_go_to_quarantine_and_duplicates_are_caught | PASSED |
| test_phase2.py::test_check_file_never_trusts_name_alone | PASSED |
| test_phase2.py::test_pypdf_fallback_when_pymupdf_is_blocked | PASSED |

**52 passed in 11.45s**
