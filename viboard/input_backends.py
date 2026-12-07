from .constants import MODIFIER_KEYS

try:
    import uinput
except ImportError:
    uinput = None


class InputBackendUnavailable(RuntimeError):
    """Raised when the input backend cannot be initialized.

    ``reason`` is shown to the user, while ``hint`` contains the concrete
    remediation step (usually a command to run and a restart reminder).
    """

    def __init__(self, reason, hint=None):
        super().__init__(reason)
        self.reason = reason
        self.hint = hint


class InputBackend:
    name = "unknown"
    available = True
    status_message = None
    hint = None

    def set_key_map(self, key_map):
        pass

    def emit_key(self, key_label, modifiers):
        raise NotImplementedError


class NullInputBackend(InputBackend):
    name = "disabled"
    available = False

    def __init__(self, reason=None, hint=None):
        self.reason = reason
        self.status_message = reason
        self.hint = hint
        if reason:
            print(f"Warning: {reason}")

    def emit_key(self, key_label, modifiers):
        return


class UInputBackend(InputBackend):
    name = "uinput"

    def __init__(self):
        if uinput is None:
            raise InputBackendUnavailable(
                "python-uinput is not installed",
                "Install it with: sudo apt install python3-uinput\n"
                "Then restart viboard.",
            )

        self.key_map = {}
        self._warned_symbols = set()
        self.modifier_order = list(MODIFIER_KEYS)

        event_type = uinput.KEY_MAX[0]
        max_code = uinput.KEY_MAX[1]
        capabilities = [
            (event_type, code) for code in range(1, max_code + 1)
        ]
        try:
            self.device = uinput.Device(capabilities)
        except Exception as exc:
            raise InputBackendUnavailable(
                f"Cannot open /dev/uinput ({exc})",
                "Check /dev/uinput permissions or run "
                "scripts/setup-uinput.sh, then restart viboard.",
            ) from exc

    @staticmethod
    def _uinput_key(symbol):
        key = getattr(uinput, symbol, None)
        if isinstance(key, tuple) and len(key) == 2 and all(
            isinstance(item, int) for item in key
        ):
            return key
        return None

    def _resolve_symbol(self, symbol):
        if isinstance(symbol, (list, tuple)):
            candidates = symbol
        else:
            candidates = (symbol,)
        for candidate in candidates:
            if not isinstance(candidate, str):
                continue
            key = self._uinput_key(candidate)
            if key is not None:
                return key
        label = symbol if isinstance(symbol, str) else repr(symbol)
        if label not in self._warned_symbols:
            self._warned_symbols.add(label)
            print(f"Warning: Unknown input event symbol: {label}")
        return None

    def set_key_map(self, key_map):
        resolved = {}
        for key_label, symbol in key_map.items():
            key_event = self._resolve_symbol(symbol)
            if key_event is not None:
                resolved[key_label] = key_event
        self.key_map = resolved

    def emit_key(self, key_label, modifiers):
        key_event = self.key_map.get(key_label)
        if key_event is None:
            return

        for mod_key in self.modifier_order:
            if modifiers.get(mod_key, False):
                mod_event = self.key_map.get(mod_key)
                if mod_event is not None:
                    self.device.emit(mod_event, 1)

        self.device.emit(key_event, 1)
        self.device.emit(key_event, 0)

        for mod_key in self.modifier_order:
            if modifiers.get(mod_key, False):
                mod_event = self.key_map.get(mod_key)
                if mod_event is not None:
                    self.device.emit(mod_event, 0)
