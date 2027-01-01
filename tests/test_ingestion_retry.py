from unittest.mock import Mock

import pytest
import requests

from src.ingestion import download_zero_key as ingestion


def response(content, text=""):
    result = Mock()
    result.content = content
    result.text = text
    return result


def test_seoul_sheet_retries_interrupted_body_without_redownloading_form(monkeypatch):
    form = response(b"form", '<form name="frmSheet"><input name="infId" value="OA-21275"></form>')
    csv = response(b"header,column\nvalue,1\n")
    post = Mock(side_effect=[form, requests.exceptions.ChunkedEncodingError("truncated body"), csv])
    sleeper = Mock()
    monkeypatch.setattr(ingestion.SESSION, "post", post)
    monkeypatch.setattr(ingestion.time, "sleep", sleeper)
    assert ingestion._fetch_seoul_sheet_bytes("OA-21275") == csv.content
    assert [call.args[0] for call in post.call_args_list] == [
        ingestion.SEOUL_SHEET_VIEW, ingestion.SEOUL_SHEET_CSV, ingestion.SEOUL_SHEET_CSV
    ]
    sleeper.assert_called_once_with(1)


def test_seoul_download_stops_after_bounded_retries_and_does_not_write_partial_file(monkeypatch, tmp_path):
    post = Mock(side_effect=requests.exceptions.ChunkedEncodingError("truncated body"))
    sleeper = Mock()
    monkeypatch.setattr(ingestion.SESSION, "post", post)
    monkeypatch.setattr(ingestion.time, "sleep", sleeper)
    dest = tmp_path / "uncommitted.csv"
    with pytest.raises(requests.exceptions.ChunkedEncodingError):
        ingestion._download_seoul_file("OA-21275", "1", "1", dest)
    assert post.call_count == 3
    assert [call.args[0] for call in sleeper.call_args_list] == [1, 2]
    assert not dest.exists()


def test_seoul_success_and_http_error_are_not_retried(monkeypatch):
    good = response(b"complete")
    error = response(b"bad")
    error.raise_for_status.side_effect = requests.exceptions.HTTPError("HTTP 403")
    post = Mock(side_effect=[good, error])
    sleeper = Mock()
    monkeypatch.setattr(ingestion.SESSION, "post", post)
    monkeypatch.setattr(ingestion.time, "sleep", sleeper)
    assert ingestion._post_complete("https://example.invalid") is good
    with pytest.raises(requests.exceptions.HTTPError):
        ingestion._post_complete("https://example.invalid")
    assert post.call_count == 2
    sleeper.assert_not_called()
