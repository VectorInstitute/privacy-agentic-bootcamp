

If you edit the blog or the figures, rerun `build_preview_html.py` to regenerate the html version as a self-contained file.
Regenerate command (run from docs/blog_content):
```
cd docs/blog_content && uv run --project ../../.cursor/skills/blog-figures blog-figures build --strict figures.yaml && uv run --project ../../.cursor/skills/blog-figures python build_preview_html.py
```

This rebuilds the figures, the manifest, and then preview.html. 



To regenerate the .docx after any edits to synthetic_data_blog.md or the figures, run:
```
uv run --with python-docx --with beautifulsoup4 --with mistune --with pillow python docs/blog_content/build_docx.py
```