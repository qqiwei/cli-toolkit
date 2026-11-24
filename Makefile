PYTHON ?= python3

.PHONY: test test-pomo test-mark test-clipboard test-highlight test-drop test-filepath test-letter

test: test-pomo test-mark test-clipboard test-highlight test-drop test-filepath test-letter

test-pomo:
	cd packages/pomo && PYTHONPATH=. $(PYTHON) -m unittest discover -s tests -v

test-mark:
	cd packages/mark && PYTHONPATH=. $(PYTHON) -m unittest discover -s tests -v

test-clipboard:
	cd packages/clipboard && PYTHONPATH=. $(PYTHON) -m unittest discover -s tests -v

test-highlight:
	bash packages/highlight/tests/test_highlight.sh

test-drop:
	bash packages/drop/tests/test_drop.sh

test-filepath:
	bash packages/filepath/tests/test_filepath.sh

test-letter:
	bash packages/letter/tests/test_letter_cases.sh
