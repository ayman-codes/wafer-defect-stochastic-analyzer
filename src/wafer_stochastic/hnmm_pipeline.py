"""Phase 06 HnMM teacher-student pipeline driver.

Licensed under the MIT License.
"""

import os
import sys
import tempfile
from importlib import resources
from pathlib import Path

import numpy as np
import pandas as pd

from . import classifier as classifier_module
from . import features as features_module
from . import hnmm_proxel as hnmm_proxel_module

__all__ = ["execute_pipeline", "generate_ground_truth", "main"]

LABEL_COLUMNS = ["Time", "Result", "Source_Label", "Original_File"]
VALID_RESULTS = {"OK", "D"}
LABEL_MAP = {"Source0": 0, "Source1": 1}


def _validate_protocol(frame, file_id):
    """Validate and normalize one protocol trace.

    Args:
        frame: Raw Time/Result rows for a single protocol.
        file_id: Protocol identifier used in error messages.

    Returns:
        A validated copy with float times and string results.

    Raises:
        ValueError: For empty, malformed, non-finite or unordered input.
    """
    if frame is None or len(frame) == 0:
        raise ValueError(f"protocol {file_id} is empty")
    if "Time" not in frame.columns or "Result" not in frame.columns:
        raise ValueError(f"protocol {file_id} must contain Time and Result columns")
    try:
        times = pd.to_numeric(frame["Time"], errors="raise").astype(float)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"protocol {file_id} has non-numeric timestamps") from exc
    if not np.isfinite(times.to_numpy(dtype=float)).all():
        raise ValueError(f"protocol {file_id} has missing or non-finite timestamps")
    if len(times) > 1 and bool((times.diff().dropna() < 0).any()):
        raise ValueError(f"protocol {file_id} timestamps must be nondecreasing")
    results = frame["Result"]
    if results.isna().any():
        raise ValueError(f"protocol {file_id} has missing observations")
    cleaned_results = results.astype(str).str.strip()
    if not set(cleaned_results.unique()) <= VALID_RESULTS:
        raise ValueError(f"protocol {file_id} has unknown observations")
    return pd.DataFrame(
        {"Time": times.to_numpy(dtype=float), "Result": cleaned_results.to_numpy()}
    )


def _load_protocols_csv(path):
    """Load and validate a bundled-schema protocols CSV file."""
    try:
        frame = pd.read_csv(path, dtype={"Original_File": str, "Result": str})
    except Exception as exc:
        raise ValueError(f"unable to read protocol CSV {path}: {exc}") from exc
    if len(frame) == 0:
        raise ValueError("protocol CSV is empty")
    for column in ["Original_File", "Time", "Result"]:
        if column not in frame.columns:
            raise ValueError(f"protocol CSV is missing the {column} column")
    if frame["Original_File"].isna().any():
        raise ValueError("protocol CSV has missing protocol identifiers")
    groups = []
    for file_id, group in frame.groupby("Original_File", sort=False):
        cleaned_id = str(file_id).strip()
        if not cleaned_id:
            raise ValueError("protocol CSV has an empty protocol identifier")
        groups.append((cleaned_id, _validate_protocol(group, cleaned_id)))
    return groups


def _load_legacy_text(path):
    """Load and validate one legacy whitespace-separated protocol text file."""
    try:
        frame = pd.read_csv(
            path,
            sep=r"\s+",
            header=None,
            names=["Time", "Result"],
            dtype={"Result": str},
        )
    except Exception as exc:
        raise ValueError(f"unable to read protocol trace {path}: {exc}") from exc
    return _validate_protocol(frame, path.stem)


def _load_input_directory(data_dir):
    """Load protocols from a protocols.csv or legacy text directory."""
    data_path = Path(data_dir)
    if data_path.is_file():
        return _load_protocol_path(data_path)
    if not data_path.is_dir():
        raise ValueError(f"protocol input does not exist: {data_path}")
    bundled = data_path / "protocols.csv"
    if bundled.is_file():
        return _load_protocols_csv(bundled)
    text_files = sorted(data_path.glob("protocol*.txt"))
    if not text_files:
        raise ValueError(f"no protocol files located in {data_path}")
    return [(path.stem, _load_legacy_text(path)) for path in text_files]


def _load_protocol_path(path):
    """Load protocols from a CSV file, text file or directory path."""
    input_path = Path(path)
    if input_path.is_dir():
        return _load_input_directory(input_path)
    if not input_path.is_file():
        raise ValueError(f"protocol input does not exist: {input_path}")
    if input_path.suffix.lower() == ".csv":
        return _load_protocols_csv(input_path)
    if input_path.suffix.lower() == ".txt":
        return [(input_path.stem, _load_legacy_text(input_path))]
    raise ValueError(f"unsupported protocol input: {input_path}")


