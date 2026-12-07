# Edition Switchyard · 手册换版校对台

[English](README.md) · [公开操作实录](https://master-626.github.io/edition-switchyard/watch.html) · [桌面、窄屏、键盘与静态回退实测](docs/visual-acceptance.md) · [安装包](https://github.com/Master-626/edition-switchyard/releases/latest)

![真实工作台](docs/media/cover.png)

**链接返回 200，不代表读者到对了地方。** 对照旧版与候选版的静态文档 ZIP，按团队独立编写的约定，检查版本切换、语言切换、文章和段落目标。读者从法语 LTS 离开后，是去了指定的新版本法语文章，还是到了同名的英语文章？目标条目尚未翻译时，是否明确允许退到该版自己的首页？

### 用示例做一次交付

下载 Release 中的 wheel 和 SHA256SUMS，用 `Get-FileHash` 或 `sha256sum` 核验，在 Python 3.11 及以上的独立虚拟环境执行：

```sh
python -m pip install --no-index --no-deps ./edition_switchyard-0.1.0-py3-none-any.whl
edition-switchyard -w reader-workbench demo
edition-switchyard -w reader-workbench serve --port 8769
```

打开 http://127.0.0.1:8769/ 。样例的 7 条读者路径中，候选版错了 4 条：跳错语言、跳到不存在的段落、缺少返回 LTS 的按钮、页头语言替代项指向错版。另有一条法语首页回落是合同明确允许的，不应算错。勾选三项能确定目标的 href 修订，导出新 ZIP 和报告后，会留下 **1 项**待作者补按钮；工具不会替你编造这个控件。另行导入补全的 corrected.zip 后 7 项全部通过，原始记录不会变绿。

展开路径对照可逐段核实“版本 → 语言 → 文章 → 锚点”；减少动态模式使用同一份静态文字，不靠颜色或动画才看得出故障。键盘选中非首项并按 Enter 后，焦点保留在该项，继续按 Tab 可以顺序进入下一项。

### CLI 与独立验收

```sh
edition-switchyard fixtures harbor-inputs
edition-switchyard -w reader-workbench compare harbor-inputs/old.zip harbor-inputs/new.zip harbor-inputs/contract.json
edition-switchyard -w reader-workbench routes --only failed
edition-switchyard -w reader-workbench gate
```

门禁 0 表示该次输入全部通过，3 表示尚有不符，2 表示无效输入或操作。用审计 ID 配合 `select`、`export`、`save` 得到新归档与工作记录；收件方通过 `verify-patch` 用原始材料重算，不需要共享审核目录。输入 ZIP 不被替换，导出也不覆盖同名文件。

如需在 CI 中要求导出的修复全部通过，可执行：

```sh
edition-switchyard verify-patch harbor-inputs/old.zip harbor-inputs/new.zip harbor-inputs/contract.json repaired.zip report.json --require-pass
```

其中 `repaired.zip` 和 `report.json` 是 `export`、`save` 得到的成对文件。新参数先验证归档与报告，再依据重新计算的结果判断：全部通过返回 `0`，仍有未通过路径返回 `3`，输入或证据无效返回 `2`。不加 `--require-pass` 时保留原有行为：真实有效的部分修复也返回 `0`。两种模式的 JSON 格式一致，`valid: true` 表示交付证据有效，不表示所有路径已经通过；请同时查看 `counts.remaining`。

契约中的 HTTPS 默认端口 `443`、HTTP 默认端口 `80` 与省略端口时等价；不同协议、主机或实际端口仍不可跨越，超出范围的端口会被拒绝。原始 `gate` 继续检查指定审计的候选构建，导出不会替换原审计。

### 开发与离线测试

在 Python 3.11+ 虚拟环境中，从仓库根目录运行：

```sh
python -m pip install --require-hashes -r requirements-build.lock
python -m pip install --no-build-isolation -e ".[dev]"
ruff check .
pytest
python examples/verify_handoff.py
```

`dev` 声明了固定版本的 pytest 与 Ruff，没有新增运行时依赖。安装依赖后，pytest 使用本地生成的样例、临时目录和回环 HTTP 服务运行，不需要外网、浏览器或演示媒体。原有 unittest 测试保留；pytest 额外执行参数化的来源与端口回归测试。CI 在 Ubuntu/Python 3.11、Windows/Python 3.12 执行检查，并保留 Linux 的 Chromium 验收。完整输入格式与工作流程见 [English README](README.md)。

源码包的 `examples/verify_handoff.py` 对旧版、候选、部分修正、完整修正 4 个样例分别检查实际 HTTP 页面与目标段落；加 `--browser` 可用 Chromium 验证真实点击。在实际业务中不运行导入站点的脚本，不探测外网，不模拟 SPA 或 CDN。请参阅[契约与范围](docs/architecture.md)及[隐私说明](SECURITY.md)。MIT，开发使用 AI 辅助；演示媒体来自实机操作。
