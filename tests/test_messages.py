from app.messages import msg_error, msg_stopped


def test_msg_error_shape():
    assert msg_error("boom") == {"type": "error", "msg": "boom"}


def test_msg_stopped_shape():
    assert msg_stopped() == {"type": "stopped"}
