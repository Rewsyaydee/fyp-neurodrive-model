# IEEE Formatting Guide for the NeuroDrive FYP2 Paper

This guide explains how to transfer `NeuroDrive_FYP2_IEEE_Paper.md` into the provided `2024-IEEE-TemplateNEURODRIVE` Word template, save the result as a `.docx`, avoid common IEEE formatting mistakes, and generate the final PDF.

The guide is written for Microsoft Word on Windows. It assumes that the template file is in the project root:

```text
2024-IEEE-TemplateNEURODRIVE
```

Do **not** edit the original template. Work on a copy.

---

## 1. What the Provided Template Actually Is

The file `2024-IEEE-TemplateNEURODRIVE` is a **Word 97-2003 binary document** (OLE Compound File), not a `.docx`. Word will open it in **Compatibility Mode**. This is expected.

Verified properties of the file:

| Property | Value |
|---|---|
| File type | Word 97-2003 `.doc` (OLE Compound File) |
| Page size | A4, 210 mm × 297 mm (595.35 pt × 841.95 pt) |
| Left/right margins | Approximately 15.75 mm (44.65 pt) |
| Top margin | Approximately 19.05 mm (54 pt) |
| Bottom margin | Approximately 25.4 mm (72 pt) |
| Body layout | Two columns |
| Number of sections | Seven, with different column counts for the title, author block, and body |
| Built-in styles | `paper title`, `Author`, `Abstract`, `Keywords`, `Heading 1`–`Heading 5`, `Body Text`, `figure caption`, `table head`, `table col head`, `table copy`, `table footnote`, `references` |

Two important quirks:

1. The template's instructional text says it is tailored for **US-letter**, but the actual file is set to **A4**. Keep A4 for the IIUM submission unless the conference explicitly requires US-letter. If US-letter is required, use the official IEEE US-letter template rather than changing only the page size.
2. The template uses **multiple section breaks** to create the title, author, abstract, and two-column body. Do not delete those section breaks. They are not ordinary blank paragraphs.

---

## 2. Before You Start

1. **Duplicate the template.** Copy `2024-IEEE-TemplateNEURODRIVE` to a working file, for example:
   ```text
   NeuroDrive_FYP2_IEEE_Paper.doc
   ```
   Keep the original untouched.
2. **Open the copy in Word.**
3. **Save immediately as `.docx`.** Use **File > Save As**, choose **Word Document (*.docx)**, and name it:
   ```text
   NeuroDrive_FYP2_IEEE_Paper.docx
   ```
   If Word warns about compatibility, choose the option that keeps the current content and saves in the newer format. Do not save back to `.doc`.
4. **Turn on formatting marks.** Press `Ctrl+Shift+8` (or use **Home > ¶**). You need to see paragraph marks, section breaks, and manual line breaks.
5. **Open the Navigation Pane.** Use **View > Navigation Pane** so you can check heading order.
6. **Turn off Track Changes** and remove any comments before the final save.
7. **Keep a content-only copy** of the Markdown draft open beside Word. The Markdown is the source of truth for the text; Word is the source of truth for formatting.

---

## 3. Recommended Workflow: Two Passes

Do not try to paste and format everything at once. Use two passes.

### Pass 1: Content

1. Replace every placeholder in the Markdown draft with the final text.
2. Proofread the content in Markdown or a plain text editor.
3. Check that the abstract is approximately 200 words and contains no citations, figures, tables, or mathematics.
4. Check that all 21 references are cited in numerical order.
5. Check that every table and figure is cited in the text before it appears.

### Pass 2: Formatting

1. Paste the content into the template section by section.
2. Apply the built-in Word styles.
3. Insert equations, tables, and figures.
4. Fix column breaks and page placement.
5. Generate and inspect the PDF.

Trying to format before the content is final creates rework, especially when tables and figures move.

---

## 4. Step-by-Step Transfer into the Template

### Step 1: Replace the Title

1. Select the placeholder title in the template: `Paper Title* (use style: paper title)`.
2. Replace it with:
   ```text
   NeuroDrive: A MetaDrive-Based, Personalised EEG Anxiety Monitoring System for Drivers
   ```
