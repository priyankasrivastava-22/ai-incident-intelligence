import re
import uuid

from sqlalchemy.orm import Session

from backend.app.models.ai_analysis import AIAnalysis
from backend.app.models.incident import Incident
from backend.app.repositories.incident_evidence_repository import IncidentEvidenceRepository
from backend.app.repositories.incident_signal_repository import IncidentSignalRepository


class RootCauseAnalysisService:
    """Generate explainable, evidence-based root-cause candidates."""

    MODEL_VERSION = "heuristic-rules-v1"

    CAUSE_RULES = {
        "deployment_regression": {
            "label": "Possible deployment or release regression",
            "layers": ("deployment", "release", "cicd", "ci_cd"),
            "event_types": ("deployment", "release", "rollback", "build"),
            "sources": ("deployment", "release", "pipeline", "ci/cd"),
            "keywords": (
                "deployment", "deployed", "release", "rollback",
                "build failed", "new version", "version change",
                "configuration change",
            ),
            "recommendations": [
                "Compare the incident start time with recent deployments and configuration changes.",
                "Review the affected build and deployment pipeline logs.",
                "If a recent release is strongly implicated, consider the established rollback procedure.",
            ],
        },
        "database_failure": {
            "label": "Possible database failure",
            "layers": ("database", "db", "data"),
            "event_types": ("database", "db", "query", "connection", "deadlock"),
            "sources": ("database", "postgres", "mysql", "sql"),
            "keywords": (
                "database", "postgres", "postgresql", "mysql", "sql",
                "connection pool", "connection refused", "deadlock",
                "query timeout", "too many connections",
            ),
            "recommendations": [
                "Check database availability, connection-pool saturation, and database error logs.",
                "Inspect slow queries, locks, deadlocks, and recent schema changes.",
                "Verify database connectivity from the affected application service.",
            ],
        },
        "application_failure": {
            "label": "Possible application failure",
            "layers": ("application", "app", "backend", "api", "service"),
            "event_types": ("exception", "error", "crash", "http_5xx", "application_error"),
            "sources": ("application", "app", "backend", "api"),
            "keywords": (
                "exception", "traceback", "unhandled", "application error",
                "internal server error", "http 500", "http 502",
                "http 503", "http 504", "nullpointer", "stack trace",
            ),
            "recommendations": [
                "Inspect application exceptions and stack traces around the incident start time.",
                "Check affected API endpoints and recent application changes.",
                "Compare error rates across affected and unaffected services.",
            ],
        },
        "infrastructure_failure": {
            "label": "Possible infrastructure failure",
            "layers": ("infrastructure", "infra", "network", "host", "system", "server"),
            "event_types": ("resource_exhaustion", "host_failure", "network_error", "timeout"),
            "sources": ("system", "host", "infrastructure", "network", "server"),
            "keywords": (
                "out of memory", "oom", "memory exhausted", "disk full",
                "cpu saturation", "connection reset", "network unreachable",
                "host unavailable", "node failure", "resource exhausted",
            ),
            "recommendations": [
                "Review host health, CPU, memory, disk, and network metrics.",
                "Check infrastructure and operating-system logs for resource exhaustion or host failures.",
                "Compare the affected host with healthy hosts in the same environment.",
            ],
        },
    }

    def __init__(self, db: Session) -> None:
        self.db = db
        self.evidence_repository = IncidentEvidenceRepository(db)
        self.signal_repository = IncidentSignalRepository(db)

    @staticmethod
    def _normalize_incident_id(incident_id: uuid.UUID) -> uuid.UUID:
        if isinstance(incident_id, bool):
            raise ValueError("incident_id must be a valid UUID")
        try:
            return incident_id if isinstance(incident_id, uuid.UUID) else uuid.UUID(str(incident_id))
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValueError("incident_id must be a valid UUID") from exc

    @staticmethod
    def _contains_any(value: str, terms: tuple[str, ...]) -> bool:
        """Match complete tokens, token sequences, and camel-case terms."""

        normalized_value = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", value)
        value_tokens = re.findall(r"[a-z0-9]+", normalized_value.lower())

        if not value_tokens:
            return False

        for term in terms:
            term_tokens = re.findall(r"[a-z0-9]+", term.lower())

            if not term_tokens:
                continue

            term_length = len(term_tokens)
            combined_term = "".join(term_tokens)

            for index in range(len(value_tokens)):
                for end in range(index + 1, len(value_tokens) + 1):
                    matched_tokens = value_tokens[index:end]

                    if matched_tokens == term_tokens:
                        return True

                    if "".join(matched_tokens) == combined_term:
                        return True

        return False

    def analyze(self, incident_id: uuid.UUID) -> dict:
        incident_id = self._normalize_incident_id(incident_id)

        incident = self.db.get(Incident, incident_id)
        if incident is None:
            raise ValueError(f"Incident not found: {incident_id}")

        evidence = self.evidence_repository.get_for_incident(incident_id)
        signals = self.signal_repository.get_for_incident(incident_id)

        candidates = {
            cause: {
                "cause": cause,
                "label": rule["label"],
                "score": 0.0,
                "evidence_ids": set(),
                "signal_ids": set(),
                "reasons": set(),
                "recommendations": rule["recommendations"],
            }
            for cause, rule in self.CAUSE_RULES.items()
        }

        for item in evidence:
            layer = (item.layer or "").lower()
            event_type = (item.event_type or "").lower()
            source = (item.source or "").lower()
            message = item.message or ""
            searchable = " ".join((layer, event_type, source, message))
            severity = (item.severity or "").lower()

            for cause, rule in self.CAUSE_RULES.items():
                candidate = candidates[cause]
                points = 0.0
                reasons = []

                if self._contains_any(layer, rule["layers"]):
                    points += 3.0
                    reasons.append(f"Evidence layer matched: {item.layer}")

                if self._contains_any(event_type, rule["event_types"]):
                    points += 2.0
                    reasons.append(f"Event type matched: {item.event_type}")

                if self._contains_any(source, rule["sources"]):
                    points += 1.0
                    reasons.append(f"Evidence source matched: {item.source}")

                if self._contains_any(message, rule["keywords"]):
                    points += 1.0
                    reasons.append("Evidence message contains a relevant diagnostic keyword")

                if points:
                    if severity == "critical":
                        points *= 1.5
                    elif severity == "error":
                        points *= 1.25

                    candidate["score"] += points
                    candidate["evidence_ids"].add(str(item.id))
                    candidate["reasons"].update(reasons)

            # Identifiers provide context, but do not independently prove a cause.
            if item.deployment_id or item.build_id:
                deployment_text = searchable
                if self._contains_any(
                    deployment_text,
                    ("deployment", "deployed", "release", "rollback", "build"),
                ):
                    candidate = candidates["deployment_regression"]
                    candidate["score"] += 0.5
                    candidate["evidence_ids"].add(str(item.id))
                    candidate["reasons"].add(
                        "Deployment or build identifier is present alongside deployment-related evidence"
                    )

        signal_cause_terms = {
            "deployment_regression": ("deployment", "release", "rollback", "build"),
            "database_failure": ("database", "db", "sql", "connection_pool"),
            "application_failure": ("http_5xx", "application", "exception", "error_rate"),
            "infrastructure_failure": ("infrastructure", "host", "network", "resource", "timeout"),
        }

        for signal in signals:
            signal_type = (signal.signal_type or "").lower()

            for cause, terms in signal_cause_terms.items():
                if self._contains_any(signal_type, terms):
                    candidate = candidates[cause]
                    candidate["score"] += 2.0
                    candidate["signal_ids"].add(str(signal.id))
                    candidate["reasons"].add(
                        f"Correlated incident signal matched: {signal.signal_type}"
                    )

        ranked = sorted(
            (candidate for candidate in candidates.values() if candidate["score"] > 0),
            key=lambda item: (-item["score"], item["cause"]),
        )

        total_score = sum(item["score"] for item in ranked)

        for candidate in ranked:
            candidate["heuristic_confidence"] = (
                round(candidate["score"] / total_score, 4)
                if total_score
                else 0.0
            )
            candidate["evidence_ids"] = sorted(candidate["evidence_ids"])
            candidate["signal_ids"] = sorted(candidate["signal_ids"])
            candidate["reasons"] = sorted(candidate["reasons"])
            candidate.pop("score")

        if ranked:
            best = ranked[0]
            root_cause = best["label"]
            confidence = best["heuristic_confidence"]
            recommendations = best["recommendations"]
            summary = (
                f"Top root-cause candidate: {root_cause}. "
                f"Ranked using {len(evidence)} evidence records and "
                f"{len(signals)} incident signals. "
                "The confidence value is a relative heuristic score, not a probability."
            )
        else:
            root_cause = None
            confidence = 0.0
            recommendations = [
                "Collect application, database, infrastructure, and deployment logs around the incident window.",
                "Verify that relevant evidence has been normalized and linked to this incident.",
                "Run the analysis again after additional diagnostic evidence is available.",
            ]
            summary = (
                "Insufficient diagnostic evidence to identify a supported root-cause candidate."
            )

        impact = (
            f"Incident severity: {incident.severity}; "
            f"status: {incident.status}; "
            f"affected service: {incident.service}; "
            f"environment: {incident.environment}; "
            f"evidence records: {len(evidence)}; "
            f"correlated signals: {len(signals)}."
        )

        analysis = AIAnalysis(
            incident_id=incident_id,
            summary=summary,
            root_cause=root_cause,
            confidence=confidence,
            impact=impact,
            recommendations="\n".join(recommendations),
            model=self.MODEL_VERSION,
        )
        self.db.add(analysis)

        # Do not overwrite a root cause that has already been recorded.
        if root_cause and not incident.root_cause:
            incident.root_cause = root_cause
            incident.confidence = confidence

        # Flush assigns database-generated values without committing the transaction.
        self.db.flush()

        return {
            "analysis_id": str(analysis.id),
            "incident_id": str(incident_id),
            "summary": summary,
            "root_cause": root_cause,
            "confidence": confidence,
            "confidence_type": "relative_heuristic_score",
            "impact": impact,
            "recommendations": recommendations,
            "evidence_count": len(evidence),
            "signal_count": len(signals),
            "candidates": ranked,
            "model": self.MODEL_VERSION,
        }
