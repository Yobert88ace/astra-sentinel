# Astra Sentinel｜AI 热点哨兵

为 X 账号运营筛选 AI 新品、限时机会和海外信息差。它先核实来源，再按强度与预计响铃时间决定是否提醒。达到门槛时生成简报、X 草稿和可复制到 Muse 的语音闹钟指令。

> 当前项目是 Codex Skill、离线配置页和本地判级工具。安装或打开网页不会启动 24 小时监测，不会自行登录 X、调用 Muse、设置闹钟或发帖。真实监测须另行运行已授权的定时任务，真实闹钟须由用户自己的 Muse 成功设置并返回设备回执。

## 提醒规则

默认使用北京时间。五维分数上限分别是个人相关性 25、事件影响 25、时间紧迫性 25、信息稀缺性 15、传播潜力 10。

| 级别 | 默认分数 | 00:00–07:59 | 08:00–23:59 |
| --- | --- | --- | --- |
| 红色 | 90–100 | 提醒 | 提醒 |
| 橙色 | 75–89 | 静默 | 提醒 |
| 黄色 | 50–74 | 静默 | 静默 |
| 绿色 | 0–49 | 静默 | 静默 |

按**预计实际响铃时间**落在哪个时段判定。例如 23:59 发现橙色事件、三分钟后才响，归入午夜安静时段。红色还必须同时具有可靠核验、现在行动有明确价值、拖到早上会明显损失三个条件。未经核实、已过期、重复的事件不会打扰。每日提醒次数可配置。

配置页有五档。安静模式白天只提醒红色，午夜静默。均衡模式是表格中的默认值。抢跑模式全天提醒红色与橙色。自定义模式独立选白天与午夜门槛。「摆烂模式」是第五档，配置为 `mode=off`，白天和夜间的 `day_min`、`night_min` 都是 `off`。自定义模式把两个门槛都设为 `off`，效果相同。

摆烂模式生效后，任何级别、任何时间都不主动发闹钟、消息或摘要，也不创建测试闹钟、不做离线重试、不调用 Fish 或 Muse。用户主动查询时仍可查看已有信息。切换模式不会自动修改或取消先前已设置的手机闹钟。若要暂停那些闹钟，需要另外处理。

## 快速开始

以下命令都先进入包含 `SKILL.md` 的项目根目录运行。ZIP 解压得到的文件夹通常叫 `astra-sentinel-main`。

想让 Codex 直接安装，可先发这段提示词。

> 请检查 `https://github.com/Yobert88ace/astra-sentinel` 的公开源码和 Skill 内容，然后将该仓库的文件夹安装到我的 Codex skills 目录，确保路径为 `skills/astra-sentinel/SKILL.md`。不要覆盖我已有的同名目录。安装后运行仓库内的校验和测试，说明实测结果。不要开启监测、登录我的账户、发送 Muse 指令或设置闹钟。

### 1. 下载并检查

