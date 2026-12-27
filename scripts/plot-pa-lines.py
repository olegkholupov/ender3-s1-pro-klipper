# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Plot nominal PA lines from the checked file, without simulating extrusion."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

folder = Path(__file__).resolve().parents[1] / "orca/pa-black"
img = Image.new("RGB", (1100, 1000), "#f6f8fb")
draw = ImageDraw.Draw(img)
def label(x, y, txt, size=20, anchor="mm"):
    draw.text((x, y), txt, fill="#17344d", font=ImageFont.truetype("arial.ttf",size), anchor=anchor)

label(550, 36, "Pressure Advance   /   Чёрный ABS   /   Вид сверху", 32)
label(550, 82, "Задний край стола", 22)
label(80, 135, "№")
label(174, 135, "PA, с")
label(344, 135, "20 мм/с")
label(635, 135, "80 мм/с")
label(920, 135, "20 мм/с")
for x in (420,840):
    draw.rectangle((x-36,162,x+36,922),fill="#ffe6bf")
    draw.line((x,162,x,922),fill="#c39654",width=2)
n = 0
for cmd in (folder/"abs_black_pa_lines.gcode").read_text().splitlines():
    if cmd.startswith("SET_PRESSURE_ADVANCE"):
        pa = float(cmd.split("=")[-1])
    if cmd.startswith("G1 X50 Y"):
        n += 1
        y = 898 - (int(cmd.split()[2][1:])-58)*7.5
        label(80,y,str(n))
        label(174,y,f"{pa:.3f}".replace(".",","))
        draw.line((270,y,990,y), fill="#15354b", width=5)
assert n == 17
label(550,960,"Ручка стола   •   Цветом отмечены зоны смены скорости",23)
img.save(folder/"layout.png")
