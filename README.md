<p align="center">
  <img src="./docs/images/cover.png" alt="搜狗糖猫 TR205 词典笔重生计划" width="100%" />
</p>

<h1 align="center">词典笔重生计划</h1>

<p align="center">
  <b>sogou-wand · pen-hub</b> —— 把一支停服的搜狗糖猫词典笔 S10（TR205），变成四年级孩子的 AI 词典笔。
</p>

<p align="center">
<a href="#功能一览">功能一览</a> ·
<a href="#鎏金首页">首页</a> ·
<a href="#硬件与按键">硬件</a> ·
<a href="#系统架构">架构</a> ·
<a href="#家长后台">家长后台</a> ·
<a href="#快速开始">快速开始</a> ·
<a href="#开发与验证">开发与验证</a>
</p>

---

**一句话**：原厂 App 的文件一个字节都不改，只靠一颗预加载钩子 `libqthook.so` 把首页换成午夜蓝底上的鎏金六页；停服的「问百科」「对话翻译」由家里的 Mac（203）接管，再加上 AI 聊天、识图朗读、语音速记、录音、生词听写、我的音乐、音色选择、四款音乐玩具和七个靠按键和耳朵的游戏，配一个给家长用的六页后台。

> **状态：可运行的软件。**
> 家庭服务器、复活网关、家长后台和笔端统一系统都已实测，证据带时间戳记在 [`docs/verification.md`](docs/verification.md) 与 `docs/evidence/`。
> 但 R1–R10 的人工逐项验收（真笔扫词录像、20 条问答记录、后台截图等）**还没有全部做完**——具体状态见 [`docs/verification.md`](docs/verification.md) 的 R 表，不要把它当作已完成品。
> 详细的开发 / 运维手册见 [`docs/reference.md`](docs/reference.md)。

---

## 三十秒看懂这个项目

| 你是谁 | 看到什么 |
| --- | --- |
| **孩子** | 开机就是鎏金首页。点「查词典」进原厂扫字，扫英文出释义并自动发音；按住音量键说话，AI 聊天回答并读出来；笔尖贴着一行字拍一下，识图朗读读给你听；还可以语音速记、录音、玩调音器和电台。 |
| **家长** | 浏览器打开家里的服务器（203），输入口令，看到孩子的生词本、历史记录、语音速记，能导出 CSV / Excel；看笔和 AI 是否在线。 |
| **维护者** | 一支笔（RK3326 / 1 GB / 8 GB / 1.92 英寸触屏 / Wi-Fi / 摄像头 / 单麦克风）、一台永不睡眠的家用 Mac（203）、几把云端 key。笔和服务器全部走家里 Wi-Fi 或 HTTPS，**不依赖 USB adb 传文件**（这支笔的 adb 一次传超过约 50 KB 就会卡死）。 |

---

## 功能一览

| 模块 | 孩子 / 家长看到什么 | 背后是什么 |
| --- | --- | --- |
| 查词典 | 原厂扫字界面：扫英文单词出释义并自动发音，扫中文句子出英文翻译 | 原厂 App，分毫未改，进入后仍在同一个页面栈里 |
| 生词本 / 历史记录 | 笔上跟原厂一样查看；家长后台能搜索、翻页、导出 CSV / Excel | 笔上的 SQLite 历史表每分钟同步到 hub，落入 `data/lookups.jsonl` |
| 问百科 / AI 聊天 | 按住音量键说话，屏幕显示文字并用女声读出来；四条现成问题任何网络都能问 | 在家：hub → Hermes，超时 12 秒切 GLM 兜底；出门：火山 Agent Plan 识别 + GLM 回答 + WSA 联网搜索 |
| 对话翻译 | 音量减说中文、音量加说外语；轻点音量键切换目标语言（英语 / 日语 / 法语） | 在家走 hub 的翻译接口；出门在外听中英文并交给 GLM 翻译 |
| 识图朗读 | 音量键或按钮拍照，约 3 秒读出笔尖下的一行中英文 | 在家：笔传 NV12 帧给 hub，用 macOS Vision 离线识别；出门：相机 JPEG 交给 GLM-4.6V |
| 语音速记 | 按住音量键说一句，松开就记下；「传到手机」出二维码给手机下载 | 笔上存 MP3；在家 hub 转文字；离线速记下次打开页面补传 |
| 生词听写 | 「记录与设置」页、生词本旁边：选生词本（当天 / 三天 / 七天 / 随机 50 / 随机 100）或家长导入的词书，笔按间隔读，孩子在纸上写英文、听完逐个标对错，错词单独再听 | 笔端 `dict_once.sh`；后台导入词书（自动补中文释义、核对页）、听写记录与导出 |
| 录音 | 首页第三张卡；点一下开始、再点一下结束；USB / 同一 Wi-Fi 手机取回 | 笔上 MP3（16 kHz 单声道 32 kbps）+ 轻量 `sharehttpd`，或电脑上的分块拉取桥 |
| 音色 | 原厂「设置」页多一格「音色」：十种声音、四格一页三页翻；点一下试听并选中 | 火山 2.0 声音清单 `voices.json`，选中结果存 `/userdata/vibewand/voice.json` |
| 音乐 | 鎏金首页第四页：调音器、音乐工具箱 OCTAVE、变声魔法、城市电台 | 笔端自研 C 引擎 `pentools`（43.5 KB，零依赖），四个玩法均为原创实现 |
| 游戏 | 首页第五、六页：节奏闯关、节奏大师、跳舞的线、听算口算；单词卡、古诗接句、成语接龙 | 全靠音量键和耳朵，屏幕只画几个大色块。节奏引擎 `pengame`（22.7 KB）自己读按键的电压；设计和事实在 `docs/research/plays/games.md`。**还没上笔，等上手测试** |
| 家长后台 | 生词本 / 历史记录 / 速记 / 词书 / 听写 / 状态 六页，口令登录 | hub 的 HTTP 口，标准库绘制，无前端构建 |

