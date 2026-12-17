# -*- coding: utf-8 -*-
"""Renderer for 9:16 vertical shorts (EN + AR) from one still and one narration WAV.

Usage: python3 render_short.py cfg.json

Config keys:
  audio      path to the narration wav (required)
  still      path to the background still (required)
  title      short title line shown at the top in gold (required)
  narration  the spoken text, used to build the captions (required)
  out        output mp4 path (required)
  lang       "en" or "ar" (default "en") - picks the caption font
  card       optional list of {"text","ref","at"} verse plates burned on screen

Requires ffmpeg, ffprobe and Pillow, and these fonts:
  NotoSans-Regular, NotoSans-Bold, NotoNaskhArabic-Bold
"""
import json, os, subprocess, sys
from PIL import ImageFont

FONTS = {
    'sans': '/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf',
    'sansb': '/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf',
    'naskh': '/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf',
}
GOLD = '&H007AC8E8'          # #E8C87A in ASS BGR
W, H = 1080, 1920
FPS = 30
CAP_WORDS = 6                # words per caption line
TITLE_MARGIN = 150
CAP_MARGIN = 420


def sh(cmd):
    subprocess.run(cmd, check=True)


def dur(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                          '-of', 'csv=p=0', path], capture_output=True, text=True).stdout.strip()
    return float(out)


def ts(t):
    if t < 0:
        t = 0.0
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return '%d:%02d:%05.2f' % (h, m, s)


def esc(txt):
    return txt.replace('\\', '\\\\').replace('{', '(').replace('}', ')')


def chunks(text, n=CAP_WORDS):
    words = text.split()
    return [' '.join(words[i:i + n]) for i in range(0, len(words), n)]


def build_ass(cfg, total):
    lang = cfg.get('lang', 'en')
    capfont = 'naskh' if lang == 'ar' else 'sansb'
    head = """[Script Info]
ScriptType: v4.00+
PlayResX: %d
PlayResY: %d
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Title,%s,62,%s,&H000000FF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,3,1,8,60,60,%d,1
Style: Caption,%s,54,&H00FFFFFF,&H000000FF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,4,1,2,70,70,%d,1
Style: Card,%s,50,&H00FFFFFF,&H000000FF,&H00000000,&H8C000000,0,0,0,0,100,100,0,0,1,4,1,5,70,70,0,1
Style: CardRef,%s,34,%s,&H000000FF,&H00000000,&H8C000000,0,0,0,0,100,100,0,0,1,3,1,2,70,70,180,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" % (W, H, 'NotoNaskhArabic-Bold' if lang == 'ar' else 'NotoSans-Bold', GOLD, TITLE_MARGIN,
       'NotoNaskhArabic-Bold' if lang == 'ar' else 'NotoSans-Bold', CAP_MARGIN,
       'NotoNaskhArabic-Bold' if lang == 'ar' else 'NotoSans-Regular',
       'NotoNaskhArabic-Bold' if lang == 'ar' else 'NotoSans-Regular', GOLD)

    ev = []
    ev.append('Dialogue: 0,%s,%s,Title,,0,0,0,,%s' % (ts(0.2), ts(total), esc(cfg['title'])))

    # captions: distribute the audio span by character count
    ch = chunks(cfg['narration'])
    weights = [max(len(c), 1) for c in ch]
    span = total - 1.0
    tw = float(sum(weights))
    t = 0.6
    for c, w in zip(ch, weights):
        d = span * w / tw
        ev.append('Dialogue: 0,%s,%s,Caption,,0,0,0,,%s' % (ts(t), ts(t + d), esc(c)))
        t += d

    for card in cfg.get('card') or []:
        at = float(card.get('at', 0))
        end = at + float(card.get('hold', 5.0))
        body = esc(card['text'])
        if card.get('ref'):
            body += '\\N{\\fs34\\c%s}%s' % (GOLD, esc(card['ref']))
        ev.append('Dialogue: 1,%s,%s,Card,,0,0,0,,%s' % (ts(at), ts(end), body))
    return head + '\n'.join(ev) + '\n'


def main():
    cfg = json.load(open(sys.argv[1], encoding='utf-8'))
    audio, still, out = cfg['audio'], cfg['still'], cfg['out']
    total = dur(audio)
    work = os.path.dirname(os.path.abspath(out)) or '.'
    ass = os.path.join(work, 'subs.ass')
    open(ass, 'w', encoding='utf-8').write(build_ass(cfg, total))

    frames = max(int(total * FPS), 1)
    vf = ('scale=1620:2880:force_original_aspect_ratio=increase,crop=1620:2880,'
          "zoompan=z='1+0.10*on/%d':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=%d:s=%dx%d:fps=%d,"
          'ass=%s' % (frames, frames, W, H, FPS, ass))
    sh(['ffmpeg', '-y', '-v', 'error', '-loop', '1', '-framerate', str(FPS), '-i', still,
        '-i', audio, '-filter_complex', '[0:v]%s[v]' % vf, '-map', '[v]', '-map', '1:a',
        '-c:v', 'libx264', '-preset', cfg.get('preset', 'medium'), '-crf', str(cfg.get('crf', 21)), '-pix_fmt', 'yuv420p',
        '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', '-shortest', out])
    print('ok %s %.2fs %d bytes' % (out, dur(out), os.path.getsize(out)))


if __name__ == '__main__':
    main()
