"""The connector: a small program that stays on a customer's server, watches one site from there and reports to IronEye.

It uses nothing but Python's standard library and imports nothing else of this package, so its container holds only this folder.
It opens no port, calls only the addresses that its own configuration names, and runs no command that it is sent.
"""

VERSION = "0.1.0"
PROTOCOL = 1
