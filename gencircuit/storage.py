from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time

from .project import ProjectError, migrate, validate


class RevisionConflict(ProjectError):
    pass


def load(path):
    path = Path(path)
    content = path.read_bytes()
    try:
        document = json.loads(content.decode('utf-8-sig'))
    except (ValueError, RecursionError) as error:
        raise ProjectError(f'工程 JSON 无法读取：{error}') from error
    return validate(migrate(document)), hashlib.sha256(content).hexdigest()


def atomic_write(path, payload):
    path = Path(path)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f'.{path.name}.', suffix='.tmp')
    try:
        with os.fdopen(handle, 'wb') as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


@contextmanager
def project_lock(path):
    path = Path(path)
    sidecar = path.with_name(path.name + '.lock')
    if os.name == 'nt':
        from msvcrt import LK_NBLCK, LK_UNLCK, locking

        def lock(stream):
            stream.seek(0)
            locking(stream.fileno(), LK_NBLCK, 1)

        def unlock(stream):
            stream.seek(0)
            locking(stream.fileno(), LK_UNLCK, 1)
    else:
        from fcntl import LOCK_EX, LOCK_NB, LOCK_UN, flock

        def lock(stream):
            flock(stream.fileno(), LOCK_EX | LOCK_NB)

        def unlock(stream):
            flock(stream.fileno(), LOCK_UN)

    with sidecar.open('a+b') as stream:
        deadline = time.monotonic() + 1.5
        while True:
            try:
                lock(stream)
                break
            except OSError as error:
                if time.monotonic() >= deadline:
                    raise ProjectError('另一个进程正在保存该工程，请重试') from error
                time.sleep(0.05)
        try:
            yield
        finally:
            unlock(stream)


def save(path, document, expected_stamp=None):
    path = Path(path).resolve()
    with project_lock(path):
        if expected_stamp is None:
            if path.exists():
                raise RevisionConflict('该路径已有工程，请换个文件名')
            revision = 1
        else:
            try:
                disk, actual_stamp = load(path)
            except (FileNotFoundError, ProjectError) as error:
                raise RevisionConflict('磁盘工程已被移除或替换，请另存为') from error
            if expected_stamp != actual_stamp:
                raise RevisionConflict('磁盘工程已更新，请重新读取或另存为')
            revision = disk['revision'] + 1
        committed = validate({**document, 'revision': revision})
        content = (json.dumps(committed, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode('utf-8')
        atomic_write(path, content)
        return committed, hashlib.sha256(content).hexdigest()
