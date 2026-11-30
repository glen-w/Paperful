from __future__ import annotations

import os
import sys
import types

from paperful.peer_review_ai_model import (
    BINOCULARS_MODELS,
    extra_available,
    run_ai_model,
)


def test_run_ai_model_stays_offline_when_weights_missing(monkeypatch):
    seen: dict[str, str | None] = {}

    class Boom:
        def __init__(self, *args, **kwargs):
            seen["hf"] = os.environ.get("HF_HUB_OFFLINE")
            seen["tf"] = os.environ.get("TRANSFORMERS_OFFLINE")
            raise OSError("offline: falcon-7b-instruct not found")

        def compute_score(self, text: str) -> float:
            raise AssertionError("should not score")

    fake = types.ModuleType("binoculars")
    fake.Binoculars = Boom
    monkeypatch.setitem(sys.modules, "binoculars", fake)
    monkeypatch.delenv("HF_HUB_OFFLINE", raising=False)
    monkeypatch.delenv("TRANSFORMERS_OFFLINE", raising=False)

    assert run_ai_model("hello", timeout_s=0) is None
    assert seen["hf"] == "1"
    assert seen["tf"] == "1"
    assert "HF_HUB_OFFLINE" not in os.environ
    assert "TRANSFORMERS_OFFLINE" not in os.environ


def test_run_ai_model_returns_score(monkeypatch):
    class Ok:
        def __init__(self, *args, **kwargs):
            assert os.environ.get("HF_HUB_OFFLINE") == "1"

        def compute_score(self, text: str) -> float:
            return 0.42

    fake = types.ModuleType("binoculars")
    fake.Binoculars = Ok
    monkeypatch.setitem(sys.modules, "binoculars", fake)

    assert run_ai_model("hello", timeout_s=0) == {
        "backend": "binoculars",
        "score": 0.42,
    }


def test_run_ai_model_restores_prior_offline_env(monkeypatch):
    monkeypatch.setenv("HF_HUB_OFFLINE", "0")
    monkeypatch.setenv("TRANSFORMERS_OFFLINE", "0")

    class Boom:
        def __init__(self, *args, **kwargs):
            raise RuntimeError("no")

        def compute_score(self, text: str) -> float:
            return 0.1

    fake = types.ModuleType("binoculars")
    fake.Binoculars = Boom
    monkeypatch.setitem(sys.modules, "binoculars", fake)

    assert run_ai_model("hello", timeout_s=0) is None
    assert os.environ["HF_HUB_OFFLINE"] == "0"
    assert os.environ["TRANSFORMERS_OFFLINE"] == "0"


def test_run_ai_model_timeout_terminates_child(monkeypatch):
    class FakeParent:
        def poll(self, timeout: float) -> bool:
            assert timeout == 0.05
            return False

        def recv(self) -> object:
            raise AssertionError("timed-out child must not be read")

        def close(self) -> None:
            return None

    class FakeChild:
        def close(self) -> None:
            return None

    class FakeProc:
        def __init__(self, *args, **kwargs):
            self.alive = True
            self.terminated = False

        def start(self) -> None:
            return None

        def is_alive(self) -> bool:
            return self.alive

        def terminate(self) -> None:
            self.terminated = True
            self.alive = False

        def kill(self) -> None:
            self.alive = False

        def join(self, timeout: float | None = None) -> None:
            self.alive = False

    class FakeCtx:
        def Pipe(self, duplex: bool = True):
            return FakeParent(), FakeChild()

        def Process(self, **kwargs):
            return FakeProc(**kwargs)

    monkeypatch.setattr(
        "paperful.peer_review_ai_model.multiprocessing.get_context",
        lambda _name: FakeCtx(),
    )
    monkeypatch.setattr(
        "paperful.peer_review_ai_model.importlib.util.find_spec",
        lambda _name: object(),
    )
    assert run_ai_model("hello", timeout_s=0.05) is None


