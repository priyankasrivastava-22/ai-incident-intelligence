
from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from backend.app.services.log_analytics_service import LogAnalyticsService


def test_search_logs_delegates_filters_and_pagination_to_repository():
    service = LogAnalyticsService(MagicMock())
    expected_events = [MagicMock(), MagicMock()]
    expected_results = (expected_events, 2)

    service.log_event_repository.search = MagicMock(
        return_value=expected_results
    )

    start_time = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)
    end_time = datetime(2026, 12, 4, 11, 0, tzinfo=timezone.utc)

    results = service.search_logs(
        service="booking-api",
        environment="production",
        level="error",
        status_code=500,
        start_time=start_time,
        end_time=end_time,
        trace_id="trace-001",
        search="database",
        page=2,
        page_size=10,
        sort_by="service",
        sort_order="asc",
    )

    assert results == expected_results

    service.log_event_repository.search.assert_called_once_with(
        service="booking-api",
        environment="production",
        level="error",
        status_code=500,
        start_time=start_time,
        end_time=end_time,
        trace_id="trace-001",
        search="database",
        page=2,
        page_size=10,
        sort_by="service",
        sort_order="asc",
    )


def test_search_logs_rejects_start_time_after_end_time():
    service = LogAnalyticsService(MagicMock())
    service.log_event_repository.search = MagicMock()

    start_time = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
    end_time = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)

    with pytest.raises(
        ValueError,
        match="start_time cannot be later than end_time",
    ):
        service.search_logs(
            start_time=start_time,
            end_time=end_time,
        )

    service.log_event_repository.search.assert_not_called()


def test_search_logs_accepts_only_start_time():
    service = LogAnalyticsService(MagicMock())
    expected_results = ([MagicMock()], 1)

    service.log_event_repository.search = MagicMock(
        return_value=expected_results
    )

    start_time = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)

    results = service.search_logs(start_time=start_time)

    assert results == expected_results

    service.log_event_repository.search.assert_called_once()


def test_search_logs_accepts_only_end_time():
    service = LogAnalyticsService(MagicMock())
    expected_results = ([MagicMock()], 1)

    service.log_event_repository.search = MagicMock(
        return_value=expected_results
    )

    end_time = datetime(2026, 12, 4, 11, 0, tzinfo=timezone.utc)

    results = service.search_logs(end_time=end_time)

    assert results == expected_results

    service.log_event_repository.search.assert_called_once()


def test_search_logs_rejects_page_less_than_one():
    service = LogAnalyticsService(MagicMock())
    service.log_event_repository.search = MagicMock()

    with pytest.raises(ValueError, match="page must be at least 1"):
        service.search_logs(page=0)

    service.log_event_repository.search.assert_not_called()


@pytest.mark.parametrize("page_size", [0, 101])
def test_search_logs_rejects_invalid_page_size(page_size):
    service = LogAnalyticsService(MagicMock())
    service.log_event_repository.search = MagicMock()

    with pytest.raises(
        ValueError,
        match="page_size must be between 1 and 100",
    ):
        service.search_logs(page_size=page_size)

    service.log_event_repository.search.assert_not_called()


def test_search_logs_rejects_invalid_sort_field():
    service = LogAnalyticsService(MagicMock())
    service.log_event_repository.search = MagicMock()

    with pytest.raises(ValueError, match="sort_by must be one of"):
        service.search_logs(sort_by="message")

    service.log_event_repository.search.assert_not_called()


def test_search_logs_rejects_invalid_sort_order():
    service = LogAnalyticsService(MagicMock())
    service.log_event_repository.search = MagicMock()

    with pytest.raises(
        ValueError,
        match="sort_order must be either 'asc' or 'desc'",
    ):
        service.search_logs(sort_order="random")

    service.log_event_repository.search.assert_not_called()


def test_search_logs_normalizes_sort_parameters():
    service = LogAnalyticsService(MagicMock())
    expected_results = ([], 0)

    service.log_event_repository.search = MagicMock(
        return_value=expected_results
    )

    results = service.search_logs(
        sort_by=" SERVICE ",
        sort_order=" ASC ",
    )

    assert results == expected_results

    service.log_event_repository.search.assert_called_once_with(
        service=None,
        environment=None,
        level=None,
        status_code=None,
        start_time=None,
        end_time=None,
        trace_id=None,
        search=None,
        page=1,
        page_size=20,
        sort_by="service",
        sort_order="asc",
    )



