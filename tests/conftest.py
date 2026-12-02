# -*- coding: utf-8 -*-
"""Test-session compatibility shim.

pytest builds its tmp_path directories with mode 0o700. On the restricted
Windows host this suite runs on, that mode is translated into a DACL that
locks out the very account that owns the directory, so every tmp_path test
dies with PermissionError before it starts -- and so does pytest's own
cleanup lock.

os.mkdir is wrapped to request 0o777 for that one mode. Nothing else about
the session changes, and the wrapper does not exist on POSIX.
"""
import os
import sys

if sys.platform == "win32":
    _mkdir = os.mkdir

    def mkdir(path, mode=0o777, *, dir_fd=None):
        if mode == 0o700:
            mode = 0o777
        if dir_fd is None:
            return _mkdir(path, mode)
        return _mkdir(path, mode, dir_fd=dir_fd)

    os.mkdir = mkdir
