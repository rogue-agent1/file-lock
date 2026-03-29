#!/usr/bin/env python3
"""file_lock - Cross-process file locking with timeout and context manager."""
import os, sys, time, fcntl, errno

class FileLock:
    def __init__(self, path, timeout=10, poll_interval=0.1):
        self.path = path + ".lock"
        self.timeout = timeout
        self.poll_interval = poll_interval
        self.fd = None
        self.locked = False
    
    def acquire(self, blocking=True):
        self.fd = open(self.path, "w")
        if not blocking:
            try:
                fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self._write_info()
                self.locked = True
                return True
            except IOError:
                self.fd.close()
                self.fd = None
                return False
        
        deadline = time.time() + self.timeout
        while True:
            try:
                fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self._write_info()
                self.locked = True
                return True
            except IOError:
                if time.time() >= deadline:
                    self.fd.close()
                    self.fd = None
                    raise TimeoutError(f"Could not acquire lock on {self.path} within {self.timeout}s")
                time.sleep(self.poll_interval)
    
    def release(self):
        if self.fd:
            fcntl.flock(self.fd, fcntl.LOCK_UN)
            self.fd.close()
            self.fd = None
            self.locked = False
            try:
                os.remove(self.path)
            except OSError:
                pass
    
    def _write_info(self):
        self.fd.seek(0)
        self.fd.truncate()
        self.fd.write(f"pid={os.getpid()}\ntime={time.time()}\n")
        self.fd.flush()
    
    def is_locked(self):
        if not os.path.exists(self.path):
            return False
        try:
            fd = open(self.path, "w")
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(fd, fcntl.LOCK_UN)
            fd.close()
            return False
        except IOError:
            return True
    
    def __enter__(self):
        self.acquire()
        return self
    
    def __exit__(self, *args):
        self.release()

class RWLock:
    """Reader-writer file lock."""
    def __init__(self, path, timeout=10):
        self.path = path + ".rwlock"
        self.timeout = timeout
    
    def read_lock(self):
        fd = open(self.path, "a+")
        fcntl.flock(fd, fcntl.LOCK_SH)
        return fd
    
    def write_lock(self):
        fd = open(self.path, "a+")
        fcntl.flock(fd, fcntl.LOCK_EX)
        return fd
    
    def unlock(self, fd):
        fcntl.flock(fd, fcntl.LOCK_UN)
        fd.close()

def test():
    import tempfile
    tmp = tempfile.mktemp()
    
    # Basic lock/unlock
    lock = FileLock(tmp)
    lock.acquire()
    assert lock.locked
    lock.release()
    assert not lock.locked
    
    # Context manager
    with FileLock(tmp) as lk:
        assert lk.locked
    
    # Non-blocking
    lock1 = FileLock(tmp)
    lock1.acquire()
    lock2 = FileLock(tmp)
    assert lock2.acquire(blocking=False) == False
    lock1.release()
    assert lock2.acquire(blocking=False) == True
    lock2.release()
    
    # RW lock
    rw = RWLock(tmp)
    r1 = rw.read_lock()
    r2 = rw.read_lock()  # Multiple readers OK
    rw.unlock(r1)
    rw.unlock(r2)
    
    w1 = rw.write_lock()
    rw.unlock(w1)
    
    # Cleanup
    for f in [tmp + ".lock", tmp + ".rwlock"]:
        if os.path.exists(f):
            os.remove(f)
    
    print("All tests passed!")

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "test":
        test()
    elif len(sys.argv) > 1:
        path = sys.argv[1]
        with FileLock(path) as lock:
            print(f"Locked {path}, PID={os.getpid()}")
            input("Press Enter to release...")
    else:
        print("Usage: file_lock.py <path>")
