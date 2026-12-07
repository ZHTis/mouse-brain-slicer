# Mouse Brain Slicer

Blender 原生侧栏工具：AP、ML、DV 三轴滑块同步更新 Allen 小鼠切片和脑网格副本，支持截面选点放置四叉64通道电极。

## 使用

1. 完成下方安装后，打开 `project/brain-implant.blend`，场景选 **Scene**。三维视窗按 **N**，点 **Brain Slicer**。
2. 勾选所需切面并拖动滑块，Ctrl+单击数值可输入毫米位置。下方显示实际取样位置和零基切片编号。
3. 选择每个切面的保留方向。多个切面同时开启时，显示各保留半空间的交集。
4. 选择“原始切片 / 脑区颜色 / 叠加”。关闭“显示保留脑体”可单独看切片。
5. 选定导出轴，点击“正对所选切面”或“导出所选切片 PNG”。默认输出至仓库 `output` 目录，附坐标 JSON，自动递增文件名。

“恢复原显示”恢复初始化前的可见状态。原始脑对象与先前固定预览保留在工程中。

## 截面选点 → 电极定位 → 联动显示

1. 展开 **Mouse Brain Slicer**，勾选所需切面，用滑块确定切片位置。
2. 在 **电极放置 · 4 × 16** 中选择同一“选点切面”，点 **正对选点切面**。
3. “点击位置对应”默认 **记录区中心**，也可选针尖中心或针杆根部。点 **截面选点放电极 / 重新选点**，再在组织切面点击。Esc或右键取消。
4. 调“向后倾斜”“向左倾斜”“绕针轴旋转”和“沿针方向位移”。数值可拖动；**Ctrl+单击**进入数字输入，Return确认。重新选点会重置角度与位移。
5. 拖动脑切面滑块时，电极保持三维位置，脑体和切片更新。被脑体遮挡时，可勾选“视窗透视电极”检查位置。
6. 按所需方向转动视图，点 **渲染脑 + 电极 PNG**，输出1200×1000白底合成图和64触点坐标JSON。输出目录沿用切片目录，文件名自动递增。

面板过长时，可折叠“Mouse Brain Slicer”标题，单独展开电极面板。工程已保存一个可继续调整的植入示例。

位移从选点位置沿针方向起算。物理入脑深度需要另行确定脑表面入口。角度0°指向腹侧；正倾角分别指向后、左。改变对齐锚点会将所选锚点重新对齐目标坐标。

点击位置由鼠标射线与指定切面求交，按图谱标签检查组织有效性和其他切面的保留范围。触点脑区采用25 μm图谱最近体素查询。空间编号和参数来源随JSON保存。

**原始切片PNG**输出图谱影像；**渲染脑 + 电极PNG**输出合成场景。“视窗透视电极”用于视窗检查，渲染采用场景遮挡关系。

## 安装与环境

已测试：macOS 26.6.2 / Apple Silicon、Blender 5.2.0 LTS、Python 3.13.13、NumPy 2.3.4、tifffile 2026.11.26。

1. 下载或克隆本仓库，保留目录结构。
2. 解压并校验图谱。在仓库目录的终端运行：

   ```sh
   /Applications/Blender.app/Contents/Resources/5.2/python/bin/python3.13 scripts/unpack_atlas.py
   ```

   也可在Blender Python控制台运行（替换仓库路径）：

   ```python
   import runpy
   runpy.run_path(r"<仓库路径>/scripts/unpack_atlas.py", run_name="__main__")
   ```

3. Blender → Preferences → Add-ons → Install from Disk，选择 `mouse_brain_slicer.zip`，启用 **Mouse Brain Slicer**。
4. 打开 `project/brain-implant.blend`，按N进入Brain Slicer。

插件ZIP内含tifffile及其许可文件，NumPy使用Blender自带版本。运行当前工具无需单独安装BlenderBrain、BrainGlobe、Conda、Pillow或Git LFS。其他系统和Blender版本尚未实测。

