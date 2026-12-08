# Highlight-Studio

Build football player highlight reels from match clips with one project file:
title and stats slides, section cards, clip tags, a tracked player spotlight,
scene cutting for long videos and an optional music bed.

```
hstudio scenes   full_match.mp4            # cut into scenes + contact sheet + editable clip list
hstudio stats    --player pl_... --season sn_...   # season numbers from TheStatsAPI -> stats.json
hstudio spotlight clip.mp4 --end 8 --t 2.1 --x 0.55 --y 0.6 --name "Player" --number 9
hstudio build    project.yaml --web        # render the whole reel (+ a ~50 MB web copy)
```

## What it does

| Feature | How |
| --- | --- |
| Edit engine | YAML timeline → one encoded segment per item → joined without re-encoding → music mixed in. Segments are cached, so changing one item re-renders only that item. |
| Player spotlight | YOLO11 person detection + ByteTrack. You give one seed (time + where the player stands); the tool follows that player, re-attaches after occlusions and fades out instead of jumping to someone else. Dimmed surroundings, glow ring at the feet, number and name label, optional freeze frame. |
| Scene cut | PySceneDetect splits a long video; you get `*.clips.yaml` (set `keep: false`, edit times, add tags or a spotlight) and a contact sheet JPG to review. |
| Player slides | Title, stats tiles, "what he brings" text, section cards. Stats can be typed or filled from TheStatsAPI. |

## Install

Requires Python 3.10+ and FFmpeg on your PATH.

**Windows (PowerShell)**
```powershell
winget install Gyan.FFmpeg
git clone https://github.com/Gunnerista/Highlight-Studio.git
cd Highlight-Studio
py -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -e ".[all]"
hstudio fonts
```

**macOS / Linux**
```bash
brew install ffmpeg            # or: sudo apt install ffmpeg
git clone https://github.com/Gunnerista/Highlight-Studio.git && cd Highlight-Studio
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[all]"
hstudio fonts
```

`[all]` adds the spotlight (`[track]`) and scene cut (`[scenes]`). The base install only needs
NumPy, Pillow, PyYAML and requests. Fonts (Inter, Rajdhani; SIL Open Font License) are downloaded
once from the official google/fonts repository into `~/.cache/highlight-studio`.

## Quick start

1. Copy `examples/project.example.yaml` next to your clips and edit names, times and tags.
2. For a long match video run `hstudio scenes match.mp4`, open the contact sheet, keep the
   scenes you want in `match.clips.yaml`, then add `- clips: match.clips.yaml` to the timeline.
3. To light up a player in a clip, pause the clip where the player is clearly visible and note
   the time and position (x, y as fractions of the frame, e.g. centre = 0.5, 0.5):
   ```yaml
   - clip: media/match1.mp4
     start: 63.0
     end: 71.0
     tag: "vs Example United · Goal"
     spotlight: {t: 64.2, x: 0.58, y: 0.50, freeze: 0.8}
   ```
4. `hstudio build project.yaml --web`

Tracking runs on CPU at roughly 3 to 4 frames per second at 1080p (faster with a GPU), so
an 8 second clip takes a couple of minutes. Wide broadcast shots track best; across a camera
cut the spotlight fades out by design.

## Stats from TheStatsAPI (optional)

```bash
cp .env.example .env        # put your key in .env; git ignores it
hstudio stats --env-file .env --search "Player Name"
hstudio stats --env-file .env --player pl_123 --season sn_456 --competition comp_789 -o stats.json
```
Then use `- slide: stats` with `from_stats: stats.json` in the timeline. The key is read from the
`THESTATSAPI_KEY` environment variable only and is never printed or saved.

## Security

See [SECURITY.md](SECURITY.md). In short: no shell commands are built from strings, YAML is
loaded with `safe_load`, API keys stay in your environment, and media / `.env` / model weights
are git-ignored so footage and secrets are not committed by accident.

## Licence

AGPL-3.0-or-later, because the spotlight uses Ultralytics YOLO (AGPL-3.0). Using the tool
internally to make videos places no obligation on the videos you produce. Fonts keep their
own SIL OFL licence. You are responsible for having the rights to any footage and music you edit.

---

### 한국어 요약

경기 영상으로 선수 하이라이트를 만드는 도구입니다. `project.yaml` 하나에 타이틀·스탯 슬라이드,
섹션 카드, 클립 태그, 선수 스포트라이트(자동 추적), 음악을 적고 `hstudio build`로 렌더링합니다.
긴 경기 영상은 `hstudio scenes`로 장면을 자르고 콘택트 시트를 보며 고릅니다. 스포트라이트는
선수가 잘 보이는 시점의 시간과 위치(x, y를 화면 비율로) 하나만 주면 따라갑니다.
API 키는 `.env`(깃 제외)나 환경변수로만 넣고, 영상·음악·키는 저장소에 올라가지 않습니다.
