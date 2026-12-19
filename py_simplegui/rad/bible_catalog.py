"""Offline embedded catalog of the Python 3.15 Standard Library Bible (31 categories).

Generated from `python_std_bible` HTML reference — zero runtime dependency on external files.
"""

from __future__ import annotations

import importlib.util
import sys
from typing import Any

from ._ns import _RadModule

PYTHON_STD_BIBLE_MODULES: tuple[dict[str, str], ...] = (
    {'name': 'array', 'category': 'Binary Data & Data Types', 'summary': 'Efficient arrays of numeric values', 'rad_helper': 'binaryutils'},
    {'name': 'bisect', 'category': 'Binary Data & Data Types', 'summary': 'Array bisection algorithm', 'rad_helper': 'binaryutils'},
    {'name': 'calendar', 'category': 'Binary Data & Data Types', 'summary': 'General calendar-related functions', 'rad_helper': 'datetimeutils'},
    {'name': 'codecs', 'category': 'Binary Data & Data Types', 'summary': 'Codec registry and base classes', 'rad_helper': 'strutils'},
    {'name': 'collections', 'category': 'Binary Data & Data Types', 'summary': 'Container datatypes', 'rad_helper': 'structutils'},
    {'name': 'collections.abc', 'category': 'Binary Data & Data Types', 'summary': 'Abstract Base Classes for Containers', 'rad_helper': 'structutils'},
    {'name': 'copy', 'category': 'Binary Data & Data Types', 'summary': 'Shallow and deep copy operations', 'rad_helper': 'binaryutils'},
    {'name': 'datetime', 'category': 'Binary Data & Data Types', 'summary': 'Basic date and time types', 'rad_helper': 'datetimeutils'},
    {'name': 'enum', 'category': 'Binary Data & Data Types', 'summary': 'Support for enumerations', 'rad_helper': 'objutils'},
    {'name': 'graphlib', 'category': 'Binary Data & Data Types', 'summary': 'Functionality to operate with graph-like structures', 'rad_helper': 'graphutils'},
    {'name': 'heapq', 'category': 'Binary Data & Data Types', 'summary': 'Heap queue algorithm', 'rad_helper': 'structutils'},
    {'name': 'pprint', 'category': 'Binary Data & Data Types', 'summary': 'Data pretty printer', 'rad_helper': 'binaryutils'},
    {'name': 'reprlib', 'category': 'Binary Data & Data Types', 'summary': 'Alternate repr() implementation', 'rad_helper': 'binaryutils'},
    {'name': 'struct', 'category': 'Binary Data & Data Types', 'summary': 'Interpret bytes as packed binary data', 'rad_helper': 'binaryutils'},
    {'name': 'types', 'category': 'Binary Data & Data Types', 'summary': 'Dynamic type creation and names for built-in types', 'rad_helper': 'objutils'},
    {'name': 'weakref', 'category': 'Binary Data & Data Types', 'summary': 'Weak references', 'rad_helper': 'bible'},
    {'name': 'zoneinfo', 'category': 'Binary Data & Data Types', 'summary': 'IANA time zone support', 'rad_helper': 'datetimeutils'},
    {'name': '_thread', 'category': 'Concurrent Execution', 'summary': 'Low-level threading API', 'rad_helper': 'bible'},
    {'name': 'concurrent.futures', 'category': 'Concurrent Execution', 'summary': 'Launching parallel tasks', 'rad_helper': 'asyncutils'},
    {'name': 'contextvars', 'category': 'Concurrent Execution', 'summary': 'Context Variables', 'rad_helper': 'bible'},
    {'name': 'multiprocessing', 'category': 'Concurrent Execution', 'summary': 'Process-based parallelism', 'rad_helper': 'bible'},
    {'name': 'multiprocessing.shared_memory', 'category': 'Concurrent Execution', 'summary': 'Shared memory for direct access across processes', 'rad_helper': 'bible'},
    {'name': 'queue', 'category': 'Concurrent Execution', 'summary': 'A synchronized queue class', 'rad_helper': 'structutils'},
    {'name': 'sched', 'category': 'Concurrent Execution', 'summary': 'Event scheduler', 'rad_helper': 'bible'},
    {'name': 'subprocess', 'category': 'Concurrent Execution', 'summary': 'Subprocess management', 'rad_helper': 'shellutils'},
    {'name': 'threading', 'category': 'Concurrent Execution', 'summary': 'Thread-based parallelism', 'rad_helper': 'asyncutils'},
    {'name': 'concurrent.interpreters', 'category': 'Concurrent Execution', 'summary': 'Multiple interpreters in the same process', 'rad_helper': 'py315utils'},
    {'name': 'hashlib', 'category': 'Cryptographic Services', 'summary': 'Secure hashes and message digests', 'rad_helper': 'cryptoutils'},
    {'name': 'hmac', 'category': 'Cryptographic Services', 'summary': 'Keyed-Hashing for Message Authentication', 'rad_helper': 'cryptoutils'},
    {'name': 'secrets', 'category': 'Cryptographic Services', 'summary': 'Generate secure random numbers for managing secrets', 'rad_helper': 'cryptoutils'},
    {'name': 'code', 'category': 'Custom Python Interpreters', 'summary': 'Interpreter base classes', 'rad_helper': 'bible'},
    {'name': 'codeop', 'category': 'Custom Python Interpreters', 'summary': 'Compile Python code', 'rad_helper': 'bible'},
    {'name': 'bz2', 'category': 'Data Compression and Archiving', 'summary': 'Support for bzip2 compression', 'rad_helper': 'compressutils'},
    {'name': 'gzip', 'category': 'Data Compression and Archiving', 'summary': 'Support for gzip files', 'rad_helper': 'compressutils'},
    {'name': 'lzma', 'category': 'Data Compression and Archiving', 'summary': 'Compression using the LZMA algorithm', 'rad_helper': 'compressutils'},
    {'name': 'tarfile', 'category': 'Data Compression and Archiving', 'summary': 'Read and write tar archive files', 'rad_helper': 'tarutils'},
    {'name': 'zipfile', 'category': 'Data Compression and Archiving', 'summary': 'Work with ZIP archives', 'rad_helper': 'archiveutils'},
    {'name': 'zlib', 'category': 'Data Compression and Archiving', 'summary': 'Compression compatible with gzip', 'rad_helper': 'compressutils'},
    {'name': 'compression.zstd', 'category': 'Data Compression and Archiving', 'summary': 'Native Zstandard compression and decompression', 'rad_helper': 'compressutils'},
    {'name': 'copyreg', 'category': 'Data Persistence', 'summary': 'Register pickle support functions', 'rad_helper': 'bible'},
    {'name': 'dbm', 'category': 'Data Persistence', 'summary': 'Interfaces to Unix “databases”', 'rad_helper': 'persistutils'},
    {'name': 'marshal', 'category': 'Data Persistence', 'summary': 'Internal Python object serialization', 'rad_helper': 'persistutils'},
    {'name': 'pickle', 'category': 'Data Persistence', 'summary': 'Python object serialization', 'rad_helper': 'persistutils'},
    {'name': 'shelve', 'category': 'Data Persistence', 'summary': 'Python object persistence', 'rad_helper': 'persistutils'},
    {'name': 'sqlite3', 'category': 'Data Persistence', 'summary': 'DB-API 2.0 interface for SQLite databases', 'rad_helper': 'sqliteutils'},
    {'name': 'bdb', 'category': 'Debugging and Profiling', 'summary': 'Debugger framework', 'rad_helper': 'bible'},
    {'name': 'faulthandler', 'category': 'Debugging and Profiling', 'summary': 'Dump the Python traceback', 'rad_helper': 'bible'},
    {'name': 'pdb', 'category': 'Debugging and Profiling', 'summary': 'The Python Debugger', 'rad_helper': 'bible'},
    {'name': 'timeit', 'category': 'Debugging and Profiling', 'summary': 'Measure execution time of small code snippets', 'rad_helper': 'debugutils'},
    {'name': 'trace', 'category': 'Debugging and Profiling', 'summary': 'Trace or track Python statement execution', 'rad_helper': 'bible'},
    {'name': 'tracemalloc', 'category': 'Debugging and Profiling', 'summary': 'Trace memory allocations', 'rad_helper': 'debugutils'},
    {'name': 'profiling', 'category': 'Debugging and Profiling', 'summary': 'Unified deterministic and sampling profiling package', 'rad_helper': 'debugutils'},
    {'name': 'profiling.sampling', 'category': 'Debugging and Profiling', 'summary': 'Tachyon statistical sampling profiler', 'rad_helper': 'debugutils'},
    {'name': 'profiling.tracing', 'category': 'Debugging and Profiling', 'summary': 'Deterministic call-tracing profiler', 'rad_helper': 'debugutils'},
    {'name': '2to3', 'category': 'Development Tools', 'summary': 'Automated Python 2 to 3 code translation', 'rad_helper': 'bible'},
    {'name': 'doctest', 'category': 'Development Tools', 'summary': 'Test interactive Python examples', 'rad_helper': 'bible'},
    {'name': 'pydoc', 'category': 'Development Tools', 'summary': 'Documentation generator and online help system', 'rad_helper': 'bible'},
    {'name': 'test', 'category': 'Development Tools', 'summary': 'Regression tests package for Python', 'rad_helper': 'bible'},
    {'name': 'test.support', 'category': 'Development Tools', 'summary': 'Utilities for the Python test suite', 'rad_helper': 'bible'},
    {'name': 'test.support.script_helper', 'category': 'Development Tools', 'summary': 'Utilities for the Python test suite', 'rad_helper': 'bible'},
    {'name': 'typing', 'category': 'Development Tools', 'summary': 'Support for type hints', 'rad_helper': 'bible'},
    {'name': 'unittest', 'category': 'Development Tools', 'summary': 'Unit testing framework', 'rad_helper': 'bible'},
    {'name': 'unittest.mock', 'category': 'Development Tools', 'summary': 'getting started', 'rad_helper': 'bible'},
    {'name': 'filecmp', 'category': 'File and Directory Access', 'summary': 'File and Directory Comparisons', 'rad_helper': 'fsutils'},
    {'name': 'fileinput', 'category': 'File and Directory Access', 'summary': 'Iterate over lines from multiple input streams', 'rad_helper': 'bible'},
    {'name': 'fnmatch', 'category': 'File and Directory Access', 'summary': 'Unix filename pattern matching', 'rad_helper': 'fsutils'},
    {'name': 'glob', 'category': 'File and Directory Access', 'summary': 'Unix style pathname pattern expansion', 'rad_helper': 'globutils'},
    {'name': 'linecache', 'category': 'File and Directory Access', 'summary': 'Random access to text lines', 'rad_helper': 'fsutils'},
    {'name': 'os.path', 'category': 'File and Directory Access', 'summary': 'Common pathname manipulations', 'rad_helper': 'fileutils'},
    {'name': 'pathlib', 'category': 'File and Directory Access', 'summary': 'Object-oriented filesystem paths', 'rad_helper': 'fileutils'},
    {'name': 'shutil', 'category': 'File and Directory Access', 'summary': 'High-level file operations', 'rad_helper': 'fileutils'},
    {'name': 'stat', 'category': 'File and Directory Access', 'summary': 'Interpreting stat() results', 'rad_helper': 'fsutils'},
    {'name': 'tempfile', 'category': 'File and Directory Access', 'summary': 'Generate temporary files and directories', 'rad_helper': 'fsutils'},
    {'name': 'configparser', 'category': 'File Formats', 'summary': 'Configuration file parser', 'rad_helper': 'formatutils'},
    {'name': 'csv', 'category': 'File Formats', 'summary': 'CSV File Reading and Writing', 'rad_helper': 'fileutils'},
    {'name': 'netrc', 'category': 'File Formats', 'summary': 'netrc file processing', 'rad_helper': 'bible'},
    {'name': 'plistlib', 'category': 'File Formats', 'summary': 'Generate and parse Apple .plist files', 'rad_helper': 'formatutils'},
    {'name': 'tomllib', 'category': 'File Formats', 'summary': 'Parse TOML files', 'rad_helper': 'tomlutils'},
    {'name': 'functools', 'category': 'Functional Programming Modules', 'summary': 'Higher-order functions and operations on callable objects', 'rad_helper': 'fnutils'},
    {'name': 'itertools', 'category': 'Functional Programming Modules', 'summary': 'Functions creating iterators for efficient looping', 'rad_helper': 'arrutils'},
    {'name': 'operator', 'category': 'Functional Programming Modules', 'summary': 'Standard operators as functions', 'rad_helper': 'fnutils'},
    {'name': 'argparse', 'category': 'Generic Operating System Services', 'summary': 'Parser for command-line options, arguments and subcommands', 'rad_helper': 'cliutils'},
    {'name': 'ctypes', 'category': 'Generic Operating System Services', 'summary': 'A foreign function library for Python', 'rad_helper': 'bible'},
    {'name': 'curses', 'category': 'Generic Operating System Services', 'summary': 'Terminal handling for character-cell displays', 'rad_helper': 'bible'},
    {'name': 'curses.ascii', 'category': 'Generic Operating System Services', 'summary': 'Utilities for ASCII characters', 'rad_helper': 'bible'},
    {'name': 'curses.panel', 'category': 'Generic Operating System Services', 'summary': 'A panel stack extension for curses', 'rad_helper': 'bible'},
    {'name': 'curses.textpad', 'category': 'Generic Operating System Services', 'summary': 'Text input widget for curses programs', 'rad_helper': 'bible'},
    {'name': 'errno', 'category': 'Generic Operating System Services', 'summary': 'Standard errno system symbols', 'rad_helper': 'bible'},
    {'name': 'getpass', 'category': 'Generic Operating System Services', 'summary': 'Portable password input', 'rad_helper': 'cliutils'},
    {'name': 'io', 'category': 'Generic Operating System Services', 'summary': 'Core tools for working with streams', 'rad_helper': 'bible'},
    {'name': 'logging', 'category': 'Generic Operating System Services', 'summary': 'Logging facility for Python', 'rad_helper': 'logutils'},
    {'name': 'logging.config', 'category': 'Generic Operating System Services', 'summary': 'Logging configuration', 'rad_helper': 'bible'},
    {'name': 'logging.handlers', 'category': 'Generic Operating System Services', 'summary': 'Logging handlers', 'rad_helper': 'bible'},
    {'name': 'os', 'category': 'Generic Operating System Services', 'summary': 'Miscellaneous operating system interfaces', 'rad_helper': 'sysutils'},
    {'name': 'platform', 'category': 'Generic Operating System Services', 'summary': 'Access to underlying platform’s identifying data', 'rad_helper': 'sysutils'},
    {'name': 'time', 'category': 'Generic Operating System Services', 'summary': 'Time access and conversions', 'rad_helper': 'timeutils'},
    {'name': 'tkinter', 'category': 'Graphical User Interfaces with Tk', 'summary': 'Python interface to Tcl/Tk', 'rad_helper': 'bible'},
    {'name': 'tkinter.scrolledtext', 'category': 'Graphical User Interfaces with Tk', 'summary': 'Scrolled Text Widget', 'rad_helper': 'bible'},
    {'name': 'tkinter.tix', 'category': 'Graphical User Interfaces with Tk', 'summary': 'Extension widgets for Tk', 'rad_helper': 'bible'},
    {'name': 'tkinter.ttk', 'category': 'Graphical User Interfaces with Tk', 'summary': 'Tk themed widgets', 'rad_helper': 'bible'},
    {'name': 'importlib', 'category': 'Importing Modules', 'summary': 'The implementation of import', 'rad_helper': 'pkgutils'},
    {'name': 'importlib.abc', 'category': 'Importing Modules', 'summary': 'Abstract base classes related to import', 'rad_helper': 'bible'},
    {'name': 'importlib.metadata', 'category': 'Importing Modules', 'summary': 'Accessing the import metadata', 'rad_helper': 'pkgutils'},
    {'name': 'importlib.resources', 'category': 'Importing Modules', 'summary': 'Resource reading using importers', 'rad_helper': 'pkgutils'},
    {'name': 'importlib.util', 'category': 'Importing Modules', 'summary': 'Utility code for importers', 'rad_helper': 'pkgutils'},
    {'name': 'modulefinder', 'category': 'Importing Modules', 'summary': 'Find modules used by a script', 'rad_helper': 'bible'},
    {'name': 'pkgutil', 'category': 'Importing Modules', 'summary': 'Package extension utility', 'rad_helper': 'bible'},
    {'name': 'runpy', 'category': 'Importing Modules', 'summary': 'Locate and run Python modules without importing them first', 'rad_helper': 'bible'},
    {'name': 'zipimport', 'category': 'Importing Modules', 'summary': 'Import modules from Zip archives', 'rad_helper': 'bible'},
    {'name': 'gettext', 'category': 'Internationalization', 'summary': 'Multilingual internationalization services', 'rad_helper': 'bible'},
    {'name': 'locale', 'category': 'Internationalization', 'summary': 'Internationalization services', 'rad_helper': 'bible'},
    {'name': 'base64', 'category': 'Internet Data Handling', 'summary': 'Base16, Base32, Base64, Base85 Data Encodings', 'rad_helper': 'cryptoutils'},
    {'name': 'binascii', 'category': 'Internet Data Handling', 'summary': 'Convert between binary and ASCII', 'rad_helper': 'binaryutils'},
    {'name': 'email', 'category': 'Internet Data Handling', 'summary': 'An email and MIME handling package', 'rad_helper': 'formatutils'},
    {'name': 'json', 'category': 'Internet Data Handling', 'summary': 'JSON encoder and decoder', 'rad_helper': 'fileutils'},
    {'name': 'mailbox', 'category': 'Internet Data Handling', 'summary': 'Manipulate mailboxes in various formats', 'rad_helper': 'bible'},
    {'name': 'mimetypes', 'category': 'Internet Data Handling', 'summary': 'Map filenames to MIME types', 'rad_helper': 'formatutils'},
    {'name': 'quopri', 'category': 'Internet Data Handling', 'summary': 'Encode and decode MIME quoted-printable data', 'rad_helper': 'binaryutils'},
    {'name': 'ftplib', 'category': 'Internet Protocols and Support', 'summary': 'FTP protocol client', 'rad_helper': 'bible'},
    {'name': 'http', 'category': 'Internet Protocols and Support', 'summary': 'HTTP modules', 'rad_helper': 'bible'},
    {'name': 'http.client', 'category': 'Internet Protocols and Support', 'summary': 'HTTP protocol client', 'rad_helper': 'httputils'},
    {'name': 'http.cookiejar', 'category': 'Internet Protocols and Support', 'summary': 'Cookie handling for HTTP clients', 'rad_helper': 'bible'},
    {'name': 'http.cookies', 'category': 'Internet Protocols and Support', 'summary': 'HTTP state management', 'rad_helper': 'iputils'},
    {'name': 'http.server', 'category': 'Internet Protocols and Support', 'summary': 'HTTP servers', 'rad_helper': 'serverutils'},
    {'name': 'imaplib', 'category': 'Internet Protocols and Support', 'summary': 'IMAP4 protocol client', 'rad_helper': 'bible'},
    {'name': 'ipaddress', 'category': 'Internet Protocols and Support', 'summary': 'IPv4/IPv6 manipulation library', 'rad_helper': 'iputils'},
    {'name': 'nntplib', 'category': 'Internet Protocols and Support', 'summary': 'NNTP protocol client', 'rad_helper': 'bible'},
    {'name': 'poplib', 'category': 'Internet Protocols and Support', 'summary': 'POP3 protocol client', 'rad_helper': 'bible'},
    {'name': 'smtplib', 'category': 'Internet Protocols and Support', 'summary': 'SMTP protocol client', 'rad_helper': 'bible'},
    {'name': 'urllib', 'category': 'Internet Protocols and Support', 'summary': 'URL handling modules', 'rad_helper': 'bible'},
    {'name': 'urllib.error', 'category': 'Internet Protocols and Support', 'summary': 'Exception classes raised by urllib.request', 'rad_helper': 'bible'},
    {'name': 'urllib.parse', 'category': 'Internet Protocols and Support', 'summary': 'Parse URLs into components', 'rad_helper': 'urlutils'},
    {'name': 'urllib.request', 'category': 'Internet Protocols and Support', 'summary': 'Extensible library for opening URLs', 'rad_helper': 'httputils'},
    {'name': 'urllib.response', 'category': 'Internet Protocols and Support', 'summary': 'Response classes used by urllib', 'rad_helper': 'bible'},
    {'name': 'urllib.robotparser', 'category': 'Internet Protocols and Support', 'summary': 'Parser for robots.txt', 'rad_helper': 'iputils'},
    {'name': 'webbrowser', 'category': 'Internet Protocols and Support', 'summary': 'Convenient web-browser controller', 'rad_helper': 'bible'},
    {'name': 'wsgiref', 'category': 'Internet Protocols and Support', 'summary': 'WSGI Utilities and Reference Implementation', 'rad_helper': 'bible'},
    {'name': 'xmlrpc', 'category': 'Internet Protocols and Support', 'summary': 'XMLRPC server and client modules', 'rad_helper': 'bible'},
    {'name': 'xmlrpc.client', 'category': 'Internet Protocols and Support', 'summary': 'XMLRPC client access', 'rad_helper': 'bible'},
    {'name': 'xmlrpc.server', 'category': 'Internet Protocols and Support', 'summary': 'Basic XMLRPC servers', 'rad_helper': 'bible'},
    {'name': 'msvcrt', 'category': 'Microsoft Windows Specific Services', 'summary': 'Useful routines from the MS VC++ runtime', 'rad_helper': 'bible'},
    {'name': 'winreg', 'category': 'Microsoft Windows Specific Services', 'summary': 'Windows registry access', 'rad_helper': 'bible'},
    {'name': 'winsound', 'category': 'Microsoft Windows Specific Services', 'summary': 'Sound-playing interface for Windows', 'rad_helper': 'bible'},
    {'name': 'formatter', 'category': 'Miscellaneous Services', 'summary': 'Generic output formatting', 'rad_helper': 'bible'},
    {'name': 'aifc', 'category': 'Multimedia Services', 'summary': 'Read and write AIFF and AIFC files', 'rad_helper': 'bible'},
    {'name': 'audioop', 'category': 'Multimedia Services', 'summary': 'Manipulate raw audio data', 'rad_helper': 'bible'},
    {'name': 'chunk', 'category': 'Multimedia Services', 'summary': 'Read IFF chunked data', 'rad_helper': 'bible'},
    {'name': 'colorsys', 'category': 'Multimedia Services', 'summary': 'Conversions between color systems', 'rad_helper': 'colorutils'},
    {'name': 'imghdr', 'category': 'Multimedia Services', 'summary': 'Determine the type of an image', 'rad_helper': 'bible'},
    {'name': 'ossaudiodev', 'category': 'Multimedia Services', 'summary': 'Access to OSS-compatible audio devices', 'rad_helper': 'bible'},
    {'name': 'sndhdr', 'category': 'Multimedia Services', 'summary': 'Determine type of sound file', 'rad_helper': 'bible'},
    {'name': 'sunau', 'category': 'Multimedia Services', 'summary': 'Read and write Sun AU files', 'rad_helper': 'bible'},
    {'name': 'wave', 'category': 'Multimedia Services', 'summary': 'Read and write WAV files', 'rad_helper': 'audioutils'},
    {'name': 'asyncio', 'category': 'Networking and Interprocess Communication', 'summary': 'Asynchronous I/O', 'rad_helper': 'asyncutils'},
    {'name': 'mmap', 'category': 'Networking and Interprocess Communication', 'summary': 'Memory-mapped file support', 'rad_helper': 'iputils'},
    {'name': 'select', 'category': 'Networking and Interprocess Communication', 'summary': 'Waiting for I/O completion', 'rad_helper': 'bible'},
    {'name': 'selectors', 'category': 'Networking and Interprocess Communication', 'summary': 'High-level I/O multiplexing', 'rad_helper': 'bible'},
    {'name': 'signal', 'category': 'Networking and Interprocess Communication', 'summary': 'Set handlers for asynchronous events', 'rad_helper': 'bible'},
    {'name': 'socket', 'category': 'Networking and Interprocess Communication', 'summary': 'Low-level networking interface', 'rad_helper': 'netutils'},
    {'name': 'ssl', 'category': 'Networking and Interprocess Communication', 'summary': 'TLS/SSL wrapper for socket objects', 'rad_helper': 'iputils'},
    {'name': 'cmath', 'category': 'Numeric and Mathematical Modules', 'summary': 'Mathematical functions for complex numbers', 'rad_helper': 'decimalutils'},
    {'name': 'decimal', 'category': 'Numeric and Mathematical Modules', 'summary': 'Decimal fixed-point and floating-point arithmetic', 'rad_helper': 'decimalutils'},
    {'name': 'fractions', 'category': 'Numeric and Mathematical Modules', 'summary': 'Rational numbers', 'rad_helper': 'decimalutils'},
    {'name': 'math', 'category': 'Numeric and Mathematical Modules', 'summary': 'Mathematical functions', 'rad_helper': 'mathutils'},
    {'name': 'numbers', 'category': 'Numeric and Mathematical Modules', 'summary': 'Numeric abstract base classes', 'rad_helper': 'bible'},
    {'name': 'random', 'category': 'Numeric and Mathematical Modules', 'summary': 'Generate Pseudo-Random Numbers', 'rad_helper': 'mockutils'},
    {'name': 'statistics', 'category': 'Numeric and Mathematical Modules', 'summary': 'Mathematical statistics functions', 'rad_helper': 'statutils'},
    {'name': 'cmd', 'category': 'Program Frameworks', 'summary': 'Support for line-oriented command interpreters', 'rad_helper': 'bible'},
    {'name': 'shlex', 'category': 'Program Frameworks', 'summary': 'Simple lexical analysis', 'rad_helper': 'textutils'},
    {'name': 'turtle', 'category': 'Program Frameworks', 'summary': 'Turtle graphics', 'rad_helper': 'bible'},
    {'name': 'ast', 'category': 'Python Language Services', 'summary': 'Abstract Syntax Trees', 'rad_helper': 'transpileutils'},
    {'name': 'compileall', 'category': 'Python Language Services', 'summary': 'Byte-compile Python libraries', 'rad_helper': 'transpileutils'},
    {'name': 'dis', 'category': 'Python Language Services', 'summary': 'Disassembler for Python bytecode', 'rad_helper': 'debugutils'},
    {'name': 'keyword', 'category': 'Python Language Services', 'summary': 'Testing for Python keywords', 'rad_helper': 'bible'},
    {'name': 'parser', 'category': 'Python Language Services', 'summary': 'Access Python parse trees', 'rad_helper': 'bible'},
    {'name': 'pickletools', 'category': 'Python Language Services', 'summary': 'Tools for pickle developers', 'rad_helper': 'bible'},
    {'name': 'py_compile', 'category': 'Python Language Services', 'summary': 'Compile Python source files', 'rad_helper': 'transpileutils'},
    {'name': 'pyclbr', 'category': 'Python Language Services', 'summary': 'Python class browser support', 'rad_helper': 'bible'},
    {'name': 'symtable', 'category': 'Python Language Services', 'summary': 'Access to the compiler’s symbol tables', 'rad_helper': 'bible'},
    {'name': 'tabnanny', 'category': 'Python Language Services', 'summary': 'Detection of ambiguous indentation', 'rad_helper': 'bible'},
    {'name': 'token', 'category': 'Python Language Services', 'summary': 'Constants used with Python parse trees', 'rad_helper': 'bible'},
    {'name': 'tokenize', 'category': 'Python Language Services', 'summary': 'Tokenizer for Python source', 'rad_helper': 'bible'},
    {'name': 'annotationlib', 'category': 'Python Language Services', 'summary': 'Functionality for inspecting deferred annotations', 'rad_helper': 'py315utils'},
    {'name': 'frozendict', 'category': 'Python Language Services', 'summary': 'Built-in immutable hashable mapping (PEP 814)', 'rad_helper': 'py315utils'},
    {'name': 'sentinel', 'category': 'Python Language Services', 'summary': 'Built-in sentinel singleton values (PEP 661)', 'rad_helper': 'py315utils'},
    {'name': '__future__', 'category': 'Python Runtime Services', 'summary': 'Future statement definitions', 'rad_helper': 'bible'},
    {'name': '__main__', 'category': 'Python Runtime Services', 'summary': 'Top-level script environment', 'rad_helper': 'bible'},
    {'name': 'abc', 'category': 'Python Runtime Services', 'summary': 'Abstract Base Classes', 'rad_helper': 'bible'},
    {'name': 'atexit', 'category': 'Python Runtime Services', 'summary': 'Exit handlers', 'rad_helper': 'bible'},
    {'name': 'builtins', 'category': 'Python Runtime Services', 'summary': 'Built-in objects', 'rad_helper': 'bible'},
    {'name': 'contextlib', 'category': 'Python Runtime Services', 'summary': 'Utilities for with-statement contexts', 'rad_helper': 'bible'},
    {'name': 'dataclasses', 'category': 'Python Runtime Services', 'summary': 'Data Classes', 'rad_helper': 'objutils'},
    {'name': 'gc', 'category': 'Python Runtime Services', 'summary': 'Garbage Collector interface', 'rad_helper': 'debugutils'},
    {'name': 'inspect', 'category': 'Python Runtime Services', 'summary': 'Inspect live objects', 'rad_helper': 'debugutils'},
    {'name': 'site', 'category': 'Python Runtime Services', 'summary': 'Site-specific configuration hook', 'rad_helper': 'bible'},
    {'name': 'sys', 'category': 'Python Runtime Services', 'summary': 'System-specific parameters and functions', 'rad_helper': 'sysutils'},
    {'name': 'sysconfig', 'category': 'Python Runtime Services', 'summary': 'Provide access to Python’s configuration information', 'rad_helper': 'debugutils'},
    {'name': 'traceback', 'category': 'Python Runtime Services', 'summary': 'Print or retrieve a stack traceback', 'rad_helper': 'bible'},
    {'name': 'warnings', 'category': 'Python Runtime Services', 'summary': 'Warning control', 'rad_helper': 'bible'},
    {'name': 'distutils', 'category': 'Software Packaging and Distribution', 'summary': 'Building and installing Python packages', 'rad_helper': 'bible'},
    {'name': 'ensurepip', 'category': 'Software Packaging and Distribution', 'summary': 'Bootstrapping the pip installer', 'rad_helper': 'bible'},
    {'name': 'venv', 'category': 'Software Packaging and Distribution', 'summary': 'Creation of virtual environments', 'rad_helper': 'pkgutils'},
    {'name': 'zipapp', 'category': 'Software Packaging and Distribution', 'summary': 'Manage executable Python zip archives', 'rad_helper': 'pkgutils'},
    {'name': 'html', 'category': 'Structured Markup Processing Tools', 'summary': 'HyperText Markup Language support', 'rad_helper': 'htmlutils'},
    {'name': 'html.entities', 'category': 'Structured Markup Processing Tools', 'summary': 'Definitions of HTML general entities', 'rad_helper': 'htmlutils'},
    {'name': 'html.parser', 'category': 'Structured Markup Processing Tools', 'summary': 'Simple HTML and XHTML parser', 'rad_helper': 'htmlutils'},
    {'name': 'imp', 'category': 'Superseded Modules', 'summary': 'Access the import internals', 'rad_helper': 'bible'},
    {'name': 'optparse', 'category': 'Superseded Modules', 'summary': 'Parser for command line options', 'rad_helper': 'bible'},
    {'name': 'difflib', 'category': 'Text Processing Services', 'summary': 'Helpers for computing deltas', 'rad_helper': 'diffutils'},
    {'name': 're', 'category': 'Text Processing Services', 'summary': 'Regular expression operations', 'rad_helper': 'regexutils'},
    {'name': 'readline', 'category': 'Text Processing Services', 'summary': 'GNU readline interface', 'rad_helper': 'bible'},
    {'name': 'rlcompleter', 'category': 'Text Processing Services', 'summary': 'Completion function for GNU readline', 'rad_helper': 'bible'},
    {'name': 'stringprep', 'category': 'Text Processing Services', 'summary': 'Internet String Preparation', 'rad_helper': 'bible'},
    {'name': 'textwrap', 'category': 'Text Processing Services', 'summary': 'Text wrapping and filling', 'rad_helper': 'textutils'},
    {'name': 'unicodedata', 'category': 'Text Processing Services', 'summary': 'Unicode Database', 'rad_helper': 'textutils'},
    {'name': 'crypt', 'category': 'Unix Specific Services', 'summary': 'Function to check Unix passwords', 'rad_helper': 'bible'},
    {'name': 'fcntl', 'category': 'Unix Specific Services', 'summary': 'The fcntl and ioctl system calls', 'rad_helper': 'bible'},
    {'name': 'grp', 'category': 'Unix Specific Services', 'summary': 'The group database', 'rad_helper': 'bible'},
    {'name': 'nis', 'category': 'Unix Specific Services', 'summary': 'Interface to Sun’s NIS (Yellow Pages)', 'rad_helper': 'bible'},
    {'name': 'pipes', 'category': 'Unix Specific Services', 'summary': 'Interface to shell pipelines', 'rad_helper': 'bible'},
    {'name': 'posix', 'category': 'Unix Specific Services', 'summary': 'The most common POSIX system calls', 'rad_helper': 'bible'},
    {'name': 'pty', 'category': 'Unix Specific Services', 'summary': 'Pseudo-terminal utilities', 'rad_helper': 'bible'},
    {'name': 'pwd', 'category': 'Unix Specific Services', 'summary': 'The password database', 'rad_helper': 'bible'},
    {'name': 'resource', 'category': 'Unix Specific Services', 'summary': 'Resource usage information', 'rad_helper': 'bible'},
    {'name': 'spwd', 'category': 'Unix Specific Services', 'summary': 'The shadow password database', 'rad_helper': 'bible'},
    {'name': 'syslog', 'category': 'Unix Specific Services', 'summary': 'Unix syslog library routines', 'rad_helper': 'bible'},
    {'name': 'termios', 'category': 'Unix Specific Services', 'summary': 'POSIX style tty control', 'rad_helper': 'bible'},
    {'name': 'tty', 'category': 'Unix Specific Services', 'summary': 'Terminal control functions', 'rad_helper': 'bible'},
    {'name': 'xml.dom', 'category': 'XML Processing Modules', 'summary': 'The Document Object Model API', 'rad_helper': 'xmlutils'},
    {'name': 'xml.dom.minidom', 'category': 'XML Processing Modules', 'summary': 'Minimal DOM implementation', 'rad_helper': 'xmlutils'},
    {'name': 'xml.dom.pulldom', 'category': 'XML Processing Modules', 'summary': 'Support for building partial DOM trees', 'rad_helper': 'bible'},
    {'name': 'xml.etree.ElementTree', 'category': 'XML Processing Modules', 'summary': 'The ElementTree XML API', 'rad_helper': 'xmlutils'},
    {'name': 'xml.parsers.expat', 'category': 'XML Processing Modules', 'summary': 'Fast XML parsing using Expat', 'rad_helper': 'bible'},
    {'name': 'xml.sax', 'category': 'XML Processing Modules', 'summary': 'Support for SAX2 parsers', 'rad_helper': 'bible'},
    {'name': 'xml.sax.handler', 'category': 'XML Processing Modules', 'summary': 'Base classes for SAX handlers', 'rad_helper': 'bible'},
    {'name': 'xml.sax.saxutils', 'category': 'XML Processing Modules', 'summary': 'SAX Utilities', 'rad_helper': 'xmlutils'},
    {'name': 'xml.sax.xmlreader', 'category': 'XML Processing Modules', 'summary': 'Interface for XML parsers', 'rad_helper': 'bible'},

)