3. Keep the **`paper title`** style. Do not use a subtitle, WordArt, text box, or manual font size.
4. Do not insert symbols, mathematics, footnotes, or line breaks in the title.
5. Check that the title uses title case and that the spelling of "Personalised" is consistent with the rest of the paper.

### Step 2: Replace the Author Block

The template supports up to six authors in a multi-column author area. This paper has three author placeholders:

- Rusyaidi Bin Mohd Husni
- Muhamad Imran Husaini Bin Munshi
- Asst. Prof. Ts. Dr. Dini Oktarina Dwi Handayani

For each author, replace the five placeholder lines with:

1. Full name
2. Department name
3. Organization name
4. City, Country
5. Email address

Use the **`Author`** style.

For the unused author slots:

- Select and delete only the placeholder **text**, not the paragraph mark that carries the section break.
- If an empty paragraph remains, leave it blank rather than deleting the section break. A blank paragraph is less damaging than a collapsed author layout.
- After editing, check that the author block still spans the page correctly and that the body has not jumped to one column.

Do not list authors in a table, text box, or side-by-side manual layout. The template's section structure already handles the layout.

### Step 3: Replace the Abstract

1. Keep the template's `Abstract` label and style.
2. Replace the placeholder abstract text with the abstract from the Markdown draft.
3. Keep the abstract as a single paragraph.
4. Remove the `[RESULT: ...]` placeholder before submission.
5. Check that the abstract contains:
   - no citations,
   - no figure or table references,
   - no equations or special symbols,
   - no more than approximately 250 words.
6. Do not add a second paragraph or a separate "Abstract" heading.

### Step 4: Replace the Keywords

1. Replace the template's keyword line with:
   ```text
   consumer EEG; driver anxiety; driving simulator; frontal alpha asymmetry; Lab Streaming Layer; personalised classification; theta/beta ratio
   ```
2. Use the **`Keywords`** style.
3. Keep the keywords alphabetical and separated by semicolons.
4. Do not use a period at the end.

### Step 5: Paste the Body

Paste the body **section by section**, not as one large block.

1. Copy the text of one section from the Markdown file.
2. In Word, use **Paste > Keep Text Only** (`Ctrl+Shift+V`) to avoid Markdown symbols such as `#`, `**`, and `|`.
3. Apply the correct style:
   - `## I. Introduction` → `Heading 1`
   - `### A. ...` → `Heading 2`
   - `#### 1) ...` → `Heading 3`
   - ordinary paragraphs → `Body Text`
4. Do not use hard tabs or multiple `Enter` presses for spacing. Use the style's paragraph spacing.
5. Do not leave blank paragraphs between every paragraph. Remove them and let `Body Text` control the spacing.
6. Do not manually change the font, font size, line spacing, or justification. The template styles are designed to implement the IEEE specification; use them rather than manual overrides.

### Step 6: Handle Heading Numbers

The template may automatically number `Heading 1` and `Heading 2` paragraphs. The Markdown draft includes visible numerals (`I.`, `A.`) for readability.

Before you type or keep the numerals:

1. Apply `Heading 1` to one section heading.
2. Check whether Word adds its own `I.` or `1.`.
3. If Word auto-numbers, **do not type the Roman numeral or letter**; otherwise you will get `I. I. Introduction` or `A. A. Background`.
4. If Word does not auto-number, keep the typed numerals from the Markdown draft.

Be consistent across all headings. Do not mix manual and automatic numbering.

### Step 7: Convert Equations

The Markdown draft uses LaTeX delimiters such as `\[ ... \]`, `\tag{}`, and `\mathrm{}`. These will not paste correctly into Word.

For each equation:

1. Insert a Word equation with **Insert > Equation**.
2. Use the equation editor, not an image, unless the equation is too complex to edit.
3. Keep variables italic and Greek symbols in the Symbol font.
4. Place the equation number flush right using a right-aligned tab stop, for example `(1)`.
5. Define every symbol in the text before or immediately after the equation.
6. Use a long dash for a minus sign where appropriate.
7. Punctuate the equation as part of the sentence.

The draft contains eight numbered equations: TBR, FAA, RASM, DASM, two alpha-reactivity contrasts, the baseline z-score, and the heuristic score. Check that the numbers in the text match the equation numbers after conversion.

### Step 8: Rebuild Tables

Do not paste the Markdown table syntax. Rebuild each table in Word.

