"""E7-S1: log terstruktur ber-context (03 §9, AGENTS §7 #6)."""

from __future__ import annotations

import json
import logging

import pytest

from app.infrastructure.observability.logging import (
    JsonLogFormatter,
    LogContextFilter,
    log_context,
)


def _render(record: logging.LogRecord) -> dict[str, object]:
    LogContextFilter().filter(record)
    payload = JsonLogFormatter().format(record)
    parsed: dict[str, object] = json.loads(payload)
    return parsed


def _record(message: str = "webhook accepted", **kw: object) -> logging.LogRecord:
    return logging.LogRecord(
        name=kw.pop("name", "app.test"),  # type: ignore[arg-type]
        level=kw.pop("level", logging.INFO),  # type: ignore[arg-type]
        pathname=__file__,
        lineno=1,
        msg=message,
        args=(),
        exc_info=None,
    )


class TestJsonLogFormatter:
    def test_emits_the_fields_an_aggregator_needs(self) -> None:
        rendered = _render(_record())

        assert rendered["level"] == "INFO"
        assert rendered["logger"] == "app.test"
        assert rendered["message"] == "webhook accepted"
        assert rendered["timestamp"]  # ISO-8601, parseable by Loki/CloudWatch

    def test_exception_details_are_kept_in_the_log_not_lost(self) -> None:
        try:
            raise ValueError("boom")
        except ValueError:
            record = logging.LogRecord(
                "app.test", logging.ERROR, __file__, 1, "failed", (), sys_exc_info()
            )

        rendered = _render(record)

        assert "ValueError: boom" in str(rendered["exception"])

    def test_output_is_a_single_line_so_one_event_is_one_log_entry(self) -> None:
        record = _record("baris satu\nbaris dua")

        assert "\n" not in JsonLogFormatter().format(record)


class TestLogContext:
    def test_tenant_and_outlet_ride_along_with_every_record(self) -> None:
        with log_context(tenant_id="t-1", outlet_id="o-1"):
            rendered = _render(_record())

        assert rendered["tenant_id"] == "t-1"
        assert rendered["outlet_id"] == "o-1"

    def test_context_is_absent_outside_the_block(self) -> None:
        with log_context(tenant_id="t-1"):
            pass

        rendered = _render(_record())

        assert "tenant_id" not in rendered

    def test_nested_context_restores_the_outer_values_on_exit(self) -> None:
        with log_context(tenant_id="outer"):
            with log_context(tenant_id="inner"):
                inner = _render(_record())
            outer = _render(_record())

        assert inner["tenant_id"] == "inner"
        assert outer["tenant_id"] == "outer"

    def test_a_failure_inside_the_block_still_restores_the_context(self) -> None:
        with pytest.raises(RuntimeError), log_context(tenant_id="t-1"):
            raise RuntimeError("pipeline blew up")

        assert "tenant_id" not in _render(_record())

    def test_none_values_are_not_emitted_as_null_noise(self) -> None:
        with log_context(tenant_id="t-1", outlet_id=None):
            rendered = _render(_record())

        assert rendered["tenant_id"] == "t-1"
        assert "outlet_id" not in rendered


def sys_exc_info() -> tuple[type[BaseException], BaseException, object]:
    import sys

    info = sys.exc_info()
    assert info[0] is not None
    return info  # type: ignore[return-value]
