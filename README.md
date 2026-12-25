
## ✨ nonebot-plugin-dancefengbot ✨
[![LICENSE](https://img.shields.io/github/license/DanceFengBot/nonebot-plugin-dancefengbot.svg)](./LICENSE)
[![pypi](https://img.shields.io/pypi/v/nonebot-plugin-dancefengbot.svg)](https://pypi.python.org/pypi/nonebot-plugin-dancefengbot)
[![python](https://img.shields.io/badge/python-3.10|3.11|3.12|3.13-blue.svg)](https://www.python.org)
[![uv](https://img.shields.io/badge/package%20manager-uv-black?style=flat-square&logo=uv)](https://github.com/astral-sh/uv)
[![ruff](https://img.shields.io/badge/code%20style-ruff-black?style=flat-square&logo=ruff)](https://github.com/astral-sh/ruff)
[![pre-commit](https://results.pre-commit.ci/badge/github/DanceFengBot/nonebot-plugin-dancefengbot/master.svg)](https://results.pre-commit.ci/latest/github/DanceFengBot/nonebot-plugin-dancefengbot/master)



## 📖 介绍

为舞立方玩家提供高效便捷的数据查询服务

## 💿 安装

<details open>
<summary>使用 nb-cli 安装</summary>
在 nonebot2 项目的根目录下打开命令行, 输入以下指令即可安装

    nb plugin install nonebot-plugin-dancefengbot --upgrade
使用 **pypi** 源安装

    nb plugin install nonebot-plugin-dancefengbot --upgrade -i "https://pypi.org/simple"
使用**清华源**安装

    nb plugin install nonebot-plugin-dancefengbot --upgrade -i "https://pypi.tuna.tsinghua.edu.cn/simple"


</details>

<details>
<summary>使用包管理器安装</summary>
在 nonebot2 项目的插件目录下, 打开命令行, 根据你使用的包管理器, 输入相应的安装命令

<details open>
<summary>uv</summary>

    uv add nonebot-plugin-dancefengbot
安装仓库 master 分支

    uv add git+https://github.com/DanceFengBot/nonebot-plugin-dancefengbot@master
</details>

<details>
<summary>pdm</summary>

    pdm add nonebot-plugin-dancefengbot
安装仓库 master 分支

    pdm add git+https://github.com/DanceFengBot/nonebot-plugin-dancefengbot@master
</details>
<details>
<summary>poetry</summary>

    poetry add nonebot-plugin-dancefengbot
安装仓库 master 分支

    poetry add git+https://github.com/DanceFengBot/nonebot-plugin-dancefengbot@master
</details>

打开 nonebot2 项目根目录下的 `pyproject.toml` 文件, 在 `[tool.nonebot]` 部分追加写入

    plugins = ["nonebot_plugin_dancefengbot"]

</details>

<details>
<summary>使用 nbr 安装(使用 uv 管理依赖可用)</summary>

[nbr](https://github.com/fllesser/nbr) 是一个基于 uv 的 nb-cli，可以方便地管理 nonebot2

    nbr plugin install nonebot-plugin-dancefengbot
使用 **pypi** 源安装

    nbr plugin install nonebot-plugin-dancefengbot -i "https://pypi.org/simple"
使用**清华源**安装

    nbr plugin install nonebot-plugin-dancefengbot -i "https://pypi.tuna.tsinghua.edu.cn/simple"

</details>


## ⚙️ 配置

插件遵循 NoneBot 插件规范（[数据存储](https://nonebot.dev/docs/best-practice/data-storing)），目录由
[`nonebot-plugin-localstore`](https://github.com/nonebot/plugin-localstore) 统一管理，并默认采用
`LOCALSTORE_USE_CWD=true` 的运行目录模式（不再放到 Windows 的 `%APPDATA%` 等用户目录）：

- **配置目录**：`<bot 运行目录>/config/nonebot_plugin_dancefengbot/`（可用 `DCF_CONFIG_DIR` 覆盖）；
- **数据目录**：`<bot 运行目录>/data/nonebot_plugin_dancefengbot/`，存放 `Images/`、`Fonts/` 等素材（可用 `DCF_DATA_DIR` 覆盖）；
- **缓存目录**：`<bot 运行目录>/cache/nonebot_plugin_dancefengbot/`，存放消息中发送的临时图片（可用 `DCF_CACHE_DIR` 覆盖），每天 0:00 自动清理；
- 首次运行会自动创建目录、默认配置文件和说明文件，**已经存在的文件不会被覆盖**；
- 如果显式配置了 `LOCALSTORE_USE_CWD=false` 或 `LOCALSTORE_CONFIG_DIR` / `LOCALSTORE_DATA_DIR` / `LOCALSTORE_CACHE_DIR` 等 localstore 选项，则以你的配置为准。

### 配置文件一览

| 文件 / 目录 | 位置 | 必填 | 默认值 | 说明 |
| --- | --- | :---: | --- | --- |
| `ApiKeys.yml` | 配置目录 | 否 | 空密钥 | 高德地图 Key |
| `Curfew.json` | 配置目录 | 否 | 23:00–07:00 宵禁，延迟 3–4 秒 | 宵禁时段与回复延迟 |
| `OfficialMusicIds.json` | 配置目录 | 否（推荐） | `[]` | 官谱 ID 列表，可用 `#update all` 更新 |
| `UserTokens.json` | 配置目录 | 否（自动生成） | `{}` | 用户登录 Token，登录后自动写入 |
| `UserCommands.json` | 配置目录 | 否 | `{}` | 预留配置 |
| `Images/`、`Fonts/` | 数据目录 | 图片功能必填 | 自动下载 | 图片素材与字体 |
| `cache/` | 缓存目录 | 否（自动生成） | 空目录 | 图片缓存 |

### `ApiKeys.yml`

用于「查找舞立方」机台查询，**选填**；不填写不影响机器人启动，只影响机台查询。

```yaml
# 高德地图 Web 服务 Key（「查找机台」需要）
gaodeMapKeys:
  apiKey: ""
```

| 字段 | 必填 | 默认值 | 说明 |
| --- | :---: | --- | --- |
| `gaodeMapKeys.apiKey` | 否 | 空 | 高德地图 Web 服务 Key |

### `Curfew.json`

控制宵禁时段和每条指令开始前的随机延迟，**选填**；文件缺失或损坏时使用默认值。
修改后会自动重新加载，无需重启。

```json
{
  "enabled": true,
  "ranges": [
    { "start": "23:00", "end": "07:00" }
  ],
  "delay": { "min": 3.0, "max": 4.0 },
  "admin_bypass": true
}
```

| 字段 | 必填 | 默认值 | 说明 |
| --- | :---: | --- | --- |
| `enabled` | 否 | `true` | 是否启用宵禁与延迟 |
| `ranges` | 否 | `23:00–07:00` | 不回复消息的时段，支持跨天和多段；空数组表示不宵禁 |
| `delay.min` | 否 | `3.0` | 随机延迟下限（秒） |
| `delay.max` | 否 | `4.0` | 随机延迟上限（秒），最大生效 120 秒 |
| `admin_bypass` | 否 | `true` | 管理员在宵禁时段是否仍可使用命令 |

### `OfficialMusicIds.json`

舞立方官谱 `MusicID` 的 JSON 数组，默认 `[]`。为空时所有歌曲都会被当作非官谱，
「自制」标记可能不准确。管理员可发送以下命令重新拉取：

```text
#update official
#update all
```

### 图片与字体素材

首次运行检测到素材缺失时，会自动下载
[`DanceFengBot/dfb-miscellaneous`](https://github.com/DanceFengBot/dfb-miscellaneous)
的 ZIP：

1. 先尝试 GitHub 直连；
2. 失败后依次尝试 `ghfast.top`、`gh-proxy.org`、`gh-proxy.com`、`ghproxy.net` 镜像；
3. 只解压 `Fonts/`、`Images/` 到数据目录，跳过越界/非法条目，不覆盖已有非空文件；
   本地零字节文件视为上次中断的残留，会用压缩包内的版本自动修复；
4. 素材约 80 MB，日志每 10 MB 输出一次下载进度，解压采用临时文件 + 原子替换，
   单个文件失败不影响其余素材；
5. 下载完成后按内置清单校验 49 个素材文件（`Fonts/` 下 6 个字体、`Images/` 下
   43 个图片/字体素材）是否齐全且非空，缺失或为空时继续尝试下一个源。

全部下载源失败时，日志会输出每个源的具体错误，并在数据目录生成
`ASSETS_DOWNLOAD_FAILED.txt`，其中只列出**当前仍缺失**的素材和手动下载步骤；
机器人仍可启动，文字功能可用，图片功能暂不可用。之后某次启动素材校验通过时，
这份失败说明和残留的 `.assets-download-*.zip` 临时包会被自动清理。

如果不希望自动下载，可设置：

```bash
export DCF_SKIP_ASSETS_DOWNLOAD=1
```

### 其它文件

- `UserTokens.json`：登录后自动写入，包含 `accessToken` / `refreshToken`，
  属于敏感数据，请勿公开分享并定期备份；删除它等同于让用户退出登录。
- `UserCommands.json`：预留配置，默认不启用。
- `TokenIds.json`：旧版二维码登录使用，现已废弃，不再读取或生成。

### 环境变量

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `DCF_CONFIG_DIR` | `<运行目录>/config/nonebot_plugin_dancefengbot` | 覆盖配置文件目录 |
| `DCF_DATA_DIR` | `<运行目录>/data/nonebot_plugin_dancefengbot` | 覆盖图片/字体数据目录 |
| `DCF_CACHE_DIR` | `<运行目录>/cache/nonebot_plugin_dancefengbot` | 覆盖图片缓存目录 |
| `DCF_CONFIG_PATH` | 未设置 | 旧版变量，等价于 `DCF_CONFIG_DIR`（已弃用） |
| `DCF_SKIP_ASSETS_DOWNLOAD` | 未设置 | 设为 `1` / `true` 时跳过图片/字体自动下载 |
| `DANCEFENG_LOG_DIR` | `<数据目录>/logs` | 日志文件目录，设为 `0` / `false` / `off` 关闭文件日志 |

日志统一使用 NoneBot 的 `logger`，级别由 NoneBot 的 `LOG_LEVEL` 等配置控制，
控制台输出保持 NoneBot 默认行为。插件会在 NoneBot 的 loguru logger 上追加一个文件 sink，
把日志按日期写入 **`<运行目录>/data/nonebot_plugin_dancefengbot/logs/YYYY-MM-DD.log`**
（UTF-8 编码，每天 0 点轮转，自动清理 30 天前的旧日志）；可用环境变量 `DANCEFENG_LOG_DIR`
指定其它目录，设为 `0` / `false` / `off` 可关闭文件日志。

### NoneBot 配置

- `SUPERUSERS`：管理员 QQ 号列表，插件管理员命令会识别该配置；
- `COMMAND_START`：命令前缀，建议保留默认值。

## 🎉 使用
### 指令表
详见https://www.kdocs.cn/l/ccLRaUCuNMX0。
### 🎨 效果图

<br>
<img src="https://raw.githubusercontent.com/DanceFengBot/nonebot-plugin-dancefengbot/refs/heads/master/docs/mydc.png" alt="mydc" style="zoom:90%;" /><img src="https://raw.githubusercontent.com/DanceFengBot/nonebot-plugin-dancefengbot/refs/heads/master/docs/myrt.png" alt="myrt" style="zoom:30%;" />

## 💵 支持我们
本项目为开源项目，接受各种形式的友情捐赠。您的支持将帮助我们持续改进和维护项目

![QRCode](https://github.com/DanceFengBot/nonebot-plugin-dancefengbot/blob/master/docs/qrcode.jpg?raw=true)