def _default_protocol_path():
    """Resolve the installed bundled protocols.csv resource."""
    try:
        resource = resources.files("wafer_stochastic.data") / "protocols.csv"
        candidate = Path(str(resource))
        if candidate.is_file():
            return candidate
    except (FileNotFoundError, ModuleNotFoundError, TypeError):
        pass
    return Path(__file__).resolve().parent / "data" / "protocols.csv"


def _label_protocol(file_id, rows):
    """Label one protocol with a fresh teacher and caching disabled."""
    sim = hnmm_proxel_module.ProxelSimulation(
        dt=1.0, pruning_strategy="beam", beam_width=100, cache_dir=None
    )
    labeled = sim.memorize(rows.copy(), trace_name=f"{file_id}_log_v1", log_interval=0)
    if "Source_Label" not in labeled.columns:
        raise ValueError(f"label generation failed for {file_id}")
    if len(labeled) != len(rows):
        raise ValueError(f"label count mismatch for {file_id}")
    labels = labeled["Source_Label"]
    if labels.isna().any() or not set(labels.unique()) <= set(LABEL_MAP):
        raise ValueError(f"unmapped or missing labels for {file_id}")
    return pd.DataFrame(
        {
            "Time": rows["Time"].to_numpy(dtype=float),
            "Result": rows["Result"].astype(str).to_numpy(),
            "Source_Label": labels.map(LABEL_MAP).astype(int).to_numpy(),
            "Original_File": [file_id] * len(rows),
        }
    )[LABEL_COLUMNS]


def _generate_labeled_frame(groups):
    """Label every protocol independently and combine the results."""
    if not groups:
        raise ValueError("no protocol input was provided")
    parts = [_label_protocol(file_id, rows) for file_id, rows in groups]
    combined = pd.concat(parts, ignore_index=True)
    if len(combined) == 0:
        raise ValueError("no labelled rows were produced")
    return combined


def _write_csv_atomic(path, frame):
    """Write one CSV by safe replacement in its parent directory."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".tmp",
            dir=target.parent,
            delete=False,
            encoding="utf-8",
        ) as handle:
            temp_path = Path(handle.name)
        frame.to_csv(temp_path, index=False)
        os.replace(temp_path, target)
        temp_path = None
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()


def generate_ground_truth(data_dir, output_path):
    """Generate labelled ground truth from legacy traces or protocols.csv.

    Args:
        data_dir: Directory of legacy ``protocol*.txt`` files, a directory
            containing ``protocols.csv``, or a single protocol file.
        output_path: Destination for ``labeled_dataset_combined.csv`` data.

    Returns:
        The combined labelled frame with numeric ``Source_Label`` values.
    """
    print(f"Executing batch HnMM solver on {data_dir}...")
    if Path(data_dir).is_dir():
        groups = _load_input_directory(data_dir)
    else:
        groups = _load_protocol_path(data_dir)
    for file_id, _rows in groups:
        print(f"Processing trace: {file_id}")
    combined = _generate_labeled_frame(groups)
    _write_csv_atomic(Path(output_path), combined)
    print(f"Ground truth generation complete. Total vectors: {len(combined)}")
    return combined


def execute_pipeline(*, protocol_path=None, output_dir=None):
    """Run the full Phase 06 pipeline from current protocol input.

    Args:
        protocol_path: Optional CSV path, text file or input directory.
            Defaults to the installed bundled protocol resource.
        output_dir: Optional output directory. Defaults to
            ``outputs/phase06/`` under the caller's current directory.
    """
    source = _default_protocol_path() if protocol_path is None else Path(protocol_path)
    groups = _load_protocol_path(source)
    combined = _generate_labeled_frame(groups)
    featured = features_module.FeatureEngineer.process_batch(combined.copy())
    if len(featured) != len(combined):
        raise ValueError("feature row count does not match labelled row count")
    print("Executing XGBoost Student Model cross-validation...")
    ml_system = classifier_module.XGBoostStudentModel()
    scores = ml_system.evaluate_cv(featured)
    print("\n=== Pipeline Execution Results ===")
    for i, score in enumerate(scores):
        print(f"Fold {i + 1} Accuracy: {score:.4f}")
    print(f"Mean Accuracy:    {scores.mean():.4f}")
    print(f"Standard Dev:     {scores.std():.4f}")
    selected_output = (
        Path.cwd() / "outputs" / "phase06" if output_dir is None else Path(output_dir)
    )
    _write_csv_atomic(selected_output / "labeled_dataset_combined.csv", combined)
    _write_csv_atomic(selected_output / "labeled_dataset_with_features.csv", featured)
    print(f"Pipeline outputs written to {selected_output}")


def main(protocol_path=None, output_dir=None) -> int:
    """Run the pipeline entrypoint, reporting failures on stderr."""
    try:
        execute_pipeline(protocol_path=protocol_path, output_dir=output_dir)
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"Error: {exc}", file=sys.stderr)
        return 1
