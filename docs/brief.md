# 需求 brief：TR205 词典笔 × Hermes × 家里服务器

写于 2026-12-13。依据：vibe-coding-wand@`f41acac`、pstack 0.15.51、Hermes 官方文档。
背景事实都在 `research/` 下，本文只写结论、判据和选择。

## 0. 一句话

把一支只剩离线查词的停服词典笔，接到家里的常开服务器上：原厂模式复活"问百科"和"对话翻译"，魔棒模式变成按住就说的 Hermes 语音终端，外加速记、朗读和 Home Assistant 控制。大脑统一用 `192.168.50.203` 上的 Hermes。

## 1. 我理解的目标

你已经有笔、有常开的服务器、有 VPS。笔以后就放在家里的 Wi-Fi 下。你不想要一个绑在某个 IDE 上的玩具，而是想要一组放在服务器上、随时能用、能继续加功能的服务。LLM 这一层你不打算直接接各家模型，而是都走 Hermes，这样记忆、技能和 Home Assistant 都在同一个地方管。开发方式上，你想让需求先立清楚，再用 poteto-mode 一个单元一个单元地做。

如果这里理解偏了，先纠正这一节。

## 2. 研究结论：会改变方案的九件事

每条后面是出处。标"实测"的是今天在这台 Mac 上量的。

1. **笔的两种模式互斥。** 原厂词典模式下笔端守护进程不跑，魔棒（HUD）模式下原厂 App 被杀掉。所以"问百科、对话翻译"只在原厂模式可用，"按住说话、速记、朗读"只在魔棒模式可用，靠音量键手势切换。一个功能只能属于其中一边。[wand-protocol §1]
2. **魔棒模式下笔自己会说话。** 主机发 `tts_speak` 加一段文字，笔用本机离线音色合成。一段上限 140 字，只配了中文音色。服务器不需要做 TTS。[wand-protocol §7]
3. **仓库里没有"语音 → LLM → 回答"的现成通路。** 音量− 的"对话"实际是去驱动 Antigravity，`llm_provider` 是没人读的死配置。需求 4 必须新写。[wand-protocol §8]
4. **主机能让笔做的事很少，而且都是现成的。** 能发的只有：屏幕文字（`state`）、说话（`tts_speak`）、带超时的确认弹窗（`approval_request`）、放 WAV、改按键。没有"停止朗读"，也没有"念完了"的回报。朗读一旦开始，只能等它读完。[wand-protocol §4]
5. **可绑的按键槽只有三个，按住音量键才是录音。** 不改笔端固件，就只有两个语音按钮。速记要么复用音量+，要么交给 Hermes 的工具。[wand-protocol §6]
6. **Hermes 每次请求是一趟完整的 agent 运行，工具在服务端执行，接口无状态。** 支持 SSE 流式、`Authorization: Bearer`、`X-Hermes-Session-Id`。默认只绑 `127.0.0.1:8642`，必须有 `API_SERVER_KEY`。所以多轮上下文要我们自己带着，延迟要靠流式一句一句往外说来压。服务与 Hermes 同机部署即可，不必开到局域网。[hermes-and-home-assistant A1–A7]
7. **Home Assistant 不用自己接。** Hermes 有官方插件 `homeassistant`，自带 `ha_call_service` 等四个工具。需求 7 就是"装插件，把语音透传给 Hermes"。[hermes-and-home-assistant A6]
8. **复活网关在 Linux 上能跑，但有三处和 Hermes 不合。** 问百科调 LLM 的超时是 10 秒；对话翻译是 8 秒，对传译来说太慢；edge-tts 不通时，Linux 上的兜底是一段 660 Hz 的提示音而不是语音。另外"天气"问题根本不经过 LLM，拿不到数据时会返回写死的假天气。[sogou-revival §4–§6]
9. **今天探不到 Hermes，但原因清楚。** 实测：这台 Mac 在家里的局域网（192.168.50.185），服务器 192.168.50.203 能 ping 通，8642 端口拒绝连接，80 和 443 也是空的。要么 API server 没开，要么它按默认只绑了本机回环。

## 3. sharpen：这个任务更深一层是什么

