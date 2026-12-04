import pytest
import asyncio
from io import BytesIO
from uuid import uuid4

from sqlalchemy import func, select
from starlette.datastructures import Headers, UploadFile

from backend.app.models.log_event import LogEvent
from backend.app.models.log_file import LogFile
from backend.app.models.normalized_evidence import NormalizedEvidence
from backend.app.models.user import User
from backend.app.services.ingestion_service import (IngestionValidationError, LogIngestionService,)

def create_test_user(db_session):
    user = User(
        email=f"ingestion-test-{uuid4().hex}@example.com",
        password_hash="test-password-hash",
        role="user",
    )
    db_session.add(user)
    db_session.flush()
    return user


def create_upload_file(content: bytes) -> UploadFile:
    return UploadFile(
        filename="ingestion-test.log",
        file=BytesIO(content),
        headers=Headers({"content-type": "text/plain"}),
    )


def test_ingestion_persists_500_event_batch_and_final_partial_batch(
    db_session,
):
    user = create_test_user(db_session)

    lines = [
        f"2026-09-04 10:00:{index % 60:02d} INFO Booking event {index}"
        for index in range(501)
    ]
    content = "\n".join(lines).encode("utf-8")

    upload = create_upload_file(content)

    service = LogIngestionService(db_session)

    log_file = asyncio.run(
        service.ingest_file(
            file=upload,
            service="booking-api",
            environment="test",
            uploaded_by=user.id,
        )
    )

    event_count = db_session.scalar(
        select(func.count()).select_from(LogEvent).where(
            LogEvent.log_file_id == log_file.id
        )
    )

    evidence_count = db_session.scalar(
        select(func.count()).select_from(NormalizedEvidence).where(
            NormalizedEvidence.log_event_id.in_(
                select(LogEvent.id).where(
                    LogEvent.log_file_id == log_file.id
                )
            )
        )
    )

    assert LogIngestionService.EVENT_BATCH_SIZE == 500
    assert log_file.processing_status == "completed"
    assert log_file.total_entries == 501
    assert log_file.total_lines == 501
    assert log_file.parsed_lines == 501
    assert log_file.skipped_lines == 0
    assert event_count == 501
    assert evidence_count == 501


def test_ingestion_normalizes_log_fields_and_parsing_statistics(
    db_session,
):
    user = create_test_user(db_session)

    content = "\n".join(
        [
            (
                "2026-09-04 10:00:01 ERROR Database connection failed "
                "build_id=build-123 deployment_id=deploy-456 trace_id=trace-789"
            ),
            "2026-09-04 10:00:02 INFO Booking service started",
            "this line does not match a supported log format",
        ]
    ).encode("utf-8")

    upload = create_upload_file(content)

    service = LogIngestionService(db_session)

    log_file = asyncio.run(
        service.ingest_file(
            file=upload,
            service="booking-api",
            environment="test",
            uploaded_by=user.id,
        )
    )

    events = db_session.scalars(
        select(LogEvent).where(
            LogEvent.log_file_id == log_file.id
        ).order_by(LogEvent.timestamp.asc())
    ).all()

    evidence = db_session.scalars(
        select(NormalizedEvidence).where(
            NormalizedEvidence.log_event_id == events[0].id
        )
    ).one()

    assert log_file.processing_status == "completed"
    assert log_file.total_entries == 2
    assert log_file.total_lines == 3
    assert log_file.parsed_lines == 2
    assert log_file.skipped_lines == 1
    assert log_file.unknown_format_lines == 1
    assert log_file.malformed_lines == 0
    assert log_file.parser_errors == 0

    assert len(events) == 2

    assert events[0].service == "booking-api"
    assert events[0].environment == "test"
    assert events[0].level == "ERROR"
    assert events[0].trace_id == "trace-789"

    assert evidence.source == "application_log"
    assert evidence.layer == "application"
    assert evidence.service == "booking-api"
    assert evidence.environment == "test"
    assert evidence.severity == "error"
    assert evidence.event_type == "failure"
    assert evidence.build_id == "build-123"
    assert evidence.deployment_id == "deploy-456"
    assert evidence.trace_id == "trace-789"
    assert evidence.status is None

def test_ingestion_accepts_empty_file(db_session):
    user = create_test_user(db_session)

    upload = create_upload_file(b"")

    service = LogIngestionService(db_session)

    log_file = asyncio.run(
        service.ingest_file(
            file=upload,
            service="booking-api",
            environment="test",
            uploaded_by=user.id,
        )
    )

    assert log_file.processing_status == "completed"
    assert log_file.file_size == 0
    assert log_file.total_entries == 0
    assert log_file.total_lines == 0
    assert log_file.parsed_lines == 0
    assert log_file.skipped_lines == 0


