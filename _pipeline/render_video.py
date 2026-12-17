# -*- coding: utf-8 -*-
"""Renderer for the Islamic pages long videos (AR + EN).

Usage: python3 render_video.py <config.json>

The config gives the parts (wav path, still path, narration text), the verse
cards, the on-screen title, and the output path. Captions are placed on the
real pauses of the audio, verse cards sit on a measured plate, and the result
is encoded two-pass under the 25 MiB upload ceiling.

Requires ffmpeg, ffprobe and Pillow, and these fonts:
  NotoSans-Regular, NotoSans-Bold, NotoSerif-Italic, NotoNaskhArabic-Bold
"""
import json, os, re, subprocess, sys
from PIL import ImageFont

FONTS = {
    'sans': '/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf',
    'sansb': '/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf',
    'serif': '/usr/share/fonts/truetype/noto/NotoSerif-Italic.ttf',
    'naskh': '/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf',
}
GOLD = '&H007AC8E8'          # #E8C87A in ASS BGR
FPS = 30
LEAD = 3.0                   # title card before the first part
GAP = 0.45                   # silence between parts
TAIL = 2.5                   # end card
CAP_SIZE = 42
MAXW = 1520


def sh(cmd):
    subprocess.run(cmd, check=True)


def dur(path):
    return float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                                 '-of', 'csv=p=0', path], capture_output=True, text=True).stdout.strip())


