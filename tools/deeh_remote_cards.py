"""Desenha as imagens do passo a passo do Deeh Remote (sala 📱・deeh-remote do Discord).

Gera assets/deeh_remote/0-capa.png ... 4-pronto.png no visual do app (preto + neon roxo).
Uso: python tools/deeh_remote_cards.py"""
from pathlib import Path

import qrcode
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "deeh_remote"
FONTS = ROOT / "assets" / "fonts"
W, H = 1200, 675
NEON, NEON_CLARO = (214, 92, 255), (241, 200, 255)
TEXTO, APAGADO, FRACO = (245, 243, 247), (161, 154, 168), (94, 88, 102)
VERDE, VERMELHO = (99, 255, 180), (255, 77, 109)


def font(size, peso="Bold"):
    return ImageFont.truetype(str(FONTS / f"BarlowCondensed-{peso}.ttf"), size)


def base():
    img = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((W - 620, -260, W + 260, 520), fill=NEON + (70,))
    ImageDraw.Draw(glow).ellipse((-300, H - 220, 360, H + 300), fill=NEON + (40,))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(140)))
    return img


def neon_text(img, xy, text, f, fill=NEON_CLARO, anchor="la"):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).text(xy, text, font=f, fill=NEON + (255,), anchor=anchor)
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(9)))
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(3)))
    ImageDraw.Draw(img).text(xy, text, font=f, fill=fill, anchor=anchor)


def glass(img, box, radius=22, outline=(255, 255, 255, 44), fill=(255, 255, 255, 14), glow=False):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    if glow:
        d.rounded_rectangle(box, radius, outline=NEON + (255,), width=4)
        img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(8)))
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        outline = NEON_CLARO + (255,)
    d.rounded_rectangle(box, radius, fill=fill, outline=outline, width=2)
    img.alpha_composite(layer)


def header(img, passo, titulo):
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 6, H), fill=NEON)
    emb = Image.open(OUT / "emblema.png").convert("RGBA").resize((64, 64), Image.LANCZOS)
    img.alpha_composite(emb, (52, 40))
    d.text((128, 50), "DEEH REMOTE", font=font(22, "SemiBold"), fill=APAGADO)
    if passo:
        d.text((128, 74), f"PASSO {passo} DE 4", font=font(22, "SemiBold"), fill=NEON)
    neon_text(img, (60, 130), titulo.upper(), font(64))


def steps(img, items, top=230, x=60, width=470):
    d = ImageDraw.Draw(img)
    y = top
    for i, (title, body) in enumerate(items, 1):
        d.ellipse((x, y, x + 40, y + 40), outline=NEON, width=3)
        d.text((x + 20, y + 21), str(i), font=font(24), fill=NEON_CLARO, anchor="mm")
        d.text((x + 58, y + 2), title, font=font(30), fill=TEXTO)
        yy = y + 40
        for line in wrap(body, font(24, "Medium"), width - 58):
            d.text((x + 58, yy), line, font=font(24, "Medium"), fill=APAGADO)
            yy += 30
        y = yy + 22


def wrap(text, f, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if f.getlength(test) <= width:
            cur = test
        else:
            lines.append(cur)
            cur = w
    return lines + ([cur] if cur else [])


def button(img, box, label, primary=True, glow=False):
    d = ImageDraw.Draw(img)
    if glow:
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(layer).rounded_rectangle(box, 14, outline=NEON + (255,), width=6)
        img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(10)))
    d.rounded_rectangle(box, 14, fill=NEON if primary else (40, 36, 46),
                        outline=NEON_CLARO if glow else None, width=3 if glow else 1)
    cx, cy = (box[0] + box[2]) // 2, (box[1] + box[3]) // 2
    d.text((cx, cy), label, font=font(26), fill=(20, 0, 30) if primary else TEXTO, anchor="mm")


def arrow(img, start, end):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.line((start, end), fill=NEON + (255,), width=6)
    ex, ey = end
    d.polygon([(ex, ey), (ex - 22, ey - 12), (ex - 22, ey + 12)] if start[0] < ex else
              [(ex, ey), (ex + 22, ey - 12), (ex + 22, ey + 12)], fill=NEON + (255,))
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(5)))
    img.alpha_composite(layer)


