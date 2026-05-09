"""
feishu_ws.py — 飞书 WebSocket v2 客户端 (protobuf 帧解码)

飞书 WS v2 使用 protobuf 编码的 Frame 消息传输事件。
本模块提供手动 protobuf 解码（不依赖 lark_oapi 的 vendored protobuf）。
"""

import json
import struct
from typing import Any


# ── Minimal protobuf wire format decoder ──────────────────────────

def _decode_varint(data: bytes, offset: int = 0):
    """Decode a protobuf varint. Returns (value, new_offset)."""
    value = 0
    shift = 0
    while offset < len(data):
        byte = data[offset]
        offset += 1
        value |= (byte & 0x7F) << shift
        if not (byte & 0x80):
            return value, offset
        shift += 7
    raise ValueError("Truncated varint")


def _decode_wire_type(tag: int) -> int:
    return tag & 0x07


def _decode_field_number(tag: int) -> int:
    return tag >> 3


class ProtoHeader:
    """Minimal Header message equivalent to pbbp2.Header"""
    __slots__ = ('key', 'value')

    def __init__(self):
        self.key = ''
        self.value = ''


class ProtoFrame:
    """Minimal Frame message equivalent to pbbp2.Frame"""
    __slots__ = ('SeqID', 'LogID', 'service', 'method',
                 'headers', 'payload_encoding', 'payload_type',
                 'payload', 'LogIDNew')

    def __init__(self):
        self.SeqID = 0
        self.LogID = 0
        self.service = 0
        self.method = 0
        self.headers: list[ProtoHeader] = []
        self.payload_encoding = ''
        self.payload_type = ''
        self.payload = b''
        self.LogIDNew = ''


def decode_frame(data: bytes) -> ProtoFrame:
    """
    Decode a protobuf Frame from raw bytes.
    Frame wire format (from pbbp2_pb2.py):
      required uint64 SeqID = 1;   (varint)
      required uint64 LogID = 2;   (varint)
      required int32 service = 3;  (varint)
      required int32 method = 4;   (varint)
      repeated Header headers = 5; (length-delimited)
      optional string payload_encoding = 6; (length-delimited)
      optional string payload_type = 7;     (length-delimited)
      optional bytes payload = 8;           (length-delimited)
      optional string LogIDNew = 9;         (length-delimited)

    Header:
      required string key = 1;
      required string value = 2;
    """
    frame = ProtoFrame()
    offset = 0

    while offset < len(data):
        tag, offset = _decode_varint(data, offset)
        fn = _decode_field_number(tag)
        wt = _decode_wire_type(tag)

        if fn == 0:
            # 0x00 padding byte — tag already consumed by _decode_varint, skip
            continue

        if wt == 0:  # varint
            value, offset = _decode_varint(data, offset)
            if fn == 1:
                frame.SeqID = value
            elif fn == 2:
                frame.LogID = value
            elif fn == 3:
                frame.service = value
            elif fn == 4:
                frame.method = value
        elif wt == 2:  # length-delimited
            length, offset = _decode_varint(data, offset)
            value = data[offset:offset + length]
            offset += length
            if fn == 5:
                # embedded Header message
                header = _decode_header(value)
                frame.headers.append(header)
            elif fn == 6:
                frame.payload_encoding = value.decode('utf-8', errors='replace')
            elif fn == 7:
                frame.payload_type = value.decode('utf-8', errors='replace')
            elif fn == 8:
                frame.payload = value
            elif fn == 9:
                frame.LogIDNew = value.decode('utf-8', errors='replace')
        elif wt == 1:  # 64-bit
            offset += 8
        elif wt == 5:  # 32-bit
            offset += 4
        else:
            # Unknown wire type — stop parsing (trailing data after protobuf)
            break

    return frame


def _decode_header(data: bytes) -> ProtoHeader:
    """Decode a Header embedded message."""
    h = ProtoHeader()
    offset = 0
    while offset < len(data):
        tag, offset = _decode_varint(data, offset)
        fn = _decode_field_number(tag)
        wt = _decode_wire_type(tag)
        if wt == 2:  # string
            length, offset = _decode_varint(data, offset)
            value = data[offset:offset + length].decode('utf-8', errors='replace')
            offset += length
            if fn == 1:
                h.key = value
            elif fn == 2:
                h.value = value
        else:
            raise ValueError(f"Bad wire type {wt} in Header")
    return h


