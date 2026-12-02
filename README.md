# FUJIFILM X-T4 v2.12 Incremental Firmware Patcher

**[English](#english) | [简体中文](#简体中文)**

---

<a id="english"></a>

## English

An offline incremental delta builder for the **official FUJIFILM X-T4 v2.12 firmware (`FWUP0024.DAT`)**. Using only the Python 3.10+ standard library, it deterministically reconstructs both latest firmware variants (`xt4exif` and `xm5exif`). **This repository contains no vendor or modified firmware binaries.**

---

### ⚠️ Disclaimer & Copyright Notice (Please Read Carefully)

1. **Independent Research Project**: This project is an independent technical research effort and has **no affiliation, authorization, partnership, or endorsement from FUJIFILM Corporation**. Camera model names and film simulation names are used strictly to describe compatibility and research targets.
2. **No Firmware Binaries Included**: This repository contains only Python scripts and an `XOR_DIFF`/`COPY` incremental delta stream (`patches/xt4_212_1201.patch.xz`). It contains no standalone vendor code or firmware images. Users must supply their own legitimately obtained official stock `FWUP0024.DAT`.
3. **Hardware & Data Risks**:
   - Flashing modified firmware is inherently risky and **may brick your camera, cause malfunctions, corrupt photo/video files, or produce unexpected AE/AF behavior**.
   - Lifting the 30-minute continuous recording limit (up to 2 hours) can significantly increase sustained sensor and processor heat, **potentially triggering thermal shutdowns or accelerating hardware wear**. Avoid prolonged continuous recording in hot or poorly ventilated environments.
   - Installing unofficial firmware **will almost certainly void your manufacturer warranty and official service support**.
   - While offline container checksums, LZ slot stream decoding, and ARM emulation checks have passed, edge cases in real-world shooting should still be tested cautiously.
4. **No Warranty ("AS IS")**: This tool and its outputs are provided **"AS IS"**, without warranty of any kind, express or implied. **All risks and any direct or indirect damages (including hardware damage, data loss, or commercial loss) arising from downloading, generating, flashing, or using the outputs rest solely with the user.**

---

### 1. Generated Firmware Variants

Running the script produces two functionally identical builds that differ only in the EXIF `Model` identifier:

| Variant | Output Filename | File Size | SHA-256 | EXIF Model | Recommended Use |
| --- | --- | --- | --- | --- | --- |
| `xt4exif` | `FWUP0024_xt4exif.DAT` | `51,278,280 B` | `fa8bc4f1ccddc972529a6469bdb14b558b37cbd3a7dc0681145a5b03a6fa26a0` | `X-T4` | Preserves stock `X-T4` EXIF identity for maximum compatibility with all RAW/video software |
| `xm5exif` | `FWUP0024_xm5exif.DAT` | `51,278,280 B` | `9963a7936bb67cc5990cc1bd2d1b84c4d99e3d16115539d4b614e0b56130683c` | `X-M5` | Allows Lightroom / Capture One / ACR to expose native `NOSTALGIC Neg.` and `REALA ACE` profiles directly |

#### Post-Processing Notes (Capture One / Adobe Camera Raw / Lightroom)

- **RAW files opening as monochrome by default**: Because `NOSTALGIC Neg. (NN)` and `REALA ACE (RA)` reuse the firmware enum slots originally assigned to `Monochrome` and `Sepia`, in-camera JPEGs render in full color, whereas `.RAF` RAW files opened in **Capture One** or **Adobe Camera Raw (ACR) / Lightroom** may initially render in monochrome or sepia according to the original enum tag. Simply switch the **Camera Profile / Film Simulation curve** manually in post-processing.
- **Why an `X-M5` EXIF variant (`xm5exif`) is provided**: Replacing the EXIF model string with `X-M5` enables RAW converters (such as Capture One, ACR, and Lightroom) that recognize `X-M5` to list and apply both `NOSTALGIC Neg.` and `REALA ACE` film simulation profiles directly, since stock `X-T4` profile lists normally omit them.
- **Compatibility fallback**: If an older RAW converter, plugin, or workflow fails to open `.RAF` files tagged as `X-M5`, flash the stock-EXIF **`xt4exif`** variant (`FWUP0024_xt4exif.DAT`) instead.

---

### 2. Full List of Changes vs. Stock X-T4 v2.12

1. **Full-Pipeline NOSTALGIC Neg. (NN) & REALA ACE (RA) ISP Support**
   - **Hardware 3D LUTs**: Adds `LUT[2]` (GFX X-Processor 4 stock `16x16x16` NN 3D LUT) and `LUT[3]` (`16x16x16` RA 3D LUT derived from X-M5 `17x17x17` via Gauss-Legendre continuous trilinear $L^2$ projection with KKT gray-axis/vertex anchoring) across still, movie, and live-view paths.
   - **Tone & Color Pipeline**: Includes B1/B2 tone curves, RA 6-axis Color Chrome effect & hue-center parameters, and `-4..+4` color menu range unlock.
   - **Native Menu & Vector Icons**: 35-language menu strings and 10 sets of GVFF vector icon resources.
2. **Native F-Log2 Port & AE Root-Cause Fix**
   - Ports F-Log2 gamma curves/matrices, native F-Log2 base ISO `1250`, and F-Log2 View Assist.
   - Fixes the early AE metering out-of-bounds crash under offset `300` (central mode-aware offset core + `0x023b1ab4` AE metering scale `1200` + secondary scale `1536` + AEL/half-press S1 floor alignment).
3. **Native JPEG Aspect Ratios & UI/AF/EVF Review Support**
   - Adds native **4:3 / 5:4 / 65:24** (and **1:1**) JPEG crop and encoding.
   - Synchronizes Q-menu layouts, GVFF status icons, AF tracking boxes / AF-S grids, and EVF / portrait instant review.
4. **2-Hour Regular Video Recording Limit**
   - Extends all 24 regular movie recording duration limits in the default parameter bank (stock 20 min / 30 min) to **7200 seconds (2 hours)**.
   - High-frame-rate (HFR) mode limits remain stock. Takes effect directly via normal SD card firmware update.

---

### 3. Requirements & Quick Start

#### Requirements
- **Python 3.10 or newer** (zero third-party dependencies).
- Official stock **FUJIFILM X-T4 v2.12** `FWUP0024.DAT` with exact SHA-256:
  ```text
  853d273b5603d3a2b93493f0ebd6a762b0b4b6bdc70317777775ae5f8ed93bc5
  ```

#### Build Firmware
```bash
# Build both xt4exif and xm5exif variants into ./output
python patch_xt4_212.py /path/to/stock/FWUP0024.DAT

# Or build only one variant (e.g., xt4exif)
python patch_xt4_212.py /path/to/stock/FWUP0024.DAT --variant xt4exif -o ./output
```

The tool automatically verifies:
1. Stock `FWUP0024.DAT` length, SHA-256, and all 7 container checksums;
2. `patches/xt4_212_1201.patch.xz` delta integrity;
3. All **7 container checksums**, **full Slot 1/5/6/7 LZ stream decoding**, and **exact output SHA-256** before writing files to disk.

#### Flash to Camera
1. Format an SD card in-camera and ensure the battery is fully charged.
2. Pick one generated file from `output/` (`FWUP0024_xt4exif.DAT` or `FWUP0024_xm5exif.DAT`), **rename it to `FWUP0024.DAT`**, and copy it to the root of the SD card.
3. Hold `DISP/BACK` while powering on the camera to enter the firmware update screen and follow the on-screen prompts. Do not power off or remove the card during flashing.

---

### 4. Standalone Verification & Unit Tests

```bash
# Verify container checksums, LZ slots, and SHA-256 identity of an existing .DAT file
python patch_xt4_212.py --verify output/FWUP0024_xt4exif.DAT

# Run unit tests (end-to-end test skips automatically if stock DAT is not provided)
python -m unittest discover -s tests -v

# Run full byte-exact end-to-end reproduction test with your local stock FWUP0024.DAT
FWUP0024_DAT=/path/to/stock/FWUP0024.DAT python -m unittest discover -s tests -v
```

---

### 5. Acknowledgments

- Thank you to all the wonderful friends who helped test on real cameras, requested features, and assisted with debugging — your feedback made it possible to refine and improve this firmware step by step.
- Special thanks to **[nice-winter/fuji-xt4-firmware-reverse](https://github.com/nice-winter/fuji-xt4-firmware-reverse)** for helping organize, cross-reference, and document earlier-stage reverse-engineering notes and development materials from this project (as well as contributing a standalone Simplified-Chinese UI locale patch tool).

---

<a id="简体中文"></a>

## 简体中文

基于 **官方原版 FUJIFILM X-T4 v2.12 固件（`FWUP0024.DAT`）** 的离线增量差分合成工具。仅使用 Python 3.10+ 标准库即可确定性生成最新双版本固件，**本仓库不包含任何原厂或修改版固件二进制镜像**。

---

### ⚠️ 免责声明与版权边界（请务必阅读）

1. **独立研究性质**：本项目为独立技术研究产物，与 **FUJIFILM Corporation（富士胶片株式会社）** 没有任何隶属、授权、合作或背书关系。文中提及的相机型号与胶片模拟名称仅用于说明兼容性与研究对象。
2. **不含固件本体**：本仓库仅包含纯 Python 构建脚本与 XOR/COPY 增量差分指令（`patches/xt4_212_1201.patch.xz`），不含任何可独立运行的厂商代码或完整固件镜像；必须由用户自行提供合法获得的官方原厂 `FWUP0024.DAT` 方可合成输出文件。
3. **硬件与数据风险自担**：
   - 修改相机固件属于高风险操作，**存在导致相机无法开机（变砖）、功能异常、照片/视频文件损坏、自动曝光或对焦偏离预期的风险**。
   - 解除单段 30 分钟常规录像上限（延长至 2 小时）可能显著增加 CMOS 与处理器持续发热量，**存在触发相机过热保护甚至加速硬件老化的风险**，请勿在高温密闭环境下长时间连续录制。
   - 刷入非官方修改固件**几乎必定导致相机失去厂商官方保修与售后支持**。
   - 当前版本虽已通过离线容器校验、LZ 压缩槽解码校验与 ARM 仿真测试，但部分组合场景仍需实机谨慎验证。
4. **无任何担保**：本工具及生成结果按 **"AS IS"（按现状）** 提供，不作任何明示或暗示的适销性、特定用途适用性或安全性担保。**因下载、生成、刷写或使用本工具产物所导致的任何直接或间接损失（包括但不限于设备损坏、拍摄素材丢失、商业损失），均由使用者本人全部承担，项目作者与维护组织不承担任何责任。**

---

### 一、生成的双版本固件说明

运行脚本后会生成以下两个文件，功能完全一致，仅 EXIF `Model` 机型标识不同：

| 变体 | 输出文件名 | 文件大小 | SHA-256 | EXIF 机型名 | 适用场景 |
| --- | --- | --- | --- | --- | --- |
| `xt4exif` | `FWUP0024_xt4exif.DAT` | `51,278,280 B` | `fa8bc4f1ccddc972529a6469bdb14b558b37cbd3a7dc0681145a5b03a6fa26a0` | `X-T4` | 保留原厂机型名，兼容所有以 X-T4 识别配置文件的后期软件 |
| `xm5exif` | `FWUP0024_xm5exif.DAT` | `51,278,280 B` | `9963a7936bb67cc5990cc1bd2d1b84c4d99e3d16115539d4b614e0b56130683c` | `X-M5` | 方便在 Lightroom / Capture One 等软件中直接应用 NOSTALGIC Neg. 与 REALA ACE 胶片模拟 |

#### 后期软件（Capture One / ACR / Lightroom）使用说明与版本选择建议

- **RAW 默认呈现单色现象**：由于固件中 `NOSTALGIC Neg. (NN)` 与 `REALA ACE (RA)` 复用了原厂 `Monochrome`（黑白）与 `Sepia`（怀旧褐色）的胶片模拟枚举（enum）槽位，机内直出 JPG 正常为彩色，但使用该枚举拍摄的 RAF 原始文件在 **Capture One** 或 **Adobe Camera Raw (ACR) / Lightroom** 中打开时，软件会按原始枚举默认渲染为单色/褐色；导入后只需在后期软件的「相机配置文件 / 胶片模拟曲线」中手动切换即可。
- **为什么提供 `X-M5` EXIF 版本（`xm5exif`）**：将 EXIF 机型名替换为 `X-M5` 是为了方便在 Capture One、ACR / Lightroom 等支持 X-M5 的后期软件中，直接在配置文件列表中选择并应用 `NOSTALGIC Neg.` 与 `REALA ACE` 两个新胶片模拟（原厂 X-T4 配置文件列表通常不包含这两项）。
- **兼容性回退建议**：如果遇到部分旧版后期软件、第三方插件或工作流无法正常打开/识别 `X-M5` EXIF 的 RAF 文件，请选择保留原厂 `X-T4` EXIF 机型名的 `xt4exif` 版本（`FWUP0024_xt4exif.DAT`）。

---

### 二、相对原厂 X-T4 v2.12 的全部改动内容

1. **NOSTALGIC Neg.（NN）与 REALA ACE（RA）全链路 ISP 补齐**
   - **硬件 3D LUT**：补齐 `LUT[2]`（GFX X-Processor 4 原厂 16³ NN 3D LUT）与 `LUT[3]`（基于 X-M5 17³ RA 3D LUT 连续三线性 $L^2$ 投影 + KKT 锚点优化的 16³ 3D LUT），覆盖拍照、录像与实时取景全通路。
   - **影调与色彩管线**：包含 B1/B2 影调曲线、RA 专属六轴色彩效果（Color Chrome）与中心角参数、`-4..+4` 色彩菜单档位解锁。
   - **原生菜单与矢量图标**：补齐 35 国语言菜单字符串及 10 套 GVFF 矢量图标资源。
2. **原生 F-Log2 全链路移植与自动曝光根治**
   - 移植 F-Log2 曲线/矩阵、`F-Log2` 原生基准 ISO 1250、F-Log2 查看助手（View Assist）。
   - 修复早期移植中偏移量 300 导致的 AE 测光越界问题（中央偏移核心 + `0x023b1ab4` AE 测光缩放 `1200` + 次级缩放 `1536` + AEL/半按 S1 下限对齐）。
3. **JPEG 原生多画幅比例与回放/对焦适配**
   - 新增 **4:3 / 5:4 / 65:24**（及 **1:1**）原生 JPEG 裁切与编码支持。
   - 同步适配 Q 菜单、GVFF 状态图标、AF 对焦框 / AF-S 测光网格与 EVF / 竖拍即时回放显示。
4. **2 小时常规录像时长上限**
   - 将默认参数库中 24 项常规录像单段时长上限（原厂 20 分钟 / 30 分钟）统一提升至 **7200 秒（2 小时）**。
   - 高帧率 HFR 模式上限保持原厂不变；常规 SD 卡升级即可生效。

---

### 三、环境要求与使用方法

#### 1. 环境要求
- **Python 3.10 或更高版本**（无需 `pip install` 任何第三方包）。
- 自行准备富士官方原版 **X-T4 v2.12** 固件文件 `FWUP0024.DAT`，并核对其 SHA-256 必须为：
  ```text
  853d273b5603d3a2b93493f0ebd6a762b0b4b6bdc70317777775ae5f8ed93bc5
  ```

#### 2. 生成固件
将原厂 `FWUP0024.DAT` 放到任意位置（例如当前目录），运行：

```bash
# 同时生成 xt4exif 与 xm5exif 两个版本到 ./output 目录
python patch_xt4_212.py /path/to/stock/FWUP0024.DAT

# 或只生成指定版本（例如仅生成 X-T4 EXIF 版）
python patch_xt4_212.py /path/to/stock/FWUP0024.DAT --variant xt4exif -o ./output
```

脚本会自动执行以下校验：
1. 校验原厂 `FWUP0024.DAT` 文件长度、SHA-256 与 7 段容器校验和；
2. 应用 `patches/xt4_212_1201.patch.xz` 增量补丁生成目标镜像；
3. 对输出镜像自动执行 **7 段容器校验和**、**Slot 1/5/6/7 LZ 压缩流完整解码校验** 以及 **精确 SHA-256 比对**，全部通过后才会写入磁盘。

#### 3. 刷写到相机
1. 使用相机格式化一张电量充足的 SD 卡；
2. 从 `output/` 目录选择你需要的版本（`FWUP0024_xt4exif.DAT` 或 `FWUP0024_xm5exif.DAT`），将其**重命名为 `FWUP0024.DAT`** 后复制到 SD 卡根目录；
3. 确保电池满电，按住相机 `DISP/BACK` 键开机进入固件升级界面，按提示完成升级；升级过程中切勿断电或拔卡。

---

### 四、独立校验与单元测试

```bash
# 校验任意已有固件文件的容器校验和、LZ 槽完整性与 SHA-256 身份
python patch_xt4_212.py --verify output/FWUP0024_xt4exif.DAT

# 运行单元测试（无原厂固件时自动跳过端到端测试）
python -m unittest discover -s tests -v

# 若本地有原厂固件，可通过环境变量运行完整端到端字节级一致性测试
FWUP0024_DAT=/path/to/stock/FWUP0024.DAT python -m unittest discover -s tests -v
```

---

### 五、致谢（Acknowledgments）

- 感谢所有可爱的帮忙测试、提要求和协助 Debug 的朋友们——正是有了你们一次次的实机反馈与建议，这个固件才能一点一点打磨优化。
- 感谢 **[nice-winter/fuji-xt4-firmware-reverse](https://github.com/nice-winter/fuji-xt4-firmware-reverse)** 仓库协助整理、交叉核对并系统化归档本项目早期开发过程中产出的逆向分析资料与固件结构笔记（并补充了独立可用的简体中文 UI 文本补丁工具）。
