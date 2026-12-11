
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
`手机号登录`（`验证码登录`）。

其余命令群里照常可用，包括二维码 `登录`、`退出登录`（只删发起者自己的 Token）、
兑换码生成与兑换。放开扫码登录是因为个人开发者拿不到陌生人私聊权限，群里扫码是唯一入口。

QQ 官方 Bot 事件会跳过宵禁与回复延迟；私域平台仍按 `Curfew.json` 执行。

## 封面补充表（CoverSupplements.json）

远端封面索引只覆盖部分曲目，新曲、下架曲与部分非官谱查不到地址，官方接口有时还会 403。
这类缺口用大枫树工具箱（[wlfmaple.cn](https://wlfmaple.cn/#tools)）补一张本地表：

```
DcConfig/Images/Cover/CoverSupplements.json
```

插件解析封面地址的优先级：**远端索引 → 本地补充表 → 官方接口**。

```bash
# 扫描本地缺封面的 ID
python tools/build_cover_supplements.py --missing
# 指定 ID
python tools/build_cover_supplements.py --ids 13965,23681,202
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

插件遵循 NoneBot 插件规范，目录由
[`nonebot-plugin-localstore`](https://github.com/nonebot/plugin-localstore) 统一管理：

- **配置目录**：配置文件（默认位于系统用户目录，可用 `DCF_CONFIG_DIR` 覆盖）；
- **数据目录**：`Images/`、`Fonts/` 等素材（可用 `DCF_DATA_DIR` 覆盖）；
- **缓存目录**：消息中发送的临时图片（可用 `DCF_CACHE_DIR` 覆盖），每天 0:00 自动清理；
- 首次运行会自动创建目录、默认配置文件和说明文件，**已经存在的文件不会被覆盖**；
- 设置 `LOCALSTORE_USE_CWD=true` 可让 localstore 把目录放到项目目录下。

### 配置文件一览

| 文件 / 目录 | 位置 | 必填 | 默认值 | 说明 |
| --- | --- | :---: | --- | --- |
| `ApiKeys.yml` | 配置目录 | 否 | 空密钥 | 腾讯 OCR、高德地图 Key |
| `Curfew.json` | 配置目录 | 否 | 23:00–07:00 宵禁，延迟 3–4 秒 | 宵禁时段与回复延迟 |
| `OfficialMusicIds.json` | 配置目录 | 否（推荐） | `[]` | 官谱 ID 列表，可用 `#update all` 更新 |
| `UserTokens.json` | 配置目录 | 否（自动生成） | `{}` | 用户登录 Token，登录后自动写入 |
| `UserCommands.json` | 配置目录 | 否 | `{}` | 预留配置 |
| `Images/`、`Fonts/` | 数据目录 | 图片功能必填 | 自动下载 | 图片素材与字体 |
| `cache/` | 缓存目录 | 否（自动生成） | 空目录 | 图片缓存 |

### `ApiKeys.yml`

用于二维码识别和「查找舞立方」机台查询，**选填**；不填写不影响机器人启动，
只影响对应功能。

```yaml
# 腾讯 OCR SDK 密钥（二维码识别等功能需要）
tencentScannerKeys:
  secretId: ""
  secretKey: ""

# 高德地图 Web 服务 Key（「查找机台」需要）
gaodeMapKeys:
  apiKey: ""
```

| 字段 | 必填 | 默认值 | 说明 |
| --- | :---: | --- | --- |
| `tencentScannerKeys.secretId` | 否 | 空 | 腾讯云 SecretId |
| `tencentScannerKeys.secretKey` | 否 | 空 | 腾讯云 SecretKey |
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

首次运行检测到关键素材缺失时，会自动下载
[`DanceFengBot/dfb-miscellaneous`](https://github.com/DanceFengBot/dfb-miscellaneous)
的 ZIP：

1. 先尝试 GitHub 直连；
2. 失败后依次尝试 `ghfast.top`、`gh-proxy.com`、`ghproxy.net` 镜像；
3. 只解压 `Fonts/`、`Images/`，不覆盖已有文件；
4. 素材约 80 MB，日志每 10 MB 输出一次下载进度。

全部下载源失败时，日志会输出每个源的具体错误，并在数据目录生成
`ASSETS_DOWNLOAD_FAILED.txt`，其中包含手动下载步骤；机器人仍可启动，
文字功能可用，图片功能暂不可用。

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
| `DCF_CONFIG_DIR` | localstore 配置目录 | 覆盖配置文件目录 |
| `DCF_DATA_DIR` | localstore 数据目录 | 覆盖图片/字体数据目录 |
| `DCF_CACHE_DIR` | localstore 缓存目录 | 覆盖图片缓存目录 |
| `DCF_CONFIG_PATH` | 未设置 | 旧版变量，等价于 `DCF_CONFIG_DIR`（已弃用） |
| `DCF_SKIP_ASSETS_DOWNLOAD` | 未设置 | 设为 `1` / `true` 时跳过图片/字体自动下载 |

日志统一使用 NoneBot 的 `logger`，级别由 NoneBot 的 `LOG_LEVEL` 等配置控制，
插件不会再自行添加日志文件或修改日志输出。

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
