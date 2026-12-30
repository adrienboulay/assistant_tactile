from server.clipboard_history import PREVIEW, ClipHistory


def texts(h):
    return [c.text for c in h.items()]


def test_add_newest_first_and_dedup():
    h = ClipHistory()
    assert h.add("a", 1) and h.add("b", 2)
    assert not h.add("b", 3)            # déjà en tête : rien ne change
    assert h.add("a", 4)                # remonte en tête
    assert texts(h) == ["a", "b"]


def test_blank_and_huge_texts_ignored():
    h = ClipHistory()
    assert not h.add("")
    assert not h.add("   \n")
    assert not h.add("x" * 300_000)
    assert texts(h) == []


def test_limit_keeps_pinned():
    h = ClipHistory(max_items=3)
    h.add("p", 0)
    h.set_pinned(h.items()[0].id, True)
    for i in range(10):
        h.add(f"t{i}", i + 1)
    assert texts(h) == ["p", "t9", "t8", "t7"]


def test_pin_delete_and_restore_from_config():
    h = ClipHistory()
    h.add("a"); h.add("b")
    b = h.items()[0]
    assert h.set_pinned(b.id, True)
    assert h.pinned_texts() == ["b"]
    assert h.delete(h.items()[1].id)
    assert texts(h) == ["b"]

    restored = ClipHistory(pinned_texts=["b", "b", "c"])
    assert texts(restored) == ["b", "c"]
    assert all(c.pinned for c in restored.items())


def test_wire_preview_is_truncated():
    h = ClipHistory()
    h.add("y" * (PREVIEW + 50))
    item = h.to_wire()[0]
    assert len(item["text"]) == PREVIEW and item["more"] is True
