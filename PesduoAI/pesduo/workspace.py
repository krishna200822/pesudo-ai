import os
from contextlib import contextmanager


@contextmanager
def own_workspace(root):
    """Hold an OS lock while the app owns job scheduling for this workspace."""
    root.mkdir(parents=True, exist_ok=True)
    with (root / "workspace.lock").open("a+b") as marker:
        marker.seek(0, os.SEEK_END)
        if marker.tell() == 0:
            marker.write(b"1")
            marker.flush()
        marker.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(marker.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(marker.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("A Pesduo server already owns this workspace directory.") from exc
        yield
