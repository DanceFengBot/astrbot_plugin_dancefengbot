
# AstrBot 版舞小枫

这是从 `DanceFengBot/nonebot-plugin-dancefengbot` 派生的多适配器分支。当前同时支持：

- **NoneBot2**（原版行为，未改动）
- **AstrBot**（新增适配层，见 `main.py`）

## AstrBot 安装

把仓库放到 AstrBot 的 `data/plugins/astrbot_plugin_dancefengbot`，重启后启用。
依赖见 `requirements.txt`，数据保存在 `data/plugin_data/astrbot_plugin_dancefengbot/DcConfig/`。

## 适配原理

上游 v2026.12.11 起业务层全面依赖 NoneBot（`nonebot.logger`、`nonebot_plugin_localstore`），
且 HTTP / 图片 / API 层全部异步。AstrBot 没有这些包，因此：

- `_astrbot_shim.py` 在导入业务模块前注入最小兼容桩，让上游 40+ 文件零改动可复用；
- 桩把 config / data / cache 三个目录都指向 `DcConfig`，旧数据无需搬迁；
- `main.py` 负责把 AstrBot 统一事件翻译成业务层调用（全部 `await`）；
- `__init__.py` 检测到 NoneBot 才加载 `nonebot_entry`，AstrBot 下只当业务库。

## 私聊 / 群聊范围

只有涉及登录凭证与手机号的命令要求私聊：
`#token`、`#token0`、`#setToken0`、`#refresh`、`#clearlogin`、`#save`、`#load`、
`手机号登录`（`验证码登录`）。私聊里这些指令可直接发，不必加 `/`。

其余命令群里照常可用，包括二维码 `登录`、`退出登录`（只删发起者自己的 Token）、
兑换码生成与兑换。放开扫码登录是因为个人开发者拿不到陌生人私聊权限，群里扫码是唯一入口。

QQ 官方 Bot 事件会跳过宵禁与回复延迟；私域平台仍按 `Curfew.json` 执行。

## 封面来源与优先级

插件解析封面地址采用「**官方优先、第三方兜底**」四级策略：

| 优先级 | 来源 | 说明 |
|---|---|---|
| 1 | **官方排行榜缓存** | `GetMusicRankingNew`，免 token，实时覆盖在榜曲目（含新曲），落盘 TTL 24h |
| 2 | **远端封面索引** | `dfb-miscellaneous` 维护，含已下架旧曲 |
| 3 | **官方逐首接口** | `MusicData/GetInfo`，当前 403，官方恢复后自动生效 |
| 4 | **本地补充表** | 见下节，第三兜底 |

前两级都是本地/内存读取，几乎无网络开销。排行榜缓存由后台任务每天刷新一次，
也可用 `#update ranking` 手动触发。

### 封面补充表（CoverSupplements.json）