---

## 鎏金首页

<p align="center">
  <img src="./docs/images/home-pages.png" alt="鎏金首页四页：常用、说与听、记录与设置、音乐" width="100%" />
</p>

六个页面：首页是三张常用大卡片（查词典、AI 聊天、录音），其余按用途归类，每页四张（背一背是三张）。卡片上只有一枚金色徽章和名字，点哪张进哪个功能；**手指沿卡片拖动**或点底部翻页点即可翻页，页头左侧是页名，右侧是时间、Wi-Fi 和电量。（上面的拼图还是四页时的样子；游戏的两页见 `docs/evidence/2026-12-17T2210-home-games.png` 和 `…T2212-home-recite.png`，笔自己的 Qt 画的。）

**侧键直达**（2026-12-19）：在首页**按住音量加约 3 秒**直接进「语音速记」，**按住音量减约 5 秒**直接进「录音」（当晚由 10 秒改短）。按住的期间首页自己翻到那张卡、卡片点亮，卡片底部一条金线越长越满，满了一格就进；中途松手就什么也不发生。轻点侧键仍然是原厂的调音量，没被占走。

| 页面 | 卡片 |
| --- | --- |
| **常用** | 查词典 · AI 聊天 · 录音 |
| **说与听** | 对话翻译 · 语音速记 · 识图朗读 · 我的音乐 |
| **记录与设置** | 生词本 · 听写 · 历史记录 · 设置（里面藏着「音色」） |
| **音乐** | 调音器 · 音乐工具箱 · 变声魔法 · 城市电台 |
| **游戏** | 节奏闯关 · 节奏大师 · 跳舞的线 · 听算口算 |
| **背一背** | 单词卡 · 古诗接句 · 成语接龙 |

- **一个系统，不再切模式**：原厂 App `/oem/bin/dicpen` 启动时预加载 `pen-unified/libqthook.so`，钩子把它唯一一次 `QQmlApplicationEngine::load()` 换成 `CastleRoot.qml`。原厂的查词典、生词本、历史记录、设置在同一个页面栈里打开，返回就回到鎏金首页；不改原厂文件，去掉预加载即恢复原厂。
- **开机旋律**：首页第一次立起来时，用笔的喇叭播一遍合成的海德薇主题开头（`pen-ui/assets/boot-chime.mp3`）；打开任何功能会打断它；音量为 0 时听不到。
- **给孩子的尺寸**：首页字号不小于 16 px、功能页不小于 14 px，可点目标不小于 44 px；每页都看得出「还有下一页」。

---

## 功能页面与细节

<p align="center">
  <img src="./docs/images/function-pages.png" alt="笔上功能页面：AI 聊天、对话翻译、识图朗读、语音速记、音色" width="100%" />
</p>

