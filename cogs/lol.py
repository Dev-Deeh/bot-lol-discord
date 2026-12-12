"""Riot API: perfil, partida ao vivo, vincular conta, ranking, alertas de elo e resumo pós-partida — tudo em cards."""
import asyncio
import io
import logging
import random
import time

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands, tasks

from core import util
from core.cards_pro import profile_pro
from core.riot import RiotError
from core.util import UserError

log = logging.getLogger("bot.lol")

QUEUES = {420: "Ranqueada Solo/Duo", 440: "Ranqueada Flex", 710: "Ranqueada 5", 400: "Normal Escolha", 430: "Normal às Cegas",
          490: "Partida Rápida", 450: "ARAM", 1700: "Arena", 1900: "URF", 0: "Personalizada"}
RANKED_QUEUES = {420: "RANKED_SOLO_5x5", 440: "RANKED_FLEX_SR"}
KNOWN_LEAGUES = {"RANKED_SOLO_5x5", "RANKED_FLEX_SR", "RANKED_TFT", "RANKED_TFT_TURBO", "RANKED_TFT_DOUBLE_UP"}


def league_of(queue_id, entries):
    """Nome da liga (queueType) da fila. A Ranked 5 (710) é nova e a Riot não documentou o nome:
    usa a liga de LoL que não for Solo/Duo nem Flex."""
    if queue_id in RANKED_QUEUES:
        return RANKED_QUEUES[queue_id]
    if queue_id == 710:
        return next((q for q in entries if q and q not in KNOWN_LEAGUES and "TFT" not in q), None)
    return None


def png(buf, name: str) -> discord.File:
    return discord.File(buf, filename=f"{name}.png")


class VerifyView(util.BaseView):
    # A Riot leva alguns minutos para mostrar o ícone novo na API: o bot fica conferindo sozinho.
    CHECKS, INTERVAL = 13, 15  # ~3 minutos

    def __init__(self, cog, user_id: int, puuid: str, riot_id: str, icon_id: int):
        super().__init__(timeout=1800)
        self.cog, self.user_id, self.puuid, self.riot_id, self.icon_id = cog, user_id, puuid, riot_id, icon_id
        self.checking = False

    @discord.ui.button(label="Já troquei o ícone", emoji="✅", style=discord.ButtonStyle.success)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            return await interaction.response.send_message("Esse botão não é pra você.", ephemeral=True)
        if self.checking:
            return await interaction.response.send_message("⏳ Já estou conferindo, aguarde...", ephemeral=True)
        self.checking = True
        try:
            await interaction.response.defer(ephemeral=True, thinking=True)
            for attempt in range(self.CHECKS):
                summ = await self.cog.bot.riot.summoner_by_puuid(self.puuid)
                if summ and summ.get("profileIconId") == self.icon_id:
                    await self.cog.save_account(interaction.guild, interaction.user, self.puuid, self.riot_id)
                    self.stop()
                    return await interaction.edit_original_response(
                        content=f"✅ Conta **{self.riot_id}** vinculada! Já pode voltar seu ícone pro normal.")
                if attempt == 0:
                    await interaction.edit_original_response(
                        content="⏳ Ainda não apareceu o ícone novo. A Riot costuma levar **1 a 3 minutos** pra "
                                "atualizar — vou ficar conferindo sozinho, não precisa clicar de novo.")
                await asyncio.sleep(self.INTERVAL)
            await interaction.edit_original_response(
                content="❌ Depois de 3 minutos a Riot ainda mostra o ícone antigo. Confira se trocou para o ícone "
                        "da imagem e clique de novo em **Já troquei o ícone**.")
        finally:
            self.checking = False


