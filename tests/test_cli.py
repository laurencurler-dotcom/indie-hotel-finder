from typer.testing import CliRunner

from hotelfinder.cli import app

runner = CliRunner()


def test_seed_then_list(tmp_path):
    dbp = str(tmp_path / "t.db")
    assert runner.invoke(app, ["seed-demo", "--db", dbp]).exit_code == 0
    r = runner.invoke(app, ["list", "--db", dbp])
    assert r.exit_code == 0
    assert "Gull & Lantern" in r.output
    assert "8 properties" in r.output


def test_engines_empty(tmp_path):
    r = runner.invoke(app, ["engines", "--db", str(tmp_path / "t.db")])
    assert "No detections yet" in r.output
