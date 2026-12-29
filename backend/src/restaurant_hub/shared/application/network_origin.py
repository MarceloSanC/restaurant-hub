"""O endereço de rede a contar nas rotas sem login (ADR 11.4.0001 §6)."""

import ipaddress
from typing import Final

# Um assinante IPv6 costuma receber a rede /64 inteira: contar por endereço seria não contar.
_IPV6_SUBSCRIBER_BITS: Final = 64


def network_origin(host: str | None) -> str:
    """O endereço da conexão, ou a rede dele no IPv6; sem endereço, uma contagem só para todos."""
    if host is None:
        return "unknown"
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return host
    if isinstance(address, ipaddress.IPv4Address):
        return str(address)
    if address.ipv4_mapped is not None:
        return str(address.ipv4_mapped)
    return str(ipaddress.ip_network((int(address), _IPV6_SUBSCRIBER_BITS), strict=False))
