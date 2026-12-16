# Google Doc

**Working draft:** [NeuroDrive FYP2 IEEE Paper — Rusyaidi & Imran (Working Draft)](https://docs.google.com/document/d/1XA9WXNbzsHrOah_SWooq5dk3DjdB_V9N3o15ruzVV34/edit)

- Owner: `rusyaidi@gmail.com`
- Shared with: `muhdimranhusaini@gmail.com` (writer)
- Supervisor email: placeholder — add Dr. Dini's email and share when available.
- Last synced: **2026-12-11**
- Synced source: `docs/paper/NeuroDrive_FYP2_IEEE_Paper.md`
- Synced length: **84,585 characters**, 42 headings
- Google Doc status: title, author block, abstract, sections, and appendix inserted;
  basic heading styles applied. The exact IEEE two-column layout remains in
  `docs/paper/NeuroDrive_FYP2_IEEE_TemplateDraft.docx` and
  `docs/paper/NeuroDrive_FYP2_IEEE_TemplateDraft.pdf`.

To refresh the Google Doc later:

```powershell
python tools\prepare_google_doc.py
```

Then insert `docs/paper/NeuroDrive_FYP2_GoogleDoc_upload.json` through the Google
Docs connector. The converter strips Markdown syntax and records heading offsets
so the document remains readable. The plain-text copy is
`docs/paper/NeuroDrive_FYP2_GoogleDocs.txt`.