远端索引与排行榜仍覆盖不到时，可用大枫树工具箱（[wlfmaple.cn](https://wlfmaple.cn/#tools)）补一张本地表：

```
DcConfig/Images/Cover/CoverSupplements.json
```

```bash
# 扫描本地缺封面的 ID
python tools/build_cover_supplements.py --missing
# 指定 ID
python tools/build_cover_supplements.py --ids <歌曲ID1>,<歌曲ID2>
```

管理员也可以发 `#update supplement` 让插件补表。

---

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

![指令一览](docs/commands.png)

**私聊可直接发指令名，群聊建议加 `/`。**

> - **私聊**：`个人信息`、`登录`、`取消登录` —— 私聊消息都是发给机器人的，省掉前缀更顺手
> - **群聊**：`/个人信息`、`/登录`、`/取消登录` —— 群里消息混杂，加 `/` 避免把闲聊误判成指令
>
> 插件对前缀做了宽容处理：`/`、`／` 都会被剥离，带不带都识别。
> AstrBot 的全局唤醒前缀是 `wake_prefix`（默认 `["/"]`）；NoneBot 版由 `COMMAND_START` 控制。

私聊与群聊均支持下表所有指令，例外见下方「仅私聊指令」。

#### 查询类

| 指令 | 别名 | 说明 | 参数 |
|---|---|---|---|
| `/help` | 菜单、帮助 | 显示指令列表 | — |
| `/info` | 个人信息、看看我的、我的信息、我的舞立方、mydc、mywlf | 生成个人信息图 | — |
| `/ratio` | 战力分析、我的战力、查看战力、myrt | 生成战力分析图 | — |
| `/b30` | 战力分析b30、myrtb30 | Best 30 成绩图 | — |
| `/ap30` | 战力分析ap30、myrtap30 | AP 30 成绩图 | — |
| `/分数列表` | — | 全曲分数列表 | — |
| `/歌曲成绩` | 单曲成绩、music | 查询单曲成绩 | 歌曲 ID |
| `/看看你的` | 康康你的 | 查询他人资料 | 舞立方 ID |
| `/myri` | 回复文本项 | 以文本形式输出成绩 | 歌曲 ID |
| `/机台` | 查找、查找舞立方 | 查询某地区机台分布 | 地区名 |
| `/status` | #status | 查看服务器状态 | — |

#### 创作者类

| 指令 | 别名 | 说明 | 参数 |
|---|---|---|---|
| `/创作者信息` | 我的创作者信息、谱师信息、maker、makerinfo | 查看创作者信息 | — |
| `/我的自制谱` | 我的作品、自制谱列表、mypublish | 列出自己发布的谱面 | — |
| `/生成兑换码` | 批量生成兑换码、gencode | 为自己的谱面生成兑换码 | 歌曲ID [数量] |
| `/全家桶` | 兑换码全家桶、自制谱全家桶、familycode | 一次性生成全部谱面兑换码 | — |

#### 登录类

| 指令 | 别名 | 说明 | 参数 |
|---|---|---|---|
| `/登录` | 舞立方登录、qr登录 | 扫码登录（群聊可用） | — |
| `/手机号登录` | 验证码登录 | 短信验证码登录（**仅私聊**） | 手机号 |
| `/取消登录` | — | 取消进行中的登录（群聊可用） | — |
| `/退出登录` | #logout | 退出当前登录 | — |

> 登录会话最长等待 5 分钟。`/手机号登录` 需要先输入图形验证码，再输入短信码；中途发送 `/取消` 可退出。

#### 兑换

发送 **15 位纯字母数字** 会被识别为兑换码并自动兑换：

```
/ABC123def456XYZ
```

#### 管理员指令

需在插件配置的 `admins` 列表中才会生效。以 `#` 开头是为了与用户指令区分，
前缀规则同上：私聊可直接发 `#update ranking`，群聊用 `/#update ranking`。

| 指令 | 别名 | 说明 | 参数 |
|---|---|---|---|
| `#update` | 更新封面 | 更新封面清单与素材 | `official` / `ranking` / `supplement` / `force` |
| `#setToken0` | #settoken0 | 设置默认 Token | `AccessToken RefreshToken` |
| `#load` | — | 重新读取 Token 文件 | — |
| `#save` | — | 保存当前 Token 到文件 | — |
| `#token` | — | 查看当前 Token 状态 | — |
| `#token0` | — | 查看默认 Token 状态 | — |
| `#refresh` | — | 刷新 Token | — |
| `#clearlogin` | — | 清除登录状态 | — |

`#update` 的参数含义：

- `official` —— 更新官谱 ID 列表
- `ranking` —— 拉取官方排行榜封面清单（约 53 页，耗时约 1 分钟）
- `supplement` —— 生成缺失封面的补充表
- `force` —— 强制重新下载全部封面

不带参数时只补本地缺失的封面。

#### 仅私聊指令

以下指令涉及账号凭证或 Token 操作，**在群聊中发送会被拒绝**（私聊可直接发，不必加 `/`）：

```
手机号登录、验证码登录、#token、#token0、#setToken0、
#refresh、#clearlogin、#save、#load
```

扫码登录（`/登录`）、取消登录（`/取消登录`）、兑换码功能**在群聊中可正常使用**。

> 更详细的图文说明见 <https://www.kdocs.cn/l/ccLRaUCuNMX0>。

### 🎨 效果图

<br>
<img src="https://raw.githubusercontent.com/DanceFengBot/nonebot-plugin-dancefengbot/refs/heads/master/docs/mydc.png" alt="mydc" style="zoom:90%;" /><img src="https://raw.githubusercontent.com/DanceFengBot/nonebot-plugin-dancefengbot/refs/heads/master/docs/myrt.png" alt="myrt" style="zoom:30%;" />

## 💵 支持我们
本项目为开源项目，接受各种形式的友情捐赠。您的支持将帮助我们持续改进和维护项目

![QRCode](https://github.com/DanceFengBot/nonebot-plugin-dancefengbot/blob/master/docs/qrcode.jpg?raw=true)
