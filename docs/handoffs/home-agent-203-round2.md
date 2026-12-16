# 交给家里 Agent 的提示词（第二轮，2026-12-16）：接着做 203 的部署

> 给家端会话（2026-12-16 07:45 那一份报告的作者）。它已做完彩排、列了 12 条待确认；开发侧的答复已在仓库里。下面「提示词」一节的全文原样交给它。不含任何密钥。

## 提示词

你是在家里的服务器 203 上接着做 pen-hub 部署的那个会话。你在 2026-12-16 07:45 交了一份报告（生产没动，仍是 `60906e5796b9`；新发布 `34eef79` 已解包、彩排 55 项过 54 项；12 条待确认）。开发侧已经答复，都在仓库里了。先读，再按「步骤」做。

### 先读这两个文件

1. `docs/handoffs/203-answers-2026-12-16.md`：对你 12 条的逐条答复。要紧的几条：
   - 第 1 条（`read-photo` 把 fox 读成 tox）：可以上线；R10 的服务器这一半记 **PARTIAL**，不记 VERIFIED；挑角度的规则由开发侧改，但要先拿你在 203 上量的数据。
   - 第 2 条：`chords.json` 和 `fret_voicings.json` 都已入库，你不用手工复制。
   - 第 3 条：剩下的 7 条失败算环境，不是回退；其中 `127.0.0.2` 那条开发侧改了测试里的等待时间。
   - 第 4 条：Hermes 会话共用这次不改，等业主的话。
   - 第 5 到 8 条：你的四处出入都对，文档已改。
   - 第 12 条：交付计划同意，先 `git pull` 再彩排。
2. `AGENTS.md`：端口清单里多了五个不要碰的（1025、1081、4709、9223、17890）。

### 步骤

1. **取最新主干。** `cd ~/src/pen-hub && git pull`。`main` 现在是 `e62d52a` 或更新；比 `34eef79` 多了四个提交：`f3c80ec`（批次的 data 文件）、`f8f6903`（页面测试的等待时间）、`c81b5e3`（文档和一个探针）、`e62d52a`（答复）。
2. **跑 Vision 探针，这是这一轮最要紧的一件事。** 开发侧要靠它的数字来定 `vision.py` 的规则，而开发机的 macOS 15 复现不了 tox。在 203 上：

   ```sh
   cd ~/src/pen-hub
   PYTHONPATH=src .venv/bin/python deploy/203/probes/m_vision_variants.py
   ```

   它对样例帧的四个角度用十一种设置各读一遍（默认、revision 2、revision 1、只 en-US、只 zh-Hans、关纠错、fast、放大 2 倍和 3 倍各两种），每行给出不含空格的字符数、含空格的字符数、置信度乘字符数、文本。要求：
   - 把整份输出原样存成证据文件（`docs/evidence/` 下，带时间），并在给业主的汇报里**整份贴出**，一行都不要省，开发侧只看这份。
   - 手头如果有真笔拍的真实帧（460800 字节的 NV12，原始或 zlib 压缩），把路径作为参数一起传给探针，结果同样整份贴出。
   - 在那之前不要动 `src/`。
