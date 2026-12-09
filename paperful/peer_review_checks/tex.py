"""Deterministic LaTeX include-graph checkers. Fail closed when not ``.tex``."""

from __future__ import annotations

import re
from pathlib import Path

from ..peer_review import Finding, make_finding
from ..peer_review_extract import ExtractedDoc, loc_of_span
from ..peer_review_tex import TexGraph, load_tex_graph

_REF = re.compile(
    r"\\(?:auto|eq|c|C|page|v)?ref\s*\*?\s*\{([^}]+)\}",
    re.I,
)
_LABEL = re.compile(r"\\label\s*\{([^}]+)\}")
_CITE = re.compile(
    r"\\cite[a-zA-Z]*\s*(?:\[[^\]]*\]){0,2}\s*\{([^}]+)\}",
)
_BIBITEM = re.compile(
    r"@(?:article|book|incollection|inproceedings|misc|unpublished|techreport|phdthesis|mastersthesis|inbook|proceedings|manual|booklet)\s*\{([^,\s]+)",
    re.I,
)
_DECIMAL = re.compile(r"(?<![A-Za-z0-9./-])(\d+\.\d{2,})(?![A-Za-z0-9./-])")
_SAMPLE_N = re.compile(
    r"\b(?:[Nn]\s*=\s*|sample of\s+|n\s*=\s*)([\d,]+)\b",
)
_CLUSTER = re.compile(
    r"cluster(?:ed|ing)?\s+(?:by|at|on|standard errors at)\s+([A-Za-z][A-Za-z0-9_-]*)",
    re.I,
)
_PRIORITY = re.compile(
    r"we are the first|no prior (?:study|work|paper)|"
    r"the literature has overlooked|first to (?:show|examine|document)",
    re.I,
)
_ABSTRACT = re.compile(
    r"\\begin\{abstract\}(.*?)\\end\{abstract\}",
    re.I | re.S,
)
_SECTION = re.compile(
    r"\\(?:sub)*section\*?\{([^}]+)\}",
    re.I,
)
_MAX = 20


def _live(graph: TexGraph) -> str:
    return "\n\n".join(graph.text_by_file.get(str(p), "") for p in graph.files)


def _graph_for(doc: ExtractedDoc) -> TexGraph | None:
    if (doc.format or "").lower() != "tex":
        return None
    raw = (doc.source_path or "").strip()
    if not raw:
        return None
    path = Path(raw)
    if not path.is_file():
        return None
    return load_tex_graph(path)


def _cite_keys(blob: str) -> list[str]:
    keys: list[str] = []
    for m in _CITE.finditer(blob):
        for part in m.group(1).split(","):
            key = part.strip()
            if key:
                keys.append(key)
    return keys


def _bib_keys(paths: list[Path]) -> set[str]:
    found: set[str] = set()
    for path in paths:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for m in _BIBITEM.finditer(text):
            found.add(m.group(1).strip())
    return found


def _section_blocks(text: str) -> dict[str, str]:
    """Split on ``\\section`` headings; also isolate abstract."""
    blocks: dict[str, str] = {}
    abs_m = _ABSTRACT.search(text)
    if abs_m:
        blocks["abstract"] = abs_m.group(1)
    parts = _SECTION.split(text)
    if len(parts) >= 3:
        # heading, body, heading, body...
        i = 1
        while i + 1 < len(parts):
            name = parts[i].strip().lower()
            body = parts[i + 1]
            key = "other"
            if re.search(r"data|sample", name):
                key = "data"
            elif re.search(r"result|finding|empiric", name):
                key = "results"
            elif re.search(r"method|identif|empiric strat", name):
                key = "methods"
            if key not in blocks:
                blocks[key] = body
            else:
                blocks[key] += "\n" + body
            i += 2
    return blocks


