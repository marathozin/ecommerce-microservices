_refresh_store: dict[int, str] = {}
_blacklist: set[str] = set()

def clear() -> None:
    _refresh_store.clear()
    _blacklist.clear()
