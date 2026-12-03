Feature: ster lints a file with turtle-lsp

  ster no longer lints with a Python library: it runs the turtle-lsp program on the file and shows what it finds,
  filed under the entity each finding is about, as before.

  Scenario: A finding is shown under the entity it is about
    Given a Turtle file where the entity "ex:Pump" is described from line 3
    And turtle-lsp reports a warning "unused-prefix" at line 4 of that file
    When ster lints the file
    Then the lint shows a warning "unused-prefix" for "http://example.org/Pump"
    And the lint counts 1 warning and no error

  Scenario: A hint is shown as information
    Given a Turtle file where the entity "ex:Pump" is described from line 3
    And turtle-lsp reports a hint "unused-prefix" at line 1 of that file
    When ster lints the file
    Then the lint shows an information "unused-prefix" for no entity
    And the lint counts 1 information

  Scenario: A syntax error is an error
    Given a Turtle file where the entity "ex:Pump" is described from line 3
    And turtle-lsp reports an error "syntax" at line 4 of that file
    When ster lints the file
    Then the lint shows an error "syntax" for "http://example.org/Pump"

  Scenario: Without turtle-lsp ster says how to install it
    Given turtle-lsp is not installed
    When ster lints the file
    Then ster says turtle-lsp was not found and where to get it

  Scenario: A turtle-lsp that cannot check the file is reported
    Given turtle-lsp exits with 2 and a message
    When ster lints the file
    Then ster says turtle-lsp failed with that message

  Scenario: A modelling mistake that turtle-lsp calls a warning is an error
    Given a Turtle file where the entity "ex:Pump" is described from line 3
    And turtle-lsp reports a warning "skos-label-overlap" at line 4 of that file
    When ster lints the file
    Then the lint shows an error "skos-label-overlap" for "http://example.org/Pump"
