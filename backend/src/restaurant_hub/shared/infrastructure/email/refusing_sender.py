"""`EmailSender` de quem não envia e-mail: os comandos fora do HTTP.

O grafo pede um, e o de console se recusa a nascer em produção (#171).
"""

from typing import Never

from restaurant_hub.shared.application.ports.out.email_sender import EmailMessage


class RefusingSender:
    """Recusa todo envio."""

    def send(self, message: EmailMessage) -> Never:
        """Um comando que chega aqui tem defeito: ninguém recebe e-mail por ele."""
        raise RuntimeError("este comando não envia e-mail")
