"""Environment checks for first-run and operator diagnostics."""

from __future__ import annotations

import json
import os
import re
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from .config import Config
from .zot import zotero_local_label

if TYPE_CHECKING:
    from .zot import ZoteroLocal

Status = str  # green | amber | red
_ZOTERO_CHECK = "Zotero :23119"
_MENDELEY_CHECK = "Mendeley API"
_ENDNOTE_CHECK = "EndNote library"
_LIBRARY_CHECKS = {_ZOTERO_CHECK, _MENDELEY_CHECK, _ENDNOTE_CHECK}


@dataclass
class Check:
    name: str
    status: Status
    detail: str
    code: str = ""


def zotero_failure_code(exc: BaseException) -> str:
    """Diagnosis code for a failed local-API ping."""
    msg = str(exc).lower()
    if "local api is disabled" in msg or "allow other applications" in msg:
        return "zotero_api_off"
    if "400" in msg and "host" in msg:
        return "zotero_bad_host"
    if any(
        token in msg
        for token in ("nodename", "name or service not known", "name resolution")
    ):
        return "zotero_host_unresolved"
    return "zotero_down"


def in_docker() -> bool:
    """True when running inside a container (Compose image or similar)."""
    return Path("/.dockerenv").exists()


def remediation_text(
    check: Check, cfg: Config, *, docker: bool | None = None
) -> str | None:
    """Human steps to green a non-green check, or None if nothing actionable."""
    if check.status == "green":
        return None
    if docker is None:
        docker = in_docker()
    cfg_hint = str(cfg.config_path) if cfg.config_path else "config.toml"
    host = " on the host (not inside this container)" if docker else ""
    data_hint = (
        " Use the same PAPERFUL_DATA / state dir this container mounts."
        if docker
        else ""
    )

    if check.name == _ZOTERO_CHECK:
        code = (check.code or "").strip() or "zotero_down"
        if code == "zotero_api_off":
            return (
                "Settings → Advanced → enable “Allow other applications on this "
                "computer to communicate with Zotero”.\n"
                "See docs/zotero.md, then continue."
            )
        if code == "zotero_host_unresolved":
            configured = (
                os.environ.get("PAPERFUL_ZOTERO_HOST", "").strip()
                or "the configured host"
            )
            return (
                f"1. {configured} does not resolve on this machine. Unset "
                "PAPERFUL_ZOTERO_HOST when running outside Docker.\n"
                "2. The Host header is always localhost:23119. See docs/zotero.md, then continue."
            )
        if code == "zotero_bad_host":
            return (
                f"1. Start Zotero{host}.\n"
                "2. Host Zotero must be running on this machine. The Host header "
                "is always localhost:23119; PAPERFUL_ZOTERO_HOST is only the TCP "
                "address. See docs/zotero.md.\n"
                "3. Settings → Advanced → enable the local API, then continue."
            )
        # zotero_down (and any unknown code): connection refused / unreachable
        lines = [
            "1. The local mirror does not need Zotero. "
            f"This check is the live library, which is not reachable{host}."
        ]
        if os.environ.get("PAPERFUL_ZOTERO_HOST", "").strip():
            lines.append(
                "2. Host Zotero must be running on this machine. The Host header "
                "is always localhost:23119; PAPERFUL_ZOTERO_HOST is only the TCP "
                "address. See docs/zotero.md."
            )
            lines.append(
                "3. Settings → Advanced → enable the local API, then continue."
            )
        else:
            lines.append(
                "2. Settings → Advanced → enable the local API, then continue."
            )
        return "\n".join(lines)
    if check.name == _MENDELEY_CHECK:
        return (
            "1. Register an app at https://dev.mendeley.com/myapps.html "
            "(redirect http://127.0.0.1:8765/callback, Authorization code flow).\n"
            "2. Set [mendeley] client_id / client_secret (or PAPERFUL_MENDELEY_CLIENT_*).\n"
            "3. Run: paperful session login mendeley"
        )
    if check.name == _ENDNOTE_CHECK:
        return (
            'Set [endnote] library = "/path/to/Library.enl". The matching '
            ".Data folder (with sdb/sdb.eni and PDF/) must sit beside it. "
            "If EndNote is open and the database is locked, close it or let "
            "Paperful copy the file."
        )
    if check.name == "Write API":
        return (
            "Zotero 7–9 is download-only here. Upgrade to Zotero 10+ for attach, "
            "fix-metadata --apply, and dedupe --apply, or keep fetching to disk."
        )
    if check.name == "email":
        return (
            f'Edit {cfg_hint}: set email = "you@example.org" '
            "(Unpaywall will not be called without it; polite-pool APIs need it), "
            "save, then continue."
        )
    if check.name in ("out_dir", "state_dir"):
        path = cfg.out_dir if check.name == "out_dir" else cfg.state_dir
        return (
            f"{check.name} is not writable at {path}.\n"
            "Fix ownership/permissions on the data dir"
            + (" (PAPERFUL_DATA mount)" if docker else "")
            + ", then continue."
        )
    if check.name == "EZProxy session":
        cmd = "uv run paperful session login ezproxy"
        extra = ""
        if check.code == "ezproxy_cas_only":
            extra = (
                " Wait until a publisher page loads through the proxy "
                "(URL should include your idm.oclc.org host), then press Enter."
            )
        return (
            f"Run{host}: {cmd}\n"
            f"(system Chrome/Edge when available — campus SSO).{data_hint}\n"
            f"{extra}".rstrip()
            + ("\n" if extra else "")
            + "When the vault is saved, continue here to re-check."
        )
    if check.name == "Scholar session":
        cmd = "uv run paperful session login scholar"
        return (
            f"Run{host}: {cmd}\n"
            f"(system Chrome/Edge when available; solve CAPTCHA there)."
            f"{data_hint}\n"
            "When the vault is saved, continue here to re-check."
        )
    if check.name == "pdftotext":
        if docker:
            return (
                "This image should ship Poppler. Rebuild the image "
                "(docker compose build) or install poppler-utils in a custom image."
            )
        return (
            "Install Poppler so pdftotext is on PATH (e.g. brew install poppler / "
            "apt install poppler-utils). pypdf remains the fallback."
        )
    if check.name == "ocrmypdf":
        if docker:
            return (
                "This image should ship OCRmyPDF. Rebuild the image "
                "(docker compose build) or install ocrmypdf and tesseract-ocr-eng "
                "in a custom image."
            )
        return (
            "Install OCRmyPDF so scanned PDFs can gain a text layer "
            "(brew install ocrmypdf tesseract-lang / "
            "apt install ocrmypdf tesseract-ocr-eng). "
            "Then: paperful ocr -C … --apply"
        )
    if check.name == "pandoc":
        return (
            "Install Pandoc for optional factory citeproc "
            "(brew install pandoc / see https://pandoc.org). "
            "Missing Pandoc skips draft.styled.md; the canonical [@key] draft still ships."
        )
    if check.name == "vale":
        return (
            "Install Vale for optional peer-review house-style lint "
            "(brew install vale / see https://vale.sh). "
            "Set [peer_review].vale_config to your .vale.ini; Paperful does not run vale sync."
        )
    if check.name == "paperguard":
        return (
            "Install PaperGuard for optional peer-review --forensics "
            "(pipx install paperguard / see https://github.com/exergyleizhou-ux/PaperGuard). "
            "Paperful does not vendor detectors or fold PaperGuard scores into a grade."
        )
    if check.name == "Playwright":
        if "missing" in check.detail:
            return (
                "Run: uv sync\n"
                "Then retry session login (Chromium downloads on first login)."
            )
        return (
            "Chromium is not installed yet. Run:\n"
            "  uv run paperful session login ezproxy\n"
            "(or: uv run playwright install chromium), then continue."
        )
    if check.name == "rewrite":
        return (
            "Set [llm].enabled = true for rewrite areas other than style, "
            'or set [rewrite].areas = ["style"] for glossary/Vale swaps only. '
            "See docs/rewrite.md."
        )
    if check.name == "LLM":
        if docker and "unreachable" in (check.detail or "").lower():
            return (
                "Ollama must be running on the host (not inside this container).\n"
                "1. On the host: ollama serve  (Docker Desktop: default loopback "
                "is fine; Linux Engine: OLLAMA_HOST=0.0.0.0 ollama serve).\n"
                '2. Keep [llm].base_url = "http://127.0.0.1:11434" — Paperful '
                "rewrites loopback to host.docker.internal inside Compose "
                "(or set PAPERFUL_OLLAMA_HOST). See docs/llm.md#docker.\n"
                "3. ollama pull <model>, then continue."
            )
        return (
            f"Edit {cfg_hint} [llm]: start Ollama (ollama serve) and pull the model "
            '(ollama pull <model>), or set provider = "litellm" after '
            "`uv sync --extra llm` with keys in the environment. Then continue."
        )
    if check.name == "Camofox":
        if check.code == "camofox_protocol":
            return (
                "Camoufox’s Juggler protocol does not accept Playwright 1.65 "
                "downloadOptions.legacyInterceptor.\n"
                "In the camofox-browser install: npm install playwright-core@1.64.1 "
                "then restart npx @askjo/camofox-browser.\n"
                "See docs/camofox.md and daijro/camoufox#1103."
            )
        return (
            "Start the external camofox-browser server "
            "(npx @askjo/camofox-browser), set [camofox].base_url if needed, "
            "or set enabled = false. See docs/camofox.md."
        )
    if check.name == "GROBID":
        return (
            "Start the external GROBID server "
            "(docker run -p 8070:8070 lfoppiano/grobid:0.8.2), "
            "set [grobid].base_url if needed, or set enabled = false. "
            "See docs/grobid.md."
        )
    if check.name == "openxml-audit":
        return (
            "Install the optional Open XML SDK port for rewrite tracked.docx / "
            ".pptx / .odt: uv sync --extra openxml. Or set "
            "[rewrite].openxml_audit = false."
        )
    if check.name == "cite-nli":
        return (
            "Install the optional NLI extra for per-cite abstract entailment "
            "and opposite-verb flags: uv sync --extra cite-nli. "
            "Or set [cite_support].nli = false. It is not a better search of "
            "held PDF text."
        )
    if check.name == "binoculars":
        return (
            "Install Binoculars for peer-review --ai-model: uv pip install "
            '"binoculars @ git+https://github.com/ahans30/Binoculars.git". '
            "Or set [peer_review].ai_model = false."
        )
    if check.name == "browser-agent extra":
        if "not installed" in check.detail:
            return (
                "Run: uv sync --extra browser-agent (Python 3.11+), "
                "then `paperful session login scholar` before `run` / `recover`."
            )
        return (
            f'Edit {cfg_hint} [browser_agent]: model = "<14b+ tag>" '
            "(small models loop on publisher pages), then continue."
        )
    if check.name == "Docker paths":
        cfg_hint = str(cfg.config_path) if cfg.config_path else "config.toml"
        return (
            f'Edit {cfg_hint}: set out_dir = "out" and state_dir = "state" '
            "(relative to the config file / Compose /data mount). "
            "Avoid ~/… paths — they resolve to a different home inside the container."
        )
    if check.name == "Grey playbooks":
        return (
            f"Builtin grey-lit packs are incomplete. Check {cfg_hint} "
            "(grey_playbooks_builtin / grey_playbooks_dir) or update Paperful."
        )
    if check.name == "Mirror":
        return (
            "Flat PDFs are still beside collection folders. Run "
            "`paperful snapshot -C …` (or `--library`) to move them into "
            "item folders. `[mirror].pdfs` is all, lazy, or none."
        )
    if check.name == "ResearchGate request":
        return (
            "Opt-in [request].channels includes rg. Paperful only opens an existing "
            "ResearchGate publication URL in your system browser. Click Request "
            "full-text yourself (RG ToS). There is no vault click and no RG search. "
            "Items without a researchgate.net/publication URL are skipped."
        )
    if check.name == "Twenty":
        return (
            f"Edit {cfg_hint} [twenty]: enabled = true, base_url = your workspace "
            "(or TWENTY_BASE_URL), and set env TWENTY_API_KEY. Then: "
            "paperful twenty lookup -C … (dry-run) / --apply caches contacts. "
            "paperful twenty sync -C … --apply creates or enriches People. "
            "paperful twenty ocean-sync --apply walks one ocean subcollection. No mail."
        )
    if check.name == "SearXNG":
        return (
            f"Edit {cfg_hint} [searxng]: base_url = your instance root "
            "(or SEARXNG_BASE_URL). Needs GET /search?format=json. Then "
            "`paperful search` and Discover → Web. Never a default run source."
        )
    return None


