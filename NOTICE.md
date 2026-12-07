# 来源与使用条件

## Allen / BrainGlobe 图谱

数据版本：BrainGlobe `allen_mouse_25um_v1.2`，Allen成年小鼠三维共同坐标框架，25 μm，Mus musculus。图谱的参考影像、分区标签、结构树、脑表面网格及其派生可视化归相应权利人所有。

- Wang et al. (2020). The Allen Mouse Brain Common Coordinate Framework: A 3D Reference Atlas. Cell. https://doi.org/10.1016/j.cell.2020.04.007
- Allen Institute使用条款：https://alleninstitute.org/legal/terms-of-use
- Allen Institute引用政策：https://alleninstitute.org/legal/citation-policy
- BrainGlobe坐标说明：https://brainglobe.info/documentation/brainglobe-space/index.html

本仓库为科研与其他非商业使用保存固定版本运行资料。Allen条款允许这些用途的使用、复制、分发和派生创作，并要求适当来源署名；商业用途需向权利人核实授权。上游的Freedom to Innovate等完整条件以所链接条款为准。此仓库未将图谱重新授权为MIT、GPL或其他统一开源许可证。

`data/allen_mouse_25um_v1.2.zip`保留上游README、metadata、structures及运行所需两份TIFF；`data/atlas-manifest.json`记录哈希。脑网格保存在Blender工程，未附完整图谱的其他脑区网格集合。

## 软件依赖

- Blender和NumPy由使用者的Blender安装提供，沿用各自上游许可证。
- 安装包内附tifffile 2026.11.26，许可证与包元数据保存在插件`_vendor`目录。依赖来自PyPI，源码项目：https://github.com/cgohlke/tifffile 。

## 本项目代码与电极模型

本仓库当前未为原创代码与电极模型指定单独的开源许可证。后续复用许可由仓库所有者明确指定；第三方数据与依赖继续遵循各自条件。

电极为用户提供的4根、每根16通道、30 μm触点大小、45 μm间距参数的示意实现。触点形状、间距定义和其余针杆尺寸的核验状态见`electrode/parameters.json`与该目录README。原始实物照片和本机运行日志未收录。
