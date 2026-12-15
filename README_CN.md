# Consensus Pipeline · 多智能体决策工作台

[English](README.md) · [发布决策示例](examples/decisions/launch.json) · [分镜决策示例](examples/decisions/storyboard.json)

给出一个问题、几个可选方案和评价标准。让评审先独立打分，再相互质疑。最后看谁改变了选择、哪些条件还没满足，以及哪些分歧需要你来裁定。

## 第一次使用

需要 Python 3.10 或更高版本。通用工作台只用标准库，无需安装依赖或填写密钥。Windows 解压后双击 **Start-Consensus.cmd**。其他系统或想固定端口时，在项目目录运行

```sh
python -m consensus web --open
```

固定端口的默认地址是 http://127.0.0.1:8765/ 。Windows 启动器自动选择空闲端口。关闭终端或按 Ctrl+C 停止服务。

1. 点击「运行离线演示」。这是预先编写的虚构案例，三位评审讨论新版编辑器的发布范围。第二轮产品评审因回滚风险改选小范围试用。第三轮确认建议。
2. 点击「新建决策」，填入动画分镜示例或自己的问题。评价标准统一用高分更好的方向，例如「返工成本低」。权重只看比例。
3. 选择角色，手动填写意见，或展开「交给外部 AI 评审」。复制任务给独立会话，将它返回的 JSON 粘回工作台。发给外部服务前先检查材料。每个角色最好使用独立上下文。
4. 同一轮收齐才公开。第二轮起，每个角色会看到上一轮所有意见，必须回应质疑。允许弃权或坚持异议。
5. 结束后可选任意方案或暂缓，写明理由。人工裁定只记录一次，与共同建议并列保留。导出 Markdown 阅读，或导出 JSON 复核每格评分。进行中的导出只包含已公开轮次。

## 规则与边界

- 每场 2–20 位评审、2–10 个方案、1–12 项标准、2–8 轮。每项权重为 1–1000 的整数，评分为 1–5 的整数。每位评审先按权重算平均分，各位评审再等权平均。弃权不计分，并列第一不计唯一首选票。排名按未舍入的分数确定。
- **连续两轮所有角色都把同一个方案列为唯一首选，且两轮都无人指出该方案有执行阻碍**，才提前结束并给出共同建议。每轮重新声明未解决的阻碍。到达轮数上限仍有分歧、并列、弃权、阻碍或刚刚改判，保留记录，交由人决定。
- 逐项去掉一项标准，检查领先者是否改变。这个诊断不改变原权重。分数描述选择偏好。使用同一模型扮演多个角色可能重复相同错误。
- 材料编号必须已登记。通用模式只检查编号是否合法，材料真实性及其能否支撑论断仍需人核验。它不会执行选中的方案。
- 网页仅监听本机，适合个人使用。未公开意见保存在本地数据库，能够访问数据库的人可以读取。这里没有账户、身份认证或跨机器协作服务。
- SQLite 位于项目目录的 `.decision-data/sessions.db`，多个入口共用。可用环境变量 `CONSENSUS_HOME` 指定同一个绝对目录。侧栏显示最近 30 场，保存会话 ID 可查更早的记录。备份时先停服务再复制数据目录。

## 命令行

```sh
python -m consensus demo
python -m consensus new examples/decisions/launch.json
python -m consensus list
python -m consensus task ID 产品
python -m consensus submit ID 产品 1 reply.json
python -m consensus show ID
python -m consensus report ID --out review.md
```

把 ID 换成创建时返回的完整 id。下面是一份适用于发布示例首轮的 reply.json。弃权时将 scores 设为 null。第二轮起另填非空 reply 回应上一轮。blocks 用方案名对应阻碍原因。

```json
{
  "scores": {
    "全量发布": {"用户收益": 5, "可回滚性": 1, "交付速度": 5},
    "小范围试用": {"用户收益": 4, "可回滚性": 5, "交付速度": 4},
    "推迟一周": {"用户收益": 2, "可回滚性": 5, "交付速度": 1}
  },
  "reason": "先让常断网的用户试用，同时保留退出路径。",
  "challenge": "试用者能代表所有设备类型吗？",
  "sources": ["E1", "E2"],
  "blocks": {"全量发布": "回滚演练尚未通过"},
  "next_step": "按设备类型邀请用户参加试用。"
}
```

