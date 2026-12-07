# 来源说明

`frontend/design-system/` 是作者本人在另一个项目 **mcpanel**（一个 Minecraft 服务器监控面板）里
开发并使用的透镜玻璃（Lens）设计系统，本仓库引入其中用到的部分，用于统一界面观感。

- 该设计系统的代码版权归本仓库作者所有，随本仓库一并分发。
- 单独在其他项目使用前，请先确认与原项目的授权一致；如需独立维护，建议抽成单独的包。

引入的文件：

```
index.js  components.js  components.css  tokens.js  tokens.css
card-list.js  component-patterns.js
focus.js  runtime.js  sound.js  optical-components.js
internal/  （renderer / jelly / optics 等底层实现）
```

## 裁剪说明

本项目只引入了实际用到的部分：已移除仅用于上游 showcase 展示页的文件（`showcase-records.css`、`internal/chart-glass.js`、`component-catalog.js`）。
