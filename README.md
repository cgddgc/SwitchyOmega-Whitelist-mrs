# SwitchyOmega Whitelist MRS

这个仓库把 SwitchyOmega/ZeroOmega 的白名单规则转换为 Mihomo 可直接使用的 `mrs` rule-provider 文件。

上游源：`https://raw.githubusercontent.com/entr0pia/SwitchyOmega-Whitelist/master/white-list.sorl`

## 生成文件

GitHub Actions 会在推送、手动触发或每日定时运行时生成并提交以下文件：

- `dist/sorl-white-domain.txt`
- `dist/sorl-white-ip.txt`
- `dist/sorl-white-domain.mrs`
- `dist/sorl-white-ip.mrs`
- `dist/summary.json`

最近一次本地评估规模约为：域名规则 `112955` 行，IP 规则折叠后 `4` 段，domain `mrs` 约 `521579` 字节，IP `mrs` 约 `75` 字节。实际数值以上游更新后的 `dist/summary.json` 为准。

## Mihomo 配置示例

把 `<OWNER>`、`<BRANCH>` 替换为你推送后的 GitHub 用户名/组织名和分支名，例如 `main`。

```yaml
rule-providers:
  sorl-white-domain:
    type: http
    behavior: domain
    format: mrs
    url: https://raw.githubusercontent.com/<OWNER>/SwitchyOmega-Whitelist-mrs/<BRANCH>/dist/sorl-white-domain.mrs
    path: ./rule-providers/sorl-white-domain.mrs
    interval: 86400

  sorl-white-ip:
    type: http
    behavior: ipcidr
    format: mrs
    url: https://raw.githubusercontent.com/<OWNER>/SwitchyOmega-Whitelist-mrs/<BRANCH>/dist/sorl-white-ip.mrs
    path: ./rule-providers/sorl-white-ip.mrs
    interval: 86400
```

规则示例：

```yaml
rules:
  - RULE-SET,sorl-white-domain,DIRECT
  - RULE-SET,sorl-white-ip,DIRECT,no-resolve
```

如果用于独立监听端口，可以在你的本地 Mihomo 配置里结合 `IN-NAME` 和兜底出口组使用；本仓库只负责远程规则集生成，不修改 Clash Party 本地配置。

## 本地生成

生成 text 规则：

```powershell
python scripts/convert_sorl.py --output-dir dist --fail-on-unsupported
```

用 Mihomo 生成 `mrs`：

```powershell
mihomo convert-ruleset domain text dist/sorl-white-domain.txt dist/sorl-white-domain.mrs
mihomo convert-ruleset ipcidr text dist/sorl-white-ip.txt dist/sorl-white-ip.mrs
```

运行测试：

```powershell
python -m unittest discover -s tests -v
```

## GitHub Actions

`.github/workflows/update-mrs.yml` 支持：

- `push` 触发；忽略 `dist/**`，避免 workflow 自己提交产物后循环触发
- `workflow_dispatch` 手动触发
- 每天 UTC `03:00` 定时触发

流程会执行：

1. 安装 Python。
2. 运行标准库 `unittest` 测试。
3. 下载上游 `white-list.sorl` 并生成 text 规则。
4. 下载固定版本 Mihomo `v1.19.24`，校验 SHA256。
5. 执行 `convert-ruleset` 生成 `mrs`。
6. 校验产物非空和规则规模。
7. 通过独立提交 job 仅在 `dist/` 产物发生变化时提交；生成 job 默认只有 `contents: read` 权限，提交 job 才使用 `contents: write`。

不需要用户 secrets。仓库默认的 `GITHUB_TOKEN` 需要具备 `contents: write` 权限；如果远端分支保护禁止 Actions 写入，自动提交会失败，需要在仓库设置中允许 workflow 写入或改用手动发布方式。生成 job 默认只有 `contents: read`，提交 job 才使用 `contents: write`。

## 不支持规则策略

转换脚本只接受：

- 空行、`;`、`#`、`[section]` 行：跳过
- `*.example.com`：转换为 `.example.com`
- `example.com`：转换为 `example.com`
- `10.*.*.*` 这类从左到右连续通配的 IPv4：转换为 CIDR

发现不支持的 SwitchyOmega 条件时，`--fail-on-unsupported` 会让生成失败，并在 `summary.json` 中记录前置排查信息。这是为了避免静默生成不完整规则。
