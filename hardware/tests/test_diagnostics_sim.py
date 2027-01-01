"""Software simulation tests for hardware LoRa framing, timeouts, and alarm logic.

Note: These are software simulation checks only. Physical ESP32/BME280/SX1276
hardware testing and field validation remain PENDING.
"""


def compute_checksum(payload: bytes) -> int:
    cs = 0
    for b in payload:
        cs ^= b
    return cs


def validate_lora_packet(packet: str) -> bool:
    if not isinstance(packet, str) or not (8 <= len(packet) <= 128):
        return False
    return packet.startswith("$") and packet.endswith("\n")


class SimulatedNode:
    def __init__(self, max_retries: int = 3):
        self.max_retries = max_retries
        self.lora_retries = 0
        self.lora_ok = True
        self.alarm_active = False

    def handle_timeout(self) -> bool:
        self.lora_retries += 1
        if self.lora_retries >= self.max_retries:
            self.lora_ok = False
            return False
        return True

    def recover_link(self):
        self.lora_retries = 0
        self.lora_ok = True

    def trigger_alarm(self):
        self.alarm_active = True

    def reset_alarm(self):
        self.alarm_active = False


def test_lora_packet_validation_sim():
    assert validate_lora_packet("$STN01,25.5,985.0\n") is True
    assert validate_lora_packet("STN01,25.5\n") is False
    assert validate_lora_packet("$SHORT\n") is False
    assert compute_checksum(b"STN01") == 72


def test_lora_timeout_and_recovery_sim():
    node = SimulatedNode(max_retries=3)
    assert node.handle_timeout() is True
    assert node.handle_timeout() is True
    assert node.handle_timeout() is False
    assert node.lora_ok is False
    node.recover_link()
    assert node.lora_ok is True
    assert node.lora_retries == 0


def test_alarm_activation_and_reset_sim():
    node = SimulatedNode()
    assert node.alarm_active is False
    node.trigger_alarm()
    assert node.alarm_active is True
    node.reset_alarm()
    assert node.alarm_active is False