def test_run_ai_model_recv_score_and_eof(monkeypatch):
    class Parent:
        def __init__(self, payload):
            self.payload = payload

        def poll(self, timeout: float) -> bool:
            return True

        def recv(self):
            if self.payload is EOFError:
                raise EOFError
            return self.payload

        def close(self) -> None:
            return None

    class Child:
        def close(self) -> None:
            return None

    class Proc:
        def __init__(self, *args, **kwargs):
            self.alive = False

        def start(self) -> None:
            return None

        def is_alive(self) -> bool:
            return self.alive

        def terminate(self) -> None:
            return None

        def kill(self) -> None:
            return None

        def join(self, timeout: float | None = None) -> None:
            return None

    def install(payload):
        class Ctx:
            def Pipe(self, duplex: bool = True):
                return Parent(payload), Child()

            def Process(self, **kwargs):
                return Proc(**kwargs)

        monkeypatch.setattr(
            "paperful.peer_review_ai_model.multiprocessing.get_context",
            lambda _name: Ctx(),
        )
        monkeypatch.setattr(
            "paperful.peer_review_ai_model.importlib.util.find_spec",
            lambda _name: object(),
        )

    install({"backend": "binoculars", "score": 0.2})
    assert run_ai_model("hello", timeout_s=1) == {
        "backend": "binoculars",
        "score": 0.2,
    }
    install(EOFError)
    assert run_ai_model("hello", timeout_s=1) is None


def test_run_ai_model_missing_spec_is_none(monkeypatch):
    monkeypatch.delitem(sys.modules, "binoculars", raising=False)
    monkeypatch.setattr(
        "paperful.peer_review_ai_model.importlib.util.find_spec", lambda _n: None
    )
    assert extra_available() is False
    assert run_ai_model("hello", timeout_s=5) is None


def test_binoculars_prefetch_repos():
    assert BINOCULARS_MODELS == ("tiiuae/falcon-7b", "tiiuae/falcon-7b-instruct")


def test_wave5_detailed_timeout_and_sampling(monkeypatch):
    from paperful.peer_review_ai_model import (
        MAX_AI_MODEL_CHARS,
        last_ai_model_status,
        run_ai_model_detailed,
        sample_for_ai_model,
    )

    huge = ("Paragraph one sentence. " * 2000) + "\n\n" + ("Tail sentence. " * 2000)
    sampled = sample_for_ai_model(huge)
    assert len(sampled) <= MAX_AI_MODEL_CHARS + 16
    assert "Paragraph one" in sampled and "Tail sentence" in sampled

    class FakeParent:
        def poll(self, timeout: float) -> bool:
            return False

        def close(self) -> None:
            return None

    class FakeChild:
        def close(self) -> None:
            return None

    class FakeProc:
        def start(self) -> None:
            return None

        def is_alive(self) -> bool:
            return False

        def terminate(self) -> None:
            return None

        def kill(self) -> None:
            return None

        def join(self, timeout: float | None = None) -> None:
            return None

    class FakeCtx:
        def Pipe(self, duplex: bool = True):
            return FakeParent(), FakeChild()

        def Process(self, **kwargs):
            return FakeProc()

    monkeypatch.setattr(
        "paperful.peer_review_ai_model.multiprocessing.get_context",
        lambda _name: FakeCtx(),
    )
    monkeypatch.setattr(
        "paperful.peer_review_ai_model.importlib.util.find_spec",
        lambda _name: object(),
    )
    res = run_ai_model_detailed("test text", timeout_s=0.05)
    assert res.status == "timeout"
    assert res.as_dict() is None
    assert last_ai_model_status()["status"] == "timeout"


def test_build_peer_review_forwards_factory_ai_model_timeout(monkeypatch, tmp_path):
    from dataclasses import replace

    from paperful.config import load_config
    from paperful.peer_review import build_peer_review

    seen_timeouts: list[float] = []

    def fake_run_ai_model(text: str, *, timeout_s: float = 90.0):
        seen_timeouts.append(timeout_s)
        return {"backend": "binoculars", "score": 0.77}

    monkeypatch.setattr(
        "paperful.peer_review_ai_model.run_ai_model", fake_run_ai_model
    )
    doc = tmp_path / "draft.md"
    doc.write_text("# Sample\n\nA short test manuscript paragraph.\n", encoding="utf-8")
    cfg = replace(
        load_config(None),
        out_dir=tmp_path / "out",
        state_dir=tmp_path / "state",
        factory_ai_model_timeout_s=17.5,
    )
    report = build_peer_review(
        cfg,
        file_path=doc,
        offline=True,
        dry_run=True,
        use_llm=False,
        use_vale=False,
        use_ai_model=True,
    )
    assert seen_timeouts == [17.5]
    assert report["ai_model"] == {"backend": "binoculars", "score": 0.77}

