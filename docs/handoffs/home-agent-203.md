# 交给家里 Agent 的提示词：把 pen-hub 的新版本部署到家里的 203，并做 R1–R10 的验收

> 用法：把下面「提示词」一节的全文原样交给家里服务器那边的 Agent。它不含任何密钥，只有密钥文件的位置。

## 提示词

你要在一台家里的服务器上完成一个项目的部署和验收。先读完本提示词，再按「步骤」做；凡是标了「问业主」的地方，停下来问 zhaoliang，不要自己决定。

### 这个项目是什么

- 项目叫 **pen-hub**：把一台搜狗 TR205 词典笔（S10，已停产）接到家里服务器，给一个四年级的孩子用。需求写在仓库的 `docs/brief.md`（R1 到 R10，每条带验收条件），规则在仓库根目录的 `AGENTS.md`。
- 代码在 GitHub 私有仓库 `https://github.com/kylinzhao/pen-hub`，分支 `main`。2026-12-15 18:39 推到 `6e9a9e9`，动手前先 `git fetch` 取最新的。
- 笔那一侧已经做完，在笔的闪存上。这次只做服务器这一侧：**203 上跑的还是 2026-12-14 08:17 部署的 `60906e5796b9`**，那之后主干新增的东西都还没上去。

### 服务器的事实（2026-12-13 和 14 实测）

- `192.168.50.203`：macOS 13.6.9，Intel x86_64，用户 `zhaoliang`，不休眠。没有 Docker，服务用 launchd。`uv` 在 `~/.local/bin`，Python 3.11，`ffmpeg`、`openssl` 在 `/usr/local/bin`。
- 已有的目录：`~/pen-hub/`，下面有 `releases/`、`incoming/`、`probe/`、`shared/{models,data,certs,logs}`，`current` 指向现在的发布；环境文件是 `~/pen-hub/shared/env`（权限 600）。
- 两个 LaunchAgent：`com.zhaoliang.pen-hub.hub`（HTTP 端口 **8790**）和 `com.zhaoliang.pen-hub.gateway`（80 和 443，伴随端口 8780 和 8783）。
- Hermes（家里的大脑）在 `http://127.0.0.1:8642/v1`，模型 `hermes-agent`，它的 key 已经在 env 文件里。
- **这些端口是别的服务的，不要碰**：2222、8088、1643、2283、6379、8642、8787、8788、8791、8799、9119、9120，还有 53、1984、5232、8000、8554、8765、8972、8990。本项目只用 80、443、8780、8783、8790。
- SenseVoice 识别模型已经在 `~/pen-hub/shared/models/sensevoice`（2026-12-14 核对过哈希）。Intel 的 macOS 上 `onnxruntime` 必须低于 1.24。
- 笔的配置指向 `http://192.168.50.203:8790`，带的 token 和 env 文件里的 `PEN_HUB_API_TOKEN` 是同一个，**不要换 token**。笔的 `/etc/hosts` 把 `api.zhiyin.sogou.com` 指到 203，笔信任 203 上签过的一套根证书：**不要重新生成证书**，否则笔要重新信任一遍。

### 先读这些

1. `AGENTS.md`：每一条都要遵守。要紧的几条：脚本必须可以重复执行；不碰已有的服务；不装系统级软件；密钥只放在 env 文件里，不进仓库、不进聊天、不进日志和任何产出物（需要时只打名字，不打值）；`sim/` 和 `tests/e2e/` 不能为了过测试而改；提交的作者是 `kylinzhao`；主干必须保持测试全绿；`sogou-wand/backups/`、上游的 `vibe-coding-wand/`、`third-party/`、SenseVoice 模型、搜狗的图标和设计稿图片永远不推送。
2. `docs/brief.md`：需求和验收条件。
3. `docs/verification.md` 的 “The server (R8, server half + live checks)” 一节：以前怎么部署的、每次部署的证据长什么样。
4. `README.md` 的 Settings、Start the hub、Start the revival gateway、The owner's backend（Set the passphrase）几节。
5. `deploy/203/`：`status.sh`（只读地看现在跑着什么）、`apply.sh.template`、`run-service.sh`、`restart_test.sh`、两个 plist。`scripts/deploy_203.sh` 是开发机经 Hermes 部署用的；如果你能直接在 203 上操作，就照 `apply.sh.template` 的步骤在本机做等价的事，一样要可重复执行。

