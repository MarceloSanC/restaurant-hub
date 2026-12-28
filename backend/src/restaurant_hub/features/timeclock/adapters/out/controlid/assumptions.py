"""O que a documentação pública do RHiD **não** afirma, num lugar só (Stage 7.3).

Cada função é uma suposição nossa, com o item de `docs/domain/timeclock/attendance.md` §8
que a confirma no piloto. Se o piloto a desmentir, muda-se aqui; o resto do adapter só usa
o que o Swagger do RHiD (versão 0.0.1) e o leiaute do AFD (versão 004) dizem.
"""

import codecs
import hashlib
import json
from datetime import UTC, datetime, tzinfo

AFD_ENCODING = "iso-8859-1"  # leiaute do AFD, item 2


def decode_afd(body: bytes, charset: str | None) -> str | None:
    """**V4** — o corpo da rota do AFD: texto puro ou texto dentro de JSON.

    O Swagger declara `application/json` e mostra um exemplo `text/plain`. As duas formas
    se distinguem sem ambiguidade: linha de AFD começa por algarismo, texto em JSON começa
    por aspas. Sem `charset`, vale a codificação do leiaute. `None` é "nem uma nem outra".
    """
    payload = body.removeprefix(codecs.BOM_UTF8)
    if payload.lstrip().startswith(b'"'):
        try:
            text = json.loads(payload)
        except ValueError:
            return None
        return text if isinstance(text, str) else None
    try:
        return payload.decode(charset or AFD_ENCODING, errors="replace")
    except LookupError:
        return payload.decode(AFD_ENCODING)


def afd_query(equipment_id: int, after: int | None, limit: int) -> dict[str, int]:
    """**V6** — ler por NSR, sem datas, e em páginas da ordem crescente do NSR.

    `dataIni` e `dataFinal` não são obrigatórios no Swagger, mas ele não diz o que
    acontece sem eles. E `nsrInicial` é o NSR "a partir do qual" se inclui: pede-se o
    próprio `after`, e não `after + 1`, porque assim nada se perde se ele for exclusivo; o
    registro relido é descartado por quem chama.
    """
    return {"idEquipamento": equipment_id, "nsrInicial": after or 0, "limit": limit}


def last_sync_instant(raw: object, unit_zone: tzinfo) -> datetime | None:
    """**V8** — `lastSyncDate` como a última vez que o relógio entregou marcações.

    O Swagger dá só o formato `date-time`, sem significado nem fuso. Sem fuso, vale a mais
    antiga das duas leituras (UTC e relógio da unidade): errar para trás deixa o turno
    pendente; errar para a frente acusaria uma falta que não houve.
    """
    if not isinstance(raw, str):
        return None
    try:
        moment = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if moment.year <= 1:  # `DateTime.MinValue` do .NET: nunca sincronizou
        return None
    if moment.tzinfo is not None:
        return moment
    return min(moment.replace(tzinfo=UTC), moment.replace(tzinfo=unit_zone))


def chained_hash(signed_fields: str, previous_hash: str) -> str:
    """O SHA-256 do registro tipo 7, encadeado ao tipo 7 anterior.

    O leiaute lista os dados (campos 1 a 7 e o hash do registro anterior), mas não diz como
    juntá-los. Supõe-se a concatenação como estão no arquivo. Por ser suposição, um hash
    que não confere só gera aviso; não tira a marcação do lote.
    """
    return hashlib.sha256(
        (signed_fields + previous_hash).encode(AFD_ENCODING, "replace")
    ).hexdigest()
