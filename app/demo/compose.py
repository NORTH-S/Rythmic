"""Compose the screen recording into a 1920x1080 demo video with step captions."""
import json, subprocess, textwrap, os, shutil
from PIL import Image, ImageDraw, ImageFont
REC = "/tmp/rec5"; W, H = 1920, 1080; OUT = "/tmp/vid"; os.makedirs(OUT, exist_ok=True)
F = "/usr/share/fonts/truetype/google-fonts/ofl/firasans/FiraSans-"
f = lambda w, s: ImageFont.truetype(F + w + ".ttf", s)
BG, INK, GREY, MINT, MINT3, CORAL, CORAL4 = "#F3F1EE", "#1F1F1F", "#6B6966", "#CDEFE5", "#3FAF8F", "#E8957C", "#C0533A"
PH_H = 960; PH_W = round(780 * PH_H / 1688); PX, PY = 300, (H - PH_H) // 2
marks = json.load(open(REC + "/marks.json"))["marks"]
STEPS = [m[1] for m in marks[:-1]]
TAG = {0: "SET UP", 1: "TODAY", 2: "CHECK IN", 3: "AI COACH", 4: "SAFETY", 5: "OUR LLM", 6: "WORKOUT", 7: "RATE", 8: "DIGITAL TWIN",
       9: "PROGRESS", 10: "LEAGUE", 11: "GYM", 12: "ADAPTS"}

def base():
    im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
    d.rounded_rectangle([PX - 14, PY - 14, PX + PH_W + 14, PY + PH_H + 14], 58, fill="#161616")
    d.text((960, 92), "RHYTHMIC  ·  APP PROTOTYPE", font=f("SemiBold", 22), fill=CORAL4)
    d.text((960, 124), "Adaptive strength coach for women", font=f("Bold", 44), fill=INK)
    foot = "Planner + personal model (digital twin) run on the phone  ·  ERO language model runs locally on our laptop"
    d.text((960, H - 92), foot, font=f("Regular", 19), fill=GREY)
    d.text((960, H - 64), "The Coalition · Imperial DE4-ERO  ·  coach replies in this video are real outputs from our trained model", font=f("Regular", 17), fill="#9A968F")
    return im, d

for i, s in enumerate(STEPS):
    im, d = base()
    y = 330
    d.text((960, y), f"{i + 1:02d} / {len(STEPS):02d}", font=f("Medium", 24), fill=GREY)
    tw = d.textlength(TAG[i], font=f("Bold", 22))
    d.rounded_rectangle([1060, y - 2, 1060 + tw + 32, y + 34], 18, fill=MINT); d.text((1076, y + 3), TAG[i], font=f("Bold", 22), fill="#1d6e58")
    yy = y + 70
    for line in textwrap.wrap(s, 30):
        d.text((960, yy), line, font=f("SemiBold", 54), fill=INK); yy += 68
    # progress dots
    for k in range(len(STEPS)):
        x = 960 + k * 34
        d.ellipse([x, 760, x + 18, 778], fill=CORAL if k == i else ("#D9D4CD" if k > i else "#B8B4AE"))
    im.save(f"{OUT}/cap{i:02d}.png")

# mask for rounded phone video
m = Image.new("L", (PH_W, PH_H), 0); ImageDraw.Draw(m).rounded_rectangle([0, 0, PH_W - 1, PH_H - 1], 44, fill=255); m.save(f"{OUT}/mask.png")

# caption slideshow timed to the recording
with open(f"{OUT}/caps.txt", "w") as fh:
    for i in range(len(STEPS)):
        start = 0 if i == 0 else marks[i][0]; end = marks[i + 1][0]
        fh.write(f"file '{OUT}/cap{i:02d}.png'\nduration {end - start:.3f}\n")
    fh.write(f"file '{OUT}/cap{len(STEPS) - 1:02d}.png'\n")
total = marks[-1][0] + 0.4
enc = "-c:v libx264 -crf 18 -preset veryfast -pix_fmt yuv420p -r 30"
run = lambda c: subprocess.run(c, shell=True, check=True)
run(f"ffmpeg -v error -y -f concat -safe 0 -i {REC}/frames.txt -f concat -safe 0 -i {OUT}/caps.txt -loop 1 -i {OUT}/mask.png "
    f"-filter_complex \"[0:v]fps=30,scale={PH_W}:{PH_H}:flags=lanczos,format=rgba[p];[2:v]format=gray,scale={PH_W}:{PH_H}[mk];[p][mk]alphamerge[pm];"
    f"[1:v]fps=30,format=rgb24[bg];[bg][pm]overlay={PX}:{PY}:shortest=1,trim=duration={total:.2f},format=yuv420p[v]\" -map [v] {enc} {OUT}/main_tmp.mp4")
os.replace(f"{OUT}/main_tmp.mp4", f"{OUT}/main.mp4")

# intro + outro cards
def card(name, big, small, sub, dur):
    im = Image.new("RGB", (W, H), INK); d = ImageDraw.Draw(im)
    d.text((W / 2, 400), small, font=f("SemiBold", 30), fill=MINT3, anchor="mm")
    d.text((W / 2, 500), big, font=f("Bold", 96), fill="#FAF8F5", anchor="mm")
    d.text((W / 2, 610), sub, font=f("Regular", 34), fill="#B8B4AE", anchor="mm")
    im.save(f"{OUT}/{name}.png")
    run(f"ffmpeg -v error -y -framerate 30 -i {OUT}/{name}.png -vf format=yuv420p,loop=-1:1,trim=duration={dur},fade=t=in:d=0.4,fade=t=out:st={dur - 0.4}:d=0.4 {enc} {OUT}/{name}_tmp.mp4")
    os.replace(f"{OUT}/{name}_tmp.mp4", f"{OUT}/{name}.mp4")
card("intro", "Rhythmic", "THE COALITION  ·  PROTOTYPE DEMO", "Check in  →  AI plan  →  train  →  rate  →  it learns you", 3.5)
card("outro", "It learns you.", "RHYTHMIC", "Rules keep it safe  ·  the digital twin personalises  ·  our own LLM explains", 3.5)
with open(f"{OUT}/all.txt", "w") as fh:
    for n in ("intro", "main", "outro"): fh.write(f"file '{OUT}/{n}.mp4'\n")
run(f"ffmpeg -v error -y -f concat -safe 0 -i {OUT}/all.txt -c copy {OUT}/Rhythmic_demo_tmp.mp4")
os.replace(f"{OUT}/Rhythmic_demo_tmp.mp4", f"{OUT}/Rhythmic_demo.mp4")
print("done")