<p align="center">
  <img src="./docs/images/scene-scan.jpg" alt="孩子用笔扫书页" width="49%" />
  <img src="./docs/images/scene-voice.jpg" alt="孩子对笔说话" width="49%" />
</p>

### 说与听

- **AI 聊天 / 问百科**
  - 按住音量键说话，松开即问；屏幕显示「思考中」→ 答案，女声读出。
  - 一轮对话总预算 **28 秒**（`turn_budget_s`），Hermes **12 秒**不来就切 GLM 兜底；回复先清 Markdown / emoji，超长按句末截断，**最多 200 字**。
  - hub 负责保存多轮上下文（Hermes 的接口本身无状态）；提示词明确告诉模型：**不要控制家里的任何设备**。
  - 四条现成问题常驻页面，任何网络下都能问。
  - **出门在外**：笔上的 `arkasr.so` 用火山 Agent Plan 识别（约 1.2 秒），GLM 回答（需要时调腾讯元宝 WSA 搜索），计划内的语音合成整段请求、边到边播；计划不可达时退回笔自己的离线女声。
- **对话翻译**（我们自己的页面）
  - 音量减说中文 → 出外语并朗读；音量加说外语 → 出中文并朗读；轻点音量键切换目标语言：英语、日语、法语。
  - 在家走 hub 的 `translate` / `voice-translate`，由复活网关同款解释器处理；出门在外只识别中英文，再由 GLM 翻译。
  - 大脑失败时说一句该语言的兜底句，页面不卡死。
- **识图朗读**
  - 按音量键或页面按钮：开灯，等相机曝光稳定（前 11 帧偏暗，取第 21 帧），画面留在 `/tmp/vibewand-capture-once/last.jpg`；在家里由 203 的 macOS Vision 识别，出门用 GLM 视觉。
  - 失败按原因提示：`camera_failed`（没画面）、`too_dark`（灯没照亮）、`empty`（没看到字，笔尖贴住字再拍一次）、`hub_down`、`offline`。
  - 读到的内容展示在「我读到的是」下方，可「再拍一张」或「再读一遍」。
- **语音速记**
  - 按住音量键（或页面按钮）说话，松开就记下，笔上保存 MP3；「传到手机」打开同一个局域网下载页；在家由 hub 转写，没网的速记在下次打开页面时自动补传。
- **音色**
  - 只在原厂「设置」页出现一格「音色」（在「声音」上方），进去是十种声音：儿童绘本、少儿故事、Tina老师、温柔女声……四格一页，像首页一样拖动翻页，共三页。
  - 点一下立即用该声音试听并选中；之后所有中文回答、朗读和翻译都换用它。名称全是描述性的，不用「某某妈妈 / 某某姐姐」。

### 生词听写

- **入口**：「记录与设置」页，生词本旁边。先选来源（生词本 / 错词 / 词书），再选范围：当天、三天、七天、随机 50、随机 100。
- **怎么听**：贴近课堂的节奏——听英文或听中文，间隔 10 / 15 / 20 秒可设；孩子在纸上写英文，听完逐个点「对了 / 错了」，最后看到成绩。标错的词进错词，可以单独再听一遍；没听完的一轮留着，下次接着听。
- **词书**：家长在后台粘贴一份词表（一行一个英文单词，可带中文），起个名字，后台自动补中文释义，在核对页上改好再保存。一本最多 200 个词。
- **离线**：不连家里服务器也能用上次同步的内容听完一轮，回家后一分钟内成绩进后台。
- 软件测试、笔端助手的对接测试和内存预检已过；真笔上的出声、屏幕常亮和手指点按还没有人工验收。

### 录音与文件取回

