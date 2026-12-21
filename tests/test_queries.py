from typer.testing import CliRunner

from reviewbench.__main__ import app
from reviewbench.queries import QUERIES_DIR, available, resolve, run
from tests.test_insights import _graph

SHIPPED = {"schema", "right_reason", "false_alarms", "shared_false_alarms", "cost_per_catch", "similar_but_missed"}


def test_available_lists_every_cypher_file_with_its_description():
    queries = available()
    assert set(queries) == SHIPPED
    assert all(description for description in queries.values())


def test_resolve_reads_a_named_query_and_passes_raw_cypher_through():
    assert resolve("schema") == (QUERIES_DIR / "schema.cypher").read_text(encoding="utf-8")
    assert resolve("MATCH (n) RETURN count(n) AS n") == "MATCH (n) RETURN count(n) AS n"


def test_every_shipped_query_runs_on_a_built_graph(tmp_path):
    db = _graph(tmp_path)
    for name in SHIPPED:
        assert isinstance(run(db, resolve(name)), list), name


def test_schema_counts_nodes_and_relationships(tmp_path):
    rows = run(_graph(tmp_path), resolve("schema"))
    assert {"kind": "node", "name": "Reviewer", "n": 2} in rows
    assert {"kind": "relationship", "name": "REVIEWED", "n": 5} in rows


def test_graph_query_cli_prints_a_named_query_and_raw_cypher(tmp_path):
    _graph(tmp_path, str(tmp_path / "s.rl")).close()
    store = ["--store", str(tmp_path / "s.rl")]
    named = CliRunner().invoke(app, ["graph", "query", "schema", *store])
    assert named.exit_code == 0, named.output
    assert "REVIEWED" in named.output
    raw = CliRunner().invoke(app, ["graph", "query", "MATCH (v:Reviewer) RETURN v.name AS name ORDER BY name", *store])
    assert raw.exit_code == 0, raw.output
    assert "gemini" in raw.output and "ollama" in raw.output


def test_graph_query_cli_lists_queries_and_refuses_writes(tmp_path):
    _graph(tmp_path, str(tmp_path / "s.rl")).close()
    listed = CliRunner().invoke(app, ["graph", "query"])
    assert listed.exit_code == 0, listed.output
    assert "similar_but_missed" in listed.output
    write = CliRunner().invoke(app, ["graph", "query", "CREATE (:X)", "--store", str(tmp_path / "s.rl")])
    assert write.exit_code == 1
    assert "read-only" in write.output
