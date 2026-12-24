#!/bin/bash
# Patch WebKit so an uninstalled build tree can spawn its helper processes.
set -e
F=/mnt/d/webkit/Source/WebKit/Shared/glib/ProcessExecutablePathGLib.cpp
cp "$F" "$F.orig" 2>/dev/null || true
python3 - "$F" <<'PY'
import sys
p = sys.argv[1]
s = open(p).read()
old = """static String findWebKitProcess(const ASCIILiteral processName)
{
#if ENABLE(DEVELOPER_MODE)
    static const char* execDirectory = g_getenv("WEBKIT_EXEC_PATH");
    if (execDirectory) {
        String processPath = FileSystem::pathByAppendingComponent(FileSystem::stringFromFileSystemRepresentation(execDirectory), processName);
        if (FileSystem::fileExists(processPath))
            return processPath;
    }

    static String executablePath = getExecutablePath();
"""
new = """static String findWebKitProcess(const ASCIILiteral processName)
{
    // Local research build: honor WEBKIT_EXEC_PATH outside DEVELOPER_MODE so the
    // uninstalled build tree can spawn its own helper processes.
    static const char* execDirectory = g_getenv("WEBKIT_EXEC_PATH");
    if (execDirectory) {
        String processPath = FileSystem::pathByAppendingComponent(FileSystem::stringFromFileSystemRepresentation(execDirectory), processName);
        if (FileSystem::fileExists(processPath))
            return processPath;
    }

#if ENABLE(DEVELOPER_MODE)
    static String executablePath = getExecutablePath();
"""
if new.split('\n')[2] in s:
    print("already patched")
elif old not in s:
    print("PATTERN NOT FOUND")
    sys.exit(2)
else:
    open(p, 'w').write(s.replace(old, new, 1))
    print("patched")
PY