- 首页第三张卡。**点一下开始，再点一下结束**，离开页面不会中断录音。MP3 是 16 kHz 单声道 32 kbps（约 4 KB/秒），存放在笔上的 `/mnt/sdcard/vibewand/recordings/`（笔上 2.9 GB 的大分区；2026-12-17 从只有 504 MB 的 `/userdata` 挪过来，旧路径留了一个软链），`index.tsv` 一行一条。
- **USB 取回**：在连接笔的电脑上跑 `uv run python -m pen_hub.recorder_usb`，打开 `http://127.0.0.1:8792/`。因为 USB 的 adb 一次传超过约 50 KB 会把 adbd 卡死，桥按 32 KB 一块、一次 `dd` 一次 pull 地拉取（实测 614–632 KB/s）。
- **手机取回**：笔上点「传到手机」显示二维码和 `192.168.179.137/482913/` 这样的地址；同一 Wi-Fi 下的手机浏览器可播放、下载、删除。背后是 16 KB 的静态 aarch64 程序 `sharehttpd`，只认那个八位 token，安静 15 分钟自动退出。
- **手机取回（没有共同的 Wi-Fi 时）**：笔自己开热点。笔没连 Wi-Fi 时点「传到手机」，笔变成一个 WPA2 网络（名字按笔的地址取，如 `TR205-6031`；密码存在笔上的 `/userdata/vibewand/hotspot.key`，连过一次的手机下次会自己连上），地址从 `10.201.126.1` 发放，页面上显示名字、密码和地址。手机连上后用浏览器打开那个地址，播放、下载、删除与上面一样。点「关闭热点」，或安静 15 分钟后，笔回到原来的 Wi-Fi。除了那把钥匙都在内存里，开不成会原样退回。这台笔的驱动能跑 AP 模式，一台 Mac 连上热点打开页面取走过录音（2026-12-16，`docs/research/hotspot.md` §4）。
- **只有一个麦克风**：录音进行时 AI 聊天和语音速记听不到，那两个页面也不会再把录音掐断。
- 转写、摘要这类「AI」功能**还没做**（需求 RA1–RA4 只要求录制与取回）。

### 音乐：四款原创小玩具

来自 FoloToy "AI Passport" 社区的四个玩法，用原创名字与美术为这支笔重写：

| 名字 | 是什么 |
| --- | --- |
| 调音器 | 实时测音高（YIN + 相位细化，E2 到 E6 误差三音分内），50 帧/秒写入状态文件给页面轮询 |
| 城市电台 | 国内与北京电台；笔上的 GStreamer 1.14 解不了无 PCR 的 TS 流，自研 `ts` 先转成裸 AAC 帧再播；中国之声 1.9 秒起播、动感101 2.0 秒 |
| 变声魔法 | 录音回放时套 13 种变声 |
| 音乐工具箱 OCTAVE | 十一合一离线工具箱：调音、长音、音阶、和弦、指法、节拍、敲击、音域、频谱、练耳、持续音 |

它们的引擎是 `pen-unified/pentools/`：一个自带算术、系统调用和入口点的 aarch64 程序（43.5 KB），像 Unix 过滤器一样被 shell 串进管道。

### 游戏：靠按键和耳朵

用户 2026-12-17 定的规矩：游戏用音量键和耳朵玩，屏幕只有几个大色块或一行大字。七个玩法同样来自 AI Passport 的玩法库，机制重写、曲子和图都是原创或公共领域的。菜单里音量加是下一项、音量减是上一项、按住任一键开始；一局里按下去的一刻就算。

| 名字 | 怎么玩 |
| --- | --- |
| 节奏大师 | 两条轨：音量减一条、音量加一条，音符按旋律高低分轨。音符落到线上就按键，完美 / 良好 / 错过，连击加倍率。二十九首曲子，每首稀、中、密三档 |
| 节奏闯关 | 先听一段示范，再用两个键按回去：切开、补第三拍、高低对唱、混合四种玩法各四关，一首歌五个难度；提示分只听、亮灯、全图 |
| 跳舞的线 | 一条线跟着音乐跑，拐点处按任一键；转弯前有叮，落点有咚；整拍没按才撞 |
| 听算口算 | 笔念题，孩子按住音量减说答案，笔判对错，错题再练。四档，各十道，没有倒计时 |
| 单词卡 | 笔念一本词书里的单词，孩子想意思；音量加是会了，音量减是没记住，没记住的同一轮再来 |
| 古诗接句 | 笔读诗名和作者，孩子按住音量减接第一句；九十首，从一上到四下和必背七十五首 |
| 成语接龙 | 笔给一个成语，孩子接一个以同一个音开头的；十秒没答笔给一个。三个架子共 1,339 条 |