### 步骤

1. **看现状。** 跑 `deploy/203/status.sh`，记下发布号、两个服务的状态和端口。把输出存成证据。
2. **取代码。** 把 `main` 最新的提交取到 203：用 `git clone` 到 `~/src/pen-hub`（私有仓库，需要业主的 GitHub 登录，登不了就问业主），或者取 `https://github.com/kylinzhao/pen-hub/archive/refs/heads/main.tar.gz`。
3. **补 env 文件里的三行。** 新代码比 203 上多出的功能需要：
   - `PEN_HUB_FALLBACK_BASE_URL` 和 `PEN_HUB_FALLBACK_API_KEY`：GLM 的地址和 key（Anthropic Messages 格式，模型 `glm-4.5-air`）。
   - `PEN_HUB_WSA_API_KEY`：腾讯元宝 SearchPro 的 key，AI 回答要联网搜索时才用。

   这三行的值在开发机（zhaoliang 的 Mac）上的 `/Users/zhaoliang/guazi/work/sogou-wand/.audit/203/glm-direct.env` 和 `wsa-search.env` 里（权限 600）。你读不到就问业主要。加进 `~/pen-hub/shared/env`，权限保持 600；原来的行一个都不要改。
4. **问业主：后台口令。** env 里如果还没有 `PEN_HUB_OWNER_PASSWORD_HASH`，按 README “Set the passphrase” 的办法让业主定一个口令，你只负责把哈希写进去。
5. **部署。** 装 `main` 为新的发布，两个服务都重启。部署必须可以重复跑，中途失败要能回到 `60906e5796b9`。
6. **部署后立即检查**（在 203 上，用 env 里的 token）：
   - `GET http://127.0.0.1:8790/healthz` 回 200；`GET /tr/wifi/test.do` 回 204；网关的 `/health` 正常；证书和部署前是同一套。
   - 笔会调的接口都在，并且按 README 的路由表回答：`POST /api/pen/read-photo`（一帧 460800 字节的 NV12，可以用 `tests/fixtures/camera/one_line_zh_en.nv12.zlib` 解压后的一帧来测，应读出“小猫在花园里追蝴蝶。The quick brown fox”这一行；2026-12-14 那次把结尾的 fox 读成了 tox）、`POST /api/pen/voice-ask`（16 kHz 单声道 WAV）、`POST /api/pen/voice-memo`、`POST /api/pen/translate`（`{"text","source","target"}`）、`POST /api/pen/voice-translate?source=zh&target=en`（WAV）、`POST /api/pen/lookups`、`GET /api/pen/capture/wait`。
   - 家长的页面：`/login`、`/words`、`/history`、`/memos`、`/readaloud`，以及 `csv` 和 `xlsx` 导出。
   - GLM 兜底：Hermes 停掉或超时（12 秒）时，由 GLM 接着回答；模型要查实时信息时才调用搜索。
7. **验收 R1 到 R10。** 按 `docs/brief.md` 每条的验收条件做。能在服务器上做的现在做；需要人在笔旁边做的（真笔扫描、真嘴说话、手指点屏），列成清单留给业主，等笔回到家再做。每一条都写进 `docs/verification.md`：带时间、带原始输出（文件放 `docs/evidence/`），做到的写 VERIFIED，做不到的写 NOT VERIFIED 并写清缺什么。
8. **交付。** 你改过的脚本和文档提交回仓库（作者 `kylinzhao`），先在开发环境跑一遍 `uv run pytest` 全绿再推到 `main`。最后给业主一份简短的汇报：做了什么、哪几条验收了、哪几条要业主拿笔来测、有没有遇到没按计划的地方。

### 不要做的事

- 不要改笔上的任何东西，这次的笔已经弄好了。
- 不要动上面列出的别的服务的端口和进程，不要装 Docker 或任何系统级软件。
- 不要重新生成 revival gateway 的证书。
- 不要换 `PEN_HUB_API_TOKEN`。
- 密钥的值不出现在任何地方：不提交、不打印、不写进汇报。
- 遇到和本提示词对不上的事实（比如 203 上的目录或端口和上面写的不一样），先停下来告诉业主，再往下做。