def test_get_error_summary_calculates_error_rate():
    service = LogAnalyticsService(MagicMock())
    service.log_event_repository.get_error_summary = MagicMock(
        return_value={
            "total_events": 100,
            "error_count": 15,
        }
    )

    result = service.get_error_summary(
        service="booking-api",
        environment="production",
    )

    assert result == {
        "total_events": 100,
        "error_count": 15,
        "error_rate": 15.0,
    }

    service.log_event_repository.get_error_summary.assert_called_once_with(
        start_time=None,
        end_time=None,
        service="booking-api",
        environment="production",
    )


def test_get_error_summary_handles_zero_events():
    service = LogAnalyticsService(MagicMock())
    service.log_event_repository.get_error_summary = MagicMock(
        return_value={
            "total_events": 0,
            "error_count": 0,
        }
    )

    result = service.get_error_summary()

    assert result == {
        "total_events": 0,
        "error_count": 0,
        "error_rate": 0.0,
    }


def test_get_error_summary_rejects_invalid_time_range():
    service = LogAnalyticsService(MagicMock())
    service.log_event_repository.get_error_summary = MagicMock()

    start_time = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
    end_time = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)

    with pytest.raises(
        ValueError,
        match="start_time cannot be later than end_time",
    ):
        service.get_error_summary(
            start_time=start_time,
            end_time=end_time,
        )

    service.log_event_repository.get_error_summary.assert_not_called()


def test_get_http_status_distribution_calculates_percentages():
    service = LogAnalyticsService(MagicMock())
    service.log_event_repository.get_http_status_distribution = MagicMock(
        return_value=[
            {"status_code": 200, "event_count": 70},
            {"status_code": 500, "event_count": 20},
            {"status_code": None, "event_count": 10},
        ]
    )

    result = service.get_http_status_distribution(
        environment="production",
    )

    assert result == [
        {
            "status_code": 200,
            "event_count": 70,
            "percentage": 70.0,
        },
        {
            "status_code": 500,
            "event_count": 20,
            "percentage": 20.0,
        },
        {
            "status_code": None,
            "event_count": 10,
            "percentage": 10.0,
        },
    ]

    service.log_event_repository.get_http_status_distribution.assert_called_once_with(
        start_time=None,
        end_time=None,
        service=None,
        environment="production",
    )


def test_get_http_status_distribution_handles_empty_results():
    service = LogAnalyticsService(MagicMock())
    service.log_event_repository.get_http_status_distribution = MagicMock(
        return_value=[]
    )

    result = service.get_http_status_distribution()

    assert result == []


def test_get_http_status_distribution_rejects_invalid_time_range():
    service = LogAnalyticsService(MagicMock())
    service.log_event_repository.get_http_status_distribution = MagicMock()

    start_time = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
    end_time = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)

    with pytest.raises(
        ValueError,
        match="start_time cannot be later than end_time",
    ):
        service.get_http_status_distribution(
            start_time=start_time,
            end_time=end_time,
        )

    service.log_event_repository.get_http_status_distribution.assert_not_called()


def test_get_service_error_statistics_calculates_error_rates():
    service = LogAnalyticsService(MagicMock())
    service.log_event_repository.get_service_error_statistics = MagicMock(
        return_value=[
            {
                "service": "booking-api",
                "total_events": 100,
                "error_count": 10,
            },
            {
                "service": "payment-api",
                "total_events": 50,
                "error_count": 5,
            },
        ]
    )

    result = service.get_service_error_statistics(
        environment="production",
    )

    assert result == [
        {
            "service": "booking-api",
            "total_events": 100,
            "error_count": 10,
            "error_rate": 10.0,
        },
        {
            "service": "payment-api",
            "total_events": 50,
            "error_count": 5,
            "error_rate": 10.0,
        },
    ]

    service.log_event_repository.get_service_error_statistics.assert_called_once_with(
        start_time=None,
        end_time=None,
        service=None,
        environment="production",
    )


def test_get_service_error_statistics_handles_zero_events():
    service = LogAnalyticsService(MagicMock())
    service.log_event_repository.get_service_error_statistics = MagicMock(
        return_value=[
            {
                "service": "booking-api",
                "total_events": 0,
                "error_count": 0,
            },
        ]
    )

    result = service.get_service_error_statistics()

    assert result == [
        {
            "service": "booking-api",
            "total_events": 0,
            "error_count": 0,
            "error_rate": 0.0,
        },
    ]