For every table:

1. Insert the table with **Insert > Table**.
2. Apply the template's table styles:
   - caption above the table → `table head`
   - column headers → `table col head`
   - body cells → `table copy`
   - table notes → `table footnote`
3. Use 8-point Times New Roman for table text if the style does not already set it.
4. Use horizontal rules only. Remove vertical borders and shading.
5. Place the caption **above** the table.
6. Cite the table in the text before it appears, for example "Table I summarises ...".
7. Keep the table at the top or bottom of a column, not in the middle of a paragraph.
8. If a table is too wide, reduce the text or split it into two tables rather than shrinking the font below 8 pt.

The draft has six tables:

| Table | Content |
|---|---|
| Table I | Data quality and analysable sample |
| Table II | Manipulation check |
| Table III | Condition effects on qEEG features |
| Table IV | Classification performance |
| Table V | Personalisation and feature-family ablation |
| Table VI | Driving performance |

Replace every `[RESULT]`, `[N]`, and `[RESULT]%` cell with the final value. Do not leave placeholder cells in the submitted version.

### Step 9: Insert Figures

The draft has five figure placements:

| Figure | Content | Suggested placement |
|---|---|---|
| Fig. 1 | System architecture | Top of right column, page 2; two-column span if legible |
| Fig. 2 | Experimental protocol timeline | Top of left column, page 3 |
| Fig. 3 | Participant-level feature distributions | Top of right column, page 4 |
| Fig. 4 | ROC and calibration panels | Top of page 5; two-column span |
| Fig. 5 | Dashboard screenshot | Top of left column, page 5 or 6 |

For each figure:

1. Insert the image at the top or bottom of a column.
2. Use **In line with text** wrapping, not "In front of text" or a floating text box.
3. Place the caption **below** the figure using the `figure caption` style.
4. Use 8-point Times New Roman for axis labels and legends.
5. Use vector graphics (PDF, EPS, SVG) where possible; otherwise use at least 300 dpi.
6. Do not insert a screenshot of text, a table, or a low-resolution plot.
7. Cite the figure in the text before it appears, for example "Fig. 1 shows ...".
8. Use "Fig. 1" even at the beginning of a sentence, not "Figure 1".

For a figure that must span both columns:

1. Place the cursor at the top of the page where the figure should begin.
2. Insert a **Continuous** section break: **Layout > Breaks > Continuous**.
3. With the cursor in the new section, set **Layout > Columns > One**.
4. Insert the figure and caption.
5. Insert another **Continuous** section break after the caption.
6. Set the new section back to **Two** columns.
7. Check that the body text before and after the figure still flows correctly.

If the two-column figure disrupts the layout, keep the figure in a single column at a readable size instead. A legible single-column figure is better than a broken two-column layout.

### Step 10: Format the References

1. Use the template's **`references`** style.
2. Keep the IEEE numeric format: `[1]`, `[2]`, and so on.
3. Do not use Word's automatic numbered list for references; type the bracketed numbers so that the order matches the citations.
4. Use a hanging indent if the style does not already provide one.
5. Cite references in numerical order of first appearance. The draft has been checked for this order; if you add or remove a citation, renumber the entire list.
6. Do not use "Ref. [3]" or "reference [3]" except at the beginning of a sentence.
7. Use "et al." only when the reference has more than six authors; otherwise list all authors.
8. Use an en dash for page ranges.
9. Include a DOI or URL for online sources.
10. Check that every reference is cited in the text and that every citation has a matching reference.

The draft contains 21 references. They cover consumer EEG/Muse, OpenMuse, LSL, TBR, FAA, STAI-6, SAM, NASA-TLX, SSQ, artifact rejection, Welch PSD, random forests, SVM, calibration, LOSO/leakage, bootstrap, permutation testing, and simulator validity.

### Step 11: Format the Acknowledgment

1. Use the **`Heading 5`** style for the Acknowledgment heading.
2. Place it after the Conclusion and before the References.
3. Replace `[ACKNOWLEDGMENT]` and `[FUNDING SOURCE]` with the final text, or delete the funding sentence if there is no funding.
4. Do not number the Acknowledgment heading.
5. Use the American spelling "Acknowledgment" (no "e" after the "g"), as in the template.

### Step 12: Remove Draft-Only Material

