"""Mudanças de configuração que o bot aplica sozinho uma única vez, ao ligar.

Assim basta reiniciar a VM (o script de boot puxa o código novo): não precisa rodar nada no terminal.
Cada migração fica anotada na tabela meta ("migracao:<nome>") e não roda de novo."""
import logging

log = logging.getLogger("bot.migracoes")

XABLAU = 1569317259581587517  # servidor XABLAU (ex-Bloom - W/R)

MIGRACOES = [
    # sem times nem tier list; entrada pelo botão "Bora!"; jogos grátis e promoções marcam quem pediu
    ("xablau-2026-12-05", XABLAU,
     ("autorole", "privados:cat", "privados:roles", "times", "tierlist:cat"),
     {"ping:gratis": "1578864330126926027", "ping:promos": "1578864331448127528"}),
]


async def aplicar(db):
    for nome, guild_id, apagar, gravar in MIGRACOES:
        if await db.get_meta(f"migracao:{nome}"):
            continue
        for key in apagar:
            await db.set_config(guild_id, key, None)
        for key, value in gravar.items():
            await db.set_config(guild_id, key, value)
        await db.set_meta(f"migracao:{nome}", "ok")
        log.info("Migração aplicada: %s", nome)