def ts(t):
    return '%d:%02d:%05.2f' % (t // 3600, (t % 3600) // 60, t % 60)


def meas(txt, fp, size):
    return ImageFont.truetype(fp, size).getlength(txt)


def wrap(txt, fp, size, maxw=MAXW):
    lines, cur = [], ''
    for w in txt.split():
        c = (cur + ' ' + w).strip()
        if meas(c, fp, size) <= maxw:
            cur = c
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def cap(t):
    return t[:1].upper() + t[1:]


def split_captions(text):
    text = re.sub(r'\s+', ' ', text).strip()
    out = []
    for s in re.split(r'(?<=[.!?])\s+', text):
        if len(wrap(s, FONTS['sans'], CAP_SIZE)) <= 2:
            out.append(s)
            continue
        cur = ''
        for ch in re.split(r'(?<=[,;:])\s+', s):
            cand = ch if not cur else cur + ' ' + ch
            if len(wrap(cand, FONTS['sans'], CAP_SIZE)) <= 2:
                cur = cand
            else:
                if cur:
                    out.append(cur)
                cur = ch
        if cur:
            out.append(cur)
    merged = []
    for c in out:
        if merged and len(c.split()) <= 3 and len(wrap(merged[-1] + ' ' + c, FONTS['sans'], CAP_SIZE)) <= 2:
            merged[-1] = merged[-1] + ' ' + c
        else:
            merged.append(c)
    return [cap(c) for c in merged]


def pauses(wav, gap=0.18):
    r = subprocess.run(['ffmpeg', '-v', 'info', '-i', wav, '-af',
                        'silencedetect=noise=-30dB:d=%s' % gap, '-f', 'null', '/dev/null'],
                       capture_output=True, text=True).stderr
    return [float(x) for x in re.findall(r'silence_end: ([0-9.]+)', r)]


def plate(x0, y0, x1, y1, alpha='34'):
    return ('{\\an7\\pos(0,0)\\p1\\1c&H000000&\\1a&H%s&}m %d %d l %d %d %d %d %d %d{\\p0}'
            % (alpha, int(x0), int(y0), int(x1), int(y0), int(x1), int(y1), int(x0), int(y1)))


HEAD = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,NotoSans,42,&H00FFFFFF,&H00FFFFFF,&H00101010,&H90000000,0,0,0,0,100,100,0,0,1,3,1,2,200,200,90,1
Style: Verse,NotoSans,44,&H00FFFFFF,&H00FFFFFF,&H00101010,&H00000000,0,0,0,0,100,100,0,0,1,2,1,5,80,80,0,1
Style: Title,NotoSerif,90,&H00FFFFFF,&H00FFFFFF,&H00101010,&H00000000,-1,0,0,0,100,100,0,0,1,3,2,5,80,80,0,1
Style: Plate,NotoSans,10,&H00000000,&H00000000,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def build(cfg, workdir):
    parts = cfg['parts']                      # [{wav, still, text}]
    verses = cfg['verses']                    # {V1: {ar, ref}}
    out = cfg['out']
    tl, t = [], LEAD
    for p in parts:
        d = dur(p['wav'])
        tl.append((t, d))
        t += d + GAP
    endcard = tl[-1][0] + tl[-1][1]
    ev = ['Dialogue: 0,%s,%s,Title,,0,0,0,,{\\an5\\fs96\\1c%s}%s\\N{\\fs40\\1c&H00FFFFFF}%s'
          % (ts(0.3), ts(LEAD - 0.1), GOLD, cfg['title'], cfg.get('subtitle', '')),
          'Dialogue: 0,%s,%s,Plate,,0,0,0,,%s' % (ts(0.3), ts(LEAD - 0.1), plate(200, 420, 1720, 660, '50'))]
    VCARD = 4.6
    for i, (p, (start, adur)) in enumerate(zip(parts, tl)):
        seq = []
        for tk in re.split(r'(\[\[V\d\]\])', p['text']):
            tk = tk.strip()
            if not tk:
                continue
            m = re.match(r'\[\[(V\d)\]\]', tk)
            if m:
                seq.append(('v', m.group(1)))
            else:
                seq.extend(('c', c) for c in split_captions(tk))
        caps = [c for k, c in seq if k == 'c']
        ws = [len(c.split()) for c in caps]
        tot = sum(ws) or 1
        est, acc = [], 0
        for w in ws[:-1]:
            acc += w
            est.append(start + adur * acc / tot)
        onsets = [o for o in pauses(p['wav']) if 0.25 < o < adur - 0.15]
        bounds, last = [], start
        for e in est:
            best, bd = None, 1e9
            for o in onsets:
                ot = start + o
                if ot <= last + 0.4:
                    continue
                if abs(ot - e) < bd:
                    bd, best = abs(ot - e), ot
            best = best or e
            bounds.append(best)
            last = best
        for k in range(1, len(bounds)):
            if bounds[k] <= bounds[k - 1] + 0.4:
                bounds[k] = bounds[k - 1] + 0.4
        starts = [start] + bounds
        ends = bounds + [start + adur]
        cards, ci = [], 0
        for k, c in seq:
            if k == 'v':
                cards.append((c, ci))
            else:
                ci += 1
        wins = []
        for name, c in cards:
            w = starts[c] if c < len(caps) else start + adur
            wins.append((w, w + VCARD, name))
        for idx, c in enumerate(caps):
            if any(starts[idx] < w1 and ends[idx] > w0 for w0, w1, _ in wins):
                continue
            ev.append('Dialogue: 0,%s,%s,Cap,,0,0,0,,%s' % (ts(starts[idx]), ts(ends[idx]), c))
        for w0, w1, name in wins:
            v = verses[name]
            rows = [(v.get('label', 'مقتطف'), FONTS['sansb'], 30),
                    (v['ar'], FONTS['naskh'], 56),
                    (v['ref'], FONTS['sans'], 30)]
            bw = max(meas(t_, f_, s_) for t_, f_, s_ in rows) + 88
            bh = sum(s_ * 1.30 for _, _, s_ in rows) + 60
            cx, cy = 960, 540
            ev.append('Dialogue: 0,%s,%s,Plate,,0,0,0,,%s' % (
                ts(w0), ts(w1), plate(cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2)))
            txt = ('{\\an5\\1c%s\\fs30\\b1}%s\\N' % (GOLD, v.get('label', 'مقتطف'))
                   + '{\\r}{\\fs56\\fnNotoNaskhArabic\\1c&H00FFFFFF&}%s\\N' % v['ar']
                   + '{\\r}{\\fs30\\fnNotoSans\\1c%s}%s' % (GOLD, v['ref']))
            ev.append('Dialogue: 0,%s,%s,Verse,,0,0,0,,%s' % (ts(w0), ts(w1), txt))
    ev.append('Dialogue: 0,%s,%s,Title,,0,0,0,,{\\an5\\1c%s\\fs64}%s\\N{\\fs38\\1c&H00FFFFFF}%s'
              % (ts(endcard + 0.2), ts(endcard + TAIL - 0.1), GOLD, cfg.get('end_title', cfg['title']),
                 cfg.get('end_sub', '')))
    ev.append('Dialogue: 0,%s,%s,Plate,,0,0,0,,%s'
              % (ts(endcard + 0.2), ts(endcard + TAIL - 0.1), plate(360, 430, 1560, 650, '50')))
    ass = os.path.join(workdir, 'subs.ass')
    open(ass, 'w', encoding='utf-8').write(HEAD + '\n'.join(ev) + '\n')

    # audio track: lead silence + parts with gaps + tail
    audio = os.path.join(workdir, 'audio.wav')
    cmd = ['ffmpeg', '-y', '-v', 'error']
    for p in parts:
        cmd += ['-i', p['wav']]
    fc = ['aevalsrc=0:d=%s:s=48000[a_lead]' % LEAD]
    for i in range(len(parts)):
        fc.append('[%d:a]aresample=48000,apad=pad_dur=%s[a%d]' % (i, GAP if i < len(parts) - 1 else TAIL, i))
    fc.append('%sconcat=n=%d:v=0:a=1[a_body]' % (''.join('[a%d]' % i for i in range(len(parts))), len(parts)))
    fc.append('[a_lead][a_body]concat=n=2:v=0:a=1[aout]')
    cmd += ['-filter_complex', ';'.join(fc), '-map', '[aout]', '-ac', '1', '-ar', '48000', audio]
    sh(cmd)

    # video segments (Ken Burns), then concat
    segs = []
    for i, (p, (start, adur)) in enumerate(zip(parts, tl)):
        seg = os.path.join(workdir, 'seg%d.mp4' % i)
        segs.append(seg)
        n = max(2, int(round((adur + (GAP if i < len(parts) - 1 else TAIL)) * FPS)))
        z = ('min(1+0.075*on/%d,1.08)' % n) if i % 2 == 0 else ('max(1.08-0.075*on/%d,1.0)' % n)
        vf = ('scale=2400:1350:force_original_aspect_ratio=increase,crop=2400:1350,'
              "zoompan=z='%s':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=%d:s=1920x1080:fps=%d,format=yuv420p" % (z, n, FPS))
        sh(['ffmpeg', '-y', '-v', 'error', '-i', p['still'], '-vf', vf, '-frames:v', str(n),
            '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '17', seg])
    lst = os.path.join(workdir, 'list.txt')
    open(lst, 'w').write(''.join("file '%s'\n" % s for s in segs))
    silent = os.path.join(workdir, 'silent.mp4')
    sh(['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', lst, '-c', 'copy', silent])
    return silent, audio, ass, endcard + TAIL


def encode(silent, audio, ass, out, workdir, video_kbps=None, pass_no=2):
    total = dur(silent)
    if video_kbps is None:
        video_kbps = int((20.5 * 8192) / total)
    vf = 'subtitles=%s:fontsdir=/usr/share/fonts/truetype,format=yuv420p' % ass
    base = ['ffmpeg', '-y', '-v', 'error', '-i', silent, '-i', audio, '-vf', vf, '-c:v', 'libx264',
            '-preset', 'veryfast', '-tune', 'stillimage', '-b:v', '%dk' % video_kbps,
            '-maxrate', '%dk' % int(video_kbps * 1.4), '-bufsize', '1200k', '-g', '60',
            '-pass', str(pass_no), '-passlogfile', os.path.join(workdir, 'passlog')]
    if pass_no == 1:
        sh(base + ['-an', '-f', 'null', '/dev/null'])
    else:
        sh(base + ['-map', '0:v', '-map', '1:a', '-c:a', 'aac', '-b:a', '64k',
                   '-ac', '1', '-ar', '48000', '-movflags', '+faststart', out])
    return video_kbps


if __name__ == '__main__':
    cfg = json.load(open(sys.argv[1], encoding='utf-8'))
    wd = cfg.get('workdir', os.path.dirname(os.path.abspath(sys.argv[1])))
    os.makedirs(wd, exist_ok=True)
    mode = sys.argv[2] if len(sys.argv) > 2 else 'build'
    if mode == 'build':
        silent, audio, ass, total = build(cfg, wd)
        print('built', silent, 'total %.1fs' % total)
    else:
        silent = os.path.join(wd, 'silent.mp4')
        audio = os.path.join(wd, 'audio.wav')
        ass = os.path.join(wd, 'subs.ass')
        kbps = encode(silent, audio, ass, cfg['out'], wd, cfg.get('video_kbps'), int(mode))
        print('encoded pass', mode, 'at', kbps, 'kbps ->', cfg['out'], os.path.getsize(cfg['out']))
