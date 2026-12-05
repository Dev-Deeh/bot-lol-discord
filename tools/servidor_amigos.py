"""Transforma o servidor dos times no XABLAU (servidor de amigos), mantendo o que o bot faz.

- apaga as áreas dos times (divisores ━━━━, categorias "TIME · ..." e seus canais) e os cargos de time;
- cria a categoria 📝 TIER LIST e leva para ela os canais de tier list que já existem;
- põe 🎬・clipes e ➕ Criar sala na 🎮 RESENHA e apaga o divisor vazio dela;
- nome, ícone e textos sem Bloom; 📜・regras vira 👋・boas-vindas, o único canal que quem acabou de entrar vê,
  com as regras, os menus de cargo (rota, jogos, avisos e cor) e o botão "Bora!" que libera o servidor.

Pode rodar de novo: o que já existe é reaproveitado. Sem --aplicar só mostra o que faria.
Rode antes o tools/backup_servidor.py.  Uso: python tools/servidor_amigos.py [--aplicar]"""
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from dotenv import load_dotenv

load_dotenv(".env")
G = "1569317259581587517"
API = "https://discord.com/api/v10"
NOME = "XABLAU"
ICONE = os.path.join(os.path.dirname(__file__), "..", "assets", "xablau", "icone.png")
COR = 0xFF2E88
TIMES = ("SEM RAAGE", "MINISTÉRIO DO FEED", "TIME A1", "BLOOM RED", "BLOOM WHITE")
CARGOS_TIME = ("👑 Capitão ", "🎓 Coach ", "🛡️ Titular ", "🔁 Reserva ")
APLICAR = "--aplicar" in sys.argv
H = {"Authorization": "Bot " + os.environ["DISCORD_TOKEN"], "User-Agent": "DiscordBot (x,1)",
     "Content-Type": "application/json",
     "X-Audit-Log-Reason": urllib.parse.quote("XABLAU: servidor de amigos")}
VIEW, SEND, HISTORY, REACT = 1 << 10, 1 << 11, 1 << 16, 1 << 6
NO_WRITE = SEND | (1 << 35) | (1 << 38)  # enviar, criar tópico público, falar em tópicos

# grupo: (texto do menu, quantos pode marcar, [(emoji, nome, cor, mencionável)])
GRUPOS = {
    "rota": ("🎯 Qual sua rota no LoL? (pode marcar várias)", 5, [
        ("⚔️", "Top", 0, True), ("🌲", "Jungle", 0, True), ("🔮", "Mid", 0, True),
        ("🏹", "ADC", 0, True), ("💖", "Suporte", 0, True)]),
    "jogos": ("🎮 Que mais você joga?", 7, [
        ("🏆", "League of Legends", 0, True), ("🎯", "Valorant", 0, True), ("💣", "CS2", 0, True),
        ("⛏️", "Minecraft", 0, True), ("🪂", "Fortnite", 0, True), ("🧱", "Roblox", 0, True),
        ("🚗", "GTA", 0, True)]),
    "avisos": ("🔔 Quer ser marcado em quê?", 3, [
        ("🎁", "Jogos grátis", 0, True), ("💸", "Promoções", 0, True), ("📣", "Bora jogar", 0, True)]),
    "cor": ("🎨 Cor do seu nome", 1, [
        ("🔴", "Vermelho", 0xFF4D4D, False), ("🟠", "Laranja", 0xFF9F1C, False),
        ("🟡", "Amarelo", 0xFFD60A, False), ("🟢", "Verde", 0x2ECC71, False),
        ("💎", "Ciano", 0x22D3EE, False), ("🔵", "Azul", 0x3B82F6, False),
        ("🟣", "Roxo", 0xA855F7, False), ("🌸", "Rosa", 0xF472B6, False)]),
}
REGRAS = (
    "Aqui é resenha, LoL e jogatina com a galera. Sem textão, só o básico pra ninguém sair chorando:\n\n"
    "**1.** Zoeira liberada, ofensa não. Riu junto é resenha; passou do ponto é xablau de verdade. 💥\n"
    "**2.** Nada de preconceito, assédio ou conteúdo +18. Simples assim.\n"
    "**3.** Spam só vale pro ping no jungle que não gankou. 🌲\n"
    "**4.** Perdeu a ranked? Desabafa na 🎮 resenha, não na DM de ninguém. 😭\n"
    "**5.** Os [Termos](https://discord.com/terms) e as [Diretrizes](https://discord.com/guidelines) "
    "do Discord valem aqui também.\n\n"
    "👇 **Escolhe teus cargos nos menus** (dá pra trocar quando quiser) e aperta **Bora!** pra liberar o servidor.")