图谱压缩包约39.69 MiB，无损解压后约441 MiB，另需Blender本身的存储空间。`data/atlas-manifest.json`提供全部文件与压缩包的SHA256。图谱默认相对路径 `//../data/allen_mouse_25um_v1.2`；也可在面板选择已有的同版本图谱目录。

## 数据与坐标

- 数据：BrainGlobe Allen mouse 25 µm v1.2，Mus musculus。参考影像、分区标签与颜色来自本地图谱。
- 图谱数组为 AP、DV、ML；`asr` 原点位于前、上、右侧。递增方向分别指向后、下、左侧。
- 位置单位为距图谱角点的毫米，按0.025 mm取最近切片。坐标体系为图谱原点，bregma 配准另行进行。
- 工程世界坐标 `(AP, ML, -DV) × 0.1`，匹配原 BlenderBrain 网格的1e-4导入尺度。像素中心与体素坐标对齐，贴片边缘为±0.5体素。
- 来源：[Wang et al., 2020](https://doi.org/10.1016/j.cell.2020.04.007)、[BrainGlobe space 坐标约定](https://brainglobe.info/documentation/brainglobe-space/index.html)、[Blender 剖切 API](https://docs.blender.org/api/current/bmesh.ops.html)。

## 验证与范围

2026-12-07：5项初版单元测试、10项切面窗口集成检查通过。覆盖三轴取片方向、像素中心对齐、六个保留方向、三平面交集、原模型顶点和变换、重复更新数据块数量、PNG及坐标导出。

窗口实际输入 AP 6.600→5.500，切片264→220，组织结构与切口同步变化；AP+ML交集目视确认。保存时恢复AP264单切面。

0.2版：16项单元测试和9项窗口内电极集成检查通过；实际点击截面后，目标坐标和模型同步变化；界面输入12°、0.2 mm已验证。实际按钮完成合成PNG与触点坐标输出，保存并重新打开后姿态与脑模型哈希核验通过。验收范围见 [验证记录](docs/VALIDATION.md)。

当前功能范围：三个正交平面、一个完整脑网格、单个四叉电极、触点脑区查询、切片及场景PNG。个体标本/bregma配准、任意斜切、连续轨迹统计与组织变形为后续扩展。其他独立脑区三维网格可继续通过BlenderBrain导入。

## 电极资产

四根×16触点的独立三维模型、尺寸来源与定位接口见 [electrode/README.md](electrode/README.md)。整合工程在脑场景内建立可独立定位的副本；独立电极场景保留。

## 开发检查

在仓库目录运行（需要NumPy，或使用Blender自带Python）：

```sh
python -m unittest discover -s tests -v
python package_addon.py
python scripts/check_distribution.py
```

重建含依赖的插件ZIP（使用Blender Python，依赖安装在项目隔离目录）：

```sh
/Applications/Blender.app/Contents/Resources/5.2/python/bin/python3.13 scripts/setup_dependencies.py
```

`verify_live.py`和`verify_implant_live.py`可在当前Blender窗口通过runpy执行；它们会调整示例场景用于测试，建议先保存工作副本。

## 文件与来源

- `project/brain-implant.blend`：可编辑脑、电极、切片材质与面板布局。
- `electrode/electrode-4x16-asset.blend`：独立电极资产；参数与几何生成代码同目录。
- `mouse_brain_slicer/`：面板、剖切、选点与定位源码。
- `mouse_brain_slicer.zip`：可直接安装的插件，含tifffile。
- `data/`：固定版本图谱压缩包、来源和校验清单。
- `docs/`：验证说明与效果图。

![示例植入图](docs/preview.png)

脑图谱及其派生模型、切片遵循上游使用条件。请阅读 [NOTICE.md](NOTICE.md)。本项目面向图谱几何可视化与科研示意，实验标本坐标与真实植入方案需独立验证。
