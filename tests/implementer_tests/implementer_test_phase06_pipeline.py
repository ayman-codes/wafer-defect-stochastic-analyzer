"""Implementer regression tests for the Phase 06 pipeline contract."""

import pandas as pd
import pytest

from wafer_stochastic import hnmm_pipeline

ROWS_A = [
    (100.0, "OK"),
    (220.0, "OK"),
    (370.0, "D"),
    (490.0, "OK"),
    (640.0, "D"),
]
ROWS_B = [
    (100.0, "D"),
    (300.0, "OK"),
    (410.0, "OK"),
    (700.0, "D"),
    (760.0, "OK"),
]


def write_protocols_csv(path, groups):
    """Write a bundled-schema protocols CSV from ordered row groups."""
    lines = ["Original_File,Time,Result"]
    for file_id, rows in groups:
        for time_value, result in rows:
            lines.append(f"{file_id},{time_value},{result}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_generate_ground_truth_from_legacy_text_dir(tmp_path):
    """Legacy protocol text files still produce a labelled combined frame."""
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    for name, rows in [("protocol1.txt", ROWS_A), ("protocol2.txt", ROWS_B)]:
        text = "".join(f"{time_value} {result}\n" for time_value, result in rows)
        (data_dir / name).write_text(text, encoding="utf-8")
    output_path = tmp_path / "labeled.csv"
    result = hnmm_pipeline.generate_ground_truth(str(data_dir), str(output_path))
    assert list(result.columns) == ["Time", "Result", "Source_Label", "Original_File"]
    assert len(result) == 10
    assert set(result["Source_Label"]) == {0, 1}
    written = pd.read_csv(output_path)
    assert list(written["Source_Label"]) == list(result["Source_Label"])


def test_generate_ground_truth_from_csv_directory(tmp_path):
    """A directory containing protocols.csv is accepted as ground-truth input."""
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    write_protocols_csv(data_dir / "protocols.csv", [("protocol1", ROWS_A)])
    output_path = tmp_path / "labeled.csv"
    result = hnmm_pipeline.generate_ground_truth(str(data_dir), str(output_path))
    assert len(result) == 5
    assert list(result["Original_File"]) == ["protocol1"] * 5


def test_execute_pipeline_publishes_both_csvs(tmp_path):
    """A successful pipeline run writes combined and featured CSVs."""
    protocol_path = write_protocols_csv(
        tmp_path / "protocols.csv",
        [("protocol1", ROWS_A), ("protocol2", ROWS_B)],
    )
    output_dir = tmp_path / "outputs"
    hnmm_pipeline.execute_pipeline(
        protocol_path=str(protocol_path), output_dir=str(output_dir)
    )
    combined = pd.read_csv(output_dir / "labeled_dataset_combined.csv")
    featured = pd.read_csv(output_dir / "labeled_dataset_with_features.csv")
    assert list(combined.columns) == ["Time", "Result", "Source_Label", "Original_File"]
    assert len(combined) == 10
    assert set(combined["Source_Label"]) == {0, 1}
    for column in ["Delta_T", "Lag_Delta_1", "Rolling_Mean_3", "Is_Defect"]:
        assert column in featured.columns
    assert len(featured) == 10


def test_execute_pipeline_never_reuses_existing_outputs(tmp_path):
    """Pre-existing generated CSVs are ignored and replaced by fresh results."""
    protocol_path = write_protocols_csv(
        tmp_path / "protocols.csv", [("protocol1", ROWS_A), ("protocol2", ROWS_B)]
    )
    output_dir = tmp_path / "outputs"
    output_dir.mkdir()
    (output_dir / "labeled_dataset_combined.csv").write_text(
        "Time,Result,Source_Label,Original_File\n1,OK,0,protocol1\n", encoding="utf-8"
    )
    (output_dir / "labeled_dataset_with_features.csv").write_text(
        "sentinel\n", encoding="utf-8"
    )
    hnmm_pipeline.execute_pipeline(
        protocol_path=str(protocol_path), output_dir=str(output_dir)
    )
    combined = pd.read_csv(output_dir / "labeled_dataset_combined.csv")
    assert len(combined) == 10


def test_protocols_are_processed_independently(tmp_path):
    """Identical traces under different IDs get identical fresh labels."""
    protocol_path = write_protocols_csv(
        tmp_path / "protocols.csv",
        [("protocol1", ROWS_A), ("protocol2", ROWS_A)],
    )
    output_dir = tmp_path / "outputs"
    hnmm_pipeline.execute_pipeline(
        protocol_path=str(protocol_path), output_dir=str(output_dir)
    )
    combined = pd.read_csv(output_dir / "labeled_dataset_combined.csv")
    featured = pd.read_csv(output_dir / "labeled_dataset_with_features.csv")
    labels1 = combined.loc[
        combined["Original_File"] == "protocol1", "Source_Label"
    ].tolist()
    labels2 = combined.loc[
        combined["Original_File"] == "protocol2", "Source_Label"
    ].tolist()
    assert labels1 == labels2
    first_deltas = featured.groupby("Original_File").head(1)["Delta_T"].tolist()
    assert first_deltas == [100.0, 100.0]


@pytest.mark.parametrize(
    "rows",
    [
        [(200.0, "OK"), (100.0, "OK")],
        [(100.0, "OK"), (200.0, "X")],
        [(100.0, "OK"), (float("inf"), "D")],
    ],
)
def test_malformed_protocols_rejected_without_publishing(tmp_path, rows):
    """Malformed timestamps or observations raise and publish nothing."""
    protocol_path = tmp_path / "protocols.csv"
    lines = ["Original_File,Time,Result"]
    for time_value, result in rows:
        lines.append(f"protocol1,{time_value},{result}")
    protocol_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    output_dir = tmp_path / "outputs"
    with pytest.raises(ValueError):
        hnmm_pipeline.execute_pipeline(
            protocol_path=str(protocol_path), output_dir=str(output_dir)
        )
    assert not (output_dir / "labeled_dataset_combined.csv").exists()
    assert not (output_dir / "labeled_dataset_with_features.csv").exists()


def test_empty_protocols_rejected(tmp_path):
    """A header-only protocol CSV raises ValueError."""
    protocol_path = tmp_path / "protocols.csv"
    protocol_path.write_text("Original_File,Time,Result\n", encoding="utf-8")
    with pytest.raises(ValueError):
        hnmm_pipeline.execute_pipeline(
            protocol_path=str(protocol_path), output_dir=str(tmp_path / "outputs")
        )


def test_failed_run_leaves_existing_outputs_unchanged(tmp_path):
    """A failed run does not truncate or partially replace prior outputs."""
    protocol_path = write_protocols_csv(
        tmp_path / "protocols.csv", [("protocol1", [(200.0, "OK"), (100.0, "OK")])]
    )
    output_dir = tmp_path / "outputs"
    output_dir.mkdir()
    sentinel = "sentinel-content\n"
    (output_dir / "labeled_dataset_combined.csv").write_text(sentinel, encoding="utf-8")
    with pytest.raises(ValueError):
        hnmm_pipeline.execute_pipeline(
            protocol_path=str(protocol_path), output_dir=str(output_dir)
        )
    kept = (output_dir / "labeled_dataset_combined.csv").read_text(encoding="utf-8")
    assert kept == sentinel


def test_pipeline_main_reports_failure_as_nonzero(monkeypatch, capsys):
    """The pipeline entrypoint reports errors on stderr and returns nonzero."""

    def failing_execute_pipeline(*, protocol_path=None, output_dir=None):
        raise ValueError("forced pipeline failure")

    monkeypatch.setattr(hnmm_pipeline, "execute_pipeline", failing_execute_pipeline)
    assert hnmm_pipeline.main() == 1
    assert "forced pipeline failure" in capsys.readouterr().err


def test_default_protocol_resource_counts(tmp_path):
    """The bundled resource contains all 2098 rows in five protocols."""
    output_dir = tmp_path / "outputs"
    hnmm_pipeline.execute_pipeline(output_dir=str(output_dir))
    combined = pd.read_csv(output_dir / "labeled_dataset_combined.csv")
    counts = combined["Original_File"].value_counts().sort_index()
    assert len(combined) == 2098
    assert counts.to_dict() == {
        "protocol1": 149,
        "protocol2": 147,
        "protocol3": 151,
        "protocol4": 147,
        "protocol5": 1504,
    }