你要的不是"把仓库部署到服务器"，是"让一支固定的客户端在一个不可靠的大脑前面始终可用"。

**顶级从业者会做而你没有要求的：**
- 先抓真实流量再写代码。笔发什么、期待什么，以真机的报文为准，不以读代码的推断为准。
- 给每一级定延迟预算。识别、思考、开口各占多少毫秒，量出来，再决定要不要流式、要不要换模型。
- 把大脑会挂当成常态设计。Hermes 超时、报错、返回空，笔都要有一句人话说出来。
- 把对局域网敞开的端口当成风险。笔的 8766/8767 没有鉴权，这是协议决定的；我们自己的 API 可以要令牌。

**最原始的材料：** 真笔发给主机的 NDJSON 行；原厂 App 发给复活网关的 HTTP 和 WebSocket 请求；笔麦克风录到的真实 WAV；Hermes 的真实响应体和耗时；Home Assistant 的真实实体列表。

**方法与工具：** 契约测试（`tests/contracts/`）；一个会像笔一样说话的模拟器（`sim/pen_sim.py`）；可调延迟、可注入故障的假 Hermes（`sim/fake_hermes.py`）；真机抓包后回放。

**除了你我之外，什么能证明它对了：** 那支笔。它开口说出正确的答案，是唯一的通过标准。其次是 `tests/e2e/` 在不跳过的情况下全绿。

## 4. reframe：专家词汇

每个词条都由一个子代理打开页面核对过，引文是页面原文。

按"多大程度改变要做的东西"排序：

