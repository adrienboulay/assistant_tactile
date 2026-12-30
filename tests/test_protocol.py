from server import protocol


class FakeBackend:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        return lambda *args: self.calls.append((name, *args))


def run(msg):
    action = protocol.parse(msg)
    if action is None:
        return None
    backend = FakeBackend()
    action(backend)
    return backend.calls


def test_move_and_scroll_are_clamped():
    assert run({"t": "move", "dx": 10000, "dy": -3}) == [("move", 500.0, -3.0)]
    assert run({"t": "scroll", "dx": 0, "dy": -999}) == [("scroll", 0.0, -50.0)]


def test_invalid_input_messages_are_ignored():
    for msg in [None, [], "x", {"t": "evil"}, {"t": "move", "dx": "1"}, {"t": "move", "dx": True},
                {"t": "move", "dx": float("nan")}, {"t": "click", "button": "middle"},
                {"t": "shortcut", "name": "alt_f4"}]:
        assert protocol.parse(msg) is None, msg


def test_all_declared_shortcuts_are_accepted():
    for name in protocol.SHORTCUTS:
        assert run({"t": "shortcut", "name": name}) == [("shortcut", name)]


def test_commands():
    assert protocol.parse_command({"t": "clips_get"}) == ("clips_get", {})
    assert protocol.parse_command({"t": "clip_paste", "id": 3}) == ("clip_paste", {"id": 3})
    assert protocol.parse_command({"t": "clip_pin", "id": 3, "on": True}) == ("clip_pin", {"id": 3, "on": True})
    assert protocol.parse_command({"t": "clips_pause", "on": False}) == ("clips_pause", {"on": False})
    assert protocol.parse_command({"t": "window_focus", "hwnd": 65552}) == ("window_focus", {"hwnd": 65552})
    assert protocol.parse_command({"t": "launch", "id": "notepad"}) == ("launch", {"id": "notepad"})


def test_edit_keys():
    assert run({"t": "key", "name": "left"}) == [("key", "left", 1)]
    assert run({"t": "key", "name": "backspace", "n": 3}) == [("key", "backspace", 3)]
    assert run({"t": "key", "name": "escape"}) == [("key", "escape", 1)]
    for msg in [{"t": "key", "name": "f4"}, {"t": "key", "name": "left", "n": 0},
                {"t": "key", "name": "left", "n": 99}, {"t": "key", "name": "left", "n": True}]:
        assert protocol.parse(msg) is None, msg


def test_type_action():
    assert run({"t": "type", "text": "x^(2) "}) == [("type_text", "x^(2) ")]
    for msg in [{"t": "type", "text": ""}, {"t": "type", "text": "x" * 501}, {"t": "type", "text": 3}]:
        assert protocol.parse(msg) is None, msg


def test_insert_command():
    assert protocol.parse_command({"t": "insert", "text": "α"}) == ("insert", {"text": "α", "left": 0})
    assert protocol.parse_command({"t": "insert", "text": "\\frac{}{}", "left": 3}) == (
        "insert", {"text": "\\frac{}{}", "left": 3})
    assert protocol.parse_command({"t": "clip_copy", "text": "bonjour"}) == ("clip_copy", {"text": "bonjour"})
    assert protocol.parse_command({"t": "clip_copy", "text": ""}) is None
    for msg in [{"t": "insert", "text": ""}, {"t": "insert", "text": "x" * 10_001},
                {"t": "insert", "text": 5}, {"t": "insert", "text": "a", "left": 50}]:
        assert protocol.parse_command(msg) is None, msg


def test_invalid_commands_are_ignored():
    for msg in [{"t": "clip_paste"}, {"t": "clip_paste", "id": "3"}, {"t": "clip_paste", "id": -1},
                {"t": "clip_paste", "id": True}, {"t": "clip_pin", "id": 1}, {"t": "clips_pause", "on": 1},
                {"t": "launch", "id": ""}, {"t": "launch", "id": "x" * 65}, {"t": "launch", "id": ["a"]},
                {"t": "run", "cmd": "calc.exe"}]:
        assert protocol.parse_command(msg) is None, msg
