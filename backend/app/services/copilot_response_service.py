from typing import Any


class CopilotResponseService:
    """Generate explainable incident investigation responses."""

    GENERATOR_VERSION = "rule-based-copilot-v1"

    def generate_response(
        self,
        context: dict[str, Any],
        question: str | None = None,
    ) -> dict[str, Any]:
        """Generate an incident response relevant to the user's question."""

        if not isinstance(context, dict):
            raise ValueError("context must be a dictionary")

        incident = context.get("incident")
        if not isinstance(incident, dict):
            raise ValueError("context must contain an incident dictionary")

        evidence = context.get("evidence", [])
        signals = context.get("signals", [])

        if not isinstance(evidence, list):
            raise ValueError("context evidence must be a list")

        if not isinstance(signals, list):
            raise ValueError("context signals must be a list")

        title = self._clean_text(incident.get("title")) or "Untitled incident"
        service = self._clean_text(incident.get("service")) or "Unknown service"
        severity = self._clean_text(incident.get("severity")) or "Unknown severity"
        status = self._clean_text(incident.get("status")) or "Unknown status"
        environment = (
            self._clean_text(incident.get("environment")) or "Unknown environment"
        )

        summary = (
            f"{title} affects the {service} service in the {environment} "
            f"environment. The recorded severity is {severity} and the current "
            f"incident status is {status}. Investigation context contains "
            f"{len(evidence)} evidence records and {len(signals)} correlated signals."
        )

        latest_analysis = context.get("latest_analysis")

        evidence_explanation = self._explain_evidence(evidence)
        root_cause_explanation = self._explain_root_cause(
            latest_analysis,
            incident.get("root_cause"),
        )
        impact_explanation = self._explain_impact(
            incident,
            latest_analysis,
            evidence,
            signals,
        )
        recommendations = self._extract_recommendations(latest_analysis)
        investigation_guidance = self._generate_investigation_guidance(
            evidence,
            signals,
            latest_analysis,
        )

        answer = self._answer_question(
            question=question,
            summary=summary,
            evidence_explanation=evidence_explanation,
            root_cause_explanation=root_cause_explanation,
            impact_explanation=impact_explanation,
            recommendations=recommendations,
            investigation_guidance=investigation_guidance,
        )

        return {
            "incident_id": incident.get("id"),
            "question": self._clean_text(question) if question else None,
            "answer": answer,
            "summary": summary,
            "evidence_explanation": evidence_explanation,
            "root_cause_explanation": root_cause_explanation,
            "impact_explanation": impact_explanation,
            "recommendations": recommendations,
            "investigation_guidance": investigation_guidance,
            "uncertainty": self._identify_uncertainty(context),
            "evidence_count": len(evidence),
            "signal_count": len(signals),
            "generator": self.GENERATOR_VERSION,
            "generation_type": "deterministic_rule_based",
        }

    def _answer_question(
        self,
        question: str | None,
        summary: str,
        evidence_explanation: str,
        root_cause_explanation: str,
        impact_explanation: str,
        recommendations: list[str],
        investigation_guidance: list[str],
    ) -> str:
        """Select a grounded answer based on the question's apparent intent."""

        if not question or not question.strip():
            return summary

        normalized = question.casefold()

        if any(term in normalized for term in ("root cause", "cause", "caused", "why")):
            return root_cause_explanation

        if any(term in normalized for term in ("impact", "affected", "affect", "users", "business")):
            return impact_explanation

        if any(term in normalized for term in ("recommend", "remediation", "remediate", "fix", "resolve", "action")):
            if recommendations:
                return "Recommended actions: " + " ".join(recommendations)

            return (
                "No RCA remediation recommendations are recorded yet. "
                + " ".join(investigation_guidance)
            )

        if any(term in normalized for term in ("investigate", "next step", "check next", "look into")):
            return "Suggested investigation steps: " + " ".join(investigation_guidance)

        if any(term in normalized for term in ("evidence", "logs", "signals", "records")):
            return evidence_explanation

        return summary

    @staticmethod
    def _clean_text(value: Any) -> str | None:
        if value is None:
            return None

        if not isinstance(value, str):
            value = str(value)

        value = value.strip()
        return value or None

    def _explain_evidence(self, evidence: list[dict]) -> str:
        if not evidence:
            return (
                "No linked evidence records are available. The investigation "
                "cannot establish a cause from log evidence yet."
            )

        layers = sorted(
            {
                self._clean_text(item.get("layer"))
                for item in evidence
                if isinstance(item, dict) and self._clean_text(item.get("layer"))
            }
        )

        severities = sorted(
            {
                self._clean_text(item.get("severity"))
                for item in evidence
                if isinstance(item, dict)
                and self._clean_text(item.get("severity"))
            }
        )

        explanation = (
            f"The investigation contains {len(evidence)} linked evidence records."
        )

        if layers:
            explanation += " Evidence layers: " + ", ".join(layers) + "."

        if severities:
            explanation += " Recorded evidence severities: " + ", ".join(severities) + "."

        return explanation

    def _explain_root_cause(
        self,
        analysis: dict | None,
        incident_root_cause: Any,
    ) -> str:
        if not isinstance(analysis, dict):
            if self._clean_text(incident_root_cause):
                return (
                    "The incident has a recorded root cause: "
                    f"{self._clean_text(incident_root_cause)}. "
                    "No detailed RCA analysis is available in the current context."
                )

            return (
                "No root-cause analysis is available. The cause remains undetermined."
            )

        root_cause = self._clean_text(analysis.get("root_cause"))
        model = self._clean_text(analysis.get("model"))
        confidence = analysis.get("confidence")

        if not root_cause:
            return (
                "The latest RCA did not identify a sufficiently supported root cause."
            )

        explanation = f"The latest RCA identifies {root_cause} as the leading candidate."

        if model and model.startswith("heuristic-"):
            explanation += (
                " Its confidence value is a relative heuristic score, "
                "not a calibrated probability."
            )
        elif confidence is not None:
            explanation += (
                " A confidence value is recorded, but its interpretation "
                "is not specified in this context."
            )

        return explanation

    def _explain_impact(
        self,
        incident: dict,
        analysis: dict | None,
        evidence: list[dict],
        signals: list[dict],
    ) -> str:
        recorded_impact = None

        if isinstance(analysis, dict):
            recorded_impact = self._clean_text(analysis.get("impact"))

        if recorded_impact:
            return recorded_impact

        severity = (
            self._clean_text(incident.get("severity")) or "unknown severity"
        )

        return (
            "Operational impact cannot be quantified from the available context. "
            f"The incident is marked {severity}, "
            f"with {len(evidence)} evidence records and {len(signals)} signals. "
            "These counts do not establish affected-user or business impact."
        )

    def _extract_recommendations(self, analysis: dict | None) -> list[str]:
        """Return existing RCA recommendations as a normalized list."""

        if not isinstance(analysis, dict):
            return []

        recommendations = analysis.get("recommendations")

        if isinstance(recommendations, str):
            items = recommendations.splitlines()
        elif isinstance(recommendations, list):
            items = recommendations
        else:
            return []

        cleaned = []
        seen = set()

        for item in items:
            text = self._clean_text(item)

            if text and text not in seen:
                cleaned.append(text)
                seen.add(text)

        return cleaned

    def _generate_investigation_guidance(
        self,
        evidence: list[dict],
        signals: list[dict],
        analysis: dict | None,
    ) -> list[str]:
        """Generate read-only investigation steps from recorded context."""

        guidance = []
        layers = set()
        event_types = set()
        signal_types = set()

        for item in evidence:
            if not isinstance(item, dict):
                continue

            layer = self._clean_text(item.get("layer"))
            event_type = self._clean_text(item.get("event_type"))

            if layer:
                layers.add(layer)

            if event_type:
                event_types.add(event_type)

        for signal in signals:
            if not isinstance(signal, dict):
                continue

            signal_type = self._clean_text(signal.get("signal_type"))

            if signal_type:
                signal_types.add(signal_type)

        if layers:
            guidance.append(
                "Review the linked evidence grouped by these recorded layers: "
                + ", ".join(sorted(layers))
                + "."
            )

        if event_types:
            guidance.append(
                "Compare the timestamps and details of these recorded event types: "
                + ", ".join(sorted(event_types))
                + "."
            )

        if signal_types:
            guidance.append(
                "Compare the correlated signal timestamps and values for: "
                + ", ".join(sorted(signal_types))
                + "."
            )

        if not isinstance(analysis, dict):
            guidance.append(
                "Run root-cause analysis after confirming that relevant diagnostic "
                "evidence has been linked to the incident."
            )
        elif not self._extract_recommendations(analysis):
            guidance.append(
                "Review the available evidence and signals before defining "
                "remediation steps; no RCA recommendations were recorded."
            )

        if not evidence and not signals:
            guidance.append(
                "Collect and link relevant application, database, infrastructure, "
                "and deployment diagnostics for the incident window."
            )

        if not guidance:
            guidance.append(
                "Review the incident timeline and verify that the linked evidence "
                "supports the current investigation findings."
            )

        return guidance

    def _identify_uncertainty(self, context: dict) -> list[str]:
        uncertainty = []

        analysis = context.get("latest_analysis")

        if not isinstance(analysis, dict):
            uncertainty.append("No root-cause analysis is available.")

        if not context.get("evidence"):
            uncertainty.append("No linked evidence records are available.")

        if not context.get("signals"):
            uncertainty.append("No correlated incident signals are available.")

        truncation = context.get("truncation", {})

        if isinstance(truncation, dict):
            for key, description in (
                ("evidence", "Evidence records were truncated."),
                ("signals", "Incident signals were truncated."),
                ("conversation_history", "Conversation history was truncated."),
            ):
                if truncation.get(key):
                    uncertainty.append(description)

        if not uncertainty:
            uncertainty.append(
                "The response is based only on the investigation context provided."
            )

        return uncertainty
