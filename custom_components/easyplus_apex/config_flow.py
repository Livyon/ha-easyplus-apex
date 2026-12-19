"""Config flow for Easyplus Apex System integration.""" 
import logging
import asyncio
from typing import Any
import xml.etree.ElementTree as ET
import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError

from .const import (
    DOMAIN, CONF_HOST, CONF_PORT, CONF_PASSWORD,
    CONF_COVERS, CONF_COVER_NAME, CONF_ADDR_DIR, 
    CONF_ADDR_POWER, CONF_TRAVEL_TIME, CONF_INVERT_DIR,
    CONF_XML_CONTENT
)

_LOGGER = logging.getLogger(__name__)

STEP_USER_DATA_SCHEMA = vol.Schema({
    vol.Required(CONF_HOST): str,
    vol.Required(CONF_PORT, default=2024): int,
    vol.Required(CONF_PASSWORD): str,
})


def _is_valid_xml(xml_content: str) -> bool:
    """Controleer of de geplakte XML geldig is."""
    if not xml_content or not xml_content.strip():
        return False
    try:
        ET.fromstring(xml_content)
        return True
    except ET.ParseError:
        return False

async def validate_input(host: str, port: int, password: str) -> dict[str, str]:
    """Validate connection."""
    _LOGGER.info("Validating connection to Easyplus Apex at %s:%s", host, port)
    reader = None
    writer = None
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port), timeout=10
        )
        _LOGGER.debug("TCP connection established to %s:%s, waiting for banner...", host, port)        

        ready_received = False
        buffer = b""        
        try:
            for _ in range(10): 
                chunk = await asyncio.wait_for(reader.read(1024), timeout=2)
                if not chunk: break
                buffer += chunk
                _LOGGER.debug("Validation read buffer: %s", buffer)
                if b">Ready" in buffer:
                    ready_received = True
                    break
            if not ready_received:
                _LOGGER.error("Did not receive '>Ready'. Buffer: %s", buffer)                
                raise CannotConnect("Did not receive '>Ready' prompt.")
        except Exception as e:
            _LOGGER.error("Error reading banner: %s", e)            
            raise CannotConnect(f"Error reading banner: {e}")

        _LOGGER.debug("Banner received, sending authentication payload...")        
        pass_cmd = f"Pass {password}\n"
        writer.write(pass_cmd.encode('ascii'))
        await writer.drain()

        try:
            await asyncio.wait_for(reader.read(1), timeout=0.5)
        except asyncio.TimeoutError:
            pass 
        except asyncio.IncompleteReadError:
            raise InvalidAuth("Connection closed after password.")
        
        return {"title": f"Easyplus Apex ({host})"}

    except (InvalidAuth, CannotConnect) as err:
        raise err
    except Exception as err:
        _LOGGER.exception("Unexpected error")
        raise CannotConnect(f"Unexpected error: {err}")
    finally:
        if writer:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass

class EasyplusApexConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Easyplus Apex System."""
    VERSION = 1
    
    def __init__(self):
        self.login_data = {}
        self.title = ""

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return EasyplusOptionsFlowHandler()

    async def async_step_user(self, user_input: dict[str, any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            unique_id = f"{user_input[CONF_HOST]}:{user_input[CONF_PORT]}"
            await self.async_set_unique_id(unique_id)
            self._abort_if_unique_id_configured()

            try:
                info = await validate_input(
                    user_input[CONF_HOST],
                    user_input[CONF_PORT],
                    user_input[CONF_PASSWORD],
                )
                self.login_data = user_input
                self.title = info["title"]
                return await self.async_step_choice()

            except CannotConnect:
                errors["base"] = "cannot_connect"
            except InvalidAuth:
                errors["base"] = "invalid_auth"
            except Exception:
                _LOGGER.exception("Unexpected exception")
                errors["base"] = "unknown"

        return self.async_show_form(
            step_id="user", data_schema=STEP_USER_DATA_SCHEMA, errors=errors
        )

    async def async_step_choice(self, user_input=None) -> ConfigFlowResult:
        return self.async_show_menu(
            step_id="choice",
            menu_options=["auto_discovery", "upload_xml"]
        )

    async def async_step_auto_discovery(self, user_input=None) -> ConfigFlowResult:
        return self.async_create_entry(title=self.title, data=self.login_data)

    async def async_step_upload_xml(self, user_input=None) -> ConfigFlowResult:
        errors: dict[str, str] = {}        
        if user_input is not None:
            if not _is_valid_xml(user_input[CONF_XML_CONTENT]):
                errors["base"] = "invalid_xml"
            else:
                return self.async_create_entry(
                    title=self.title, 
                    data=self.login_data,
                    options={CONF_XML_CONTENT: user_input[CONF_XML_CONTENT]}
                )

        return self.async_show_form(
            step_id="upload_xml",
            data_schema=vol.Schema({vol.Required(CONF_XML_CONTENT): str}),
            errors=errors,
            description_placeholders={"info": "Open config.xml, kopieer alles en plak hier."}
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Laat de gebruiker IP, poort of wachtwoord wijzigen zonder entiteiten te verliezen."""
        reconfigure_entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                info = await validate_input(
                    user_input[CONF_HOST],
                    user_input[CONF_PORT],
                    user_input[CONF_PASSWORD],
                )
                unique_id = f"{user_input[CONF_HOST]}:{user_input[CONF_PORT]}"
                if unique_id != reconfigure_entry.unique_id:
                    await self.async_set_unique_id(unique_id)
                    self._abort_if_unique_id_configured()
                return self.async_update_reload_and_abort(
                    reconfigure_entry,
                    unique_id=unique_id,
                    title=info["title"],
                    data=user_input,
                )
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except InvalidAuth:
                errors["base"] = "invalid_auth"
            except Exception:
                _LOGGER.exception("Unexpected exception during reconfigure")
                errors["base"] = "unknown"

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema({
                vol.Required(CONF_HOST, default=reconfigure_entry.data.get(CONF_HOST, "")): str,
                vol.Required(CONF_PORT, default=reconfigure_entry.data.get(CONF_PORT, 2024)): int,
                vol.Required(CONF_PASSWORD, default=reconfigure_entry.data.get(CONF_PASSWORD, "")): str,
            }),
            errors=errors,
        )


