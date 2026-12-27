import pytest

from backend.app.services.copilot_response_service import (
    CopilotResponseService,
)


@pytest.fixture
def service():
    return CopilotResponseService()


@pytest.fixture
def sample_context():
    return {
        "incident": {
            "id": "incident-001",
            "title": "Elevated API error rate",
            "service": "payment-api",
            "environment": "production",
            "severity": "critical",
            "status": "open",
            "root_cause": None,
        },
        "evidence": [
            {
                "id": "evidence-001",
                "layer": "application",
                "severity": "error",
                "message": "Database connection timeout",
            },
            {
                "id": "evidence-002",
                "layer": "database",
                "severity": "critical",
                "message": "Connection pool exhausted",
            },
        ],
        "signals": [
            {
                "id": "signal-001",
                "signal_type": "http_5xx_anomaly",
            }
        ],
        "latest_analysis": {
            "id": "analysis-001",
            "root_cause": "database_failure",
            "confidence": 0.85,
            "impact": "Payment API requests experienced elevated failures.",
            "model": "heuristic-rules-v1",
        },
        "conversation_history": [],
        "counts": {
            "evidence_total": 2,
            "evidence_included": 2,
            "signals_total": 1,
            "signals_included": 1,
            "conversation_messages_total": 0,
            "conversation_messages_included": 0,
        },
        "truncation": {
            "evidence": False,
            "signals": False,
            "conversation_history": False,
        },
    }


def test_generate_response_includes_incident_summary(
    service,
    sample_context,
):
    result = service.generate_response(sample_context)

    assert result["incident_id"] == "incident-001"
    assert "Elevated API error rate" in result["summary"]
    assert "payment-api" in result["summary"]
    assert "production" in result["summary"]
    assert "critical" in result["summary"]
    assert "open" in result["summary"]


def test_generate_response_includes_evidence_explanation(
    service,
    sample_context,
):
    result = service.generate_response(sample_context)

    assert "2 linked evidence records" in result["evidence_explanation"]
    assert "application" in result["evidence_explanation"]
    assert "database" in result["evidence_explanation"]
    assert "critical" in result["evidence_explanation"]
    assert "error" in result["evidence_explanation"]


def test_generate_response_explains_heuristic_root_cause_confidence(
    service,
    sample_context,
):
    result = service.generate_response(sample_context)

    explanation = result["root_cause_explanation"]

    assert "database_failure" in explanation
    assert "relative heuristic score" in explanation
    assert "not a calibrated probability" in explanation


def test_generate_response_uses_top_level_analysis_impact(
    service,
    sample_context,
):
    result = service.generate_response(sample_context)

    assert (
        result["impact_explanation"]
        == "Payment API requests experienced elevated failures."
    )


def test_generate_response_does_not_infer_unrecorded_impact(
    service,
    sample_context,
):
    sample_context["latest_analysis"]["impact"] = None

    result = service.generate_response(sample_context)

    assert "cannot be quantified" in result["impact_explanation"]
    assert "do not establish affected-user or business impact" in (
        result["impact_explanation"]
    )


def test_generate_response_uses_incident_root_cause_without_analysis(
    service,
    sample_context,
):
    sample_context["latest_analysis"] = None
    sample_context["incident"]["root_cause"] = "Database connection exhaustion"

    result = service.generate_response(sample_context)

    assert "Database connection exhaustion" in (
        result["root_cause_explanation"]
    )
    assert "No detailed RCA analysis" in result["root_cause_explanation"]


def test_generate_response_reports_missing_investigation_information(
    service,
    sample_context,
):
    sample_context["latest_analysis"] = None
    sample_context["evidence"] = []
    sample_context["signals"] = []

    result = service.generate_response(sample_context)

    assert "No root-cause analysis is available." in result["uncertainty"]
    assert "No linked evidence records are available." in result["uncertainty"]
    assert "No correlated incident signals are available." in result["uncertainty"]

    assert "No linked evidence records" in result["evidence_explanation"]


def test_generate_response_reports_truncated_context(
    service,
    sample_context,
):
    sample_context["truncation"] = {
        "evidence": True,
        "signals": True,
        "conversation_history": True,
    }

    result = service.generate_response(sample_context)

    assert "Evidence records were truncated." in result["uncertainty"]
    assert "Incident signals were truncated." in result["uncertainty"]
    assert "Conversation history was truncated." in result["uncertainty"]


def test_generate_response_identifies_its_generation_method(
    service,
    sample_context,
):
    result = service.generate_response(sample_context)

    assert result["generator"] == "rule-based-copilot-v1"
    assert result["generation_type"] == "deterministic_rule_based"


def test_generate_response_returns_evidence_and_signal_counts(
    service,
    sample_context,
):
    result = service.generate_response(sample_context)

    assert result["evidence_count"] == 2
    assert result["signal_count"] == 1


@pytest.mark.parametrize(
    "context, expected_message",
    [
        (None, "context must be a dictionary"),
        ([], "context must be a dictionary"),
        ({}, "context must contain an incident dictionary"),
        (
            {"incident": None},
            "context must contain an incident dictionary",
        ),
        (
            {"incident": {}, "evidence": "invalid"},
            "context evidence must be a list",
        ),
        (
            {"incident": {}, "signals": "invalid"},
            "context signals must be a list",
        ),
    ],
)
def test_generate_response_rejects_invalid_context(
    service,
    context,
    expected_message,
):
    with pytest.raises(ValueError, match=expected_message):
        service.generate_response(context)


