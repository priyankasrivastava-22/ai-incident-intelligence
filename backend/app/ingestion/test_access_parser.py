import pytest

from backend.app.ingestion.parser_models import ParseStatus
from backend.app.ingestion.access_parser import AccessLogParser


parser = AccessLogParser()

access_log = (
    '192.168.1.10 - - '
    '[04/Sep/2026:10:00:03 +0000] '
    '"GET /api/bookings HTTP/1.1" '
    '200 1245'
)

result = parser.parse(access_log)

print(result)

if result.parsed_log:
    print("Client IP:", result.parsed_log.client_ip)
    print("Timestamp:", result.parsed_log.timestamp)
    print("Method:", result.parsed_log.method)
    print("Endpoint:", result.parsed_log.endpoint)
    print("HTTP Version:", result.parsed_log.http_version)
    print("Status:", result.parsed_log.status_code)
    print("Response Size:", result.parsed_log.response_size)


def test_access_parser_rejects_invalid_timestamp() -> None:
    invalid_log = (
        '192.168.1.10 - - '
        '[04/Sep/2026:25:00:03 +0000] '
        '"GET /api/bookings HTTP/1.1" '
        '200 1245'
    )

    result = parser.parse(invalid_log)

    assert result.status == ParseStatus.PARSER_ERROR
    assert result.parsed_log is None
    assert result.error_message is not None


def test_access_parser_rejects_invalid_structure() -> None:
    invalid_log = (
        '192.168.1.10 - - '
        '[04/Sep/2026:10:00:03 +0000] '
        '"GET /api/bookings" '
        '200 1245'
    )

    result = parser.parse(invalid_log)

    assert result.status == ParseStatus.UNKNOWN_FORMAT
    assert result.parsed_log is None


def test_access_parser_handles_unknown_response_size() -> None:
    log = (
        '192.168.1.10 - - '
        '[04/Sep/2026:10:00:03 +0000] '
        '"GET /api/bookings HTTP/1.1" '
        '200 -'
    )

    result = parser.parse(log)

    assert result.status == ParseStatus.PARSED
    assert result.parsed_log is not None
    assert result.parsed_log.response_size is None


def test_access_parser_maps_http_status_to_severity() -> None:
    test_cases = [
        (200, "INFO"),
        (404, "WARNING"),
        (500, "ERROR"),
    ]

    for status_code, expected_level in test_cases:
        log = (
            '192.168.1.10 - - '
            '[04/Sep/2026:10:00:03 +0000] '
            f'"GET /api/bookings HTTP/1.1" '
            f'{status_code} 1245'
        )

        result = parser.parse(log)

        assert result.status == ParseStatus.PARSED
        assert result.parsed_log is not None
        assert result.parsed_log.level == expected_level


def test_access_parser_rejects_empty_input() -> None:
    result = parser.parse("   ")

    assert result.status == ParseStatus.UNKNOWN_FORMAT
    assert result.parsed_log is None



def test_access_parser_preserves_timezone_offset() -> None:
    log = (
        '192.168.1.10 - - '
        '[04/Sep/2026:10:00:03 +0530] '
        '"GET /api/bookings HTTP/1.1" '
        '200 1245'
    )

    result = parser.parse(log)

    assert result.status == ParseStatus.PARSED
    assert result.parsed_log is not None
    assert result.parsed_log.timestamp.utcoffset() is not None
    assert result.parsed_log.timestamp.utcoffset().total_seconds() == 19800


def test_access_parser_rejects_missing_required_fields() -> None:
    invalid_logs = [
        (
            '192.168.1.10 - - '
            '[04/Sep/2026:10:00:03 +0000] '
            '"GET /api/bookings HTTP/1.1" '
            '200'
        ),
        (
            '192.168.1.10 - - '
            '[04/Sep/2026:10:00:03 +0000] '
            '"GET HTTP/1.1" '
            '200 1245'
        ),
        (
            '192.168.1.10 - - '
            '[04/Sep/2026:10:00:03 +0000] '
            '"GET /api/bookings HTTP/1.1" '
            'ABC 1245'
        ),
    ]

    for log in invalid_logs:
        result = parser.parse(log)

        assert result.status == ParseStatus.UNKNOWN_FORMAT
        assert result.parsed_log is None


def test_access_parser_preserves_utc_timezone() -> None:
    log = (
        '192.168.1.10 - - '
        '[04/Sep/2026:10:00:03 +0000] '
        '"GET /api/bookings HTTP/1.1" '
        '200 1245'
    )

    result = parser.parse(log)

    assert result.status == ParseStatus.PARSED
    assert result.parsed_log is not None
    assert result.parsed_log.timestamp.utcoffset().total_seconds() == 0
