# AI 提示词合集 · ai-prompts-hub

🌐 **主页：https://prompts.wetool.eu.org/**

整合 6 个开源 AI 视频与图片提示词仓库，只取提示词数据、去重、标注来源与许可证，静态站搜索/筛选/一键复制。

## 来源
- https://github.com/lukaizj/video-prompt-hub （MIT）
- https://github.com/museaigen/awesome-muse-prompts （MIT）
- https://github.com/Li-Evan/awesome-ai-video-prompts （CC-BY-4.0）
- https://github.com/FreeCreateApp/awesome-ai-video-prompts （MIT）
- https://github.com/cclank/lanshu-awesome-ai-video-kit （MIT）
- https://github.com/kafanxx/awesome-seedance （MIT）

每条提示词保留 `source`（来源仓库）、`license`、`sourceUrl`（原帖，如有）。

## 自动同步
GitHub Actions 每天 10:17（Asia/Shanghai）运行 `scripts/sync.py` 拉上游数据、去重、提交 `data/prompts.json`。
在仓库 Settings → Secrets 添加 `CLOUDFLARE_API_TOKEN` 与 `CLOUDFLARE_ACCOUNT_ID` 后，Action 会自动部署到 Cloudflare Pages 项目 `video-prompts`。

## 本地
```bash
python3 scripts/sync.py
python3 -m http.server 8000
```
