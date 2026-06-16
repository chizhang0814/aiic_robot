# aiic_robot —— 企业微信部门机器人（定点群发 + 回复收集与分析）

一个常驻后台服务：通过**企业微信智能机器人长连接**，定点向部门内**指定成员**主动推送消息，
统一收集他们的回复并做分析。整条链路**只走出站网络**，**不需要公网服务器/域名备案**。

> 适用对象：接收方是**企业内部通讯录成员**。给外部客户/个人微信用户主动群发属于「客户联系/企业群发」，
> 规则强约束（需成员确认、每客户每天最多 1 条），不在本项目范围内。

## 它能做什么

- ⏰ **定点发送**：按 cron/指定时间，给联系人名单逐一推送消息（自带按会话限频，30 条/分钟、1000 条/小时）。
- 📥 **回复收集**：成员在企业微信里回复机器人，消息通过长连接回调落库（按 `msgid` 幂等去重）。
- 📊 **分析**：回复率、首条回复时延、高频词等基础统计；可选接入 Claude 做语义分类/情感/要点抽取。
- 🛰️ **无需公网入站**：后台主动连 `wss://openws.work.weixin.qq.com`，不开放任何入站端口。

## 目录结构

```
src/
  config.py        # 配置/凭证加载
  wecom_client.py  # 长连接客户端（订阅/心跳/发送/接收回调）
  campaign.py      # 群发任务：按名单+限频推送并落库
  throttle.py      # 按会话的滑动窗口限频器
  storage.py       # SQLite：campaigns / sends / replies
  analyze.py       # 基础统计 + 可选 LLM 分析
  main.py          # 入口：长连接 + 定点调度 + 回复入库
tests/test_offline.py   # 离线冒烟测试（无需凭证）
.env.example  contacts.example.csv
```

## 快速开始

1. **建机器人**：企业微信管理后台 → 应用管理 → 智能机器人 → 创建。
   - 可见范围设为**目标部门**；记录 `bot_id` 和长连接 `secret`。
2. **装依赖**：
   ```bash
   pip install -r requirements.txt
   ```
3. **配置**：复制 `.env.example` 为 `.env`，填入 `WECOM_BOT_ID` / `WECOM_BOT_SECRET` / `ADMIN_USERID`。
4. **离线自测**（不需要凭证，验证存储/限频/分析逻辑）：
   ```bash
   python -m tests.test_offline
   ```
5. **准备名单**：复制 `contacts.example.csv` 为 `contacts.csv`，填入成员 `userid`。
6. **调试群发一次**：
   ```bash
   python -m src.main --send-now contacts.csv "## 测试\n收到请回复1"
   ```
7. **常驻运行（含定点任务）**：在 `src/main.py` 的 `schedule_jobs()` 里取消样例 cron 注释，然后：
   ```bash
   python -m src.main
   ```

## ⚠️ 上线前必须先验证的一点

`aibot_send_msg` 能否推送给**尚未与机器人开过会话**的「冷成员」，官方文档未完全明确——
**用一个真实成员先验证**（用第 6 步给一个没和机器人聊过天的同事发，看能否收到）。

- 若能收到 → 方案直接成立。
- 若不能 → 需要「首次触达」兜底：改用**自建应用 `message/send`**（同样是出站调用、无需公网）做第一次触达，
  之后的收集仍走本项目的长连接。这条兜底已在规划里列明，改动集中在 `campaign.py` 的发送实现。

## 媒体消息归档（语音/图片/文件/视频）

文本回复直接全量入库；媒体回复则**收到即下载 + AES 解密落盘**（`src/media.py`）：

- 企业微信媒体 `url` 仅 5 分钟有效 → 收到立即异步下载（不阻塞 recv loop）。
- 解密：AES-256-CBC、PKCS#7、key=`aeskey`(32字节)、IV=`aeskey` 前 16 字节；`aeskey` 编码自动识别 hex/base64/raw。
- 文件落盘到 `<db目录>/media/`，库里 `media` 表存元数据 + 相对路径 + sha256，按 `msgid` 去重。
- **绝不丢数据**：万一解密存疑，密文存成 `.enc` 并标 `decrypt_failed`，便于事后校正。

> ⚠️ 官方文档未写明 `aeskey` 的确切编码，解密逻辑虽已用三种编码做单元测试，**仍建议用一条真实语音/图片消息实测一次**（发一条 → 看 `media` 表 status 是否 `ok`、文件能否正常打开）。如解出来打不开，多半是编码或 padding 细节，按 `.enc` 密文校正即可。

## 主动推送的"冷用户"限制（重要，实测结论）

企业微信对智能机器人的**主动推送**有未写进文档的限制（错误码 846607，文案是
"frequency limit" 但实为权限性拒绝）：

- **从未给机器人发过消息的成员（冷用户）收不到主动推送**——首次群发/提醒前，
  必须让每位成员先给机器人随便发一句话（一次性动作，入职引导里加一句即可）；
- 短时间大量发送/重试还会触发**机器人级冷却**，期间连"热用户"也可能被拒——
  发送层已内置串行节奏(1.5s/条)+65s 重试，仍失败的在活动详情里有"未送达"名单和
  「重发未送达」按钮，**建议隔天再重发，不要短时间连点**；
- 发送回执全部落 `sends` 表（成功/失败/错误码），活动详情页可见，不会"静默丢失"。

## 限制与合规

- 频率红线：单会话 30 条/分钟、1000 条/小时（已由 `throttle.py` 保护）。
- 仅面向内部成员；定点群发+收集回复，建议在部门内**事先告知用途**。
- `secret` 等凭证只放 `.env`（已在 `.gitignore`），不要进代码库。

