
# AstrBot 版舞小枫

这是从 `DanceFengBot/nonebot-plugin-dancefengbot` 派生的多适配器分支。当前增加 AstrBot 入口，保留原 NoneBot2 + OneBot V11 实现；后续将继续增加 QQ 官方机器人适配。AstrBot 将本仓库放入 `data/plugins/astrbot_plugin_dancefengbot`，重启后启用。依赖见 `requirements.txt`，数据保存在 `data/plugin_data/astrbot_plugin_dancefengbot/DcConfig/`。

在插件配置中设置 `admins` 为管理员用户 ID。`platform_instance` 可限制插件只响应一个平台实例；留空=全部实例，填写 AstrBot 后台「机器人」列表里的平台实例 ID（不是 appid）。如果已用 `per_platform` 按实例配置，请留空。AstrBot 入口通过统一消息事件处理，不依赖具体消息平台，后续适配器沿用该入口即可。当前提供二维码与手机号登录、机台查询、个人信息、战力图、分数列表、单曲成绩、创作者信息/作品列表/兑换码生成、兑换码兑换、Token 管理、官谱和封面更新及宵禁/延迟配置。首次缺少图片/字体素材时不会自动下载，需将素材放入 `DcConfig/Images/` 与 `DcConfig/Fonts/`。登录流程可发送“取消”退出。

AstrBot 管理员列表使用 AstrBot 统一用户 ID。命令分发不依赖平台适配器名称或固定机器人实例。

**私聊 / 群聊范围**：只有涉及登录凭证与手机号的命令要求私聊——`#token`、`#token0`、`#setToken0`、`#refresh`、`#clearlogin`、`#save`、`#load`、`手机号登录`（`验证码登录`）。其余命令在群里照常使用，包括二维码 `登录`、`退出登录`（只删除发起者自己的 Token）、兑换码生成与兑换。之所以放开扫码登录，是因为个人开发者拿不到陌生人私聊权限，群里扫码是唯一入口。

QQ 官方 Bot 适配：可在私聊或群聊发送“登录”发起二维码登录，扫码后 Token 绑定发起事件的 sender ID；同一会话中可继续使用，取消发送“取消登录”。官方平台事件跳过宵禁与回复延迟，私域平台仍按 `Curfew.json` 配置执行。

原 NoneBot2 版本说明与源码仍保留在下文及 `src/nonebot_plugin_dancefengbot/`。

## 原 NoneBot2 安装说明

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

插件的主要配置不在 `.env` 中，而是在机器人**运行目录**下的 `DcConfig/` 目录：

- 默认路径：启动机器人时当前工作目录下的 `DcConfig/`；
- 首次运行会自动创建目录、默认配置文件和 `DcConfig/README.md`；
- **已经存在的文件不会被覆盖**，可直接修改；
- 可以通过环境变量 `DCF_CONFIG_PATH` 指定其它目录。

### 配置文件一览

| 文件 / 目录 | 必填 | 默认值 | 说明 |
| --- | :---: | --- | --- |
| `ApiKeys.yml` | 否 | 空密钥 | 腾讯 OCR、高德地图 Key |
| `Curfew.json` | 否 | 23:00–07:00 宵禁，延迟 3–4 秒 | 宵禁时段与回复延迟 |
| `OfficialMusicIds.json` | 否（推荐） | `[]` | 官谱 ID 列表，可用 `#update all` 更新 |
| `UserTokens.json` | 否（自动生成） | `{}` | 用户登录 Token，登录后自动写入 |
| `UserCommands.json` | 否 | `{}` | 预留配置 |
| `Images/`、`Fonts/` | 图片功能必填 | 自动下载 | 图片素材与字体 |
| `cache/` | 否（自动生成） | 空目录 | 图片缓存 |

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

全部下载源失败时，日志会输出每个源的具体错误，并生成
`DcConfig/ASSETS_DOWNLOAD_FAILED.txt`，其中包含手动下载步骤；机器人仍可启动，
文字功能可用，图片功能暂不可用。

如果不希望自动下载，可设置：

```bash
export DCF_SKIP_ASSETS_DOWNLOAD=1
```

### 封面补充表（CoverSupplements.json）

远端封面索引（`dfb-miscellaneous` 的 `CoverData.json`）只覆盖一部分曲目，
新曲、下架曲和部分非官谱查不到地址；舞立方官方 `MusicData/GetInfo` 对其中一些
还会返回 403。这类缺口用大枫树工具箱（[wlfmaple.cn](https://wlfmaple.cn/#tools)）
的官方封面接口补一张本地表：

```
DcConfig/Images/Cover/CoverSupplements.json
```

格式与 `CoverData` 一致：`[{"MusicID": 13965, "CoverURL": "https://..."}]`。
插件解析封面地址的优先级为：

1. 远端索引（官谱会合并本地 `CoverData`）
2. **本地补充表 `CoverSupplements.json`**
3. 舞立方官方接口

生成方式二选一：

```bash
# 扫描本地缺封面的 ID（官谱列表 + 各索引登记过的 id）
python tools/build_cover_supplements.py --missing

# 指定 ID
python tools/build_cover_supplements.py --ids 13965,23681,202
```

管理员也可以在机器人里发 `#update supplement`，插件会用同一套查询补表
（只处理本地已登记但缺图的 ID，避免一次打几百个外部请求）。

补充表只存「地址」，不存图片本身；图片仍在
`Images/Cover/OfficialImage` 与 `CustomImage` 下。

### 其它文件

- `UserTokens.json`：登录后自动写入，包含 `accessToken` / `refreshToken`，
  属于敏感数据，请勿公开分享并定期备份；删除它等同于让用户退出登录。
- `UserCommands.json`：预留配置，默认不启用。
- `TokenIds.json`：旧版二维码登录使用，现已废弃，不再读取或生成。
- `Images/Cover/CoverSupplements.json`：封面本地补充表，见上一节。

### 环境变量

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `DCF_CONFIG_PATH` | `./DcConfig` | 指定 DcConfig 目录 |
| `DCF_SKIP_ASSETS_DOWNLOAD` | 未设置 | 设为 `1` / `true` 时跳过图片/字体自动下载 |
| `DANCEFENG_DEBUG` | 启用 | 设为 `0` 关闭插件调试输出 |
| `DANCEFENG_LOG_LEVEL` | `DEBUG` | 插件控制台日志级别 |
| `DANCEFENG_LOG_DIR` | `./logs` | 日志目录；设为 `0` 关闭文件日志 |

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
