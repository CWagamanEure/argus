def msg_error(text: str) -> dict:
    return {"type": "error", "msg": text}


def msg_stopped() -> dict:
    return {"type": "stopped"}