- **引擎 `pengame`**（`pen-unified/pengame/`，22.7 KB，和 `pentools` 一样是裸机 aarch64 程序）：放谱子、判按键、每 33 毫秒写一次状态给页面。它**自己读按键的电压**，不走系统的按键事件：这支笔的音量键是每 100 毫秒才查一次电压的轮询键，系统报出来的按键有 0 到 100 毫秒的误差，节奏游戏判不了。一局里它还独占按键设备，原厂程序收不到按键，音量不会被拨动。
- **数据**：`scripts/bake_scores.py` 从旋律烘出 138 份谱子（二十九首标了出处，十首由种子生成器写的原创）；`scripts/bake_poems.py` 把古诗、成语和拼音烘成三份表，每首都对着公开语料核过。
- **状态**：引擎在笔的内存里跑过（快进判定、实时读电压），语音助手和七个页面的菜单被笔自己的 Qt 画过。**整个批 `games-1` 还没有上笔，也没有人用手玩过**；声音到耳朵的延迟、真手指按键、语音识别的准确率都还要量，清单在 `docs/handoffs/games-test-2026-12-18.md`。

---

## 硬件与按键

<p align="center">
  <img src="./docs/images/hardware-keys.png" alt="TR205 硬件与按键图解" width="100%" />
</p>

| 项 | 参数 |
| --- | --- |
| 型号 | 搜狗糖猫词典笔 S10（TR205），原系统 TMOS 1.5.1 |
| SoC / 内存 / 存储 | Rockchip RK3326（4×Cortex-A35，408–1296 MHz）/ 1 GB LPDDR3 / 8 GB eMMC |
| 屏幕 | 1.92 英寸 170×320（约 23×43 mm，189 PPI），触控 Hynitron cst3xx |
| 摄像头 | OmniVision OV7251，640×480，通过 MIPI 进 rkisp1，带一颗 PWM 补光灯 |
| 音频 | RK817 codec + AW87519 PA，一个麦克风；声音经过回环卡与 `eq_drc_process` |
| 无线 | Broadcom BCM43430 系列，2.4 GHz 802.11 b/g/n，蓝牙 BR/EDR |
| 电池 / USB | 1049 mAh，单节；USB 2.0 只跑 adb + MTP |
| 按键 | 笔尖微动开关（`camera-key` GPIO）、音量 + / 音量 −（adc-keys）、电源键（RK817） |

**我们的页面上的按键约定**（实测：按住 0.48 秒进入长按态；短按在松手时触发）：

| 操作 | 作用 |
| --- | --- |
| 轻点卡片 | 打开该功能；返回键回到鎏金首页 |
| 沿卡片拖动 / 点底部翻页点 | 翻页 |
| 按住音量 + 或音量 − | 说话（松手即问 / 即记，随页面而定） |
| 轻点音量 − / 音量 + | 上一条 / 下一条；对话翻译里切换目标语言 |
| 按下笔尖 | 原厂扫字；鎏金首页上仍会打开查词典，和原厂首页一致 |

音量键在原厂 App 里同时会改变音量：页面在消抖后立刻把原厂音量放回去，并隐藏原厂音量滑块。笔的设备节点里还能看到 `KEY_ESC`、`KEY_NEXT`、`KEY_PREVIOUS`，但写事件给它们既没有被原厂 App 记录也没有送到页面，因此**真正的「返回键」是哪颗、是否存在，目前仍是开放问题**。

---

## 系统架构

<p align="center">
  <img src="./docs/images/architecture.png" alt="系统架构：笔端、家里服务器 203、云端" width="100%" />
</p>

### 三块拼图

1. **笔端（TR205）**
   - 原厂 App `/oem/bin/dicpen` + 预加载钩子 `libqthook.so`
   - 钩子把首页换成 `CastleRoot.qml`，同时在本机 `127.0.0.1:18791` 提供 `POST /<verb>`，把动作交给 `pen_cmd.sh <verb>`，请求体先落文件再执行，不把孩子的语音 / 文字拼进 shell。
   - 自研页面：`TranslatePage`、`CapturePage`、`ChatPage`、`MemoPage`、`RecorderPage`、`VoicesPage` 与音乐各页；配套 helper：`capture_once.sh`、`ask_once.sh`、`voice_once.sh`、`speak_once.sh` 等。
   - 出门在外：`arkasr.so`（火山的 WebSocket 识别客户端）和 `cloud.env` 里的三把 key。