Before the final save, remove:

- the "Draft status" blockquote at the top of the Markdown draft,
- all "Drafting note (remove before submission)" lines,
- Appendix A (Drafting and Production Notes),
- the placeholder register and figure/table plan,
- all comments and tracked changes,
- all remaining sample text and example tables from the template,
- the template's "sponsors" text box on the first page if it is not used.

The submitted paper should contain only the title, authors, abstract, keywords, main sections, Acknowledgment, and References.

---

## 5. Style Mapping Table

Use this table when transferring the Markdown draft.

| Markdown element | Word style | Notes |
|---|---|---|
| `# Title` | `paper title` | No subtitle, symbols, or math |
| `**Authors**` | `Author` | Five lines per author block |
| `## Abstract` | `Abstract` | Run-in label, single paragraph |
| `**Keywords—**` | `Keywords` | Alphabetical, semicolon-separated |
| `## I. ...` | `Heading 1` | Check auto-numbering before typing numerals |
| `### A. ...` | `Heading 2` | Check auto-lettering |
| `#### 1) ...` | `Heading 3` | Used only if a third level is needed |
| Ordinary paragraph | `Body Text` | No manual font or spacing changes |
| `**TABLE I.**` | `table head` | Caption above the table |
| Table header row | `table col head` | 8 pt Times New Roman |
| Table body | `table copy` | 8 pt Times New Roman |
| Table note | `table footnote` | 8 pt Times New Roman |
| `> **Fig. 1.**` | `figure caption` | Caption below the figure |
| `[1] ...` | `references` | Hanging indent, manual bracket numbers |
| `## Acknowledgment` | `Heading 5` | Unnumbered |
| `## Appendix A` | Remove | Not part of the submission |

---

## 6. Template-Specific Pitfalls

### 6.1 Do Not Delete Section Breaks

The template uses section breaks to switch between one-column, four-column, and two-column layouts. Deleting a section break can collapse the author block or turn the body into a single column.

If the layout breaks:

1. Press `Ctrl+Z` immediately.
2. Turn on formatting marks and inspect where the section break was.
3. Reapply the template's section layout rather than rebuilding the page manually.

### 6.2 Do Not "Select All" and Change Columns

If the body becomes one column, do not select the entire document and choose two columns. That will also change the title and author sections. Instead:

1. Place the cursor in the body text.
2. Check **Layout > Columns**. The body should be **Two**.
3. If it is not, use **Undo** or restore the template's section break.
4. If you must recreate the section, insert a **Continuous** section break before the body and set only that section to two columns.

### 6.3 Do Not Delete the Author Section Breaks

The author area uses alternating one-column and four-column sections. For three authors, populate the first three slots and leave the remaining section-break paragraph marks intact. Empty space is preferable to a collapsed author block.

### 6.4 Do Not Manually Override the Styles

The template's styles are intended to define the IEEE fonts, sizes, spacing, and justification. If a paragraph looks wrong:

1. Select it.
2. Reapply the correct style from the Styles pane.
3. If the style is missing, use **Styles > Options > Import/Export** or reapply the template's style set.
4. Do not manually change the font to "fix" one paragraph; that creates inconsistency elsewhere.

### 6.5 Watch for Auto-Numbering

The template may auto-number headings and lists. If you see doubled numbers (`I. I.`, `A. A.`), remove the typed numerals from the heading text and let the style number it. If the style does not number, keep the typed numerals.

### 6.6 Do Not Add Page Numbers

The IEEE template does not use page numbers in the paper body. Remove any footer page numbers you may have added. Check that the header and footer are empty.

### 6.7 Check the Page Size

The template is A4. If the conference requires US-letter, use the official IEEE US-letter template. Do not simply change the page size of this file; the margins and column widths are calibrated for A4.

### 6.8 Keep the Two-Column Body

The abstract, keywords, main body, and references are in the two-column section. Do not create a separate one-column abstract page. The only one-column elements are the title and the author block, plus any two-column figure that you deliberately place in a continuous one-column section.

---

## 7. Common IEEE Formatting Mistakes

Use this checklist before generating the PDF.

### Title and Authors