class EasyplusOptionsFlowHandler(OptionsFlow):
    """Handle Easyplus options."""

    def __init__(self) -> None:
        # Kopie van de lijst wordt lazy geladen via self.config_entry
        self.covers: list[dict[str, Any]] | None = None
        self.detected_ids = []
        self.editing_cover_idx = None # Houdt bij welk rolluik we bewerken

    def _get_covers(self) -> list[dict[str, Any]]:
        if self.covers is None:
            self.covers = list(self.config_entry.options.get(CONF_COVERS, []))
        return self.covers
    
    async def async_step_init(self, user_input=None) -> ConfigFlowResult:
        """Start menu."""
        covers = self._get_covers()        
        menu = [
            "import_xml_config",
            "detect_cover_start", 
            "add_cover_manual"
        ]
        # Toon Edit/Remove alleen als er covers zijn
        if covers:
            menu.append("edit_cover_select") # NIEUW
            menu.append("remove_cover")
            
        return self.async_show_menu(step_id="init", menu_options=menu)

    # --- XML IMPORT (Refresh) ---
    async def async_step_import_xml_config(self, user_input=None) -> ConfigFlowResult:
        errors: dict[str, str] = {}        
        if user_input is not None:
            if not _is_valid_xml(user_input[CONF_XML_CONTENT]):
                errors["base"] = "invalid_xml"
            else:
                # Hier gebruiken we de helper om te zorgen dat we niets overschrijven
                # Maar let op: XML import overschrijft sowieso veel, dat is de bedoeling.
                # De logica in __init__.py handelt de verwerking af.
                new_opts = dict(self.config_entry.options)
                new_opts[CONF_XML_CONTENT] = user_input[CONF_XML_CONTENT]
                return self.async_create_entry(title="XML Imported", data=new_opts)

        return self.async_show_form(
            step_id="import_xml_config",
            data_schema=vol.Schema({vol.Required(CONF_XML_CONTENT): str}),
            errors=errors,            
            description_placeholders={"info": "Plak nieuwe XML content."}
        )

    # --- NIEUW: EDIT COVER FLOW ---
    async def async_step_edit_cover_select(self, user_input=None) -> ConfigFlowResult:
        """Stap 1: Kies welk rolluik je wilt aanpassen."""
        covers = self._get_covers()
        if user_input is not None:
            # Zoek de index van de gekozen naam
            name = user_input[CONF_COVER_NAME]
            self.editing_cover_idx = None
            for idx, cov in enumerate(covers):
                if cov[CONF_COVER_NAME] == name:
                    self.editing_cover_idx = idx
                    break
            if self.editing_cover_idx is None:
                return await self.async_step_init()                    
            return await self.async_step_edit_cover_config()

        names = [c[CONF_COVER_NAME] for c in covers]
        return self.async_show_form(
            step_id="edit_cover_select",
            data_schema=vol.Schema({vol.Required(CONF_COVER_NAME): vol.In(names)})
        )

    async def async_step_edit_cover_config(self, user_input=None) -> ConfigFlowResult:
        """Stap 2: Pas de waardes aan."""
        covers = self._get_covers()
        if self.editing_cover_idx is None or self.editing_cover_idx >= len(covers):
            return await self.async_step_init()
        current_conf = covers[self.editing_cover_idx]

        if user_input is not None:
            # Update de lijst
            updated_cover = {
                CONF_COVER_NAME: user_input[CONF_COVER_NAME],
                CONF_ADDR_DIR: int(user_input[CONF_ADDR_DIR]),
                CONF_ADDR_POWER: int(user_input[CONF_ADDR_POWER]),
                CONF_TRAVEL_TIME: float(user_input[CONF_TRAVEL_TIME]),
                CONF_INVERT_DIR: user_input[CONF_INVERT_DIR],
                "origin": current_conf.get("origin", "manual") # Behoud origin info
            }
            covers[self.editing_cover_idx] = updated_cover
            return self._update_entry()

        return self.async_show_form(
            step_id="edit_cover_config",
            data_schema=vol.Schema({
                vol.Required(CONF_COVER_NAME, default=current_conf[CONF_COVER_NAME]): str,
                vol.Required(CONF_ADDR_DIR, default=current_conf[CONF_ADDR_DIR]): int,
                vol.Required(CONF_ADDR_POWER, default=current_conf[CONF_ADDR_POWER]): int,
                vol.Required(CONF_TRAVEL_TIME, default=current_conf[CONF_TRAVEL_TIME]): vol.Coerce(float),
                vol.Optional(CONF_INVERT_DIR, default=current_conf.get(CONF_INVERT_DIR, False)): bool,
            })
        )

    # --- WIZARD ---
    async def async_step_detect_cover_start(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            return await self.async_step_detect_listening()
        return self.async_show_form(step_id="detect_cover_start", last_step=False)

    async def async_step_detect_listening(self, user_input=None) -> ConfigFlowResult:
        coordinator = self.hass.data[DOMAIN][self.config_entry.entry_id]
        changed_relays = await coordinator.detect_activity(duration=10)
        self.detected_ids = sorted(list(changed_relays))
        if len(self.detected_ids) < 2:
            return self.async_show_form(step_id="detect_failed", errors={"base": "too_few_relays"})
        return await self.async_step_detect_confirm()

    async def async_step_detect_confirm(self, user_input=None) -> ConfigFlowResult:
        covers = self._get_covers()        
        r1 = self.detected_ids[0]
        r2 = self.detected_ids[1]
        if user_input is not None:
            new_cover = {
                CONF_COVER_NAME: user_input[CONF_COVER_NAME],
                CONF_ADDR_DIR: int(user_input[CONF_ADDR_DIR]),
                CONF_ADDR_POWER: int(user_input[CONF_ADDR_POWER]),
                CONF_TRAVEL_TIME: float(user_input[CONF_TRAVEL_TIME]),
                CONF_INVERT_DIR: user_input[CONF_INVERT_DIR],
                "origin": "wizard"
            }
            covers.append(new_cover)
            return self._update_entry()

        return self.async_show_form(
            step_id="detect_confirm",
            description_placeholders={"r1": str(r1), "r2": str(r2)},
            data_schema=vol.Schema({
                vol.Required(CONF_COVER_NAME): str,
                vol.Required(CONF_ADDR_DIR, default=r1): int,
                vol.Required(CONF_ADDR_POWER, default=r2): int,
                vol.Required(CONF_TRAVEL_TIME, default=25.0): vol.Coerce(float),
                vol.Optional(CONF_INVERT_DIR, default=False): bool,
            })
        )

    async def async_step_detect_failed(self, user_input=None) -> ConfigFlowResult:
        return await self.async_step_init()

    # --- HANDMATIG ---
    async def async_step_add_cover_manual(self, user_input=None) -> ConfigFlowResult:
        covers = self._get_covers()        
        if user_input is not None:
            user_input[CONF_TRAVEL_TIME] = float(user_input[CONF_TRAVEL_TIME])
            user_input["origin"] = "manual"
            covers.append(user_input)
            return self._update_entry()

        return self.async_show_form(
            step_id="add_cover_manual",
            data_schema=vol.Schema({
                vol.Required(CONF_COVER_NAME): str,
                vol.Required(CONF_ADDR_DIR): int,
                vol.Required(CONF_ADDR_POWER): int,
                vol.Required(CONF_TRAVEL_TIME, default=25.0): vol.Coerce(float),
                vol.Optional(CONF_INVERT_DIR, default=False): bool,
            })
        )

    # --- VERWIJDEREN ---
    async def async_step_remove_cover(self, user_input=None) -> ConfigFlowResult:
        covers = self._get_covers()        
        if user_input is not None:
            name = user_input[CONF_COVER_NAME]
            self.covers = [c for c in covers if c[CONF_COVER_NAME] != name]
            return self._update_entry()

        if not covers:
            return self.async_abort(reason="no_covers")
        names = [c[CONF_COVER_NAME] for c in covers]
        return self.async_show_form(
            step_id="remove_cover",
            data_schema=vol.Schema({vol.Required(CONF_COVER_NAME): vol.In(names)})
        )

    def _update_entry(self):
        """Helper om de config op te slaan ZONDER de XML data te wissen."""
        # We maken een kopie van de HUIDIGE opties
        new_data = dict(self.config_entry.options)
        # We overschrijven alleen de 'covers' key met onze nieuwe lijst
        new_data[CONF_COVERS] = self._get_covers()
        
        # Sla op. Dit behoudt nu CONF_XML_SWITCHES, etc.
        return self.async_create_entry(title="", data=new_data)

class CannotConnect(HomeAssistantError): pass
class InvalidAuth(HomeAssistantError): pass