def test_get_service_error_statistics_rejects_invalid_time_range():
    service = LogAnalyticsService(MagicMock())
    service.log_event_repository.get_service_error_statistics = MagicMock()

    start_time = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
    end_time = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)

    with pytest.raises(
        ValueError,
        match="start_time cannot be later than end_time",
    ):
        service.get_service_error_statistics(
            start_time=start_time,
            end_time=end_time,
        )

    service.log_event_repository.get_service_error_statistics.assert_not_called()


def test_get_latency_summary_delegates_filters_to_repository():
    service = LogAnalyticsService(MagicMock())

    expected_result = {
        "event_count": 100,
        "response_time_count": 95,
        "average_latency": 125.5,
        "p95_latency": 250.0,
        "p99_latency": 400.0,
    }

    service.log_event_repository.get_latency_summary = MagicMock(
        return_value=expected_result
    )

    start_time = datetime(
        2026, 12, 4, 10, 0, tzinfo=timezone.utc
    )
    end_time = datetime(
        2026, 12, 4, 11, 0, tzinfo=timezone.utc
    )

    result = service.get_latency_summary(
        start_time=start_time,
        end_time=end_time,
        service="booking-api",
        environment="production",
    )

    assert result == expected_result

    service.log_event_repository.get_latency_summary.assert_called_once_with(
        start_time=start_time,
        end_time=end_time,
        service="booking-api",
        environment="production",
    )


def test_get_latency_summary_rejects_invalid_time_range():
    service = LogAnalyticsService(MagicMock())
    service.log_event_repository.get_latency_summary = MagicMock()

    start_time = datetime(
        2026, 12, 4, 12, 0, tzinfo=timezone.utc
    )
    end_time = datetime(
        2026, 12, 4, 10, 0, tzinfo=timezone.utc
    )

    with pytest.raises(
        ValueError,
        match="start_time cannot be later than end_time",
    ):
        service.get_latency_summary(
            start_time=start_time,
            end_time=end_time,
        )

    service.log_event_repository.get_latency_summary.assert_not_called()


def test_get_latency_timeseries_normalizes_interval_and_delegates():
    service = LogAnalyticsService(MagicMock())

    expected_result = [
        {
            "time_bucket": datetime(
                2026, 12, 4, 10, 0, tzinfo=timezone.utc
            ),
            "event_count": 20,
            "response_time_count": 18,
            "average_latency": 100.0,
            "p95_latency": 180.0,
            "p99_latency": 195.0,
        }
    ]

    service.log_event_repository.get_latency_timeseries = MagicMock(
        return_value=expected_result
    )

    result = service.get_latency_timeseries(
        interval=" HOUR ",
        service="booking-api",
        environment="production",
    )

    assert result == expected_result

    service.log_event_repository.get_latency_timeseries.assert_called_once_with(
        interval="hour",
        start_time=None,
        end_time=None,
        service="booking-api",
        environment="production",
    )


@pytest.mark.parametrize(
    "interval",
    ["minute", "hour", "day"],
)
def test_get_latency_timeseries_accepts_supported_intervals(interval):
    service = LogAnalyticsService(MagicMock())
    service.log_event_repository.get_latency_timeseries = MagicMock(
        return_value=[]
    )

    result = service.get_latency_timeseries(interval=interval)

    assert result == []

    service.log_event_repository.get_latency_timeseries.assert_called_once_with(
        interval=interval,
        start_time=None,
        end_time=None,
        service=None,
        environment=None,
    )


def test_get_latency_timeseries_rejects_unsupported_interval():
    service = LogAnalyticsService(MagicMock())
    service.log_event_repository.get_latency_timeseries = MagicMock()

    with pytest.raises(
        ValueError,
        match="interval must be one of",
    ):
        service.get_latency_timeseries(interval="week")

    service.log_event_repository.get_latency_timeseries.assert_not_called()


def test_get_latency_timeseries_rejects_invalid_time_range():
    service = LogAnalyticsService(MagicMock())
    service.log_event_repository.get_latency_timeseries = MagicMock()

    start_time = datetime(
        2026, 12, 4, 12, 0, tzinfo=timezone.utc
    )
    end_time = datetime(
        2026, 12, 4, 10, 0, tzinfo=timezone.utc
    )

    with pytest.raises(
        ValueError,
        match="start_time cannot be later than end_time",
    ):
        service.get_latency_timeseries(
            interval="hour",
            start_time=start_time,
            end_time=end_time,
        )

    service.log_event_repository.get_latency_timeseries.assert_not_called()