- [ ] Title is in title case and has no subtitle.
- [ ] Title contains no symbols, math, footnotes, or line breaks.
- [ ] Author names are complete and spelled correctly.
- [ ] Affiliation lines include department, organization, city, country, and email.
- [ ] No author is listed in a table or text box.
- [ ] The author block still spans the page correctly.

### Abstract and Keywords

- [ ] Abstract is one paragraph of approximately 150–250 words.
- [ ] Abstract contains no citations, figures, tables, or equations.
- [ ] Abstract contains no undefined abbreviations.
- [ ] `[RESULT: ...]` has been replaced or removed.
- [ ] Keywords are alphabetical and semicolon-separated.
- [ ] Keywords use the `Keywords` style.

### Body

- [ ] `Heading 1`, `Heading 2`, and `Heading 3` are applied consistently.
- [ ] Heading numbers are not doubled.
- [ ] Body text uses `Body Text`, not manual formatting.
- [ ] Every abbreviation is defined at first use (for example, EEG, LSL, TBR, FAA, AUROC, and CI).
- [ ] There are no hard tabs.
- [ ] There are no blank paragraphs used for spacing.
- [ ] Paragraph spacing and first-line indents come from the style.
- [ ] The body is two columns.
- [ ] The text is justified as specified by the template.
- [ ] No text is hidden behind a figure or table.

### Equations

- [ ] Equations use the Word equation editor or a high-resolution graphic.
- [ ] Equation numbers are flush right and consecutive.
- [ ] Variables are italic; Greek symbols are correct.
- [ ] Every symbol is defined.
- [ ] Equations are punctuated as part of the sentence.
- [ ] Equation numbers in the text match the displayed equations.

### Tables

- [ ] Every table is cited in the text before it appears.
- [ ] Table caption is above the table.
- [ ] Table caption uses `table head`.
- [ ] Column headers use `table col head`.
- [ ] Body cells use `table copy`.
- [ ] Notes use `table footnote`.
- [ ] No vertical rules or shading.
- [ ] Table text is at least 8 pt.
- [ ] No table is split awkwardly across columns.
- [ ] All `[RESULT]` cells are replaced.

### Figures

- [ ] Every figure is cited in the text before it appears.
- [ ] Figure caption is below the figure.
- [ ] Figure caption uses `figure caption`.
- [ ] Figure labels are 8 pt Times New Roman.
- [ ] Images are vector or at least 300 dpi.
- [ ] No screenshot of text or a low-resolution plot.
- [ ] Figures are at the top or bottom of a column, not mid-paragraph.
- [ ] Two-column figures do not break the body layout.
- [ ] Participant-identifying information is removed from screenshots.

### References

- [ ] Every citation has a matching reference.
- [ ] Every reference is cited.
- [ ] Citations are numbered in order of first appearance.
- [ ] Reference numbers are not auto-generated in a way that can drift.
- [ ] Journal titles are abbreviated and italicized.
- [ ] Article titles capitalize only the first word and proper nouns.
- [ ] Page ranges use en dashes.
- [ ] "et al." is used only for more than six authors.
- [ ] DOIs or URLs are included for online sources.
- [ ] References use the `references` style and a hanging indent.

### Document

- [ ] No page numbers.
- [ ] No headers or footers with draft text.
- [ ] A4 page size (unless the conference requires US-letter).
- [ ] Margins unchanged.
- [ ] No track changes.
- [ ] No comments.
- [ ] No draft status blockquote.
- [ ] No Appendix A.
- [ ] No "Drafting note" lines.
- [ ] No `[RESULT]`, `[N]`, `TBD`, or `TODO` text.
- [ ] File name is correct.

---

## 8. Generate the PDF

1. Save the `.docx` first. Do not generate the PDF from an unsaved document.
2. Use **File > Save As > PDF** or **File > Export > Create PDF/XPS**.
3. Choose **Standard (publishing online and printing)** for normal submission.
4. If the conference requires PDF/A, choose the PDF/A option. Otherwise, a standard PDF with embedded fonts is usually sufficient.
5. Ensure that fonts are embedded. In the PDF export options, do not select "Bitmap text when fonts may not be embedded."
6. If the conference uses **IEEE PDF eXpress**, upload the PDF and fix any reported errors. PDF eXpress checks fonts, page size, and PDF version.
7. Open the PDF and inspect:
   - page size is A4,
   - title and author block are correct,
   - body is two columns,
   - figures and tables are legible,
   - equations are not corrupted,
   - references are complete and in order,
   - no blank pages or orphaned headings,
   - no page numbers.