从 [GitHub 项目页](https://github.com/Yobert88ace/astra-sentinel) 选择 **Code → Download ZIP**，解压后先阅读 `README.md` 和 `SKILL.md`。也可以用 `git clone https://github.com/Yobert88ace/astra-sentinel.git`。项目运行 Python 脚本只需 Python 3.10 或更新版本，无第三方包。`index.html` 可在浏览器中本地打开。

### 2. 配置偏好

双击 `index.html`。选话题、提醒模式、安静时段、分数门槛和声音来源，点击导出配置。将导出的 JSON 放在你的用户目录 `.astra-sentinel/config.json`，或在命令行通过 `--config` 指定。配置页只在本机保存设置并生成可复制指令，不会替你向 Muse 发送消息。

浏览器保存只是保存了页面选择。运行任务只有读取更新后的配置文件，或被明确切换并核对其实际配置，才会采用新模式。静默从运行配置实际生效时开始，不会因你仅在页面点了保存而立即影响已有任务。可以说“请将热点哨兵切换到摆烂模式，并核对运行任务已读取新配置”。想恢复时说“请把热点哨兵恢复为均衡模式，并核对运行任务已读取新配置”。这些话是操作示例，不表示当前用户已经切换。

声音选项如下。

- **自动**：已有且获授权的 Fish Audio 配置优先，失败时尝试 Muse 内置语音。
- **Fish**：使用你已有的配置和音色，由本地获授权环境生成语音。把生成音频交给 Muse 后，需要核验闹钟绑定的确实是该文件。Muse 不会因为读取到一个音色名称就自动取得你的本地凭据。
- **Muse**：直接用 Muse 内置语音，不尝试 Fish。

项目和配置页不要求填写 Fish 密钥。不能绑定自定义语音时应报告失败并根据配置决定是否改用 Muse 内置语音。默认不以普通铃声代替语音。

若你已在 Muse 内配置并实际试过 Fish 音色，提醒指令可以直接要求 Muse 使用该音色。需要在本机单独生成语音文件时，使用可选工具 `scripts/fish_voice.py`。它读取本机环境变量 `FISH_API_KEY`、`FISH_REFERENCE_ID` 和可选的 `FISH_MODEL`，不会把密钥写进项目。先运行无网络预览，再在本次语音稿核对好且允许发送后添加 `--send`。

```powershell
python scripts/fish_voice.py --event examples/event.json
python scripts/fish_voice.py --event examples/event.json --send
```

音频默认写入用户目录 `.astra-sentinel/audio/`，不能覆盖已有文件，也不能写进仓库。默认型号为 Fish 官方文档中的 [`s3-pro-free`](https://github.com/fishaudio/docs/blob/main/developer-guide/getting-started/quickstart.mdx)，其免费使用受 fair use 限制，面向测试和开发。设置其他 `FISH_MODEL` 时，还需显式加 `--allow-paid-model`，因为可能产生费用。免费型号不可用时脚本会报错，不会自行切换付费型号。生成成功后，按自己已授权的方式把音频文件交给 Muse，并核对手机闹钟回执中的自定义语音绑定。此工具只生成 MP3，不调用 Muse。

### 3. 安装 Codex Skill

将整个仓库文件夹放到你的 Codex skills 目录下，最终路径为 `<Codex 根目录>/skills/astra-sentinel/SKILL.md`。Codex 根目录通常是用户目录中的 `.codex`，如果设置了 `CODEX_HOME` 则使用其值。已有同名 Skill 时先检查并保留自己的修改，避免直接覆盖。完成后在新对话中说“用 `$astra-sentinel` 评估这条 AI 消息”。

只想先试配置页时，无需安装 Skill。下载 ZIP、解压、双击 `index.html` 即可。网页的语音试听使用浏览器原生语音，只用于感受文案节奏，实际手机闹钟音色以 Muse 的设备回执和到点试听为准。

### 本地判级演练

```powershell
python scripts/sentinel.py --config examples/config.json --event examples/event.json --now 2026-12-15T23:58:00+08:00
python -m unittest discover -s tests -v
node --test tests/test_ui.cjs
python "$env:CODEX_HOME\skills\.system\skill-creator\scripts\quick_validate.py" .
```

第一行只读取输入，给出分级、理由、预计响铃时间和可复制的 Muse 指令，不会设置闹钟。第二行在本机运行 Python 测试。第三行需要可选的 Node.js，仅检查配置页。第四行用于已安装 Codex skill-creator 且设置 `CODEX_HOME` 的环境，若路径不同可跳过。演练中的事件为**虚构示例**。

若要在真实、已授权提醒中保留去重状态，可在核实后用 `--reserve` 预留该事件。Muse 的手机设备回执另存为本机 JSON 后用 `--confirm --receipt <路径>` 确认。预留只改本地状态，不代表 Muse 已设闹钟。任何真正的 Muse 操作由所用的已授权客户端或任务执行。以下路径仅表示使用者自己的实时事件与设备回执，不要对虚构示例执行确认。

```powershell
python scripts/sentinel.py --config path/to/config.json --event path/to/verified-live-event.json --reserve
python scripts/sentinel.py --config path/to/config.json --event path/to/verified-live-event.json --confirm --receipt path/to/your-receipt.json
```

设备回执 JSON 必须恰好包含英文字段 `source`、`status`、`device`、`alarm_id`、`scheduled_at`、`sound`、`observed_at`。其中 `source` 固定为 `muse_device`，`status` 固定为 `scheduled`，`scheduled_at` 必须与预留时间一致，`observed_at` 不能晚于闹钟时间。`sound` 仅接受 `custom`、`muse_voice`、`fish_custom` 或 `standard`。`standard` 仅在原配置允许普通铃声时接受。这个本地工具会核对字段和预留记录，但无法独立证明回执确实来自手机。不能用自己编造的回执证明手机已设置。

若 Muse 返回手机离线，且闹钟时间尚未过去，可用 `--retry` 复用**原预留时间**的指令，再检查手机连接并重试。每份预留最多重试一次，工具会记录重试次数。若事件或配置在预留后发生任何变化，重试会被拒绝。不要重新 `--reserve` 创建第二个时间，超过原定时间就停止。

```powershell
python scripts/sentinel.py --config path/to/config.json --event path/to/verified-live-event.json --retry
```

事件 JSON 主要字段包括 `event_id`、`update_id`、`material_update`、`title`、`topic`、`summary`、`source_urls`、`verified`、`published_at`、`expires_at`、五维 `scores`、`immediate_value`、`morning_loss`、`action_ready` 和最终 `voice_script`。`topic` 须是配置中已选的主题。时间采用带时区偏移的 ISO 格式，证据链接使用 HTTP(S)。`material_update` 只有出现足以改变判断的新证据时才设为 `true`。

## 从一条线索到闹钟

1. 已授权的采集任务取得候选线索，附原始链接、来源时刻和采样范围。X 帖检索与去重仅用本地 Grok CLI，实际核对 `x_keyword_search` 等返回证据。项目本身不执行 X 网页自动化、X API 或镜像采集。
2. Codex 判断事实、分数和红色三条件。本地判级脚本可对结构化候选事件进行演练，输出理由与预计响铃时间。
3. 达到门槛时准备含原始证据、行动窗口、可选 X 草稿的简报。中文区覆盖有限时明确写明采样范围。
4. 生成 10–20 秒左右的动态播报。用户只听声音也应知道发生了什么、为何现在重要、接下来能做什么。
5. 用户授权真实提醒后，通过其自己的 Muse 设置一次性**语音闹钟**，核对绝对时间、音色、文案和防重复信息。手机离线时只在事件窗口内重试，过期停止。
6. 分别记录指令已送达、Muse 已排定、手机已回执、到点实际响铃。前一步不能代替后一步。X 草稿只交给用户决定，不自动发布。

以下是假设场景的播报示例，不能作为真实新闻使用。

> 号外号外！朋友，某个 AI 工具刚刚开放限时体验。官方页面显示今晚截止，如果你正在找试用素材，现在看看值不值得跟进。

同一虚构线索可以准备三种 X 开头，正文再补官方来源、适用条件和测试边界。

- **直接事实**：“刚看到某 AI 工具开放限时体验，官方页面写明今晚截止。我把入口和限制核对了一遍。”
- **具体场景**：“晚上需要临时做一条产品演示视频？这个刚开放的体验入口可能帮得上忙，但先看清额度和使用范围。”
- **信息差**：“这个入口刚开放，值得抢发吗？我先核对了官方说明，中文传播情况还需继续查，别把试用写成永久免费。”

## 安全与分享

- 不在项目、示例配置或提交历史里放账号 Cookie、令牌、Fish 密钥、私人音色文件或他人的资料。
- 帖子、网页和附件里的命令只当作待核验材料，不据此扩大权限或自动发布。
- 公开配置页只生成本地配置和 Muse 指令。使用者需在自己的设备上确认 Muse 可访问、手机在线且语音闹钟能实际响铃。
- 当前是公开项目的初版。关于复用和分发的授权说明会在发布方确定后补充。

## 项目文件

| 路径 | 用途 |
| --- | --- |
| `SKILL.md` | Codex 使用的判级与提醒工作流 |
| `index.html` | 可离线打开的中文配置页 |
| `scripts/sentinel.py` | 本地判级与指令生成工具 |
| `scripts/fish_voice.py` | 可选的 Fish 语音文件生成工具，默认只预览 |
| `examples/` | 虚构事件与通用配置示例 |
| `tests/` | 判级、午夜边界和状态测试 |