2. **家里服务器（Mac 203）**
   - **pen-hub**：`python -m pen_hub`。笔通过 UDP 8767 发现（家庭路由器上发现常超时，所以笔上的 `config.json` 用 `host_ips` 直连 203）、TCP 8766 接入、HTTP 8788（203 上部署用 8790）。识别用本机 CPU 跑 SenseVoiceSmall int8，大脑 Hermes 优先，超时或失败切 Anthropic-Messages 格式的 GLM 兜底，识图用 macOS 自带的 Vision（离线，约 0.25 秒）。
   - **家长后台**：挂在同一个 HTTP 口上的七个页面（见下一节）。
   - **搜狗复活网关**：`python -m pen_hub.revival`，监听 80 / 443 / 8780 / 8783，接管笔上原厂 App 请求的 `tr.teemo.cn`、`test01.iot.sogou.com`、`api.zhiyin.sogou.com`（笔的 `/etc/hosts` 指向 203，并信任同一套根证书）。上游 `sogou-revival` 逐字节 vendored 在 `vendor/sogou-revival/`，我们的修改全在 `src/pen_hub/revival.py` 里通过导入时重绑定完成。
   - **launchd 托管**：重启服务后自动恢复，开发 Mac 上不需要再跑任何东西。

3. **云端（出门在外）**
   - 火山 Agent Plan：语音识别与语音合成（**只用于语音**，它的文本模型不允许走 API 调用，所以出门在外的大脑仍是 GLM）。
   - 智谱 GLM：`glm-4.5-air` 文本、`glm-4.6v` 视觉；key 有每周额度，用尽会返回 `429 code 1310`，届时出门在外「听得懂但暂时没有答案」。
   - 腾讯元宝 WSA SearchPro：给 GLM 当联网搜索工具，只在模型要求时调用。

### 数据与接口

| 数据 / 接口 | 说明 |
| --- | --- |
| `GET /healthz` | `{"hermes":"ok"}` 或 `{"hermes":"down"}`；Hermes 挂了速记仍可用 |
| `GET /api/status` · `GET /api/memos` · `POST /api/memos` | 笔在线状态与电量；语音速记（支持 `Idempotency-Key`） |
| `POST /api/lookups` · `POST /api/pen/lookups` | 生词 / 历史同步；笔的专用口永不拒绝整批（坏行计入 `skipped`） |
| `POST /api/pen/transcribe` · `/ask` · `/voice-ask` · `/translate` · `/voice-translate` · `/voice-memo` | 笔端页面用的识别、问答、翻译与速记接口 |
| `POST /api/pen/read-photo` | 一张 640×480 NV12 帧（460,800 字节）→ `{"ok":true,"text":"..."}`，其他尺寸 422 |
| `GET /api/pen/capture/wait` · `POST /api/pen/capture/<id>` | 识图长轮询与提交帧 |
| `GET /api/words` · `/api/history` · 导出 | 生词本、历史；`export.csv` / `export.xlsx`（`/api/history/`、`/api/memos/` 同构路径） |
| `GET /api/pen/wordbooks` · `POST /api/pen/dictation/results` · `GET /api/dictation` | 听写：笔取词书、回传每轮的对错标记（永不拒绝整批，坏行计入 `rejected`）；后台看听写记录，`/api/dictation/` 与 `/api/wordbooks/` 下同样有 `export.csv` / `export.xlsx` |
| 存储 | `data/memos.jsonl`、`data/lookups.jsonl`、`data/wordbooks.jsonl`、`data/dictation.jsonl`；字段与分页约定见 [`docs/reference.md`](docs/reference.md) |
| 认证 | `PEN_HUB_API_TOKEN` 保护 `/api/*`；家长后台用口令哈希 + 会话 cookie（12 小时无请求过期）；同一地址一分钟错 10 次锁一分钟 |

---

## 家长后台

<p align="center">
  <img src="./docs/images/scene-dashboard.jpg" alt="家长在电脑上查看后台" width="60%" />
</p>

七个页面，浏览器打开 `http://<服务器>:<端口>/` 输入口令即可：

| 页面 | 看什么 | 能做什么 |
| --- | --- | --- |
| **生词本** `/words` | 扫过的每个单词，释义、最近查词时间、次数 | 搜索、翻页、导出 CSV / Excel |
| **词书** `/wordbooks` | 导入的词书：名字、词数、更新时间 | 粘贴词表新建，在核对页上改释义、让 GLM 补释义，再保存；导出 CSV / Excel；删除（点两下） |
| **听写** `/dictation` | 按来源（生词本、错词、每本词书）的轮数和对错，错得最多的词，最近的听写 | 导出 CSV / Excel |
| **历史记录** `/history` | 每一次查词 / 翻译，按时间倒序 | 搜索、导出 CSV / Excel |
| **速记** `/memos` | 每条语音速记及时间 | 导出 CSV / Excel |
| **状态** `/status` | 笔是否连接与电量、Hermes 是否应答、复活网关是否运行 | 重新检查 |

