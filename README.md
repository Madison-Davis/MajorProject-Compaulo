# Compaulo Content Pipeline

This document describes how content flows from the Obsidian vault in
`compaulo-codex` to the live site served out of `MajorProject-Compaulo`
(compaulo.com).

## Repositories involved

| Repo | Visibility | Role |
|---|---|---|
| `compaulo-codex` | — | Obsidian vault (`.obsidian/`) — source of notes/content |
| `MajorProject-Compaulo` | **Private** | Produces the site |
| `MajorProject-Compaulo-Codex` | Private | A sync of the Obsidian Vault hoisted onto GitHub |

## How to Add More Pages

1. Edit notes in the `compaulo-codex` iCloud Obsidian vault under `Learn/Learn - Career/`.
2. `Career - Tech`, `Career - Science` (or `Career - Sciences`), and `Career - Business` map to the three main Codex categories. The same names with a `Learn -` prefix also work. Files directly under `Learn - Career` or in its other folders appear under **Other**. Folder matching ignores capitalization, and the build includes nested folders.
3. Use a `SubTopic - File name.md` filename to specify a subtopic. For example, `Learn/Learn - Career/Career - Tech/AIML - RL.md` appears under **Tech → AIML → RL**. Files without a prefix use their filename as the title.
4. Push the changes to `MajorProject-Compaulo-Codex` on `main`. Its notification triggers this site's build and deployment.

The build publishes Markdown notes regardless of Obsidian properties. Other files, including `.univer` files, appear as downloads. Move files outside `Learn - Career` to remove them on the next build. Matching filenames within a category get distinct links.

The deployment artifact excludes the source vault. Notes render Markdown lists, headings, emphasis, code, and tables. Inline `$...$` and display `$$...$$` equations render with MathJax (loaded from a CDN). Obsidian wiki references display as plain labels. The note renderer uses `####` headings for chapters and `#####` headings for subsections. Notes without chapter headings display their body as a single chapter.

Standalone editing separators (`## <wbr>`, dot-only lines such as `. . .`, and lines of two or more hyphens) are hidden from displayed notes. Code blocks and equations retain their original content.

To build locally with the vault checked out:

```sh
python3 -m pip install -r codex/scripts/requirements.txt
bash codex/scripts/build-codex.sh
```

To verify file discovery and grouping using temporary sample notes, run:

```sh
python3 -m unittest discover -s codex/scripts -p 'test_*.py'
```

Chapter buttons expand their subsection list in the sidebar. Subsections (`#####` or `###` headings) display as collapsible panels, with only one open per chapter. Click an open subsection again to minimize it; introductory chapter text appears as Overview.

## Daily Gmail visual

The Compaulo deployment workflow sends a styled HTML digest to
`madisondaviiis@gmail.com` after a successful build and deployment.
Configure this repository secret before enabling the delivery:

- `GMAIL_APP_PASSWORD`: a Google App Password for the sender account.

The recipient can be overridden with the optional `GMAIL_TO` repository
secret. By default, the sender and recipient are both
`madisondaviiis@gmail.com`. Set the optional `GMAIL_ADDRESS` repository
secret to use a different sender. Gmail ordinary account passwords are not
accepted for SMTP login.