8. Check the PDF at 100% zoom and at print size. A figure that looks fine on screen may be unreadable in print.
9. Keep both the `.docx` and the `.pdf`. The `.docx` is the editable source; the PDF is the submission artifact.

Suggested file names:

```text
NeuroDrive_FYP2_IEEE_Paper.docx
NeuroDrive_FYP2_IEEE_Paper.pdf
```

---

## 9. Troubleshooting

### The body became one column

- Undo immediately.
- Check for a deleted section break.
- Place the cursor in the body and check **Layout > Columns**.
- Do not select the whole document and change columns.

### The author block collapsed

- Undo.
- Turn on formatting marks.
- Check that the section-break paragraph marks in the author area still exist.
- Repopulate the first three author slots and leave the unused slots blank.

### Heading numbers are doubled

- Remove the typed Roman numeral or letter from the heading text.
- Let the `Heading 1` or `Heading 2` style number the heading.
- If the style does not auto-number, keep the typed numeral and disable the automatic list numbering.

### A table splits across columns or pages

- Select the table.
- Use **Table Properties > Row** and clear "Allow row to break across pages" for small tables.
- Keep the caption with the table using **Paragraph > Keep with next**.
- If the table is too wide, reduce the text or split it into two tables.
- Do not shrink the font below 8 pt.

### A figure jumps to the wrong page

- Use **In line with text** wrapping.
- Place the figure at the top or bottom of a column.
- Insert a continuous section break only if the figure must span both columns.
- Avoid floating text boxes and "In front of text" wrapping.

### References renumber unexpectedly

- Do not use Word's automatic numbered list for references.
- Type the bracket numbers manually.
- If you add a citation, renumber the entire list and check the order.

### Fonts are not embedded in the PDF

- Re-export with the PDF/A option or with font embedding enabled.
- Check **File > Options > Save > Embed fonts in the file** before exporting.
- Use IEEE PDF eXpress if the conference provides it.

### Word keeps opening in Compatibility Mode

- Save As `.docx`.
- Close and reopen the `.docx`.
- If Word still shows Compatibility Mode, use **File > Info > Convert** to convert the document to the current format.
- Do not save back to `.doc`.

---

## 10. What Not to Do

Do not:

- edit the original template file,
- submit a `.doc` file when a `.docx` or PDF is required,
- paste the Markdown syntax directly into Word,
- delete section breaks,
- use text boxes for the title or author block,
- manually override the template fonts and margins,
- use vertical rules or shading in tables,
- put table captions below tables or figure captions above figures,
- use low-resolution screenshots for figures,
- use automatic reference numbering that can drift,
- add page numbers,
- leave placeholders, comments, or track changes in the final file,
- claim clinical validation, 100% accuracy, or on-road validation.

---

## 11. Note on Automated Conversion

A `.docx` may be generated automatically from the Markdown draft by another tool. Treat that file as a **content source**, not as a submission-ready IEEE paper.

Automated conversion usually does not reproduce:

- the template's section breaks,
- the two-column body,
- the author block layout,
- the IEEE table styles,
- the figure and table placement rules,
- the reference hanging indent.

If an automatically generated `.docx` is used, open it in Word, copy the content into the provided template section by section, and reapply the styles. Do not submit the automatically generated file without a full formatting check.

---

## 12. Final Submission Checklist

- [ ] The paper is saved as `NeuroDrive_FYP2_IEEE_Paper.docx`.
- [ ] The PDF is exported from the final `.docx`.
- [ ] The page size is A4 (or the required size).
- [ ] The body is two columns.
- [ ] The title, authors, abstract, and keywords are correct.
- [ ] All placeholders are replaced.
- [ ] All results are computed from the final locked analysis dataset.
- [ ] The ethics approval number is correct.
- [ ] The simulator software and telemetry interface are named.
- [ ] All 21 references are cited in order.
- [ ] All figures and tables are cited and placed correctly.
- [ ] The PDF has embedded fonts and no page numbers.
- [ ] The PDF passes IEEE PDF eXpress, if required.
- [ ] The `.docx` and PDF are backed up.
