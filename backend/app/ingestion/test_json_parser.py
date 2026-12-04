from backend.app.ingestion.parser import LogParser
from backend.app.ingestion.parser_models import ParseStatus


parser = LogParser()


standard_log = (
    "2026-09-04 10:00:01 INFO "
    "Booking service started"
)

json_log = """
{
    "timestamp": "2026-09-04T10:00:02Z",
    "level": "ERROR",
    "service": "booking-api",
    "message": "Database connection failed",
    "host": "booking-01",
    "trace_id": "abc123"
}
"""

access_log = (
    '192.168.1.10 - - '
    '[04/Sep/2026:10:00:03 +0000] '
    '"GET /api/bookings HTTP/1.1" '
    '200 1245'
)


def test_parser_routing() -> None:
    standard_result = parser.parse_with_result(standard_log)
    json_result = parser.parse_with_result(json_log)
    access_result = parser.parse_with_result(access_log)

    print("\nSTANDARD:")
    print(standard_result)

    print("\nJSON:")
    print(json_result)

    print("\nACCESS:")
    print(access_result)

    assert standard_result.status == ParseStatus.PARSED
    assert json_result.status == ParseStatus.PARSED
    assert access_result.status == ParseStatus.PARSED

    assert standard_result.parsed_log is not None
    assert json_result.parsed_log is not None
    assert access_result.parsed_log is not None

    assert standard_result.parsed_log.message == "Booking service started"

    assert json_result.parsed_log.level == "ERROR"
    assert json_result.parsed_log.service == "booking-api"
    assert json_result.parsed_log.trace_id == "abc123"

    assert access_result.parsed_log.client_ip == "192.168.1.10"
    assert access_result.parsed_log.endpoint == "/api/bookings"
    assert access_result.parsed_log.status_code == 200



def test_json_parser_rejects_invalid_json() -> None:
    result = parser.parse_with_result(
        '{"timestamp": "2026-09-04T10:00:01Z", "level": "ERROR"'
    )

    assert result.status == ParseStatus.MALFORMED
    assert result.parsed_log is None
    assert result.error_message is not None
    assert "Invalid JSON" in result.error_message


def test_json_parser_rejects_missing_required_fields() -> None:
    result = parser.parse_with_result(
        '{"timestamp": "2026-09-04T10:00:01Z", "level": "ERROR"}'
    )

    assert result.status == ParseStatus.MALFORMED
    assert result.parsed_log is None
    assert "message" in result.error_message


def test_json_parser_rejects_invalid_timestamp() -> None:
    result = parser.parse_with_result(
        '{"timestamp": "not-a-timestamp", '
        '"level": "ERROR", "message": "Database failed"}'
    )

    assert result.status == ParseStatus.MALFORMED
    assert result.parsed_log is None
    assert "valid ISO-8601 timestamp" in result.error_message


def test_json_parser_rejects_invalid_field_types() -> None:
    result = parser.parse_with_result(
        '{"timestamp": "2026-09-04T10:00:01Z", '
        '"level": 500, "message": "Database failed"}'
    )

    assert result.status == ParseStatus.MALFORMED
    assert result.parsed_log is None
    assert "level" in result.error_message



def test_json_parser_identifies_unrecognized_json_array() -> None:
    result = parser.parse_with_result(
        '["2026-09-04T10:00:01Z", "ERROR", "Database failed"]'
    )

    assert result.status == ParseStatus.UNKNOWN_FORMAT
    assert result.parsed_log is None


if __name__ == "__main__":
    test_parser_routing()


def test_standard_parser_rejects_invalid_timestamp() -> None:
    result = parser.parse_with_result(
        "2026-13-04 10:00:01 ERROR Database connection failed"
    )

    assert result.status == ParseStatus.PARSER_ERROR
    assert result.parsed_log is None
    assert result.error_message is not None


def test_standard_parser_rejects_invalid_date_format() -> None:
    result = parser.parse_with_result(
        "2026/09/04 10:00:01 ERROR Database connection failed"
    )

    assert result.status == ParseStatus.UNKNOWN_FORMAT
    assert result.parsed_log is None


def test_standard_parser_handles_empty_line() -> None:
    result = parser.parse_with_result("   ")

    assert result.status == ParseStatus.UNKNOWN_FORMAT
    assert result.parsed_log is None



def test_json_parser_rejects_invalid_optional_field_types() -> None:
    invalid_cases = [
        ('"service": 123', "service"),
        ('"host": 123', "host"),
        ('"endpoint": 123', "endpoint"),
        ('"method": 123', "method"),
        ('"trace_id": 123', "trace_id"),
        ('"exception": 123', "exception"),
        ('"status_code": "500"', "status_code"),
        ('"response_time": "12.5"', "response_time"),
    ]

    for invalid_field, expected_field in invalid_cases:
        log = (
            '{"timestamp": "2026-09-04T10:00:01Z", '
            '"level": "ERROR", '
            '"message": "Database failed", '
            f'{invalid_field}'
            '}'
        )

        result = parser.parse_with_result(log)

        assert result.status == ParseStatus.MALFORMED
        assert result.parsed_log is None
        assert expected_field in result.error_message


def test_json_parser_preserves_timezone_offset() -> None:
    result = parser.parse_with_result(
        '{"timestamp": "2026-09-04T15:30:00+05:30", '
        '"level": "INFO", '
        '"message": "Booking service started"}'
    )

    assert result.status == ParseStatus.PARSED
    assert result.parsed_log is not None
    assert result.parsed_log.timestamp.utcoffset() is not None
    assert result.parsed_log.timestamp.utcoffset().total_seconds() == 19800


def test_json_parser_accepts_optional_http_fields() -> None:
    result = parser.parse_with_result(
        '{"timestamp": "2026-09-04T10:00:01Z", '
        '"level": "INFO", '
        '"message": "Request completed", '
        '"method": "GET", '
        '"endpoint": "/api/bookings", '
        '"status_code": 200, '
        '"response_time": 12.5}'
    )

    assert result.status == ParseStatus.PARSED
    assert result.parsed_log is not None
    assert result.parsed_log.method == "GET"
    assert result.parsed_log.endpoint == "/api/bookings"
    assert result.parsed_log.status_code == 200
    assert result.parsed_log.response_time == 12.5
