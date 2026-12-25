
## ✨ nonebot-plugin-dancefengbot ✨
[![LICENSE](https://img.shields.io/github/license/DanceFengBot/nonebot-plugin-dancefengbot.svg)](./LICENSE)
[![pypi](https://img.shields.io/pypi/v/nonebot-plugin-dancefengbot.svg)](https://pypi.python.org/pypi/nonebot-plugin-dancefengbot)
[![python](https://img.shields.io/badge/python-3.11|3.12|3.13|3.14-blue.svg)](https://www.python.org)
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

插件遵循 NoneBot 插件规范（[数据存储](https://nonebot.dev/docs/best-practice/data-storing)），目录完全由
[`nonebot-plugin-localstore`](https://github.com/nonebot/plugin-localstore) 按你的配置统一管理，
插件不会修改 localstore 的配置，也不会自行设置其环境变量：

- **配置目录**：存放 `ApiKeys.yml`、`Curfew.json`、`OfficialMusicIds.json` 等配置文件；
- **数据目录**：存放 `Images/`、`Fonts/` 等素材以及 `UserTokens.json`；
- **缓存目录**：存放消息中发送的临时图片，每天 0:00 自动清理；
- 首次运行会自动创建目录、默认配置文件和说明文件，**已经存在的文件不会被覆盖**。

目录位置以 localstore 的解析结果为准：默认位于系统用户目录（Windows 为 `%APPDATA%` 等）；
如需放到 bot 运行目录下或自行指定路径，请通过 localstore 的配置项调整。
插件相关及常用的环境变量及 `.env` 示例见下方「环境变量配置（.env）」一节。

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
2. 失败后依次尝试 `gh-proxy.org`、`gh-proxy.com`、`ghproxy.net` 镜像；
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

如果不希望自动下载，可设置环境变量 `DCF_SKIP_ASSETS_DOWNLOAD=1`（写法见「环境变量配置（.env）」）。

### 其它文件

- `UserTokens.json`：登录后自动写入，包含 `accessToken` / `refreshToken`，
  属于敏感数据，请勿公开分享并定期备份；删除它等同于让用户退出登录。
- `UserCommands.json`：预留配置，默认不启用。
- `TokenIds.json`：旧版二维码登录使用，现已废弃，不再读取或生成。

## 🌐 环境变量配置（.env）

环境相关配置统一列在这里。把变量写入 **bot 运行目录下的 `.env`**（或 `.env.{环境名}`、系统环境变量），
每行一个 `KEY=value`，`#` 开头为注释；修改后重启 bot 生效。

### 插件自有环境变量

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `DCF_ADMINS` | `[]` | 额外管理员 QQ 号列表（JSON 数组），与位置无关；NoneBot 的 `SUPERUSERS` 同样生效。不配置时仅 `SUPERUSERS` 中的用户可执行管理员命令。 |
| `DCF_GAODE_API_KEY` | 空 | 高德地图 Web 服务 Key 的兜底配置；`ApiKeys.yml` 中已填写时以文件为准。 |
| `DCF_SKIP_ASSETS_DOWNLOAD` | 未设置（素材缺失时自动下载） | 设为 `1` / `true` / `yes` / `on`（不区分大小写，忽略首尾空白）时跳过图片/字体自动下载。素材已齐全时不影响使用；素材缺失且跳过下载时，文字功能可用，图片功能暂不可用。 |

以上均为可选。旧版的 `DCF_CONFIG_DIR`、`DCF_DATA_DIR`、`DCF_CACHE_DIR`、
`DCF_CONFIG_PATH` 和 `DANCEFENG_LOG_DIR` 均已移除，不再生效；目录请使用下表的 localstore 变量配置。

### 目录环境变量（由 nonebot-plugin-localstore 读取）

以下变量属于 `nonebot-plugin-localstore`，插件不会设置或覆盖它们。配置、数据、缓存三类目录分别解析，
优先级从高到低为：

1. `LOCALSTORE_PLUGIN_*_DIR` 中为本插件单独指定的目录；
2. `LOCALSTORE_*_DIR` 指定的全局基础目录；
3. `LOCALSTORE_USE_CWD=true` 时的运行目录布局；
4. localstore 默认的系统用户目录。

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `LOCALSTORE_USE_CWD` | `false` | 设为 `true` 且未显式指定对应基础目录时，以 bot 运行目录为根：配置在 `<运行目录>/config/`、数据在 `<运行目录>/data/`、缓存在 `<运行目录>/cache/`，本插件再各使用 `nonebot_plugin_dancefengbot/` 子目录。 |
| `LOCALSTORE_CONFIG_DIR` | 未设置（系统用户目录） | 配置目录的全局基础目录，设置后覆盖 `LOCALSTORE_USE_CWD` 的结果；未指定插件专属目录时，本插件实际使用 `<该目录>/nonebot_plugin_dancefengbot/`。 |
| `LOCALSTORE_DATA_DIR` | 未设置（系统用户目录） | 数据目录的全局基础目录，规则同上；本插件实际使用 `<该目录>/nonebot_plugin_dancefengbot/`。 |
| `LOCALSTORE_CACHE_DIR` | 未设置（系统用户目录） | 缓存目录的全局基础目录，规则同上；本插件实际使用 `<该目录>/nonebot_plugin_dancefengbot/`。 |
| `LOCALSTORE_PLUGIN_CONFIG_DIR` | 未设置 | JSON 对象，键为插件 ID、值为该插件的配置目录。本插件 ID 为 `nonebot_plugin_dancefengbot`；匹配时直接使用给定路径，不再追加子目录，且优先于上面前两项。 |
| `LOCALSTORE_PLUGIN_DATA_DIR` | 未设置 | JSON 对象，为本插件单独指定数据目录，格式与优先级同上。 |
| `LOCALSTORE_PLUGIN_CACHE_DIR` | 未设置 | JSON 对象，为本插件单独指定缓存目录，格式与优先级同上。 |

### NoneBot 通用环境变量（按需）

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `SUPERUSERS` | `[]` | NoneBot 超级用户 QQ 号列表（JSON 数组）。列表中的用户在插件内同样视为管理员，可使用管理员命令；当 `Curfew.json` 的 `admin_bypass` 为 `true` 时，管理员可绕过宵禁。 |
| `COMMAND_START` | `["/"]` | NoneBot 命令前缀，本插件的 `on_command` 指令受它影响，建议保留默认值。 |
| `LOG_LEVEL` | `INFO` | NoneBot 日志级别。 |

日志统一使用 NoneBot 的 `logger`，级别由 `LOG_LEVEL` 控制；输出位置、格式完全由用户自己的
NoneBot / loguru 配置决定。插件不会添加、移除或修改任何日志 sink / handler，也不会自行写日志文件。
如需日志落盘或轮转，请在 bot 的 NoneBot 配置中自行设置。

### `.env` 示例

按需取消对应行的注释，路径替换为实际目录：

```dotenv
# ===== 本插件自有 =====
# 跳过图片/字体自动下载（1 / true / yes / on 均视为开启）
# DCF_SKIP_ASSETS_DOWNLOAD=1

# ===== localstore 目录（可选，以下写法可组合）=====
# 写法一：全部放到 bot 运行目录下
# LOCALSTORE_USE_CWD=true

# 写法二：分别指定全局基础目录
# LOCALSTORE_CONFIG_DIR=/path/to/config
# LOCALSTORE_DATA_DIR=/path/to/data
# LOCALSTORE_CACHE_DIR=/path/to/cache

# 写法三：只为本插件单独指定目录（值为 JSON，键是插件 ID）
# LOCALSTORE_PLUGIN_CONFIG_DIR='{"nonebot_plugin_dancefengbot": "/path/to/dancefengbot/config"}'
# LOCALSTORE_PLUGIN_DATA_DIR='{"nonebot_plugin_dancefengbot": "/path/to/dancefengbot/data"}'
# LOCALSTORE_PLUGIN_CACHE_DIR='{"nonebot_plugin_dancefengbot": "/path/to/dancefengbot/cache"}'

# ===== NoneBot 通用（可选）=====
# SUPERUSERS=["123456789"]
# COMMAND_START=["/"]
# LOG_LEVEL=INFO
```

## 🎉 使用
### 指令表
详见https://www.kdocs.cn/l/ccLRaUCuNMX0。
### 🎨 效果图

<br>
<img src="https://raw.githubusercontent.com/DanceFengBot/nonebot-plugin-dancefengbot/refs/heads/master/docs/mydc.png" alt="mydc" style="zoom:90%;" /><img src="https://raw.githubusercontent.com/DanceFengBot/nonebot-plugin-dancefengbot/refs/heads/master/docs/myrt.png" alt="myrt" style="zoom:30%;" />

## 💵 支持我们
本项目为开源项目，接受各种形式的友情捐赠。您的支持将帮助我们持续改进和维护项目

![QRCode](https://github.com/DanceFengBot/nonebot-plugin-dancefengbot/blob/master/docs/qrcode.jpg?raw=true)