REMOTE_CARGO = "📱 Deeh Remote"
REMOTE_CANAL = "📱・deeh-remote"
# Link do instalador (Drive) fica no .env, porque o repositório é público e a sala é só pra quem é de casa.
# Para atualizar o instalador sem trocar o link, use "Gerenciar versões" no arquivo do Drive.
REMOTE_LINK = os.environ.get("DEEH_REMOTE_LINK", "")
REMOTE_TEXTO = (
    "Controla o cliente do LoL pelo celular: aceita a partida, bane, escolhe, troca runas e feitiços. 💜\n\n"
    "**Como usar, em 4 passos** (as imagens estão logo abaixo):\n"
    "**1.** Baixa no botão aqui embaixo e instala no PC.\n"
    "**2.** Copia o **código do PC** e manda no privado do Deeh. Ele te devolve a chave (RR1-...).\n"
    "**3.** Celular no mesmo Wi-Fi: aponta a câmera pro QR da janela.\n"
    "**4.** Pronto. Fila estourou, o celular toca. 🔔\n\n"
    "Esse canal é só pra quem é de casa, então não espalha o link. 🤫")
AVISOS = ("Novidades do servidor, eventos e convocações da galera saem aqui. 💥\n"
          "Quer ser marcado nos jogos grátis e nas promoções? Pega o cargo no 👋・boas-vindas.")


class multipart:
    """Corpo de mensagem com arquivos (imagens anexadas)."""

    def __init__(self, payload, paths):
        self.boundary = "xablau" + os.urandom(8).hex()
        b = self.boundary.encode()
        parts = [b"--" + b + b'\r\nContent-Disposition: form-data; name="payload_json"\r\n'
                 b"Content-Type: application/json\r\n\r\n" + json.dumps(payload).encode()]
        for i, p in enumerate(paths):
            with open(p, "rb") as f:
                parts.append(b"--" + b + f'\r\nContent-Disposition: form-data; name="files[{i}]"; '
                             f'filename="{os.path.basename(p)}"\r\nContent-Type: image/png\r\n\r\n'.encode() + f.read())
        self.data = b"\r\n".join(parts) + b"\r\n--" + b + b"--\r\n"


def call(method, path, body=None):
    headers = H
    if isinstance(body, multipart):
        data = body.data
        headers = dict(H, **{"Content-Type": f"multipart/form-data; boundary={body.boundary}"})
    else:
        data = json.dumps(body).encode() if body is not None else None
    for _ in range(8):
        try:
            req = urllib.request.Request(API + path, data=data, headers=headers, method=method)
            with urllib.request.urlopen(req) as r:
                raw = r.read()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(json.loads(e.read()).get("retry_after", 1) + 0.3)
                continue
            raise RuntimeError(f"{method} {path} {e.code}: {e.read()[:300]}")


def faz(desc, method, path, body=None, fake=None):
    print(("  ✔ " if APLICAR else "  · ") + desc)
    if APLICAR:
        return call(method, path, body)
    return fake


guild = call("GET", f"/guilds/{G}")
me = call("GET", "/users/@me")["id"]
roles = call("GET", f"/guilds/{G}/roles")
chans = call("GET", f"/guilds/{G}/channels")
cats = {c["id"]: c for c in chans if c["type"] == 4}
by_name = {r["name"]: r for r in roles}
team_roles = [r for r in roles if r["name"].startswith(CARGOS_TIME)]
team_role_ids = {r["id"] for r in team_roles}
convidado = by_name["🤝 Convidado"]
amigos = by_name["⭐ Amigos"]