**设置口令**（口令永远不进仓库或聊天）：

```sh
# 1. 在服务器终端生成哈希（不回显、不进 shell 历史）
uv run python -m pen_hub.owner_hash
# 2. 把输出的整行加单引号写进环境变量 / env 文件
PEN_HUB_OWNER_PASSWORD_HASH='scrypt$65536$8$1$<hex salt>$<hex hash>'
```

哈希为空时后台整体关闭（所有页面只回一行「未配置口令」）。口令校验用 scrypt，错误口令和正确口令耗时相同；登录 cookie `pen_hub_owner` 32 字节随机数，`HttpOnly`、`SameSite=Strict`。导出的是整个搜索结果而不是当前一页。

---

## 快速开始

> 前提：一支已刷好 [vibe-coding-wand](https://github.com/DocWorkBox/vibe-coding-wand) 固件的 TR205；一台 Mac 作为服务器（Python 3.11、`uv`、`ffmpeg`；识图用 macOS 自带 Vision）；家里的局域网。

```sh
# 0. 安装依赖
uv sync

# 1. 取语音识别模型（约 240 MB，脚本并行分块下载并校验 size 与 sha256）
uv run python scripts/fetch_sensevoice.py models/sensevoice
#    直连慢可加 --proxy http://127.0.0.1:7897

# 2. 启动 hub（在含 models/ 的目录）
uv run python -m pen_hub
#    hub up: tcp=8766 discovery=8767 http=http://127.0.0.1:8788

# 3. 启动复活网关（首次先生成证书集，再复制到服务器）
uv run python -m pen_hub.revival --make-certs
uv run python -m pen_hub.revival
#    [SogouRevival] Listening on HTTP=[8780, 80] HTTPS/WSS=[8783, 443] (host=0.0.0.0)

# 4. 部署到笔之前先看笔上现状，再校验批次并刷入（带备份与一键回滚）
tools/pen_batch.sh check unified-1
tools/pen_batch.sh apply unified-1
#    回滚：tools/pen_batch.sh rollback unified-1

# 5. 自检
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

- **设置**：所有字段可用 `PEN_HUB_<FIELD>` 覆盖（如 `PEN_HUB_HERMES_BASE_URL`、`PEN_HUB_FALLBACK_BASE_URL`、`PEN_HUB_OWNER_PASSWORD_HASH`、`PEN_HUB_HTTP_PORT`），完整列表与默认值见 [`docs/reference.md`](docs/reference.md)。
- **密钥**：Hermes、GLM、WSA、火山 Agent Plan 的 key 只放环境变量 / `.audit/203/*.env`，笔上的钥匙用 `pen-unified/push_cloud_env.sh` 写进 `/userdata/vibewand/cloud.env`（mode 600）；**不进仓库、不进聊天**。
- **只把笔当客户端试试**，不需要真笔：

  ```sh
  uv run python -m sim.fake_hermes --port 8642 --answer "现在是中午十二点。"
  uv run python -m sim.pen_sim --discover --say "现在几点"
  ```

- **Wi-Fi 限制**：USB 的 adb 传大文件会卡死，模型、证书包、批次文件都走 Wi-Fi tftp；UDP 发现在这台路由器上会超时，需要把 203 写进笔的 `/userdata/vibewand/config.json` 的 `host_ips`。

---

## 目录结构

| 路径 | 是什么 |
| --- | --- |
| `src/pen_hub/` | 服务端：配置、WAV 闸门、SenseVoice 适配、Hermes / GLM 脑、记录与导出、家长后台页面、识图、识图长轮询、`revival` 网关绑定、录音 USB 桥 |
| `src/pen_hub/contracts/wand.py` | 与笔固件的通信契约，每个形状都标注了上游源码行号 |
| `pen-unified/` | 笔端统一系统：`qt_load_hook.c`、`arkasr.c`、全部 QML 页面与 helper 脚本、`pentools/` 引擎、`sharehttpd` |
| `pen-ui/` | 首页美术素材、开机旋律及生成脚本 |
| `pen-scripts/` | 笔上运行的脚本：查词同步、拍照 helper、`dicpen` 包装脚本等 |
| `pen-batches/` | 校验过可直接刷笔的批次（`unified-1`、`voices-1/2/3`、`hook-1`、`keys-1` 等） |
| `deploy/` | 203 部署（`run-service.sh` 等）与 launchd 模板 |
| `tools/` | `pen_batch.sh`、`pen_restart.sh`、`pen_home_shot.sh`、`pen_page_shot.sh` 等笔操作工具 |
| `sim/` | 模拟笔、假 Hermes、假 Anthropic、假识别：永远不被 hub 导入 |
| `tests/` | `contracts/` 契约、`sim/` 测试台、`e2e/` 一条需求一条测试、真模型识别测试 |
| `scripts/` | 模型下载、首页美术与开机旋律生成脚本 |
| `vendor/` | 逐字节保留的上游 `sogou-revival`（`UPSTREAM.md` 记哈希，永不编辑） |
| `docs/` | `brief.md` 需求与上线判据、`research/` 一手调研、`verification.md` 实测证据、`images/` README 插图、`reference.md` 运维手册 |
| `models/` | SenseVoice 模型目录（不入库，按需下载） |

---

## 开发与验证

- **需求即测试**：`docs/brief.md` 的 R1–R10 与 RA1–RA4 每一条都有对应的 `tests/e2e/` 测试；`sim/` 和 `tests/e2e/` 是需求，**不能为了通过而改它们**。
- **契约来自真机**：`src/pen_hub/contracts/wand.py` 的每个形状都抄自 vibe-coding-wand 的对应行号（`f41acac`），上游变了才跟着改。
- **三条硬纪律**：
  1. 往笔上写任何文件前，先看笔上现状（`/userdata/vibewand/unified/` 与最新备份目录），确认没有别的会话在驱动它；每批都留备份并准备好一条命令的回滚。
  2. 大文件走 Wi-Fi，不走 USB adb。
  3. 密钥只进环境变量和受控的 env 文件。
- **证据**：每条「完成」都以真笔或真服务器上的结果为准，带时间记入 [`docs/verification.md`](docs/verification.md)，原始输出 / 截图 / 录像时间点在 `docs/evidence/`。这也是判断 R1–R10 到底做到哪一步的唯一依据。

---

## 已知边界

- **R1–R10 未全部人工验收**：软件链路和单元 / 端到端测试在跑，但「孩子真笔扫 5 个词录像」「20 条问答记录」「识图朗读一整行的时间」等人工证据仍有缺口，见 [`docs/verification.md`](docs/verification.md)。
- **出门在外的依赖**：GLM key 有每周上限，用尽时出门在外能识别、能读答案，但暂时没有新答案；火山计划只提供语音。
- **USB 不能传大文件**：一次超过约 50 KB 会卡死 adbd，必须重插；一切文件与固件更新走 Wi-Fi / HTTPS。
- **UDP 发现不可靠**：家庭路由器上会超时，笔靠 `config.json` 的 `host_ips` 直连 203。
- **只有一个麦克风**：录音时聊天和速记不能听；录音结束不会被打断。
- **「返回键」未定**：笔尖仍能打开查词典；设备里的 `KEY_ESC` / `KEY_NEXT` / `KEY_PREVIOUS` 写事件送不到页面，没有确认的物理返回键。
- **原厂资源仅限自用**：从出厂固件里提取的图标、页面资源归搜狗所有，本项目仅用于自有设备的研究与个人使用。
- **暂停中 / 未上笔的实验**：把笔自己变成热点（`poteto/hotspot` 分支）已写代码但尚未在笔上运行。

---

## 致谢与参考

- [DocWorkBox/vibe-coding-wand](https://github.com/DocWorkBox/vibe-coding-wand)：TR205 双系统固件、协议文档与 HUD 基础；本项目的 `pen-daemon` / 包装脚本沿用其思路与部分脚本。
- [sogou-revival](https://github.com/DocWorkBox/vibe-coding-wand/tree/main/sogou-revival)：对搜狗停服协议的逆向与本地复活网关，本项目逐字节引入并只在导入时重绑定。
- [Hermes](https://hermesagent.com/docs/user-guide/features/api-server)：家庭 agent API，负责主要回答。
- FoloToy "AI Passport" 社区的四款音乐玩法：本项目按原创名字与美术重写实现。
- 火山 Agent Plan、智谱 GLM、腾讯元宝 WSA：出门在外与兜底链路的外部模型。
- 需求、取舍与决定全部记录在 [`docs/brief.md`](docs/brief.md) 与 [`docs/research/`](docs/research/)。