WHATS_NEW_315: tuple[dict[str, str], ...] = (
    {"pep": "PEP 810", "title": "Explicit Lazy Imports", "summary": "lazy import syntax defers module loading until first access."},
    {"pep": "PEP 814", "title": "Built-in frozendict", "summary": "Immutable, hashable mapping type (emulated via rad.py315utils.FrozenDict on 3.10-3.14)."},
    {"pep": "PEP 661", "title": "Built-in sentinel", "summary": "Clean singleton sentinel values with stable repr & pickle identity (rad.py315utils.sentinel)."},
    {"pep": "PEP 798", "title": "Unpacking in Comprehensions", "summary": "Allow *chunk and **layer unpacking directly inside list/set/dict comprehensions."},
    {"pep": "profiling", "title": "Unified Profiling Package", "summary": "profiling, profiling.sampling (Tachyon), and profiling.tracing."},
)

WHATS_NEW_314: tuple[dict[str, str], ...] = (
    {"pep": "PEP 649/749", "title": "Deferred Annotations & annotationlib", "summary": "On-demand annotation evaluation via annotationlib (rad.py315utils.get_annotations_safe)."},
    {"pep": "PEP 734", "title": "concurrent.interpreters", "summary": "Multiple isolated subinterpreters in a single process (rad.py315utils.run_in_subinterpreter)."},
    {"pep": "PEP 750", "title": "Template String Literals (t-strings)", "summary": "Safe interpolation primitives for SQL, HTML, shell, and regex."},
    {"pep": "PEP 784", "title": "compression.zstd", "summary": "Native Zstandard compression in the stdlib (rad.compressutils.zstd_compress)."},
)