def window(img, box, title):
    glass(img, box, 16, fill=(16, 14, 20, 255))
    d = ImageDraw.Draw(img)
    x0, y0, x1, _ = box
    d.rounded_rectangle((x0, y0, x1, y0 + 44), 16, fill=(30, 27, 36))
    d.rectangle((x0, y0 + 28, x1, y0 + 44), fill=(30, 27, 36))
    d.text((x0 + 20, y0 + 22), title, font=font(22, "SemiBold"), fill=APAGADO, anchor="lm")
    cy = y0 + 22  # botões do Windows: minimizar, maximizar, fechar
    d.line((x1 - 120, cy, x1 - 106, cy), fill=APAGADO, width=2)
    d.rectangle((x1 - 80, cy - 7, x1 - 66, cy + 7), outline=APAGADO, width=2)
    d.line((x1 - 40, cy - 7, x1 - 26, cy + 7), fill=APAGADO, width=2)
    d.line((x1 - 40, cy + 7, x1 - 26, cy - 7), fill=APAGADO, width=2)


def phone(img, box):
    x0, y0, x1, y1 = box
    glass(img, box, 44, fill=(10, 8, 14, 255), outline=(255, 255, 255, 70))
    ImageDraw.Draw(img).rounded_rectangle(((x0 + x1) // 2 - 50, y0 + 14, (x0 + x1) // 2 + 50, y0 + 30), 8,
                                          fill=(30, 27, 36))


def qr(img, xy, size):
    q = qrcode.QRCode(border=1, box_size=10)
    q.add_data("http://192.168.0.10:8765")
    q.make()
    im = q.make_image(fill_color="black", back_color="white").convert("RGBA").resize((size, size), Image.NEAREST)
    img.alpha_composite(im, xy)


# ---------------------------------------------------------------- telas
def capa():
    img = base()
    emb = Image.open(OUT / "emblema.png").convert("RGBA").resize((400, 400), Image.LANCZOS)
    img.alpha_composite(emb, (W - 470, 140))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 6, H), fill=NEON)
    d.text((60, 90), "SÓ PRA QUEM É DE CASA 💜".replace("💜", ""), font=font(26, "SemiBold"), fill=NEON)
    neon_text(img, (56, 130), "DEEH REMOTE", font(120))
    d.text((60, 270), "Controle o cliente do LoL pelo celular.", font=font(36, "Medium"), fill=TEXTO)
    feats = ["Aceita a partida de qualquer lugar da casa", "Bane e escolhe campeão pelo celular",
             "Troca runas e feitiços", "Entra e sai da fila", "Aviso no celular bloqueado"]
    y = 350
    for f_ in feats:
        d.ellipse((62, y + 10, 74, y + 22), fill=NEON)
        d.text((92, y), f_, font=font(30, "Medium"), fill=APAGADO)
        y += 46
    d.text((60, H - 50), "Windows · Android · iPhone", font=font(24, "SemiBold"), fill=FRACO)
    return img


def instalar():
    img = base()
    header(img, 1, "Baixe e instale")
    steps(img, [("Baixe o instalador", "É o DeehRemote-Instalar.exe, anexado aqui no canal. Ele baixa o resto."),
                ("Se o Windows reclamar", "Clique em \"Mais informações\" e depois em \"Executar assim mesmo\"."),
                ("Instale", "Quando terminar de baixar, o instalador abre. Aceite os termos e clique em Instalar. "
                            "Se o Windows pedir permissão, permita.")])
    box = (600, 150, 1140, 600)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(box, 10, fill=(0, 90, 158))
    d.text((640, 190), "O Windows protegeu o computador", font=font(36, "SemiBold"), fill="white")
    for i, line in enumerate(wrap("O SmartScreen do Windows Defender impediu a inicialização de um aplicativo "
                                  "não reconhecido.", font(24, "Medium"), 460)):
        d.text((640, 250 + i * 30), line, font=font(24, "Medium"), fill=(220, 235, 250))
    d.text((640, 330), "Mais informações", font=font(26, "SemiBold"), fill="white")
    d.line((640, 362, 812, 362), fill="white", width=2)
    d.text((640, 400), "Aplicativo: DeehRemote-Instalar.exe", font=font(22, "Medium"), fill=(200, 222, 245))
    button(img, (660, 510, 900, 566), "Executar assim mesmo", glow=True)
    d.rectangle((920, 510, 1110, 566), outline="white", width=2)
    d.text((1015, 538), "Não executar", font=font(24, "SemiBold"), fill="white", anchor="mm")
    arrow(img, (560, 380), (630, 345))
    arrow(img, (560, 540), (650, 540))
    return img