def test_ingestion_handles_invalid_utf8_bytes(db_session):
    user = create_test_user(db_session)

    content = (
        b"2026-09-04 10:00:01 ERROR Invalid "
        b"\xff byte in log message"
    )

    upload = create_upload_file(content)

    service = LogIngestionService(db_session)

    log_file = asyncio.run(
        service.ingest_file(
            file=upload,
            service="booking-api",
            environment="test",
            uploaded_by=user.id,
        )
    )

    event = db_session.scalars(
        select(LogEvent).where(
            LogEvent.log_file_id == log_file.id
        )
    ).one()

    assert log_file.processing_status == "completed"
    assert log_file.total_entries == 1
    assert log_file.parsed_lines == 1
    assert "\ufffd" in event.message


def test_ingestion_handles_log_line_split_across_chunks(db_session):
    user = create_test_user(db_session)

    content = (
        b"2026-09-04 10:00:01 ERROR Database connection failed\n"
        b"2026-09-04 10:00:02 INFO Booking service started"
    )

    upload = create_upload_file(content)

    service = LogIngestionService(db_session)

    # Use small chunks to force log lines to span multiple reads.
    service.CHUNK_SIZE = 17

    log_file = asyncio.run(
        service.ingest_file(
            file=upload,
            service="booking-api",
            environment="test",
            uploaded_by=user.id,
        )
    )

    events = db_session.scalars(
        select(LogEvent).where(
            LogEvent.log_file_id == log_file.id
        ).order_by(LogEvent.timestamp.asc())
    ).all()

    assert log_file.processing_status == "completed"
    assert log_file.total_entries == 2
    assert log_file.total_lines == 2
    assert log_file.parsed_lines == 2

    assert len(events) == 2
    assert events[0].message == "Database connection failed"
    assert events[1].message == "Booking service started"


def test_ingestion_rejects_file_exceeding_size_limit(db_session):
    user = create_test_user(db_session)

    oversized_content = (
        b"A" * (LogIngestionService.MAX_FILE_SIZE + 1)
    )

    upload = create_upload_file(oversized_content)

    service = LogIngestionService(db_session)

    with pytest.raises(
        IngestionValidationError,
        match="File size exceeds the 10 MB limit",
    ):
        asyncio.run(
            service.ingest_file(
                file=upload,
                service="booking-api",
                environment="test",
                uploaded_by=user.id,
            )
        )

    remaining_log_files = db_session.scalar(
        select(func.count()).select_from(LogFile)
    )

    remaining_events = db_session.scalar(
        select(func.count()).select_from(LogEvent)
    )

    remaining_evidence = db_session.scalar(
        select(func.count()).select_from(NormalizedEvidence)
    )

    assert remaining_log_files == 0
    assert remaining_events == 0
    assert remaining_evidence == 0


def test_manual_ingestion_rejects_content_exceeding_size_limit(
    db_session,
):
    user = create_test_user(db_session)

    oversized_content = (
        "A" * (LogIngestionService.MAX_MANUAL_LOG_SIZE + 1)
    )

    service = LogIngestionService(db_session)

    with pytest.raises(
        IngestionValidationError,
        match="Manual log content exceeds the 5 MB limit",
    ):
        service.ingest_manual_log(
            service="booking-api",
            environment="test",
            content=oversized_content,
            uploaded_by=user.id,
        )

    remaining_log_files = db_session.scalar(
        select(func.count()).select_from(LogFile)
    )

    remaining_events = db_session.scalar(
        select(func.count()).select_from(LogEvent)
    )

    remaining_evidence = db_session.scalar(
        select(func.count()).select_from(NormalizedEvidence)
    )

    assert remaining_log_files == 0
    assert remaining_events == 0
    assert remaining_evidence == 0



def test_ingestion_rolls_back_when_normalization_fails_after_event_flush(
    db_session,
    monkeypatch,
):
    user = create_test_user(db_session)

    upload = create_upload_file(
        b"2026-09-04 10:00:01 ERROR Database connection failed"
    )

    service = LogIngestionService(db_session)

    def fail_normalization(*args, **kwargs):
        raise RuntimeError("Simulated normalization failure")

    monkeypatch.setattr(
        service.normalization_service,
        "normalize_log_event",
        fail_normalization,
    )

    with pytest.raises(
        IngestionValidationError,
        match="Log file processing failed",
    ):
        asyncio.run(
            service.ingest_file(
                file=upload,
                service="booking-api",
                environment="test",
                uploaded_by=user.id,
            )
        )

    remaining_log_files = db_session.scalar(
        select(func.count()).select_from(LogFile)
    )

    remaining_events = db_session.scalar(
        select(func.count()).select_from(LogEvent)
    )

    remaining_evidence = db_session.scalar(
        select(func.count()).select_from(NormalizedEvidence)
    )

    assert remaining_log_files == 0
    assert remaining_events == 0
    assert remaining_evidence == 0

