#!/usr/bin/env python3

import time
import logging
from dataclasses import dataclass
from typing import Callable, Optional, Dict, Any, List

import can


@dataclass
class SpeedData:
    timestamp: float
    frame_id: str
    speed_mps: float
    speed_kmh: float


@dataclass
class RpmData:
    timestamp: float
    rpm: float


@dataclass
class DiagnosticData:
    timestamp: float
    name: str
    level: int  # 0=OK, 1=WARN, 2=ERROR
    message: str
    values: Dict[str, Any]


class DiagnosticLevel:
    OK = 0
    WARN = 1
    ERROR = 2


class Obd2DataReader:
    def __init__(
        self,
        publish_frequency: float = 10.0,
        requested_pids: Optional[List[str]] = None,
        can_interface: str = "socketcan",
        can_channel: str = "can1",
        can_bitrate: int = 500000,
        on_speed: Optional[Callable[[SpeedData], None]] = None,
        on_rpm: Optional[Callable[[RpmData], None]] = None,
        on_diagnostic: Optional[Callable[[DiagnosticData], None]] = None,
    ):
        self.publish_frequency = publish_frequency
        self.requested_pids = requested_pids or ["speed", "rpm"]

        self.can_interface = can_interface
        self.can_channel = can_channel
        self.can_bitrate = can_bitrate

        self.on_speed = on_speed
        self.on_rpm = on_rpm
        self.on_diagnostic = on_diagnostic

        self.last_error_time = 0.0
        self.bus = None
        self.running = False

        self.pid_requests = {
            "speed": can.Message(
                arbitration_id=0x7DF,
                data=[0x02, 0x01, 0x0D, 0, 0, 0, 0, 0],
                is_extended_id=False,
            ),
            "rpm": can.Message(
                arbitration_id=0x7DF,
                data=[0x02, 0x01, 0x0C, 0, 0, 0, 0, 0],
                is_extended_id=False,
            ),
        }

        self.initialize_bus()

    def publish_diagnostics(
        self,
        diag_name: str,
        level: int,
        message: str,
        extra_values: Optional[Dict[str, Any]] = None,
    ):
        values = {
            "timestamp": time.time(),
        }

        if extra_values:
            values.update(extra_values)

        diag = DiagnosticData(
            timestamp=time.time(),
            name=diag_name,
            level=level,
            message=message,
            values=values,
        )

        if self.on_diagnostic:
            self.on_diagnostic(diag)
        else:
            logging.info("[DIAG] %s level=%s message=%s values=%s",
                         diag.name, diag.level, diag.message, diag.values)

    def log_error_throttled(self, diag_name: str, message: str):
        now = time.time()
        if now - self.last_error_time >= 5.0:
            self.publish_diagnostics(diag_name, DiagnosticLevel.ERROR, message)
            self.last_error_time = now

    def initialize_bus(self):
        try:
            self.bus = can.interface.Bus(
                interface=self.can_interface,
                channel=self.can_channel,
                bitrate=self.can_bitrate,
            )
            self.publish_diagnostics(
                "CAN_BUS",
                DiagnosticLevel.OK,
                "CAN bus initialization succeeded",
            )
        except Exception as e:
            error_msg = f"CAN bus initialization error: {e}"
            logging.error(error_msg)
            self.log_error_throttled("CAN_BUS", error_msg)
            self.publish_diagnostics("CAN_BUS", DiagnosticLevel.ERROR, error_msg)
            self.bus = None

    def reinitialize_bus(self):
        self.publish_diagnostics(
            "CAN_BUS",
            DiagnosticLevel.WARN,
            "Attempting CAN bus reinitialization...",
        )

        try:
            if self.bus is not None:
                self.bus.shutdown()

            self.bus = can.interface.Bus(
                interface=self.can_interface,
                channel=self.can_channel,
                bitrate=self.can_bitrate,
            )

            self.publish_diagnostics(
                "CAN_BUS",
                DiagnosticLevel.OK,
                "CAN bus reinitialization succeeded",
            )

        except Exception as e:
            error_msg = f"CAN bus reinitialization failed: {e}"
            self.log_error_throttled("CAN_BUS", error_msg)
            self.publish_diagnostics("CAN_BUS", DiagnosticLevel.ERROR, error_msg)
            self.bus = None

    def request_pid(self, pid: str):
        if self.bus is None:
            error_msg = "CAN bus not initialized. Attempting reinitialization."
            self.log_error_throttled("CAN_BUS", error_msg)
            self.publish_diagnostics("CAN_BUS", DiagnosticLevel.ERROR, error_msg)
            self.reinitialize_bus()
            return

        if pid not in self.pid_requests:
            self.publish_diagnostics(
                "OBD2",
                DiagnosticLevel.WARN,
                f"Unsupported PID requested: {pid}",
            )
            return

        try:
            self.bus.send(self.pid_requests[pid])
        except can.CanError as e:
            error_msg = f"CAN transmission error for {pid}: {e}"
            self.log_error_throttled("CAN_BUS", error_msg)
            self.publish_diagnostics("CAN_BUS", DiagnosticLevel.ERROR, error_msg)

            if "invalid" in str(e).lower():
                self.reinitialize_bus()

    def read_pid(self, pid: str, timeout: float = 0.05) -> Optional[float]:
        if self.bus is None:
            error_msg = "CAN bus not initialized. Attempting reinitialization."
            self.log_error_throttled("CAN_BUS", error_msg)
            self.publish_diagnostics("CAN_BUS", DiagnosticLevel.ERROR, error_msg)
            self.reinitialize_bus()
            return None

        end_time = time.time() + timeout

        while time.time() < end_time:
            try:
                time_left = end_time - time.time()
                if time_left <= 0:
                    break

                response = self.bus.recv(timeout=time_left)

            except can.CanError as e:
                error_msg = f"CAN reception error for {pid}: {e}"
                self.log_error_throttled("CAN_BUS", error_msg)
                self.publish_diagnostics("CAN_BUS", DiagnosticLevel.ERROR, error_msg)

                if "invalid" in str(e).lower():
                    self.reinitialize_bus()

                return None

            if response is None:
                continue

            if response.arbitration_id not in range(0x7E8, 0x7F0):
                continue

            if len(response.data) < 5:
                continue

            if response.data[1] != 0x41:
                continue

            if pid == "speed" and response.data[2] == 0x0D:
                return float(response.data[3])

            if pid == "rpm" and response.data[2] == 0x0C:
                return ((response.data[3] * 256) + response.data[4]) / 4.0

        return None

    def poll_once(self):
        timestamp = time.time()

        if "speed" in self.requested_pids:
            self.request_pid("speed")
            speed_kmh = self.read_pid("speed")

            if speed_kmh is not None:
                speed_mps = speed_kmh / 3.6

                speed_data = SpeedData(
                    timestamp=timestamp,
                    frame_id="base_link",
                    speed_mps=speed_mps,
                    speed_kmh=speed_kmh,
                )

                if self.on_speed:
                    self.on_speed(speed_data)

                self.publish_diagnostics(
                    "SPEED",
                    DiagnosticLevel.OK,
                    f"Speed OK: {speed_mps:.2f} m/s",
                    extra_values={
                        "speed_mps": speed_mps,
                        "speed_kmh": speed_kmh,
                    },
                )
            else:
                warning_msg = "Failed to obtain speed or connection lost"
                self.log_error_throttled("SPEED", warning_msg)
                self.publish_diagnostics("SPEED", DiagnosticLevel.WARN, warning_msg)

        if "rpm" in self.requested_pids:
            self.request_pid("rpm")
            rpm = self.read_pid("rpm")

            if rpm is not None:
                rpm_data = RpmData(
                    timestamp=timestamp,
                    rpm=rpm,
                )

                if self.on_rpm:
                    self.on_rpm(rpm_data)

                self.publish_diagnostics(
                    "RPM",
                    DiagnosticLevel.OK,
                    f"RPM OK: {rpm:.2f}",
                    extra_values={"rpm": rpm},
                )
            else:
                warning_msg = "Failed to obtain RPM or connection lost"
                self.log_error_throttled("RPM", warning_msg)
                self.publish_diagnostics("RPM", DiagnosticLevel.WARN, warning_msg)

    def run_forever(self):
        self.running = True
        interval_sec = 1.0 / self.publish_frequency

        try:
            while self.running:
                start = time.time()
                self.poll_once()

                elapsed = time.time() - start
                sleep_time = max(0.0, interval_sec - elapsed)
                time.sleep(sleep_time)

        except KeyboardInterrupt:
            pass
        finally:
            self.shutdown()

    def stop(self):
        self.running = False

    def shutdown(self):
        if self.bus is not None:
            self.bus.shutdown()
            self.bus = None


def handle_speed(data: SpeedData):
    print(
        f"[SPEED] timestamp={data.timestamp:.3f}, "
        f"speed={data.speed_mps:.2f} m/s "
        f"({data.speed_kmh:.2f} km/h), "
        f"frame_id={data.frame_id}"
    )


def handle_rpm(data: RpmData):
    print(f"[RPM] timestamp={data.timestamp:.3f}, rpm={data.rpm:.2f}")


def handle_diagnostic(data: DiagnosticData):
    level_name = {
        DiagnosticLevel.OK: "OK",
        DiagnosticLevel.WARN: "WARN",
        DiagnosticLevel.ERROR: "ERROR",
    }.get(data.level, "UNKNOWN")

    print(
        f"[DIAG:{level_name}] {data.name}: {data.message} "
        f"values={data.values}"
    )


def main():
    logging.basicConfig(level=logging.INFO)

    reader = Obd2DataReader(
        publish_frequency=10.0,
        requested_pids=["speed", "rpm"],
        can_interface="socketcan",
        can_channel="can0",
        can_bitrate=500000,
        on_speed=handle_speed,
        on_rpm=handle_rpm,
        on_diagnostic=handle_diagnostic,
    )

    reader.run_forever()


if __name__ == "__main__":
    main()
