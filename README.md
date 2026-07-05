## Citation

If you use this software, please cite:

Yu, Boyun (2026). LCZ Label Editor (v0.3.0). GitHub. https://github.com/YU-BOYUN/lcz-label-editor


<p align="center">
  <img src="assets/logo.svg" alt="LCZ Label Editor logo" width="640">
</p>

# LCZ Label Editor

**Version:** 0.3.0

LCZ Label Editor is a lightweight desktop tool for visualizing, vectorizing, and editing raster-based Local Climate Zone (LCZ) label maps. It is designed for remote-sensing label correction workflows where users need to inspect class maps, draw new sample polygons, adjust polygon vertices or edges, change class IDs, and export clean single-band label files.

The editor uses an authoritative polygon store for editing. After a label is loaded, raster labels are vectorized and cleaned into editable polygon geometries. Vertex and edge edits update the polygon store directly, while TIFF/PNG rasterization happens only during export.

## Features

- Open PNG / TIFF base images.
- Open single-band PNG / TIFF label files.
- Convert raster labels into editable polygons.
- Clean duplicate, near-duplicate, short-segment, and nearly collinear vertices after vectorization.
- Limit max vertices per polygon, configurable in the UI.
- Display colored LCZ classes over the base image.
- Manage layers, opacity, class names, and class colors.
- Add auxiliary raster layers and display them either as RGB composites or as single-band colormapped rasters.
- Adjust auxiliary raster symbology with stretch modes, gamma, band selection, color ramps, manual min/max, and opacity.
- Identify pixel values from the currently selected layer with the `i` tool.
- Select polygons and double-click to change class ID.
- Draw new polygons to cover existing label regions.
- Move vertices, move edges, add vertices, and delete vertices.
- Delete polygons by merging them into the neighbor with the longest shared boundary.
- Undo / redo editing operations.
- Runtime language switch: English / 中文.
- Add georeferenced online satellite basemaps as display-only layers:
  - AMap Satellite (China, no key required)
  - Esri World Imagery (no key required)
  - Tianditu Satellite
  - Mapbox Satellite
  - Custom XYZ tile URL
- Cache rendered online basemaps beside the opened base image for faster reuse.
- Export as:
  - single-band TIFF
  - single-band PNG
  - Shapefile / GeoPackage vector polygons

## Installation

Recommended Conda setup:

```bash
conda create -n lcz-editor python=3.10 -y
conda activate lcz-editor
conda install -c conda-forge rasterio shapely scikit-image pyqt pillow numpy geopandas pytest -y
```

Or install with pip:

```bash
pip install -r requirements.txt
```

## Run

```bash
python main.py
```

## Basic Workflow

1. Open a base image with `File -> Open Base Image`.
2. Open a label raster with `File -> Open Label`.
3. Adjust layer visibility and opacity in the Layers panel.
4. Optionally add reference layers with `File -> Add Auxiliary Raster`, `File -> Add Reference Label`, or `Basemap -> Add Online Basemap`.
5. Select a layer in the Layers panel and adjust its visualization in the right-side `Layer Symbology` panel.
6. For auxiliary rasters, choose `rgb` for three-band display or `single` for one-band colormap display.
7. Use the `i` tool to click the currently selected layer and read pixel values in the bottom status area.
8. Manage class names and colors in the Classes panel.
9. Use `Select` to click polygons; double-click a polygon to change class.
10. Use `Draw Polygon` to add a new polygon.
11. Use `Edit`, `Move Vertex`, `Move Edge`, `Add Vertex`, and `Delete Vertex` to refine boundaries.
12. Export results with `Export TIFF`, `Export PNG`, or `Export Vector`.

## Keyboard and Mouse Shortcuts

- `Ctrl + Z`: Undo
- `Ctrl + Y`: Redo
- `Ctrl + Shift + Z`: Redo
- `Ctrl + X`: Delete selected polygon or vertex
- `Delete`: Delete selected polygon or vertex
- `Esc`: Cancel current drawing / editing
- `Space + Left Drag`: Pan canvas
- `Mouse Wheel`: Zoom
- `Middle Mouse Drag`: Pan canvas
- `Left + Right Mouse Drag`: Pan canvas
- `Double Click Polygon`: Change class
- `Double Click While Drawing`: Close new polygon

## Data Notes

- Base image: PNG, TIFF.
- Label image: single-band PNG or TIFF.
- Label class IDs must be integers in `0-255`.
- Image dimensions must not exceed `5000 x 5000`.
- Projection handling is intentionally minimal; pixel coordinates are used when no CRS is available.
- Online basemaps require a georeferenced base TIFF with a valid CRS. Most public satellite tile providers require an API token/key.
- AMap Satellite and Esri World Imagery can be added without a key; Tianditu and Mapbox expose official key/token workflows from the basemap dialog.
- Rendered online basemap images are cached in `lcz_basemap_cache` next to the opened base image.

## Current Limitations

- This is an early desktop prototype focused on LCZ raster label editing.
- Topology preservation is conservative and polygon-store based; full GIS shared-edge editing is not yet implemented.
- Very fragmented labels may still require stronger simplification or manual cleanup.
- Online basemaps are display-only reference layers. They do not participate in polygon editing, topology checks, or export.

---

# LCZ 标签编辑器