def is_available(module_name: str) -> bool:
    name = str(module_name or "").strip()
    if not name:
        return False
    if name in sys.builtin_module_names:
        return True
    try:
        return importlib.util.find_spec(name) is not None
    except (ModuleNotFoundError, ValueError, ImportError):
        return False


def categories() -> list[str]:
    seen_cats: list[str] = []
    for entry in PYTHON_STD_BIBLE_MODULES:
        cat = entry["category"]
        if cat not in seen_cats:
            seen_cats.append(cat)
    return seen_cats


def list_modules(category: str | None = None) -> list[dict[str, Any]]:
    if category is None:
        return [dict(e) for e in PYTHON_STD_BIBLE_MODULES]
    target = str(category).strip().lower()
    return [dict(e) for e in PYTHON_STD_BIBLE_MODULES if target in e["category"].lower()]


def get_module(name: str) -> dict[str, Any] | None:
    target = str(name or "").strip().lower()
    for entry in PYTHON_STD_BIBLE_MODULES:
        if entry["name"].lower() == target:
            out = dict(entry)
            out["available"] = is_available(entry["name"])
            return out
    return None


def search(query: str) -> list[dict[str, Any]]:
    q = str(query or "").strip().lower()
    if not q:
        return list_modules()
    hits: list[dict[str, Any]] = []
    for entry in PYTHON_STD_BIBLE_MODULES:
        if (
            q in entry["name"].lower()
            or q in entry["category"].lower()
            or q in entry["summary"].lower()
            or q in entry["rad_helper"].lower()
        ):
            item = dict(entry)
            item["available"] = is_available(entry["name"])
            hits.append(item)
    return hits


def whats_new_315() -> list[dict[str, str]]:
    return [dict(x) for x in WHATS_NEW_315]


def whats_new_314() -> list[dict[str, str]]:
    return [dict(x) for x in WHATS_NEW_314]


bible = _RadModule(
    "bible",
    {
        "PYTHON_STD_BIBLE_MODULES": PYTHON_STD_BIBLE_MODULES,
        "categories": categories,
        "list_modules": list_modules,
        "get_module": get_module,
        "search": search,
        "is_available": is_available,
        "whats_new_315": whats_new_315,
        "whats_new_314": whats_new_314,
    },
    category="Reference Catalog",
    description=f"Offline searchable index of {len(PYTHON_STD_BIBLE_MODULES)} Python 3.15 Standard Library Bible modules across {len(categories())} categories.",
    stdlib_modules=("importlib.util", "sys"),
)
