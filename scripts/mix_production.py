"""Assemble already-verified replays and MK narration on the rendering host."""
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 48000
FONT = '/System/Library/Fonts/Supplemental/Arial Bold.ttf'


def run(args):
    subprocess.run(args, check=True, stdin=subprocess.DEVNULL)


def probe(path):
    return json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-show_streams',
                                              '-show_format', '-of', 'json', str(path)], stdin=subprocess.DEVNULL))


def duration(path):
    return float(next(s for s in probe(path)['streams'] if s['codec_type'] == 'video')['duration'])


def audio(path):
    data = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', str(path), '-f', 'f32le',
                                    '-ar', str(SR), '-ac', '2', '-'], stdin=subprocess.DEVNULL)
    return np.frombuffer(data, np.float32).reshape(-1, 2).copy()


def edges(a, seconds=.04):
    a = a.copy()
    n = min(round(seconds * SR), len(a) // 2)
    if n:
        ramp = (.5 - .5 * np.cos(np.linspace(0, np.pi, n)))[:, None]
        a[:n] *= ramp
        a[-n:] *= ramp[::-1]
    return a


def fit(a, seconds):
    n = round(seconds * SR)
    return np.pad(a[:n], ((0, max(0, n-len(a))), (0, 0)))


def voice(path):
    # Preserve the entire arena reverb tail; only fade the outer edges.
    return edges(audio(path), .06)


def normalize(wav, out):
    p = subprocess.run(['ffmpeg', '-hide_banner', '-i', str(wav), '-af',
                        'loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json', '-f', 'null', '-'],
                       capture_output=True, text=True, check=True, stdin=subprocess.DEVNULL)
    measured, _ = json.JSONDecoder().raw_decode(p.stderr[p.stderr.rfind('{'):])
    gain = min(-16-float(measured['input_i']), -2-float(measured['input_tp']))
    run(['ffmpeg', '-v', 'error', '-y', '-i', str(wav), '-af', f'volume={gain}dB',
         '-c:a', 'pcm_f32le', str(out)])
    return gain


def mux(video, wav, out):
    run(['ffmpeg', '-v', 'error', '-y', '-i', str(video), '-i', str(wav), '-c:v', 'copy',
         '-c:a', 'aac', '-b:a', '192k', '-ar', str(SR), '-movflags', '+faststart', str(out)])


def card(image, text, seconds, fps, out):
    words = out.with_suffix('.txt')
    words.write_text(text)
    vf = ("drawbox=x=0:y=0:w=iw:h=ih:color=black@0.72:t=fill,"
          f"drawtext=fontfile='{FONT}':textfile='{words}':fontsize=76:fontcolor=white:"
          'line_spacing=30:x=(w-text_w)/2:y=(h-text_h)/2')
    run(['ffmpeg', '-v', 'error', '-y', '-loop', '1', '-i', str(image), '-t', str(seconds),
         '-vf', vf, '-r', str(fps), '-c:v', 'libx264', '-crf', '18', '-pix_fmt', 'yuv420p',
         '-video_track_timescale', '60000', '-an', str(out)])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('manifest')
    a = ap.parse_args()
    m = json.loads(Path(a.manifest).read_text())
    out = Path('output/final'); out.mkdir(parents=True, exist_ok=True)
    work = Path('output/mix'); work.mkdir(parents=True, exist_ok=True)
    games = m['games']
    raw = [Path(g['video']) for g in games]
    fps = float(m['fps'])
    intro_a = np.concatenate([voice('voice/n01_intro.mp3'), np.zeros((SR//3, 2)),
                              voice('voice/n02_rules.mp3'), np.zeros((SR//2, 2))])
    outro_a = np.concatenate([voice('voice/n03_outro.mp3'), np.zeros((SR*2, 2))])
    intro_img, outro_img = work/'intro.png', work/'outro.png'
    run(['ffmpeg', '-v', 'error', '-y', '-i', str(raw[0]), '-frames:v', '1', str(intro_img)])
    run(['ffmpeg', '-v', 'error', '-y', '-sseof', '-0.1', '-i', str(raw[-1]), '-frames:v', '1', str(outro_img)])
    intro, outro = work/'intro.mp4', work/'outro.mp4'
    card(intro_img, 'STREET FIGHTER II TURBO\nCLAUDE vs CHATGPT\nEvery move chosen by the models',
         len(intro_a)/SR, fps, intro)
    card(outro_img, m['winner_label']+' WINS\n'+m['score_label'], len(outro_a)/SR, fps, outro)
    video_only = []
    for g, p in zip(games, raw):
        v = work/(g['game_id']+'-silent.mp4')
        run(['ffmpeg', '-v', 'error', '-y', '-i', str(p), '-map', '0:v:0',
             '-c:v', 'copy', '-video_track_timescale', '60000', '-an', str(v)])
        video_only.append(v)
    sequence = [intro, *video_only, outro]
    listing = work/'concat.txt'
    listing.write_text(''.join("file '"+str(p.resolve()).replace("'", "'\\''")+"'\n" for p in sequence))
    silent = work/'long-silent.mp4'
    run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(listing),
         '-map', '0:v:0', '-c:v', 'copy', '-an', str(silent)])
    premix, master = work/'long-premix.wav', work/'long-master.wav'
    with sf.SoundFile(premix, 'w', samplerate=SR, channels=2, subtype='FLOAT') as f:
        f.write(fit(intro_a, duration(intro)))
        for p in raw:
            f.write(fit(edges(audio(p))*.65, duration(p)))
        f.write(fit(outro_a, duration(outro)))
    gain = normalize(premix, master)
    long_out = out/'sf2-ai-fight.mp4'
    mux(silent, master, long_out)
    expected_frames = sum(int(next(s for s in probe(p)['streams'] if s['codec_type']=='video')['nb_frames'])
                          for p in sequence)
    outputs = [{'file': str(long_out), 'premix': str(premix), 'fixed_gain_db': gain,
                'width': 1920, 'height': 1080, 'frames': expected_frames}]
    short_voice = voice('voice/s01_short.mp3')
    for g, p in zip(games, raw):
        n = min(35., duration(p))
        start = max(0., duration(p)-n)
        tag = g['game_id']
        headline = work/(tag+'-headline.txt')
        headline.write_text('STREET FIGHTER II TURBO\nCLAUDE vs CHATGPT')
        caption = work/(tag+'-caption.txt')
        caption.write_text(g['label']+'\n'+g['p1'].upper()+' = RYU\n'+g['p2'].upper()+' = KEN\n'+g['outcome'])
        vf = ("[0:v]split=2[bg][game];[bg]scale=1080:1920:force_original_aspect_ratio=increase,"
              "crop=1080:1920,gblur=sigma=35,eq=brightness=-0.25[back];"
              "[game]crop=992:822:464:88,scale=1080:896:flags=neighbor[front];"
              "[back][front]overlay=0:500,"
              "drawbox=x=0:y=0:w=iw:h=500:color=black@0.55:t=fill,"
              "drawbox=x=0:y=1396:w=iw:h=524:color=black@0.55:t=fill,"
              f"drawtext=fontfile='{FONT}':textfile='{headline}':fontsize=58:fontcolor=white:"
              "line_spacing=28:x=(w-text_w)/2:y=180,"
              f"drawtext=fontfile='{FONT}':textfile='{caption}':fontsize=48:fontcolor=white:"
              'line_spacing=24:x=(w-text_w)/2:y=1470[v]')
        sv = work/(tag+'-vertical.mp4')
        run(['ffmpeg', '-v', 'error', '-y', '-ss', str(start), '-i', str(p), '-t', str(n),
             '-filter_complex', vf, '-map', '[v]', '-an', '-c:v', 'libx264', '-crf', '19',
             '-pix_fmt', 'yuv420p', '-video_track_timescale', '60000', str(sv)])
        bed = fit(edges(audio(p)[round(start*SR):round((start+n)*SR)])*.5, duration(sv))
        duck = np.ones(len(bed), dtype=np.float32)
        duck[:min(len(bed), len(short_voice))] = .3
        end = min(len(bed), len(short_voice))
        release = min(SR//4, len(bed)-end)
        duck[end:end+release] = np.linspace(.3, 1, release)
        bed *= duck[:, None]
        count = min(len(bed), len(short_voice))
        bed[:count] += short_voice[:count]
        # Full final fade, then an exact silent edge for the encoded deliverable.
        fade = min(len(bed), round(1.5*SR))
        ramp = np.concatenate([np.linspace(1, 0, max(0, fade-480)), np.zeros(min(480, fade))])
        bed[-fade:] *= ramp[:, None]
        bed[-480:] = 0
        sp, sm = work/(tag+'-premix.wav'), work/(tag+'-master.wav')
        sf.write(sp, bed, SR, subtype='FLOAT')
        sg = normalize(sp, sm)
        target = out/(tag+'-short.mp4')
        mux(sv, sm, target)
        count = int(next(s for s in probe(sv)['streams'] if s['codec_type']=='video')['nb_frames'])
        outputs.append({'file': str(target), 'premix': str(sp), 'fixed_gain_db': sg,
                        'width': 1080, 'height': 1920, 'frames': count})
    Path('output/production-results.json').write_text(json.dumps(outputs, indent=2)+'\n')


if __name__ == '__main__':
    main()
