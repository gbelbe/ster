Feature: Setting up an editor to show turtle-lsp's findings in .ttl files

  turtle-lsp, the program ster's lint runs, is a language server: any editor that can run it shows its findings, but
  VS Code and Zed need a small extension to do so. It needs no project file. Settings ▸ "Language server for .ttl files…" offers the editors, writes the extension an
  editor needs and shows the steps that finish the setup.

  Background:
    Given ster has a file open

  Scenario: The entry offers the editors it can set up
    When the Settings entry "Language server for .ttl files…" is chosen
    Then the editors offered are "VS Code", "Cursor", "Windsurf", "VSCodium", "Zed" and "Neovim"

  Scenario: VS Code gets an extension and the steps to build and install it
    Given turtle-lsp is at "/opt/ster/turtle-lsp"
    When the Settings entry "Language server for .ttl files…" is chosen
    And "VS Code" is picked
    Then the extension is written in ster's folder for "vscode"
    And the steps name that folder and "/opt/ster/turtle-lsp"
    And the steps include "code --install-extension"

  Scenario: Cursor gets the VS Code extension and its own command
    Given turtle-lsp is at "/opt/ster/turtle-lsp"
    When the Settings entry "Language server for .ttl files…" is chosen
    And "Cursor" is picked
    Then the extension is written in ster's folder for "cursor"
    And the steps include "cursor --install-extension"
    And the steps include "In Cursor settings"

  Scenario: Zed gets an extension and the steps to install it as a dev extension
    Given turtle-lsp is at "/opt/ster/turtle-lsp"
    When the Settings entry "Language server for .ttl files…" is chosen
    And "Zed" is picked
    Then the extension is written in ster's folder for "zed"
    And the steps include "zed: install dev extension"

  Scenario: Neovim needs no extension, only a snippet
    Given turtle-lsp is at "/opt/ster/turtle-lsp"
    When the Settings entry "Language server for .ttl files…" is chosen
    And "Neovim" is picked
    Then no extension is written for "neovim"
    And the steps include "vim.lsp.start"

  Scenario: Without turtle-lsp the steps say where to get it
    Given turtle-lsp is not found
    When the Settings entry "Language server for .ttl files…" is chosen
    And "VS Code" is picked
    Then the steps include "was not found"
