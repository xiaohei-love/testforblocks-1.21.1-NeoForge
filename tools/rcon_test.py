#!/usr/bin/env python3
"""End-to-end checks for the restored /testforblocks command.

Starts from an already-running dedicated test server with RCON enabled:
  host=127.0.0.1 port=25576 password=testforblocks

Only the Python standard library is used.
"""

from __future__ import annotations

import argparse
import socket
import struct
import sys
import time
from dataclasses import dataclass


class RconError(RuntimeError):
    pass


class RconClient:
    def __init__(self, host: str, port: int, password: str, timeout: float = 5.0) -> None:
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.settimeout(timeout)
        self.next_request_id = 1
        self._send(1, 3, password)
        response_id, _response_type, _body = self._receive()
        if response_id == -1:
            raise RconError("RCON authentication failed")
        if response_id != 1:
            raise RconError(f"Unexpected RCON login response id: {response_id}")
        self.next_request_id = 2

    def close(self) -> None:
        self.sock.close()

    def _send(self, request_id: int, packet_type: int, payload: str) -> None:
        body = payload.encode("utf-8") + b"\x00\x00"
        packet = struct.pack("<ii", request_id, packet_type) + body
        self.sock.sendall(struct.pack("<i", len(packet)) + packet)

    def _recv_exact(self, length: int) -> bytes:
        chunks: list[bytes] = []
        remaining = length
        while remaining:
            chunk = self.sock.recv(remaining)
            if not chunk:
                raise RconError("RCON connection closed")
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    def _receive(self) -> tuple[int, int, str]:
        length = struct.unpack("<i", self._recv_exact(4))[0]
        if length < 10:
            raise RconError(f"Invalid RCON packet length: {length}")
        packet = self._recv_exact(length)
        request_id, packet_type = struct.unpack("<ii", packet[:8])
        body = packet[8:-2].decode("utf-8", errors="replace")
        return request_id, packet_type, body

    def command(self, command: str, timeout: float = 5.0) -> str:
        request_id = self.next_request_id
        self.next_request_id += 1
        self._send(request_id, 2, command)

        chunks: list[str] = []
        deadline = time.monotonic() + timeout
        self.sock.settimeout(timeout)
        while time.monotonic() < deadline:
            try:
                response_id, response_type, body = self._receive()
            except socket.timeout:
                if chunks:
                    break
                raise
            if response_id == request_id and response_type == 0:
                chunks.append(body)
                # RCON can split a long response across several packets.
                self.sock.settimeout(0.1)
                continue
            if response_id == request_id and response_type != 0:
                raise RconError(f"Unexpected RCON response type: {response_type}")
        self.sock.settimeout(timeout)
        return "".join(chunks)

    def __enter__(self) -> "RconClient":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


