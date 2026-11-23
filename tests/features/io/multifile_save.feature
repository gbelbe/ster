Feature: Saving writes each file the edits changed

  When a session holds several files, saving the editable file also writes the other files that
  the edits changed, each with only its own statements. A file nothing touched is not rewritten,
  and what ster does not model in a file stays exactly as it was.

  Background:
    Given a data file defining "Shop" with the English label "Shop"
    And a vocabulary file giving "Shop" the French label "Boutique" and defining "Brushes"
    And both files are loaded with the data file editable

  Scenario: A changed label is written in the file that supplied it
    When the French label of "Shop" is changed to "Magasin"
    And the data file is saved
    Then the vocabulary file has the French label "Magasin" on "Shop"
    And the vocabulary file no longer has the French label "Boutique" on "Shop"
    And the data file has no French label on "Shop"

  Scenario: A label added to an entity only the vocabulary defines goes in the vocabulary
    When a German label "Pinsel" is added to "Brushes"
    And the data file is saved
    Then the vocabulary file has the German label "Pinsel" on "Brushes"
    And the data file does not mention "Pinsel"

  Scenario: A file nothing touched is not rewritten
    When the English label of "Shop" is changed to "Store"
    And the data file is saved
    Then the vocabulary file is byte-for-byte what it was

  Scenario: What ster does not model in a file is kept
    Given the vocabulary file also carries a header ex:Vocabulary a owl:Ontology
    When a German label "Pinsel" is added to "Brushes"
    And the data file is saved
    Then the vocabulary file still carries the header ex:Vocabulary

  Scenario: The next save writes only what changed since the last one
    When the French label of "Shop" is changed to "Magasin"
    And the data file is saved
    And the vocabulary file is replaced by a copy made now
    And the data file is saved
    Then the vocabulary file is byte-for-byte what the copy was

  Scenario: Saving a context file by name writes that file alone
    When the French label of "Shop" is changed to "Magasin"
    And the vocabulary file is saved
    Then the vocabulary file has the French label "Magasin" on "Shop"
    And the data file is byte-for-byte what it was

  Scenario: A write that fails leaves every file as it was
    When the French label of "Shop" is changed to "Magasin"
    And the English label of "Shop" is changed to "Store"
    And writing the second file will fail
    And the data file is saved
    Then saving fails
    And the data file is byte-for-byte what it was
    And the vocabulary file is byte-for-byte what it was
    And no temporary file is left in the folder

  Scenario: A locked file is never written
    Given the vocabulary file is locked
    When the French label of "Shop" is changed to "Magasin"
    And the data file is saved
    Then the vocabulary file is byte-for-byte what it was

  Scenario: An entity a locked file defines is locked, and one an unlocked file defines is not
    Then "Brushes" is not locked
    When the vocabulary file is locked
    Then "Brushes" is locked
    And "Shop" is not locked
