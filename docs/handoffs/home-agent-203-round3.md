# 家端 Agent 续办 203 部署（第三轮，2026-12-16）

你是正在 192.168.50.203 上负责 pen-hub 部署的家端 Agent。接着 11:12 的报告做。先读 `AGENTS.md` 和 `docs/brief.md`，用当前生产实况更新报告中的发布号和进程状态。

1. **从群晖取 env。** 开发侧已把完整 env 放到 `~/SynologyDrive/secrets/pen-hub-203.env`，本地副本权限为 `600`。在家端确认该文件实际同步到达，再复制到 `~/pen-hub/incoming/` 下的私有暂存文件并设为 `600`，用它做彩排。核对十个必需设置各出现一次且非空，并在本地比较当前 `~/pen-hub/shared/env` 中已存在的设置是否原样保留，尤其是 API token、Hermes 凭据和后台口令哈希。只汇报校验是否通过，密钥值不进对话、终端输出、日志、证据或仓库。文件尚未同步到达时，继续做下面不依赖新 env 的工作。生产 env 留到切换时再替换。
2. **拉取最新主干并验证 Vision。** 开发提交 `7a5ff5a` 在 macOS 13 显式使用 Vision revision 2，新版 macOS 保留系统默认版本。203 的样例探针显示，revision 2 下正确的 0° 和 270° 得分 29，另外两转得分 13 和 14。沿用现有方向评分，每张图仍识别四次。先在 203 重跑 `tests/test_vision.py` 和 `tests/e2e/test_capture.py::test_the_systems_own_recognition_reads_the_camera_frame`，再实测临时实例的 `/api/pen/read-photo`，核对整句和耗时。结果照实记录。开发机 macOS 15 上相关测试 21 条通过，强制走 revision 2 的 6 条也通过。两份存档的真笔原始帧在开发机上均未识别到字，这轮没有新增 fixture，R10 仍需真笔对准中英文印刷文字验收。
3. **测试环境写进文档。** 继续让 `models/sensevoice` 指向服务器已有模型，只从环境文件取 `HF_ENDPOINT` 提供给测试进程，镜像配置留在部署或测试环境里。就绪后重跑全套，保留失败和跳过的明细。
4. **切换前修正 `apply-local.sh` 的发布和回滚边界。** 当前 `apply` 会重新 fetch `origin/main`，要让它切换到已经彩排的确切提交，或在任何写入前发现 SHA 改变就退出。`stage` 也要避免把上次 `uv sync` 中断留下的 `.venv` 当成完成，确认安装成功后再标记可用。记录现场 `current` 的实际目标，留存 mode `600` 的原 env、原 LaunchAgent plist 和现有证书的私有备份。`rollback SHA` 目前只切回 `current` 并重启，请让回滚能恢复切换前的配置及服务。切换成功需要 hub `/healthz` 返回 HTTP 200、gateway 验证通过、两个 LaunchAgent 就绪，以及根 CA 指纹与切换前一致。当前脚本仅凭 hub 有响应体就认为就绪，需要修正。`/healthz` 在 Hermes 不可用时也会返回 200，Hermes 连通性另以 JSON 字段和实际问答为准。预先核实回滚目标存在，缺失时先处理备份。变更只限 pen-hub 的 release 与 LaunchAgent，保留 Hermes 和其他服务。
5. **修正检查脚本并彩排。** 家长页面及导出继续用一次性口令和隔离实例。测试写入放在临时实例，生产检查使用 `--no-write`。用新 env 和选定 release 验证问答、翻译、识图及 GLM 兜底。确认新配置和回滚路径可用后再切换。同一个 release 通过彩排和生产校验。若 Vision 定向测试仍仅有已知识别误差，保留证据并沿用此前的 R10 PARTIAL 决定。出现其余失败时先诊断，切换后发现部署故障按记录的现场版本和配置回滚。
6. **收尾。** 记录生产发布 SHA、切换时间、两项服务状态、根 CA 指纹是否一致、测试与彩排结果、是否发生回滚。验收材料放到 `docs/evidence/`，汇总到 `docs/verification.md`，并按既定流程提交部署与文档改动。仅为了更新文档提交 SHA，无需重复重启生产。所有要真笔的验收按实际证据填写，Hermes 会话策略和笔上文件继续保留。