def of_team(cat):
    return any(t in cat["name"].upper() for t in TIMES)


team_cats = [c for c in cats.values() if of_team(c)]
team_cat_ids = {k["id"] for k in team_cats}
tier_chans = [c for c in chans if c.get("parent_id") in team_cat_ids and "TIER LIST" in cats[c["parent_id"]]["name"]]
to_delete = [c for c in chans if c.get("parent_id") in team_cat_ids and c not in tier_chans]
resenha = next(c for c in cats.values() if c["name"] == "🎮 RESENHA")
resenha_div = next((c for c in cats.values() if c["name"].startswith("━") and "RESENHA" in c["name"]), None)
topo = next((c for c in cats.values() if c["name"] in ("📌 BLOOM", f"📌 {NOME}")), None)
staff = next(c for c in cats.values() if "STAFF" in c["name"])
boas = next(c for c in chans if c["name"] in ("📜・regras", "👋・boas-vindas"))
avisos = next(c for c in chans if c["name"] == "📢・avisos")
base_ow = [o for o in resenha["permission_overwrites"] if o["id"] not in team_role_ids]

print(f"{guild['name']} → {NOME}")
print(f"Áreas dos times a apagar: {len(team_cats)} categorias, {len(to_delete)} canais")
print(f"Cargos de time a apagar: {len(team_roles)}")
print(f"Tier lists que vão para 📝 TIER LIST: {len(tier_chans)}")
print("\nPassos:")

# ---------------------------------------------------------------- nome e ícone
with open(ICONE, "rb") as f:
    icon = "data:image/png;base64," + base64.b64encode(f.read()).decode()
faz(f"servidor: nome {NOME} e ícone novo", "PATCH", f"/guilds/{G}", {"name": NOME, "icon": icon})
if guild.get("description"):
    try:
        faz("tirar a descrição \"ORG Bloom\"", "PATCH", f"/guilds/{G}", {"description": None})
    except RuntimeError as e:
        print("    (a descrição só muda em servidor Comunidade:", str(e)[:80], ")")
if topo and topo["name"] != f"📌 {NOME}":
    faz(f"categoria {topo['name']} → 📌 {NOME}", "PATCH", f"/channels/{topo['id']}", {"name": f"📌 {NOME}"})

# ---------------------------------------------------------------- tier list
tier_cat = next((c for c in cats.values() if c["name"] == "📝 TIER LIST"), None)
if tier_cat is None:
    tier_cat = faz("criar a categoria 📝 TIER LIST", "POST", f"/guilds/{G}/channels",
                   {"name": "📝 TIER LIST", "type": 4, "permission_overwrites": base_ow}, fake={"id": "(nova)"})
for c in tier_chans:
    owner = next((o for o in c["permission_overwrites"] if o["type"] == 1 and o["id"] != me), None)
    ow = [dict(o, deny=str(int(o["deny"]) | NO_WRITE), allow=str(int(o["allow"]) & ~NO_WRITE))
          if o["type"] == 0 and o["id"] != G else o for o in base_ow]
    if owner:
        ow.append(owner)
    ow.append({"id": me, "type": 1, "allow": str(VIEW | SEND | (1 << 4)), "deny": "0"})
    faz(f"levar {c['name']} para 📝 TIER LIST", "PATCH", f"/channels/{c['id']}",
        {"parent_id": tier_cat["id"], "permission_overwrites": ow})

# ---------------------------------------------------------------- resenha
names = {c["name"] for c in chans if c.get("parent_id") == resenha["id"]}
if "🎬・clipes" not in names:
    faz("criar 🎬・clipes na RESENHA", "POST", f"/guilds/{G}/channels",
        {"name": "🎬・clipes", "type": 0, "parent_id": resenha["id"]})
if "➕ Criar sala" not in names:
    faz("criar ➕ Criar sala na RESENHA", "POST", f"/guilds/{G}/channels",
        {"name": "➕ Criar sala", "type": 2, "parent_id": resenha["id"]})

# ---------------------------------------------------------------- apagar os times
for c in to_delete:
    faz(f"apagar canal {c['name']}", "DELETE", f"/channels/{c['id']}")
