"""Which Temp Mail messages are new / unread (no window code; shared by the Temp Mail tool and the background watcher).

Saved in the settings file under "tempmail_state":
    {"address": "...", "known": [message ids seen so far], "unread": [ids not opened yet]}
`observe()` is called with every inbox listing, from wherever it came; the first call to see a message
is the one that announces it, so the tool and the watcher never announce the same e-mail twice.
"""
import threading

from toolbox_app import notify
from toolbox_app.core import load_config, save_config

KEY = "tempmail_state"
MAX_ANNOUNCED = 3               # more than this at once becomes a single "5 new e-mails" notification
_lock = threading.Lock()


def _state():
    st = load_config().get(KEY)
    if not isinstance(st, dict):
        st = {}
    return {"address": str(st.get("address") or ""),
            "known": [str(i) for i in st.get("known", []) if i] if isinstance(st.get("known"), list) else [],
            "unread": [str(i) for i in st.get("unread", []) if i] if isinstance(st.get("unread"), list) else []}


def _save(st):
    save_config({KEY: st})


def unread_ids(address=None):
    st = _state()
    if address is not None and st["address"] != address:
        return set()
    return set(st["unread"])


def unread_count():
    return len(_state()["unread"])


def forget():
    """The address was replaced or has expired."""
    _save({"address": "", "known": [], "unread": []})


def mark_read(mid):
    with _lock:
        st = _state()
        if mid in st["unread"]:
            st["unread"].remove(mid)
            _save(st)
            return True
    return False


def mark_all_read():
    with _lock:
        st = _state()
        if st["unread"]:
            st["unread"] = []
            _save(st)


def _sender(frm):
    if isinstance(frm, dict):
        return frm.get("name") or frm.get("address") or ""
    return str(frm or "")


def observe(address, items, announce=True):
    """Take one inbox listing (a list of dicts with id / seen / from / subject). Returns the list of messages that
    are new since the last listing, and announces them when notifications are on. The first listing of an address
    only becomes the starting point (what is already in the inbox is not 'new')."""
    with _lock:
        st = _state()
        ids = [str(m.get("id")) for m in items if m.get("id")]
        first = st["address"] != address
        if first:
            new = []
            st["address"] = address
            unread = [str(m["id"]) for m in items if m.get("id") and not m.get("seen")]
        else:
            known = set(st["known"])
            new = [m for m in items if m.get("id") and str(m["id"]) not in known]
            unread = [i for i in st["unread"] if i in ids]
            unread += [str(m["id"]) for m in new if not m.get("seen") and str(m["id"]) not in unread]
        st["known"], st["unread"] = ids, unread
        _save(st)
    if new and announce:
        _announce(new)
    return new


def _announce(new):
    if not notify.enabled():
        return
    if len(new) > MAX_ANNOUNCED:
        notify.send("New e-mail", f"{len(new)} new messages in your temporary inbox.")
        return
    for m in new:
        who = _sender(m.get("from"))
        subject = m.get("subject") or "(no subject)"
        notify.send("New e-mail" + (f" from {who}" if who else ""), subject)