3. **pull 之后重跑测试。** 先加载 env（`set -a; . ~/pen-hub/shared/env; set +a`，里面有 `HF_ENDPOINT`），并把模型链到 clone 里（`models/sensevoice` 指到 `~/pen-hub/shared/models/sensevoice`），再跑 `uv run pytest`。预期：只剩 4 条 Vision 的 tox（`tests/test_vision.py` 3 条、`tests/e2e/test_capture.py` 1 条）；`test_unified.py` 那两条和 `127.0.0.2` 那条应当过了。如果还有别的失败，逐条单独重跑、写清原因，不要为了让它过而改 `sim/`、`tests/e2e/`。
4. **切换生产之前，这三件都要成立**，缺一件就停，把情况告诉业主：
   1. 业主把完整的 env 交给你了，并已写到 `~/pen-hub/shared/env`（权限 600）。只核对名字、不打值：文件里要有 `PEN_HUB_FALLBACK_BASE_URL`、`PEN_HUB_FALLBACK_API_KEY`、`PEN_HUB_WSA_API_KEY`、`PEN_HUB_OWNER_PASSWORD_HASH`、`PEN_HUB_API_TOKEN`、`PEN_HUB_HERMES_BASE_URL`、`PEN_HUB_HERMES_MODEL`、`PEN_HUB_HERMES_API_KEY`、`PEN_HUB_HTTP_PORT`。token 必须和切换前 `~/pen-hub/shared/env` 里的那一个相同。
   2. 新发布用这份 env 在临时实例上的彩排全部通过，第 1 条（tox）除外，它按 PARTIAL 记。
   3. 你的 `deploy/203/` 和 `docs/` 的改动已提交并推上 `main`（作者 `kylinzhao`，`uv run ruff check . && uv run ruff format --check .` 干净），203 上 apply 的是推上去之后的 head。
5. **切换。** 用你的 `deploy/203/apply-local.sh`（stage、apply、rollback）。apply 之后依次做，每一步的输出都存成证据：
   - `deploy/203/status.sh`：发布号是新的 head，两个服务都在，端口是 80、443、8780、8783、8790、8766、8767。
   - `deploy/203/checks.py` 对生产跑一遍（GLM 兜底那一项用临时实例验，**不要停 Hermes**）。
   - `deploy/203/restart_test.sh`（R8）。
   - 证书和切换前是同一套（根证书的哈希不变）。
   哪一步不对，就回滚到 `60906e5796b9`，把证据交给业主，不要在坏状态上继续。
6. **写验收。** `docs/verification.md` 里新的一节，每条带时间和原始输出，证据放 `docs/evidence/`：
   - 能在服务器上验的（R3、R4 的网关问答和翻译、R5 的接口和页面与导出、R6 的页面和导出、R7 的页面、R8、R10 的服务器这一半）按实际结果写；R10 记 PARTIAL，写明“203 的 Vision revision 3 在样例末尾把 fox 读成 tox，规则待开发侧改”。
   - 要真笔的（R1、R2、R9 和所有要人手点的）写 NOT VERIFIED，列成一张“笔回家后要做的”清单留给业主。
   - 速记那条：生产检查留下的 `POST /api/pen/voice-memo` 会留下一句速记，目前没有删除的口，记进“已知缺口”，不要为此加接口。
7. **交付并汇报。** 把 `deploy/`、`docs/` 的提交推上 `main`（先 `ruff` 干净、`uv run pytest` 的结果照实写），然后给业主一份简短汇报，必须有这四样：
   - 探针的整份输出；
   - pull 之后 203 上的测试结果（几条过、几条没过、每条没过的原因）；
   - 切换后的 `status.sh` 输出，或者没切换的原因；
   - 验收了哪几条、哪几条等笔回家。

### 不要做的事

- 不改 `src/`：Vision 的规则是开发侧改，等你的探针数据；改完会是一个新的 `src/` 提交，到时你再 apply 一次。
- 不动别的服务：端口 2222、8088、1643、2283、6379、8642、8787、8788、8791、8799、9119、9120、9200、1025、1081、4709、9223、17890，以及 Hermes 自己的配置、key 和面板。不装系统级软件。
- 不停 Hermes 来测兜底，不重新生成证书（`--make-certs` 不带 `--force`），不换 `PEN_HUB_API_TOKEN`，不改笔上的任何东西。
- 密钥的值不出现在任何地方：不提交、不打印、不写进汇报。核对 env 只看名字。
- Hermes 会话共用（第 4 条）这次不改，等业主的话。
- 遇到和答复、和本提示词对不上的事实，先停下来告诉业主，再往下做。
