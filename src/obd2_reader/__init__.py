"""OBD2 reader package."""

from .reader import DiagnosticData, DiagnosticLevel, Obd2DataReader, RpmData, SpeedData

__all__ = [
    "DiagnosticData",
    "DiagnosticLevel",
    "Obd2DataReader",
    "RpmData",
    "SpeedData",
]