def ativar():
    img = base()
    header(img, 2, "Ative no seu PC")
    steps(img, [("Copie o código do PC", "Na janela do Deeh Remote, clique em \"Copiar código\"."),
                ("Mande pro Deeh", "Manda o código no privado do Deeh e espera a chave. Ela começa com RR1-."),
                ("Cole e ative", "Cole a chave e clique em ATIVAR. Ela vale só pra esse PC.")])
    window(img, (590, 150, 1150, 610), "Deeh Remote")
    d = ImageDraw.Draw(img)
    d.text((870, 225), "CÓDIGO DO PC", font=font(26, "SemiBold"), fill=APAGADO, anchor="mm")
    neon_text(img, (870, 285), "7F3K-92QD-X4LM", font(58), anchor="mm")
    button(img, (760, 335, 980, 385), "Copiar código", primary=False, glow=True)
    glass(img, (630, 440, 1110, 500), 12, fill=(255, 255, 255, 18))
    d.text((652, 470), "RR1-9QX2-...", font=font(28, "Medium"), fill=TEXTO, anchor="lm")
    button(img, (760, 528, 980, 582), "ATIVAR", glow=True)
    d.text((870, 420), "Cole aqui a chave que o Deeh mandar", font=font(22, "Medium"), fill=FRACO, anchor="mm")
    return img


def celular():
    img = base()
    header(img, 3, "Conecte o celular")
    steps(img, [("Mesmo Wi-Fi", "Celular e PC precisam estar no mesmo Wi-Fi."),
                ("Aponte a câmera pro QR", "Ele aparece na janela do Deeh Remote. Toque no link que abrir."),
                ("Android", "Toque em \"Baixar o app\", instale e abra. Ele acha o PC sozinho."),
                ("iPhone", "No Safari: Compartilhar > \"Adicionar à Tela de Início\".")], top=210)
    window(img, (570, 170, 900, 560), "Deeh Remote")
    qr(img, (625, 235), 220)
    d = ImageDraw.Draw(img)
    d.text((735, 490), "Escaneie com o celular", font=font(24, "SemiBold"), fill=APAGADO, anchor="mm")
    d.text((735, 520), "Código: 482 913", font=font(24, "SemiBold"), fill=NEON_CLARO, anchor="mm")
    arrow(img, (910, 360), (965, 360))
    phone(img, (975, 110, 1165, 600))
    emb = Image.open(OUT / "emblema.png").convert("RGBA").resize((110, 110), Image.LANCZOS)
    img.alpha_composite(emb, (1015, 200))
    neon_text(img, (1070, 345), "PC ACHADO", font(30), anchor="mm")
    d.text((1070, 385), "DESKTOP-DEEH", font=font(20, "Medium"), fill=APAGADO, anchor="mm")
    button(img, (995, 500, 1145, 548), "Baixar o app", glow=True)
    return img


def pronto():
    img = base()
    header(img, 4, "Pronto, só jogar")
    steps(img, [("Fila estourou?", "O celular toca e mostra PARTIDA ENCONTRADA. É só tocar em Aceitar."),
                ("Seleção de campeões", "Bane, escolhe, troca runas e feitiços sem levantar do sofá."),
                ("Deu ruim?", "PC ligado, Deeh Remote aberto e mesmo Wi-Fi. Se o LoL atualizou e parou, "
                              "chama o Deeh.")])
    phone(img, (760, 70, 1030, 640))
    d = ImageDraw.Draw(img)
    neon_text(img, (895, 170), "PARTIDA", font(54), anchor="mm")
    neon_text(img, (895, 222), "ENCONTRADA", font(54), anchor="mm")
    d.text((895, 275), "Ranqueada Solo/Duo", font=font(24, "Medium"), fill=APAGADO, anchor="mm")
    # anel de tempo
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).arc((825, 310, 965, 450), -90, 200, fill=NEON + (255,), width=8)
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(6)))
    img.alpha_composite(layer)
    d.text((895, 380), "12", font=font(64), fill=TEXTO, anchor="mm")
    glass(img, (790, 480, 1000, 556), 38, glow=True, fill=(214, 92, 255, 60))
    d.text((895, 506), "Aceitar !", font=font(32), fill=TEXTO, anchor="mm")
    d.text((895, 536), "Tempo restante: 12 segundos", font=font(18, "Medium"), fill=NEON_CLARO, anchor="mm")
    d.text((895, 590), "Recusar", font=font(22, "SemiBold"), fill=FRACO, anchor="mm")
    return img


if __name__ == "__main__":
    for name, fn in (("0-capa", capa), ("1-instalar", instalar), ("2-ativar", ativar), ("3-celular", celular),
                     ("4-pronto", pronto)):
        fn().convert("RGB").save(OUT / f"{name}.png", optimize=True)
        print("ok", name)