for c in team_cats + ([resenha_div] if resenha_div else []):
    faz(f"apagar categoria {c['name']}", "DELETE", f"/channels/{c['id']}")
for r in team_roles:
    faz(f"apagar cargo {r['name']}", "DELETE", f"/guilds/{G}/roles/{r['id']}")

# ---------------------------------------------------------------- cargos de escolher
role_id = {}
for grupo, (_, _, itens) in GRUPOS.items():
    for emoji, nome, cor, mention in itens:
        full = f"{emoji} {nome}"
        r = by_name.get(full) or faz(f"criar cargo {full}", "POST", f"/guilds/{G}/roles",
                                     {"name": full, "color": cor, "mentionable": mention, "permissions": "0"},
                                     fake={"id": f"<{nome}>"})
        role_id[nome] = r["id"]
if APLICAR:  # cores logo abaixo do cargo do bot, pra cor do nome aparecer por cima dos outros cargos
    cores = {role_id[n] for _, n, _, _ in GRUPOS["cor"][2]}
    allr = sorted(call("GET", f"/guilds/{G}/roles"), key=lambda r: -r["position"])
    my_roles = set(call("GET", f"/guilds/{G}/members/{me}")["roles"])
    my_top = max(r["position"] for r in allr if r["id"] in my_roles)
    color_roles = [r for r in allr if r["id"] in cores]
    order = [r for _, n, _, _ in GRUPOS["cor"][2] for r in color_roles if r["name"].endswith(" " + n)]
    if any(r["position"] < my_top - len(order) for r in order):  # só mexe se ainda não estiverem no topo
        call("PATCH", f"/guilds/{G}/roles", [{"id": r["id"], "position": my_top - 1 - i} for i, r in enumerate(order)])
    print("  ✔ cores acima dos outros cargos")
else:
    print("  · cores acima dos outros cargos")

# ---------------------------------------------------------------- boas-vindas
everyone = {"id": G, "type": 0, "allow": str(VIEW | HISTORY), "deny": str(SEND | REACT | (1 << 35))}
ow = [o for o in boas["permission_overwrites"] if o["id"] != G and o["id"] not in team_role_ids] + [everyone]
faz(f"{boas['name']} → 👋・boas-vindas, visível pra quem acabou de entrar", "PATCH", f"/channels/{boas['id']}",
    {"name": "👋・boas-vindas", "topic": f"Regras rapidinhas, seus cargos e o botão que libera o {NOME}.",
     "permission_overwrites": ow})
for m in call("GET", f"/channels/{boas['id']}/messages?limit=20"):
    if m["author"]["id"] == me:
        faz("apagar a mensagem antiga das regras", "DELETE", f"/channels/{boas['id']}/messages/{m['id']}")
rows = []
for grupo, (placeholder, maxv, itens) in GRUPOS.items():
    opts = [{"label": nome, "value": role_id[nome], "emoji": {"name": emoji}} for emoji, nome, _, _ in itens]
    opts.append({"label": "Nenhuma" if grupo in ("rota", "cor") else "Nenhum", "value": "0", "emoji": {"name": "❌"}})
    rows.append({"type": 1, "components": [{"type": 3, "custom_id": f"cargos:{grupo}", "placeholder": placeholder,
                                            "min_values": 1, "max_values": maxv, "options": opts}]})
rows.append({"type": 1, "components": [{"type": 2, "style": 3, "label": "Bora! Liberar o servidor",
                                        "emoji": {"name": "🚀"}, "custom_id": f"verify:{convidado['id']}"}]})
faz("postar regras + menus de cargo + botão Bora!", "POST", f"/channels/{boas['id']}/messages",
    {"embeds": [{"title": f"💥 Chegou no {NOME}!", "description": REGRAS, "color": COR}], "components": rows})

