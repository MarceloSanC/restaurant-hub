"""Os dois e-mails do cadastro público.

**Nada que a pessoa digitou entra na mensagem** (ADR 13.5.0002): qualquer um pode pedir um cadastro
para o e-mail de outro, e um nome de restaurante com um endereço dentro viraria golpe entregue por
nós.
"""

from restaurant_hub.shared.application.ports.out.email_sender import EmailMessage

_SUBJECT = "Seu cadastro no Restaurant Hub"


def confirmation_message(to: str, base_url: str, token: str) -> EmailMessage:
    """Para o e-mail sem conta: o link que confirma o cadastro."""
    return EmailMessage(
        to=to,
        subject=_SUBJECT,
        body_text=(
            "Recebemos o cadastro do seu restaurante no Restaurant Hub.\n\n"
            "Confirme o e-mail e defina a sua senha por este link:\n"
            f"{base_url.rstrip('/')}/confirmar-cadastro?token={token}\n\n"
            "Se não foi você, ignore esta mensagem: nada será criado."
        ),
    )


def account_exists_message(to: str, base_url: str) -> EmailMessage:
    """Para o e-mail que já tem conta, pendente e desativada inclusive."""
    base = base_url.rstrip("/")
    return EmailMessage(
        to=to,
        subject=_SUBJECT,
        body_text=(
            "Recebemos um pedido de cadastro com este e-mail, que já tem conta no "
            "Restaurant Hub. Nenhum restaurante novo foi criado.\n\n"
            f"Para entrar: {base}/login\n"
            f"Se esqueceu a senha: {base}/esqueci-senha\n\n"
            "Se nada disso funcionar, a conta pode estar desativada: fale com o responsável "
            "pelo restaurante.\n\n"
            "Se não foi você, ignore esta mensagem."
        ),
    )
