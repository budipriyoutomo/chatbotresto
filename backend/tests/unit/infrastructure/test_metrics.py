"""E5-S5: sink metrik sementara — counter jadi baris log terstruktur sampai E7-S1."""

from __future__ import annotations

import logging

import pytest

from app.application.ports.metrics import AI_FAILURE, REPLY_LATENCY_MS, NullMetricsSink
from app.infrastructure.observability.metrics import LoggingMetricsSink


class TestLoggingMetricsSink:
    def test_writes_one_parseable_line_per_increment(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        with caplog.at_level(logging.WARNING, logger="app.metrics"):
            LoggingMetricsSink().increment(AI_FAILURE, tenant_id="t-1", outlet_id="o-1")

        assert len(caplog.records) == 1
        message = caplog.records[0].getMessage()
        assert f"metric={AI_FAILURE}" in message
        assert "value=1" in message
        assert "tenant_id=t-1" in message
        assert "outlet_id=o-1" in message

    def test_tags_are_ordered_so_the_same_event_always_renders_the_same_way(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        with caplog.at_level(logging.WARNING, logger="app.metrics"):
            LoggingMetricsSink().increment(AI_FAILURE, outlet_id="o-1", tenant_id="t-1")
            LoggingMetricsSink().increment(AI_FAILURE, tenant_id="t-1", outlet_id="o-1")

        first, second = (record.getMessage() for record in caplog.records)
        assert first == second

    def test_works_without_tags(self, caplog: pytest.LogCaptureFixture) -> None:
        with caplog.at_level(logging.WARNING, logger="app.metrics"):
            LoggingMetricsSink().increment(AI_FAILURE)

        assert f"metric={AI_FAILURE}" in caplog.records[0].getMessage()


class TestObserve:
    """E7-S1: latensi butuh nilai, bukan hitungan (03 §9)."""

    def test_records_the_measured_value(self, caplog: pytest.LogCaptureFixture) -> None:
        with caplog.at_level(logging.INFO, logger="app.metrics"):
            LoggingMetricsSink().observe(REPLY_LATENCY_MS, 1234.0, outlet_id="o-1")

        message = caplog.records[0].getMessage()
        assert f"metric={REPLY_LATENCY_MS}" in message
        assert "value=1234" in message
        assert "outlet_id=o-1" in message

    def test_measurements_are_info_not_warning(self, caplog: pytest.LogCaptureFixture) -> None:
        """A latency reading is routine; only failures should page anyone."""
        with caplog.at_level(logging.DEBUG, logger="app.metrics"):
            LoggingMetricsSink().observe(REPLY_LATENCY_MS, 12.0)

        assert caplog.records[0].levelno == logging.INFO

    def test_null_sink_accepts_measurements_too(self) -> None:
        NullMetricsSink().observe(REPLY_LATENCY_MS, 12.0, outlet_id="o-1")  # must not raise