def actionable_checks(
    checks: list[Check], cfg: Config, *, docker: bool | None = None
) -> list[tuple[Check, str]]:
    """Non-green checks that have remediation text, in doctor order."""
    if docker is None:
        docker = in_docker()
    out: list[tuple[Check, str]] = []
    for ch in checks:
        text = remediation_text(ch, cfg, docker=docker)
        if text:
            out.append((ch, text))
    return out


def _writable(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".paperful-write-test"
        probe.write_text("")
        probe.unlink()
        return True
    except OSError:
        return False


def _offline_ezproxy_session_check(cfg: Config, where: str) -> Check:
    """File-based EZProxy readiness: require a proxy-host ticket, not CAS-only."""
    from .cookies import ezproxy_cookie_status
    from .session import load_vault_cookies

    status = ezproxy_cookie_status(load_vault_cookies(cfg), cfg.ezproxy_base)
    if status == "proxy_ticket":
        return Check("EZProxy session", "green", f"proxy-host ticket ({where})")
    if status == "cas_only":
        return Check(
            "EZProxy session",
            "amber",
            f"CAS/IdP cookies only — no proxy ticket ({where}); "
            "run: paperful session login ezproxy and wait for the publisher page",
            code="ezproxy_cas_only",
        )
    return Check(
        "EZProxy session",
        "amber",
        f"no campus proxy cookies ({where}); run: paperful session login ezproxy",
        code="ezproxy_missing",
    )


def _probe_ezproxy_session_check(cfg: Config, where: str) -> Check:
    """Live EZProxy probe for doctor --probe (files already present).

    Fails fast on CAS-only / missing proxy-host ticket so a lucky SSO hop cannot
    paint the check green when the durable vault has no campus proxy cookie.
    """
    offline = _offline_ezproxy_session_check(cfg, where)
    if offline.code in {"ezproxy_cas_only", "ezproxy_missing"}:
        return offline

    from .pipeline import make_client
    from .session import BrowserSession
    from .sources import ezproxy as ez
    from .sources.base import Context

    browser = BrowserSession(cfg)
    client = make_client(cfg)
    ok = False
    detail = "probe failed"
    warn = None
    try:
        ok, detail = ez.session_ok(Context(config=cfg, client=client, browser=browser))
        warn = getattr(browser, "inject_warning", None)
    finally:
        try:
            client.close()
        except Exception:  # noqa: S110 -- best-effort cleanup; intentionally ignored
            pass
        try:
            browser.close()
        except Exception:  # noqa: S110 -- best-effort cleanup; intentionally ignored
            pass
    if ok and warn:
        return Check(
            "EZProxy session",
            "amber",
            f"{detail}; {warn}",
            code="ezproxy_inject",
        )
    if ok:
        return Check(
            "EZProxy session",
            "green",
            f"{detail} (proxy-host ticket)",
        )
    return Check(
        "EZProxy session",
        "amber",
        f"expired — {detail} ({where})",
        code="ezproxy_expired",
    )


def _probe_scholar_session_check(cfg: Config, where: str) -> Check:
    """Live Scholar probe for doctor --probe (files already present)."""
    from .pipeline import make_client
    from .session import BrowserSession
    from .sources import scholar as gs
    from .sources.base import Context

    browser = BrowserSession(cfg)
    client = make_client(cfg)
    try:
        ok, detail = gs.session_ok(Context(config=cfg, client=client, browser=browser))
    finally:
        try:
            client.close()
        except Exception:  # noqa: S110 -- best-effort cleanup; intentionally ignored
            pass
        try:
            browser.close()
        except Exception:  # noqa: S110 -- best-effort cleanup; intentionally ignored
            pass
    if ok:
        return Check("Scholar session", "green", detail)
    return Check(
        "Scholar session",
        "amber",
        f"expired — {detail} ({where})",
        code="scholar_expired",
    )


def run_checks(
    cfg: Config,
    zl: ZoteroLocal | None,
    ping: Callable[[], dict] | None = None,
    *,
    probe: bool = False,
) -> list[Check]:
    checks, info = _manager_checks(cfg, zl, ping)
    checks.extend(_disk_checks(cfg))
    checks.extend(_session_checks(cfg, probe=probe))
    checks.extend(_fetch_lane_checks(cfg))
    checks.extend(_tool_path_checks())
    checks.extend(_corpus_checks(cfg, zl, info))
    return checks


def _manager_checks(
    cfg: Config,
    zl: ZoteroLocal | None,
    ping: Callable[[], dict] | None,
) -> tuple[list[Check], dict | None]:
    checks: list[Check] = []
    info: dict | None = None
    manager = (cfg.manager or "zotero").strip().lower()
    if manager == "mendeley":
        checks.append(_mendeley_library_check(cfg))
        return checks, info
    if manager == "endnote":
        checks.append(_endnote_library_check(cfg))
        return checks, info
    zot_where = zotero_local_label()
    if zl is None:
        checks.append(Check(_ZOTERO_CHECK, "red", f"not checked ({zot_where})"))
        return checks, info
    try:
        info = ping() if ping else zl.ping()
        ver = info.get("zotero_version") or "?"
        checks.append(
            Check(
                _ZOTERO_CHECK,
                "green",
                f"reachable at {zot_where} (Zotero {ver})",
            )
        )
    except ConnectionError as exc:
        checks.append(
            Check(
                _ZOTERO_CHECK,
                "red",
                f"{zot_where}: {exc}",
                code=zotero_failure_code(exc),
            )
        )
    except Exception as exc:
        checks.append(
            Check(
                _ZOTERO_CHECK,
                "red",
                f"{zot_where} unreachable: {exc}",
                code=zotero_failure_code(exc),
            )
        )
    if info is not None:
        if info.get("supports_write"):
            checks.append(Check("Write API", "green", "yes (Zotero 10+)"))
        else:
            checks.append(
                Check(
                    "Write API",
                    "amber",
                    "no — attach, fix-metadata --apply, and dedupe --apply need Zotero 10+",
                    code="zotero_no_write",
                )
            )
    return checks, info


def _disk_checks(cfg: Config) -> list[Check]:
    checks: list[Check] = []
    if cfg.email.strip():
        checks.append(Check("email", "green", cfg.email))
    elif "unpaywall" in cfg.sources:
        checks.append(
            Check(
                "email",
                "red",
                "empty — Unpaywall is in sources and will not be called without an email",
                code="unpaywall_email",
            )
        )
    else:
        checks.append(
            Check(
                "email",
                "amber",
                "empty — polite-pool APIs need an email",
            )
        )
    for label, path in (("out_dir", cfg.out_dir), ("state_dir", cfg.state_dir)):
        if _writable(path):
            checks.append(Check(label, "green", str(path)))
        else:
            checks.append(Check(label, "red", f"not writable: {path}"))
    docker_paths = _docker_paths_check(cfg)
    if docker_paths is not None:
        checks.append(docker_paths)
    checks.append(_mirror_check(cfg))
    checks.append(_playwright_check())
    update = _update_check(cfg)
    if update is not None:
        checks.append(update)
    return checks


def _update_check(cfg: Config) -> Check | None:
    """Opt-in PyPI notice ([updates] check); never a failure, never telemetry."""
    if not cfg.update_check:
        return None
    from . import __version__
    from .update_check import check_for_update

    try:
        latest = check_for_update(__version__, cfg.state_dir)
    except Exception:
        return None
    if latest:
        return Check(
            "update",
            "amber",
            f"paperful {latest} is available (installed {__version__})",
            code="update_available",
        )
    return Check("update", "green", f"paperful {__version__} is current")


def _session_checks(cfg: Config, *, probe: bool) -> list[Check]:
    checks: list[Check] = []
    cookie_path = cfg.ezproxy_cookie_path
    vault = cfg.state_dir / "sessions" / "cookies.txt"
    state = cfg.state_dir / "sessions" / "storage_state.json"
    meta = cfg.state_dir / "sessions" / "meta.json"
    if cfg.ezproxy_base:
        if (
            cookie_path.is_file()
            or vault.is_file()
            or state.is_file()
            or meta.is_file()
        ):
            where = str(
                state
                if state.is_file()
                else (
                    meta
                    if meta.is_file()
                    else (vault if vault.is_file() else cookie_path)
                )
            )
            if probe:
                checks.append(_probe_ezproxy_session_check(cfg, where))
            else:
                checks.append(_offline_ezproxy_session_check(cfg, where))
        else:
            checks.append(
                Check(
                    "EZProxy session",
                    "amber",
                    f"missing — run: paperful session login ezproxy ({cookie_path})",
                    code="ezproxy_missing",
                )
            )
    else:
        checks.append(Check("EZProxy", "green", "disabled (ezproxy_base empty)"))
    scholar_path = cfg.scholar_cookie_path
    if "scholar" in cfg.sources:
        if scholar_path.is_file() or vault.is_file() or meta.is_file():
            where = str(
                meta if meta.is_file() else (vault if vault.is_file() else scholar_path)
            )
            if probe:
                checks.append(_probe_scholar_session_check(cfg, where))
            else:
                checks.append(Check("Scholar session", "green", where))
        else:
            checks.append(
                Check(
                    "Scholar session",
                    "amber",
                    f"missing — run: paperful session login scholar ({scholar_path})",
                    code="scholar_missing",
                )
            )
    else:
        checks.append(Check("Scholar", "green", "not in sources"))
    return checks


def _fetch_lane_checks(cfg: Config) -> list[Check]:
    checks: list[Check] = []
    if cfg.core_api_key:
        checks.append(
            Check("CORE", "green", "core_api_key set (OA PDF lane on by default)")
        )
    else:
        checks.append(
            Check(
                "CORE",
                "green",
                "optional — set core_api_key in config.toml to enable the CORE OA lane",
            )
        )
    if cfg.camofox_enabled:
        from .camofox_recover import camofox_server_probe, juggler_mismatch_note

        base = (cfg.camofox_base_url or "").strip() or "(empty)"
        ok, detail = camofox_server_probe(cfg)
        if ok:
            checks.append(
                Check(
                    "Camofox",
                    "green",
                    f"server ok at {base} · max_wall_s={cfg.camofox_max_wall_s}",
                )
            )
        elif juggler_mismatch_note(detail) or (detail or "").startswith(
            "Camoufox Juggler"
        ):
            checks.append(
                Check(
                    "Camofox",
                    "amber",
                    f"tabs fail at {base}: {detail}",
                    code="camofox_protocol",
                )
            )
        else:
            checks.append(
                Check(
                    "Camofox",
                    "amber",
                    f"enabled but unreachable at {base} — "
                    "start camofox-browser (npx @askjo/camofox-browser) or see docs/camofox.md",
                )
            )
    checks.extend(_grobid_checks(cfg))
    if cfg.serpapi_enabled:
        from .routing import serpapi_api_key

        if serpapi_api_key():
            checks.append(
                Check(
                    "SerpApi",
                    "green",
                    f"SERPAPI_API_KEY set; max_calls={cfg.serpapi_max_calls} "
                    "(0 = unlimited; no paid probe)",
                )
            )
        else:
            checks.append(
                Check(
                    "SerpApi",
                    "amber",
                    "enabled but SERPAPI_API_KEY is unset",
                    code="serpapi_key",
                )
            )
    from .screen import fingerprint_cache_age_days, pubpeer_devkey

    if cfg.screen_pubpeer:
        if pubpeer_devkey():
            checks.append(Check("PubPeer", "green", "PUBPEER_DEVKEY set for screen"))
        else:
            checks.append(
                Check(
                    "PubPeer",
                    "amber",
                    "[screen].pubpeer is on but PUBPEER_DEVKEY is unset",
                    code="pubpeer_key",
                )
            )
    age = fingerprint_cache_age_days(cfg)
    if age is not None and age > cfg.screen_fingerprint_max_age_days:
        checks.append(
            Check(
                "PPS fingerprints",
                "amber",
                f"cache is {age:.0f}d old (max {cfg.screen_fingerprint_max_age_days}d); "
                "run paperful screen --refresh",
                code="pps_fingerprints_stale",
            )
        )
    from .author_request import rg_handoff_enabled

    if rg_handoff_enabled(cfg):
        checks.append(
            Check(
                "ResearchGate request",
                "amber",
                "handoff-only (ToS: you click Request full-text). Needs an existing "
                "researchgate.net/publication URL on the item. Paperful never clicks "
                "and does not search RG.",
                code="rg_handoff",
            )
        )
    if cfg.twenty_enabled:
        from .twenty import twenty_api_key, twenty_base_url

        if twenty_api_key() and twenty_base_url(cfg):
            checks.append(
                Check(
                    "Twenty",
                    "green",
                    "enabled (no live probe; sync --apply writes People)",
                )
            )
        else:
            checks.append(
                Check(
                    "Twenty",
                    "amber",
                    "enabled but TWENTY_API_KEY or [twenty].base_url is unset",
                    code="twenty_key",
                )
            )
    from .snowball.searxng import searxng_base_url

    sx = searxng_base_url(cfg)
    if sx:
        from urllib.parse import urlparse

        host = (urlparse(sx).hostname or "set").lower()
        checks.append(Check("SearXNG", "green", f"JSON client ({host})"))
    else:
        checks.append(
            Check(
                "SearXNG",
                "amber",
                "unset — paperful search / Discover Web need [searxng].base_url "
                "or SEARXNG_BASE_URL",
                code="searxng",
            )
        )
    return checks


def _tool_path_checks() -> list[Check]:
    checks: list[Check] = []
    if shutil.which("pdftotext"):
        checks.append(Check("pdftotext", "green", "on PATH"))
    else:
        checks.append(
            Check(
                "pdftotext",
                "amber",
                "missing — install poppler for PDF DOI extraction; pypdf is fallback",
            )
        )
    if shutil.which("ocrmypdf"):
        checks.append(Check("ocrmypdf", "green", "on PATH"))
    else:
        checks.append(
            Check(
                "ocrmypdf",
                "amber",
                "missing — brew install ocrmypdf tesseract-lang / "
                "apt install ocrmypdf tesseract-ocr-eng",
            )
        )
    if shutil.which("vale"):
        checks.append(Check("vale", "green", "on PATH"))
    else:
        checks.append(
            Check(
                "vale",
                "amber",
                "missing — optional for peer-review house style "
                "(https://vale.sh; brew install vale)",
            )
        )
    if shutil.which("paperguard"):
        checks.append(Check("paperguard", "green", "on PATH"))
    else:
        checks.append(
            Check(
                "paperguard",
                "amber",
                "missing — optional for peer-review --forensics "
                "(https://github.com/exergyleizhou-ux/PaperGuard)",
            )
        )
    if shutil.which("pandoc"):
        checks.append(Check("pandoc", "green", "on PATH"))
    else:
        checks.append(
            Check(
                "pandoc",
                "amber",
                "missing — optional for factory citeproc (draft.styled.md)",
            )
        )
    return checks


def _playbook_gap_check(cfg: Config) -> Check | None:
    """Amber when the newest search run recorded a 403 host with no playbook."""
    root = cfg.state_dir / "search"
    if not root.is_dir():
        return None
    newest: Path | None = None
    newest_mtime = -1.0
    for path in root.glob("*/summary.json"):
        if path.parent.name == "watches":
            continue
        try:
            mtime = path.stat().st_mtime
        except OSError:
            continue
        if mtime >= newest_mtime:
            newest_mtime = mtime
            newest = path
    if newest is None:
        return None
    try:
        data = json.loads(newest.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    gaps = [
        str(host) for host in (data.get("playbook_gaps") or []) if str(host).strip()
    ]
    if not gaps:
        return None
    shown = ", ".join(gaps[:8])
    return Check(
        "Grey playbook gaps",
        "amber",
        f"{shown} returned host_blocked with no playbook. "
        "Add a file under grey_playbooks_dir.",
        code="playbook_gap",
    )


def _corpus_checks(
    cfg: Config,
    zl: ZoteroLocal | None,
    info: dict | None,
) -> list[Check]:
    checks: list[Check] = [_grey_playbooks_check(cfg)]
    gap = _playbook_gap_check(cfg)
    if gap is not None:
        checks.append(gap)
    exclude_cols = None
    if zl is not None and info is not None:
        try:
            exclude_cols = zl.collections()
        except Exception:
            exclude_cols = None
    checks.append(_exclude_check(cfg, collections=exclude_cols))
    checks.extend(_llm_checks(cfg))
    wiki_check = _wiki_check(cfg)
    if wiki_check is not None:
        checks.append(wiki_check)
    rewrite_check = _rewrite_check(cfg)
    if rewrite_check is not None:
        checks.append(rewrite_check)
    openxml_check = _openxml_audit_check(cfg)
    if openxml_check is not None:
        checks.append(openxml_check)
    binoculars_check = _binoculars_check(cfg)
    if binoculars_check is not None:
        checks.append(binoculars_check)
    nli_check = _cite_nli_check(cfg)
    if nli_check is not None:
        checks.append(nli_check)
    checks.extend(_rag_checks(cfg))
    checks.append(_snowball_check(cfg))
    checks.append(_openalex_store_check(cfg))
    osf = _osf_check(cfg)
    if osf is not None:
        checks.append(osf)
    checks.append(_author_packs_check(cfg))
    checks.append(_authorwatch_check(cfg))
    return checks


def _osf_check(cfg: Config) -> Check | None:
    """Demand test for an OSF Preprints source: recent misses that point at osf.io."""
    from .osf_signal import MIN_OSF_MISSES, MIN_SHARE, osf_signal
    from .store import Manifest

    if not cfg.manifest_path.is_file():
        return None
    sig = osf_signal(Manifest(cfg.manifest_path))
    if not sig.misses:
        return None
    line = (
        f"{sig.osf} of {sig.misses} recent misses point at OSF hosts ({sig.share:.0%})"
    )
    if sig.meaningful:
        return Check(
            "osf preprints",
            "amber",
            f"{line} · enough signal to build a thin OSF source",
        )
    return Check(
        "osf preprints",
        "green",
        f"{line} · below the bar ({MIN_OSF_MISSES}+ and {MIN_SHARE:.0%}+), no OSF source needed",
    )


def _openalex_store_check(cfg: Config) -> Check:
    backend = (cfg.openalex_store_backend or "").strip().lower()
    if not backend:
        return Check("openalex store", "green", "off (live API only)")
    cites = (cfg.openalex_store_cites_index_glob or "").strip()
    if not cites:
        cites = os.environ.get("OPENALEX_STORE_CITES_INDEX_GLOB", "").strip()
    works = (cfg.openalex_store_parquet_glob or "").strip()
    detail = f"{backend}"
    if works:
        detail += " · works glob set"
    from .snowball.openalex_epoch import TOPIC_MIGRATION, parse_day, predates_migration

    loaded = (cfg.openalex_store_snapshot_date or "").strip()
    if predates_migration(loaded):
        return Check(
            "openalex store",
            "amber",
            f"{detail} · snapshot {loaded} predates the {TOPIC_MIGRATION:%b %Y} OpenAlex "
            "topic change; reload fully (incremental syncs miss it) — see docs/config.md",
        )
    if loaded and parse_day(loaded) is None:
        detail += f" · snapshot_date {loaded!r} is not YYYY-MM-DD"
    elif not loaded:
        detail += " · snapshot_date unset (reload fully if loaded before 14 Oct 2026)"
    if cites:
        return Check(
            "openalex store",
            "green",
            f"{detail} · cites index set (DOI/id + citing from snapshot)",
        )
    return Check(
        "openalex store",
        "amber",
        f"{detail} · DOI/id only — run paperful openalex-store build-cites "
        "and set cites_index_glob for citing under API budget",
    )


def _snowball_check(cfg: Config, *, probe: Callable[[str], str] | None = None) -> Check:
    if not cfg.snowball_enabled:
        return Check("snowball", "green", "off")
    if not cfg.email.strip():
        return Check(
            "snowball",
            "amber",
            "enabled — set email for Unpaywall and Crossref; OpenAlex quota follows OPENALEX_API_KEY",
        )
    reach = (probe or _probe_openalex)(cfg.email)
    oa = (
        "key set"
        if os.environ.get("OPENALEX_API_KEY")
        else "no OpenAlex key — keyless is enough for a small search"
    )
    s2 = (
        "semantic scholar key set"
        if os.environ.get("SEMANTIC_SCHOLAR_API_KEY", "").strip()
        else "semantic scholar public (no key)"
    )
    detail = f"enabled ({oa}; {s2}; openalex {reach})"
    amber = reach != "ok" or oa.startswith("no ")
    return Check("snowball", "amber" if amber else "green", detail)


def _author_packs_check(cfg: Config) -> Check:
    from datetime import datetime, timezone

    from .snowball.authors import load_promoted_packs, packs_dir

    root = packs_dir(cfg)
    promoted = load_promoted_packs(cfg)
    if not promoted:
        proposed = list(root.glob("*.proposed.toml")) if root.is_dir() else []
        if proposed:
            return Check(
                "author packs",
                "green",
                f"{len(proposed)} proposed · snowball packs promote <slug> to use on fetch",
            )
        return Check("author packs", "green", "none")
    stale = 0
    now = datetime.now(timezone.utc).timestamp()
    for pack in promoted:
        path = root / f"{pack.name}.toml"
        if path.is_file() and now - path.stat().st_mtime > 180 * 86400:
            stale += 1
    if stale:
        return Check(
            "author packs",
            "amber",
            f"{len(promoted)} promoted · {stale} older than 180 days",
        )
    return Check("author packs", "green", f"{len(promoted)} promoted")


def _authorwatch_check(cfg: Config) -> Check:
    from .authorwatch import list_summaries

    rows = list_summaries(cfg)
    if not rows:
        return Check("authorwatch", "green", "none")
    empty_ok = [name for name, people, ok in rows if people and ok == 0]
    if empty_ok:
        return Check(
            "authorwatch",
            "amber",
            f"{len(empty_ok)} list(s) with people but no ORCID/OpenAlex id",
            code="authorwatch_held",
        )
    return Check(
        "authorwatch",
        "green",
        f"{len(rows)} list(s)",
    )


def _openalex_probe_status(status: int, *, keyed: bool) -> str:
    """Classify a probe response. Never names the key."""
    if status in (401, 403):
        return "key rejected" if keyed else "unauthorized"
    if status == 429:
        return "rate limited"
    if status < 500:
        return "ok"
    return "unreachable"


def _probe_openalex(email: str) -> str:
    """Short reachability ping. Never includes the API key or mailto in the result."""
    try:
        import httpx

        params = {"per_page": "1", "select": "id"}
        if email:
            params["mailto"] = email
        headers = {"User-Agent": "paperful-doctor"}
        key = os.environ.get("OPENALEX_API_KEY", "").strip()
        if key:
            headers["Authorization"] = f"Bearer {key}"
        resp = httpx.get(
            "https://api.openalex.org/works",
            params=params,
            timeout=5.0,
            headers=headers,
        )
        return _openalex_probe_status(resp.status_code, keyed=bool(key))
    except Exception:  # noqa: S110 -- best-effort cleanup; intentionally ignored
        pass
    return "unreachable"


_PARAM_SIZE = re.compile(r"(?<![0-9.])(\d+(?:\.\d+)?)b\b", re.I)
_AGENT_FLOOR_B = 10.0


def _mirror_check(cfg: Config) -> Check:
    from .snapshot import count_item_dirs

    from .sync import sync_state

    item_dirs = count_item_dirs(cfg.out_dir)
    state = sync_state(cfg.out_dir)
    if state and state.get("synced_at"):
        when = f"refreshed {state['synced_at']} (library v{state.get('version')})"
        written = state.get("last_written")
        gone = state.get("last_gone")
        if isinstance(written, int) and isinstance(gone, int):
            when += f"; last refresh {written} written, {gone} gone"
    else:
        when = "not refreshed yet (the first command does it, or paperful sync)"
    detail = f"pdfs={cfg.mirror_pdfs}; {when}"
    if item_dirs:
        return Check("Mirror", "green", f"{detail}; {item_dirs} item folder(s)")
    return Check("Mirror", "green", detail)


def _model_below_agent_floor(model: str) -> bool:
    """Name-pattern only (no probe): flag tags under ~10B params for the browsing agent."""
    m = _PARAM_SIZE.search(model)
    if not m:
        return False
    return float(m.group(1)) < _AGENT_FLOOR_B


def _grobid_checks(cfg) -> list[Check]:
    """External GROBID sidecar for extract-sections / RAG parser / peer-review --advanced."""
    if not cfg.grobid_enabled:
        return [Check("GROBID", "green", "disabled (grobid.enabled false)")]
    from .grobid_client import GrobidConfigError, grobid_client_from_config

    try:
        client = grobid_client_from_config(cfg)
    except GrobidConfigError as exc:
        return [Check("GROBID", "amber", str(exc))]
    try:
        if not client.health():
            base = (cfg.grobid_base_url or "").strip() or "(empty)"
            return [
                Check(
                    "GROBID",
                    "amber",
                    f"enabled but unreachable at {base} — "
                    "start GROBID (docker run -p 8070:8070 lfoppiano/grobid:0.8.2) "
                    "or see docs/grobid.md",
                )
            ]
        version = ""
        try:
            version = client.version()
        except Exception:
            version = ""
        extra = f" · {version}" if version else ""
        return [
            Check(
                "GROBID",
                "green",
                f"server ok at {cfg.grobid_base_url}{extra}",
            )
        ]
    finally:
        client.close()


def _openxml_audit_check(cfg) -> Check | None:
    """Amber when rewrite asked for openxml-audit but the extra is missing."""
    if not getattr(cfg, "rewrite_openxml_audit", False):
        return None
    from .rewrite_openxml import extra_available

    if extra_available():
        return Check("openxml-audit", "green", "openxml-audit importable")
    return Check(
        "openxml-audit",
        "amber",
        "not installed — uv sync --extra openxml",
    )


def _cite_nli_check(cfg) -> Check | None:
    """Amber when [cite_support].nli is on but the extra is missing."""
    if not getattr(cfg, "cite_support_nli", False):
        return None
    from .cite_support import extra_available

    if extra_available():
        return Check("cite-nli", "green", "sentence-transformers importable")
    return Check(
        "cite-nli",
        "amber",
        "not installed — uv sync --extra cite-nli",
    )


def _binoculars_check(cfg) -> Check | None:
    """Amber when peer-review asked for Binoculars but the extra is missing."""
    if not getattr(cfg, "peer_review_ai_model", False):
        return None
    from .peer_review_ai_model import extra_available

    if extra_available():
        return Check("binoculars", "green", "binoculars importable")
    return Check(
        "binoculars",
        "amber",
        'not installed — uv pip install "binoculars @ git+https://github.com/ahans30/Binoculars.git"',
    )


def _wiki_check(cfg) -> Check | None:
    auto = bool(getattr(cfg, "wiki_auto_ingest", False))
    if auto and not cfg.llm_enabled:
        return Check(
            "Wiki",
            "amber",
            "[wiki].auto_ingest needs [llm].enabled",
            code="wiki_auto_llm",
        )
    wiki_root = cfg.state_dir / "wiki"
    if not wiki_root.is_dir():
        return None
    ocr = 0
    trees = 0
    try:
        from .wiki.health import latest_health

        for child in wiki_root.iterdir():
            if not child.is_dir():
                continue
            trees += 1
            pack = latest_health(child)
            if not pack:
                continue
            ocr += sum(
                1
                for row in pack.get("findings") or []
                if isinstance(row, dict) and row.get("kind") == "needs_ocr"
            )
    except Exception:
        return Check("Wiki", "green", str(wiki_root))
    if ocr:
        return Check(
            "Wiki",
            "amber",
            f"{ocr} needs_ocr finding(s) in the latest health pack",
            code="wiki_needs_ocr",
        )
    if trees:
        return Check("Wiki", "green", f"{trees} collection tree(s) under state/wiki/")
    return None


def _rewrite_check(cfg) -> Check | None:
    """Amber when rewrite areas other than style need a model that is off."""
    areas = tuple(getattr(cfg, "rewrite_areas", ()) or ())
    extra = [a for a in areas if a != "style"]
    if extra and not cfg.llm_enabled:
        return Check(
            "rewrite",
            "amber",
            "areas "
            + ", ".join(extra)
            + " need [llm].enabled (style-only glossary/Vale swaps still run)",
        )
    return None


def _llm_checks(cfg) -> list[Check]:
    from .browser_agent import browser_agent_extra_available
    from .llm.preflight import validate_llm_for_verb
    from .llm.validate import LlmConfigError

    if not cfg.llm_enabled:
        return [Check("LLM", "green", "disabled (llm.enabled false)")]
    out: list[Check] = []
    try:
        model = validate_llm_for_verb(cfg)
        out.append(
            Check(
                "LLM",
                "green",
                f"{cfg.llm_provider} · {model} — ok · num_ctx≤{cfg.llm_max_num_ctx}",
            )
        )
    except LlmConfigError as exc:
        out.append(Check("LLM", "amber", str(exc)))
    except Exception as exc:  # unreachable daemon etc.
        out.append(Check("LLM", "amber", f"{type(exc).__name__}: {exc}"))
    if browser_agent_extra_available():
        from .llm.preflight import agent_model_looks_multimodal

        agent_model = (cfg.browser_agent_model or cfg.llm_model).strip()
        fallback = cfg.browser_agent_fallback_model.strip()
        if cfg.browser_agent_use_vision and not agent_model_looks_multimodal(
            agent_model
        ):
            out.append(
                Check(
                    "browser-agent extra",
                    "amber",
                    "use_vision is on but the agent model tag does not look "
                    "vision-capable — see browser-agent-models.md",
                )
            )
        elif fallback and fallback == agent_model:
            out.append(
                Check(
                    "browser-agent extra",
                    "amber",
                    "fallback_model matches the primary agent model",
                )
            )
        elif fallback and "/" in fallback and not cfg.llm_allow_remote:
            if cfg.llm_provider != "litellm":
                out.append(
                    Check(
                        "browser-agent extra",
                        "amber",
                        "fallback_model looks like a remote LiteLLM id — "
                        "set llm.allow_remote = true",
                    )
                )
        elif _model_below_agent_floor(agent_model):
            out.append(
                Check(
                    "browser-agent extra",
                    "amber",
                    f"browser-use ok; {agent_model!r} is small for browsing — "
                    "set [browser_agent].model to a 14b+ class model",
                )
            )
        else:
            out.append(Check("browser-agent extra", "green", "browser-use importable"))
    else:
        out.append(
            Check(
                "browser-agent extra",
                "amber",
                "not installed — uv sync --extra browser-agent (Python 3.11+)",
            )
        )
    return out


def _rag_checks(cfg) -> list[Check]:
    """Library index for `paperful ask`. Cheap: reads the ledger, never the mirror."""
    import importlib.util

    from .llm.preflight import validate_embedder
    from .llm.validate import LlmConfigError
    from .rag.status import index_status
    from .store import mirror_entries

    if not cfg.rag_enabled:
        return [Check("RAG index", "green", "disabled (rag.enabled false)")]
    if importlib.util.find_spec("lancedb") is None:
        return [
            Check("RAG index", "amber", "lancedb not installed — uv sync --extra rag")
        ]
    out: list[Check] = []
    if cfg.rag_parser in {"liteparse", "hybrid"}:
        if importlib.util.find_spec("liteparse") is None:
            out.append(
                Check(
                    "RAG parser",
                    "amber",
                    f"{cfg.rag_parser} needs uv sync --extra rag-liteparse",
                )
            )
        else:
            out.append(Check("RAG parser", "green", cfg.rag_parser))
    try:
        embedder = validate_embedder(cfg)
        out.append(
            Check(
                "RAG embeddings",
                "green",
                f"{embedder.provider} · {embedder.model} — ok",
            )
        )
    except LlmConfigError as exc:
        out.append(Check("RAG embeddings", "amber", str(exc)))
    except Exception as exc:  # unreachable daemon etc.
        out.append(Check("RAG embeddings", "amber", f"{type(exc).__name__}: {exc}"))
    status = index_status(cfg, mirror_entries(cfg.out_dir))
    if status["problem"]:
        out.append(Check("RAG index", "amber", status["problem"]))
    elif not status["exists"]:
        out.append(
            Check("RAG index", "amber", "not built yet — paperful rag ingest --library")
        )
    else:
        detail = (
            f"{status['items_pdf'] + status['items_abstract']} items, "
            f"{status['chunks']} passages"
        )
        waiting = status["items_ocr_pending"]
        if waiting:
            detail += f"; {waiting} scans wait for OCR"
        stale = int((status.get("mirror") or {}).get("stale") or 0)
        if stale:
            detail += f"; {stale} behind the mirror — paperful rag ingest"
            out.append(Check("RAG index", "amber", detail))
        else:
            detail += " · `paperful rag status` compares it with the mirror"
            out.append(Check("RAG index", "green", detail))
    return out


def _playwright_check() -> Check:
    from . import session as sess

    if not sess.playwright_available():
        return Check(
            "Playwright",
            "amber",
            "missing — install paperful[browser] (needed for session login / htmlpdf)",
        )
    if sess.chromium_installed():
        return Check("Playwright", "green", "package + Chromium ready")
    return Check(
        "Playwright",
        "amber",
        "package ok — Chromium installs on first session login "
        "(or: uv run playwright install chromium)",
    )


def _docker_paths_check(cfg: Config) -> Check | None:
    """Warn when ~/… paths resolve outside the Compose /data mount."""
    if not in_docker():
        return None
    data = Path("/data")
    if not data.is_dir():
        return None
    data = data.resolve()
    bad: list[str] = []
    for label, path in (("out_dir", cfg.out_dir), ("state_dir", cfg.state_dir)):
        try:
            path.resolve().relative_to(data)
        except ValueError:
            bad.append(f"{label}={path}")
    if not bad:
        return Check("Docker paths", "green", "out_dir/state_dir under /data")
    return Check(
        "Docker paths",
        "amber",
        "outside /data ("
        + ", ".join(bad)
        + ") — set out_dir/state_dir to relative paths (out / state) so host "
        "session login and the container share the mount",
    )


_NAMED_GREY_PACKS = (
    "undocs-unga-vme",
    "bbnj-doalos-prepcom",
    "isa-deepdata",
)


def _exclude_check(cfg: Config, *, collections: dict | None = None) -> Check:
    """Summarise [[exclude]] protect rules; amber when a path/key is unmatched."""
    from .exclude import ExcludeGuard

    rules = getattr(cfg, "exclude_rules", ()) or ()
    if not rules:
        return Check("exclude", "green", "none")
    parts: list[str] = []
    for rule in rules:
        label = rule.path or (f"key:{rule.key}" if rule.key else "?")
        extra = []
        if rule.skip_library_scope:
            extra.append("skip-scope")
        if not rule.protect_items:
            extra.append("items-open")
        suffix = f" [{', '.join(extra)}]" if extra else ""
        parts.append(f"{label} ({rule.mode}){suffix}")
    detail = "; ".join(parts)
    if len(detail) > 120:
        detail = f"{len(rules)} rule(s): " + "; ".join(
            f"{(r.path or r.key or '?')}={r.mode}" for r in rules
        )
    if collections is not None:
        guard = ExcludeGuard(rules, collections)
        if guard.unmatched:
            missing = ", ".join(r.label() for r in guard.unmatched)
            return Check(
                "exclude",
                "amber",
                f"{detail} — unmatched: {missing}",
            )
    return Check("exclude", "green", detail)


def _grey_playbooks_check(cfg: Config) -> Check:
    """Builtin ocean packs present, or user-only / disabled."""
    names = {p.name for p in cfg.grey_playbooks}
    present = [n for n in _NAMED_GREY_PACKS if n in names]
    pack_note = ""
    if cfg.grey_playbooks_dir is not None:
        pack_note = f"; packs dir {cfg.grey_playbooks_dir}"
    if cfg.grey_playbooks_builtin:
        if len(present) == len(_NAMED_GREY_PACKS):
            return Check(
                "Grey playbooks",
                "green",
                f"UNGA/undocs · BBNJ/DOALOS · ISA{pack_note}",
            )
        missing = [n for n in _NAMED_GREY_PACKS if n not in names]
        return Check(
            "Grey playbooks",
            "amber",
            f"builtin on but missing pack entries: {', '.join(missing)}{pack_note}",
        )
    if cfg.grey_playbooks:
        return Check(
            "Grey playbooks",
            "green",
            f"builtin off — {len(cfg.grey_playbooks)} rule(s){pack_note}",
        )
    return Check("Grey playbooks", "green", f"builtin off — no rules{pack_note}")


def _mendeley_library_check(cfg: Config) -> Check:
    from .mendeley import (
        MendeleyAuthError,
        MendeleyClient,
        client_id_of,
        client_secret_of,
        token_path,
    )

    if not client_id_of(cfg) or not client_secret_of(cfg):
        return Check(
            _MENDELEY_CHECK,
            "red",
            "missing client_id / client_secret — register at dev.mendeley.com/myapps.html",
        )
    if not token_path(cfg).is_file():
        return Check(
            _MENDELEY_CHECK,
            "amber",
            "app registered — run: paperful session login mendeley",
        )
    try:
        info = MendeleyClient(cfg).ping()
    except MendeleyAuthError as exc:
        return Check(_MENDELEY_CHECK, "amber", str(exc))
    except Exception as exc:
        return Check(_MENDELEY_CHECK, "red", f"{type(exc).__name__}: {exc}")
    who = info.get("display_name") or "?"
    return Check(_MENDELEY_CHECK, "green", f"authorised as {who}")


def _endnote_library_check(cfg: Config) -> Check:
    from .endnote import connect_readonly, library_paths

    if not cfg.endnote_library:
        return Check(
            _ENDNOTE_CHECK,
            "red",
            "set [endnote] library to your .enl file",
        )
    try:
        enl, data, eni = library_paths(Path(cfg.endnote_library))
    except Exception as exc:
        return Check(_ENDNOTE_CHECK, "red", str(exc))
    if not eni.is_file():
        return Check(
            _ENDNOTE_CHECK,
            "red",
            f"no sdb.eni at {eni} (need {enl.name} + matching .Data folder)",
        )
    try:
        conn = connect_readonly(eni)
        tables = {
            str(r[0])
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        n = 0
        if "refs" in tables:
            n = int(conn.execute("SELECT COUNT(*) FROM refs").fetchone()[0])
        conn.close()
    except Exception as exc:
        return Check(_ENDNOTE_CHECK, "amber", f"readable copy failed: {exc}")
    pdfs = data / "PDF"
    pdf_note = "PDF/" if pdfs.is_dir() else "no PDF/ folder"
    return Check(_ENDNOTE_CHECK, "green", f"{enl.name} ({n} refs, {pdf_note})")


def has_red(checks: list[Check]) -> bool:
    fatal = _LIBRARY_CHECKS | {"out_dir", "state_dir", "email"}
    return any(c.status == "red" and c.name in fatal for c in checks)
