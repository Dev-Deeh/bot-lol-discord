"""Cargos que a própria pessoa escolhe (rota, jogos, avisos e cor do nome).

Cada menu do canal de boas-vindas tem o custom_id "cargos:<grupo>" e as opções têm o ID do cargo como valor
(a opção "0" é "nenhum"). O que a pessoa marca SUBSTITUI o que ela tinha naquele grupo. Como tudo fica no
próprio menu, funciona depois que o bot reinicia e em qualquer servidor. As mensagens são postadas pelo
tools/servidor_amigos.py."""
import logging
import re

import discord
from discord.ext import commands

log = logging.getLogger("bot.cargos")


class RoleSelect(discord.ui.DynamicItem[discord.ui.Select], template=r"cargos:(?P<grupo>[a-z]+)"):
    def __init__(self, grupo: str):
        super().__init__(discord.ui.Select(custom_id=f"cargos:{grupo}",
                                           options=[discord.SelectOption(label="-", value="0")]))
        self.grupo = grupo

    @classmethod
    async def from_custom_id(cls, interaction, item, match: re.Match):
        return cls(match["grupo"])

    @staticmethod
    def group_role_ids(message: discord.Message, custom_id: str) -> set[int]:
        for row in message.components:
            for comp in getattr(row, "children", []):
                if getattr(comp, "custom_id", None) == custom_id:
                    return {int(o.value) for o in comp.options if o.value != "0"}
        return set()

    async def callback(self, interaction: discord.Interaction):
        member, guild = interaction.user, interaction.guild
        group_ids = self.group_role_ids(interaction.message, self.item.custom_id)
        chosen = {int(v) for v in interaction.data.get("values", []) if v != "0"} & group_ids
        have = {r.id for r in member.roles}
        add = [r for i in chosen - have if (r := guild.get_role(i))]
        remove = [r for i in (group_ids - chosen) & have if (r := guild.get_role(i))]
        try:
            if remove:
                await member.remove_roles(*remove, reason="Escolheu os próprios cargos")
            if add:
                await member.add_roles(*add, reason="Escolheu os próprios cargos")
        except discord.Forbidden:
            return await interaction.response.send_message("⚠️ Não tenho permissão pra mexer nesses cargos. "
                                                           "Avisa um admin.", ephemeral=True)
        names = [r.name for r in sorted((guild.get_role(i) for i in chosen), key=lambda r: -r.position) if r]
        text = "✅ Fechou! Agora você tem: " + ", ".join(names) if names else "🧹 Limpei esses cargos de você."
        await interaction.response.send_message(text, ephemeral=True)


class Cargos(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        self.bot.add_dynamic_items(RoleSelect)


async def setup(bot):
    await bot.add_cog(Cargos(bot))
