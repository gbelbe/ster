Feature: Setting up an editor to show the toolkit's findings in .ttl files

  The toolkit's language server shows its findings in any editor that can run it, but VS Code and Zed need a small
  extension to do so. Settings ▸ "Language server for .ttl files…" offers the editors, writes the extension an
  editor needs and shows the steps that finish the setup.

  Background:
    Given ster has a file open

  Scenario: The entry offers the editors it can set up
    When the Settings entry "Language server for .ttl files…" is chosen
    Then the editors offered are "VS Code", "Zed" and "Neovim"

  Scenario: VS Code gets an extension and the steps to build and install it
    Given the toolkit is installed at "/opt/skai/skai-ontology-toolkit"
    When the Settings entry "Language server for .ttl files…" is chosen
    And "VS Code" is picked
    Then the extension is written in ster's folder for "vscode"
    And the steps name that folder and "/opt/skai/skai-ontology-toolkit"
    And the steps include "code --install-extension"

  Scenario: Zed gets an extension and the steps to install it as a dev extension
    Given the toolkit is installed at "/opt/skai/skai-ontology-toolkit"
    When the Settings entry "Language server for .ttl files…" is chosen
    And "Zed" is picked
    Then the extension is written in ster's folder for "zed"
    And the steps include "zed: install dev extension"

  Scenario: Neovim needs no extension, only a snippet
    Given the toolkit is installed at "/opt/skai/skai-ontology-toolkit"
    When the Settings entry "Language server for .ttl files…" is chosen
    And "Neovim" is picked
    Then no extension is written for "neovim"
    And the steps include "vim.lsp.start"

  Scenario: Without the toolkit the steps say it must be installed first
    Given the toolkit is not installed
    When the Settings entry "Language server for .ttl files…" is chosen
    And "VS Code" is picked
    Then the steps include "was not found on PATH"