## Postgres 数据与运维

- 数据经 **bind mount** 落在宿主机 `./pgdata/`，与容器解耦：stop/down/删容器都不丢，只有手动删目录才丢。
- ⚠️ **Windows 开发机已知问题**：Docker Desktop 的 bind mount（virtiofs）上跑 PG，重查询负载下会出现
  后端进程偶发崩溃（`exit code 2`）。每次都由 WAL 自动恢复（~10-20s），且应用 DB 层带"重连+等恢复"
  韧性，业务请求能扛过去；但若频率不可接受，可改回 named volume + 定时 `pg_dump` 备份到宿主机目录
  （同样满足解耦）。**Linux 部署的 bind mount 是原生文件系统，无此问题。**
- 测试库与生产库隔离：`tests/test_pg.py` 只允许连含 "test" 的库名（自动建 `aiic_robot_test`），
  防止误清生产数据。

## Docker 一键部署（推荐，局域网服务器）

整栈（Postgres + 机器人 + Web 后台）打包成 docker compose，适合放到局域网内
一台**能访问公网**、7×24 开机的服务器上。

**迁移步骤：**

1. 服务器装好 Docker（含 compose 插件）；
2. 把整个项目目录拷到服务器（**`.env` 要一起拷**——它不进镜像，凭证只在服务器本地；
   `pgdata/` 一起拷则保留现有数据，不拷则全新空库）；
3. 启动：
   ```bash
   cd aiic_robot
   docker compose up -d --build
   docker compose logs -f app     # 看到"长连接已建立并订阅成功"即正常
   ```
4. 局域网内浏览器访问 `http://<服务器IP>:8787` 进管理后台；
5. **企业微信可信 IP**：通讯录同步要求出口 IP 在白名单——把**服务器的公网出口 IP**
   加进 管理后台→管理工具→通讯录同步→企业可信IP（若与办公网共用出口则已是同一个）。

**日常运维：**
- 崩溃/服务器重启自动拉起（`restart: unless-stopped`）；
- 数据都在宿主机目录：`./pgdata/`（数据库）、`./data/`（媒体文件），备份拷这两个目录即可；
- 升级：替换代码目录后 `docker compose up -d --build`；
- 时区已设 Asia/Shanghai（17:30 提醒、07:00 同步按北京时间跑）。

## Linux 部署（systemd 自动重启，不用 Docker 时的备选）

代码是纯 Python、跨平台。生产建议跑在 Linux 主机上，用 systemd 托管以获得**开机自启 + 崩溃秒级自愈**（弥补"长连接断连期间消息不补发"的可靠性短板）：

```bash
# 假设部署到 /opt/aiic_robot
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # 填好凭证

sudo cp deploy/aiic-robot.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now aiic-robot
journalctl -u aiic-robot -f      # 看日志
```

不想用 systemd 时，用简易看门狗：`nohup ./deploy/run_forever.sh > robot.log 2>&1 &`

> 可靠性说明：长连接是实时通道，进程**完全宕机**期间收到的回复企业微信不会补发、也无接口可事后拉取（5 天内可拉的只有重量级的"会话内容存档"）。本项目策略：① systemd `Restart=always` 把宕机窗口压到秒级；② 网络抖动由客户端自动重连兜住（进程不退出）；③ 连接 up/down 落库 `connection_log`，可随时核对离线窗口：
>
> ```bash
> python -m src.main --downtime    # 打印历史离线时段（这些时段的回复可能缺失）
> ```

## 大模型（知识库抽取 + 回复分析，provider 可切换）

抽取和分析共用一套可切换的大模型后端，由 `LLM_PROVIDER` 决定（`src/analyze.py: llm_complete`）：
`claude` 走 Anthropic 原生 API；`deepseek` / `openai` / `local` 走 **OpenAI 兼容接口**（标准库调用、零额外依赖）。切 provider 只改环境变量，业务代码不动。

| provider | 关键环境变量 |
|---|---|
| **claude** | `ANTHROPIC_API_KEY` + `CLAUDE_MODEL=claude-sonnet-4-6`（省成本可用 haiku） |
| **deepseek**（便宜） | `LLM_API_KEY=sk-...` + `LLM_MODEL=deepseek-chat`；`LLM_BASE_URL` 默认 `https://api.deepseek.com` |
| **openai / local** | `LLM_BASE_URL`（如 Ollama `http://localhost:11434/v1`）+ `LLM_MODEL` + `LLM_API_KEY` |

```
LLM_ENABLED=true
LLM_PROVIDER=deepseek
LLM_API_KEY=sk-你的deepseek-key
LLM_MODEL=deepseek-chat
```

- **抽取可单独换 provider/model**：`EXTRACT_PROVIDER` / `EXTRACT_MODEL`（不填则跟随 `LLM_PROVIDER`）。例如抽取用 Claude 保质量、分析用 DeepSeek 省钱，反之亦可。
- 非 claude 的抽取会自动开 **JSON 模式**（`response_format=json_object`）提升结构化可靠性；claude 走 prompt caching。
- 群发汇总自动附带「语义分析」段（`full_report`）；知识库抽取见下。

## 参考（企业微信官方文档）

- 智能机器人长连接：https://developer.work.weixin.qq.com/document/path/101463
- 发送应用消息（兜底方案）：https://developer.work.weixin.qq.com/document/path/90236
- 消息推送/回调配置：https://developer.work.weixin.qq.com/document/path/91770