class Lol(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        self.tracker.start()
        self.pending.start()

    async def cog_unload(self):
        self.tracker.cancel()
        self.pending.cancel()

    # ------------------------------------------------------------ helpers
    async def resolve(self, interaction: discord.Interaction, riot_id: str | None, membro=None):
        """Retorna (puuid, nome, tag) a partir do Riot ID digitado ou da conta vinculada."""
        if riot_id:
            parsed = util.parse_riot_id(riot_id)
            if not parsed:
                raise UserError("Use o formato `Nick#TAG` (ex.: `Faker#KR1`).")
            acc = await self.bot.riot.account_by_riot_id(*parsed)
            if not acc:
                raise UserError(f"Não encontrei a conta **{riot_id}**.")
            return acc["puuid"], acc["gameName"], acc["tagLine"]
        target = membro or interaction.user
        row = await self.bot.db.fetchone(
            "SELECT puuid, riot_id FROM accounts WHERE guild_id=? AND user_id=?", (interaction.guild_id, target.id))
        if not row:
            who = "Você não tem" if target == interaction.user else f"{target.display_name} não tem"
            raise UserError(f"{who} conta vinculada. Use `/vincular Nick#TAG` ou passe o Riot ID no comando.")
        name, _, tag = row["riot_id"].rpartition("#")
        return row["puuid"], name, tag

    async def save_account(self, guild: discord.Guild, member: discord.Member, puuid: str, riot_id: str):
        solo = await self.bot.riot.solo_entry(puuid)
        ids = await self.bot.riot.match_ids(puuid, count=1, type="ranked")
        solo = solo or {}
        await self.bot.db.execute(
            "INSERT OR REPLACE INTO accounts (guild_id, user_id, puuid, riot_id, tier, rank, lp, wins, losses,"
            " last_match) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (guild.id, member.id, puuid, riot_id, solo.get("tier"), solo.get("rank"), solo.get("leaguePoints"),
             solo.get("wins"), solo.get("losses"), ids[0] if ids else ""))
        await util.update_elo_role(guild, member, solo.get("tier"))

    # ------------------------------------------------------------ desvincular (comando ou saída do servidor)
    async def unlink(self, guild_id: int, user_id: int):
        """Apaga tudo que liga a pessoa à conta da Riot nesse servidor."""
        for table in ("accounts", "pending_links", "rank_snap"):
            await self.bot.db.execute(f"DELETE FROM {table} WHERE guild_id=? AND user_id=?", (guild_id, user_id))

    @commands.Cog.listener()
    async def on_raw_member_remove(self, payload: discord.RawMemberRemoveEvent):
        """Saiu, foi expulso ou banido: para de mostrar as partidas. (raw: funciona mesmo fora do cache)"""
        await self.unlink(payload.guild_id, payload.user.id)
        log.info("%s saiu do servidor %s: conta da Riot desvinculada", payload.user, payload.guild_id)

    async def has_left(self, guild: discord.Guild, user_id: int) -> bool:
        """Só diz que saiu se o próprio Discord confirmar (erro de rede não desvincula ninguém)."""
        if guild.get_member(user_id):
            return False
        try:
            await guild.fetch_member(user_id)
        except discord.NotFound as e:
            return e.code in (10007, 10013)  # membro / usuário desconhecido
        except discord.HTTPException:
            pass
        return False

    async def unlink_gone(self):
        """Desvincula quem saiu enquanto o bot estava desligado."""
        for row in await self.bot.db.fetchall("SELECT guild_id, user_id, riot_id FROM accounts"):
            guild = self.bot.get_guild(row["guild_id"])
            if guild and await self.has_left(guild, row["user_id"]):
                await self.unlink(row["guild_id"], row["user_id"])
                log.info("%s não está mais em %s: conta desvinculada", row["riot_id"], guild.name)

    # ------------------------------------------------------------ vínculo na entrada (botão "Bora!")
    async def quick_link(self, guild: discord.Guild, member: discord.Member, riot_id: str,
                         retry: bool = True) -> tuple[bool, str]:
        """Vincula sem a verificação do ícone (servidor de amigos). Nunca levanta erro: devolve (deu certo, texto).
        Se a culpa for da Riot (fora do ar, chave vencida), guarda o Riot ID e tenta de novo sozinho depois."""
        parsed = util.parse_riot_id(riot_id)
        if not parsed:
            return False, f"**{riot_id}** não tá no formato `Nick#TAG` (ex.: `Deeh#BR1`)."
        try:
            acc = await self.bot.riot.account_by_riot_id(*parsed)
            if not acc:
                return False, f"não achei a conta **{riot_id}** na Riot. Confere o nick e a tag."
            taken = await self.bot.db.fetchone(
                "SELECT user_id FROM accounts WHERE guild_id=? AND puuid=? AND user_id<>?",
                (guild.id, acc["puuid"], member.id))
            if taken:
                return False, "essa conta já tá vinculada a outra pessoa do servidor."
            nice_id = f"{acc['gameName']}#{acc['tagLine']}"
            if not await self.bot.riot.summoner_by_puuid(acc["puuid"]):
                return False, f"**{nice_id}** não tem perfil de LoL no servidor BR."
            await self.save_account(guild, member, acc["puuid"], nice_id)
            await self.bot.db.execute("DELETE FROM pending_links WHERE guild_id=? AND user_id=?",
                                      (guild.id, member.id))
            return True, nice_id
        except Exception as e:  # Riot fora do ar, chave vencida, rede...
            log.warning("Vínculo da entrada falhou (%s, %s): %s", member, riot_id, e)
            if retry:
                await self.bot.db.execute(
                    "INSERT OR REPLACE INTO pending_links (guild_id, user_id, riot_id, created_ts) VALUES (?,?,?,?)",
                    (guild.id, member.id, riot_id, int(time.time())))
            return False, "a Riot não respondeu agora. Guardei seu Riot ID e vou tentar de novo sozinho."

    @tasks.loop(minutes=15)
    async def pending(self):
        """Tenta de novo os vínculos que falharam por culpa da Riot (por até 3 dias)."""
        for row in await self.bot.db.fetchall("SELECT * FROM pending_links"):
            guild = self.bot.get_guild(row["guild_id"])
            member = guild.get_member(row["user_id"]) if guild else None
            if member is None or time.time() - row["created_ts"] > 3 * 86400:
                await self.bot.db.execute("DELETE FROM pending_links WHERE guild_id=? AND user_id=?",
                                          (row["guild_id"], row["user_id"]))
                continue
            ok, info = await self.quick_link(guild, member, row["riot_id"], retry=False)
            if ok:
                log.info("Vínculo pendente feito: %s → %s", member, info)
                try:
                    await member.send(f"✅ Consegui vincular sua conta **{info}** no **{guild.name}**!")
                except discord.HTTPException:
                    pass
            elif "Riot não respondeu" not in info:  # erro que não vai se resolver sozinho
                await self.bot.db.execute("DELETE FROM pending_links WHERE guild_id=? AND user_id=?",
                                          (row["guild_id"], row["user_id"]))

    @pending.before_loop
    async def before_pending(self):
        await self.bot.wait_until_ready()

    # ------------------------------------------------------------ /vincular
    @app_commands.command(name="vincular", description="Vincula sua conta da Riot ao Discord (com verificação)")
    @app_commands.describe(riot_id="Seu Riot ID, ex.: Nick#BR1")
    @app_commands.guild_only()
    async def vincular(self, interaction: discord.Interaction, riot_id: str):
        parsed = util.parse_riot_id(riot_id)
        if not parsed:
            raise UserError("Use o formato `Nick#TAG` (ex.: `Nick#BR1`).")
        await interaction.response.defer(ephemeral=True, thinking=True)
        acc = await self.bot.riot.account_by_riot_id(*parsed)
        if not acc:
            raise UserError(f"Não encontrei a conta **{riot_id}**.")
        taken = await self.bot.db.fetchone(
            "SELECT user_id FROM accounts WHERE guild_id=? AND puuid=? AND user_id<>?",
            (interaction.guild_id, acc["puuid"], interaction.user.id))
        if taken:
            raise UserError("Essa conta já está vinculada a outra pessoa do servidor.")
        summ = await self.bot.riot.summoner_by_puuid(acc["puuid"])
        if not summ:
            raise UserError("Essa conta não tem perfil de LoL na região do bot.")

        await self.bot.ddragon.ensure()
        icon = random.choice([i for i in range(29) if i != summ.get("profileIconId")])
        nice_id = f"{acc['gameName']}#{acc['tagLine']}"
        embed = discord.Embed(
            title="🔐 Verificação de conta",
            description=(f"Pra provar que **{nice_id}** é sua, troque o **ícone de perfil** no cliente do LoL "
                         f"para o ícone abaixo (**ícone nº {icon}**, um dos ícones grátis que todo mundo tem).\n\n"
                         f"Depois clique em **Já troquei o ícone**. Você tem 30 minutos."),
            color=0xC89B3C)
        # manda a imagem como arquivo: link externo às vezes não carrega no Discord
        url = self.bot.ddragon.profile_icon(icon)
        file = None
        try:
            async with self.bot.session.get(url) as r:
                if r.status == 200:
                    file = discord.File(io.BytesIO(await r.read()), filename="icone.png")
        except aiohttp.ClientError:
            pass
        embed.set_image(url="attachment://icone.png" if file else url)
        kwargs = {"file": file} if file else {}
        await interaction.followup.send(
            embed=embed, view=VerifyView(self, interaction.user.id, acc["puuid"], nice_id, icon), ephemeral=True,
            **kwargs)

    @app_commands.command(name="desvincular", description="Remove o vínculo da sua conta da Riot")
    @app_commands.guild_only()
    async def desvincular(self, interaction: discord.Interaction):
        await self.unlink(interaction.guild_id, interaction.user.id)
        await util.update_elo_role(interaction.guild, interaction.user, None)
        await interaction.response.send_message("✅ Conta desvinculada.", ephemeral=True)

    # ------------------------------------------------------------ /perfil
    @app_commands.command(name="perfil", description="Card com elo, últimas 5 partidas e campeões mais jogados")
    @app_commands.describe(riot_id="Nick#TAG (vazio = sua conta vinculada)", membro="Membro com conta vinculada")
    async def perfil(self, interaction: discord.Interaction, riot_id: str | None = None,
                     membro: discord.Member | None = None):
        await interaction.response.defer(thinking=True)
        puuid, name, tag = await self.resolve(interaction, riot_id, membro)
        await self.bot.ddragon.ensure()
        riot = self.bot.riot
        # 10 partidas: as 5 últimas aparecem no card; as 10 decidem o campeão de fundo (as partidas ficam em cache)
        summ, entries, ids = await asyncio.gather(
            riot.summoner_by_puuid(puuid), riot.league_entries(puuid), riot.match_ids(puuid, count=10))
        if not summ:
            raise UserError("Essa conta não tem perfil de LoL na região do bot.")
        matches = [m for m in await asyncio.gather(*(riot.match(i) for i in ids)) if m]
        card = await profile_pro(self.bot.cards, name, tag, summ["summonerLevel"], summ["profileIconId"],
                                 entries, matches, puuid, "inferno")
        await interaction.followup.send(file=discord.File(card, filename="perfil.jpg"))

    # ------------------------------------------------------------ /partida
    @app_commands.command(name="partida", description="Card da partida ao vivo de um jogador (scout!)")
    @app_commands.describe(riot_id="Nick#TAG (vazio = sua conta vinculada)", membro="Membro com conta vinculada")
    async def partida(self, interaction: discord.Interaction, riot_id: str | None = None,
                      membro: discord.Member | None = None):
        await interaction.response.defer(thinking=True)
        puuid, name, tag = await self.resolve(interaction, riot_id, membro)
        game = await self.bot.riot.active_game(puuid)
        if not game:
            return await interaction.followup.send(f"😴 **{name}#{tag}** não está em partida agora.")
        await self.bot.ddragon.ensure()

        async def solo_or_none(p):
            if not p.get("puuid"):
                return None
            try:
                return await self.bot.riot.solo_entry(p["puuid"])
            except RiotError:
                return None

        leagues = await asyncio.gather(*(solo_or_none(p) for p in game["participants"]))
        queue = QUEUES.get(game.get("gameQueueConfigId"), "Partida")
        card = await self.bot.cards.live(game, list(leagues), puuid, queue)
        await interaction.followup.send(file=png(card, "partida"))

    # ------------------------------------------------------------ /ranking
    @app_commands.command(name="ranking", description="Ranking de elo (Solo/Duo) do servidor")
    @app_commands.guild_only()
    async def ranking(self, interaction: discord.Interaction):
        rows = await self.bot.db.fetchall("SELECT * FROM accounts WHERE guild_id=?", (interaction.guild_id,))
        if not rows:
            raise UserError("Ninguém vinculou conta ainda. Use `/vincular Nick#TAG`.")
        await interaction.response.defer(thinking=True)
        rows = sorted(rows, key=lambda r: util.elo_score(r["tier"], r["rank"], r["lp"]) or -1, reverse=True)[:15]
        data = [{"name": r["riot_id"].rpartition("#")[0], "tier": r["tier"], "rank": r["rank"], "lp": r["lp"],
                 "wins": r["wins"], "losses": r["losses"]} for r in rows]
        card = await self.bot.cards.ranking(data)
        await interaction.followup.send(file=png(card, "ranking"))

    # ------------------------------------------------------------ rastreador automático
    @tasks.loop(minutes=10)
    async def tracker(self):
        try:
            await self.unlink_gone()
        except Exception:
            log.exception("Erro conferindo quem saiu do servidor")
        await self.bot.ddragon.ensure()
        rows = await self.bot.db.fetchall("SELECT * FROM accounts")
        for row in rows:
            try:
                await self.track_one(row)
            except RiotError as e:
                log.warning("Rastreador: %s", e)
                if e.status in (0, 401, 403):
                    return  # chave ausente/expirada: não adianta continuar
            except Exception:
                log.exception("Erro rastreando %s", row["riot_id"])

    @tracker.before_loop
    async def before_tracker(self):
        await self.bot.wait_until_ready()

    async def track_one(self, row):
        guild = self.bot.get_guild(row["guild_id"])
        if not guild:
            return
        riot = self.bot.riot
        entries = {e.get("queueType"): e for e in await riot.league_entries(row["puuid"])}
        solo = entries.get("RANKED_SOLO_5x5") or {}
        tier, rank, lp = solo.get("tier"), solo.get("rank"), solo.get("leaguePoints")
        name = row["riot_id"].rpartition("#")[0]

        if (tier, rank) != (row["tier"], row["rank"]) and tier:
            old = util.elo_score(row["tier"], row["rank"], row["lp"])
            new = util.elo_score(tier, rank, lp)
            kind = "placed" if old is None else "up" if new > old else "down"
            channel = await util.get_channel(self.bot, guild, "alertas")
            if channel:
                msg = {"placed": "🎯 terminou as MDs!", "up": "🎉 subiu de elo! Bora!",
                       "down": "💀 caiu de elo... F no chat."}[kind]
                card = await self.bot.cards.rank_change(name, tier, rank, lp, kind)
                await channel.send(f"<@{row['user_id']}> {msg}", file=png(card, "elo"))
            try:
                member = guild.get_member(row["user_id"]) or await guild.fetch_member(row["user_id"])
                await util.update_elo_role(guild, member, tier)
            except discord.HTTPException:
                pass

        await self.bot.db.execute(
            "UPDATE accounts SET tier=?, rank=?, lp=?, wins=?, losses=? WHERE guild_id=? AND user_id=?",
            (tier, rank, lp, solo.get("wins"), solo.get("losses"), row["guild_id"], row["user_id"]))

        key = (row["guild_id"], row["user_id"])
        had = {r["queue"] for r in await self.bot.db.fetchall(
            "SELECT queue FROM rank_snap WHERE guild_id=? AND user_id=?", key)}
        for q, e in entries.items():  # primeira vez: guarda o elo atual como ponto de partida
            if q and "TFT" not in q and q not in had:
                await self.bot.db.execute(
                    "INSERT OR IGNORE INTO rank_snap VALUES (?,?,?,?,?,?)",
                    (*key, q, e.get("tier"), e.get("rank"), e.get("leaguePoints")))

        ids = await riot.match_ids(row["puuid"], count=1, type="ranked")
        if not ids or ids[0] == row["last_match"]:
            return
        match = await riot.match(ids[0])
        if not match:
            return
        info = match["info"]
        q = league_of(info["queueId"], entries)
        rank_info = None
        if q and entries.get(q) and info["gameDuration"] >= 300:  # remake não mexe no PDL
            now_e = entries[q]
            snap = await self.bot.db.fetchone(
                "SELECT tier, rank, lp FROM rank_snap WHERE guild_id=? AND user_id=? AND queue=?", (*key, q))
            if snap and q in had:
                before = util.elo_score(snap["tier"], snap["rank"], snap["lp"])
                after = util.elo_score(now_e.get("tier"), now_e.get("rank"), now_e.get("leaguePoints"))
                ended_ms = info.get("gameEndTimestamp") or 0
                fresh = time.time() * 1000 - ended_ms < 25 * 60 * 1000
                if before == after and fresh:
                    return  # a Riot ainda não atualizou o PDL: tenta de novo na próxima volta
                if before is not None and after is not None:
                    changed = (now_e["tier"], now_e.get("rank")) != (snap["tier"], snap["rank"])
                    move = ("up" if after > before else "down") if changed else None
                    rank_info = {"diff": after - before, "tier": now_e["tier"], "rank": now_e.get("rank"),
                                 "lp": now_e.get("leaguePoints"), "move": move}
            await self.bot.db.execute(
                "INSERT OR REPLACE INTO rank_snap VALUES (?,?,?,?,?,?)",
                (*key, q, now_e.get("tier"), now_e.get("rank"), now_e.get("leaguePoints")))

        await self.bot.db.execute("UPDATE accounts SET last_match=? WHERE guild_id=? AND user_id=?",
                                  (ids[0], *key))
        channel = await util.get_channel(self.bot, guild, "partidas")
        if channel:
            p = next(x for x in info["participants"] if x["puuid"] == row["puuid"])
            card = await self.bot.cards.match(p, info, name, QUEUES.get(info["queueId"], "Ranqueada"), rank_info)
            await channel.send(f"<@{row['user_id']}>", file=png(card, "partida"),
                               allowed_mentions=discord.AllowedMentions.none())


async def setup(bot):
    await bot.add_cog(Lol(bot))
