---
type: Tool
title: lsp_setup
description: The editor extensions and the steps that make an editor show the toolkit's findings in .ttl
  files.
code:
- ster/lsp_setup.py
---
# lsp_setup

How an editor is set up to show the findings of the skai ontology toolkit in `.ttl` files.

The toolkit's `lsp` command is a language server: the editor starts it as a child process and speaks to it on
standard input and output, so ster starts nothing. VS Code and Zed cannot run a language server from a setting
alone and each needs a small extension; Neovim needs only a snippet. This module holds the two extensions as text
(`extension_files`), writes one into a folder (`write_extension`), finds the toolkit on `PATH` (`find_server`) and
writes the steps for an editor (`instructions`), naming the server's full path because an editor started from the
Dock does not see the shell's `PATH`.
