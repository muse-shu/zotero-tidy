# zotero-tidy

Audit and tidy your Zotero library from the command line — duplicate DOIs,
storage hogs, and title-first PDF filenames. Read-only by default; renames
are dry-run unless you explicitly apply them. Nothing is ever deleted.

> 中文：命令行审计与整理你的 Zotero 文献库——重复 DOI、存储大文件、
> PDF 附件改名（题名在前）。默认只读，改名默认 dry-run，绝不删除任何条目。

## Why / 为什么

Zotero's free storage is 300 MB, and libraries quietly fill with duplicate
items and 80 MB PDFs. The built-in duplicate detection doesn't show storage
impact, and attachment filenames are often meaningless. This tool reports
all three problems in one pass, using only the official Web API.

Zotero 免费存储只有 300 MB，文库里悄悄堆满重复条目和几十 MB 的 PDF。
内置查重看不到存储影响，附件文件名也常常没意义。这个工具用官方 Web API
一次报告这三类问题。

## Usage / 用法

```bash
# Get a key at https://www.zotero.org/settings/keys
export ZOTERO_API_KEY=your_key
export ZOTERO_USER_ID=your_user_id

python3 zotero_tidy.py audit            # duplicates + storage report
python3 zotero_tidy.py rename           # dry-run: preview renames
python3 zotero_tidy.py rename --apply   # apply renames
```

Rename format: `Short-Title_Author_Year.pdf` （短题名_作者_年份.pdf）.

## Safety / 安全

- No delete operations, ever. / 绝不删除。
- Rename defaults to dry-run; `--apply` required. / 改名默认预演。
- Your API key stays in your environment. / 密钥只在你自己的环境变量里。

## License

MIT
