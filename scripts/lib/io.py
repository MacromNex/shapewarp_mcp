"""
I/O utilities for SHAPEwarp MCP scripts.

Extracted and simplified from original use case scripts to minimize dependencies.
"""

import json
import pandas as pd
import numpy as np
from pathlib import Path
from typing import List, Dict, Any, Union, Optional
import xml.etree.ElementTree as ET


def load_json(file_path: Union[str, Path]) -> Dict[str, Any]:
    """Load JSON configuration file."""
    with open(file_path) as f:
        return json.load(f)


def save_json(data: Dict[str, Any], file_path: Union[str, Path]) -> None:
    """Save data to JSON file."""
    file_path = Path(file_path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    with open(file_path, 'w') as f:
        json.dump(data, f, indent=2)


def parse_shape_query_file(file_path: Union[str, Path]) -> List[Dict[str, Any]]:
    """
    Parse SHAPE query file format.

    Inlined from examples/use_case_1_shape_search.py:parse_query_file()

    Format:
        entry_id
        SEQUENCE
        reactivity1,reactivity2,reactivity3,...
        [blank line]

    Args:
        file_path: Path to query file

    Returns:
        List of entries with 'id', 'sequence', and 'reactivities' keys
    """
    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(f"Query file not found: {file_path}")

    query_entries = []

    with open(file_path, 'r') as f:
        lines = f.readlines()

    # Entries are 4 lines each: id, sequence, comma-separated reactivities,
    # blank separator. Malformed input must be reported, not silently skipped:
    # the shipped query_truncated_*/query_empty_sequence/query_invalid_reactivity
    # fixtures exist precisely to prove that.
    for start in range(0, len(lines), 4):
        block = lines[start:start + 4]
        if not any(line.strip() for line in block):
            continue  # trailing blank separator

        if len(block) < 3 or not block[0].strip() or not block[1].strip():
            raise ValueError(
                f"Error parsing query file {file_path}: incomplete entry near "
                f"line {start + 1} (expected '<id>', '<sequence>', "
                f"'<reactivities>' followed by a blank line)"
            )

        entry_id = block[0].strip()
        sequence = block[1].strip()
        reactivities_str = block[2].strip()

        if not reactivities_str:
            raise ValueError(
                f"Error parsing query file {file_path}: entry {entry_id!r} "
                f"(line {start + 3}) has an empty reactivity list"
            )

        reactivities = []
        for token in reactivities_str.split(','):
            token = token.strip()
            try:
                reactivities.append(float(token))
            except ValueError:
                raise ValueError(
                    f"Error parsing query file {file_path}: entry {entry_id!r} "
                    f"has a non-numeric reactivity {token!r} (use a number or NaN)"
                ) from None

        query_entries.append({
            'id': entry_id,
            'sequence': sequence,
            'reactivities': reactivities
        })

    if not query_entries:
        raise ValueError(f"Error parsing query file {file_path}: no entries found")

    return query_entries


def parse_xml_database(file_path: Union[str, Path]) -> Dict[str, Any]:
    """
    Parse XML database format.

    Inlined from examples/use_case_2_database_conversion.py:parse_xml_database()

    Args:
        file_path: Path to XML database file

    Returns:
        Dictionary with parsed database information
    """
    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(f"XML database file not found: {file_path}")

    try:
        tree = ET.parse(file_path)
        root = tree.getroot()

        database_info = {
            'metadata': {},
            'transcripts': []
        }

        # Parse metadata
        for elem in root:
            if elem.tag == 'transcript':
                transcript = {
                    'id': elem.get('id', ''),
                    'length': 0,
                    'organism': '',
                    'probe': '',
                    'reactivities': []
                }

                for child in elem:
                    if child.tag == 'sequence':
                        transcript['sequence'] = child.text or ''
                        transcript['length'] = len(transcript['sequence'])
                    elif child.tag == 'organism':
                        transcript['organism'] = child.text or ''
                    elif child.tag == 'probe':
                        transcript['probe'] = child.text or ''
                    elif child.tag == 'reactivity':
                        position = int(child.get('position', 0))
                        value = float(child.get('value', 0.0))
                        transcript['reactivities'].append({
                            'position': position,
                            'value': value
                        })

                if not transcript.get('sequence'):
                    raise ValueError(
                        f"transcript {transcript['id']!r} has no <sequence>"
                    )
                if not transcript['reactivities']:
                    raise ValueError(
                        f"transcript {transcript['id']!r} has no <reactivity> "
                        f"entries (a database entry without reactivities cannot "
                        f"be searched)"
                    )

                database_info['transcripts'].append(transcript)

        return database_info

    except Exception as e:
        raise ValueError(f"Error parsing XML database {file_path}: {e}")


def save_dataframe(df: pd.DataFrame, file_path: Union[str, Path],
                   format: str = 'csv') -> None:
    """
    Save DataFrame to file.

    Args:
        df: DataFrame to save
        file_path: Output file path
        format: File format ('csv', 'tsv', 'json')
    """
    file_path = Path(file_path)
    file_path.parent.mkdir(parents=True, exist_ok=True)

    if format.lower() == 'csv':
        df.to_csv(file_path, index=False)
    elif format.lower() == 'tsv':
        df.to_csv(file_path, sep='\t', index=False)
    elif format.lower() == 'json':
        df.to_json(file_path, orient='records', indent=2)
    else:
        raise ValueError(f"Unsupported format: {format}")



#: Top-level sections used by the shipped configs/*.json files. Values inside
#: these sections are lifted to the flat keys the scripts read.
CONFIG_SECTIONS = (
    "search", "mock_settings", "conversion", "analysis", "processing",
    "output", "classification", "validation", "general",
    "reactivity_processing", "paths",
)


def flatten_config(raw: Optional[Union[Dict[str, Any], str, Path]]) -> Dict[str, Any]:
    """Flatten the documented nested config sections into flat keys.

    The shipped ``configs/*.json`` files group settings under sections such as
    ``search``/``analysis``/``output``, but the scripts read flat keys. Without
    this the ``--config`` flag is silently ignored. Explicit top-level scalars
    win over values nested in a section; deeper dicts (e.g.
    ``classification.labels``) are left untouched.

    ``raw`` may also be a path to a JSON file: the MCP tools forward their
    ``config_file`` argument straight through, and it used to be passed as a
    *string* to code expecting a dict.
    """
    if not raw:
        return {}
    if isinstance(raw, (str, Path)):
        raw = json.loads(Path(raw).read_text())
    if not isinstance(raw, dict):
        raise ValueError("configuration must be a JSON object or a path to one")

    flat: Dict[str, Any] = {}
    for section in CONFIG_SECTIONS:
        block = raw.get(section)
        if isinstance(block, dict):
            for key, value in block.items():
                if key.startswith("_") or isinstance(value, dict):
                    continue
                flat.setdefault(key, value)

    for key, value in raw.items():
        if key.startswith("_") or isinstance(value, dict):
            continue
        flat[key] = value
    return flat


def to_jsonable(obj: Any) -> Any:
    """Recursively convert pandas/numpy objects into JSON-serialisable values.

    MCP tool payloads and ``--result-json`` files must be plain JSON, so
    DataFrames become lists of records, numpy scalars become Python scalars and
    non-finite floats (NaN/inf) become ``None``.
    """
    if obj is None or isinstance(obj, (str, bool, int)):
        return obj
    if isinstance(obj, float):
        return obj if np.isfinite(obj) else None
    if isinstance(obj, pd.DataFrame):
        return to_jsonable(obj.to_dict(orient="records"))
    if isinstance(obj, pd.Series):
        return to_jsonable(obj.to_list())
    if isinstance(obj, np.ndarray):
        return to_jsonable(obj.tolist())
    if isinstance(obj, np.generic):
        return to_jsonable(obj.item())
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [to_jsonable(v) for v in obj]
    return str(obj)

def validate_shape_data(entries: List[Dict[str, Any]]) -> List[str]:
    """
    Validate SHAPE data entries.

    Args:
        entries: List of parsed SHAPE entries

    Returns:
        List of validation error messages (empty if valid)
    """
    errors = []

    for i, entry in enumerate(entries):
        # Check required fields
        if 'id' not in entry or not entry['id']:
            errors.append(f"Entry {i}: Missing or empty ID")

        if 'sequence' not in entry or not entry['sequence']:
            errors.append(f"Entry {i}: Missing or empty sequence")

        if 'reactivities' not in entry:
            errors.append(f"Entry {i}: Missing reactivities")
            continue

        # Check sequence/reactivity length match
        seq_len = len(entry['sequence'])
        react_len = len(entry['reactivities'])

        if seq_len != react_len:
            errors.append(f"Entry {i} ({entry['id']}): Sequence length ({seq_len}) != reactivity length ({react_len})")

        # Check for valid nucleotides
        valid_bases = set('ACGTUN')
        invalid_bases = set(entry['sequence'].upper()) - valid_bases
        if invalid_bases:
            errors.append(f"Entry {i} ({entry['id']}): Invalid bases: {invalid_bases}")

    return errors