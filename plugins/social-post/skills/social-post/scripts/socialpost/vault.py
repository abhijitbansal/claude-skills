"""The Touch ID helper: sign-ins are sealed on disk, and reading them takes the owner's fingerprint."""

import hashlib
import json
import subprocess

from .common import HOME, Refused, private_dir, write_private

EXISTS, NOT_FOUND, AUTH, NO_OPEN, UNTRUSTED = 5, 3, 4, 6, 7


class Vault:
    def __init__(self, home=HOME):
        self.home, self.dir = home, home / "vault"
        self.bin, self.pin = home / "bin/social-post-vault", home / "helper.sha256"

    def _sha(self):
        return hashlib.sha256(self.bin.read_bytes()).hexdigest()

    def _run(self, *args, value=None):
        if not self.bin.is_file() or not self.pin.is_file():
            raise Refused("the Touch ID helper is not built: run setup first")
        if self._sha() != self.pin.read_text().strip():
            raise Refused("the Touch ID helper changed since setup; if you did not change it, find out why before you run setup again")
        res = subprocess.run([str(self.bin), "--vault-dir", str(self.dir), *args], input=value or b"", capture_output=True, check=False)
        if res.returncode == UNTRUSTED:
            raise Refused("the vault key opens without Touch ID, so it is not the one setup made; nothing was read or stored")
        return res

    def setup(self, source):
        """Builds the helper, records its hash and makes the key. An existing key and its sign-ins are kept."""
        private_dir(self.home)
        private_dir(self.bin.parent)
        files = [str(source / name) for name in ("Box.swift", "Vault.swift", "main.swift")]
        try:
            built = subprocess.run(["xcrun", "swiftc", "-O", *files, "-o", str(self.bin)], capture_output=True, text=True, check=False)
        except OSError as err:
            raise Refused("this needs macOS with the Xcode command line tools (xcode-select --install)") from err
        if built.returncode != 0:
            raise Refused(f"the helper did not build:\n{built.stderr[-2000:]}")
        write_private(self.pin, self._sha().encode())
        made = self._run("init")
        if made.returncode not in (0, EXISTS):
            raise Refused(f"the vault key could not be made: {made.stderr.decode(errors='replace').strip()}")

    def has(self, name):
        code = self._run("has", name).returncode
        if code not in (0, NOT_FOUND):
            raise Refused(f"the vault could not be read ({code})")
        return code == 0

    def put(self, name, value):
        code = self._run("put", name, value=json.dumps(value).encode()).returncode
        if code != 0:
            raise Refused(f"the sign-in could not be stored ({code}); run setup first")

    def get(self, names, reason):
        """One tap for all names. `reason` is shown in the Touch ID dialog."""
        res = self._run("get", "--script", reason, *names)
        if res.returncode == AUTH:
            raise Refused("Touch ID was not given, so nothing was sent")
        if res.returncode == NO_OPEN:
            raise Refused("a stored sign-in does not open; sign in again")
        try:
            values = [json.loads(line) for line in res.stdout.splitlines()]
        except ValueError:
            values = []
        if res.returncode != 0 or len(values) != len(names):
            raise Refused(f"the vault could not be read ({res.returncode})")
        return values

    def delete(self, name):
        if self._run("delete", name).returncode not in (0, NOT_FOUND):
            raise Refused("the sign-in could not be removed")