**版本：** 0.3.0

LCZ Label Editor 是一个轻量级桌面工具，用于 LCZ 栅格标签图的可视化、矢量化和编辑。它适合遥感标签修正流程：检查分类图、圈画新样本 polygon、拖动节点或边、修改类别 ID，并最终导出干净的单波段 label 文件。

本工具以 polygon store 作为唯一编辑数据源。label 读取后会先矢量化并清理为可编辑 polygon；拖点、拖边等操作会直接更新 polygon geometry；只有在导出 TIFF / PNG 时才会重新栅格化。

## 功能

- 打开 PNG / TIFF 底图。
- 打开单波段 PNG / TIFF label。
- 将栅格 label 自动矢量化为可编辑 polygon。
- 矢量化后自动清理重复点、近重复点、短线段和近共线点。
- 支持单个 polygon 最大节点数限制，可在 UI 中调整。
- 彩色显示 LCZ 类别并叠加到底图上。
- 支持图层显示/隐藏、透明度、类别名和类别颜色管理。
- 支持添加辅助影像图层，并以 RGB 合成或单波段色带方式显示。
- 支持在右侧 Layer Symbology 面板中设置辅助影像的显示模式、波段、拉伸、gamma、色带、手动 min/max 和透明度。
- 支持使用工具栏 `i` 工具读取当前选中图层的像元值。
- 点击选择 polygon，双击修改类别。
- 绘制新 polygon 覆盖已有 label 区域。
- 支持移动节点、移动边、增加节点、删除节点。
- 删除 polygon 时自动合并到共享边界最长的邻居。
- 支持撤回 / 重做。
- 支持运行时语言切换：English / 中文。
- 支持添加带地理参考的在线卫星底图作为只显示的参考图层：
  - 高德卫星影像（中国可用，免 key）
  - Esri World Imagery（免 key）
  - 天地图影像
  - Mapbox Satellite
  - 自定义 XYZ 瓦片 URL
- 在线底图会缓存到当前 base image 所在目录，便于下次快速复用。
- 支持导出：
  - 单波段 TIFF
  - 单波段 PNG
  - Shapefile / GeoPackage 矢量 polygon

## 安装

推荐使用 Conda：

```bash
conda create -n lcz-editor python=3.10 -y
conda activate lcz-editor
conda install -c conda-forge rasterio shapely scikit-image pyqt pillow numpy geopandas pytest -y
```

也可以使用 pip：

```bash
pip install -r requirements.txt
```

## 启动

```bash
python main.py
```

## 基本流程

1. 使用 `File -> Open Base Image` 打开底图。
2. 使用 `File -> Open Label` 打开 label 栅格。
3. 在 Layers 面板调整图层显示和透明度。
4. 可使用 `File -> Add Auxiliary Raster`、`File -> Add Reference Label` 或 `Basemap -> Add Online Basemap` 添加参考图层。
5. 在 Layers 面板选中图层后，可在右侧 `Layer Symbology` 面板调整显示方式。
6. 对辅助影像，可选择 `rgb` 三波段显示，或选择 `single` 单波段色带显示。
7. 使用工具栏 `i` 工具点击当前选中图层，在底部状态区读取像元值。
8. 在 Classes 面板管理类别名称和颜色。
9. 使用 `Select` 点击 polygon；双击 polygon 修改类别。
10. 使用 `Draw Polygon` 新增 polygon。
11. 使用 `Edit`、`Move Vertex`、`Move Edge`、`Add Vertex`、`Delete Vertex` 编辑边界。
12. 使用 `Export TIFF`、`Export PNG` 或 `Export Vector` 导出结果。

## 快捷键

- `Ctrl + Z`：撤回
- `Ctrl + Y`：重做
- `Ctrl + Shift + Z`：重做
- `Ctrl + X`：删除选中的 polygon 或 vertex
- `Delete`：删除选中的 polygon 或 vertex
- `Esc`：取消当前绘制 / 编辑
- `Space + 左键拖动`：平移画布
- `鼠标滚轮`：缩放
- `鼠标中键拖动`：平移画布
- `左右键同时拖动`：平移画布
- `双击 polygon`：修改类别
- `绘制时双击`：闭合新 polygon

## 数据说明

- 底图支持 PNG、TIFF。
- label 支持单波段 PNG 或 TIFF。
- label 类别 ID 必须是 `0-255` 的整数。
- 图像尺寸不能超过 `5000 x 5000`。
- 暂不强制处理投影；没有 CRS 时使用像素坐标。
- 在线底图需要主底图是带有效 CRS 的地理参考 TIFF。多数公开卫星瓦片服务需要 API token/key。
- 高德卫星影像和 Esri World Imagery 可免 key 添加；天地图和 Mapbox 可在添加底图窗口中跳转到官方 key/token 页面。
- 渲染后的在线底图会缓存到 base image 同级目录下的 `lcz_basemap_cache` 文件夹。

## 当前限制

- 当前版本是早期桌面原型，重点服务 LCZ 栅格 label 编辑。
- 拓扑保持采用较保守的 polygon-store 逻辑，还不是完整 GIS 共享边编辑模型。
- 极碎标签图可能仍需要更强简化或手动清理。
- 在线底图只是参考显示图层，不参与 polygon 编辑、拓扑检查或导出。
