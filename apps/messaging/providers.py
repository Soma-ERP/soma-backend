"""Passerelle SMS — interface + implémentations par provider.

Le provider actif est choisi par ``SMS_PROVIDER`` (env) : ``console`` en dev,
``orange`` / ``mtn`` quand les credentials locales seront disponibles.
"""

import logging
from abc import ABC, abstractmethod

from django.conf import settings

logger = logging.getLogger(__name__)


class SmsProvider(ABC):
    @abstractmethod
    def send(self, to: str, body: str) -> str:
        """Envoie un SMS et renvoie une référence provider."""


class ConsoleSmsProvider(SmsProvider):
    def send(self, to, body):
        logger.info("[SMS console] → %s : %s", to, body)
        return "console-fake-ref"


class OrangeSmsProvider(SmsProvider):
    def send(self, to, body):
        raise NotImplementedError("Brancher l'API Orange Cameroon ici.")


class MtnSmsProvider(SmsProvider):
    def send(self, to, body):
        raise NotImplementedError("Brancher l'API MTN MoMo/SMS ici.")


_PROVIDERS = {
    "console": ConsoleSmsProvider,
    "orange": OrangeSmsProvider,
    "mtn": MtnSmsProvider,
}


def get_provider() -> SmsProvider:
    name = getattr(settings, "SMS_PROVIDER", "console")
    return _PROVIDERS[name]()