def encode_frame(frame: ProtoFrame) -> bytes:
    """
    Encode a ProtoFrame back to protobuf bytes.
    Used for sending pong/ack frames.
    """
    parts = []

    def _add_varint(fn: int, value: int):
        tag = fn << 3  # wire_type 0
        parts.append(_encode_varint(tag))
        parts.append(_encode_varint(value))

    def _add_delimited(fn: int, value: bytes):
        tag = (fn << 3) | 2  # wire_type 2
        parts.append(_encode_varint(tag))
        parts.append(_encode_varint(len(value)))
        parts.append(value)

    if frame.SeqID:
        _add_varint(1, frame.SeqID)
    if frame.LogID:
        _add_varint(2, frame.LogID)
    if frame.service:
        _add_varint(3, frame.service)
    if frame.method:
        _add_varint(4, frame.method)
    for h in frame.headers:
        hdr_data = _encode_header(h)
        _add_delimited(5, hdr_data)
    if frame.payload_encoding:
        _add_delimited(6, frame.payload_encoding.encode('utf-8'))
    if frame.payload_type:
        _add_delimited(7, frame.payload_type.encode('utf-8'))
    if frame.payload:
        _add_delimited(8, frame.payload)
    if frame.LogIDNew:
        _add_delimited(9, frame.LogIDNew.encode('utf-8'))

    return b''.join(parts)


def _encode_varint(value: int) -> bytes:
    """Encode an integer as protobuf varint."""
    buf = []
    while value > 0x7F:
        buf.append((value & 0x7F) | 0x80)
        value >>= 7
    buf.append(value & 0x7F)
    return bytes(buf)


def _encode_header(header: ProtoHeader) -> bytes:
    """Encode a Header message."""
    parts = []
    tag1 = (1 << 3) | 2
    parts.append(_encode_varint(tag1))
    key_bytes = header.key.encode('utf-8')
    parts.append(_encode_varint(len(key_bytes)))
    parts.append(key_bytes)

    tag2 = (2 << 3) | 2
    parts.append(_encode_varint(tag2))
    val_bytes = header.value.encode('utf-8')
    parts.append(_encode_varint(len(val_bytes)))
    parts.append(val_bytes)

    return b''.join(parts)


# ── Helper: extract event payload from Frame ─────────────────────

def get_header(frame: ProtoFrame, key: str) -> str:
    """Get header value by key name."""
    for h in frame.headers:
        if h.key == key:
            return h.value
    return ''


def extract_event_json(frame: ProtoFrame) -> dict[str, Any] | None:
    """
    If the Frame contains an event (type=event), parse and return the JSON payload.
    Returns None if this is not an event frame or payload is not valid JSON.
    """
    msg_type = get_header(frame, 'type')
    if msg_type != 'event':
        return None

    payload = frame.payload
    if not payload:
        return None

    try:
        return json.loads(payload.decode('utf-8'))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None


# ── Build ack frame ──────────────────────────────────────────────

def make_ack_frame(to_ack: ProtoFrame) -> ProtoFrame:
    """Build an ack frame for the received frame."""
    ack = ProtoFrame()
    ack.service = to_ack.service
    ack.method = 1  # FrameType.DATA
    ack.SeqID = to_ack.SeqID
    ack.LogID = to_ack.LogID
    return ack


# ── Quick test ───────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    sys.stdout = open(sys.stdout.fileno(), mode='w', encoding='utf-8', buffering=1)

    # Test with hex data captured earlier
    hex_data = '08e7e7b4aa061082b3b487e3f2eed51818f681801020012a1a0a15785f66726f6e746965725f617272697665726174651201312a080a037365711201302a0d0a047479706512056576656e742a280a18785f66726f6e746965725f72656369657665645f74696d65120c64693835656c74796738686c2a080a0373756d1201312a320a0a6d6573736167655f6964122466346135393830642d653364332d346466652d393633382d3766666361363962633032622a1a0a0974696d657374616d70120d3137373737'
    data = bytes.fromhex(hex_data)
    frame = decode_frame(data)
    print(f"SeqID={frame.SeqID}")
    print(f"LogID={frame.LogID}")
    print(f"service={frame.service}")
    print(f"method={frame.method}")
    print(f"payload_encoding={frame.payload_encoding}")
    print(f"payload_type={frame.payload_type}")
    print(f"payload_len={len(frame.payload)}")
    for h in frame.headers:
        print(f"  header: {h.key}={h.value}")

    event = extract_event_json(frame)
    if event:
        print(f"\nEvent: header.event_type={event.get('header', {}).get('event_type', 'N/A')}")
        print(f"Event JSON: {json.dumps(event, indent=2)[:500]}")
    else:
        print("\nNot an event frame")

    # Test round-trip encode/decode
    encoded = encode_frame(frame)
    frame2 = decode_frame(encoded)
    assert frame2.SeqID == frame.SeqID
    assert frame2.service == frame.service
    assert len(frame2.headers) == len(frame.headers)
    print("\nRound-trip encode/decode: OK")