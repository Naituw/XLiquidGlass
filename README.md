# XLiquidGlass

English | [简体中文](README_CN.md)

Enable the **Liquid Glass** redesign and **vertical sidebar** UI on the official App Store build of **X for iOS (12.49+)**—without jailbreaking, re-signing, or breaking Apple App Attest login.

> [!WARNING]
> **Read Before Proceeding — Heavy Operation**
>
> Although this workflow modifies only X's container via a single-app backup (`.imazingapp`), restoring it still triggers iOS's system backup restore flow (`mobilebackup2`):
> - **All apps will re-download:** After the device reboots, **every installed app on the device will appear undownloaded** and automatically re-download from the App Store. App data is preserved, but re-downloading requires Wi-Fi/time and may affect delisted apps or apps installed from other Apple ID regions.
> - **Slow initial export:** Because `mobilebackup2` cannot pull a single app without an initial device snapshot, the first export in iMazing performs a full device backup (use a USB 3 / 10 Gbps cable).
> - **Temporary Find My disable & reboot:** You must temporarily disable **Find My iPhone** during restore, and the device will reboot once with a brief post-restore setup prompt.
> - **Keep the original export:** Never overwrite your original `X.imazingapp` so you can revert if needed.

---

## Requirements

- **X for iOS** `12.49` or later (official App Store build, already signed in)
- **iOS 26+** for Liquid Glass; **iOS 27.1+ on iPhone Duo** for the vertical sidebar
- **iMazing** (macOS or Windows; free trial includes enough app-management quota for single-app export/restore)
- **Python 3.9+** (standard library only, no external dependencies)

---

## Usage

### 1. Export X App Data via iMazing

1. Connect your device over USB (a USB 3 / 10 Gbps cable is strongly recommended).
2. In iMazing, open **Manage Apps** → **Device**.
3. Locate **X**, right-click, and select **Back Up App Data** to export `X.imazingapp`.

### 2. Inspect (Optional)

Verify that the FeatureSwitch archives were captured in the export:

```bash
python3 patch_x_fs.py inspect /path/to/X.imazingapp
```

### 3. Patch Feature Switches

Generate a patched copy (`X_LiquidGlass.imazingapp`) without modifying the original file:

```bash
# Default: Liquid Glass + native iOS 27.1 vertical sidebar
python3 patch_x_fs.py patch /path/to/X.imazingapp

# Optional: use X's custom vertical sidebar instead of the native bar
python3 patch_x_fs.py patch /path/to/X.imazingapp --sidebar custom

# Optional: specify a custom output path
python3 patch_x_fs.py patch /path/to/X.imazingapp -o /path/to/X_LiquidGlass.imazingapp
```

### 4. Restore via iMazing

1. On your iPhone, temporarily disable **Settings → Apple Account → Find My → Find My iPhone**.
2. In iMazing, open **Manage Apps** → **Device**, right-click **X**, and select **Restore App Data**.
3. Choose `X_LiquidGlass.imazingapp` and follow the prompt.
4. Wait for the device to reboot (tap **Continue** if a brief setup prompt appears), re-enable **Find My iPhone**, and open **X**.

---

## Patched Feature Switches

The script writes the following entries into `overrideConfig` (leaving server `config` and all other app data untouched):

| Key | Value | Purpose |
| :--- | :--- | :--- |
| `ios_liquid_glass_redesign_enabled` | `true` | Primary Liquid Glass redesign gate |
| `dummy_test1` | *(156-char gate token)* | Second-factor gate required by `T1LiquidGlassGateInstaller` |
| `ios_tab_bar_native_presentation` | `"vertical"` / `""` | Enables iOS 27.1 `NativeVerticalTabBar` (`native`) or X's custom vertical sidebar (`custom`) |
| `ios_tab_bar_vertical_sidebar_badge_dots_enabled` | `true` | Dot-style badges in the vertical sidebar |
| `ios_liquid_glass_redesign_quick_composer_enabled` | `true` | Liquid Glass quick composer |
| `ios_liquid_glass_post_zoom_enabled` | `true` | Liquid Glass post zoom transition |
| `ios_jetfuel_liquid_glass_enabled` | `true` | Jetfuel Liquid Glass styling |
| `xchat_liquid_glass_convo_header_enabled` | `true` | XChat Liquid Glass conversation header |

---

## How It Works

1. **Why Liquid Glass & the sidebar are hidden on X 12.49:**
   X 12.49 is built with the iOS 27.1 SDK (`DTPlatformVersion = 27.1`) and already ships the Liquid Glass UI and `UITraitCollection.verticalBarEdge` sidebar implementation. However, `T1LiquidGlassGateInstaller` gates `XAppearance.Appearance.isLiquidGlassEnabled` behind two account-level feature switches (`ios_liquid_glass_redesign_enabled` and `dummy_test1`), and `XNavigation.TabBarController` ties `allowsVerticalTabBar` directly to `isLiquidGlassEnabled`.
2. **Why sideloading or MITM proxies do not work:**
   - **Sideloading / re-signing** fails during login because X's OCF login flow enforces hardware-backed **Apple App Attest** (`OCFAttestationSubtask`) bound to X's official App ID (`8248RGMF2D.com.atebits.Tweetie2`).
   - **MITM proxies** fail because X enforces SSL certificate pinning (`XCertificatePinning`).
3. **Why patching `overrideConfig` works:**
   X persists account feature switches in two backup-included locations:
   - `Container/Documents/com.twitter.TFSFeatureSwitches.config/app.featureswitches.4.<accountID>` (`NSKeyedArchiver` binary plist)
   - `Container/AppGroups/group.com.atebits.Tweetie2/Documents/com.x.twitter.XFeatureSwitches.config/<accountID>.json` (Swift `Codable` JSON)

   Both stores honor `overrideConfig` with higher priority than server-fetched `config` in production builds, and subsequent server refreshes only update `config` without clearing `overrideConfig`. Because the App Store binary and its signature remain completely untouched, App Attest and existing sessions continue to work normally.

---

## Disclaimer

This tool is intended for personal research and UI testing on your own devices. Modifying local backups carries inherent risk—always retain an unmodified backup before restoring.

## License

[MIT](LICENSE)