@dataclass
class Check:
    command: str
    contains: str | None = None
    missing: str | None = None
    label: str = ""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=25576)
    parser.add_argument("--password", default="testforblocks")
    parser.add_argument("--wait", type=float, default=180.0)
    parser.add_argument("--keep-running", action="store_true")
    args = parser.parse_args()

    client: RconClient | None = None
    deadline = time.monotonic() + args.wait
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        try:
            client = RconClient(args.host, args.port, args.password)
            break
        except (OSError, RconError) as exc:
            last_error = exc
            time.sleep(1.0)
    if client is None:
        print(f"Could not connect to RCON: {last_error}", file=sys.stderr)
        return 2

    failures: list[str] = []
    responses: list[tuple[str, str]] = []

    def run(command: str, label: str = "") -> str:
        try:
            response = client.command(command)
        except Exception as exc:  # noqa: BLE001 - report and continue
            response = f"<RCON ERROR: {exc}>"
        responses.append((command, response))
        print(f"\n[{label or command}]")
        print(f"> {command}")
        print(response.replace("\r", "").strip() or "<empty response>")
        return response

    def check(command: str, contains: str | None = None, label: str = "") -> str:
        response = run(command, label)
        if contains is not None and contains not in response:
            failures.append(f"{label or command}: expected {contains!r}, got {response!r}")
        return response

    def check_failure(command: str, label: str) -> None:
        response = check(command, "Source and destination are not identical", label)
        if "blocks compared" in response:
            failures.append(f"{label}: failure response unexpectedly contained a success message")

    def wait_ticks(seconds: float = 0.5) -> None:
        time.sleep(seconds)

    try:
        run("gamerule commandBlockOutput false", "setup: silence command block chat")
        run("forceload add 0 0 127 63", "setup: keep the test chunks loaded without players")
        wait_ticks(1.0)
        run("fill 0 0 0 120 6 30 air", "setup: clear test area")

        # --- 1. Basic all-mode comparison ---------------------------------
        run("fill 10 0 10 12 1 11 stone", "basic: build source")
        run("fill 30 0 10 32 1 11 stone", "basic: build destination")
        check("testforblocks 10 0 10 12 1 11 30 0 10", "12 blocks compared", "basic: all matches")

        run("setblock 32 1 11 oak_planks", "basic: change one destination block")
        check_failure("testforblocks 10 0 10 12 1 11 30 0 10", "basic: mismatch fails")
        check_failure("testforblocks 10 0 10 12 1 11 30 0 10 masked", "basic: masked still checks non-air")
        run("setblock 32 1 11 stone", "basic: restore destination block")

        # --- 2. masked / all mode ----------------------------------------
        run("setblock 10 0 10 air", "masked: make one source block air")
        check_failure("testforblocks 10 0 10 12 1 11 30 0 10", "masked: default mode is all")
        check("testforblocks 10 0 10 12 1 11 30 0 10 masked", "11 blocks compared", "masked: source air is skipped")
        check_failure("testforblocks 10 0 10 12 1 11 30 0 10 all", "masked: explicit all fails")
        run("setblock 30 0 10 oak_planks", "masked: put a block under source air")
        check("testforblocks 10 0 10 12 1 11 30 0 10 masked", "11 blocks compared", "masked: destination under source air is ignored")

        run("setblock 30 0 10 stone", "masked: restore destination air cell")
        run("setblock 10 0 10 stone", "masked: restore source air cell")

        # --- 3. destination orientation -----------------------------------
        run("setblock 10 0 20 stone", "orientation: source begin-side")
        run("setblock 11 0 20 oak_planks", "orientation: source end-side")
        run("setblock 59 0 20 stone", "orientation: destination matches begin")
        run("setblock 60 0 20 oak_planks", "orientation: destination matches end")
        check("testforblocks 10 0 20 11 0 20 59 0 20", "2 blocks compared", "orientation: forward order")
        check("testforblocks 11 0 20 10 0 20 60 0 20", "2 blocks compared", "orientation: reversed corners")

        run("setblock 59 0 20 oak_planks", "orientation: swap destination begin")
        run("setblock 60 0 20 stone", "orientation: swap destination end")
        check_failure("testforblocks 11 0 20 10 0 20 60 0 20", "orientation: reversed mismatch detected")

        # --- 4. negative build height -------------------------------------
        run("fill 10 -3 21 11 -2 21 stone", "negative-y: source")
        run("fill 60 -2 21 61 -1 21 stone", "negative-y: destination")
        check("testforblocks 10 -3 21 11 -2 21 60 -2 21", "4 blocks compared", "negative-y: compare below y=0")

        # --- 5. block state properties ------------------------------------
        run("setblock 20 0 12 oak_stairs[facing=east]", "blockstate: source stairs")
        run("setblock 40 0 12 oak_stairs[facing=west]", "blockstate: destination stairs")
        check_failure("testforblocks 20 0 12 20 0 12 40 0 12", "blockstate: facing mismatch")
        run("setblock 40 0 12 oak_stairs[facing=east]", "blockstate: destination stairs match")
        check("testforblocks 20 0 12 20 0 12 40 0 12", "1 blocks compared", "blockstate: facing match")

        # --- 6. block entity NBT, coordinates ignored ---------------------
        run("setblock 20 0 10 chest", "nbt: source chest")
        run("setblock 40 0 10 chest", "nbt: destination chest")
        run("item replace block 20 0 10 container.0 with diamond 3", "nbt: source contents")
        run("item replace block 40 0 10 container.0 with diamond 3", "nbt: destination contents")
        check("testforblocks 20 0 10 20 0 10 40 0 10", "1 blocks compared", "nbt: identical chests at different coordinates")

        run("item replace block 40 0 10 container.0 with diamond 2", "nbt: change destination count")
        check_failure("testforblocks 20 0 10 20 0 10 40 0 10", "nbt: different contents fail")
        check_failure("testforblocks 20 0 10 20 0 10 40 0 10 masked", "nbt: masked does not skip non-air chest")
        run("item replace block 40 0 10 container.0 with diamond 3", "nbt: restore destination count")
        check("testforblocks 20 0 10 20 0 10 40 0 10", "1 blocks compared", "nbt: contents match again")

        # --- 7. errors and limits ------------------------------------------
        check(
            "testforblocks 0 0 0 80 80 79 100 0 0",
            "Too many blocks in the specified area (524880 > 524288)",
            "limit: 524880 blocks rejected",
        )
        check(
            "testforblocks 5000 0 5000 5000 0 5000 6000 0 6000",
            "Cannot access blocks outside of the world",
            "unloaded: source and destination are not loaded",
        )
        unloaded_check = run("execute if loaded 5000 0 5000 run seed", "unloaded: verify no chunk was loaded")
        if "Seed:" in unloaded_check:
            failures.append("unloaded: command loaded the far chunk")
        loaded_check = run("execute if loaded 10 0 10 run seed", "loaded: control check")
        if "Seed:" not in loaded_check:
            failures.append("loaded: control /execute if loaded did not run /seed")

        # --- 8. command block execution ------------------------------------
        run("fill 70 0 10 72 1 11 stone", "command-block: build source")
        run("fill 90 0 10 92 1 11 stone", "command-block: build destination")
        run("setblock 10 4 25 command_block", "command-block: success block")
        run(
            'data merge block 10 4 25 {Command:"testforblocks 70 0 10 72 1 11 90 0 10",TrackOutput:1b,SuccessCount:0}',
            "command-block: success command",
        )
        run("setblock 10 5 25 redstone_block", "command-block: trigger success")
        wait_ticks()
        success_data = check("data get block 10 4 25", "SuccessCount: 1", "command-block: success count")
        if "blocks compared" not in success_data:
            failures.append(f"command-block: LastOutput did not contain the success message: {success_data!r}")

        run("setblock 92 1 11 oak_planks", "command-block: break destination")
        run("setblock 10 4 27 command_block", "command-block: failure block")
        run(
            'data merge block 10 4 27 {Command:"testforblocks 70 0 10 72 1 11 90 0 10",TrackOutput:1b,SuccessCount:0}',
            "command-block: failure command",
        )
        run("setblock 10 5 27 redstone_block", "command-block: trigger failure")
        wait_ticks()
        failure_data = check("data get block 10 4 27", "SuccessCount: 0", "command-block: failure count")
        if "Source and destination are not identical" not in failure_data:
            failures.append(f"command-block: LastOutput did not contain the failure message: {failure_data!r}")

        # Useful for debugging when an assertion fails.
        print("\n================ SUMMARY ================")
        print(f"commands executed: {len(responses)}")
        if failures:
            print(f"FAILURES ({len(failures)}):")
            for failure in failures:
                print(f" - {failure}")
        else:
            print("ALL CHECKS PASSED")
        return 1 if failures else 0
    finally:
        if not args.keep_running:
            try:
                client.command("stop", timeout=2.0)
            except Exception:  # noqa: BLE001 - the server may already be stopping
                pass
        client.close()


if __name__ == "__main__":
    raise SystemExit(main())
