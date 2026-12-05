#!/bin/bash
# Roda na VM (como root): atualiza o bot e grava as configs do servidor XABLAU (ex-Bloom - W/R).
# - tier list: quem tem ⭐ Amigos ganha canal na 📝 TIER LIST; os outros pedem com /tierlist criar;
# - sem cargo automático na entrada (quem entra aperta "Bora!" no 👋・boas-vindas e ganha 🤝 Convidado);
# - jogos grátis e promoções marcam os cargos 🎁 Jogos grátis e 💸 Promoções.
# Uso (no Cloud Shell):
#   gcloud compute ssh bot-deeh-lol --zone=us-central1-a --quiet --command='sudo git -C /opt/bot pull -q; sudo bash /opt/bot/tools/vm_update_xablau.sh'
GUILD=1569317259581587517
cd /opt/bot || exit 1
sudo -u bot git log --oneline -1
sudo -u bot .venv/bin/python - "$GUILD" <<'EOF'
import sqlite3, sys
g = int(sys.argv[1])
c = sqlite3.connect("bot.db")
for k in ("autorole", "privados:cat", "privados:roles"):
    c.execute("DELETE FROM guild_config WHERE guild_id=? AND key=?", (g, k))
for k, v in {"times": "1569487241850527755:1569480060740698184:1578864089285791885",
             "tierlist:cat": "1578864089285791885",
             "ping:gratis": "1578864330126926027",
             "ping:promos": "1578864331448127528"}.items():
    c.execute("INSERT OR REPLACE INTO guild_config (guild_id, key, value) VALUES (?,?,?)", (g, k, v))
c.commit()
print("config:", dict(c.execute("SELECT key, value FROM guild_config WHERE guild_id=? AND key NOT LIKE '%seen' "
                                 "AND key NOT LIKE '%last'", (g,)).fetchall()))
EOF
systemctl restart bot-lol
sleep 45
systemctl is-active bot-lol
journalctl -u bot-lol -n 8 --no-pager -o cat | cut -c1-150