## 接入智能体

将下面的路径改成本机路径，按客户端的 stdio 配置方式接入。此模式只开放 5 个本地工具，由客户端分配评审任务。工作台不会自动登录其他 AI 产品。

```json
{
  "mcpServers": {
    "consensus": {
      "command": "python",
      "args": ["G:/consensus-pipeline/mcp_server.py", "--decisions-only"]
    }
  }
}
```

先用 `start_decision` 创建，再对每位等待中的角色调用 `get_decision_task` 和 `submit_decision`。用 `get_decision` 查看进度，最后用 `decision_report` 导出。省略 `--decisions-only` 会同时开放原有学术工具，包括可能触发付费调用的任务。

## 可选的自动模型评审

通用模式中只有以下 **run** 命令会向模型发送问题、材料和上一轮意见。服务可能收费。运行前配置可信的 Chat Completions 兼容服务。在项目根目录创建不提交的 `profiles.local.json`，将示例模型名和地址改为自己的值。

```json
{
  "default": {"base_url": "http://127.0.0.1:8000/v1", "model": "local-model"},
  "工程": {"base_url": "https://example.org/v1", "model": "review-model", "key_env": "REVIEW_API_KEY"}
}
```

```sh
python -m consensus run ID --profiles profiles.local.json --max-calls 3
```

按角色名分配，其余使用 default。密钥只填到指定环境变量。也可省略 profiles 文件，直接设置 `CONSENSUS_BASE_URL`、`CONSENSUS_MODEL`、`CONSENSUS_API_KEY`。地址默认指向 DeepSeek，使用该域名时密钥默认读取 `DEEPSEEK_API_KEY`。本机服务可不设密钥。通用入口不自动加载 .env。

上限按本次请求次数计算，不限制金额或总 token。顺序调用，当前轮回复相互不可见。断线或格式错误时停止，已成功提交的意见保留，重新运行可从待评角色继续。避免同时为同一角色启动多个付费请求。网页点击刷新同步进度。

## 原学术流程

单独安装 `python -m pip install -r requirements.txt`，配置 `DEEPSEEK_API_KEY` 和可用的 `DEEPSEEK_MODEL`。下列入口可能访问网络并调用付费服务。

```sh
streamlit run app.py
python run_pipeline_v2.py --topic "研究问题" --output-dir v2_run_output/study01
python run_pipeline_v2.py --topic "研究问题" --output-dir v2_run_output/study01 --resume
python run_pipeline_v2.py --topic "研究问题" --output-dir v2_run_output/study01 --rerun-67
```

续跑需要已有配置和文献缓存。最后一条复用部门记录，可从 fulltext_papers/ 补录 PDF 后重跑交叉讨论与报告。默认只记录提前终止信号，启用 `--real-stop` 才真的提前停止。旧版 [DSH 接入说明](harness-integration/README.md) 和 [预设说明](docs/custom_presets.md) 供兼容使用。

v2 的 final_report.md 是初稿。核验按报告文末编号匹配 DOI 或唯一题名，最多处理前 15 段引文语境、20 条拆出的论断。先看 citation_verification.json 的覆盖数和未检查项。覆盖不全或有未通过项时输出 final_report_review.md。只有抽取到的引文语境完整覆盖且拆出的论断全部通过，才写 final_report_validated.md。无可核验论断或核验调用失败会报错。未引用的表述、模型遗漏和全文片段以外的信息仍需核对。examples 下旧学术报告只作历史样例。

## 开发与测试

```sh
python -S -m unittest tests.test_decisions
python -m unittest discover -v
```

第一条只需标准库。全套测试需学术依赖，使用合成材料和本机模拟接口。决策规则在 consensus/engine.py，持久化在 sessions.py，服务接入在 models.py、server.py 和 tools.py，报告在 report.py。

[MIT License](LICENSE)