1. **Ports and Adapters（端口与适配器）。** 核心逻辑只依赖接口，不依赖具体的外部设备，因此可以独立开发和测试。对应：hub 的内核只认识 `ports.py` 里的三个接口，Hermes、识别引擎、存储都是可换的适配器。这样假 Hermes 和真 Hermes 是同一个内核。来源：[Cockburn](https://alistair.cockburn.us/hexagonal-architecture/)，"to be developed and tested in isolation from its eventual run-time devices and databases"。
2. **Contract test（契约测试）。** 检查对测试替身的调用是否与对真实服务的调用返回同样的结果。对应：`sim/` 里的替身和真笔可能不一样，这正是最大的风险，所以必须有真机抓包回放这一步。来源：[Fowler](https://martinfowler.com/bliki/ContractTest.html)。
3. **Anti-Corruption Layer（防腐层）。** 用一层转换把自己的模型和外部模型的脏概念隔开。对应：`contracts/wand.py` 把"空字符串被忽略""140 字截断""两个键都缺省才播报"这些怪癖关在边界上，助手逻辑里一个都不出现。来源：[Fowler 引 Evans](https://martinfowler.com/articles/refactoring-external-service.html)。
4. **Walking skeleton（行走骨架）/ Tracer bullet（曳光弹）。** 先做一个打通所有层的最小实现，再往里填。对应：第一个开发单元只求模拟笔 → hub → 假 Hermes → 笔开口这一条线通。来源：[Cockburn 的定义](https://www.mathieueveillard.com/articles/walking-skeleton)、[Pragmatic Programmer](https://pragprog.com/tips/)。
5. **Server-side tool use（服务端工具调用）。** 模型自己决定何时调用外部能力，调用在服务端完成。对应：速记和家庭控制做成 Hermes 的技能，不在 hub 里做意图分类。Hermes 的工具全部在它那一侧执行。来源：[OpenAI](https://developers.openai.com/api/docs/guides/function-calling)。
6. **Agent Skill（智能体技能）。** 一个带 `SKILL.md` 的文件夹。对应：给 Hermes 写一个"记到笔的备忘录"的技能，脚本调用 hub 的 `POST /api/memos`。来源：[agentskills.io](https://agentskills.io/)、[Hermes 技能格式](https://hermesagent.com/docs/user-guide/features/skills)。
7. **Endpointing（断句端点检测）。** 判定用户说完了。魔棒模式由笔决定（松手即结束），原厂对话翻译由服务器按能量判（800 毫秒静音）。两处调参互不相干。来源：[Google Speech-to-Text RPC](https://docs.cloud.google.com/speech-to-text/docs/reference/rpc/google.cloud.speech.v1)。
8. **Conversation latency（对话延迟）/ Time to first byte。** 从说完到听到第一个字的时间。Alexa 要求 8 秒内必须应答；网页首字节的及格线是 0.8 秒。对应：E1 量出 Hermes 的首字时间，再决定流式策略。来源：[Amazon](https://developer.amazon.com/blogs/alexa/post/77c8f0b9-e9ee-48a9-813f-86cf7bf86747/setup-your-local-environment-for-debugging-an-alexa-skill)、[web.dev](https://web.dev/articles/ttfb)。
9. **Push-to-talk（半双工按键通话）。** 按住才说，说完再听。对应：没有打断（barge-in），也不能中途叫停朗读，这是这支笔的天性。来源：[Wikipedia](https://en.wikipedia.org/wiki/Push-to-talk)。
10. **Idempotency key（幂等键）。** 同一个请求重复发送只生效一次。对应：备忘录接口带 `Idempotency-Key`，Hermes 自己也支持这个头。来源：[Stripe](https://docs.stripe.com/api/idempotent_requests)。
11. **Fault injection（故障注入）。** 故意制造故障来看系统怎么坏。对应：假 Hermes 的 `error` 和 `hang` 两种模式。来源：[Wikipedia](https://en.wikipedia.org/wiki/Fault_injection)。
12. **Private server（私服）/ 私有根证书中间人。** 用逆向出来的协议重建已关闭的服务；靠自签根证书让客户端信任假服务端。对应：第一梯度的本质。来源：[Wikipedia](https://en.wikipedia.org/wiki/Private_server)、[mitmproxy](https://docs.mitmproxy.org/stable/concepts/howmitmproxyworks)。

**邻近领域：**

- **Home Assistant 的 Assist 流水线。** 它的分级（语音转文字 → 对话智能体 → 文字转语音）和这里一模一样，"对话智能体可插拔"的思路可以直接借。类比断在：Assist 是常开麦克风加唤醒词，笔是按键通话，所以唤醒词和打断这一整层都不需要。来源：[Home Assistant](https://www.home-assistant.io/voice_control/voice_remote_local_assistant/)。
- **游戏私服。** 同样是对着不完整的逆向信息重建服务端，同样只能靠真实客户端来验收。"私服"这个词让你可以按那个领域的做法去找工具和先例。类比断在：这里只复活两个功能，不是一个世界。
- **呼叫中心语音机器人。** 端点检测、首字延迟、TTS 缓存、"没听清请再说一遍"的追问，全都用得上。类比断在：那边可以打断，这边不行。

**你没提、但该在意的：**

- 每天主要用哪种模式。原厂模式有查词，魔棒模式有 Hermes，二者不可兼得。
- Hermes 接了 Home Assistant 插件后，一句话就能驱动家里的设备。家人对着笔说的话也会进 Hermes 的记忆。
- 朗读开始后停不下来。读一篇长文章之前要想清楚。
- 刷机之前，一切只能对着模拟器验证。笔现在已经能用 USB adb 下小命令，另一个会话在做备份；刷固件要等备份校验通过并由你确认。

**用新词重述：**

> 做一个放在家里的服务（hub），它用**防腐层**讲两种方言：对原厂 App 讲搜狗云协议（这部分直接复用上游的**私服**网关），对魔棒固件讲 vibewand 协议。hub 的内核是一个**端口与适配器**结构的语音流水线：按键通话的一段 WAV → 识别 → 对话智能体（Hermes）→ 文字 → 笔端合成。速记和家庭控制通过**服务端工具调用**实现为 Hermes 的技能，hub 只提供幂等的备忘录接口。因为大脑是一趟完整的 agent 运行，要用**契约测试**加**故障注入**保证它在慢、挂、错的时候笔依然说人话，并用实测的**对话延迟**决定是否流式。第一步是**行走骨架**，验收只认那支笔开口。

## 5. 形状

`architect` 的要求是画两个形状，选"每份状态有一个主人、每件事只有一种做法、调用方知道得最少"的那个。

**形状 A，修补上游。** 在 `host-bridge/server.py` 里加"对话模式转给 Hermes"，在复活网关里改超时和 TTS。新增代码最少。代价是：那个文件 3074 行，一半是 Antigravity 和 Windows 专用逻辑；入站分发是一条 if/elif 长链，没有注册表；Hermes 的配置会散在两处；每次改动都要在巨型文件里做外科手术；上游一更新就要处理冲突。

**形状 B，独立 hub，复活网关原样复用。** 新建 pen-hub，只讲 vibewand 协议，内核按端口与适配器组织。原厂模式那两个功能直接跑上游的 `sogou_revival_server.py`，把它的 LLM 指向 Hermes。**选这个。**

| 状态 | 主人 |
| --- | --- |
| 笔的连接、当前是录音还是思考 | hub，每支笔一份 |
| 对话历史 | hub，每支笔一份（Hermes 无状态） |
| 备忘录 | hub 的存储，幂等 |
| 家庭设备 | Home Assistant，hub 不碰 |
| Hermes 的记忆和技能 | Hermes 自己 |
| 原厂模式的令牌、问答、翻译 | 上游复活网关，无状态 |

**形状 C，hub 自己实现搜狗云协议。** 接口只有八个，契约文档齐全，重写约三百行，能让 Hermes 的配置只在一处。现在不做：上游那份已经对着真笔的契约写过测试，重写是重复劳动。如果 E1 量出 Hermes 太慢、必须在网关前面加一层，再重新考虑。

**形状 D，改笔端固件，加一个专门的速记键。** 需要交叉编译 `aarch64-unknown-linux-musl` 并重刷二进制。现在不做：复用音量+ 或走 Hermes 技能都能达到目的，而且不碰笔上最危险的部分。

这次决定里用到的 pstack 原则：Laziness Protocol 让第一梯度复用而不是重写；Subtract Before You Add 让 hub 不写任何 Home Assistant 代码、现在也不写 Dockerfile；Foundational Thinking 让契约和验证骨架先于功能；Type System Discipline 让坏报文在边界上变成 `Unknown` 而不是异常。

## 6. 需求与完成判据

每条判据都能失败。编号沿用上一轮的编号（第一梯度是 1、2，第二梯度是 4、5、6、7）。对应的测试在 `tests/e2e/`，现在因为工程未建而跳过。

| # | 需求 | 完成判据 | 证据 |
| --- | --- | --- | --- |
| 1 | 原厂模式问百科走 Hermes | 问"恐龙为什么会灭绝"，笔屏出现 Hermes 的回答并朗读 | 真笔操作录像；网关日志里记着这次 `/api/little/timo/qa` |
| 2 | 原厂模式对话翻译 | 说一句中文，3 秒内屏上出现英文译文 | 真笔实测的时间；E3 的对照数字 |
| 4 | 魔棒模式语音问答 | 按住音量−说"现在几点"，松手后笔说出 Hermes 的回答；等待时屏幕显示在工作；第二问记得第一问 | `test_ask.py` 6 条全过；真笔录像 |
| 5 | 速记 | 按住音量+说"明天买牛奶"，`GET /api/memos` 里有且只有这一条，笔复述确认 | `test_memo.py` 5 条全过 |
| 6 | 朗读 | `POST /api/speak` 发 180 字，笔分两段读完，一字不丢 | `test_read_aloud.py` 3 条全过 |
| 7 | 家庭控制 | 对笔说"打开客厅灯"，灯亮，笔说"已打开" | 真笔实测；Home Assistant 日志里有这次调用 |
| — | 大脑不可用时 | Hermes 报错、卡死、连接拒绝三种情况下，笔都听到一句人话，hub 仍健康，恢复后下一问正常 | `test_resilience.py` 全过 |
| — | 局域网上的门 | 配了令牌之后，不带令牌访问 `/api/*` 得到 401 | 同上 |

需求 7 没有自动化测试：它取决于 Hermes 那边的插件配置，只能在真机上验。

## 7. 总的完成判据

在家里的 Wi-Fi 下，不插线，依次做到五件事，每件留下带时间的记录：

1. 原厂模式问百科，问"恐龙为什么灭绝"，笔屏出现 Hermes 的回答并朗读。
2. 切到魔棒模式，按住音量−说"现在几点"，笔说出答案。
3. 按住音量+说"明天买牛奶"，备忘录里有这条，笔给了确认。
4. `curl -X POST http://192.168.50.203:8788/api/speak -d '{"text":"<200 字>"}'`，笔完整读完。
5. 停掉 Hermes 再问一次，笔说出失败提示；重启 Hermes 后再问，恢复正常。

判据里的数字都是初值，E1 量完后修正。

严谨程度取中高。服务和测试随便改；写笔（刷固件、改 hosts 和证书）是不可轻易回头的一步，每次都要先停下来确认。

## 8. 用实验定的选择

这些不需要你拍板。poteto-mode 做到相应单元时先做原型、量数字、给推荐。每条写明量什么、怎么量、决定什么。

| 编号 | 量什么 | 怎么量 | 决定什么 |
| --- | --- | --- | --- |
| E1 | Hermes 的首字时间和总时间 | 对真 Hermes 问 10 个问百科式的问题，流式和非流式各一遍 | 复活网关的 10 秒够不够；hub 要不要一句一句往外说；§7 的数字 |
| E2 | 家里服务器能不能稳定用 edge-tts | 在服务器上连续合成 20 句中文，记成功率和耗时 | 原厂模式的朗读要不要换成本地 TTS |
| E3 | 翻译走谁 | 同样 10 句话，分别经 Hermes 和一个快速模型或翻译 API，比耗时和质量 | 对话翻译的引擎 |
| E4 | 真笔和模拟笔差在哪 | 抓真笔的 `hello`、`ptt_start`、`ptt_audio` 原始行，逐字段对比 `sim/pen_sim.py` | 哪些测试要改以真机为准 |
| E5 | 真麦克风下的识别效果 | 用真笔录 20 句，看 SenseVoice 的识别结果 | 识别模型和参数；要不要做热词 |
| E6 | 笔端 TTS 的队列深度和发音 | 连发 1、3、10、30 段 `tts_speak`，听有没有丢段；试英文和数字 | 朗读一次最多发几段；非中文怎么办 |
| E7 | 两台主机同时在场 | Mac 开着 host-bridge、服务器开着 hub，看笔连到谁 | 要不要定"Mac 在就用 Mac"之类的规则 |

E4 到 E7 需要刷了固件的真笔，排在备份校验和你确认刷机之后。

## 9. 只能由你定的

这些是偏好，实验定不了。每条都给了我的默认做法，你不回也按默认走。

1. **Hermes 怎么连。** API server 开了吗？`API_SERVER_KEY` 和模型名是什么？开发期我从 Mac 连不上，需要你把 `API_SERVER_HOST` 设成 `0.0.0.0`，或者给我一条 SSH 隧道。默认：开发全用假 Hermes，真 Hermes 留到联调单元。
2. **服务器环境。** 什么系统和架构？有 Docker 吗？80 和 443 会不会给别的服务？192.168.50.203 做了 DHCP 保留吗？默认：按 Linux 加 systemd 写，不假设有 Docker。
3. **日常用哪种模式。** 这决定你多久切一次。默认：不动，两个都做好。
4. **音量+ 复用成速记键，接受吗？** 它原本是"口述写码"，但连到服务器上没有窗口可写。默认：音量+ 速记，音量− 问 Hermes；`code_input_route` 一个配置可以改回去。
5. **备忘录取向。** 默认：本地 JSONL 加一个接口。要不要同步到飞书或 Obsidian，你说了再加。
6. **朗读的入口和内容。** 谁触发，读什么。默认：只有 `POST /api/speak` 这个接口。
7. **Home Assistant。** 有实例吗？地址和长期访问令牌？设备的 area 和别名用中文配好了吗？Hermes 的 `ha_list_entities` 靠名字找设备。
8. **对话翻译不走 Hermes 的 agent，接受吗？** 传译等不了一趟完整的 agent 运行。默认：等 E3 的数字，再由你选引擎。
9. **Mac 上还要不要同时跑 host-bridge。** 跑的话两台主机会抢笔的发现请求。默认：服务器独占，Mac 不跑。

## 10. 怎么开始

### poteto-mode 在 ZCode 里怎么用

pstack 是给 Cursor 写的。技能名在这里带前缀，写作 `/pstack:poteto-mode`。三处需要换算，已经写在工程的 `AGENTS.md` 里：`poteto-agent` 子代理类型在 ZCode 不存在，要用 `general-purpose`；模型名都是 Cursor 的写法，这里一律用当前会话的模型；`/deslop` 和 Bugbot 没有，跳过并说明。

它的提示词只要五样东西：目标、能过能挂的完成标准、想看到的证据、你已经知道的、真实约束。不要写怎么做，也不要罗列技能。

### 第一条提示词

```text
/pstack:poteto-mode 新任务。
目标：让 tests/e2e/test_ask.py 的 6 条检查从跳过变成通过，其余不动。
完成标准：uv run pytest tests/e2e/test_ask.py 全绿且无跳过，tests/contracts 和 tests/sim 仍然全绿。
证据：贴出 pytest 的真实输出；再起一个真实的 hub 进程，用 uv run python -m sim.pen_sim 说一句"现在几点"，贴出笔听到的话。
已知：协议在 docs/research/wand-protocol.md，接口在 src/pen_hub/，测试替身在 sim/，背景看 docs/brief.md，不要重读上游仓库。
约束：只用假 Hermes 和假 ASR；不改 sim/ 和 tests/e2e。
```

### 单元顺序

每个单元结束都能跑一条检查，通过了再做下一个。

| 单元 | 做什么 | 通过的检查 |
| --- | --- | --- |
| U1 行走骨架 | UDP 发现、TCP 接入、握手时推一条屏幕状态 | `test_ask.py` 第 1 条，`test_resilience.py` 里的坏报文和重连 |
| U2 语音问答 | 识别接口、Hermes 客户端、`tts_speak`、等待时显示在工作、多轮 | `test_ask.py` 其余 5 条 |
| U3 速记 | 备忘录存储、`/api/memos`、幂等键 | `test_memo.py` |
| U4 朗读 | `/api/speak` 按句切分 | `test_read_aloud.py` |
| U5 故障与门 | 超时、报错、健康检查、令牌 | `test_resilience.py` |
| U6 真后端 | sherpa-onnx 识别、真 Hermes，做 E1，按数字决定是否流式 | 真命令输出；延迟数字 |
| U7 真笔联调 | 做 E4 到 E7，以真机为准修测试 | `docs/verification.md` 里的记录 |

第一梯度是另一条线，可以并行，都在上游仓库上做小改动：

| 单元 | 做什么 | 通过的检查 |
| --- | --- | --- |
| T1 基线 | 在 Mac 上跑通上游的 `test_revival_server.py` | 测试输出的真实数字 |
| T2 一行修复 | 给 `pen_revival_ctl.py` 补上 `import os` | `--status` 不再抛异常 |
| T3 本机走通 | 在 Mac 上起复活网关，LLM 指向假 Hermes，用 curl 按笔的方式打一遍七个接口 | 七个接口的响应都符合契约 |
| T4 决策 | 在服务器上做 E1、E2、E3 | 三个数字 |
| T5 部署 | 网关上服务器，证书目录拷过去，笔端写 hosts 和证书。证书包有几百 KB，而 USB adb 传大文件有卡死的先例，要走 Wi-Fi tftp | 笔连上家里的 Wi-Fi 后问百科可用 |

Hermes 那一侧不写代码：开 API server，装 `homeassistant` 插件，可选地加一个速记技能。

## 11. 这次做了什么，没做什么

做了：读通上游并落成三份研究文档；装好 pstack；建了 `pen-hub` 工程，里面有带出处的线协议契约、三个接口、配置、模拟笔、假 Hermes、假识别，以及 23 条可执行的需求检查。`uv run pytest` 是 46 条通过、23 条按设计跳过。

没做：工程本体一行没写；没碰笔；没连真 Hermes；上游的测试没跑；服务器上什么都没部署。