# ---------------------------------------------------------------- avisos
faz("📢・avisos: tópico sem Bloom", "PATCH", f"/channels/{avisos['id']}", {"topic": f"Avisos do {NOME}"})
for m in call("GET", f"/channels/{avisos['id']}/messages?limit=20"):
    if m["author"]["id"] == me and any("Bloom" in (e.get("title") or "") + (e.get("description") or "")
                                       for e in m.get("embeds", [])):
        faz("trocar a mensagem de boas-vindas do 📢・avisos", "PATCH",
            f"/channels/{avisos['id']}/messages/{m['id']}",
            {"embeds": [{"title": f"📢 Avisos do {NOME}", "description": AVISOS, "color": COR}]})

# ---------------------------------------------------------------- sala do Deeh Remote (cargo dado na mão)
remote_role = by_name.get(REMOTE_CARGO) or faz(f"criar cargo {REMOTE_CARGO} (você dá na mão)", "POST",
                                               f"/guilds/{G}/roles",
                                               {"name": REMOTE_CARGO, "color": 0xD65CFF, "permissions": "0"},
                                               fake={"id": "<remote>"})
remote_ow = [{"id": G, "type": 0, "allow": "0", "deny": str(VIEW)},
             {"id": convidado["id"], "type": 0, "allow": "0", "deny": str(VIEW)},
             {"id": amigos["id"], "type": 0, "allow": "0", "deny": str(VIEW)},
             {"id": remote_role["id"], "type": 0, "allow": str(VIEW | HISTORY), "deny": str(SEND | (1 << 35))},
             {"id": me, "type": 1, "allow": str(VIEW | SEND | HISTORY | (1 << 15)), "deny": "0"}]
remote_ch = next((c for c in chans if c["name"] == REMOTE_CANAL), None)
if remote_ch is None:
    remote_ch = faz(f"criar {REMOTE_CANAL} em 📌 {NOME} (só quem tem o cargo vê)", "POST",
                    f"/guilds/{G}/channels",
                    {"name": REMOTE_CANAL, "type": 0, "parent_id": topo["id"], "permission_overwrites": remote_ow,
                     "topic": "Download e passo a passo do Deeh Remote. Só pra quem é de casa 💜"},
                    fake={"id": "<canal>"})
else:
    faz(f"permissões de {REMOTE_CANAL}", "PATCH", f"/channels/{remote_ch['id']}", {"permission_overwrites": remote_ow})
    for m in call("GET", f"/channels/{remote_ch['id']}/messages?limit=20"):
        if m["author"]["id"] == me:
            faz("apagar post antigo do Deeh Remote", "DELETE", f"/channels/{remote_ch['id']}/messages/{m['id']}")
pasta = os.path.join(os.path.dirname(__file__), "..", "assets", "deeh_remote")
faz("postar a capa + link de download", "POST", f"/channels/{remote_ch['id']}/messages", multipart(
    {"embeds": [{"title": "📱 Deeh Remote", "color": 0xD65CFF, "description": REMOTE_TEXTO,
                 "image": {"url": "attachment://0-capa.png"}}],
     "components": [{"type": 1, "components": [{"type": 2, "style": 5, "label": "Baixar o Deeh Remote (PC)",
                                                "emoji": {"name": "⬇️"}, "url": REMOTE_LINK}]}]},
    [os.path.join(pasta, "0-capa.png")]))
for passo in ("1-instalar", "2-ativar", "3-celular", "4-pronto"):
    faz(f"postar o passo {passo}", "POST", f"/channels/{remote_ch['id']}/messages",
        multipart({}, [os.path.join(pasta, f"{passo}.png")]))

# ---------------------------------------------------------------- ordem das categorias e config do bot
if APLICAR:
    left = [c for c in call("GET", f"/guilds/{G}/channels") if c["type"] == 4]
    left.sort(key=lambda c: (c["id"] == staff["id"], c["id"] == tier_cat["id"], c["position"]))
    call("PATCH", f"/guilds/{G}/channels", [{"id": c["id"], "position": i} for i, c in enumerate(left)])
    print("  ✔ ordenar categorias")
    print(f"\nCONFIG times={amigos['id']}:{resenha['id']}:{tier_cat['id']} tierlist:cat={tier_cat['id']} "
          f"ping:gratis={role_id['Jogos grátis']} ping:promos={role_id['Promoções']}")
else:
    print("\n(simulação: nada foi alterado. Rode com --aplicar para valer.)")
