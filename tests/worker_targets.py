"""Functions the worker tests run in a subprocess."""

import os
import signal
import subprocess
import time


def add(a, b):
    return a + b


def boom():
    raise ValueError("boom")


def sleep_with_child(pidfile):
    child = subprocess.Popen(["sleep", "60"])
    with open(pidfile, "w") as f:
        f.write(str(child.pid))
    time.sleep(60)


def allocate(mib):
    block = bytearray(mib * 1024 * 1024)
    return len(block)


def kill_self():
    os.kill(os.getpid(), signal.SIGKILL)


def span(sec):
    start = time.time()
    time.sleep(sec)
    return [start, time.time()]


def noisy():
    print("chatter on stdout")
    return "quiet result"


def big_reply(mib):
    return "x" * (mib << 20)


def env(name):
    return os.environ.get(name)


def mark(path, name, seconds):
    with open(path, "a") as f:
        f.write(name + "\n")
    time.sleep(seconds)
    return name


def slow_digest(path, name, out, limits=None):
    from workstation import digest

    time.sleep(1.0)
    return digest.digest_file(path, name, out, limits)


def digest_or_die(path, name, out, limits=None):
    from workstation import digest

    if name.endswith("bad.pdf"):
        os.kill(os.getpid(), signal.SIGKILL)
    return digest.digest_file(path, name, out, limits)
