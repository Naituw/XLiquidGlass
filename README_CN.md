# XLiquidGlass

[English](README.md) | 简体中文

无需越狱、无需重签侧载、不影响 Apple App Attest 登录校验，在 **App Store 官方版 X（12.49+）** 上开启 **Liquid Glass** 界面与 **iPhone Duo 竖向侧边栏 UI**。

> [!WARNING]
> **操作前必读 — 影响范围提示**
>
> 本方案通过修改单应用备份（`.imazingapp`）仅改动 X 的沙盒配置，但恢复阶段底层仍会触发 iOS 系统备份恢复流程（`mobilebackup2`），整体操作较重，请充分评估后再执行：
> - **所有 App 会变为未下载状态并重新下载**：恢复完成重启后，虽然单应用恢复本身耗时较短且应用数据会保留，但**设备上所有已安装的 App 都会重置为未下载状态，并从 App Store 自动重新下载**。请预留充足时间与 Wi-Fi 带宽；若设备上有已下架或跨区 Apple ID 安装的 App，请格外谨慎。
> - **首次导出耗时较长**：受限于 `mobilebackup2` 协议，首次导出单个 App 数据时 iMazing 需先完成一次全机备份（强烈建议使用 USB 3 / 10 Gbps 数据线直连）。
> - **需临时关闭「查找」并重启**：恢复前须临时关闭「查找我的 iPhone」，恢复结束时设备会重启一次并短暂出现部分设置引导。
> - **保留原始备份**：切勿覆盖原始导出的 `X.imazingapp`，以便随时回退。

---

## 环境要求

- **X for iOS** `12.49` 及以上（App Store 官方原版，已登录账号）
- **iOS 26+**（Liquid Glass）；**iPhone Duo + iOS 27.1+**（竖向侧边栏）
- **iMazing**（macOS / Windows；免费试用版包含的应用管理额度足以完成单应用导出与恢复）
- **Python 3.9+**（仅依赖标准库，无需安装任何第三方包）

---

## 操作步骤

### 1. 使用 iMazing 导出 X 应用数据

1. 使用数据线将设备连接至电脑（建议使用 USB 3 / 10 Gbps 高速数据线）。
2. 在 iMazing 中进入 **管理应用程序（Manage Apps）→ 设备**。
3. 找到 **X**，右键选择 **备份应用程序数据（Back Up App Data）**，导出保存为 `X.imazingapp`。

### 2. 检查归档（可选）

确认导出包内包含账号的 FeatureSwitch 归档文件：

```bash
python3 patch_x_fs.py inspect /path/to/X.imazingapp
```

### 3. 写入开关补丁

生成修改后的备份包 `X_LiquidGlass.imazingapp`（不会改动原始 `X.imazingapp`）：

```bash
# 默认：Liquid Glass + iOS 27.1 系统原生竖向侧边栏
python3 patch_x_fs.py patch /path/to/X.imazingapp

# 可选：切换为 X 自绘竖向侧边栏（不启用系统原生竖向栏）
python3 patch_x_fs.py patch /path/to/X.imazingapp --sidebar custom

# 可选：自定义输出路径
python3 patch_x_fs.py patch /path/to/X.imazingapp -o /path/to/X_LiquidGlass.imazingapp
```

### 4. 使用 iMazing 恢复到设备

1. 在 iPhone 上临时关闭 **设置 → Apple 账户 → 查找 → 查找我的 iPhone**。
2. 在 iMazing 中进入 **管理应用程序 → 设备**，右键 **X** 选择 **恢复应用程序数据（Restore App Data）**。
3. 选中 `X_LiquidGlass.imazingapp` 并按提示完成恢复。
4. 等待设备自动重启（如出现简短的部分设置引导，点「继续」即可），重新打开 **查找我的 iPhone**，打开官方版 **X** 即可生效。

---

## 写入的 Feature Switch 列表

脚本仅向本地归档的 `overrideConfig` 写入以下开关，原有服务端 `config` 及其他应用数据均保持原样：

| 开关名称 | 写入值 | 作用 |
| :--- | :--- | :--- |
| `ios_liquid_glass_redesign_enabled` | `true` | Liquid Glass 界面总开关 |
| `dummy_test1` | *(156 字节校验串)* | `T1LiquidGlassGateInstaller` 要求的第二因子校验值 |
| `ios_tab_bar_native_presentation` | `"vertical"` / `""` | 控制启用 iOS 27.1 原生竖向侧边栏（`native`）或 X 自绘竖向侧边栏（`custom`） |
| `ios_tab_bar_vertical_sidebar_badge_dots_enabled` | `true` | 竖向侧边栏圆点角标样式 |
| `ios_liquid_glass_redesign_quick_composer_enabled` | `true` | Liquid Glass 快捷发帖栏 |
| `ios_liquid_glass_post_zoom_enabled` | `true` | Liquid Glass 帖子缩放转场 |
| `ios_jetfuel_liquid_glass_enabled` | `true` | Jetfuel Liquid Glass 样式 |
| `xchat_liquid_glass_convo_header_enabled` | `true` | XChat 会话页 Liquid Glass 顶栏 |

---

## 技术原理

1. **为什么 X 12.49 默认不显示 Liquid Glass 与侧边栏**
   X 12.49 已使用 iOS 27.1 SDK 编译（`DTPlatformVersion = 27.1`），且已完整内置 Liquid Glass 与基于 `UITraitCollection.verticalBarEdge` 的竖向侧边栏实现。但 `T1LiquidGlassGateInstaller` 将 `XAppearance.Appearance.isLiquidGlassEnabled` 绑定在 `ios_liquid_glass_redesign_enabled` 与 `dummy_test1` 两个账号级服务端开关上，而 `XNavigation.TabBarController` 的 `allowsVerticalTabBar` 又直接取决于 `isLiquidGlassEnabled`。
2. **为什么重签侧载和代理抓包不可行**
   - **重签侧载**：X 登录流程（`OCFAttestationSubtask`）强制校验绑定到官方 App ID（`8248RGMF2D.com.atebits.Tweetie2`）的 **Apple App Attest** 硬件证明，个人证书重签会被服务端拒绝登录。
   - **MITM 代理**：官方版启用了证书固定（`XCertificatePinning`），常规代理无法改写服务端配置接口。
3. **为什么修改备份中的 `overrideConfig` 有效**
   X 将账号 Feature Switch 持久化在两处包含于 iOS 备份的目录中：
   - `Container/Documents/com.twitter.TFSFeatureSwitches.config/app.featureswitches.4.<accountID>`（`NSKeyedArchiver` 二进制 plist）
   - `Container/AppGroups/group.com.atebits.Tweetie2/Documents/com.x.twitter.XFeatureSwitches.config/<accountID>.json`（Swift `Codable` JSON）

   两套存储在正式版中均无条件优先读取 `overrideConfig`，且后续联网刷新只会更新 `config`，不会覆盖 `overrideConfig`。全程不修改 App Store 官方二进制与签名，App Attest 与原有登录态均不受影响。

---

## 免责声明

本项目仅供个人设备上的技术研究与界面测试使用。修改与恢复本地备份存在一定风险，操作前请务必保留未修改的原始备份。

## 开源协议

[MIT](LICENSE)
