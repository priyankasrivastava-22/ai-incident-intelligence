import uuid

from sqlalchemy.orm import Session

from backend.app.repositories.incident_signal_repository import (
    IncidentSignalRepository,
)


class IncidentSignalCorrelationService:
    """Group incident signals that occur within a time window."""

    def __init__(self, db: Session) -> None:
        self.signal_repository = IncidentSignalRepository(db)

    def correlate(
        self,
        incident_id: uuid.UUID,
        *,
        window_seconds: int = 60,
    ) -> list[dict]:
        """Return groups of signals occurring close together."""

        if not isinstance(incident_id, uuid.UUID):
            raise ValueError("incident_id must be a UUID")

        if (
            isinstance(window_seconds, bool)
            or not isinstance(window_seconds, int)
            or window_seconds <= 0
        ):
            raise ValueError(
                "window_seconds must be a positive integer"
            )

        signals = self.signal_repository.get_for_incident(incident_id)

        if len(signals) < 2:
            return []

        groups = []
        current_group = [signals[0]]
        group_start = signals[0].signal_time

        for signal in signals[1:]:
            difference = (
                signal.signal_time - group_start
            ).total_seconds()

            if difference <= window_seconds:
                current_group.append(signal)
            else:
                if len(current_group) >= 2:
                    groups.append(
                        self._build_group(current_group, window_seconds)
                    )

                current_group = [signal]
                group_start = signal.signal_time

        if len(current_group) >= 2:
            groups.append(
                self._build_group(current_group, window_seconds)
            )

        return groups

    @staticmethod
    def _build_group(signals: list, window_seconds: int) -> dict:
        """Build a structured result without combining incomparable scores."""

        signal_types = sorted({
            signal.signal_type for signal in signals
        })

        return {
            "start_time": signals[0].signal_time.isoformat(),
            "end_time": signals[-1].signal_time.isoformat(),
            "window_seconds": window_seconds,
            "signal_count": len(signals),
            "distinct_signal_type_count": len(signal_types),
            "signal_types": signal_types,
            "correlation_reasons": [
                "temporal_proximity",
                *(
                    ["multiple_signal_types"]
                    if len(signal_types) > 1
                    else []
                ),
            ],
            "signals": [
                {
                    "signal_id": str(signal.id),
                    "signal_type": signal.signal_type,
                    "signal_time": signal.signal_time.isoformat(),
                    "score": signal.score,
                    "baseline": signal.baseline,
                    "current_value": signal.current_value,
                    "threshold": signal.threshold,
                }
                for signal in signals
            ],
        }
