# 游戏上手测试，2026-12-18，和 owner 一起

_owner 的话（2026-12-17 22:08）：“你先开发，具体的测试数据明天我上班了跟你一起测试”。这份是那天按什么顺序、敲什么命令、每个结果定什么。设计在 `docs/research/plays/games.md`，需求是 `docs/brief.md` 第 12 节的 RG1 到 RG8。_

## 0. 开工前看一眼（5 分钟）

```sh
cd /Users/zhaoliang/guazi/work/sogou-wand/.worktrees/pen-hub-games
git log --oneline -12                 # 三个分支合进来没有，批 games-1 填了没有
adb -s 47834a6b4c257c36 shell 'ls -t /userdata/vibewand/pen-hub-bak | head -3; ls /tmp/pen-batch 2>/dev/null'
adb -s 47834a6b4c257c36 shell 'amixer sget MasterP | grep "Front Left:"; grep -m1 "^Volume=" /userdata/databases/dictpen-Cf.ini'
```

别的会话上过笔（最新的备份不是 `dictation-1`），先问明白再动。音量是 0 的话，第 2 步开始前请 owner 把音量调到 30% 左右。

## 1. 按键：一根真手指（10 分钟）——决定引擎按键的阈值和“系统报键晚多少”

**2026-12-19 15:19 到 15:24 已做，owner 按了 23 下（`docs/evidence/2026-12-19T1525-keywatch.log`）。** “音量加”读 8 到 11，“音量减”读 165 到 195。引擎原来的分界线在 171，正好穿过“音量减”，会把它读成“音量加”：已按设备树的原值改成“离哪个键最近算哪个”（分界 90 / 262 / 458 / 653 / 884，`games.md` §4），引擎重编，这段录音进了引擎的测试。系统报键比电压晚 0 到 99 毫秒。没看到两个键一起按。

```sh
tools/pen_key_watch.sh 90 /tmp/keywatch.log
```

敲下去之后请 owner 把笔身上**每一个**键各按七八下，每下按住半秒：音量减、音量加，还有笔身上别的键（如果有返回、中译外、外译中，它们会落在不同的电压段里）。音量加会把音量调上去，这是正常的。然后：

```sh
scripts/analyze_keywatch.py /tmp/keywatch.log
```

读出来三件事，各定一件事：

| 读到的 | 定什么 |
| --- | --- |
| 每个键按下时的电压读数（`the channel at N`） | `games.md` §4 的分段对不对。偏了就改 `pengame` 的分段并重跑它的测试 |
| `the input layer reported … ms late` | 系统报键比电压晚多少（应在 0 到 100 之间）。这是引擎自己读电压的理由，写进验证记录 |
| 哪些键出现过 | 笔身上到底有几个键。多出来的键可以当确认键 |

顺手：笔尖按一下会不会跳到扫字页（我们的页面没有开 `textScanEnabled`，按理不会）。会跳就在记录里写明，确认键只靠长按。

## 2. 声音到耳朵要多久（10 分钟）——定引擎的 `latency` 默认值

**2026-12-19 15:11 已量：456 毫秒，抖动 2.7 毫秒（`docs/evidence/2026-12-19T1511-soundpipe.txt`）。** 把播放缓冲改成 200、80、40 毫秒都还是 450 上下：这是笔自己的音频链路，不是播放器攒的。默认延迟已从 150 改成 456（引擎、助手、三个页面）；校准页在这个数上修每个人自己的偏差。

这一项从没量过（`OctaveBeatPage.qml` 里的 `pipeMs: 150` 是猜的）。量法：笔放平在桌上，麦克风一边录，引擎放一串 100 BPM 的拍子，对照录音里的拍点和引擎自己的时钟。命令等引擎合进来后写在 `tools/pen_sound_pipe.sh`（还没写）。量出来的毫秒数四舍五入当 `latency` 的默认值；抖动超过 20 毫秒就把判定窗口放宽。

## 3. 内存里预检（5 分钟）——**12:32 已经过了**

```sh
tools/pen_batch.sh plan games-1      # 先看要写什么、备份在哪、怎么回滚
TRANSPORT=usb tools/pen_batch.sh check games-1   # 全在笔的内存里跑
```

12:32 那一次（`docs/evidence/2026-12-18T1232-games-1-check.txt`）：182 个文件到位并校验；首页六页，23 张新图在内存里、其余在笔上；引擎在这支笔上把一首谱子放到了完；口算助手和节奏助手从内存应答。之后改过页面或助手就再跑一次。

## 4. 上笔（5 分钟）——等没人在用笔的时候

```sh
tools/pen_batch.sh apply games-1     # 回滚：tools/pen_batch.sh rollback games-1
tools/pen_restart.sh                 # 首页换了，原厂程序要通过包装脚本重启
```

- 这一批在笔上只换三个旧文件：首页（主干的那份加游戏的两页）、调度器（主干的那份加四行游戏动词；笔上那份带着“我的音乐”的 `lib-*` 行，这一批里也有，只差一行的位置，什么都不会掉）、听写助手（主干的那份加一个只读的 `cards-book`）。其余 179 个都是新文件。备份在笔上的 `pen-hub-bak/games-1` 和 Mac 的 `pen-backups/games-1`。
- 12:00 看的时候笔上有人在上手：11:50 传上去的一首歌正从“我的音乐”放着。**有人在用笔时不写笔、不重启程序**：先看 `ps`（`adb shell sh /tmp/whoplay.sh` 那样的脚本，或 `/proc/*/cmdline` 里有没有 `lib_play`、`arecord`、`aplay`），再问一句。

## 5. 上手：按键优先（每项 5 分钟，录像或记时间点）

| 需求 | 做什么 | 看什么 |
| --- | --- | --- |
| RG8 | 翻到第五页“游戏”、第六页“背一背”（第二页现在是四张，最后一张是“我的音乐”） | 七张卡都在，字没截断 |
| RG4 | 不碰屏幕：音量加减选、长按开始，打完一首 | 全程没用手指点屏幕 |
| RG1 | 节奏大师：打一首稀的、一首密的 | 音符落到线上按键有没有“完美”；结算的评级、最大连击、偏早偏晚 |
| RG5 | 校准：跟着点击按十秒 | 偏早或偏晚多少毫秒；保存后再打一首是不是更准 |
| RG2 | 节奏闯关：切开第一关、对唱第二关 | 听示范再按回去，提示三档各看一次 |
| RG3 | 跳舞的线：一关 | 叮和咚听得出来吗；整拍没按才撞 |
| RG6 | 听算口算：四档各十道 | 笔念题清不清楚；按住音量减说答案认不认得；错题再练 |
| RG7 | 单词卡、古诗接句、成语接龙 | 要家里服务器升级到带语音识别的新版；没升级就只测单词卡 |

每一项的证据：`docs/evidence/2026-12-18T<hhmm>-games-<什么>.png` 或录像的时间点，写进 `docs/verification.md`。

## 6. 收尾

- 结果写进 `docs/verification.md`，需求 RG1 到 RG8 在 `docs/brief.md` §12 的表里改状态。
- 改了阈值、延迟或页面：重跑 `uv run pytest`，重新填 `games-1`，再上一次笔。
- 首页有改动：`home-1`、`unified-1`、`music-1`、`recorder-1`、`launcher-2`、`dictation-1` 都要重填。
