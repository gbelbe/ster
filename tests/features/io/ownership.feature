Feature: Every statement belongs to one open file

  When a session holds several files, each statement in the merged graph has a file it is written
  back to. A statement a file contributed stays with that file even after its value is changed,
  so changing a label does not leave the old one in one file and a new one in another.

  Background:
    Given a data file defining "Shop" with the English label "Shop"
    And a vocabulary file giving "Shop" the French label "Boutique" and defining "Brushes"

  Scenario: Untouched statements stay with the file that said them
    When both files are loaded with the data file editable
    Then the French label of "Shop" belongs to the vocabulary file
    And the English label of "Shop" belongs to the data file

  Scenario: A changed label stays with the file that supplied it
    When both files are loaded with the data file editable
    And the French label of "Shop" is changed to "Magasin"
    Then the French label of "Shop" belongs to the vocabulary file

  Scenario: A language nobody supplied goes to the file that defines the entity
    When both files are loaded with the data file editable
    And a German label "Laden" is added to "Shop"
    Then the German label of "Shop" belongs to the data file

  Scenario: A label added to an entity only the vocabulary defines goes to the vocabulary
    When both files are loaded with the data file editable
    And a German label "Pinsel" is added to "Brushes"
    Then the German label of "Brushes" belongs to the vocabulary file

  Scenario: The statements of a graph are sorted by file
    When both files are loaded with the data file editable
    Then the whole graph is sorted into the data file and the vocabulary file
