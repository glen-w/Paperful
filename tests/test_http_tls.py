"""TLS env hygiene for outbound httpx clients."""

from __future__ import annotations

import os

import httpx


def test_client_ignores_missing_ssl_cert_file(monkeypatch):
    monkeypatch.setenv("SSL_CERT_FILE", "/nonexistent/paperful-test-ca.pem")
    from paperful.http import _prepare_tls, client

    _prepare_tls()
    assert "SSL_CERT_FILE" not in os.environ
    with client(retries=0, timeout=5.0) as _http:
        assert isinstance(_http, httpx.Client)


def test_prepare_tls_pops_missing_ca_after_ready(monkeypatch):
    """Later tests must still drop a stale CA path (CI suite order)."""
    import paperful.http as http_mod

    monkeypatch.setattr(http_mod, "_TLS_READY", True)
    monkeypatch.setenv("SSL_CERT_FILE", "/nonexistent/paperful-test-ca.pem")
    http_mod._prepare_tls()
    assert "SSL_CERT_FILE" not in os.environ