def scan_tex(doc: ExtractedDoc) -> list[Finding]:
    """Include-graph mechanical checks. Empty when the extract is not TeX."""
    graph = _graph_for(doc)
    if graph is None:
        return []
    live = _live(graph) or doc.text or ""
    out: list[Finding] = []
    labels: dict[str, int] = {}
    for m in _LABEL.finditer(live):
        labels[m.group(1)] = labels.get(m.group(1), 0) + 1
    for name, n in labels.items():
        if n > 1:
            out.append(
                make_finding(
                    code="duplicate_label",
                    severity="major",
                    loc=loc_of_span(doc, name),
                    quote=f"\\label{{{name}}}",
                    detail=f"Label {name} is defined {n} times in the include-graph.",
                    source="rule",
                )
            )
            if len(out) >= _MAX:
                return out
    for m in _REF.finditer(live):
        key = m.group(1).strip()
        if key and key not in labels:
            out.append(
                make_finding(
                    code="dangling_ref",
                    severity="major",
                    loc=loc_of_span(doc, m.group(0)),
                    quote=m.group(0)[:120],
                    detail=f"Reference {key} has no matching \\label in the include-graph.",
                    source="rule",
                )
            )
            if len(out) >= _MAX:
                return out
    if graph.bibs:
        bib = _bib_keys(graph.bibs)
        cited = _cite_keys(live)
        missing = [k for k in dict.fromkeys(cited) if k not in bib]
        for key in missing[:12]:
            out.append(
                make_finding(
                    code="cite_not_in_bibliography",
                    severity="warn",
                    loc=loc_of_span(doc, key),
                    quote=f"\\cite{{{key}}}",
                    detail=f"Citation {key} is not in the include-graph .bib files.",
                    source="rule",
                )
            )
        unused = [k for k in sorted(bib) if k not in set(cited)]
        for key in unused[:8]:
            out.append(
                make_finding(
                    code="bibliography_not_cited",
                    severity="info",
                    loc="",
                    quote=key,
                    detail=f"Bibliography key {key} is never cited in the include-graph.",
                    source="rule",
                )
            )
    table_blob = "\n".join(
        graph.text_by_file.get(str(p), "") for p in graph.tables
    )
    if graph.tables and table_blob.strip():
        table_nums = {m.group(1) for m in _DECIMAL.finditer(table_blob)}
        # Prose: main files that are not table files.
        table_set = {str(p) for p in graph.tables}
        prose = "\n".join(
            graph.text_by_file.get(str(p), "")
            for p in graph.files
            if str(p) not in table_set
        )
        seen: set[str] = set()
        for m in _DECIMAL.finditer(prose):
            token = m.group(1)
            if token in seen or token in table_nums:
                continue
            seen.add(token)
            out.append(
                make_finding(
                    code="text_table_mismatch",
                    severity="warn",
                    loc=loc_of_span(doc, token),
                    quote=prose[max(0, m.start() - 40) : m.end() + 40],
                    detail=(
                        f"Number {token} appears in the prose but not in included "
                        "table .tex files."
                    ),
                    source="rule",
                )
            )
            if len([f for f in out if f.code == "text_table_mismatch"]) >= 12:
                break
    blocks = _section_blocks(live)
    ns: dict[str, str] = {}
    for name, body in blocks.items():
        hit = _SAMPLE_N.search(body or "")
        if hit:
            ns[name] = hit.group(1).replace(",", "")
    if "abstract" in ns and "results" in ns and ns["abstract"] != ns["results"]:
        out.append(
            make_finding(
                code="sample_drift",
                severity="warn",
                loc=loc_of_span(doc, ns["abstract"]),
                quote=f"N={ns['abstract']} vs N={ns['results']}",
                detail=(
                    "Sample size in the abstract does not match the results section "
                    f"({ns['abstract']} vs {ns['results']})."
                ),
                source="rule",
            )
        )
    elif "data" in ns and "results" in ns and ns["data"] != ns["results"]:
        out.append(
            make_finding(
                code="sample_drift",
                severity="warn",
                loc=loc_of_span(doc, ns["data"]),
                quote=f"N={ns['data']} vs N={ns['results']}",
                detail=(
                    "Sample size in the data section does not match results "
                    f"({ns['data']} vs {ns['results']})."
                ),
                source="rule",
            )
        )
    cluster_text = _CLUSTER.search(
        "\n".join(
            graph.text_by_file.get(str(p), "")
            for p in graph.files
            if str(p) not in {str(t) for t in graph.tables}
        )
    )
    cluster_table = _CLUSTER.search(table_blob) if table_blob else None
    if (
        cluster_text
        and cluster_table
        and cluster_text.group(1).lower() != cluster_table.group(1).lower()
    ):
        out.append(
            make_finding(
                code="spec_text_mismatch",
                severity="warn",
                loc=loc_of_span(doc, cluster_text.group(0)),
                quote=cluster_text.group(0)[:120],
                detail=(
                    "Clustering unit in the prose "
                    f"({cluster_text.group(1)}) differs from table notes "
                    f"({cluster_table.group(1)})."
                ),
                source="rule",
            )
        )
    seen_pri: set[str] = set()
    for m in _PRIORITY.finditer(live):
        span = m.group(0)
        key = span.lower()
        if key in seen_pri:
            continue
        seen_pri.add(key)
        out.append(
            make_finding(
                code="unverified_priority",
                severity="warn",
                loc=loc_of_span(doc, span),
                quote=span,
                detail=(
                    "Unverified priority assertion. Confirm against the literature "
                    "before submission; this checker does not search and will not "
                    "invent a prior."
                ),
                source="rule",
            )
        )
        if len(seen_pri) >= 8:
            break
    return out
