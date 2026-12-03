from .constants import MODIFIER_KEYS

try:
    import uinput
except ImportError:
    uinput = None


class InputBackend:
    name = "unknown"

    def set_key_map(self, key_map):
        pass

    def emit_key(self, key_label, modifiers):
        raise NotImplementedError


class NullInputBackend(InputBackend):
    name = "disabled"

    def __init__(self, reason=None):
        self.reason = reason
        if reason:
            print(f"Warning: {reason}")

    def emit_key(self, key_label, modifiers):
        return


class UInputBackend(InputBackend):
    name = "uinput"

    def __init__(self):
        if uinput is None:
            raise RuntimeError("python-uinput is not installed")

        self.key_map = {}
        self._warned_symbols = set()
        self.modifier_order = list(MODIFIER_KEYS)

        event_type = uinput.KEY_MAX[0]
        max_code = uinput.KEY_MAX[1]
        capabilities = [
            (event_type, code) for code in range(1, max_code + 1)
        ]
        self.device = uinput.Device(capabilities)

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