def test_generate_response_handles_missing_optional_incident_fields(service):
    result = service.generate_response(
        {
            "incident": {},
            "evidence": [],
            "signals": [],
            "latest_analysis": None,
        }
    )

    assert "Untitled incident" in result["summary"]
    assert "Unknown service" in result["summary"]
    assert "Unknown environment" in result["summary"]
    assert result["evidence_count"] == 0
    assert result["signal_count"] == 0

def test_generate_response_normalizes_string_recommendations(
    service,
    sample_context,
):
    sample_context["latest_analysis"]["recommendations"] = (
        "Check database availability.\n"
        "Inspect connection-pool saturation.\n"
        "\n"
        "Check database availability."
    )

    result = service.generate_response(sample_context)

    assert result["recommendations"] == [
        "Check database availability.",
        "Inspect connection-pool saturation.",
    ]


def test_generate_response_accepts_list_recommendations(
    service,
    sample_context,
):
    sample_context["latest_analysis"]["recommendations"] = [
        "Review database logs.",
        "Check connection limits.",
    ]

    result = service.generate_response(sample_context)

    assert result["recommendations"] == [
        "Review database logs.",
        "Check connection limits.",
    ]


def test_generate_response_returns_empty_recommendations_without_analysis(
    service,
    sample_context,
):
    sample_context["latest_analysis"] = None

    result = service.generate_response(sample_context)

    assert result["recommendations"] == []


def test_generate_response_generates_evidence_based_investigation_guidance(
    service,
    sample_context,
):
    sample_context["evidence"][0]["event_type"] = "application_error"
    sample_context["evidence"][1]["event_type"] = "database_timeout"
    sample_context["signals"][0]["signal_type"] = "database_connection_anomaly"

    result = service.generate_response(sample_context)

    guidance = " ".join(result["investigation_guidance"])

    assert "application" in guidance
    assert "database" in guidance
    assert "application_error" in guidance
    assert "database_timeout" in guidance
    assert "database_connection_anomaly" in guidance


def test_generate_response_guides_investigation_without_rca(
    service,
    sample_context,
):
    sample_context["latest_analysis"] = None

    result = service.generate_response(sample_context)

    guidance = " ".join(result["investigation_guidance"])

    assert "Run root-cause analysis" in guidance


def test_generate_response_guides_evidence_collection_when_no_diagnostics_exist(
    service,
    sample_context,
):
    sample_context["evidence"] = []
    sample_context["signals"] = []
    sample_context["latest_analysis"] = None

    result = service.generate_response(sample_context)

    guidance = " ".join(result["investigation_guidance"])

    assert "Collect and link relevant application" in guidance


def test_generate_response_handles_missing_or_invalid_recommendations(
    service,
    sample_context,
):
    sample_context["latest_analysis"]["recommendations"] = [
        "  Review database logs.  ",
        "",
        None,
        "Review database logs.",
        123,
    ]

    result = service.generate_response(sample_context)

    assert result["recommendations"] == [
        "Review database logs.",
        "123",
    ]


def test_generate_response_returns_fallback_investigation_guidance(
    service,
    sample_context,
):
    sample_context["evidence"] = [
        {"id": "evidence-001"},
    ]
    sample_context["signals"] = [
        {"id": "signal-001"},
    ]
    sample_context["latest_analysis"]["recommendations"] = []

    result = service.generate_response(sample_context)

    assert result["investigation_guidance"] == [
        "Review the available evidence and signals before defining "
        "remediation steps; no RCA recommendations were recorded."
    ]


def test_copilot_answers_root_cause_question(service, sample_context):
    result = service.generate_response(
        sample_context,
        question="What caused this incident?",
    )

    assert result["question"] == "What caused this incident?"
    assert "database_failure" in result["answer"]
    assert "relative heuristic score" in result["answer"]


def test_copilot_answers_impact_question(service, sample_context):
    result = service.generate_response(
        sample_context,
        question="What was the impact?",
    )

    assert result["answer"] == (
        "Payment API requests experienced elevated failures."
    )


def test_copilot_answers_recommendation_question(service, sample_context):
    sample_context["latest_analysis"]["recommendations"] = [
        "Check database availability.",
        "Inspect connection-pool saturation.",
    ]

    result = service.generate_response(
        sample_context,
        question="What do you recommend?",
    )

    assert "Recommended actions:" in result["answer"]
    assert "Check database availability." in result["answer"]
    assert "Inspect connection-pool saturation." in result["answer"]


def test_copilot_answers_investigation_question(service, sample_context):
    result = service.generate_response(
        sample_context,
        question="What should I investigate next?",
    )

    assert "Suggested investigation steps:" in result["answer"]
    assert "application" in result["answer"]
    assert "database" in result["answer"]


def test_copilot_answers_evidence_question(service, sample_context):
    result = service.generate_response(
        sample_context,
        question="What evidence is available?",
    )

    assert "2 linked evidence records" in result["answer"]
    assert "application" in result["answer"]
    assert "database" in result["answer"]


def test_copilot_falls_back_to_summary_for_unknown_question(
    service,
    sample_context,
):
    result = service.generate_response(
        sample_context,
        question="Tell me something unrelated.",
    )

    assert result["answer"] == result["summary"]


def test_copilot_uses_summary_when_question_is_missing(
    service,
    sample_context,
):
    result = service.generate_response(sample_context)

    assert result["answer"] == result["summary"]
    assert result["question"] is None
