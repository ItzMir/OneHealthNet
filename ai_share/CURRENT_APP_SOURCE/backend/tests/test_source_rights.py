from types import SimpleNamespace
import unittest
from unittest.mock import patch

from app.services.source_rights import (
    can_source_activity,
    evaluate_source_activity,
    normalize_license_identifier,
    current_deployment_context,
)


def make_source(**overrides):
    values = {
        "review_status": "pending_review",
        "reuse_permission_status": "pending_verification",
        "permission_reference": None,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def make_rights(**overrides):
    values = {
        "rights_basis": "creative_commons",
        "license_identifier": "CC BY-NC-SA 3.0 IGO",
        "rights_review_status": "verified_limited",
        "verified_deployment_context": "noncommercial_public_benefit",
        "third_party_material_status": "reviewed_no_exclusions",
        "activity_permissions_json": {
            "local_pdf_storage": "allowed", "text_extraction": "allowed", "ocr": "allowed",
            "full_text_storage": "allowed", "embedding": "allowed", "internal_retrieval": "allowed",
            "excerpt_display": "allowed", "translation": "allowed", "summarization": "allowed",
        },
    }
    values.update(overrides)
    return SimpleNamespace(**values)


class SourceRightsTests(unittest.TestCase):
    def test_normalizes_who_licence(self):
        self.assertEqual(normalize_license_identifier("CC BY-NC-SA 3.0 IGO"), "CC-BY-NC-SA-3.0-IGO")

    def test_pending_rights_blocks_content_but_not_metadata(self):
        source = make_source()
        rights = make_rights(rights_review_status="pending_verification")
        self.assertTrue(can_source_activity(source, rights, "metadata_inventory", "unknown"))
        self.assertFalse(can_source_activity(source, rights, "text_extraction", "noncommercial_public_benefit"))

    def test_who_nc_sa_allows_noncommercial_embedding_after_verification(self):
        source, rights = make_source(), make_rights()
        self.assertTrue(can_source_activity(source, rights, "embedding", "noncommercial_public_benefit"))

    def test_who_nc_sa_blocks_commercial_and_paid_b2g(self):
        source, rights = make_source(), make_rights()
        self.assertFalse(can_source_activity(source, rights, "embedding", "commercial"))
        self.assertFalse(can_source_activity(source, rights, "paid_b2g", "paid_b2g"))

    def test_third_party_review_required_for_embedding_retrieval_and_display(self):
        source = make_source()
        rights = make_rights(third_party_material_status="not_reviewed")
        self.assertFalse(can_source_activity(source, rights, "embedding", "noncommercial_public_benefit"))
        self.assertFalse(can_source_activity(source, rights, "internal_retrieval", "noncommercial_public_benefit"))
        rights.third_party_material_status = "reviewed_no_exclusions"
        self.assertTrue(can_source_activity(source, rights, "embedding", "noncommercial_public_benefit"))

    def test_written_permission_requires_explicit_activity_scope(self):
        source = make_source()
        rights = make_rights(
            rights_basis="written_permission",
            license_identifier=None,
            activity_permissions_json={"embedding": "allowed", "excerpt_display": "not_allowed"},
        )
        self.assertTrue(can_source_activity(source, rights, "embedding", "noncommercial_public_benefit"))
        self.assertFalse(can_source_activity(source, rights, "excerpt_display", "noncommercial_public_benefit"))

    def test_legacy_approved_source_without_activity_rights_record_is_denied(self):
        source = make_source(
            review_status="approved",
            reuse_permission_status="authorized",
            permission_reference="LICENCE-REFERENCE-2026",
        )
        self.assertFalse(can_source_activity(source, None, "internal_retrieval", "noncommercial_public_benefit"))
        self.assertFalse(can_source_activity(source, None, "full_text_storage", "noncommercial_public_benefit"))

    def test_activity_not_recorded_in_verified_scope_is_denied(self):
        source = make_source()
        rights = make_rights(activity_permissions_json={"text_extraction": "allowed"})
        self.assertTrue(can_source_activity(source, rights, "text_extraction", "noncommercial_public_benefit"))
        self.assertFalse(can_source_activity(source, rights, "embedding", "noncommercial_public_benefit"))

    def test_no_derivatives_licence_blocks_embedding_and_excerpt_display(self):
        source = make_source()
        rights = make_rights(
            license_identifier="CC BY-ND 4.0",
            verified_deployment_context="commercial",
            activity_permissions_json={"embedding": "allowed", "excerpt_display": "allowed"},
        )
        self.assertFalse(can_source_activity(source, rights, "embedding", "commercial"))
        self.assertFalse(can_source_activity(source, rights, "excerpt_display", "commercial"))

    def test_unknown_activity_fails_closed(self):
        decision = evaluate_source_activity(make_source(), make_rights(), "download_everything")
        self.assertFalse(decision.allowed)


    def test_verified_deployment_context_must_match_current_context(self):
        source = make_source()
        rights = make_rights(verified_deployment_context="noncommercial_public_benefit")
        self.assertTrue(can_source_activity(source, rights, "internal_retrieval", "noncommercial_public_benefit"))
        self.assertFalse(can_source_activity(source, rights, "internal_retrieval", "commercial"))
        self.assertFalse(can_source_activity(source, rights, "internal_retrieval", "paid_b2g"))

    def test_unknown_current_deployment_context_denies_content_activity(self):
        source = make_source()
        rights = make_rights(verified_deployment_context="unknown")
        self.assertFalse(can_source_activity(source, rights, "text_extraction", "unknown"))
        self.assertTrue(can_source_activity(source, rights, "metadata_inventory", "unknown"))

    def test_legacy_rights_do_not_inherit_unknown_context(self):
        source = make_source(
            review_status="approved",
            reuse_permission_status="authorized",
            permission_reference="LICENCE-REFERENCE-2026",
        )
        self.assertFalse(can_source_activity(source, None, "internal_retrieval", "unknown"))
        self.assertFalse(can_source_activity(source, None, "internal_retrieval", "noncommercial_public_benefit"))


    def test_deployment_context_uses_application_settings_and_fails_closed(self):
        with patch("app.services.source_rights.get_settings", return_value=SimpleNamespace(
            CLINICAL_RAG_DEPLOYMENT_CONTEXT="noncommercial_public_benefit"
        )):
            self.assertEqual(current_deployment_context(), "noncommercial_public_benefit")
        with patch("app.services.source_rights.get_settings", return_value=SimpleNamespace(
            CLINICAL_RAG_DEPLOYMENT_CONTEXT="not-a-valid-context"
        )):
            self.assertEqual(current_deployment_context(), "unknown")



if __name__ == "__main__":
    unittest.main()
