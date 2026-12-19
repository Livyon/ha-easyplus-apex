"""Coordinator voor de Easyplus Apex System integratie.""" 

import asyncio
import logging

from homeassistant.core import HomeAssistant, callback
from .const import DOMAIN, CONF_HOST, CONF_PORT, CONF_PASSWORD, CONF_STRICT_MODE

_LOGGER = logging.getLogger(__name__)

class EasyplusCoordinator:
    """Beheert de verbinding en data-uitwisseling."""

    def __init__(self, hass: HomeAssistant, entry) -> None:
        """Initialiseer de coordinator."""
        self.hass = hass
        self._entry = entry
        self._host = entry.data[CONF_HOST]
        self._port = entry.data[CONF_PORT]
        self._password = entry.data[CONF_PASSWORD]

        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._is_connected = False
        self._connect_lock = asyncio.Lock()
        self._shutdown_requested = False
        self._send_lock = asyncio.Lock()

        # State
        self._relay_states: dict[int, bool] = {}
        self._dimmer_states: dict[int, int] = {}
        
        # Discovery Sets
        self.known_relays: set[int] = set()
        self.known_dimmers: set[int] = set()
        self.known_inputs: set[int] = set()

        # Listeners
        self._listeners: dict[str, list] = {}
        self._new_relay_callbacks = []
        self._new_dimmer_callbacks = []
        self._new_input_callbacks = []
        self._input_listeners: dict[int, list] = {}
        self._pending_input_events: dict[int, list[bool]] = {}
        
        # Tijdelijke listeners voor de "Discovery by Use" wizard
        self._activity_callbacks = []

    @property
    def is_connected(self) -> bool:
        """Geef aan of de verbinding met de Easyplus controller actief is."""
        return self._is_connected

    def _notify_availability(self) -> None:
        self._notify_listeners("availability")
    
    # --- "Discovery by Use" Logica ---
    async def detect_activity(self, duration: int = 10) -> set[int]:
        """Luister gedurende x seconden naar actieve relais."""
        _LOGGER.info("Starting 'Discovery by Use' for %s seconds", duration)
        active_relays = set()

        @callback
        def _capture_activity(address: int):
            _LOGGER.debug("Activity detected on relay %s", address)
            active_relays.add(address)

        # Voeg tijdelijke listener toe
        self._activity_callbacks.append(_capture_activity)

        # Wacht (blokkeert niet de loop, maar wacht wel hier)
        await asyncio.sleep(duration)

        # Verwijder listener
        if _capture_activity in self._activity_callbacks:
            self._activity_callbacks.remove(_capture_activity)

        _LOGGER.info("Discovery finished. Found relays: %s", active_relays)
        return active_relays
    # ---------------------------------

    def listen_for_new_relays(self, callback_func):
        self._new_relay_callbacks.append(callback_func)

    def listen_for_new_dimmers(self, callback_func):
        self._new_dimmer_callbacks.append(callback_func)

    def listen_for_new_inputs(self, callback_func):
        self._new_input_callbacks.append(callback_func)

    async def connect(self) -> bool:
        async with self._connect_lock:
            if self._is_connected: return True
            if self._shutdown_requested: return False
            try:
                _LOGGER.debug("Attempting to connect to %s:%s", self._host, self._port)
                self._reader, self._writer = await asyncio.wait_for(
                    asyncio.open_connection(self._host, self._port), timeout=10
                )
                if await self._authenticate():
                    self._is_connected = True
                    _LOGGER.info("Successfully connected to Easyplus Apex controller at %s:%s", self._host, self._port)
                    return True
                else:
                    _LOGGER.warning("Authentication failed, closing connection.")
                    await self.disconnect()
                    return False
            except Exception as e:
                _LOGGER.error("Connection error to %s:%s: %s", self._host, self._port, e)
                await self.disconnect()
                return False

    async def _authenticate(self) -> bool:
        try:
            _LOGGER.debug("Authenticating...")
            ready = False
            buffer = b""
            for _ in range(10):
                chunk = await asyncio.wait_for(self._reader.read(1024), timeout=2)
                if not chunk: break
                buffer += chunk
                if b">Ready" in buffer:
                    ready = True
                    break
            if not ready:
                _LOGGER.error("Failed to receive '>Ready' prompt. Buffer: %s", buffer)                
                return False
            self._writer.write(f"Pass {self._password}\n".encode('ascii'))
            await self._writer.drain()
            await asyncio.sleep(0.5)
            if self._writer.is_closing() or self._reader.at_eof():
                return False
            return True
        except Exception as e:
            _LOGGER.error("Exception during authentication: %s", e)
            return False

    async def _receive_loop(self) -> None:
        backoff = 5
        while not self._shutdown_requested:
            if not self._is_connected:
                _LOGGER.info("Attempting to reconnect to Easyplus Apex at %s:%s", self._host, self._port)
                if await self.connect():
                    backoff = 5
                    self._notify_availability()
                    if self._entry.options.get(CONF_STRICT_MODE, False):
                        await self.fetch_initial_states()
                else:
                    await asyncio.sleep(backoff)
                    backoff = min(backoff * 2, 60)
                    continue

            try:
                while self._is_connected and not self._shutdown_requested:
                    data = await self._reader.readuntil(b'\n')
                    line = data.decode('ascii', errors='ignore').strip()
                    if line:
                        _LOGGER.debug("Received: %s", line)
                        self._parse_line(line)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                if not self._shutdown_requested:
                    _LOGGER.error("Error in receive loop: %s", e)
            finally:
                if self._is_connected:
                    await self.disconnect()
                    self._notify_availability()

            if not self._shutdown_requested:
                _LOGGER.info("Connection lost, retrying in %ss...", backoff)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 60)
        _LOGGER.info("Receive loop stopped.")

    def _parse_line(self, line: str) -> None:
        if not line.startswith(">"): return
        try:
            parts = line[1:].split(' ', 1)
            cmd = parts[0]
            params = parts[1] if len(parts) > 1 else ""
            if cmd == "DigitalOut":
                p = params.split(',')
                if len(p) == 2: self._update_relay_state(int(p[0]), p[1] == "ON")
            elif cmd == "AnalogOut":
                p = params.split(',')
                if len(p) == 2: self._update_dimmer_state(int(p[0]), int(p[1]))
            elif cmd == "DigitalIn":
                p = params.split(',')
                if len(p) == 2: self._handle_input(int(p[0]), p[1] == "ON")
        except Exception: pass

    def _update_relay_state(self, address: int, state: bool):
        # 1. Update de status
        changed = self._relay_states.get(address) != state
        self._relay_states[address] = state

        # 2. Trigger Discovery (Auto-create entities)
        if address not in self.known_relays:
            self.known_relays.add(address)
            for cb in self._new_relay_callbacks: cb(address)

        # 3. Trigger Activity Listeners (Voor de Wizard!)
        # We sturen dit ALTIJD, ook als het relais al bekend is
        for cb in self._activity_callbacks:
            cb(address)

        # 4. Update HA Entities
        if changed:
            self._notify_listeners(f"relay_{address}")

    def _update_dimmer_state(self, address: int, value: int):
        if address not in self.known_dimmers:
            self.known_dimmers.add(address)
            for cb in self._new_dimmer_callbacks: cb(address)
        
        value = max(0, min(255, value))
        if self._dimmer_states.get(address) != value:
            self._dimmer_states[address] = value
            self._notify_listeners(f"dimmer_{address}")

    def _handle_input(self, address: int, pressed: bool):
        """Een drukknop (digitale ingang) werd ingedrukt of losgelaten."""
        # 1. Generiek HA event, bruikbaar voor automatiseringen op eender welke ingang
        self.hass.bus.async_fire(
            f"{DOMAIN}_input", {"input": address, "state": "on" if pressed else "off"}
        )

        # 2. Discovery: maak een event entiteit aan bij het eerste gebruik
        if address not in self.known_inputs:
            self.known_inputs.add(address)
            for cb in self._new_input_callbacks: cb(address)

        # 3. Stuur door naar de event entiteit van deze ingang
        listeners = list(self._input_listeners.get(address, []))
        if listeners:
            for cb in listeners: cb(pressed)
        elif self._new_input_callbacks:
            pending = self._pending_input_events.setdefault(address, [])
            if len(pending) < 10:
                pending.append(pressed)

    def add_input_listener(self, address: int, callback_func):
        self._input_listeners.setdefault(address, []).append(callback_func)
        def _remove():
            listeners = self._input_listeners.get(address)
            if listeners and callback_func in listeners:
                listeners.remove(callback_func)
        return _remove

    def pop_pending_input_events(self, address: int) -> list[bool]:
        """Haal gebufferde input-events op die binnenkwamen voor entity-registratie."""
        return self._pending_input_events.pop(address, [])        

    def get_relay_state(self, address: int) -> bool | None:
        return self._relay_states.get(address)

    def get_dimmer_state(self, address: int) -> int | None:
        return self._dimmer_states.get(address)

    def add_listener(self, key: str, callback_func):
        self._listeners.setdefault(key, []).append(callback_func)
        def _remove():
            listeners = self._listeners.get(key)
            if listeners and callback_func in listeners:
                listeners.remove(callback_func)
        return _remove

    def _notify_listeners(self, key: str):
        if key in self._listeners:
            for cb in list(self._listeners[key]): cb()

    async def fetch_initial_states(self) -> None:
        await self.async_send_command("GetData")

    async def async_send_command(self, command: str) -> bool:
        if not self._is_connected or not self._writer: return False
        async with self._send_lock:
            try:
                _LOGGER.debug("Sending: %s", command)
                self._writer.write(f"{command}\n".encode('ascii'))
                await self._writer.drain()
                return True
            except Exception as e:
                _LOGGER.error("Error sending command '%s': %s", command, e)
                return False

    async def disconnect(self):
        self._is_connected = False
        if self._writer:
            try:
                self._writer.close()
                await self._writer.wait_closed()
            except Exception: pass
        self._writer = None
        self._reader = None

    async def stop(self):
        self._shutdown_requested = True
        await self.disconnect()
        await asyncio.sleep(1.0)
