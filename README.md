# OBD2 Reader

Small Python project for reading OBD2 data over CAN. It currently polls vehicle speed and engine RPM, then exposes the decoded values through callback hooks.

## Repository Layout

- `src/obd2_reader/reader.py`: main implementation and CLI entry point.
- `scripts/obd2_data_reader.py`: thin wrapper for running the CLI directly.
- `package.xml`: ROS 2 package metadata for `ament_python` workflows.
- `requirements.txt`: Python dependency list.

## Requirements

- Python 3.10+
- A CAN interface supported by `python-can`
- Access to an OBD2-capable CAN bus

## Installation

```bash
python3 -m pip install -r requirements.txt
```

If you are using ROS 2 tooling, make sure the package dependencies declared in `package.xml` are available in your environment.

## Usage

Edit `src/obd2_reader/reader.py` if you need to change the CAN channel or bitrate, then run:

```bash
python3 scripts/obd2_data_reader.py
```

The script prints decoded speed, RPM, and diagnostic messages to standard output.

You can also import the package in your own code:

```python
from obd2_reader import Obd2DataReader
```

## Notes

- Default CAN channel: `can0`
- Default bitrate: `500000`
- Default polling frequency: `10 Hz`

